# -*- coding: utf-8 -*-
"""Qinav 蜘蛛源（小果影视 py 沙箱）。

站点结构（探测于 2026-12）：
    首页/最新： /new.html           列表项 <a href="/video/{id}.html">
    分类第1页： /site/{站}/{分类}.html
    分类第N页： /site/{站}/{分类}-{N}.html
    详情：      /video/{id}.html      h1 / og:image / div.des
    播放：      /embed/{id}.html      内嵌 const url = '...m3u8'
    搜索：      POST /?module=tags&action=keyword  (keyword=xxx)
               结果分页 /tags/{tagid}-{N}.html

数据格式：$$$ 分线路，# 分集，$ 分「标题/编号」。
"""

import json
import re
import time
import urllib.parse

try:
    import requests
except ImportError:  # 宿主会提供 stub
    requests = None

# ── 站点配置 ──────────────────────────────────────────────────────────

BASE = "https://www.qinav.com"
UA = (
    "Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)

# 站点真实分类（首页顶部导航，站 7）。不要写「全部」：应用会自动插入。
CATEGORIES = [
    {"type_id": "7/20", "type_name": "精品推荐"},
    {"type_id": "7/22", "type_name": "国产色情"},
    {"type_id": "7/23", "type_name": "主播直播"},
    {"type_id": "7/24", "type_name": "亚洲无码"},
    {"type_id": "7/25", "type_name": "亚洲有码"},
    {"type_id": "7/26", "type_name": "中文字幕"},
    {"type_id": "7/27", "type_name": "巨乳美乳"},
    {"type_id": "7/28", "type_name": "人妻熟女"},
    {"type_id": "7/29", "type_name": "强奸乱伦"},
    {"type_id": "7/30", "type_name": "欧美精品"},
    {"type_id": "7/31", "type_name": "萝莉少女"},
    {"type_id": "7/32", "type_name": "伦理三级"},
    {"type_id": "7/33", "type_name": "成人动漫"},
    {"type_id": "7/34", "type_name": "自拍偷拍"},
    {"type_id": "7/35", "type_name": "制服丝袜"},
    {"type_id": "7/36", "type_name": "口交颜射"},
    {"type_id": "7/37", "type_name": "日本精品"},
    {"type_id": "7/38", "type_name": "Cosplay"},
    {"type_id": "7/39", "type_name": "素人自拍"},
    {"type_id": "7/40", "type_name": "台湾辣妹"},
    {"type_id": "7/41", "type_name": "韩国御姐"},
    {"type_id": "7/42", "type_name": "唯美港姐"},
    {"type_id": "7/43", "type_name": "东南亚AV"},
    {"type_id": "7/44", "type_name": "欺辱凌辱"},
    {"type_id": "7/45", "type_name": "剧情介绍"},
    {"type_id": "7/46", "type_name": "多人多P"},
    {"type_id": "7/47", "type_name": "91探花"},
    {"type_id": "7/48", "type_name": "网红流出"},
    {"type_id": "7/49", "type_name": "野外露出"},
    {"type_id": "7/50", "type_name": "古装扮演"},
    {"type_id": "7/51", "type_name": "女优系列"},
    {"type_id": "7/52", "type_name": "可爱学生"},
    {"type_id": "7/53", "type_name": "风情旗袍"},
    {"type_id": "7/54", "type_name": "兽耳系列"},
    {"type_id": "7/55", "type_name": "瑜伽裤"},
    {"type_id": "7/56", "type_name": "闷骚护士"},
    {"type_id": "7/58", "type_name": "网曝门"},
    {"type_id": "7/59", "type_name": "传媒出品"},
    {"type_id": "7/60", "type_name": "女同性恋"},
    {"type_id": "7/61", "type_name": "男同性恋"},
    {"type_id": "7/63", "type_name": "恋腿狂魔"},
]

# ── 通用工具 ──────────────────────────────────────────────────────────

_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    # 不要伪造 sec-ch-ua / Sec-Fetch-*：requests 的 OpenSSL TLS 指纹与 Chrome
    # 不一致，Cloudflare 检测到矛盾会直接返回 JS 挑战页（实测 7KB 死页）。
}

# Cloudflare 频率风控会直接丢弃 TCP 连接（ConnectTimeout）或返回挑战页。
# 对策：复用 Session 走 keep-alive 减少握手、指数退避重试、识别挑战页。
_CHALLENGE_MARKERS = (
    "Just a moment",
    "cf-browser-verification",
    "cf_chl_opt",
    "__cf_chl",
    "Attention Required",
    "cf-error-details",
    "<title>Just a moment...</title>",
)

_session = None


def _get_session():
    """复用一个 requests.Session：keep-alive 复用 TCP，降低 Cloudflare 握手风控。"""
    global _session
    if _session is None and requests is not None:
        _session = requests.Session()
        _session.headers.update({"Connection": "keep-alive"})
    return _session


def _is_challenge(text):
    """识别 Cloudflare 挑战页 / 拦截页。"""
    if not text or len(text) > 20000:
        return False
    head = text[:4000]
    return any(marker in head for marker in _CHALLENGE_MARKERS)

# 列表项：<a title="" href="/video/{id}.html"><li class="image"><img ... img="封面">
#         <span class="note">时长</span>...</li><li class="title">标题</li></a>
_ITEM_RE = re.compile(
    r'(?s)<a title="" href="/video/(\d+)\.html">\s*'
    r'<li class="image">\s*'
    r'<img[^>]*?\bimg="([^"]+)"[^>]*>\s*'
    r'<span class="time"></span>\s*'
    r'<span class="note">([^<]*)</span>.*?'
    r'<li class="title">([^<]*)</li>'
)


def _decode(raw):
    if isinstance(raw, str):
        return raw
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "ignore")


def fetch(url, headers=None, timeout=15, retries=2):
    """GET 页面，返回文本（UTF-8）；失败返回空串。

    带 Cloudflare 对抗：Session 复用、退避重试、挑战页识别。
    """
    merged = dict(_HEADERS)
    if headers:
        merged.update(headers)
    for attempt in range(retries + 1):
        try:
            if requests is not None:
                sess = _get_session()
                resp = sess.get(url, headers=merged, timeout=timeout)
                if resp.status_code in (403, 429, 503, 520, 521, 522, 524):
                    if attempt < retries:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    return ""
                if resp.status_code != 200:
                    return ""
                resp.encoding = "utf-8"
                text = resp.text
                if _is_challenge(text):
                    if attempt < retries:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    return ""
                return text
            import urllib.request

            req = urllib.request.Request(url, headers=merged)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return _decode(resp.read())
        except Exception:
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    return ""


def fetch_post(url, data, headers=None, timeout=15, retries=2):
    """POST 表单，返回文本（UTF-8）；失败返回空串。"""
    merged = dict(_HEADERS)
    merged["Content-Type"] = "application/x-www-form-urlencoded"
    if headers:
        merged.update(headers)
    for attempt in range(retries + 1):
        try:
            if requests is not None:
                sess = _get_session()
                resp = sess.post(url, data=data, headers=merged, timeout=timeout)
                if resp.status_code in (403, 429, 503, 520, 521, 522, 524):
                    if attempt < retries:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    return ""
                if resp.status_code != 200:
                    return ""
                resp.encoding = "utf-8"
                text = resp.text
                if _is_challenge(text):
                    if attempt < retries:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    return ""
                return text
            import urllib.request
            import urllib.parse

            body = urllib.parse.urlencode(data).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers=merged)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return _decode(resp.read())
        except Exception:
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    return ""


def abs_url(url, base=None):
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return urllib.parse.urljoin(base or BASE, url)


def pick(pattern, text, group=1, flags=re.S):
    m = re.search(pattern, text or "", flags)
    return (m.group(group) or "").strip() if m else ""


def strip_tags(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# ── 蜘蛛 ──────────────────────────────────────────────────────────────


class Spider:
    def __init__(self):
        self.host = BASE
        self._cache = {}

    # -- 元信息 ------------------------------------------------------

    def getName(self):
        return "Qinav"

    def init(self, extend=""):
        pass

    def isVideoFormat(self, url):
        path = str(url or "").split("?")[0].lower()
        return path.endswith((".m3u8", ".mp4", ".flv", ".mkv", ".ts"))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def destroy(self):
        self._cache.clear()

    # -- 首页 --------------------------------------------------------

    def homeContent(self, filter=False):
        return {"class": [dict(row) for row in CATEGORIES]}

    def homeVideoContent(self):
        html = fetch(BASE + "/new.html") or fetch(BASE + "/")
        return {"list": self._parse_items(html)}

    # -- 分类列表 ----------------------------------------------------

    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = int(pg or 1)
        tid = str(tid or "").strip()
        if "/" in tid:
            station, cat = tid.split("/", 1)
        else:
            station, cat = "7", (tid or "20")

        if page <= 1:
            url = "%s/site/%s/%s.html" % (BASE, station, cat)
        else:
            url = "%s/site/%s/%s-%d.html" % (BASE, station, cat, page)

        html = fetch(url, headers={"Referer": BASE + "/"})
        if not html:
            return {"list": [], "page": page, "pagecount": page}

        items = self._parse_items(html)
        pagecount = self._pagecount(
            html,
            r"/site/%s/%s-(\d+)\.html" % (re.escape(station), re.escape(cat)),
            page,
        )
        return {"list": items, "page": page, "pagecount": pagecount}

    # -- 搜索 --------------------------------------------------------

    def searchContent(self, key, quick=False, pg=1):
        page = int(pg or 1)
        key = (key or "").strip()
        if not key:
            return {"list": [], "page": page, "pagecount": 1}

        tag_id = self._cache.get("tag:" + key)
        if page > 1 and tag_id:
            html = fetch("%s/tags/%s-%d.html" % (BASE, tag_id, page))
            if html:
                items = self._parse_items(html)
                pagecount = self._pagecount(
                    html, r"/tags/%s-(\d+)\.html" % re.escape(tag_id), page
                )
                return {"list": items, "page": page, "pagecount": pagecount}

        html = fetch_post(
            BASE + "/?module=tags&action=keyword", {"keyword": key}
        )
        if not html or "没有找到关于的" in html:
            return {"list": [], "page": page, "pagecount": 1}

        found = pick(r"/tags/(\d+)-2\.html", html)
        if found:
            self._cache["tag:" + key] = found
            tag_id = found

        items = self._parse_items(html)
        if tag_id:
            pagecount = self._pagecount(
                html, r"/tags/%s-(\d+)\.html" % re.escape(tag_id), page
            )
        else:
            pagecount = page
        return {"list": items, "page": page, "pagecount": pagecount}

    # -- 详情 --------------------------------------------------------

    def detailContent(self, ids):
        vod_id = ids[0] if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        vod_id = str(vod_id).strip()
        if not vod_id:
            return {"list": []}

        html = fetch("%s/video/%s.html" % (BASE, vod_id), headers={"Referer": BASE + "/"})
        if not html:
            return {"list": []}

        title = pick(r"<h1>([^<]*)</h1>", html) or pick(
            r'<meta property="og:title" content="([^"]*)"', html
        )
        cover = pick(r'<meta property="og:image" content="([^"]*)"', html)
        content = strip_tags(pick(r'(?s)<div class="des">(.*?)</div>', html))
        content = re.sub(r"^简介[:：]\s*", "", content)
        remarks = pick(r'<meta property="video:duration" content="([^"]*)"', html)

        vod = {
            "vod_id": vod_id,
            "vod_name": title or vod_id,
            "vod_pic": abs_url(cover),
            "vod_content": content,
            "vod_remarks": remarks,
            "vod_play_from": "Qinav",
            "vod_play_url": "正片$/embed/%s.html" % vod_id,
        }
        return {"list": [vod]}

    # -- 播放 --------------------------------------------------------

    def playerContent(self, flag, id, vipFlags=None):
        play_id = str(id or "").strip()
        if not play_id:
            return {"parse": 0, "url": ""}

        if self.isVideoFormat(play_id):
            return {"parse": 0, "url": play_id, "header": {"User-Agent": UA}}

        page_url = abs_url(play_id)
        html = fetch(page_url)
        media = pick(r"const\s+url\s*=\s*['\"]([^'\"]+)['\"]", html)
        if not media:
            media = pick(r'(https?://[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)', html)
        if not media:
            media = pick(r'(https?://[^\s"\'<>]+?\.mp4[^\s"\'<>]*)', html)
        if not media:
            return {"parse": 0, "url": ""}
        return {"parse": 0, "url": media, "header": {"User-Agent": UA}}

    # -- 内部工具 ----------------------------------------------------

    def _parse_items(self, html):
        items = []
        for m in _ITEM_RE.finditer(html or ""):
            vod_id, pic, note, title = m.groups()
            title = strip_tags(title)
            if not vod_id or not title:
                continue
            items.append(
                {
                    "vod_id": vod_id,
                    "vod_name": title,
                    "vod_pic": abs_url(pic),
                    "vod_remarks": (note or "").strip(),
                }
            )
        return items

    def _pagecount(self, html, pattern, page):
        nums = [int(n) for n in re.findall(pattern, html or "") if n.isdigit()]
        return max(nums) if nums else page
