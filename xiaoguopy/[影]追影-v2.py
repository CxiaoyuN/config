# -*- coding: utf-8 -*-
"""
追影 - TVBox / 影视仓 T4 Spider
站点:   https://www.zhuiying3.com   (自定义 PHP CMS, 苹果CMS 接口已关闭)
分类:   /vodtype/{电影 电视剧 动漫 综艺 短剧 AI剧}.html
列表:   a.card.js-card-item -> img[src] 封面 / span.card-status 备注 / div.card-title 名称
        第 1 页走 /vodtype/, 第 2 页起走 /vodshow/{cat}----------{pg}-.html (27 条/页)
详情:   /video/{slug}.html -> h1.detail-title / span.detail-year / og:image / matrix / 剧情简介
        线路与集: /play/{slug}-{sid}-{nid}.html (a.ep-item-square 带 data-name)
播放:   /play 页内联 MAC_PLAY_CONFIG{baseKey, requestUrl, sourceType, directUrl}
        sourceType=nby -> POST /player_api.php {url, timestamp, token=md5(baseKey+timestamp)}
        (token 只拼 baseKey + 秒级时间戳, 带 UA 反而 403) -> {data: base64 反转的 JSON}
        -> {jmurl: m3u8, urltype: hls}
搜索:   /vod/search/{关键词}.html
接口:   标准 T4 签名; 额外参数一律带默认值, 兼容不同壳子的调用方式
"""
import base64
import hashlib
import json
import re
import time
import urllib.parse

try:
    import requests
except ImportError:
    requests = None

try:
    from base.spider import BaseSpider
    from base import api
except ImportError:
    class BaseSpider:
        def __init__(self):
            pass

    class _DummyApi:
        @staticmethod
        def isVideoFormat(url):
            return True
    api = _DummyApi()

SITE = 'https://www.zhuiying3.com'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
TIMEOUT = 20
RETRY = 2

# 站内分类: (type_id, 名称, 列表路径段)
# AI剧(aiju) 已剔除：该分类的 /play 页 sourceType=app_only，站点只允许自家 App 播放，
# 网页端连 requestUrl/directUrl 都不下放，接进去只会是死链。
CATS = (
    ('dianying', '电影', 'dianying'),
    ('dianshiju', '电视剧', 'dianshiju'),
    ('dongman', '动漫', 'dongman'),
    ('zongyi', '综艺', 'zongyi'),
    ('duanju', '短剧', 'duanju'),
)

_CARD_RE = re.compile(
    r'<a href="(/video/[^"]+)" class="card js-card-item">(.*?)</a>', re.S)
_IMG_RE = re.compile(r'<img[^>]+src="([^"]+)"')
_STATUS_RE = re.compile(r'class="card-status">([^<]*)<')
_TITLE_RE = re.compile(r'class="card-title">([^<]*)<')
_PLAY_RE = re.compile(r'href="(/play/[^"]+)"[^>]*data-name="([^"]*)"')

# 站点把整页 HTML 塞进 JSON 字符串里下发（形如 href=\"\/video\/xxx.html\"），
# requests 拿到的是转义后的文本，先还原再解析，否则所有 href/class 都匹配不到。
_U_RE = re.compile(r'\\u([0-9a-fA-F]{4})')


def _unescape_html(text):
    if not text or ('\\"' not in text and '\\/' not in text):
        return text
    t = _U_RE.sub(lambda m: chr(int(m.group(1), 16)), text)
    t = t.replace('\\n', '\n').replace('\\t', '\t').replace('\\r', '\r')
    t = t.replace('\\"', '"').replace('\\/', '/').replace('\\\\', '\\')
    return t


class Spider(BaseSpider):
    def __init__(self):
        super().__init__()
        self.site = SITE
        self.session = None

    def getName(self):
        return '追影'

    def getDependence(self):
        return []

    def init(self, extend=""):
        """换域名: extend 传 新域名(如 zhuiying.vip) 或 新域名:端口"""
        if extend:
            e = str(extend).strip()
            if e:
                if '://' in e:
                    self.site = e.rstrip('/')
                else:
                    self.site = 'https://' + e
        self.session = None

    # ---------- 基础请求 ----------
    def _sess(self):
        if self.session is None:
            if requests is None:
                raise RuntimeError('缺少 requests 依赖')
            s = requests.Session()
            s.trust_env = False
            s.headers.update({
                'User-Agent': UA,
                'Referer': self.site + '/',
                'Accept': 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9',
                'Accept-Encoding': 'gzip, deflate',
            })
            self.session = s
        return self.session

    def _get(self, url, referer=None):
        last = None
        for i in range(RETRY):
            try:
                h = {}
                if referer:
                    h['Referer'] = referer
                r = self._sess().get(url, headers=h or None, timeout=TIMEOUT)
                if r.status_code == 200:
                    r.encoding = r.apparent_encoding or 'utf-8'
                    return _unescape_html(r.text)
                last = r.status_code
            except Exception as e:
                last = e
                time.sleep(1.0 * (i + 1))
        if isinstance(last, Exception):
            raise last
        return ''

    # ---------- 解析 ----------
    @staticmethod
    def _clean(text):
        if not text:
            return ''
        t = re.sub(r'<[^>]+>', '', text)
        t = t.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&quot;', '"')
        t = t.replace('&#39;', "'").replace('&lt;', '<').replace('&gt;', '>')
        return re.sub(r'\s+', ' ', t).strip()

    def _cards(self, html):
        """列表卡片 -> TVBox 条目列表"""
        out = []
        seen = set()
        for m in _CARD_RE.finditer(html or ''):
            href, block = m.group(1), m.group(2)
            slug = href.rsplit('/', 1)[-1].replace('.html', '')
            if not slug or slug in seen:
                continue
            seen.add(slug)
            img = _IMG_RE.search(block)
            st = _STATUS_RE.search(block)
            ti = _TITLE_RE.search(block)
            name = self._clean(ti.group(1)) if ti else ''
            if not name:
                a = re.search(r'alt="([^"]+)"', block)
                name = self._clean(a.group(1)) if a else slug
            out.append({
                'vod_id': slug,
                'vod_name': name,
                'vod_pic': img.group(1) if img else '',
                'vod_remarks': self._clean(st.group(1)) if st else '',
            })
        return out

    def _search_cards(self, html):
        """搜索页没有 card 类: 结果用 hero-card-thumb / list-card-thumb(带 title 属性),
        热门搜索区是 hotsearch_hot_item(标题是 "Top 1" 之类), 必须排除。"""
        rows = self._cards(html)
        if rows:
            return rows
        out, seen = [], set()
        for a in re.finditer(r'<a[^>]+href="(/video/[^"]+)"[^>]*>', html or ''):
            tag = a.group(0)
            if 'hotsearch' in tag:
                continue
            mtitle = re.search(r'title="([^"]+)"', tag)
            if not mtitle:          # 同名条目会再出一个纯文字链接, 只认带 title 的缩略图锚点
                continue
            slug = a.group(1).rsplit('/', 1)[-1].replace('.html', '')
            if not slug or slug in seen:
                continue
            seen.add(slug)
            block = (html or '')[a.start():a.start() + 700]
            img = _IMG_RE.search(block)
            remark = re.search(r'class="(?:hero-thumb-remark|list-thumb-remark|card-status)">([^<]*)<', block)
            out.append({
                'vod_id': slug,
                'vod_name': self._clean(mtitle.group(1)),
                'vod_pic': img.group(1) if img else '',
                'vod_remarks': self._clean(remark.group(1)) if remark else '',
            })
        return out

    def _detail_html(self, slug):
        return self._get(self.site + '/video/%s.html' % slug)

    # ---------- 播放解析 ----------
    def _play_config(self, html):
        """从 /play 页取 MAC_PLAY_CONFIG(JS 对象字面量, key 不带引号)"""
        if not html:
            return {}
        i = html.find('MAC_PLAY_CONFIG')
        if i < 0:
            return {}
        blob = html[i:i + 3000]
        cfg = {}
        for key in ('baseKey', 'requestUrl', 'directUrl', 'sourceType'):
            m = re.search(key + r'\s*:\s*"([^"]*)"', blob)
            if m:
                cfg[key] = m.group(1).replace('\\/', '/')
        return cfg

    def _resolve(self, slug, sid, nid):
        """play 页 -> player_api 解析 -> {jmurl, urltype}; 返回 (url, referer)"""
        play_url = self.site + '/play/%s-%s-%s.html' % (slug, sid, nid)
        cache = self.__dict__.setdefault('_rc', {})
        key = (slug, sid, nid)
        hit = cache.get(key)
        if hit and time.time() - hit[0] < 900:
            return hit[1], play_url
        html = self._get(play_url)
        cfg = self._play_config(html)
        if not cfg:
            return '', play_url
        if (cfg.get('sourceType') or '') == 'app_only':
            return '', play_url          # 站点只给自己 App 播, 网页端不下发地址
        direct = (cfg.get('directUrl') or '').strip()
        if direct.startswith('http') and 'm3u8' in direct.lower():
            return direct, play_url
        base = cfg.get('baseKey') or ''
        req_url = cfg.get('requestUrl') or ''
        if not base or not req_url:
            return '', play_url
        # player_api 偶发抽风(连抽时出现过单次空响应), 失败重签重试 2 次
        for _try in range(3):
            ts = int(time.time()) + _try
            token = hashlib.md5((base + str(ts)).encode('utf-8')).hexdigest()
            try:
                r = self._sess().post(
                    self.site + '/player_api.php',
                    data={'url': req_url, 'timestamp': ts, 'token': token},
                    headers={'Referer': play_url, 'Origin': self.site,
                             'X-Requested-With': 'XMLHttpRequest'},
                    timeout=TIMEOUT)
                if r.status_code == 200:
                    data = (r.json() or {}).get('data') or ''
                    if data:
                        raw = base64.b64decode(data[::-1]).decode('utf-8', 'ignore')
                        url = str((json.loads(raw) or {}).get('jmurl') or '')
                        if url:
                            if len(cache) > 200:
                                cache.clear()
                            cache[key] = (time.time(), url)
                            return url, play_url
            except Exception:
                pass
            time.sleep(0.4)
        return '', play_url

    # ---------- TVBox 标准接口 ----------
    def homeContent(self, filter=False):
        result = {'class': [{'type_id': t, 'type_name': n} for t, n, _ in CATS],
                  'filters': {}, 'list': []}
        try:
            html = self._get(self.site + '/vodtype/dianying.html')
            result['list'] = self._cards(html)[:40]
        except Exception:
            pass
        return result

    def homeVideoContent(self):
        try:
            html = self._get(self.site + '/vodtype/dianying.html')
            return {'list': self._cards(html)[:40]}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        tid = str(tid or 'dianying')
        route = dict((t, r) for t, _n, r in CATS).get(tid, 'dianying')
        try:
            page = max(1, int(pg))
        except (TypeError, ValueError):
            page = 1
        rows = []
        try:
            if page <= 1:
                rows = self._cards(self._get(self.site + '/vodtype/%s.html' % route))
            else:
                rows = self._cards(self._get(
                    self.site + '/vodshow/%s----------%d-.html' % (route, page)))
        except Exception:
            rows = []
        return {
            'page': page,
            'pagecount': page + 1 if rows else page,
            'limit': len(rows),
            'total': len(rows),
            'list': rows,
        }

    def detailContent(self, ids):
        slug = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        slug = str(slug or '').strip()
        if slug.startswith('http'):
            m = re.search(r'/video/([^/.?]+)', slug)
            slug = m.group(1) if m else slug
        if not slug:
            return {'list': []}
        html = self._detail_html(slug)

        def pick(pat, default=''):
            m = re.search(pat, html or '', re.S)
            return self._clean(m.group(1)) if m else default

        name = pick(r'class="detail-title">([^<]*)<') or slug
        year = pick(r'class="detail-year">\(([^)]*)\)')
        pic = ''
        m = re.search(r'og:image"\s+content="([^"]+)"', html or '')
        if m:
            pic = m.group(1)
        intro = pick(r'id="synopsisContent"[^>]*>(.*?)</div>')
        # 矩阵区: 片长 / 类型 / 制片国家地区
        area = ''
        for mv, ml in re.findall(r'class="m-val">([^<]*)<.*?class="m-lbl">([^<]*)<', html or '', re.S):
            if '地区' in ml:
                area = self._clean(mv)
        # 线路与集
        plays = _PLAY_RE.findall(html or '')
        lines, order, used = {}, [], set()
        for path, ep in plays:
            m = re.match(r'/play/([^-]+)-(\d+)-(\d+)\.html', path)
            if not m:
                continue
            sid = m.group(2)
            key = (sid, path)
            if key in used:
                continue
            used.add(key)
            if sid not in lines:
                lines[sid] = []
                order.append(sid)
            lines[sid].append('%s$%s-%s-%s' % (self._clean(ep) or ('第%s集' % m.group(3)),
                                               m.group(1), sid, m.group(3)))
        play_from, play_url = [], []
        for idx, sid in enumerate(order):
            eps = lines[sid]
            if not eps:
                continue
            play_from.append('追影线路%d' % (idx + 1))
            play_url.append('#'.join(eps))
        # 集数按集名里的编号取最大：同一集在不同线路的 nid 会错位（实测《走马上任》
        # sid=2 有 41 个 nid 但最后一集仍叫“第40集”，《凡人修仙传》sid=3 有 204 个
        # nid 而集名只到“第202集”），用条目数会虚高。集名没编号时退回条目数；
        # 综艺的“第20261201期”这种日期式编号不参与计算，仍是条目数。
        _num_vals = []
        _cnt_vals = []
        _u_cnt = {'集': 0, '期': 0}
        for _sid in order:
            _cnt_vals.append(len(lines[_sid]))
            _hit = 0
            for _ep in lines[_sid]:
                _nm = _ep.split('$')[0]
                for _u in ('集', '期'):
                    if _u in _nm:
                        _u_cnt[_u] += 1
                _m = re.search(r'第\s*(\d{1,4})\s*[集期话話回]', _nm)
                if _m:
                    _hit = max(_hit, int(_m.group(1)))
            if _hit:
                _num_vals.append(_hit)
        _unit = '期' if _u_cnt['期'] > _u_cnt['集'] else '集'
        # 口径: 集名带编号的线路取「末集号」的众数 —— 个别线路 nid 会错位
        # (《走马上任》sid=2 多一个 nid 而末集仍是第40集, 《凡人修仙传》sid=3 冒出第204集),
        # 众数能压住这类偏差; 全部线路都没有编号时(短剧常用纯数字集名、综艺用日期期号),
        # 退回「条目数最大值」, 否则算不出集数。
        _best = 0
        if _num_vals:
            _cnt = {}
            for _v in _num_vals:
                _cnt[_v] = _cnt.get(_v, 0) + 1
            _best = max(_cnt.items(), key=lambda kv: (kv[1], kv[0]))[0]
        elif _cnt_vals:
            _best = max(_cnt_vals)
        remark = ('全%d%s' % (_best, _unit)) if _best > 1 else ''
        # 以“期”为单位的(综艺/周播)集名混着“第20261201期”“会员版第2期”, 编号会明显小于
        # 实际条目(实测《现在就出发第四季》91 条只算出 8 期)。判定口径: 算出的集数不足
        # 实际条目数的八成, 就当编号不可信, 不写备注; 数量对得上(如《意外的旅程》5 条 5 期)
        # 照常写。
        if remark and _cnt_vals and _best < max(_cnt_vals) * 0.8:
            remark = ''
        vod = {
            'vod_id': slug,
            'vod_name': name,
            'vod_pic': pic,
            'vod_year': year,
            'vod_area': area,
            'vod_director': '',
            'vod_actor': '',
            'vod_content': intro,
            'vod_remarks': remark,
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }
        return {'list': [vod]}

    def searchContent(self, key, quick=False, pg=1):
        kw = str(key or '').strip()
        try:
            page = max(1, int(pg))
        except (TypeError, ValueError):
            page = 1
        if not kw:
            return {'list': [], 'page': page, 'pagecount': page, 'limit': 0, 'total': 0}
        url = self.site + '/vod/search/' + urllib.parse.quote(kw, safe='') + '.html'
        if page > 1:
            url = url[:-5] + '----------%d.html' % page
        rows = []
        try:
            rows = self._search_cards(self._get(url))
        except Exception:
            rows = []
        if not rows:
            # 兜底: 站内联想接口(只有数字 id, 不能当 slug, 仅取名字与封面做提示)
            try:
                r = self._sess().get(self.site + '/index.php/ajax/suggest',
                                     params={'mid': 1, 'wd': kw}, timeout=TIMEOUT)
                j = r.json() if r.text.strip().startswith('{') else {}
                for it in (j.get('list') or [])[:30]:
                    rows.append({
                        'vod_id': str(it.get('name') or ''),
                        'vod_name': str(it.get('name') or ''),
                        'vod_pic': str(it.get('pic') or ''),
                        'vod_remarks': str(it.get('remarks') or ''),
                    })
            except Exception:
                rows = []
        return {
            'page': page,
            'pagecount': page + 1 if rows else page,
            'limit': len(rows),
            'total': len(rows),
            'list': rows,
        }

    def playerContent(self, flag, ids, vipFlags=None, cate=None, current=None,
                      playUrl=None, url=None):
        """ids 形如 slug-sid-nid; 也兼容直接传 /play/ 路径或 m3u8 直链"""
        cand = playUrl or url or ids
        if isinstance(cand, (list, tuple)) and cand:
            cand = cand[0]
        cand = str(cand or '')
        if '$' in cand:
            cand = cand.split('$')[-1]
        cand = cand.strip()

        if cand.startswith('http') and 'm3u8' in cand.lower():
            return {'parse': 0, 'url': cand, 'playUrl': cand,
                    'header': {'User-Agent': UA, 'Referer': self.site + '/'}}

        m = re.search(r'([^-/]+)-(\d+)-(\d+)', cand)
        if not m:
            m = re.search(r'/play/([^-/]+)-(\d+)-(\d+)', cand)
        if not m:
            return {}
        slug, sid, nid = m.group(1), m.group(2), m.group(3)
        try:
            real, referer = self._resolve(slug, sid, nid)
        except Exception:
            real, referer = '', ''
        if not real:
            return {}
        return {
            'parse': 0,
            'jx': 0,
            'playUrl': '',
            'url': real,
            'header': {'User-Agent': UA, 'Referer': referer or (self.site + '/')},
        }

    def localProxy(self, param=None):
        return {'code': 0, 'url': ''}

    def isVideoFormat(self, url):
        if url:
            try:
                return api.isVideoFormat(url)
            except Exception:
                return True
        return False

    def manualVideoCheck(self):
        return 1

    def destroy(self):
        try:
            if self.session is not None:
                self.session.close()
        except Exception:
            pass
        self.session = None


if __name__ == '__main__':
    sp = Spider()
    sp.init()
    h = sp.homeContent()
    print('分类:', [(c['type_id'], c['type_name']) for c in h['class']])
    print('首页条目:', len(h['list']), '| 首条:', h['list'][0]['vod_name'] if h['list'] else '-')
    c1 = sp.categoryContent('dianying', 1)
    c2 = sp.categoryContent('dianying', 2)
    print('电影 p1:', len(c1['list']), '| p2:', len(c2['list']))
    d = sp.detailContent(['oE2d9kCYAR'])['list'][0]
    print('详情:', d['vod_name'], '| 年份', d['vod_year'], '| 备注', d['vod_remarks'],
          '| 线路', len(d['vod_play_from'].split('$$$')) if d['vod_play_from'] else 0)
    first = (d['vod_play_url'] or '').split('#')[0]
    print('首集:', first)
    p = sp.playerContent(d['vod_play_from'].split('$$$')[0] if d['vod_play_from'] else '',
                         first.split('$')[-1], [])
    print('播放:', p)
    s = sp.searchContent('流浪', False)
    print('搜索:', len(s['list']), '| 首条:', s['list'][0]['vod_name'] if s['list'] else '-')