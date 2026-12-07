import gzip
import http.client
import json
import os
import re
import ssl
import tempfile
import time
import urllib.parse
import urllib.request

try:
    import uuid as _uuid
except Exception:
    _uuid = None

try:
    from base.spider import BaseSpider
except Exception:
    try:
        from base import BaseSpider
    except Exception:
        class BaseSpider:
            pass

try:
    import requests as _requests
except Exception:
    _requests = None

BASE = 'https://aimove.click'
IMG_BASE = 'https://img.mfantasy.net'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
PAGE_SIZE = 24

FLAG_WORDS = [
    'loli', 'lolita', '幼女', '幼齿', '初中生', '小学生', '未成年',
    '未满', '萝莉', '童颜', '幼态', '处女', '小萝莉',
]


def _is_flagged(name):
    low = (name or '').lower()
    return any(w.lower() in low for w in FLAG_WORDS)


CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

CACHE = {}
CATS_TTL = 3600
_GUEST_TOKEN = [None]

# 站点对「网页访客」只发 10 金币，「App 渠道」首登额外给 50 金币。
# 带上这两个头注册，新号直接 60 金币起步（10 注册 + 50 首登），够解锁 7 集。
APP_UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
_DEVICE_ID = [None]
_STATE = [None]


def _state_file():
    name = 'aimove-state.json'
    candidates = []
    try:
        candidates.append(os.path.join(tempfile.gettempdir(), name))
    except Exception:
        pass
    try:
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), name))
    except Exception:
        pass
    candidates.append(os.path.join('.', name))
    for path in candidates:
        try:
            folder = os.path.dirname(os.path.abspath(path))
            if folder and os.path.isdir(folder):
                return path
        except Exception:
            continue
    return name


def _load_state():
    if _STATE[0] is not None:
        return _STATE[0]
    data = {}
    try:
        path = _state_file()
        if os.path.isfile(path):
            with open(path, 'r', encoding='utf-8') as fp:
                raw = json.load(fp)
            if isinstance(raw, dict):
                data = raw
    except Exception:
        data = {}
    _STATE[0] = data
    return data


def _save_state():
    if _STATE[0] is None:
        return
    try:
        path = _state_file()
        with open(path, 'w', encoding='utf-8') as fp:
            json.dump(_STATE[0], fp, ensure_ascii=False)
    except Exception:
        pass


def _device_id():
    if _DEVICE_ID[0]:
        return _DEVICE_ID[0]
    state = _load_state()
    value = str(state.get('deviceId') or '').strip()
    if not value:
        if _uuid is not None:
            value = _uuid.uuid4().hex
        else:
            value = ('%d%06d' % (int(_now()), int(_now() * 1000) % 1000000)).ljust(24, '0')
        state['deviceId'] = value
        _save_state()
    _DEVICE_ID[0] = value
    return value


def _member_headers():
    return {
        'X-Client-Platform': 'app',
        'X-Client-Device-ID': _device_id(),
    }


def _token_exp(token):
    """解 JWT 的 exp，用来判断缓存的 token 还能不能用。"""
    try:
        seg = str(token or '').split('.')[1]
        seg += '=' * (-len(seg) % 4)
        raw = json.loads(_b64decode(seg).decode('utf-8', 'replace'))
        return int(raw.get('exp') or 0)
    except Exception:
        return 0


def _b64decode(text):
    import base64
    return base64.urlsafe_b64decode(text)


def _now():
    return time.time()


def _http_via_client(url, hdr, timeout, method='GET', data=None):
    proxies = urllib.request.getproxies()
    for _hop in range(6):
        parts = urllib.parse.urlsplit(url)
        scheme = (parts.scheme or 'https').lower()
        host = parts.hostname or ''
        if not host:
            return None
        port = parts.port or (443 if scheme == 'https' else 80)
        path = urllib.parse.urlunsplit(('', '', parts.path or '/', parts.query, ''))
        proxy = None
        try:
            if not urllib.request.proxy_bypass(host):
                proxy = proxies.get(scheme)
        except Exception:
            proxy = proxies.get(scheme)
        conn = None
        try:
            if proxy:
                pp = urllib.parse.urlsplit(proxy)
                phost = pp.hostname or ''
                pport = pp.port or 8080
                if not phost:
                    return None
                if scheme == 'https':
                    conn = http.client.HTTPSConnection(phost, pport, context=CTX, timeout=timeout)
                    conn.set_tunnel(host, port)
                else:
                    conn = http.client.HTTPConnection(phost, pport, timeout=timeout)
                    path = url
            elif scheme == 'https':
                conn = http.client.HTTPSConnection(host, port, context=CTX, timeout=timeout)
            else:
                conn = http.client.HTTPConnection(host, port, timeout=timeout)
            hdrs = dict(hdr)
            hdrs['Connection'] = 'keep-alive'
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            status = resp.status
            if status in (301, 302, 303, 307, 308):
                loc = resp.headers.get('Location')
                try:
                    resp.read()
                except Exception:
                    pass
                if not loc:
                    return None
                url = urllib.parse.urljoin(url, loc)
                if status in (301, 302, 303):
                    method = 'GET'
                    data = None
                continue
            body_bytes = resp.read()
            enc = (resp.headers.get('Content-Encoding') or '').lower()
            if enc == 'gzip' or body_bytes[:2] == b'\x1f\x8b':
                try:
                    body_bytes = gzip.decompress(body_bytes)
                except Exception:
                    pass
            return (status, body_bytes.decode('utf-8', 'replace'))
        except Exception:
            return None
        finally:
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
    return None


def _http_json(url, method='GET', token=None, timeout=25):
    hdr = {
        'User-Agent': APP_UA,
        'Accept': 'application/json, text/plain, */*',
        'Referer': BASE + '/',
    }
    try:
        hdr.update(_member_headers())
    except Exception:
        pass
    if token:
        hdr['Authorization'] = 'Bearer ' + token
    for attempt in range(3):
        text = None
        if _requests is not None:
            try:
                if method == 'POST':
                    hdr2 = dict(hdr)
                    hdr2['Content-Type'] = 'application/json'
                    resp = _requests.post(url, headers=hdr2, data='{}', timeout=timeout)
                else:
                    resp = _requests.get(url, headers=hdr, timeout=timeout)
                if resp.status_code == 200:
                    text = resp.content.decode('utf-8', 'replace')
                else:
                    text = resp.content.decode('utf-8', 'replace')
                    try:
                        data = json.loads(text)
                        msg = str(data.get('message') or '')
                        raise RuntimeError('HTTP %d %s' % (resp.status_code, msg))
                    except RuntimeError:
                        raise
                    except Exception:
                        raise RuntimeError('HTTP %d' % resp.status_code)
            except RuntimeError:
                raise
            except Exception:
                text = None
        if text is None:
            try:
                if method == 'POST':
                    hdr3 = dict(hdr)
                    hdr3['Content-Type'] = 'application/json'
                    got = _http_via_client(url, hdr3, timeout, 'POST', b'{}')
                else:
                    got = _http_via_client(url, hdr, timeout, 'GET', None)
                if got is not None:
                    status, text = got
                    if status != 200:
                        try:
                            data = json.loads(text)
                            msg = str(data.get('message') or '')
                            raise RuntimeError('HTTP %d %s' % (status, msg))
                        except RuntimeError:
                            raise
                        except Exception:
                            raise RuntimeError('HTTP %d' % status)
            except RuntimeError:
                raise
            except Exception:
                text = None
        if text is None:
            try:
                if method == 'POST':
                    hdr3 = dict(hdr)
                    hdr3['Content-Type'] = 'application/json'
                    req = urllib.request.Request(url, data=b'{}', headers=hdr3, method='POST')
                else:
                    req = urllib.request.Request(url, headers=hdr)
                with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
                    raw = resp.read()
                    text = raw.decode('utf-8', 'replace')
                    if resp.status != 200:
                        try:
                            data = json.loads(text)
                            msg = str(data.get('message') or '')
                            raise RuntimeError('HTTP %d %s' % (resp.status, msg))
                        except RuntimeError:
                            raise
                        except Exception:
                            raise RuntimeError('HTTP %d' % resp.status)
            except RuntimeError:
                raise
            except Exception:
                text = None
        if text is not None:
            try:
                data = json.loads(text)
            except Exception:
                raise RuntimeError('non-JSON response')
            code = data.get('code')
            if code is not None and code != 0:
                msg = str(data.get('message') or '')
                raise RuntimeError('code %s %s' % (code, msg))
            return data
        if attempt < 2:
            try:
                time.sleep(1)
            except Exception:
                pass
    raise RuntimeError('request failed')


def _get_json(url, token=None):
    return _http_json(url, method='GET', token=token)


def _post_json(url, token=None):
    return _http_json(url, method='POST', token=token)


def _guest_token(force=False):
    """取（或注册）一个账号。

    注册要走 App 头，新号才有 60 金币（10 注册 + 50 首登）；
    token 落到本地状态文件里复用，免得每次播放都重新注册——
    同一账号的解锁记录是跟着账号走的，换号等于白解锁。
    """
    state = _load_state()
    if not force:
        if _GUEST_TOKEN[0]:
            return _GUEST_TOKEN[0]
        cached = str(state.get('token') or '').strip()
        exp = int(state.get('exp') or 0)
        if cached and (exp == 0 or exp - 60 > _now()):
            _GUEST_TOKEN[0] = cached
            return cached
    try:
        data = _post_json(BASE + '/api/member/auto/register')
    except Exception as exc:
        if cached_token():
            return cached_token()
        raise RuntimeError('注册失败：%s' % exc)
    body = (data.get('data') or {}) if isinstance(data, dict) else {}
    token = str(body.get('accessToken') or '')
    if not token:
        raise RuntimeError('auto register returned no token')
    _GUEST_TOKEN[0] = token
    state['token'] = token
    state['exp'] = _token_exp(token) or int(_now() + 12 * 3600)
    _STATE[0] = state
    _save_state()
    return token


def cached_token():
    state = _load_state()
    token = str(state.get('token') or '').strip()
    exp = int(state.get('exp') or 0)
    if token and (exp == 0 or exp - 60 > _now()):
        _GUEST_TOKEN[0] = token
        return token
    return ''


def _clear_guest_token():
    _GUEST_TOKEN[0] = None


def _balance(token):
    try:
        data = _get_json(BASE + '/api/member/me', token=token)
        return int(((data.get('data') or {}).get('pointsBalance')) or 0)
    except Exception:
        return 0


def _check_in(token):
    try:
        return _post_json(BASE + '/api/member/daily-check-in', token=token)
    except Exception:
        return None


def _claim_tasks(token):
    """把能领的免费金币都领了：签到 + 当日解锁任务。"""
    _check_in(token)
    try:
        data = _get_json(BASE + '/api/member/daily-unlock-tasks', token=token)
    except Exception:
        return 0
    tasks = ((data.get('data') or {}).get('tasks') or [])
    for task in tasks:
        if not isinstance(task, dict):
            continue
        code = str(task.get('taskCode') or '').strip()
        if not code or not task.get('completed') or task.get('rewarded'):
            continue
        try:
            _post_json(BASE + '/api/member/daily-unlock-tasks/%s/claim'
                       % urllib.parse.quote(code), token=token)
        except Exception:
            pass
    return _balance(token)


def _unlock_next(drama_id, token):
    return _post_json(BASE + '/api/member/dramas/%s/unlock' % drama_id, token=token)


def _episode_of(detail, episode_id):
    for ep in (detail.get('episodes') or []):
        if not isinstance(ep, dict):
            continue
        try:
            if str(int(ep.get('id') or 0)) == str(episode_id):
                return ep
        except Exception:
            continue
    return None


def _unlock_until(drama_id, episode_id, token):
    """解锁到目标集：站点是「按顺序一集一集解锁」，只能一集集买过去。

    返回 (detail, episode) 或 (None, None)；金币不够时抛 RuntimeError。
    """
    detail = _fetch_detail(drama_id, token=token)
    ep = _episode_of(detail, episode_id)
    if ep is None:
        return None, None
    if ep.get('videoUrl'):
        return detail, ep

    target_no = 0
    try:
        target_no = int(ep.get('episodeNo') or 0)
    except Exception:
        target_no = 0

    for _ in range(200):
        detail = _fetch_detail(drama_id, token=token)
        ep = _episode_of(detail, episode_id)
        if ep is None:
            return None, None
        if ep.get('videoUrl'):
            return detail, ep
        next_id = detail.get('nextUnlockEpisodeId')
        if not next_id:
            return detail, ep
        # 目标集之前的集都要买，买过为止
        if target_no:
            try:
                next_no = int(detail.get('nextUnlockEpisodeNo') or 0)
            except Exception:
                next_no = 0
            if next_no and next_no > target_no:
                return detail, ep
        try:
            _unlock_next(drama_id, token)
        except Exception as exc:
            msg = str(exc).lower()
            if 'insufficient' in msg or 'points' in msg:
                # 先把能领的免费金币领了再试一次
                before = _balance(token)
                after = _claim_tasks(token)
                if after > before:
                    continue
                raise RuntimeError('金币不足（当前 %d）' % after)
            if '401' in msg or 'token' in msg:
                _clear_guest_token()
                raise RuntimeError('登录态失效')
            raise
    return detail, ep


def _abs_url(raw):
    u = (raw or '').strip()
    if not u:
        return ''
    if u.startswith('http://') or u.startswith('https://'):
        return u
    if u.startswith('//'):
        return 'https:' + u
    if u.startswith('/'):
        return BASE + u
    return BASE + '/' + u


def _img_url(raw):
    u = (raw or '').strip()
    if not u:
        return ''
    if u.startswith('http://') or u.startswith('https://'):
        return u
    if u.startswith('//'):
        return 'https:' + u
    if u.startswith('/'):
        return IMG_BASE + u
    return IMG_BASE + '/' + u


def _drama_card(v):
    if not isinstance(v, dict):
        return None
    try:
        did = int(v.get('id') or 0)
    except Exception:
        return None
    if did == 0:
        return None
    title = str(v.get('title') or '').strip()
    if not title:
        return None
    cover = _img_url(str(v.get('coverUrl') or ''))
    try:
        total = int(v.get('totalEpisodes') or 0)
    except Exception:
        total = 0
    try:
        views = int(v.get('viewCount') or 0)
    except Exception:
        views = 0
    if total > 0 and views > 0:
        remark = '%d集 · %d播放' % (total, views)
    elif total > 0:
        remark = '%d集' % total
    else:
        remark = ''
    return {
        'vod_id': str(did),
        'vod_name': title,
        'vod_pic': cover,
        'vod_remarks': remark,
    }


def _paginate(items, pg):
    if pg < 1:
        pg = 1
    start = (pg - 1) * PAGE_SIZE
    total = len(items)
    if start >= total:
        return [], pg
    return items[start:min(total, start + PAGE_SIZE)], pg


def _fetch_categories():
    v = CACHE.get('cats')
    if v and _now() - v[0] < v[2]:
        return v[1]
    cats = []
    try:
        data = _get_json(BASE + '/api/dramas/categories')
        items = (data.get('data') or []) if isinstance(data, dict) else []
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                cid = int(item.get('id') or 0)
            except Exception:
                continue
            name = str(item.get('name') or '').strip()
            if cid != 0 and name and not _is_flagged(name):
                cats.append((str(cid), name))
    except Exception:
        pass
    ttl = CATS_TTL
    if len(cats) <= 1:
        ttl = 300
    if len(CACHE) > 20:
        CACHE.clear()
    CACHE['cats'] = (_now(), cats, ttl)
    return cats


def _list_all():
    data = _get_json(BASE + '/api/dramas')
    items = (data.get('data') or []) if isinstance(data, dict) else []
    return items


def _fetch_detail(drama_id, token=None):
    data = _get_json(BASE + '/api/dramas/%s' % drama_id, token=token)
    if isinstance(data, dict):
        return data.get('data') or {}
    return {}


def _find_episode(detail, episode_id):
    eps = detail.get('episodes') or []
    for ep in eps:
        if not isinstance(ep, dict):
            continue
        try:
            eid = int(ep.get('id') or 0)
        except Exception:
            continue
        if str(eid) == str(episode_id):
            return ep
    return None


def _episode_title(ep):
    try:
        no = int(ep.get('episodeNo') or 0)
    except Exception:
        no = 0
    if no > 0:
        base = '第%d集' % no
    else:
        base = str(ep.get('title') or '').strip()
    locked = not bool(ep.get('isUnlocked'))
    if locked:
        try:
            cost = int(ep.get('unlockPoints') or 0)
        except Exception:
            cost = 0
        if cost > 0:
            return '%s（%d金币）' % (base, cost)
        return '%s（未解锁）' % base
    return base


def _norm_id(ids):
    if isinstance(ids, (list, tuple)):
        return str(ids[0]) if ids else ''
    return str(ids)


def _norm_pg(pg):
    try:
        return int(pg)
    except Exception:
        try:
            return int(str(pg).strip())
        except Exception:
            return 1


def _empty_detail(vod_id):
    return {'list': [{
        'vod_id': vod_id,
        'vod_name': '',
        'vod_pic': '',
        'vod_actor': '',
        'vod_director': '',
        'vod_remarks': '',
        'vod_year': '',
        'vod_area': '',
        'vod_content': '',
        'type_name': '',
        'vod_tag': '',
        'vod_play_from': '在线播放',
        'vod_play_url': '',
        'stills': [],
    }]}


class Spider(BaseSpider):

    def getName(self):
        return '🔞新黄果短剧'

    def getDependence(self):
        return []

    def init(self, extend=None):
        pass

    def destroy(self):
        pass

    def homeContent(self, filter=False):
        cats = [{'type_id': cid, 'type_name': name}
                for cid, name in _fetch_categories()]
        return {'class': cats, 'filters': {}}

    def homeVideoContent(self):
        try:
            items = [_drama_card(v) for v in _list_all()]
            items = [c for c in items if c]
        except Exception:
            items = []
        page_items, pg = _paginate(items, 1)
        return {'list': page_items, 'page': pg, 'pagecount': 0, 'total': 0}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        tid = _norm_id(tid)
        pg = _norm_pg(pg)
        if pg < 1:
            pg = 1
        for cid, name in _fetch_categories():
            if cid == tid and _is_flagged(name):
                return {'list': [], 'page': pg, 'pagecount': 0, 'total': 0}
        try:
            if not tid or tid == 'all':
                url = BASE + '/api/dramas'
            elif tid.isdigit():
                url = BASE + '/api/dramas?categoryId=' + tid
            else:
                url = BASE + '/api/dramas'
            data = _get_json(url)
            raw = (data.get('data') or []) if isinstance(data, dict) else []
            items = [c for c in [_drama_card(v) for v in raw] if c]
        except Exception:
            items = []
        page_items, pg = _paginate(items, pg)
        return {'list': page_items, 'page': pg, 'pagecount': 0, 'total': 0}

    def detailContent(self, ids):
        raw = _norm_id(ids)
        nid = ''.join([ch for ch in raw if ch.isdigit()])
        if not nid:
            return _empty_detail(raw)
        try:
            data = _fetch_detail(nid)
        except Exception:
            return _empty_detail(nid)
        title = str(data.get('title') or '').strip()
        if not title:
            return _empty_detail(nid)
        cover = _img_url(str(data.get('coverUrl') or ''))
        synopsis = str(data.get('intro') or '').strip()
        try:
            total = int(data.get('totalEpisodes') or 0)
        except Exception:
            total = 0
        try:
            views = int(data.get('viewCount') or 0)
        except Exception:
            views = 0
        if total > 0 and views > 0:
            remark = '%d集 · %d播放' % (total, views)
        elif total > 0:
            remark = '%d集' % total
        else:
            remark = ''
        plays = []
        eps = data.get('episodes') or []
        for ep in eps:
            if not isinstance(ep, dict):
                continue
            try:
                eid = int(ep.get('id') or 0)
            except Exception:
                continue
            if eid == 0:
                continue
            plays.append('%s$aimove:%s:%d' % (_episode_title(ep), nid, eid))
        return {'list': [{
            'vod_id': nid,
            'vod_name': title,
            'vod_pic': cover,
            'vod_actor': '',
            'vod_director': '',
            'vod_remarks': remark,
            'vod_year': '',
            'vod_area': '',
            'vod_content': synopsis,
            'type_name': '',
            'vod_tag': '',
            'vod_play_from': '在线播放',
            'vod_play_url': '#'.join(plays),
            'stills': [],
        }]}

    def searchContent(self, key, quick=False, pg=1):
        pg = _norm_pg(pg)
        if pg < 1:
            pg = 1
        needle = str(key or '').strip().lower()
        try:
            raw = _list_all()
        except Exception:
            raw = []
        items = []
        for v in raw:
            if not isinstance(v, dict):
                continue
            title = str(v.get('title') or '')
            if needle and needle not in title.lower():
                continue
            card = _drama_card(v)
            if card:
                items.append(card)
        page_items, pg = _paginate(items, pg)
        return {'list': page_items, 'page': pg, 'pagecount': 0, 'total': 0}

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or '')
        if '$' in raw:
            raw = raw.split('$', 1)[1]
        if raw.startswith('aimove:'):
            raw = raw.split(':', 1)[1].strip()
        header = {'User-Agent': UA, 'Referer': BASE + '/'}
        if raw.startswith('http'):
            return {'parse': 0, 'playUrl': raw, 'url': raw, 'header': header}
        parts = raw.split(':')
        if len(parts) != 2:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        drama_id, episode_id = parts[0].strip(), parts[1].strip()
        if not drama_id or not episode_id:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        try:
            detail = _fetch_detail(drama_id)
        except Exception:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        ep = _find_episode(detail, episode_id)
        if ep is None:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        url = _abs_url(str(ep.get('videoUrl') or ''))
        if url:
            return {'parse': 0, 'playUrl': url, 'url': url, 'header': header}

        # 锁定集：拿（或注册）账号 -> 领免费金币 -> 按顺序解锁到目标集
        try:
            token = _guest_token()
        except Exception:
            token = cached_token()
        if not token:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        _claim_tasks(token)
        try:
            detail, ep = _unlock_until(drama_id, episode_id, token)
        except Exception:
            # token 过期/失效时换一个新号再试一次
            _clear_guest_token()
            try:
                _guest_token(force=True)
                _claim_tasks(_GUEST_TOKEN[0] or '')
                detail, ep = _unlock_until(drama_id, episode_id, _GUEST_TOKEN[0] or '')
            except Exception:
                return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        if ep is None:
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}
        url = _abs_url(str(ep.get('videoUrl') or ''))
        if url:
            return {'parse': 0, 'playUrl': url, 'url': url, 'header': header}
        return {'parse': 0, 'playUrl': '', 'url': '', 'header': {}}

    def localProxy(self, param):
        return [404, 'text/plain', b'', {}]

    def isVideoFormat(self, url):
        u = str(url or '').lower().split('?')[0]
        return u.endswith(('.m3u8', '.mp4', '.mkv', '.webm', '.flv', '.ts'))

    def manualVideoCheck(self):
        return True

    def action(self, action, params=None):
        return {'code': 0, 'msg': 'ok'}
