# -*- coding: utf-8 -*-
"""Nice.AV仓库（nv06.cc）py 蜘蛛源。

站点结构：nv06.cc 是一个安全跳转页，3 秒后 window.location 跳到真实域名
（nice020.hair 系列，punycode）。真实站是自研模板（Templates/A1）：

  /list/<来源>/index.html        某来源第 1 页
  /list/<来源>/<n>.html          第 n 页
  /play/<来源>/<番号>.html       详情 + 播放页，内嵌 iframe 播放器
  /?m=search&k=<关键词>          全站搜索

播放页本身没有直链，要进 iframe 播放器再解析，且每个来源的实现都不一样：
  Play.php        uu 参数直接是 m3u8，或页面里的 initialUrl
  91Pornplay.php  initialUrl 是站点签名的 m3u8（ts/sign，短时有效）
  17cplay.php     LibraryPlayer.mount({"routes":[...]}) 给多条 CDN 线路
  Missplay.php    playurls 里是各清晰度直链
  Av18play.php    uu 是 base64 JSON，里面 sources 指向第三方 play.php
  AvDB_V3Player   playurls 指向 token 取流接口（上游常 502）

所以统一做：取播放页 -> iframe -> 播放器页 -> 收集所有候选直链 -> 逐个探活。
全部失败时按「同番号」换一个来源再试（17cuk / miss 的 slug 就是番号）。

适配小果 py 沙箱 / TVBox（type=3），只依赖标准库。
"""

import base64
import gzip
import html as _html
import json
import re
import time
import urllib.parse
import urllib.request
import zlib

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

try:
    import requests
except Exception:
    requests = None

# ── 站点 ──────────────────────────────────────────────────────────────

FRONT = "https://nv06.cc"                     # 会 302/JS 跳到真实域名
FALLBACK_HOST = (
    "https://xn--cdn1204-1niceavscom-e583ar93cqt4a7p3j.nice020.hair"
)

UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

# 站点首页列出的「已加入的來源」。sm 列表为空、Magnets / Bus 只有磁力链，
# 这三个不放进分类，免得出现点进去啥也播不了的 tab。
CATEGORY_PAIRS = [
    ("AvDB", "AvDB仓库"),
    ("17cuk", "新无码仓"),
    ("miss", "X研究所"),
    ("Porn91", "91Porn"),
    ("Xvideos", "Xvideos"),
    ("Xnxx", "Xnxx"),
    ("xingba", "杏吧资源"),
    ("naizi", "大奶资源"),
    ("yutu", "玉兔资源"),
    ("bp", "白嫖资源"),
    ("lj", "辣椒资源"),
    ("new2", "奶香资源"),
    ("new3", "森林资源"),
    ("msv", "少女资源"),
    ("ysj", "淫水资源"),
    ("xne", "香奶资源"),
    ("hav", "黄片资源"),
    ("lb", "乐播资源"),
    ("fh", "番号资源"),
    ("new4", "155资源"),
    ("jkun", "Jkun资源"),
    ("AV18", "AV18"),
]

CATEGORIES = [{"type_id": slug, "type_name": name} for slug, name in CATEGORY_PAIRS]

# 播放失败时按番号换源再试（这两个源的 slug 就是番号本身）。
FALLBACK_SLUGS = ("17cuk", "miss", "AvDB")

HOME_SLUG = "AvDB"

# ── 超时与缓存 ────────────────────────────────────────────────────────

PAGE_TIMEOUT = 15
PLAY_TIMEOUT = 12
PROBE_TIMEOUT = 4
HOST_TIMEOUT = 10

TTL_HOST = 21600
TTL_CAT = 1800
TTL_DETAIL = 3600
TTL_SEARCH = 600
TTL_PLAY = 600

CACHE_MAX = 200

_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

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


def _decode(raw, content_type=""):
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if m:
        try:
            return raw.decode(m.group(1), "ignore")
        except Exception:
            pass
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def _ungzip(raw, encoding):
    encoding = (encoding or "").lower()
    if "gzip" in encoding:
        try:
            return gzip.decompress(raw)
        except Exception:
            return raw
    if "deflate" in encoding:
        try:
            return zlib.decompress(raw)
        except zlib.error:
            try:
                return zlib.decompress(raw, -zlib.MAX_WBITS)
            except Exception:
                return raw
    return raw


def fetch_bytes(url, headers=None, timeout=PAGE_TIMEOUT, limit=0):
    """GET 二进制；limit>0 只读前 limit 字节（探活用）。失败返回 b""。"""
    merged = dict(_HEADERS)
    if headers:
        merged.update(headers)
    if not limit:
        merged.setdefault("Accept-Encoding", "gzip, deflate")
    try:
        if requests is not None:
            resp = requests.get(url, headers=merged, timeout=timeout, stream=bool(limit))
            if resp.status_code != 200:
                return b""
            if not limit:
                return _ungzip(resp.content, resp.headers.get("Content-Encoding"))
            chunks, got = [], 0
            for chunk in resp.iter_content(8192):
                chunks.append(chunk)
                got += len(chunk)
                if got >= limit:
                    break
            try:
                resp.close()
            except Exception:
                pass
            return b"".join(chunks)[:limit]

        req = urllib.request.Request(url, headers=merged)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(limit) if limit else resp.read()
            encoding = resp.headers.get("Content-Encoding") or ""
        return _ungzip(raw, encoding)
    except Exception:
        return b""


def fetch(url, headers=None, timeout=PAGE_TIMEOUT):
    """GET 一个页面，返回文本；失败返回空串。"""
    merged = dict(_HEADERS)
    if headers:
        merged.update(headers)
    merged.setdefault("Accept-Encoding", "gzip, deflate")
    try:
        if requests is not None:
            resp = requests.get(url, headers=merged, timeout=timeout)
            if resp.status_code != 200:
                return ""
            raw = _ungzip(resp.content, resp.headers.get("Content-Encoding"))
            return _decode(raw, resp.headers.get("Content-Type") or "")
        req = urllib.request.Request(url, headers=merged)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            content_type = resp.headers.get("Content-Type") or ""
            encoding = resp.headers.get("Content-Encoding") or ""
        return _decode(_ungzip(raw, encoding), content_type)
    except Exception:
        return ""


def abs_url(url, base=None):
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return urllib.parse.urljoin(base or FRONT, url)


def pick(pattern, text, group=1, flags=re.S):
    m = re.search(pattern, text or "", flags)
    return (m.group(group) or "").strip() if m else ""


def strip_tags(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = _html.unescape(text)
    text = re.sub(r"&nbsp;", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def probe_media(url, headers=None, timeout=PROBE_TIMEOUT):
    """真下 2KB 判断地址能不能播。"""
    if not url or url.startswith("magnet:"):
        return False
    raw = fetch_bytes(url, headers=headers, timeout=timeout, limit=2048)
    if not raw:
        return False
    head = raw[:16]
    if head.startswith(b"#EXTM3U"):
        return True
    if head.startswith((b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"RIFF")):
        return False
    if head.lstrip()[:1] == b"<":
        return False
    # mp4 / ts 之类的二进制流也认
    return head[4:8] != b"ftyp" and len(raw) > 32 and not head.startswith(b"{[")


# ── 蜘蛛 ──────────────────────────────────────────────────────────────

class Spider(BaseSpider):
    def __init__(self):
        self.host = FALLBACK_HOST
        try:
            super().__init__()
        except Exception:
            pass

    def getName(self):
        return "Nice仓库"

    def init(self, extend=""):
        cfg = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.strip():
            try:
                cfg = json.loads(extend)
            except ValueError:
                cfg = {}
        host = str(cfg.get("host") or "").strip()
        if host.startswith("http"):
            # 显式指定就听它的，不再被 nv06.cc 的跳转覆盖。
            self.host = host.rstrip("/")
            cache_put("host", self.host, TTL_HOST)
        elif cfg.get("resolve", True) is not False:
            self._site()

    def isVideoFormat(self, url):
        path = str(url or "").split("?")[0].lower()
        return path.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts"))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def destroy(self):
        _CACHE.clear()

    # -- 首页 --------------------------------------------------------

    def homeContent(self, filter=False):
        return {"class": [dict(row) for row in CATEGORIES]}

    def homeVideoContent(self):
        try:
            result = self.categoryContent(HOME_SLUG, 1)
            return {"list": result.get("list") or []}
        except Exception:
            return {"list": []}

    # -- 分类列表 ----------------------------------------------------

    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = max(1, int(pg or 1))
        slug = str(tid or "").strip() or HOME_SLUG
        key = ("cat", slug, page)
        cached = cache_get(key)
        if cached is not None:
            return cached

        site = self._site()
        if page <= 1:
            url = "%s/list/%s/index.html" % (site, urllib.parse.quote(slug))
            html = fetch(url, headers={"Referer": site + "/"})
        else:
            # 分页形如 /list/<来源>/<tab>/<n>.html，tab 各来源不同，
            # 第一次翻页时从首页的 pager 里学出来并缓存。
            tpl = cache_get(("pager", slug))
            if not tpl:
                first = fetch(
                    "%s/list/%s/index.html" % (site, urllib.parse.quote(slug)),
                    headers={"Referer": site + "/"},
                )
                tpl = self._pager_template(first, slug)
                if tpl:
                    cache_put(("pager", slug), tpl, TTL_CAT)
            if tpl:
                url = site + (tpl % page)
            else:
                url = "%s/list/%s/%d.html" % (site, urllib.parse.quote(slug), page)
            html = fetch(url, headers={"Referer": site + "/"})

        if not html:
            # 缓存的域名可能刚失效：回 nv06.cc 重新问一次再试。
            site = self._site(force=True)
            url = "%s/list/%s/index.html" % (site, urllib.parse.quote(slug))
            html = fetch(url, headers={"Referer": site + "/"})
        if not html:
            return {"list": [], "page": page, "pagecount": page}

        items = self._parse_items(html, slug)
        pagecount = self._pagecount(html, page)
        result = {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": len(items) or 20,
            "total": (len(items) or 20) * pagecount,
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
        if page > 1:
            # 站点搜索只有一页（Pages 1 / 1），别重复请求。
            return {"list": [], "page": page}

        cache_key = ("search", word)
        cached = cache_get(cache_key)
        if cached is not None:
            return cached

        site = self._site()
        url = "%s/?m=search&k=%s" % (site, urllib.parse.quote(word))
        html = fetch(url, headers={"Referer": site + "/"})
        if not html:
            return {"list": [], "page": page}

        items = self._parse_items(html, "")
        result = {"list": items, "page": page}
        if items:
            cache_put(cache_key, result, TTL_SEARCH)
        return result

    # -- 详情 --------------------------------------------------------

    def detailContent(self, ids):
        vod_id = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        vod_id = str(vod_id).strip()
        if not vod_id:
            return {"list": []}

        cache_key = ("detail", vod_id)
        cached = cache_get(cache_key)
        if cached is not None:
            return cached

        site = self._site()
        html = fetch(
            "%s/play/%s.html" % (site, urllib.parse.quote(vod_id)),
            headers={"Referer": site + "/"},
        )
        if not html:
            site = self._site(force=True)
            html = fetch(
                "%s/play/%s.html" % (site, urllib.parse.quote(vod_id)),
                headers={"Referer": site + "/"},
            )
        if not html:
            return {"list": []}

        title = strip_tags(pick(r'<h1[^>]*class="playtit"[^>]*>(.*?)</h1>', html))
        if not title:
            title = strip_tags(pick(r"<h1[^>]*>(.*?)</h1>", html)) or vod_id

        chips = [
            strip_tags(x)
            for x in re.findall(
                r'<span[^>]*class="detail-chip"[^>]*>(.*?)</span>', html, re.S
            )
        ]
        tags = [
            strip_tags(x)
            for x in re.findall(
                r'<a[^>]*class="detail-chip"[^>]*>(.*?)</a>', html, re.S
            )
        ]
        content = " | ".join([c for c in chips + tags if c])

        play_id = vod_id
        vod = {
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": "",
            "vod_year": pick(r"(\d{4})-\d{2}-\d{2}", " ".join(chips)),
            "vod_area": "",
            "vod_actor": "",
            "vod_director": strip_tags(pick(r"导演：([^<]+)<", " ".join(tags))),
            "vod_content": content,
            "vod_remarks": "",
            "type_name": "",
            "vod_play_from": "默认",
            "vod_play_url": "播放$%s" % play_id,
        }
        result = {"list": [vod]}
        cache_put(cache_key, result, TTL_DETAIL)
        return result

    # -- 播放 --------------------------------------------------------

    def playerContent(self, flag, id, vipFlags=None):
        play_id = str(id or "").strip()
        site = self._site()
        header = json.dumps(
            {"User-Agent": UA, "Referer": site + "/"}, ensure_ascii=False
        )
        if not play_id:
            return {"parse": 0, "url": "", "header": header}
        if play_id.startswith("magnet:"):
            return {"parse": 0, "url": play_id, "header": header}

        cache_key = ("play", play_id)
        cached = cache_get(cache_key)
        if cached is not None:
            return cached

        direct, kind, verified = self._resolve(play_id)

        if not verified:
            # 换同番号的其它来源再试（AvDB 的取流接口常年 502）。
            guess, guess_kind = direct, kind
            code = play_id.split("/")[-1]
            cur = play_id.split("/")[0]
            if code and not code.isdigit():
                for slug in FALLBACK_SLUGS:
                    if slug == cur:
                        continue
                    alt_url, alt_kind, alt_ok = self._resolve("%s/%s" % (slug, code))
                    if alt_ok:
                        direct, kind, verified = alt_url, alt_kind, True
                        break
            if not verified:
                # 都没探活成功：把最接近的候选交回去，有的壳自己会重试。
                direct, kind = guess, guess_kind

        if direct and kind == "m3u8":
            result = {
                "parse": 0,
                "url": direct,
                "header": header,
                "format": "m3u8",
            }
            if verified:
                cache_put(cache_key, result, TTL_PLAY)
            return result
        if direct:
            return {"parse": 0, "url": direct, "header": header}

        # 实在拿不到：TVBox 能交给嗅探，小果会黑屏，属降级。
        return {"parse": 1, "url": "%s/play/%s.html" % (site, play_id), "header": header}

    # -- 站点解析 ----------------------------------------------------

    def _site(self, force=False):
        """跟随 nv06.cc 的跳转，解析出真实站点域名。

        站点主域是轮换的（-1nice / -2nice …），所以每次都从 nv06.cc 现问，
        缓存 6 小时；force=True 时无视缓存重新问一次。
        """
        if not force:
            cached = cache_get("host")
            if cached:
                self.host = cached
                return cached

        base = self.host or FALLBACK_HOST
        host = ""
        for front in (FRONT, "https://www.nv06.cc/", FALLBACK_HOST):
            home = fetch(front, timeout=HOST_TIMEOUT)
            if not home:
                continue
            target = pick(r'window\.location\.href\s*=\s*"([^"]+)"', home) or pick(
                r'class="jump-btn"[^>]+href="([^"]+)"', home
            )
            if target:
                parsed = urllib.parse.urlparse(_html.unescape(target))
                if parsed.scheme and parsed.netloc:
                    host = "%s://%s" % (parsed.scheme, parsed.netloc)
                    break
            # 没跳转页说明这个域本身就是站（或已跳到站），直接用它。
            parsed = urllib.parse.urlparse(front)
            if parsed.scheme and parsed.netloc:
                host = "%s://%s" % (parsed.scheme, parsed.netloc)
                break

        if not host:
            # nv06.cc 也连不上：退回已知域名，至少还能试一次。
            host = base if base.startswith("http") else FALLBACK_HOST

        cache_put("host", host, TTL_HOST)
        self.host = host
        return host

    def _parse_items(self, html, slug):
        items = []
        seen = set()
        # <li><a href="/play/<来源>/<番号>.html"><img data-original=".."/><span class="vodtime">..</span><span class="vodname">..</span></a></li>
        for block in re.findall(
            r'<li>\s*<a href="(/play/[^"]+\.html)"[^>]*>(.*?)</a>', html, re.S
        )[:60]:
            href, inner = block
            parts = [p for p in href.strip("/").split("/") if p]
            if len(parts) < 3:
                continue
            vod_id = "%s/%s" % (parts[1], parts[-1][:-5])
            if vod_id in seen:
                continue
            seen.add(vod_id)
            name = strip_tags(pick(r'class="vodname"[^>]*>(.*?)</span>', inner))
            if not name:
                name = strip_tags(inner)
            pic = _html.unescape(
                pick(r'data-original="([^"]+)"', inner)
                or pick(r'<img[^>]+src="([^"]+)"', inner)
            )
            if not name:
                continue
            items.append(
                {
                    "vod_id": vod_id,
                    "vod_name": name,
                    "vod_pic": pic,
                    "vod_remarks": strip_tags(
                        pick(r'class="vodtime"[^>]*>(.*?)</span>', inner)
                    ),
                }
            )
        return items

    def _pager_template(self, html, slug):
        """从分页条里学出「/list/<来源>/<tab>/%d.html」这个模板。"""
        m = re.search(
            r'href="(/list/%s/([^/"]+)/(\d+)\.html)"' % re.escape(slug),
            html or "",
        )
        if m:
            return "/list/%s/%s/%%d.html" % (slug, m.group(2))
        return ""

    def _pagecount(self, html, page):
        m = re.search(r"Pages\s*\d+\s*/\s*(\d+)", html or "")
        if m:
            return max(page, int(m.group(1)))
        return page

    def _resolve(self, play_id):
        """播放页 -> iframe -> 播放器页 -> 候选直链，返回 (url, kind, verified)。"""
        site = self._site()
        page_url = "%s/play/%s.html" % (site, urllib.parse.quote(play_id))
        html = fetch(page_url, headers={"Referer": site + "/"}, timeout=PLAY_TIMEOUT)
        if not html:
            return "", "", False

        magnets = re.findall(r'magnet:\?[^"\'\s<]+', html)
        m = re.search(r'<iframe[^>]+src="([^"]+)"', html)
        if not m:
            if magnets:
                return _html.unescape(magnets[0]), "magnet", False
            return "", "", False

        player_url = abs_url(
            _html.unescape(m.group(1)).replace("&amp;", "&"), site
        )
        query = urllib.parse.parse_qs(urllib.parse.urlparse(player_url).query)
        uu = (query.get("uu") or [""])[0]

        candidates = []
        if uu.startswith("http") and ".m3u8" in uu:
            candidates.append(uu)

        player_html = fetch(
            player_url, headers={"Referer": page_url}, timeout=PLAY_TIMEOUT
        )
        candidates.extend(self._candidates(player_html, site, uu))

        seen = set()
        ordered = []
        for c in candidates:
            if c and c not in seen:
                seen.add(c)
                ordered.append(c)

        for c in ordered:
            if probe_media(c, headers={"Referer": player_url}):
                return c, "m3u8", True
        if ordered:
            return ordered[0], "m3u8", False
        return "", "", False

    def _candidates(self, player_html, site, uu):
        out = []
        if not player_html:
            return out

        # 1) initialUrl = "..."（Play.php / 91Pornplay.php）
        init = pick(r'initialUrl\s*=\s*"([^"]+)"', player_html)
        if init:
            out.append(abs_url(_html.unescape(init), site))

        # 2) LibraryPlayer.mount({... "routes":[{"name":..,"url":..}]})
        for u in re.findall(r'"url"\s*:\s*"(https?://[^"]+?\.m3u8[^"]*)"', player_html):
            out.append(u)

        # 3) playurls = [...]（Missplay 直链 / AvDB token 接口）
        m = re.search(r"var\s+playurls\s*=\s*(\[.*?\]);", player_html, re.S)
        if m:
            try:
                rows = json.loads(m.group(1))
            except ValueError:
                rows = []
            for row in rows:
                u = str((row or {}).get("url") or "").strip()
                if not u:
                    continue
                u = abs_url(u, site)
                # 直链直接用；token 接口先塞进去，探活时 302 会跟到底。
                out.append(u)

        # 4) AV18：uu 是 base64 JSON，sources 指向第三方 play.php
        if uu and not uu.startswith("http") and len(uu) > 24:
            try:
                pad = "=" * (-len(uu) % 4)
                info = json.loads(
                    base64.urlsafe_b64decode(uu + pad).decode("utf-8", "ignore")
                )
            except Exception:
                info = {}
            if isinstance(info, dict):
                for row in (info.get("sources") or [])[:2]:
                    src = str((row or {}).get("url") or "").strip()
                    if not src.startswith("http"):
                        continue
                    page = fetch(src, headers={"Referer": site + "/"}, timeout=PLAY_TIMEOUT)
                    for u in re.findall(r"src:\s*'([^']+?\.m3u8[^']*)'", page):
                        out.append(u)
                    for u in re.findall(r'(https?://[^"\'\s<>]+?\.m3u8[^"\'\s<>]*)', page):
                        out.append(u)

        # 5) 兜底：播放器页里任何 m3u8
        for u in re.findall(r'(https?://[^"\'\s<>]+?\.m3u8[^"\'\s<>]*)', player_html):
            out.append(_html.unescape(u))

        return out
