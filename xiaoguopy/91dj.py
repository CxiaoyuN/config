# -*- coding: utf-8 -*-
"""91短剧（91dj1.com）py 蜘蛛源。

站点是加密 JSON 接口：POST 表单 -> 返回 {"data": base64} -> AES-128-CBC 解密
-> {"status":1,"data":{...}}。TVBox 的 Python 没有 pycryptodome，所以这里
内置一份纯标准库 AES 实现，小果与 TVBox 都能跑。

适配小果 py 沙箱 / TVBox（type=3）。
"""

import base64
import json
import math
import re
import time
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

try:
    import requests
except Exception:
    requests = None

# ── 站点与接口 ────────────────────────────────────────────────────────

BASE = "https://www.91dj1.com"
API_PATH = "/api.php"
UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

API_KEY = b"2acf7e91e9864673"
API_IV = b"1c29882d3ddfcfd6"

COMMON = {
    "bundleId": "com.pwa.mater",
    "version": "1.3.2",
    "oauth_type": "web",
    "language": "zh",
    "via": "pwa",
    "oauth_id": "7d05538c4b8a5e74e82f93c0dab0163c",
    "token": "",
    "trace_id": "7d05538c4b8a5e74e82f93c0dab0163c",
}

PAGE_SIZE = 30
TIMEOUT = 15
PLAY_TIMEOUT = 12
PROBE_TIMEOUT = 4

TTL_CAT = 600
TTL_DETAIL = 1800
TTL_PLAY = 600
TTL_SEARCH = 300

CACHE_MAX = 200
_CACHE = {}


def cache_get(key):
    row = _CACHE.get(key)
    if not row:
        return None
    expire, value = row
    if time.time() > expire:
        _CACHE.pop(key, None)
        return None
    return value


def cache_put(key, value, ttl):
    if len(_CACHE) >= CACHE_MAX:
        for old in sorted(_CACHE, key=lambda k: _CACHE[k][0])[: CACHE_MAX // 4]:
            _CACHE.pop(old, None)
    _CACHE[key] = (time.time() + ttl, value)


# ── 纯标准库 AES-128-CBC 解密 ─────────────────────────────────────────

_SBOX = (
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
)

_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i

_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36)


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xff
        if hi:
            a ^= 0x1b
        b >>= 1
    return r


# InvMixColumns 的四个常系数查表，省掉每个块的乘法循环（纯 Python 下差好几倍）。
_M9 = [_gmul(x, 9) for x in range(256)]
_M11 = [_gmul(x, 11) for x in range(256)]
_M13 = [_gmul(x, 13) for x in range(256)]
_M14 = [_gmul(x, 14) for x in range(256)]


def _expand_key(key):
    nk = len(key) // 4
    nr = nk + 6
    words = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        temp = list(words[i - 1])
        if i % nk == 0:
            temp = temp[1:] + temp[:1]
            temp = [_SBOX[b] for b in temp]
            temp[0] ^= _RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            temp = [_SBOX[b] for b in temp]
        words.append([words[i - nk][j] ^ temp[j] for j in range(4)])
    flat = []
    for word in words:
        flat.extend(word)
    return flat, nr


def _decrypt_block(block, round_keys, nr):
    s = [block[i] ^ round_keys[16 * nr + i] for i in range(16)]
    for rnd in range(nr - 1, -1, -1):
        s = [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11],
             s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]
        s = [_INV_SBOX[b] for b in s]
        s = [s[i] ^ round_keys[16 * rnd + i] for i in range(16)]
        if rnd:
            out = [0] * 16
            for c in range(4):
                i = 4 * c
                a0, a1, a2, a3 = s[i], s[i + 1], s[i + 2], s[i + 3]
                out[i] = _M14[a0] ^ _M11[a1] ^ _M13[a2] ^ _M9[a3]
                out[i + 1] = _M9[a0] ^ _M14[a1] ^ _M11[a2] ^ _M13[a3]
                out[i + 2] = _M13[a0] ^ _M9[a1] ^ _M14[a2] ^ _M11[a3]
                out[i + 3] = _M11[a0] ^ _M13[a1] ^ _M9[a2] ^ _M14[a3]
            s = out
    return s


def aes_cbc_decrypt(key, iv, data):
    round_keys, nr = _expand_key(key)
    out = bytearray()
    prev = list(iv)
    for off in range(0, len(data) - 15, 16):
        block = list(data[off:off + 16])
        plain = _decrypt_block(block, round_keys, nr)
        out.extend(plain[i] ^ prev[i] for i in range(16))
        prev = block
    return bytes(out)


def _unpad(data):
    if not data:
        return data
    pad = data[-1]
    return data[:-pad] if 0 < pad <= 16 else data


# ── 网络 ──────────────────────────────────────────────────────────────

def _post(url, body, headers, timeout):
    if requests is not None:
        resp = requests.post(url, data=body, headers=headers, timeout=timeout)
        if resp.status_code != 200:
            return ""
        return resp.text
    req = urllib.request.Request(url, data=body.encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def _probe_stream(url, headers=None):
    """真下 2KB 判断直链是否可用；返回 False 时调用方仍会把地址交给播放器。"""
    merged = {
        "User-Agent": UA,
        "Referer": BASE + "/",
        "Accept-Encoding": "identity",
        "Range": "bytes=0-2047",
    }
    merged.update(headers or {})
    try:
        if requests is not None:
            resp = requests.get(url, headers=merged, timeout=PROBE_TIMEOUT, stream=True)
            if resp.status_code >= 400:
                return False
            raw = next(resp.iter_content(2048), b"")
            try:
                resp.close()
            except Exception:
                pass
        else:
            req = urllib.request.Request(url, headers=merged)
            with urllib.request.urlopen(req, timeout=PROBE_TIMEOUT) as resp:
                raw = resp.read(2048)
        return raw.startswith(b"#EXTM3U") or raw[:4] in (b"\x00\x00\x00\x18", b"ftyp")
    except Exception:
        return False


# ── 蜘蛛 ──────────────────────────────────────────────────────────────

# 接口挂掉时的兜底分类。站点自带筛选参数（theme/setting/background/recommend），
# 每个分类都能带 page 翻页；推荐位接口不认 code，不能用来做分类。
FALLBACK_CATEGORIES = [
    {"type_id": "f:recommend=1", "type_name": "最新更新"},
    {"type_id": "f:recommend=2", "type_name": "热门精选"},
    {"type_id": "f:theme=15", "type_name": "AI短剧"},
    {"type_id": "f:theme=16", "type_name": "真人短剧"},
    {"type_id": "f:theme=17", "type_name": "AI魔改"},
    {"type_id": "f:theme=18", "type_name": "AI漫剧"},
    {"type_id": "f:setting=92", "type_name": "乱伦精选"},
    {"type_id": "f:setting=94", "type_name": "穿越重生"},
    {"type_id": "f:setting=98", "type_name": "惊悚悬疑"},
    {"type_id": "rank:week", "type_name": "排行榜·周榜"},
    {"type_id": "rank:month", "type_name": "排行榜·月榜"},
    {"type_id": "urge:week", "type_name": "催更榜"},
]

# 站点筛选分组里可以当分类平铺的组；time 是发布时间窗，background 与 setting
# 语义重叠（校园 / 校园恋爱），都不适合堆到 tab 上。
FILTER_GROUPS = ("theme", "setting")


def _genre(item):
    """站点标签作题材：py 契约里只有 vod_class 会显示在卡片与详情上。"""
    tags = item.get("tags")
    if isinstance(tags, list):
        picked = [str(tag).strip() for tag in tags if str(tag).strip()]
        if picked:
            return " · ".join(picked[:2])
    return ""


def _remarks(item):
    for key in ("serialize_status_text", "update_status", "episode_status"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    count = item.get("episode_count") or item.get("episodes")
    if count:
        return "全%s集" % count
    return str(item.get("play_count_text") or "")


def _to_vod(item):
    vid = item.get("video_id") or item.get("id")
    if not vid:
        return None
    return {
        "vod_id": str(vid),
        "vod_name": str(item.get("title") or item.get("name") or "").strip(),
        "vod_pic": str(item.get("cover") or item.get("cover_img") or ""),
        "vod_remarks": _remarks(item),
        "vod_content": str(item.get("description") or "").strip(),
        "vod_class": _genre(item),
    }


class Spider(BaseSpider):
    def __init__(self):
        self.base = BASE
        self.api_url = BASE + API_PATH
        self.host = BASE
        try:
            super().__init__()
        except Exception:
            pass

    # -- 元信息 ------------------------------------------------------

    def getName(self):
        return "91短剧"

    def init(self, extend=""):
        cfg = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.strip():
            try:
                cfg = json.loads(extend)
            except ValueError:
                cfg = {}
        host = str(cfg.get("host") or "").strip()
        if host.startswith("http"):
            self.base = host.rstrip("/")
            self.host = self.base
            self.api_url = self.base + API_PATH

    def isVideoFormat(self, url):
        path = str(url or "").split("?")[0].lower()
        return path.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts"))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def destroy(self):
        _CACHE.clear()

    # -- 接口 --------------------------------------------------------

    def _api(self, path, extra=None, timeout=TIMEOUT):
        params = dict(COMMON)
        for key, value in (extra or {}).items():
            if value is not None and value != "":
                params[key] = value
        body = urllib.parse.urlencode(params)
        headers = {
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": self.base,
            "Referer": self.base + "/",
            "Accept-Encoding": "identity",
        }
        text = _post(self.api_url + path, body, headers, timeout)
        if not text:
            raise ValueError("接口无响应：%s" % path)
        try:
            envelope = json.loads(text)
        except ValueError:
            raise ValueError("接口返回不是 JSON：%s" % path)
        sealed_text = envelope.get("data")
        if not sealed_text:
            raise ValueError("接口错误：%s" % (envelope.get("msg") or "未知"))
        sealed = base64.b64decode(str(sealed_text).replace(" ", "+"))
        plain = _unpad(aes_cbc_decrypt(API_KEY, API_IV, sealed))
        try:
            result = json.loads(plain.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ValueError("接口数据解密失败：%s" % path)
        if int(result.get("status") or 0) != 1:
            raise ValueError("接口返回异常：%s" % (result.get("msg") or "未知"))
        return result.get("data") or {}

    # -- 分类 --------------------------------------------------------

    def _categories(self):
        cached = cache_get("categories")
        if cached is not None:
            return cached
        classes = []
        try:
            data = self._api("/api/theater/exploreList", {"page": 1, "limit": 1})
            filters = data.get("filters") or []
            # 推荐排序放最前，其余按站点分组（主题 / 设定 / 背景）平铺成 tab。
            for group in filters:
                if str(group.get("key") or "") != "recommend":
                    continue
                for opt in group.get("options") or []:
                    name = str(opt.get("name") or "").strip()
                    value = opt.get("value")
                    if not name or value in (None, ""):
                        continue
                    label = "最新更新" if "最新" in name else ("热门精选" if "最热" in name else name)
                    classes.append({"type_id": "f:recommend=%s" % value, "type_name": label})
            for group in filters:
                key = str(group.get("key") or "")
                if key not in FILTER_GROUPS:
                    continue
                for opt in group.get("options") or []:
                    name = str(opt.get("name") or "").strip()
                    value = opt.get("value")
                    if not name or value in (None, ""):
                        continue
                    classes.append({"type_id": "f:%s=%s" % (key, value), "type_name": name})
            classes.append({"type_id": "rank:week", "type_name": "排行榜·周榜"})
            classes.append({"type_id": "rank:month", "type_name": "排行榜·月榜"})
            classes.append({"type_id": "urge:week", "type_name": "催更榜"})
            if len(classes) <= 3:
                raise ValueError("筛选列表为空")
        except Exception:
            classes = [dict(row) for row in FALLBACK_CATEGORIES]
        cache_put("categories", classes, TTL_CAT)
        return classes

    # -- 首页 --------------------------------------------------------

    def homeContent(self, filter=False):
        return {"class": [dict(row) for row in self._categories()]}

    def homeVideoContent(self):
        cached = cache_get("home_list")
        if cached is not None:
            return {"list": cached}
        items, seen = [], set()
        try:
            home = self._api("/api/home/homePage")
            modules = (home.get("modules") or {}).get("list") or []
            for mod in modules[:3]:
                for row in (mod.get("items") or []):
                    vod = _to_vod(row)
                    if vod and vod["vod_id"] not in seen:
                        seen.add(vod["vod_id"])
                        items.append(vod)
        except Exception:
            pass
        items = items[:PAGE_SIZE]
        if items:
            cache_put("home_list", items, TTL_CAT)
        return {"list": items}

    # -- 分类列表 ----------------------------------------------------

    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = max(1, int(pg or 1))
        tid = str(tid or "")
        key = ("cat", tid, page)
        cached = cache_get(key)
        if cached is not None:
            return cached

        kind, _, value = tid.partition(":")
        total = 0
        try:
            if kind == "f":
                filter_key, _, filter_value = value.partition("=")
                if filter_key not in (("recommend",) + FILTER_GROUPS) or not filter_value:
                    raise ValueError("未知筛选参数")
                data = self._api("/api/theater/exploreList", {
                    "page": page, "limit": PAGE_SIZE, filter_key: filter_value,
                })
            elif kind == "rank":
                rank_type = value if value in ("week", "month") else "week"
                data = self._api("/api/theater/videoRank", {
                    "page": page, "limit": PAGE_SIZE, "rank_type": rank_type, "type": rank_type,
                })
            elif kind == "urge":
                data = self._api("/api/urge/rank", {"page": page, "limit": PAGE_SIZE, "period": "week"})
            else:
                data = self._api("/api/theater/exploreList", {"page": page, "limit": PAGE_SIZE})
            total = int(data.get("total") or 0)
            rows = data.get("list") or []
        except Exception:
            rows = []

        items, seen = [], set()
        for row in rows:
            vod = _to_vod(row)
            if vod and vod["vod_id"] not in seen:
                seen.add(vod["vod_id"])
                items.append(vod)

        if total:
            pagecount = max(1, int(math.ceil(total / float(PAGE_SIZE))))
        else:
            pagecount = page + 1 if len(items) >= PAGE_SIZE else page

        result = {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": PAGE_SIZE,
            "total": total or len(items),
        }
        if items:
            cache_put(key, result, TTL_CAT)
        return result

    # -- 搜索 --------------------------------------------------------

    def searchContent(self, key, quick=False, pg=1):
        page = max(1, int(pg or 1))
        word = str(key or "").strip()
        if not word:
            return {"list": [], "page": page}
        cache_key = ("search", word, page)
        cached = cache_get(cache_key)
        if cached is not None:
            return cached
        try:
            data = self._api("/api/search/result", {"keyword": word, "page": page, "limit": PAGE_SIZE})
            rows = data.get("list") or []
        except Exception:
            rows = []
        items, seen = [], set()
        for row in rows:
            vod = _to_vod(row)
            if vod and vod["vod_id"] not in seen:
                seen.add(vod["vod_id"])
                items.append(vod)
        result = {"list": items, "page": page}
        if items:
            cache_put(cache_key, result, TTL_SEARCH)
        return result

    # -- 详情 --------------------------------------------------------

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(vid or "").strip().split("|")[0]
        if not re.match(r"^\d+$", vid):
            return {"list": []}
        cache_key = ("detail", vid)
        cached = cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            data = self._api("/api/playlet/detail", {
                "video_id": int(vid), "episode_id": 0, "related_limit": 6,
            })
        except Exception:
            return {"list": []}

        episodes = data.get("episodes") or data.get("episodeAll") or []
        chapters = []
        for index, ep in enumerate(episodes):
            ep_id = ep.get("id")
            if not ep_id:
                continue
            sort = ep.get("sort") or (index + 1)
            access = ep.get("access") or {}
            title = str(ep.get("title") or "").strip() or ("第%s集" % sort)
            if access.get("can_play") is False:
                title += "（需解锁）"
            chapters.append("%s$%s|%s" % (title, vid, ep_id))
        if not chapters:
            return {"list": []}

        vod = {
            "vod_id": vid,
            "vod_name": str(data.get("title") or "").strip(),
            "vod_pic": str(data.get("cover") or ""),
            "vod_content": str(data.get("description") or "").strip(),
            "vod_remarks": _remarks(data),
            "vod_class": _genre(data),
            "vod_play_from": "91短剧",
            "vod_play_url": "#".join(chapters),
        }
        result = {"list": [vod]}
        cache_put(cache_key, result, TTL_DETAIL)
        return result

    # -- 播放 --------------------------------------------------------

    def playerContent(self, flag, id, vipFlags=None):
        video_id, ep_id = "", ""
        match = re.match(r"^\s*(\d+)\s*\|\s*(\d+)\s*$", str(id or ""))
        if match:
            video_id, ep_id = match.group(1), match.group(2)
        elif re.match(r"^\d+$", str(id or "").strip()):
            video_id = str(id).strip()

        header = json.dumps({"User-Agent": UA, "Referer": self.base + "/"}, ensure_ascii=False)
        if not video_id:
            return {"parse": 1, "url": "", "header": header}

        cache_key = ("play", video_id, ep_id)
        cached = cache_get(cache_key)
        if cached is not None:
            return dict(cached)

        try:
            if not ep_id:
                # 只给剧集 ID 时按第一集处理（外部直接调 resolve 的兼容路径）。
                detail = self._api("/api/playlet/detail", {
                    "video_id": int(video_id), "episode_id": 0, "related_limit": 1,
                })
                episodes = detail.get("episodes") or detail.get("episodeAll") or []
                if not episodes:
                    raise ValueError("分集为空")
                ep_id = str(episodes[0].get("id") or "")
            play = self._api("/api/playlet/play", {
                "video_id": int(video_id), "episode_id": int(ep_id),
            }, timeout=PLAY_TIMEOUT)
        except Exception:
            return {"parse": 1, "url": "", "header": header}

        url = str(play.get("video_url") or "").strip()
        alt = str(play.get("video_url_h265") or "").strip()
        if url and not _probe_stream(url) and alt:
            url = alt
        if not url:
            url = alt
        if not url:
            return {"parse": 1, "url": "", "header": header}

        result = {
            "parse": 0,
            "url": url,
            "header": header,
            "format": "m3u8" if ".m3u8" in url.split("?")[0] else "mp4",
        }
        cache_put(cache_key, result, TTL_PLAY)
        return dict(result)