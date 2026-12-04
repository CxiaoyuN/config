# coding=utf-8
# =============================================================
# 华视界 (huashijie.tv) —— OK影视 / TVBox Python 源
# 由 hsj9.jar 内的 com.github.catvod.spider.Huashijie 逆向还原
# =============================================================
import sys
import json
import re
import time
import urllib.parse

import requests

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object


class Spider(BaseSpider):

    def __init__(self):
        self.host = 'https://huashijie.tv'
        self.api = self.host + '/api.php'
        self.ua = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36')
        self.headers = {
            'User-Agent': self.ua,
            'Referer': self.host + '/',
            'Accept': 'application/json, text/plain, */*',
        }
        self.timeout = 15
        self._types = None
        self._types_ts = 0

    # ---------------- 基础 ----------------

    def getName(self):
        return '华视界'

    def init(self, extend=''):
        if isinstance(extend, str) and extend.strip().startswith('http'):
            self.host = extend.strip().rstrip('/')
            self.api = self.host + '/api.php'

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv|avi|ts)(\?|#|$)', url or '', re.I))

    def manualVideoCheck(self):
        return False

    def _get(self, path, params=None):
        url = path if path.startswith('http') else self.api + path
        for _ in range(2):
            try:
                r = requests.get(url, params=params, headers=self.headers, timeout=self.timeout)
                txt = r.text.strip()
                if txt.startswith('{') or txt.startswith('['):
                    js = json.loads(txt)
                    if str(js.get('code')) == '200':
                        return js
            except Exception:
                pass
            time.sleep(0.2)
        return {}

    @staticmethod
    def _s(v):
        return '' if v is None else str(v)

    def _vod(self, it):
        return {
            'vod_id': self._s(it.get('id')),
            'vod_name': self._s(it.get('name')),
            'vod_pic': self._s(it.get('pic')),
            'vod_remarks': self._s(it.get('updateInfo')),
            'vod_year': self._s(it.get('year')),
            'vod_area': self._s(it.get('area')),
            'type_name': self._s(it.get('className')),
        }

    def _vods(self, data):
        out = []
        if isinstance(data, dict):
            data = data.get('data') or data.get('list') or []
        for it in (data or []):
            if isinstance(it, dict) and it.get('id') is not None:
                out.append(self._vod(it))
        return out

    # ---------------- 首页 ----------------

    def _get_types(self):
        now = time.time()
        if self._types and now - self._types_ts < 3600:
            return self._types
        js = self._get('/v2.vod/androidtypes')
        data = js.get('data')
        self._types = data if isinstance(data, list) else []
        self._types_ts = now
        return self._types

    def homeContent(self, filter):
        classes = []
        filters = {}
        for t in self._get_types():
            tid = self._s(t.get('type_id'))
            if not tid:
                continue
            classes.append({'type_id': tid, 'type_name': self._s(t.get('type_name'))})

            def opts(items):
                lst = [{'n': '全部', 'v': ''}]
                for x in (items or []):
                    x = self._s(x)
                    if x:
                        lst.append({'n': x, 'v': x})
                return lst

            filters[tid] = [
                {'key': 'class', 'name': '类型', 'value': opts(t.get('classes'))},
                {'key': 'area', 'name': '地区', 'value': opts(t.get('areas'))},
                {'key': 'year', 'name': '年份', 'value': opts(t.get('years'))},
                {'key': 'sortby', 'name': '排序', 'value': [
                    {'n': '时间', 'v': 'updatetime'},
                    {'n': '人气', 'v': 'hits'},
                    {'n': '评分', 'v': 'score'},
                ]},
            ]
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        js = self._get('/v2.main/androidhome')
        return {'list': self._vods(js.get('data'))}

    # ---------------- 分类 ----------------

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        params = {'page': pg, 'type': tid}
        extend = extend if isinstance(extend, dict) else {}
        for k in ('class', 'area', 'year', 'sortby'):
            v = self._s(extend.get(k)).strip()
            if v:
                params[k] = v
        js = self._get('/v2.vod/androidfilter10086', params)
        videos = self._vods(js.get('data'))
        total = js.get('totalcount') or js.get('total')
        try:
            total = int(total)
        except Exception:
            total = 0
        if total > 0:
            pagecount = max(1, (total + 19) // 20)
        else:
            pagecount = pg + 1 if len(videos) >= 20 else pg
        return {
            'list': videos,
            'page': pg,
            'pagecount': pagecount,
            'limit': 20,
            'total': total if total > 0 else pagecount * 20,
        }

    # ---------------- 详情 ----------------

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = self._s(ids[0]) if ids else ''
        else:
            vid = self._s(ids)
        vid = vid.strip().split('/')[-1]
        if not vid:
            return {'list': []}

        js = self._get('/v3.vod/androiddetail2', {'vod_id': vid})
        d = js.get('data')
        if isinstance(d, list):
            d = d[0] if d else {}
        if not isinstance(d, dict) or not d:
            return {'list': []}

        play_from = self._s(d.get('vod_play_from')).strip()
        play_url = self._s(d.get('vod_play_url')).strip()
        if not play_from:
            play_from = '华视界'

        vod = {
            'vod_id': self._s(d.get('id') or vid),
            'vod_name': self._s(d.get('name')),
            'vod_pic': self._s(d.get('pic')),
            'type_name': self._s(d.get('className')),
            'vod_year': self._s(d.get('year')),
            'vod_area': self._s(d.get('area')),
            'vod_remarks': self._s(d.get('updateInfo')),
            'vod_actor': self._s(d.get('actor')),
            'vod_director': self._s(d.get('director')),
            'vod_content': re.sub(r'<[^>]+>', '', self._s(d.get('content'))).strip(),
            'vod_play_from': play_from,
            'vod_play_url': play_url,
        }
        return {'list': [vod]}

    # ---------------- 搜索 ----------------

    def searchContent(self, key, quick=False, pg='1', *args, **kwargs):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        js = self._get('/v2.vod/androidsearch10086', {'page': pg, 'wd': key})
        videos = self._vods(js.get('data'))
        total = js.get('totalcount') or js.get('total')
        try:
            total = int(total)
        except Exception:
            total = 0
        if total > 0:
            pagecount = max(1, (total + 19) // 20)
        else:
            pagecount = pg + 1 if len(videos) >= 20 else pg
        return {
            'list': videos,
            'page': pg,
            'pagecount': pagecount,
            'limit': 20,
            'total': total if total > 0 else pagecount * 20,
        }

    # ---------------- 播放 ----------------

    def playerContent(self, flag, id, vipFlags=None):
        url = self._s(id).strip()
        header = json.dumps({'user-agent': self.ua}, ensure_ascii=False)

        # 央视频（JBN_ 前缀）
        if url.startswith('JBN_'):
            pid = url[4:]
            return {
                'parse': 0,
                'url': 'https://www.yangshipin.cn/tv/home?pid=' + pid,
                'header': header,
            }

        if 'HTTP' in url.upper():
            return {'parse': 1, 'playUrl': '', 'url': url, 'header': header}

        if url.startswith('//'):
            url = 'https:' + url
        elif url.startswith('/'):
            url = self.host + url
        elif url and not url.lower().startswith('http'):
            url = self.host + '/' + url.lstrip('/')
        return {'parse': 1, 'playUrl': '', 'url': url, 'header': header}
