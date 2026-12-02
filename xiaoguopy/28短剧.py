# -*- coding: utf-8 -*-
"""
28短剧 (28dj01.com) 爬虫
- 推荐与分类使用相同的列表解析
- 播放页解析 player_aaaa，直接给出 m3u8/mp4 直链
适配小果 py 沙箱 / TVBox
"""
import re
import json
import time
import base64
import urllib.parse

try:
    import requests
except Exception:
    requests = None

try:
    from bs4 import BeautifulSoup
except Exception:
    BeautifulSoup = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    name = "28短剧"
    base_url = "https://28dj01.com"
    site_url = "https://28dj01.com"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://28dj01.com/",
    }
    timeout = 15

    CLASS_MAP = {
        "1": "穿越重生",
        "2": "都市情爱",
        "3": "复仇爽剧",
        "4": "玄幻武侠",
        "5": "奇幻恐怖",
        "20": "其它短剧",
    }

    def getName(self):
        return self.name

    def init(self, extend=""):
        self.session = requests.Session() if requests else None
        if self.session:
            self.session.headers.update(self.headers)
            self.session.verify = False

    def _fetch(self, url):
        if not self.session:
            return None
        for attempt in range(2):
            try:
                resp = self.session.get(url, timeout=self.timeout)
                resp.encoding = "utf-8"
                return resp.text
            except Exception as e:
                if attempt:
                    print("[%s] 请求失败: %s" % (self.name, e))
                    return None
                time.sleep(0.3)

    def _fix_pic(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if not url.startswith("http"):
            return self.base_url + url
        return url

    def _parse_video_item(self, item):
        try:
            pic_div = item.find("div", class_="module-item-pic")
            if not pic_div:
                return None
            a = pic_div.find("a")
            if not a:
                return None
            href = a.get("href")
            if not href:
                return None
            vid_match = re.search(r"/voddetail/(\d+)/", href)
            if not vid_match:
                return None
            vod_id = vid_match.group(1)

            pic = ""
            img = pic_div.find("img") or item.find("img")
            if img:
                pic = img.get("data-src") or img.get("data-original") or img.get("src") or ""
            pic = self._fix_pic(pic)

            title_box = item.find("div", class_="module-item-titlebox")
            title = ""
            if title_box:
                title_a = title_box.find("a")
                if title_a:
                    title = title_a.get_text(strip=True)
            if not title:
                name_div = item.find("div", class_="video-name")
                if name_div:
                    name_a = name_div.find("a")
                    if name_a:
                        title = name_a.get_text(strip=True)

            text_div = item.find("div", class_="module-item-text")
            remarks = text_div.get_text(strip=True) if text_div else ""

            return {
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            }
        except Exception:
            return None

    def _list_items(self, soup):
        items = []
        for module in soup.select(".module-items"):
            for item in module.select(".module-item"):
                parsed = self._parse_video_item(item)
                if parsed:
                    items.append(parsed)
        return items

    # ==================== 首页 ====================
    def homeContent(self, filter=False):
        result = {"class": [], "list": [], "filters": {}}
        for cid, cname in self.CLASS_MAP.items():
            result["class"].append({"type_id": cid, "type_name": cname})
        html = self._fetch(self.base_url)
        if not html or not BeautifulSoup:
            return result
        soup = BeautifulSoup(html, "html.parser")
        result["list"] = self._list_items(soup)[:30]
        return result

    def homeVideoContent(self):
        return self.homeContent()

    # ==================== 分类 ====================
    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = int(pg) if str(pg).isdigit() else 1
        result = {"list": [], "page": pg, "pagecount": 1, "limit": 20, "total": 0}

        url = "%s/vodtype/%s-%d/" % (self.base_url, tid, pg)
        html = self._fetch(url)
        if not html or not BeautifulSoup:
            return result

        soup = BeautifulSoup(html, "html.parser")
        items = self._list_items(soup)
        result["list"] = items

        pagecount = pg
        for a in soup.select("#page .page-number"):
            m = re.search(r"/vodtype/\d+-(\d+)/", a.get("href") or "")
            if m and int(m.group(1)) > pagecount:
                pagecount = int(m.group(1))
        result["pagecount"] = pagecount if pagecount > pg else pg + 1
        result["total"] = len(items) * result["pagecount"]
        return result

    # ==================== 详情 ====================
    def _episode_routes(self, soup):
        """按 /vodplay/{id}-{sid}-{nid}/ 归组，线路名取选集页签。"""
        groups = {}
        seen = set()
        for a in soup.select("a[href*='/vodplay/']"):
            href = a.get("href") or ""
            m = re.search(r"/vodplay/\d+-(\d+)-(\d+)/?$", href)
            if not m or href in seen:
                continue
            seen.add(href)
            if not href.startswith("http"):
                href = self.base_url + href
            ep_name = a.get_text(" ", strip=True) or "第%s集" % m.group(2)
            groups.setdefault(int(m.group(1)), []).append((int(m.group(2)), ep_name, href))

        tabs = []
        for tab in soup.select(".module-tab-item"):
            span = tab.find("span")
            nm = tab.get("data-dropdown-value") or (span.get_text(strip=True) if span else "")
            nm = (nm or tab.get_text(strip=True)).strip()
            if nm:
                tabs.append(nm)

        routes = []
        for sid in sorted(groups):
            line_name = tabs[sid - 1] if 0 < sid <= len(tabs) else "线路%d" % sid
            episodes = ["%s$%s" % (name, href) for _, name, href in sorted(groups[sid])]
            if episodes:
                routes.append((line_name, "#".join(episodes)))
        return routes

    def detailContent(self, ids):
        vod_id = ids[0] if isinstance(ids, list) else ids
        match = re.search(r"(\d+)", str(vod_id))
        if not match:
            return {"list": []}
        vod_id = match.group(1)

        result = {"list": []}
        html = self._fetch("%s/voddetail/%s/" % (self.base_url, vod_id))
        if not html or not BeautifulSoup:
            return result

        soup = BeautifulSoup(html, "html.parser")

        title_el = soup.find("h1", class_="page-title") or soup.find("h1")
        title = title_el.get_text(strip=True) if title_el else ""

        pic = ""
        pic_div = soup.find("div", class_="module-item-pic")
        if pic_div:
            img = pic_div.find("img")
            if img:
                pic = img.get("data-src") or img.get("src") or ""
        if not pic:
            meta_og = soup.find("meta", property="og:image")
            if meta_og:
                pic = meta_og.get("content", "")
        pic = self._fix_pic(pic)

        content = ""
        desc_div = soup.find("div", class_="module-info-introduction")
        if desc_div:
            content = desc_div.get_text(strip=True)

        actor, director, type_name, area, year = "", "", "", "", ""
        for tag in soup.select(".module-info-tag span"):
            text = tag.get_text(strip=True)
            if "导演：" in text:
                director = text.replace("导演：", "").strip()
            elif "主演：" in text:
                actor = text.replace("主演：", "").strip()
            elif "类型：" in text:
                type_name = text.replace("类型：", "").strip()
            elif "地区：" in text:
                area = text.replace("地区：", "").strip()
            elif "年份：" in text:
                year = text.replace("年份：", "").strip()

        routes = self._episode_routes(soup)
        if not routes:
            links = []
            seen = set()
            for a in soup.select("a[href*='/vodplay/']"):
                href = a.get("href") or ""
                name = a.get_text(" ", strip=True)
                if href and name and href not in seen:
                    seen.add(href)
                    if not href.startswith("http"):
                        href = self.base_url + href
                    links.append("%s$%s" % (name, href))
            if links:
                routes = [("默认", "#".join(links))]

        result["list"].append({
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": pic,
            "vod_content": content,
            "vod_actor": actor,
            "vod_director": director,
            "vod_type": type_name,
            "vod_year": year,
            "vod_area": area,
            "vod_play_from": "$$$".join(name for name, _ in routes) if routes else "默认",
            "vod_play_url": "$$$".join(urls for _, urls in routes) if routes else "",
        })
        return result

    # ==================== 搜索 ====================
    def searchContent(self, key, quick=False, pg=1):
        pg = int(pg) if str(pg).isdigit() else 1
        result = {"list": [], "page": pg, "pagecount": 1, "limit": 20, "total": 0}
        key = (key or "").strip()
        if not key:
            return result

        if pg == 1:
            url = "%s/vodsearch/%s-------------/" % (self.base_url, key)
        else:
            url = "%s/vodsearch/%s----------%d---.html" % (self.base_url, key, pg)
        html = self._fetch(url)
        if not html or not BeautifulSoup:
            return result

        soup = BeautifulSoup(html, "html.parser")
        items = self._list_items(soup)
        result["list"] = items
        result["total"] = len(items)
        result["pagecount"] = pg + 1 if items else pg
        return result

    # ==================== 播放 ====================
    def _player_data(self, html):
        """player_aaaa = {...} 里 vod_data 是嵌套对象，按括号配平截取。"""
        m = re.search(r"player_aaaa\s*=\s*", html)
        if not m:
            return None
        start = html.find("{", m.end())
        if start < 0:
            return None

        depth = 0
        in_str = False
        escaped = False
        for i in range(start, len(html)):
            ch = html[i]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    raw = html[start:i + 1]
                    try:
                        return json.loads(raw)
                    except Exception:
                        # 少数模板写的是非标准 JS 对象，字段单独抠
                        url_m = re.search(r"""["']?url["']?\s*:\s*["']([^"']+)["']""", raw)
                        enc_m = re.search(r"""["']?encrypt["']?\s*:\s*["']?(\d+)""", raw)
                        if not url_m:
                            return None
                        data = {"url": url_m.group(1)}
                        if enc_m:
                            data["encrypt"] = int(enc_m.group(1))
                        return data
        return None

    def _real_url(self, url, encrypt=0):
        if not url:
            return ""
        url = url.replace("\\/", "/").strip()
        try:
            encrypt = int(encrypt or 0)
        except Exception:
            encrypt = 0
        rounds = {1: 1, 2: 2}.get(encrypt, 0)
        for _ in range(rounds):
            try:
                url = base64.b64decode(url + "=" * (-len(url) % 4)).decode("utf-8", "ignore")
            except Exception:
                return ""
        if url.startswith("//"):
            url = "https:" + url
        if "%" in url:
            try:
                url = urllib.parse.unquote(url)
            except Exception:
                pass
        return url if url.startswith("http") else ""

    def _fallback_url(self, html):
        for pattern in (
            r'''"url"\s*:\s*"(https?:[^"]+\.(?:m3u8|mp4)[^"]*)"''',
            r"(https?://[^\"'\s<>]+\.(?:m3u8|mp4)[^\"'\s<>]*)",
        ):
            m = re.search(pattern, html)
            if m:
                url = m.group(1).replace("\\/", "/")
                if "%" in url:
                    try:
                        url = urllib.parse.unquote(url)
                    except Exception:
                        pass
                return url
        return ""

    def playerContent(self, flag, id, vipFlags=None):
        id = (id or "").strip()
        if not id:
            return {"parse": 0, "playUrl": "", "url": "", "header": json.dumps(self.headers)}
        play_page_url = id if id.startswith("http") else self.base_url + (id if id.startswith("/") else "/" + id)
        header = json.dumps(self.headers)

        html = self._fetch(play_page_url)
        if not html:
            return {"parse": 0, "playUrl": "", "url": play_page_url, "header": header}

        data = self._player_data(html)
        url = self._real_url(data.get("url", ""), data.get("encrypt", 0)) if data else ""
        if not url:
            url = self._fallback_url(html)
        if not url:
            return {"parse": 0, "playUrl": "", "url": play_page_url, "header": header}

        result = {"parse": 0, "playUrl": "", "url": url, "header": header}
        if url.split("?")[0].lower().endswith(".m3u8"):
            result["format"] = "m3u8"
        return result

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        return None
