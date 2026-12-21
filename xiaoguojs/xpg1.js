const meta = {
  name: '小苹果影视',
  id: '2',
  version: '1.0.5',
  description: '小苹果影视（xpg.apk）接口源',
  author: '',
  type: 'video',
  icon: '',
  features: ['search', 'categories'],
};

const BASE = 'http://122.228.193.199:30399';
const UA =
  'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36';
const PAGE_SIZE = 18;

const FALLBACK_CATEGORIES = [
  { type_id: '2', type_name: '电视剧' },
  { type_id: '1', type_name: '电影' },
  { type_id: '3', type_name: '综艺' },
  { type_id: '4', type_name: '动漫' },
  { type_id: '24', type_name: '漫剧' },
  { type_id: '23', type_name: '4K专区' },
  { type_id: '115', type_name: '奈飞专区' },
  { type_id: '5', type_name: '短剧' },
  { type_id: '20', type_name: '直播' },
  { type_id: '25', type_name: '纪录片' },
];

const FALLBACK_SOURCES = [
  { value: 'duanju', label: '3860 4k' },
  { value: 'Ksvideo', label: '超级无敌4k' },
  { value: 'bytedance', label: '高清4k' },
  { value: 'Dong', label: '独家4k' },
  { value: 'zijianm3u8', label: '真蓝光4K' },
  { value: 'fym3u8', label: '4k专线2️⃣' },
  { value: 'RRSP', label: 'R蓝光' },
  { value: 'mgtv', label: 'M超高清' },
  { value: 'bfzym3u8', label: 'B超高清' },
  { value: 'hongguo', label: '蓝光原画' },
  { value: 'yunpan', label: 'P蓝光' },
  { value: 'qq', label: 'QQ超清' },
  { value: 'youku', label: 'YK超清' },
  { value: 'qiyi', label: 'QY超清' },
  { value: 'bilibili', label: 'BL超清' },
  { value: 'cctv', label: '直播' },
  { value: 'zb', label: '直播备用' },
  { value: 'zjdrm', label: 'zjdrm' },
  { value: 'zjlg', label: '自建蓝光' },
];

// 分类缓存
let categoryCache = null;
let categoryNames = {};
let sourceCache = null;
let categoryTagCache = null;

function text(value) {
  return value == null ? '' : String(value).trim();
}

function abs(url) {
  const value = text(url);
  if (!value) return '';
  if (/^https?:\/\//i.test(value)) return value;
  if (value.indexOf('//') === 0) return 'https:' + value;
  if (value.charAt(0) === '/') return BASE + value;
  return BASE + '/' + value;
}

function httpsUrl(url) {
  const value = text(url);
  if (!value) return '';
  if (/^https:\/\//i.test(value)) return value;
  if (value.indexOf('//') === 0) return 'https:' + value;
  if (/^http:\/\//i.test(value)) return value.replace(/^http:/i, 'https:');
  if (value.charAt(0) === '/') {
    return 'https://' + BASE.replace(/^https?:\/\//i, '') + value;
  }
  return 'https://' + value;
}

function pickPic(path, thumbnail) {
  const first = text(path);
  const second = text(thumbnail);
  if (/^https:\/\//i.test(first)) return first;
  if (/^https:\/\//i.test(second)) return second;
  const chosen = first || second;
  return chosen ? httpsUrl(chosen) : '';
}

function episodesFromRemark(value) {
  const match = text(value).match(/(\d+)\s*集/);
  return match ? Number(match[1]) : 0;
}

function categoryName(type) {
  return categoryNames[text(type)] || '';
}

async function fetchRaw(url, options) {
  const opts = options || {};
  const headers = Object.assign(
    {
      'User-Agent': UA,
      Accept: 'application/json, text/plain, */*',
    },
    opts.headers || {},
  );
  if (opts.referer) headers.Referer = opts.referer;
  const response = await fetch(abs(url), {
    method: opts.method || 'GET',
    headers: headers,
    body: opts.body,
    timeoutMs: opts.timeoutMs || 20000,
  });
  if (!response || !response.ok) {
    throw new Error('请求失败：' + (response ? response.status : 0));
  }
  return await response.text();
}

async function fetchJson(url, options) {
  const opts = options || {};
  const headers = Object.assign({ Accept: 'application/json' }, opts.headers || {});
  const raw = await fetchRaw(url, Object.assign({}, opts, { headers: headers }));
  try {
    return JSON.parse(raw);
  } catch (_) {
    const start = raw.indexOf('{');
    const end = raw.lastIndexOf('}');
    if (start >= 0 && end > start) {
      return JSON.parse(raw.slice(start, end + 1));
    }
    throw new Error('接口返回的不是 JSON');
  }
}

async function getCategories() {
  if (categoryCache) return categoryCache;
  let list = [];
  try {
    const data = await fetchJson(BASE + '/api/v3/drama/getCategory?orderBy=type_id');
    if (data && data.code === 200 && Array.isArray(data.data)) {
      list = data.data
        .map(function (item) {
          return {
            type_id: text(item.id),
            type_name: text(item.name),
          };
        })
        .filter(function (item) {
          return item.type_id && item.type_name;
        });
    }
  } catch (_) {
    list = [];
  }
  if (!list.length) list = FALLBACK_CATEGORIES.slice();
  const seenId = {};
  const seenName = {};
  const out = [];
  for (let i = 0; i < list.length; i++) {
    const item = list[i];
    const id = text(item.type_id);
    const name = text(item.type_name);
    if (!id || !name || seenId[id] || seenName[name] || name === '全部') continue;
    if (id === '21' || id === '22') continue;
    if (/^cctv$/i.test(name) || /^地方(卫视|频道)$/.test(name)) continue;
    seenId[id] = true;
    seenName[name] = true;
    out.push({ type_id: id, type_name: name });
  }
  let hasNetflix = false;
  for (let i = 0; i < out.length; i++) {
    if (out[i].type_name === '奈飞专区') hasNetflix = true;
  }
  if (!hasNetflix) {
    let insertAt = -1;
    for (let i = 0; i < out.length; i++) {
      if (out[i].type_name === '4K专区') {
        insertAt = i + 1;
        break;
      }
    }
    if (insertAt >= 0) {
      out.splice(insertAt, 0, { type_id: '115', type_name: '奈飞专区' });
    } else {
      out.push({ type_id: '115', type_name: '奈飞专区' });
    }
  }
  categoryCache = out;
  categoryNames = {};
  for (let i = 0; i < out.length; i++) {
    categoryNames[out[i].type_id] = out[i].type_name;
  }
  return out;
}

async function getPlayGroups() {
  if (sourceCache) return sourceCache;
  let list = FALLBACK_SOURCES.slice();
  try {
    const data = await fetchJson(BASE + '/api/v3/drama/playGroups');
    if (data && data.code === 200 && Array.isArray(data.data)) {
      const fetched = data.data
        .map(function (item) {
          return {
            value: text(item.value),
            label: text(item.label),
          };
        })
        .filter(function (item) {
          return item.value;
        });
      if (fetched.length) list = fetched;
    }
  } catch (_) {}
  const seen = {};
  const out = [];
  for (let i = 0; i < list.length; i++) {
    const item = list[i];
    if (!item.value || seen[item.value]) continue;
    seen[item.value] = true;
    out.push({ value: item.value, label: item.label || item.value });
  }
  sourceCache = out;
  return out;
}

function ensureHlsUrl(url, source) {
  const value = text(url);
  if (!/^https?:\/\//i.test(value)) return value;
  const key = text(source).toLowerCase();
  if (key !== 'cctv' && key !== 'zb') return value;
  const schemeEnd = value.indexOf('://');
  if (schemeEnd < 0) return value;
  const pathStart = value.indexOf('/', schemeEnd + 3);
  if (pathStart < 0) return value;
  const hashIndex = value.indexOf('#');
  const beforeHash = hashIndex >= 0 ? value.slice(0, hashIndex) : value;
  const hash = hashIndex >= 0 ? value.slice(hashIndex) : '';
  const queryIndex = beforeHash.indexOf('?');
  const query = queryIndex >= 0 ? beforeHash.slice(queryIndex) : '';
  const base = queryIndex >= 0 ? beforeHash.slice(0, queryIndex) : beforeHash;
  const urlPath = base.slice(pathStart);
  if (/\.m3u8$/i.test(urlPath)) return value;
  if (!/\.php$/i.test(urlPath)) return value;
  return base + '/index.m3u8' + query + hash;
}

function headerValue(headers, name) {
  const wanted = String(name || '').toLowerCase();
  for (const key in headers || {}) {
    if (String(key).toLowerCase() === wanted) return text(headers[key]);
  }
  return '';
}

function resolveRelativeUrl(location, base) {
  const loc = text(location);
  if (!loc) return '';
  if (/^https?:\/\//i.test(loc)) return loc;
  if (loc.indexOf('//') === 0) {
    const scheme = base.slice(0, base.indexOf(':') + 1);
    return scheme + loc;
  }
  const clean = base.split('#')[0].split('?')[0];
  const schemeEnd = clean.indexOf('://');
  if (schemeEnd < 0) return '';
  let originEnd = clean.indexOf('/', schemeEnd + 3);
  if (originEnd < 0) originEnd = clean.length;
  const origin = clean.slice(0, originEnd);
  let path = clean.slice(originEnd) || '/';
  if (loc.charAt(0) === '/') {
    path = loc;
  } else {
    path = path.slice(0, path.lastIndexOf('/') + 1) + loc;
  }
  const parts = path.split('/');
  const out = [];
  for (let i = 1; i < parts.length; i++) {
    const part = parts[i];
    if (!part || part === '.') continue;
    if (part === '..') {
      if (out.length) out.pop();
      continue;
    }
    out.push(part);
  }
  return origin + '/' + out.join('/');
}

async function resolveRedirectUrl(url, source) {
  let value = text(url);
  const key = text(source).toLowerCase();
  if ((key !== 'cctv' && key !== 'zb') || !/^https?:\/\//i.test(value)) {
    return value;
  }
  for (let i = 0; i < 3; i++) {
    let response;
    try {
      response = await fetch(value, {
        method: 'GET',
        headers: { 'User-Agent': UA, Referer: BASE + '/' },
        redirect: 'manual',
        timeoutMs: 15000,
      });
    } catch (_) {
      break;
    }
    if (!response || response.status < 300 || response.status >= 400) break;
    const location = headerValue(response.headers, 'location');
    if (!location) break;
    const next = resolveRelativeUrl(location, value);
    if (!next || next === value) break;
    value = next;
  }
  return value;
}

function mapJsonItem(item) {
  if (!item) return null;
  const id = text(item.id);
  const name = text(item.name);
  if (!id || !name) return null;
  const cover = item.coverImage || {};
  const remark = text(item.remark);
  const categoryId = item.cateType2 != null ? item.cateType2 : item.type;
  return {
    vod_id: id,
    vod_name: name,
    vod_pic: pickPic(cover.path, cover.thumbnailPath),
    vod_content: text(item.intro || item.brief || item.description),
    vod_remarks: remark,
    vod_episodes: episodesFromRemark(remark),
    vod_category: categoryName(categoryId),
  };
}

// ---------------------------------------------------------------- protobuf 解析

function isLatin1(value) {
  for (let i = 0; i < value.length; i++) {
    if (value.charCodeAt(i) > 255) return false;
  }
  return true;
}

function parseFields(value) {
  const fields = [];
  let index = 0;
  const length = value.length;

  function readVarint() {
    let result = 0;
    let shift = 0;
    let byte = 0;
    do {
      if (index >= length) throw new Error('varint 越界');
      byte = value.charCodeAt(index++) & 255;
      result += (byte & 127) * Math.pow(2, shift);
      shift += 7;
      if (shift > 63) throw new Error('varint 过长');
    } while (byte & 128);
    return result;
  }

  while (index < length) {
    const key = readVarint();
    const num = Math.floor(key / 8);
    const wire = key & 7;
    if (wire === 0) {
      fields.push({ num: num, wire: wire, value: readVarint() });
    } else if (wire === 1) {
      index += 8;
      fields.push({ num: num, wire: wire, value: null });
    } else if (wire === 2) {
      const size = readVarint();
      if (index + size > length) throw new Error('字段长度越界');
      const bytes = value.substr(index, size);
      index += size;
      fields.push({ num: num, wire: wire, value: bytes });
    } else if (wire === 5) {
      index += 4;
      fields.push({ num: num, wire: wire, value: null });
    } else {
      throw new Error('未知 wire 类型');
    }
  }
  return fields;
}

function lastField(fields, num, wire) {
  let found = null;
  for (let i = 0; i < fields.length; i++) {
    if (fields[i].num === num && (wire == null || fields[i].wire === wire)) {
      found = fields[i];
    }
  }
  return found;
}

function allFields(fields, num, wire) {
  const out = [];
  for (let i = 0; i < fields.length; i++) {
    if (fields[i].num === num && (wire == null || fields[i].wire === wire)) {
      out.push(fields[i]);
    }
  }
  return out;
}

function fieldText(fields, num) {
  const field = lastField(fields, num, 2);
  return field ? bytesToUtf8(field.value) : '';
}

function fieldInt(fields, num) {
  const field = lastField(fields, num, 0);
  return field ? Number(field.value) : 0;
}

function bytesToUtf8(value) {
  let out = '';
  let i = 0;
  const length = value.length;
  while (i < length) {
    const first = value.charCodeAt(i++) & 255;
    if (first < 128) {
      out += String.fromCharCode(first);
      continue;
    }
    if (first >= 192 && first < 224 && i < length) {
      const second = value.charCodeAt(i++) & 255;
      if (second >= 128 && second < 192) {
        out += String.fromCharCode(((first & 31) << 6) | (second & 63));
        continue;
      }
      out += '\uFFFD';
      continue;
    }
    if (first >= 224 && first < 240 && i + 1 < length) {
      const second = value.charCodeAt(i++) & 255;
      const third = value.charCodeAt(i++) & 255;
      if (second >= 128 && second < 192 && third >= 128 && third < 192) {
        out += String.fromCharCode(
          ((first & 15) << 12) | ((second & 63) << 6) | (third & 63),
        );
        continue;
      }
      out += '\uFFFD';
      continue;
    }
    if (first >= 240 && first < 248 && i + 2 < length) {
      const second = value.charCodeAt(i++) & 255;
      const third = value.charCodeAt(i++) & 255;
      const fourth = value.charCodeAt(i++) & 255;
      if (
        second >= 128 &&
        second < 192 &&
        third >= 128 &&
        third < 192 &&
        fourth >= 128 &&
        fourth < 192
      ) {
        let code =
          ((first & 7) << 18) |
          ((second & 63) << 12) |
          ((third & 63) << 6) |
          (fourth & 63);
        code -= 0x10000;
        out += String.fromCharCode(0xd800 | (code >> 10), 0xdc00 | (code & 1023));
        continue;
      }
      out += '\uFFFD';
      continue;
    }
    out += '\uFFFD';
  }
  return out;
}

function parseCover(bytes) {
  const fields = parseFields(bytes);
  return {
    path: fieldText(fields, 1),
    thumbnailPath: fieldText(fields, 2),
  };
}

function parseVideo(bytes) {
  const fields = parseFields(bytes);
  const path = fieldText(fields, 4);
  if (!path) return null;
  const source = fieldText(fields, 9) || fieldText(fields, 11);
  return {
    path: path,
    source: source || sourceFromPath(path),
    sourceCn: fieldText(fields, 10),
    title: fieldText(fields, 3) || fieldText(fields, 2),
    episode: fieldInt(fields, 13),
  };
}

function parseDetailProto(raw) {
  const top = parseFields(raw);
  const code = fieldInt(top, 1);
  const dataField = lastField(top, 3, 2);
  if (code !== 200 || !dataField) return null;
  const data = parseFields(dataField.value);
  const coverField = lastField(data, 2, 2);
  const cover = coverField ? parseCover(coverField.value) : { path: '', thumbnailPath: '' };
  let videos = allFields(data, 29, 2)
    .map(function (field) {
      try {
        return parseVideo(field.value);
      } catch (_) {
        return null;
      }
    })
    .filter(function (video) {
      return !!video;
    });
  if (!videos.length) {
    videos = allFields(data, 30, 2)
      .map(function (field) {
        try {
          return parseVideo(field.value);
        } catch (_) {
          return null;
        }
      })
      .filter(function (video) {
        return !!video;
      });
  }
  return {
    id: String(fieldInt(data, 4)),
    name: fieldText(data, 9),
    pic: pickPic(cover.path, cover.thumbnailPath),
    content: fieldText(data, 6) || fieldText(data, 7),
    remark: fieldText(data, 26),
    cateType2: fieldInt(data, 15),
    videos: videos,
  };
}

function playUrlFromProto(raw) {
  const top = parseFields(raw);
  if (fieldInt(top, 1) !== 200) return '';
  const dataField = lastField(top, 3, 2);
  if (!dataField) return '';
  const data = parseFields(dataField.value);
  const url = fieldText(data, 1);
  if (/^https?:\/\//i.test(url)) return url;
  return '';
}

// ---------------------------------------------------------------- 播放地址

function sourceFromPath(path) {
  const value = text(path);
  if (!value) return '';
  if (/^https?:\/\//i.test(value)) return 'auto';
  const match = value.match(/^([A-Za-z0-9_]+)-/);
  return match ? match[1] : '';
}

function encodePlayId(source, path) {
  return encodeURIComponent(text(source)) + '|' + encodeURIComponent(text(path));
}

function cleanLabel(value) {
  const label = text(value).replace(/[#$]/g, ' ').replace(/\s+/g, ' ');
  return label.slice(0, 60) || '正片';
}

function cleanRouteName(value) {
  return text(value).replace(/\$\$\$/g, ' ').replace(/[#]/g, ' ').slice(0, 40) || '默认线路';
}

function groupVideos(videos) {
  const order = [];
  const groups = {};
  const seen = {};
  for (let i = 0; i < videos.length; i++) {
    const video = videos[i];
    if (!video || !text(video.path)) continue;
    const source = text(video.source) || sourceFromPath(video.path);
    const routeKey = source || '默认线路';
    const key = routeKey + '\u0000' + text(video.path);
    if (seen[key]) continue;
    seen[key] = true;
    if (!groups[routeKey]) {
      groups[routeKey] = {
        source: source || '默认线路',
        name: cleanRouteName(video.sourceCn || source || '默认线路'),
        chapters: [],
      };
      order.push(routeKey);
    }
    const title = cleanLabel(
      video.title || (video.episode ? '第' + video.episode + '集' : '第' + (groups[routeKey].chapters.length + 1) + '集'),
    );
    groups[routeKey].chapters.push(title + '$' + encodePlayId(source || '默认线路', video.path));
  }
  const routes = [];
  for (let i = 0; i < order.length; i++) {
    const group = groups[order[i]];
    if (group && group.chapters.length) routes.push(group);
  }
  return routes;
}

function buildVod(id, name, pic, content, remark, videos, cateType2) {
  const routes = groupVideos(videos || []);
  if (String(cateType2) === '1' && routes.length && routes[0].source === 'Ksvideo') {
    let firstB = -1;
    for (let i = 0; i < routes.length; i++) {
      if (routes[i].source === 'bfzym3u8') {
        firstB = i;
        break;
      }
    }
    if (firstB > 0) {
      const movieRoute = routes.splice(firstB, 1)[0];
      routes.unshift(movieRoute);
    }
  }
  const usedNames = {};
  const playFrom = [];
  const playUrl = [];
  let maxEpisodes = 0;
  for (let i = 0; i < routes.length; i++) {
    let routeName = routes[i].name || routes[i].source || '默认线路';
    if (usedNames[routeName]) routeName = routeName + ' - ' + (routes[i].source || (i + 1));
    usedNames[routeName] = true;
    playFrom.push(routeName);
    playUrl.push(routes[i].chapters.join('#'));
    if (routes[i].chapters.length > maxEpisodes) maxEpisodes = routes[i].chapters.length;
  }
  return {
    vod_id: text(id),
    vod_name: text(name) || '小苹果影视 ' + text(id),
    vod_pic: httpsUrl(pic),
    vod_content: text(content),
    vod_remarks: text(remark),
    vod_episodes: maxEpisodes,
    vod_play_from: playFrom.join('$$$'),
    vod_play_url: playUrl.join('$$$'),
  };
}

function mapJsonVideos(videos) {
  const out = [];
  for (let i = 0; i < (videos || []).length; i++) {
    const video = videos[i] || {};
    if (!text(video.path)) continue;
    out.push({
      path: text(video.path),
      source: text(video.source) || text(video.sourceOld),
      sourceCn: text(video.sourceCn),
      title: text(video.titleOld) || text(video.title),
      episode: Number(video.episode) || 0,
    });
  }
  return out;
}

function cleanTextSegment(value) {
  let out = '';
  for (let i = 0; i < value.length; i++) {
    const code = value.charCodeAt(i);
    if (code === 0xfffd || code < 32 || code === 127) break;
    out += value.charAt(i);
  }
  return out.trim();
}

async function extractVideosFromText(raw) {
  const sources = await getPlayGroups();
  const codes = [];
  const labels = {};
  for (let i = 0; i < sources.length; i++) {
    codes.push(sources[i].value);
    labels[sources[i].value] = sources[i].label;
  }
  const occurrences = [];
  for (let i = 0; i < codes.length; i++) {
    const code = codes[i];
    let start = 0;
    while (start < raw.length) {
      const pos = raw.indexOf(code, start);
      if (pos < 0) break;
      if (
        pos >= 2 &&
        raw.charAt(pos - 2) === 'J' &&
        raw.charCodeAt(pos - 1) === code.length
      ) {
        occurrences.push({ index: pos, code: code });
      }
      start = pos + code.length;
    }
  }
  occurrences.sort(function (a, b) {
    return a.index - b.index;
  });
  const videos = [];
  for (let i = 0; i < occurrences.length; i++) {
    const sourceIndex = occurrences[i].index;
    const code = occurrences[i].code;
    if (sourceIndex < 2) continue;
    const quoteIndex = raw.lastIndexOf('"', sourceIndex - 1);
    if (quoteIndex < 0 || sourceIndex - quoteIndex > 2500) continue;
    const pathEnd = sourceIndex - 2;
    if (pathEnd <= quoteIndex + 1) continue;
    const segment = raw.slice(quoteIndex + 1, pathEnd);
    if (!segment) continue;
    let skip = segment.charCodeAt(0) < 128 ? 1 : 2;
    let path = cleanTextSegment(segment.slice(skip));
    if (!path || path.charCodeAt(0) === 0xfffd || path.charCodeAt(0) < 32) {
      const alternate = cleanTextSegment(segment.slice(skip + 1));
      if (alternate) path = alternate;
    }
    if (!path) continue;

    const oldTitleTag = raw.lastIndexOf('\x1a', quoteIndex - 1);
    const titleTag = raw.lastIndexOf('\x12', quoteIndex - 1);
    const tagIndex = oldTitleTag > titleTag ? oldTitleTag : titleTag;
    let title = '';
    if (tagIndex >= 0 && quoteIndex - tagIndex < 500) {
      const titleSegment = raw.slice(tagIndex + 1, quoteIndex);
      if (titleSegment) {
        const titleSkip = titleSegment.charCodeAt(0) < 128 ? 1 : 2;
        title = cleanTextSegment(titleSegment.slice(titleSkip));
      }
    }

    videos.push({
      path: path,
      source: code,
      sourceCn: labels[code] || code,
      title: title,
    });
  }
  return videos;
}

async function fetchDebugDetail(id) {
  const data = await fetchJson(
    BASE + '/api/v3/debug/drama/popular?vodIds=' + encodeURIComponent(text(id)),
  );
  const list = data && data.data && data.data.list;
  return Array.isArray(list) && list.length ? list[0] : null;
}

function parseJsonField(value, fallback) {
  if (Array.isArray(value)) return value;
  if (!value) return fallback;
  try {
    const parsed = JSON.parse(text(value));
    return Array.isArray(parsed) ? parsed : fallback;
  } catch (_) {
    return fallback;
  }
}

async function fetchTagItems(name) {
  if (!categoryTagCache) {
    try {
      const data = await fetchJson(BASE + '/api/v3/categorytags/list');
      categoryTagCache =
        data && data.code === 200 && Array.isArray(data.data) ? data.data : [];
    } catch (_) {
      categoryTagCache = [];
    }
  }
  let tag = null;
  for (let i = 0; i < categoryTagCache.length; i++) {
    if (text(categoryTagCache[i].name) === name) {
      tag = categoryTagCache[i];
      break;
    }
  }
  if (!tag) return [];
  const entries = [];
  const seen = {};
  const sections = parseJsonField(tag.sectionList, []);
  for (let i = 0; i < sections.length; i++) {
    const list = parseJsonField(sections[i].vodList, []);
    for (let j = 0; j < list.length; j++) {
      const id = text(list[j].id);
      if (!id || seen[id]) continue;
      seen[id] = true;
      entries.push({ id: id, name: text(list[j].name) });
    }
  }
  if (!entries.length) return [];
  const byId = {};
  for (let i = 0; i < entries.length; i += 30) {
    const batch = entries.slice(i, i + 30);
    const ids = [];
    for (let j = 0; j < batch.length; j++) ids.push(batch[j].id);
    try {
      const data = await fetchJson(
        BASE + '/api/v3/debug/drama/popular?vodIds=' + ids.join(','),
      );
      const list = data && data.data && data.data.list;
      if (Array.isArray(list)) {
        for (let j = 0; j < list.length; j++) {
          const mapped = mapJsonItem(list[j]);
          if (mapped) byId[mapped.vod_id] = mapped;
        }
      }
    } catch (_) {}
  }
  const items = [];
  for (let i = 0; i < entries.length; i++) {
    const mapped = byId[entries[i].id];
    if (mapped) {
      items.push(mapped);
      continue;
    }
    items.push({
      vod_id: entries[i].id,
      vod_name: entries[i].name || '小苹果影视 ' + entries[i].id,
      vod_pic: '',
      vod_content: '',
      vod_remarks: '',
      vod_episodes: 0,
      vod_category: name,
    });
  }
  return items;
}

// ---------------------------------------------------------------- 必选函数

async function init(ext) {
  return true;
}

async function home(filter) {
  const categories = await getCategories();
  return { class: categories, filters: {} };
}

async function category(tid, page, filter, extend) {
  const pg = Number(page) || 1;
  const categoryName = categoryNames[text(tid)] || '';
  if (categoryName === '4K专区' || categoryName === '奈飞专区') {
    const items = await fetchTagItems(categoryName);
    if (items.length) {
      return {
        page: 1,
        pagecount: 1,
        limit: items.length,
        total: items.length,
        list: items,
      };
    }
  }
  let url = BASE + '/api/v3/debug/drama/list?page=' + pg + '&pagesize=' + PAGE_SIZE;
  const typeId = text(tid);
  if (typeId) url += '&typeId1=' + encodeURIComponent(typeId);
  const data = await fetchJson(url);
  const rawList = data && data.data && data.data.list ? data.data.list : [];
  const items = [];
  for (let i = 0; i < rawList.length; i++) {
    const item = mapJsonItem(rawList[i]);
    if (item) items.push(item);
  }
  return {
    page: pg,
    pagecount: items.length === 0 ? pg : items.length < PAGE_SIZE ? pg : pg + 1,
    limit: items.length,
    total: items.length,
    list: items,
  };
}

async function detail(id) {
  const sourceId = text(id);
  let raw = '';
  try {
    raw = await fetchRaw(
      BASE + '/api/proto//v5/drama/getDetail?id=' + encodeURIComponent(sourceId),
      { headers: { Accept: 'application/x-protobuf' }, timeoutMs: 30000 },
    );
  } catch (_) {
    raw = '';
  }

  let proto = null;
  if (raw && isLatin1(raw)) {
    try {
      proto = parseDetailProto(raw);
    } catch (_) {
      proto = null;
    }
  }

  if (proto && proto.videos && proto.videos.length) {
    if (!proto.name || !proto.pic) {
      try {
        const debug = await fetchDebugDetail(sourceId);
        if (debug) {
          if (!proto.name) proto.name = text(debug.name);
          if (!proto.pic) proto.pic = pickPic(
            (debug.coverImage || {}).path,
            (debug.coverImage || {}).thumbnailPath,
          );
          if (!proto.content) proto.content = text(debug.intro || debug.brief);
          if (!proto.remark) proto.remark = text(debug.remark);
        }
      } catch (_) {}
    }
    return {
      list: [
        buildVod(
          proto.id || sourceId,
          proto.name,
          proto.pic,
          proto.content,
          proto.remark,
          proto.videos,
          proto.cateType2,
        ),
      ],
    };
  }

  let textVideos = [];
  if (!proto && raw && !isLatin1(raw)) {
    try {
      textVideos = await extractVideosFromText(raw);
    } catch (_) {
      textVideos = [];
    }
  }
  if (textVideos.length) {
    let debugItem = null;
    try {
      debugItem = await fetchDebugDetail(sourceId);
    } catch (_) {
      debugItem = null;
    }
    const mappedDebug = mapJsonItem(debugItem) || {};
    return {
      list: [
        buildVod(
          mappedDebug.vod_id || sourceId,
          mappedDebug.vod_name,
          mappedDebug.vod_pic,
          mappedDebug.vod_content,
          mappedDebug.vod_remarks,
          textVideos,
          debugItem ? debugItem.cateType2 : 0,
        ),
      ],
    };
  }

  let item = null;
  try {
    item = await fetchDebugDetail(sourceId);
  } catch (_) {
    item = null;
  }
  if (!item) {
    if (proto) {
      return {
        list: [
          buildVod(
            proto.id || sourceId,
            proto.name,
            proto.pic,
            proto.content,
            proto.remark,
            proto.videos,
            proto.cateType2,
          ),
        ],
      };
    }
    return { list: [] };
  }
  const mapped = mapJsonItem(item) || {};
  let videos = mapJsonVideos(item.videos);
  if (!videos.length) videos = mapJsonVideos(item.downloads);
  return {
    list: [
      buildVod(
        mapped.vod_id || sourceId,
        mapped.vod_name,
        mapped.vod_pic,
        mapped.vod_content,
        mapped.vod_remarks,
        videos,
        item.cateType2,
      ),
    ],
  };
}

async function play(flag, id, flags) {
  let target = text(id);
  let source = '';
  let path = target;
  const divider = target.indexOf('|');
  if (divider >= 0) {
    source = decodeURIComponent(target.slice(0, divider));
    path = decodeURIComponent(target.slice(divider + 1));
  } else {
    source = sourceFromPath(path);
    const route = text(flag);
    if ((!source || source === 'auto') && route && route !== '默认线路') {
      source = route;
    }
  }
  if (!path) return { parse: 0, url: '', header: {}, error: 'NO_STREAM' };

  try {
    const query =
      'vodPlayFrom=' +
      encodeURIComponent(source || 'auto') +
      '&playUrl=' +
      encodeURIComponent(path);
    const raw = await fetchRaw(
      BASE + '/api/proto/v4/videoUsableUrl?' + query,
      { headers: { Accept: 'application/x-protobuf' }, timeoutMs: 25000 },
    );
    let url = '';
    if (raw && isLatin1(raw)) {
      try {
        url = playUrlFromProto(raw);
      } catch (_) {
        url = '';
      }
    }
    if (!url) {
      const match = raw.match(/https?:\/\/[A-Za-z0-9\-._~:\/?#\[\]@!$&'()*+,;=%]+/);
      if (match) url = match[0];
    }
    url = await resolveRedirectUrl(url, source);
    url = ensureHlsUrl(url, source);
    if (url) {
      return {
        parse: 0,
        url: url,
        header: { 'User-Agent': UA, Referer: BASE + '/' },
      };
    }
  } catch (_) {}

  if (/^https?:\/\//i.test(path)) {
    const resolved = await resolveRedirectUrl(path, source);
    return {
      parse: 0,
      url: ensureHlsUrl(resolved, source),
      header: { 'User-Agent': UA, Referer: BASE + '/' },
    };
  }
  return { parse: 0, url: '', header: {}, error: 'NO_STREAM' };
}

async function search(word, quick, page) {
  const pg = Number(page) || 1;
  const keyword = text(word);
  const data = await fetchJson(
    BASE +
      '/api/v3/debug/drama/search?searchKeys=' +
      encodeURIComponent(keyword) +
      '&page=' +
      pg +
      '&pagesize=' +
      PAGE_SIZE,
  );
  const rawList = data && data.data && data.data.list ? data.data.list : [];
  const items = [];
  for (let i = 0; i < rawList.length; i++) {
    const item = mapJsonItem(rawList[i]);
    if (item) items.push(item);
  }
  return {
    page: pg,
    pagecount: items.length === 0 ? pg : items.length < PAGE_SIZE ? pg : pg + 1,
    limit: items.length,
    total: items.length,
    list: items,
  };
}

var spider = {
  meta: meta,
  init: init,
  home: home,
  category: category,
  detail: detail,
  play: play,
  search: search,
};
if (typeof module !== 'undefined' && module.exports) module.exports = spider;
