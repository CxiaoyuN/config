// 东梨短剧 JS 沙箱站源
// 数据链路完全复刻 App（com.jz.dldj 4.13.2）自身的接口：
//   设备自动注册拿 token -> cloud/v2/theater/classes -> cloud/v2/theater/home_page
//   -> v2/theater_parent/detail（返回 son_video_url 直链，会员专区同样返回）
// 会员专区（theater_class_id=8，pay_type=1）的剧集同样能拿到可播放 mp4 直链。
var meta = {
  id: "xingya-dldj",
  name: "东梨短剧",
  version: "1.0.3",
  description: "东梨短剧（dlapp.xingya.com.cn）——短剧站源，精选/AI剧场/新剧/会员专区，会员剧集可直接播放，支持搜索。",
  author: "",
  type: "video",
  icon: "",
  features: ["categories", "search"]
};

var ENVIRONMENTS = [
  { host: "https://dlapp.xingya.com.cn/", login: "https://dlu.xingya.com.cn/user/v3/account/login" },
  { host: "https://testdlapp.xingya.com.cn/", login: "https://testdlu.xingya.com.cn/user/v3/account/login" }
];
var envIndex = 0;
var HOST = ENVIRONMENTS[0].host;
var LOGIN_URL = ENVIRONMENTS[0].login;

function switchEnvironment(index) {
  if (index < 0 || index >= ENVIRONMENTS.length) return;
  envIndex = index;
  HOST = ENVIRONMENTS[index].host;
  LOGIN_URL = ENVIRONMENTS[index].login;
  token = "";
  tokenAt = 0;
}
var AES_KEY = "B@ecf920Od8A4df7";
var PKG = "com.jz.dldj";
var DEVICE = "5f3c9a7e2b1d4c6a8e0f2b4d6c8a0e2f";
var ANDROID_ID = "3f9a2c4e6b8d0f1a";
var TOKEN_TTL = 6 * 24 * 3600 * 1000;

// ---------------- AES-128 / ECB / PKCS7 + base64（纯 JS，沙箱无 crypto） ----------------
var SBOX = [
  0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
  0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
  0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
  0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
  0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
  0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
  0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
  0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
  0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
  0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
  0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
  0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
  0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
  0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
  0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
  0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
];
var RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36];
var B64C = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

function utf8Bytes(str) {
  var out = [];
  for (var i = 0; i < str.length; i++) {
    var c = str.charCodeAt(i);
    if (c < 0x80) {
      out.push(c);
    } else if (c < 0x800) {
      out.push(0xc0 | (c >> 6), 0x80 | (c & 63));
    } else if (c < 0xd800 || c >= 0xe000) {
      out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
    } else {
      i++;
      var cc = 0x10000 + (((c & 0x3ff) << 10) | (str.charCodeAt(i) & 0x3ff));
      out.push(0xf0 | (cc >> 18), 0x80 | ((cc >> 12) & 63), 0x80 | ((cc >> 6) & 63), 0x80 | (cc & 63));
    }
  }
  return out;
}

function xtime(x) {
  return ((x << 1) ^ ((x & 0x80) ? 0x1b : 0)) & 0xff;
}

function aesExpand(key) {
  var w = [];
  var i, j, t;
  for (i = 0; i < 4; i++) w.push([key[4 * i], key[4 * i + 1], key[4 * i + 2], key[4 * i + 3]]);
  for (i = 4; i < 44; i++) {
    t = w[i - 1].slice();
    if (i % 4 === 0) {
      t = [t[1], t[2], t[3], t[0]];
      for (j = 0; j < 4; j++) t[j] = SBOX[t[j]];
      t[0] ^= RCON[i / 4 - 1];
    }
    w.push([w[i - 4][0] ^ t[0], w[i - 4][1] ^ t[1], w[i - 4][2] ^ t[2], w[i - 4][3] ^ t[3]]);
  }
  return w;
}

function aesBlock(input, w) {
  var s = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]];
  var r, c, round, tmp, a, b, c2, d;
  for (c = 0; c < 4; c++) for (r = 0; r < 4; r++) s[r][c] = input[r + 4 * c];
  for (r = 0; r < 4; r++) for (c = 0; c < 4; c++) s[r][c] ^= w[c][r];
  for (round = 1; round <= 10; round++) {
    for (r = 0; r < 4; r++) for (c = 0; c < 4; c++) s[r][c] = SBOX[s[r][c]];
    tmp = s[1][0]; s[1][0] = s[1][1]; s[1][1] = s[1][2]; s[1][2] = s[1][3]; s[1][3] = tmp;
    tmp = s[2][0]; s[2][0] = s[2][2]; s[2][2] = tmp;
    tmp = s[2][1]; s[2][1] = s[2][3]; s[2][3] = tmp;
    tmp = s[3][3]; s[3][3] = s[3][2]; s[3][2] = s[3][1]; s[3][1] = s[3][0]; s[3][0] = tmp;
    if (round !== 10) {
      for (c = 0; c < 4; c++) {
        a = s[0][c]; b = s[1][c]; c2 = s[2][c]; d = s[3][c];
        s[0][c] = xtime(a) ^ xtime(b) ^ b ^ c2 ^ d;
        s[1][c] = a ^ xtime(b) ^ xtime(c2) ^ c2 ^ d;
        s[2][c] = a ^ b ^ xtime(c2) ^ xtime(d) ^ d;
        s[3][c] = xtime(a) ^ a ^ b ^ c2 ^ xtime(d);
      }
    }
    for (r = 0; r < 4; r++) for (c = 0; c < 4; c++) s[r][c] ^= w[round * 4 + c][r];
  }
  var out = [];
  for (c = 0; c < 4; c++) for (r = 0; r < 4; r++) out.push(s[r][c]);
  return out;
}

function b64(bytes) {
  var out = "";
  var i, a, b, c;
  for (i = 0; i < bytes.length; i += 3) {
    a = bytes[i];
    b = i + 1 < bytes.length ? bytes[i + 1] : undefined;
    c = i + 2 < bytes.length ? bytes[i + 2] : undefined;
    out += B64C[a >> 2];
    out += B64C[((a & 3) << 4) | ((b === undefined ? 0 : b) >> 4)];
    out += b === undefined ? "=" : B64C[((b & 15) << 2) | ((c === undefined ? 0 : c) >> 6)];
    out += c === undefined ? "=" : B64C[c & 63];
  }
  return out;
}

function encryptBody(plain) {
  var bytes = utf8Bytes(plain);
  var pad = 16 - (bytes.length % 16);
  for (var i = 0; i < pad; i++) bytes.push(pad);
  var w = aesExpand(utf8Bytes(AES_KEY));
  var out = [];
  for (var o = 0; o < bytes.length; o += 16) out = out.concat(aesBlock(bytes.slice(o, o + 16), w));
  return b64(out);
}

// ---------------- 网络 ----------------
var token = "";
var tokenAt = 0;
var lastLoginCode = "";

function appHeaders(withToken) {
  var h = {
    "X-App-Id": "104",
    "platform": "1",
    "version_name": "4.13.2",
    "app_version": "4.13.2",
    "device_platform": "android",
    "device_id": DEVICE,
    "uuid": DEVICE,
    "channel": "official",
    "raw_channel": "official",
    "os_version": "13",
    "device_brand": "samsung",
    "device_type": "SM-G991B",
    "manufacturer": "samsung",
    "support_h265": "1",
    "personalized_recommend_status": "1"
  };
  if (withToken && withToken !== "") h.Authorization = withToken;
  return h;
}

function abs(url) {
  var u = String(url || "");
  if (!u) return "";
  if (u.indexOf("http://") === 0) return "https://" + u.slice(7);
  if (u.indexOf("https://") === 0) return u;
  if (u.charAt(0) === "/") return HOST.replace(/\/$/, "") + u;
  return u;
}

async function postLogin(firstOpen) {
  var now = Date.now();
  var plain = JSON.stringify({
    device: DEVICE,
    package_name: PKG,
    android_id: ANDROID_ID,
    install_first_open: firstOpen ? true : false,
    first_install_time: firstOpen ? now : now - 86400000,
    last_update_time: now,
    report_link_url: ""
  });
  var body = encryptBody(plain);
  var res = await fetch(LOGIN_URL, {
    method: "POST",
    headers: Object.assign(appHeaders(""), { "Content-Type": "application/json; charset=utf-8" }),
    body: body,
    timeoutMs: 15000
  });
  var data = {};
  try {
    data = JSON.parse(await res.text());
  } catch (e) {
    data = {};
  }
  lastLoginCode = String((data && data.code) || "");
  if (data && data.data && data.data.token) {
    token = String(data.data.token);
    tokenAt = now;
    return token;
  }
  token = "";
  return "";
}

function randomHex(n) {
  var chars = "0123456789abcdef";
  var out = "";
  for (var i = 0; i < n; i++) out += chars.charAt(Math.floor(Math.random() * 16));
  return out;
}

async function login() {
  var t = await postLogin(true);
  if (t) return t;
  if (envIndex === 0 && lastLoginCode === "429") {
    switchEnvironment(1);
    t = await postLogin(true);
    if (t) return t;
  }
  t = await postLogin(false);
  if (t) return t;
  if (envIndex === 0 && lastLoginCode === "429") {
    switchEnvironment(1);
    t = await postLogin(true);
    if (t) return t;
  }
  DEVICE = randomHex(32);
  ANDROID_ID = randomHex(16);
  return await postLogin(true);
}

async function ensureToken() {
  if (token && Date.now() - tokenAt < TOKEN_TTL) return token;
  return await login();
}

async function api(path, params, retried, method, bodyObj) {
  var tk = await ensureToken();
  if (!tk) return {};
  var m = method || "GET";
  var qs = "";
  var opts = {
    method: m,
    headers: appHeaders(tk),
    timeoutMs: 15000
  };
  if (m === "POST") {
    opts.headers = Object.assign(opts.headers, { "Content-Type": "application/json; charset=utf-8" });
    opts.body = JSON.stringify(bodyObj || {});
  } else if (params) {
    var parts = [];
    for (var k in params) {
      if (Object.prototype.hasOwnProperty.call(params, k)) {
        parts.push(encodeURIComponent(k) + "=" + encodeURIComponent(String(params[k])));
      }
    }
    if (parts.length) qs = "?" + parts.join("&");
  }
  var res = await fetch(HOST + path + qs, opts);
  var data = {};
  try {
    data = JSON.parse(await res.text());
  } catch (e) {
    data = {};
  }
  if (!retried && (data.code === "1040401" || data.code === "Unauthorized")) {
    token = "";
    await login();
    return await api(path, params, true, m, bodyObj);
  }
  return data;
}

function pickVod(raw) {
  var t = raw && (raw.theater || raw);
  if (!t || !t.id || !t.title) return null;
  var total = Number(t.total || t.current_num || 0);
  return {
    vod_id: String(t.id),
    vod_name: String(t.title),
    vod_pic: abs(t.cover_url || ""),
    vod_content: String(t.introduction || t.descrip || ""),
    vod_remarks: total > 0 ? "全" + total + "集" : "",
    vod_episodes: total,
    vod_category: (function () {
      var c = t.theme || t.classes || "";
      return typeof c === "string" ? c : c.join("·");
    })(),
    vod_score: t.score === undefined || t.score === null ? "" : String(t.score),
    vod_tag: Number(t.pay_type) === 1 ? "会员" : ""
  };
}

// ---------------- spider ----------------
async function init() {
  return true;
}

async function search(word, quick, page) {
  var p = Number(page) || 1;
  var text = String(word === undefined || word === null ? "" : word).trim();
  if (!text) return { list: [], page: p, pagecount: p, limit: 20, total: 0 };
  // App 搜索接口：POST v3/search {"text": 关键词}，一次返回全部命中，不支持翻页
  var data = await api("v3/search", null, false, "POST", { text: text });
  var th = (data && data.data && data.data.theater) || {};
  var raw = p === 1 ? (th.search_data || []) : [];
  var list = [];
  var seen = {};
  for (var i = 0; i < raw.length; i++) {
    var v = pickVod(raw[i]);
    if (v && !seen[v.vod_id]) {
      seen[v.vod_id] = true;
      list.push(v);
    }
  }
  return {
    list: list,
    page: p,
    pagecount: p,
    limit: 20,
    total: p === 1 ? list.length : 0
  };
}

async function home() {
  return {
    class: [
      { type_id: "1", type_name: "精选" },
      { type_id: "41", type_name: "AI剧场" },
      { type_id: "3", type_name: "新剧" },
      { type_id: "8", type_name: "会员专区" }
    ],
    filters: {}
  };
}

async function category(tid, page) {
  var p = Number(page) || 1;
  var classId = String(tid === undefined || tid === null || tid === "" ? "0" : tid);
  var data = await api("cloud/v2/theater/home_page", {
    theater_class_id: classId,
    type: 1,
    page_num: p,
    page_size: 18
  });
  var payload = (data && data.data) || {};
  var raw = payload.list || [];
  var list = [];
  for (var i = 0; i < raw.length; i++) {
    var v = pickVod(raw[i]);
    if (v) list.push(v);
  }
  var ended = payload.is_end === true || payload.is_end === 1 || payload.is_end === "1";
  return {
    list: list,
    page: p,
    pagecount: list.length > 0 ? (ended ? p : p + 1) : p,
    limit: 18,
    total: Number(payload.total || 0)
  };
}

async function detail(id) {
  var pid = String(id === undefined || id === null ? "" : id).replace(/\D.*$/, "");
  if (!pid) return { list: [] };
  var data = await api("v2/theater_parent/detail", { theater_parent_id: pid });
  var d = (data && data.data) || null;
  if (!d || !d.theaters || !d.theaters.length) return { list: [] };
  var eps = d.theaters.slice().sort(function (a, b) {
    return Number(a.num) - Number(b.num);
  });
  var chapters = [];
  for (var i = 0; i < eps.length; i++) {
    chapters.push("第" + eps[i].num + "集$" + pid + "_" + eps[i].id);
  }
  var total = Number(d.total || eps.length);
  var vod = {
    vod_id: String(d.id || pid),
    vod_name: String(d.title || ""),
    vod_pic: abs(d.cover_url || ""),
    vod_content: String(d.introduction || ""),
    vod_remarks: "全" + total + "集",
    vod_episodes: total,
    vod_score: d.score === undefined || d.score === null ? "" : String(d.score),
    vod_tag: Number(d.pay_type) === 1 ? "会员" : "",
    vod_play_from: "东梨线路",
    vod_play_url: chapters.join("#")
  };
  return { list: [vod] };
}

async function play(flag, id) {
  var parts = String(id === undefined || id === null ? "" : id).split("_");
  var pid = parts[0] || "";
  var eid = parts[1] || "";
  if (!pid || !eid) return { parse: 0, url: "", error: "BAD_ID" };
  var data = await api("v2/theater_parent/detail", { theater_parent_id: pid });
  var list = (data && data.data && data.data.theaters) || [];
  for (var i = 0; i < list.length; i++) {
    if (String(list[i].id) === eid) {
      var url = abs(list[i].son_video_url || "");
      if (!url) url = abs(list[i].son_video_h265_url || "");
      if (url) return { parse: 0, url: url, header: { "User-Agent": "okhttp/4.9.3" } };
    }
  }
  return { parse: 0, url: "", error: "NO_STREAM" };
}

var spider = { meta: meta, init: init, home: home, category: category, detail: detail, play: play, search: search };
if (typeof module !== "undefined" && module.exports) module.exports = spider;
