var meta = {
  id: "j4jdy32t-app",
  name: "蜘蛛直播",
  version: "1.0.0",
  description: "蜘蛛直播（j4jdy32t.app）——体育赛事主播直播源，含篮球、足球、电竞、网球、解盘等分类。",
  author: "",
  type: "video",
  icon: "",
  features: ["categories", "search"],
};

// ============================================================================
// 站点：https://j4jdy32t.app/pc/anchor
// 接口域：https://ugcaamdqtywxlcnuucb01.wa3tvre.net（取自 /config.json）
// 接口响应为 AES-256-GCM 加密的 base64，密钥取自 /pc/runtime-config.js
// 沙箱无 crypto / atob / TextDecoder / Buffer，故内置纯 JS AES-GCM 解密
// ============================================================================

var BASE = "https://j4jdy32t.app";
var API = "https://ugcaamdqtywxlcnuucb01.wa3tvre.net";
var UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36";
var AES_KEY = "d7f3a1c96b2445e0b3c91f7a6e4d8c52";

var CATEGORIES = [
  { type_id: "2", type_name: "篮球" },
  { type_id: "1", type_name: "足球" },
  { type_id: "12", type_name: "电竞" },
  { type_id: "3", type_name: "网球" },
  { type_id: "14", type_name: "解盘" },
];

var CATEGORY_NAME = {
  "2": "篮球",
  "1": "足球",
  "12": "电竞",
  "3": "网球",
  "14": "解盘",
};

function text(value) {
  return value == null ? "" : String(value).trim();
}

function abs(url) {
  var value = text(url);
  if (!value) return "";
  if (/^https?:\/\//i.test(value)) return value;
  if (value.indexOf("//") === 0) return "https:" + value;
  if (value.charAt(0) === "/") return BASE + value;
  return BASE + "/" + value;
}

function cover(url) {
  return abs(url).replace(/\.heic(\?|$)/i, ".image$1");
}

// ---------------------------------------------------------------- 纯 JS AES-256-GCM

var SBOX_HEX =
  "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b27509832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cfd0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdbe0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9ee1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16";

var SBOX = [];
for (var si = 0; si < 256; si++) {
  SBOX.push(parseInt(SBOX_HEX.substr(si * 2, 2), 16));
}

var RCON = [0, 1, 2, 4, 8, 16, 32, 64, 128, 27, 54];

function xtime(a) {
  return ((a << 1) ^ ((a & 0x80) ? 0x1b : 0)) & 255;
}

function strBytes(str) {
  var out = [];
  for (var i = 0; i < str.length; i++) out.push(str.charCodeAt(i) & 255);
  return out;
}

function base64Bytes(input) {
  var chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  var raw = text(input).replace(/\s+/g, "").replace(/-/g, "+").replace(/_/g, "/");
  var out = [];
  var buffer = 0;
  var bits = 0;
  for (var i = 0; i < raw.length; i++) {
    if (raw.charAt(i) === "=") break;
    var idx = chars.indexOf(raw.charAt(i));
    if (idx < 0) continue;
    buffer = (buffer << 6) | idx;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out.push((buffer >> bits) & 255);
    }
  }
  return out;
}

function utf8Decode(bytes) {
  var out = "";
  var i = 0;
  while (i < bytes.length) {
    var b = bytes[i++];
    if (b < 0x80) {
      out += String.fromCharCode(b);
    } else if (b >= 0xc2 && b < 0xe0 && i < bytes.length) {
      out += String.fromCharCode(((b & 0x1f) << 6) | (bytes[i++] & 0x3f));
    } else if (b >= 0xe0 && b < 0xf0 && i + 1 < bytes.length) {
      var b1 = bytes[i++];
      var b2 = bytes[i++];
      out += String.fromCharCode(((b & 0x0f) << 12) | ((b1 & 0x3f) << 6) | (b2 & 0x3f));
    } else if (b >= 0xf0 && b < 0xf5 && i + 2 < bytes.length) {
      var c1 = bytes[i++];
      var c2 = bytes[i++];
      var c3 = bytes[i++];
      var cp = ((b & 0x07) << 18) | ((c1 & 0x3f) << 12) | ((c2 & 0x3f) << 6) | (c3 & 0x3f);
      cp -= 0x10000;
      out += String.fromCharCode(0xd800 + (cp >> 10), 0xdc00 + (cp & 0x3ff));
    } else {
      out += "\ufffd";
    }
  }
  return out;
}

function expandKey(key) {
  var nk = key.length / 4;
  var total = 4 * (nk + 7);
  var words = [];
  for (var i = 0; i < nk; i++) {
    words.push([key[4 * i], key[4 * i + 1], key[4 * i + 2], key[4 * i + 3]]);
  }
  for (var w = nk; w < total; w++) {
    var t = words[w - 1].slice();
    if (w % nk === 0) {
      t = [SBOX[t[1]] ^ RCON[w / nk], SBOX[t[2]], SBOX[t[3]], SBOX[t[0]]];
    } else if (nk > 6 && w % nk === 4) {
      t = [SBOX[t[0]], SBOX[t[1]], SBOX[t[2]], SBOX[t[3]]];
    }
    var prev = words[w - nk];
    words.push([prev[0] ^ t[0], prev[1] ^ t[1], prev[2] ^ t[2], prev[3] ^ t[3]]);
  }
  return words;
}

function aesEncryptBlock(block, words) {
  var rounds = words.length / 4 - 1;
  var s = block.slice();
  for (var c = 0; c < 4; c++) {
    for (var r = 0; r < 4; r++) s[4 * c + r] ^= words[c][r];
  }
  for (var round = 1; round <= rounds; round++) {
    for (var i = 0; i < 16; i++) s[i] = SBOX[s[i]];
    var tmp = s.slice();
    for (var col = 0; col < 4; col++) {
      for (var row = 0; row < 4; row++) {
        s[row + 4 * col] = tmp[row + 4 * ((col + row) % 4)];
      }
    }
    if (round < rounds) {
      for (var mc = 0; mc < 4; mc++) {
        var a0 = s[4 * mc], a1 = s[4 * mc + 1], a2 = s[4 * mc + 2], a3 = s[4 * mc + 3];
        var x = a0 ^ a1 ^ a2 ^ a3;
        s[4 * mc] = a0 ^ x ^ xtime(a0 ^ a1);
        s[4 * mc + 1] = a1 ^ x ^ xtime(a1 ^ a2);
        s[4 * mc + 2] = a2 ^ x ^ xtime(a2 ^ a3);
        s[4 * mc + 3] = a3 ^ x ^ xtime(a3 ^ a0);
      }
    }
    for (var kc = 0; kc < 4; kc++) {
      for (var kr = 0; kr < 4; kr++) s[4 * kc + kr] ^= words[4 * round + kc][kr];
    }
  }
  return s;
}

function gfMul(x, y) {
  var z = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
  var v = y.slice();
  for (var i = 0; i < 128; i++) {
    if ((x[i >> 3] >> (7 - (i & 7))) & 1) {
      for (var j = 0; j < 16; j++) z[j] ^= v[j];
    }
    var lsb = v[15] & 1;
    for (var k = 15; k > 0; k--) v[k] = ((v[k] >> 1) | ((v[k - 1] & 1) << 7)) & 255;
    v[0] >>= 1;
    if (lsb) v[0] ^= 0xe1;
  }
  return z;
}

function gcmTag(h, j0, cipher) {
  var y = gfMul([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], h);
  var blocks = Math.ceil(cipher.length / 16);
  for (var n = 0; n < blocks; n++) {
    var chunk = [];
    for (var b = 0; b < 16; b++) {
      var idx = n * 16 + b;
      chunk.push(idx < cipher.length ? cipher[idx] : 0);
    }
    for (var m = 0; m < 16; m++) y[m] ^= chunk[m];
    y = gfMul(y, h);
  }
  var bitLen = cipher.length * 8;
  var lenBlock = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, (bitLen >>> 24) & 255, (bitLen >>> 16) & 255, (bitLen >>> 8) & 255, bitLen & 255];
  for (var p = 0; p < 16; p++) y[p] ^= lenBlock[p];
  y = gfMul(y, h);
  var e0 = aesEncryptBlock(j0, AES_WORDS);
  var tag = [];
  for (var q = 0; q < 16; q++) tag.push(e0[q] ^ y[q]);
  return tag;
}

var AES_WORDS = expandKey(strBytes(AES_KEY));

function gcmDecrypt(keyText, payload) {
  var words = expandKey(strBytes(keyText));
  var bytes = base64Bytes(payload);
  if (bytes.length < 29) return null;
  var iv = bytes.slice(0, 12);
  var cipher = bytes.slice(12, bytes.length - 16);
  var tag = bytes.slice(bytes.length - 16);
  var h = aesEncryptBlock([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], words);
  var j0 = iv.concat([0, 0, 0, 1]);
  AES_WORDS = words;
  var expect = gcmTag(h, j0, cipher);
  for (var t = 0; t < 16; t++) {
    if (expect[t] !== tag[t]) return null;
  }
  var out = [];
  var counter = 2;
  for (var offset = 0; offset < cipher.length; offset += 16) {
    var cb = j0.slice();
    cb[12] = (counter >>> 24) & 255;
    cb[13] = (counter >>> 16) & 255;
    cb[14] = (counter >>> 8) & 255;
    cb[15] = counter & 255;
    counter++;
    var ks = aesEncryptBlock(cb, words);
    for (var k = 0; k < 16 && offset + k < cipher.length; k++) {
      out.push(cipher[offset + k] ^ ks[k]);
    }
  }
  return utf8Decode(out);
}

// ---------------------------------------------------------------- 请求与解密

async function fetchApi(path, params) {
  var url = API + path;
  if (params) {
    var query = [];
    var keys = Object.keys(params);
    for (var i = 0; i < keys.length; i++) {
      query.push(encodeURIComponent(keys[i]) + "=" + encodeURIComponent(params[keys[i]]));
    }
    if (query.length) url += (url.indexOf("?") >= 0 ? "&" : "?") + query.join("&");
  }
  var response = await fetch(url, {
    method: "GET",
    headers: {
      "User-Agent": UA,
      "X-Requested-With": "XMLHttpRequest",
      Accept: "application/json, text/plain, */*",
      platform: "pc",
      v: "48601",
      DeviceInfo: "pc,Chrome",
      DeviceId: "js-sandbox",
      "language-config": "zh",
    },
    timeoutMs: 15000,
  });
  if (!response || !response.ok) {
    throw new Error("请求失败：" + (response ? response.status : 0));
  }
  var raw = text(await response.text());
  if (!raw) return {};
  if (raw.charAt(0) === "{") {
    try {
      return JSON.parse(raw);
    } catch (_) {}
  }
  var decrypted = gcmDecrypt(AES_KEY, raw);
  if (decrypted && decrypted.charAt(0) === "{") {
    try {
      return JSON.parse(decrypted);
    } catch (_) {}
  }
  // 密钥轮换时从站点运行时配置里取新密钥重试一次
  var cfgBody = await fetchText(BASE + "/pc/runtime-config.js");
  var keyMatch = cfgBody.match(/API_RESPONSE_AES_GCM_KEY\s*:\s*["']([^"']+)["']/);
  if (keyMatch && keyMatch[1].length > 8) {
    var freshKey = keyMatch[1].slice(4, -4);
    if (freshKey !== AES_KEY) {
      AES_KEY = freshKey;
      var retry = gcmDecrypt(AES_KEY, raw);
      if (retry && retry.charAt(0) === "{") return JSON.parse(retry);
    }
  }
  return {};
}

async function fetchText(url) {
  var response = await fetch(url, {
    method: "GET",
    headers: { "User-Agent": UA },
    timeoutMs: 15000,
  });
  if (!response || !response.ok) return "";
  return await response.text();
}

function pickStream(item) {
  var candidates = [
    item.playStreamAddress2,
    item.playStreamAddress,
    item.playStreamAddress3,
  ];
  for (var i = 0; i < candidates.length; i++) {
    var url = text(candidates[i]);
    if (/^https?:\/\/[^\s"'\\]+\.(?:m3u8|mp4)(?:[?#]|$)/i.test(url)) return url;
  }
  return "";
}

function toVod(item, fallbackCategory) {
  var houseName = text(item.houseName || item.houseNameEn);
  var nickName = text(item.nickName);
  var title = houseName;
  if (nickName && houseName.indexOf(nickName) < 0) {
    title = houseName ? houseName + " - " + nickName : nickName;
  }
  if (!title) title = "直播间 " + text(item.houseId);
  var typeId = String(item.raceTypeId || "");
  var category = CATEGORY_NAME[typeId] || fallbackCategory || "";
  var pic = cover(item.houseImage || item.userImage || item.loadingCover);
  var living = Number(item.liveStatus) === 2;
  var remarks = living ? "直播中" : "未开播";
  if (category) remarks += " · " + category;
  var contentParts = [];
  if (nickName) contentParts.push("主播：" + nickName);
  if (category) contentParts.push("分类：" + category);
  if (item.visitHistory != null) contentParts.push("人气：" + text(item.visitHistory));
  return {
    vod_id: text(item.houseId),
    vod_name: title,
    vod_pic: pic,
    vod_remarks: remarks,
    vod_content: contentParts.join("；"),
    vod_category: category,
    vod_episodes: 1,
    vod_play_from: "直播线路",
    vod_play_url: "直播$" + text(item.houseId),
  };
}

async function fetchAllAnchors() {
  var res = await fetchApi("/api/c5/business/livehouse/anchor/list", { lang: "zh" });
  var data = res && res.data ? res.data : {};
  return Array.isArray(data.records) ? data.records : [];
}

async function fetchCategoryAnchors(typeId, page) {
  var query = JSON.stringify({ anchorTypeId: Number(typeId) });
  var res = await fetchApi("/business/anchor/list", {
    pageNum: page,
    pageSize: 20,
    query: query,
  });
  var data = res && res.data ? res.data : {};
  return {
    records: Array.isArray(data.records) ? data.records : [],
    endPage: data.endPage === true,
    total: Number(data.total) || 0,
    pageSize: Number(data.pageSize) || 20,
  };
}

async function fetchAnchorDetail(houseId) {
  var res = await fetchApi("/business/anchor/detail", { houseId: houseId });
  return res && res.data ? res.data : {};
}

// ---------------------------------------------------------------- 必选函数

async function init(ext) {
  return true;
}

async function home(filter) {
  return { class: CATEGORIES, filters: {} };
}

async function category(tid, page, filter, extend) {
  var pg = Number(page) || 1;
  var typeId = text(tid);
  var items = [];
  var pagecount = pg;

  if (!typeId) {
    // 全站列表接口一次返回全部主播，不分页
    if (pg === 1) {
      var all = await fetchAllAnchors();
      for (var a = 0; a < all.length; a++) {
        items.push(toVod(all[a], ""));
      }
      pagecount = 1;
    }
  } else {
    var result = await fetchCategoryAnchors(typeId, pg);
    for (var i = 0; i < result.records.length; i++) {
      items.push(toVod(result.records[i], CATEGORY_NAME[typeId] || ""));
    }
    if (items.length > 0) {
      if (result.endPage) {
        pagecount = pg;
      } else if (result.total > 0) {
        pagecount = Math.max(pg + 1, Math.ceil(result.total / result.pageSize));
      } else {
        pagecount = pg + 1;
      }
    }
  }

  return {
    page: pg,
    pagecount: pagecount,
    limit: items.length,
    total: items.length,
    list: items,
  };
}

async function detail(id) {
  var sourceId = text(id).split(":").pop();
  var info = await fetchAnchorDetail(sourceId);
  if (!info || !info.houseId) {
    var all = await fetchAllAnchors();
    for (var i = 0; i < all.length; i++) {
      if (text(all[i].houseId) === sourceId) {
        info = all[i];
        break;
      }
    }
  }
  if (!info || (!info.houseName && !info.nickName)) return { list: [] };

  var vod = toVod(info, "");
  var desc = text(info.anchorAnnouncement || info.marquee || info.marqueeTitle);
  if (desc) vod.vod_content = (vod.vod_content ? vod.vod_content + "；" : "") + "公告：" + desc;
  if (info.fansCount != null) vod.vod_heat = Number(info.fansCount) || 0;
  if (info.anchorTypeName) vod.vod_category = text(info.anchorTypeName);
  return { list: [vod] };
}

async function play(flag, id, flags) {
  var target = text(id);
  if (/^https?:\/\/[^\s"'\\]+\.(?:m3u8|mp4)(?:[?#]|$)/i.test(target)) {
    return {
      parse: 0,
      url: target,
      header: { "User-Agent": UA, Referer: BASE + "/" },
    };
  }
  var houseId = target.split(":").pop();
  var info = await fetchAnchorDetail(houseId);
  var url = pickStream(info);
  if (!url) {
    var all = await fetchAllAnchors();
    for (var i = 0; i < all.length; i++) {
      if (text(all[i].houseId) === houseId) {
        url = pickStream(all[i]);
        break;
      }
    }
  }
  if (!url) {
    return { parse: 0, url: "", header: {}, error: "NO_STREAM" };
  }
  return {
    parse: 0,
    url: url,
    header: { "User-Agent": UA, Referer: BASE + "/" },
  };
}

// ---------------------------------------------------------------- 可选函数

async function search(word, quick, page) {
  var pg = Number(page) || 1;
  var keyword = text(word).toLowerCase();
  var all = await fetchAllAnchors();
  var matched = [];
  for (var i = 0; i < all.length; i++) {
    var item = all[i];
    var hay = text(item.houseName) + " " + text(item.nickName) + " " + text(item.anchorTypeName);
    if (!keyword || hay.toLowerCase().indexOf(keyword) >= 0) matched.push(item);
  }
  var size = 20;
  var start = (pg - 1) * size;
  var items = [];
  for (var j = start; j < Math.min(start + size, matched.length); j++) {
    items.push(toVod(matched[j], ""));
  }
  var pages = Math.max(1, Math.ceil(matched.length / size));
  return {
    page: pg,
    pagecount: pages,
    limit: items.length,
    total: matched.length,
    list: items,
  };
}

// ---------------------------------------------------------------- 导出

var spider = {
  meta: meta,
  init: init,
  home: home,
  category: category,
  detail: detail,
  play: play,
  search: search,
};

if (typeof module !== "undefined" && module.exports) {
  module.exports = spider;
}
