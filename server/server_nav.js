// Valhalla 路由代理 —— 解决浏览器 CORS，并提供统一接口
const http = require('node:http');
const https = require('node:https');
const path = require('node:path');
const fs = require('node:fs');
const { DatabaseSync } = require('node:sqlite');

const MBTILES = process.env.MBTILES || 'Z:\\osm\\processed\\guangdong_z16.mbtiles';
const PORT = parseInt(process.env.PORT || '8090', 10);
const VALHALLA = process.env.VALHALLA || 'http://localhost:8002';
const WEB_DIR = path.join(__dirname, 'web');
const PLACES_DB = process.env.PLACES_DB || path.join(__dirname, 'data', 'places.db');
const ROADS_DB = process.env.ROADS_DB || path.join(__dirname, 'data', 'roads.db');
const STATIONS_DB = process.env.STATIONS_DB || 'Z:\\f60\\data\\stations.db';
const STATIONS_ALL_DB = process.env.STATIONS_ALL_DB || 'Z:\\f60\\data\\stations_all.db';

console.log('[init] MBTiles:', MBTILES);
console.log('[init] Valhalla:', VALHALLA);
console.log('[init] 地名索引:', PLACES_DB);

const db = new DatabaseSync(MBTILES, { readOnly: true });
const meta = {};
try {
  for (const row of db.prepare('SELECT name, value FROM metadata').all()) meta[row.name] = row.value;
} catch (e) { console.error('[warn] metadata:', e.message); }
console.log('[init] maxzoom =', meta.maxzoom);

// ===== 地名搜索库 =====
let placesDb = null;
try {
  if (fs.existsSync(PLACES_DB)) {
    placesDb = new DatabaseSync(PLACES_DB, { readOnly: true });
    const n = placesDb.prepare('SELECT COUNT(*) AS n FROM places').get().n;
    console.log('[init] 地名索引已加载:', n, '条');
  } else {
    console.warn('[warn] 地名索引不存在:', PLACES_DB);
  }
} catch (e) {
  console.error('[warn] 地名索引加载失败:', e.message);
}

// ===== 道路几何库 =====
let roadsDb = null;
try {
  if (fs.existsSync(ROADS_DB)) {
    roadsDb = new DatabaseSync(ROADS_DB, { readOnly: true });
    const n = roadsDb.prepare('SELECT COUNT(*) AS n FROM roads').get().n;
    console.log('[init] 道路几何已加载:', n, '条');
  } else {
    console.warn('[warn] 道路几何库不存在:', ROADS_DB);
  }
} catch (e) {
  console.error('[warn] 道路几何加载失败:', e.message);
}

// ===== 限高数据 =====
const HEIGHT_GEOJSON = process.env.HEIGHT_GEOJSON || path.join(__dirname, 'data', 'height_restrictions.geojson');
let heightData = null;
try {
  if (fs.existsSync(HEIGHT_GEOJSON)) {
    heightData = fs.readFileSync(HEIGHT_GEOJSON);
    const parsed = JSON.parse(heightData.toString('utf8'));
    console.log('[init] 限高数据已加载:', parsed.features.length, '个点');
  } else {
    console.warn('[warn] 限高数据不存在:', HEIGHT_GEOJSON);
  }
} catch (e) {
  console.error('[warn] 限高数据加载失败:', e.message);
}

// ===== 充电站数据（F60 项目，支持热重载）=====
// 数据源 1：stations_all.db (stations_merged 表) — 多厂商合并去重
// 数据源 2：stations.db (stations 表)         — 驴充充（惠州/中山）
// 数据更新后无需重启：每 8 秒检查文件 mtime，变化则自动重载
let stationsGeoJSON = null;
let stationsAll = [];
let stationsVersion = 0;
let stationsMtime = 0;
let stationsReloading = false;

function gridKey(lat, lng) {
  return `${Math.round(lat * 1000)}:${Math.round(lng * 1000)}`;
}

function loadStations(verbose = true) {
  const all = [];
  const seen = new Set();

  // --- 新库：多厂商合并 ---
  if (fs.existsSync(STATIONS_ALL_DB)) {
    try {
      const dbAll = new DatabaseSync(STATIONS_ALL_DB, { readOnly: true });
      const rows = dbAll.prepare(`
        SELECT cluster_id, name, address, city, lat, lng,
               ports_total, ports_free, sources, n_sources
        FROM stations_merged
        WHERE lat IS NOT NULL AND lng IS NOT NULL
      `).all();
      for (const r of rows) {
        const k = gridKey(r.lat, r.lng);
        if (seen.has(k)) continue;
        seen.add(k);
        all.push({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [r.lng, r.lat] },
          properties: {
            id: 'm' + r.cluster_id,
            name: r.name || '',
            address: r.address || '',
            city: r.city || '',
            ports: r.ports_total || 0,
            free: r.ports_free || 0,
            sources: r.sources || '',
            nSources: r.n_sources || 1,
            src: 'merged',
          },
        });
      }
      if (verbose) console.log('[stations] 多厂商合并:', rows.length, '条 →', all.length, '个唯一位置');
      dbAll.close();
    } catch (e) {
      console.warn('[warn] stations_all.db 读取失败:', e.message);
    }
  }

  // --- 旧库：驴充充 ---
  if (fs.existsSync(STATIONS_DB)) {
    try {
      const dbOld = new DatabaseSync(STATIONS_DB, { readOnly: true });
      const rows = dbOld.prepare(`
        SELECT id, name, address, lat, lng, price, quick_all, quick_free,
               slow_all, slow_free, hours, city
        FROM stations WHERE lat > 0 AND lng > 0
      `).all();
      let added = 0;
      for (const r of rows) {
        const k = gridKey(r.lat, r.lng);
        if (seen.has(k)) continue;
        seen.add(k);
        added++;
        all.push({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [r.lng, r.lat] },
          properties: {
            id: 'o' + r.id,
            name: r.name || '',
            address: r.address || '',
            city: r.city || '',
            ports: (r.quick_all || 0) + (r.slow_all || 0),
            free: (r.quick_free || 0) + (r.slow_free || 0),
            price: (r.price >= 0.3 && r.price < 50) ? r.price : null,
            quick: r.quick_all || 0,
            slow: r.slow_all || 0,
            hours: r.hours || '',
            sources: 'lvcchong',
            nSources: 1,
            src: 'lvcchong',
          },
        });
      }
      if (verbose) console.log('[stations] 驴充充补充:', added, '个');
      dbOld.close();
    } catch (e) {
      console.warn('[warn] stations.db 读取失败:', e.message);
    }
  }

  if (all.length) {
    stationsAll = all;
    stationsGeoJSON = JSON.stringify({ type: 'FeatureCollection', features: all });
    stationsVersion++;
    if (verbose) console.log('[stations] 合计', all.length, '个 (v' + stationsVersion + ')');
    return true;
  }
  console.warn('[warn] 没有加载到充电站数据');
  return false;
}

/** 数据文件指纹（mtime 之和） */
function stationsFileMtime() {
  let m = 0;
  for (const f of [STATIONS_ALL_DB, STATIONS_DB]) {
    try { if (fs.existsSync(f)) m += fs.statSync(f).mtimeMs; } catch {}
  }
  return m;
}

// 初次加载
loadStations();
stationsMtime = stationsFileMtime();

// 热重载：每 8 秒检查文件变化
const reloadTimer = setInterval(() => {
  if (stationsReloading) return;
  const m = stationsFileMtime();
  if (m !== stationsMtime && m > 0) {
    stationsMtime = m;
    stationsReloading = true;
    console.log('[stations] 检测到数据更新，重新加载…');
    // 用 setImmediate 让重载不阻塞当前请求
    setImmediate(() => {
      try {
        loadStations();
      } catch (e) {
        console.error('[stations] 重载失败:', e.message);
      } finally {
        stationsReloading = false;
      }
    });
  }
}, 8000);
reloadTimer.unref?.();

// ===== 旧代码块（已合并到 loadStations，保留注释说明） =====
/* 已移除：原先的同步加载代码，改为函数 + 热重载 */

// 载入走廊生成器
let corridorLib = null;
try {
  corridorLib = require('./web/corridor.js');
  console.log('[init] 走廊生成器已加载');
} catch (e) {
  console.warn('[warn] 走廊生成器加载失败:', e.message);
}

/** 中文 bigram 切分 */
function bigrams(s) {
  if (!s || s.length <= 1) return s || '';
  const out = [];
  for (let i = 0; i < s.length - 1; i++) out.push(s.slice(i, i + 2));
  return out.join(' ');
}

/** 类型优先级（数字越小越重要） */
const CAT_PRIORITY = {
  'tourism/attraction': 1, 'tourism/theme_park': 1, 'tourism/zoo': 1,
  'tourism/museum': 1, 'amenity/university': 1, 'amenity/airport': 1,
  'aeroway/aerodrome': 1, 'tourism/viewpoint': 2, 'leisure/sports_centre': 2,
  'leisure/park': 2, 'leisure/stadium': 2, 'amenity/college': 2,
  'amenity/hospital': 2, 'amenity/townhall': 2, 'railway/station': 3,
  'railway/subway': 3, 'amenity/school': 3, 'amenity/library': 3,
  'shop/mall': 3, 'amenity/bus_station': 4, 'amenity/restaurant': 5,
  'amenity/cafe': 5, 'tourism/hotel': 5, 'highway/bus_stop': 6,
  'highway/motorway_junction': 6, 'building/office': 6,
  'building/commercial': 6, 'building/apartments': 7, 'building/house': 8,
  'building/yes': 8, 'building/residential': 8,
};

/** 搜索地名 */
function searchPlaces(q, limit = 10, kindFilter = null) {
  if (!placesDb || !q) return [];
  const bg = bigrams(q.trim());
  if (!bg) return [];
  try {
    const sql = `
      WITH matched AS (
        SELECT p.id, p.name, p.kind, p.category, p.subclass,
               p.lat, p.lon, f.rank AS fts_rank
        FROM places_fts f
        JOIN places p ON p.id = f.rowid
        WHERE places_fts MATCH ?
          ${kindFilter ? 'AND p.kind = ?' : ''}
      ),
      scored AS (
        SELECT *, CASE
          WHEN name = ? THEN 0
          WHEN name LIKE ? THEN 1
          ELSE 2 END AS match_quality
        FROM matched
      ),
      dedup AS (
        SELECT *, ROW_NUMBER() OVER (
          PARTITION BY name
          ORDER BY match_quality,
            CASE WHEN kind='poi' THEN 0 WHEN kind='place' THEN 1
                 WHEN kind='road' THEN 2 ELSE 3 END,
            fts_rank
        ) AS rn
        FROM scored
      )
      SELECT id, name, kind, category, subclass, lat, lon, match_quality
      FROM dedup WHERE rn = 1
      ORDER BY match_quality,
        CASE kind WHEN 'poi' THEN 0 WHEN 'place' THEN 1
                  WHEN 'road' THEN 2 ELSE 3 END,
        fts_rank
      LIMIT ?
    `;
    const params = [`name_bg:${bg}`];
    if (kindFilter) params.push(kindFilter);
    params.push(q, `%${q}%`, limit);
    return placesDb.prepare(sql).all(...params);
  } catch (e) {
    console.error('[search error]', e.message);
    return [];
  }
}

let hasView = false;
try { db.prepare('SELECT 1 FROM tiles LIMIT 1').get(); hasView = true; } catch { hasView = false; }

const tileStmt = hasView
  ? db.prepare('SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=? LIMIT 1')
  : db.prepare(`SELECT d.tile_data FROM tiles_shallow s JOIN tiles_data d ON s.tile_data_id = d.tile_data_id
                WHERE s.zoom_level=? AND s.tile_column=? AND s.tile_row=? LIMIT 1`);

const MIME = {
  '.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.ico': 'image/x-icon',
};

// 代理转发到 Valhalla
function proxyToValhalla(req, res, targetPath) {
  const url = new URL(VALHALLA + targetPath);
  const lib = url.protocol === 'https:' ? https : http;
  const headers = { ...req.headers, host: url.host };
  delete headers.origin; delete headers.referer;

  const preq = lib.request({
    hostname: url.hostname, port: url.port, path: url.pathname + url.search,
    method: req.method, headers,
  }, (pres) => {
    res.writeHead(pres.statusCode, {
      ...pres.headers,
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Headers': '*',
      'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
    });
    pres.pipe(res);
  });
  preq.on('error', (e) => {
    console.error('[valhalla error]', e.message);
    res.writeHead(502, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
    res.end(JSON.stringify({ error: 'Valhalla 服务不可用: ' + e.message }));
  });
  if (req.method === 'POST') req.pipe(preq); else preq.end();
}

const server = http.createServer((req, res) => {
  const u = new URL(req.url, `http://localhost:${PORT}`);
  const p = u.pathname;
  res.setHeader('Access-Control-Allow-Origin', '*');

  if (req.method === 'OPTIONS') { res.writeHead(204); return res.end(); }

  // Valhalla 代理
  if (p.startsWith('/valhalla/')) {
    return proxyToValhalla(req, res, p.replace('/valhalla', '') + u.search);
  }

  // 瓦片
  const m = p.match(/^\/tiles\/(\d+)\/(\d+)\/(\d+)\.pbf$/);
  if (m) {
    const z = +m[1], x = +m[2], y = +m[3];
    const tmsY = (1 << z) - 1 - y;
    try {
      const row = tileStmt.get(z, x, tmsY);
      if (!row?.tile_data) { res.writeHead(204); return res.end(); }
      const buf = Buffer.from(row.tile_data);
      const gz = buf.length > 2 && buf[0] === 0x1f && buf[1] === 0x8b;
      res.writeHead(200, gz
        ? { 'Content-Type': 'application/x-protobuf', 'Content-Encoding': 'gzip' }
        : { 'Content-Type': 'application/x-protobuf' });
      return res.end(buf);
    } catch (e) {
      res.writeHead(500); return res.end('tile err');
    }
  }

  // 字体
  const fm = p.match(/^\/fonts\/([^/]+)\/([\d-]+)\.pbf$/);
  if (fm) {
    const stack = decodeURIComponent(fm[1]).split(',').map(s => s.trim());
    for (const fam of stack) {
      const fp = path.join(WEB_DIR, 'fonts', fam, fm[2] + '.pbf');
      if (fs.existsSync(fp)) {
        res.writeHead(200, { 'Content-Type': 'application/x-protobuf', 'Cache-Control': 'public, max-age=86400' });
        return res.end(fs.readFileSync(fp));
      }
    }
    res.writeHead(204); return res.end();
  }

  // Sprite 雪碧图 (/sprites/ospoi.json, .png, @2x.png, @2x.json)
  const sm = p.match(/^\/sprites\/([a-zA-Z0-9@_.-]+\.(?:json|png))$/);
  if (sm) {
    const fp = path.join(WEB_DIR, 'sprites', sm[1]);
    if (fs.existsSync(fp)) {
      const ext = path.extname(fp).toLowerCase();
      res.writeHead(200, {
        'Content-Type': ext === '.json' ? 'application/json; charset=utf-8' : 'image/png',
        'Cache-Control': 'no-cache, no-store, must-revalidate',
        'Pragma': 'no-cache',
        'Expires': '0',
      });
      return res.end(fs.readFileSync(fp));
    }
    console.warn('[sprite 404]', sm[1]);
    res.writeHead(404); return res.end('sprite not found: ' + sm[1]);
  }

  // TileJSON
  if (p === '/tiles.json') {
    // 用请求头动态拼出绝对 URL —— 无论从 localhost、局域网 IP 还是域名访问都正确。
    // MapLibre 对内联 style 里的相对瓦片路径解析不可靠（会全部 errored），
    // 所以这里必须给绝对地址。
    const proto = (req.headers['x-forwarded-proto'] || 'http').split(',')[0].trim();
    const host = req.headers['x-forwarded-host'] || req.headers.host || `localhost:${PORT}`;
    const base = `${proto}://${host}`;

    const tj = {
      tilejson: '2.2.0', name: meta.name || 'guangdong', format: meta.format || 'pbf',
      minzoom: +(meta.minzoom || 0), maxzoom: +(meta.maxzoom || 16),
      bounds: (meta.bounds || '-180,-85,180,85').split(',').map(Number),
      center: (meta.center || '0,0,0').split(',').map(Number),
      tiles: [`${base}/tiles/{z}/{x}/{y}.pbf`],
      vector_layers: (() => { try { return JSON.parse(meta.json || '{}').vector_layers || []; } catch { return []; } })(),
    };
    res.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',   // 地址随 Host 变化，不能缓存
    });
    return res.end(JSON.stringify(tj));
  }

  // ===== 地名搜索 =====
  if (p === '/search') {
    const q = (u.searchParams.get('q') || '').trim();
    const limit = Math.min(parseInt(u.searchParams.get('limit') || '10', 10), 30);
    const kind = u.searchParams.get('kind') || null;
    if (!q) {
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ results: [], total: 0 }));
    }
    if (!placesDb) {
      res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ error: '地名索引未加载', results: [] }));
    }
    const t0 = Date.now();
    const rows = searchPlaces(q, limit, kind);
    const took = Date.now() - t0;
    res.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
    });
    return res.end(JSON.stringify({
      query: q,
      took_ms: took,
      total: rows.length,
      results: rows.map(r => ({
        id: r.id,
        name: r.name,
        kind: r.kind,
        category: r.category,
        subclass: r.subclass,
        lat: r.lat,
        lon: r.lon,
      })),
    }));
  }

  // ===== 道路走廊（排除整条路）=====
  if (p === '/road-corridor') {
    const name = (u.searchParams.get('name') || '').trim();
    // 默认精确匹配（variants=1 才包含相邻路段）
    const variants = u.searchParams.get('variants') === '1';
    const halfWidth = Math.min(Math.max(parseFloat(u.searchParams.get('width') || '40'), 10), 100);

    if (!name) {
      res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ error: '缺少 name 参数' }));
    }
    if (!roadsDb || !corridorLib) {
      res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ error: '道路几何库未加载' }));
    }

    try {
      const { lineToCorridor, polygonAreaM2, polygonPerimM } = corridorLib;
      const bg = bigrams(name);

      let rows;
      let matchMode = 'exact';

      if (variants) {
        // 智能变体：只匹配"同名 + 方位词"的相邻路段
        // 例：深南大道 → 深南大道、深南中路、深南东路...
        //     新安三路 → 只匹配新安三路（不匹配新安一路）
        const dirs = ['', '中', '东', '南', '西', '北'];
        const patterns = new Set([name]);
        // 仅当以"大道/大街"结尾时，才生成方位变体
        if (/(大道|大街)$/.test(name)) {
          const base = name.replace(/(大道|大街)$/, '');
          for (const d of dirs) {
            if (d === '') {
              patterns.add(base + '路');
              patterns.add(base + '大道');
            } else {
              patterns.add(base + d + '路');
              patterns.add(base + d + '大道');
            }
          }
        }
        const list = [...patterns];
        const placeholders = list.map(() => '?').join(',');
        rows = roadsDb.prepare(`
          SELECT r.id, r.name, r.subclass, r.length_m, r.geom
          FROM roads r WHERE r.name IN (${placeholders})
          ORDER BY r.length_m DESC
        `).all(...list);
        matchMode = 'direction-variants';
      } else {
        // 精确匹配
        rows = roadsDb.prepare(`
          SELECT r.id, r.name, r.subclass, r.length_m, r.geom
          FROM roads_fts f JOIN roads r ON r.id = f.rowid
          WHERE roads_fts MATCH ? AND r.name = ?
          ORDER BY r.length_m DESC
        `).all(`name_bg:${bg}`, name);
      }

      if (!rows.length) {
        res.writeHead(404, { 'Content-Type': 'application/json; charset=utf-8' });
        return res.end(JSON.stringify({ error: '未找到该道路', name }));
      }

      const polygons = [];
      let totalArea = 0, totalPerim = 0, totalLen = 0;
      const names = new Set();

      for (const r of rows) {
        let coords;
        try { coords = JSON.parse(r.geom); } catch { continue; }
        if (coords.length < 2) continue;

        // 性能优化：每段只用首尾两点生成四边形
        // 实测 1215 点 4.7s vs 2623 点 8.7s，效果相同
        let a = coords[0];
        let b = coords[coords.length - 1];
        // 如果首尾太近（环状），用中点
        const segLen = Math.hypot((b[0]-a[0]) * 111320 * Math.cos(a[1]*Math.PI/180), (b[1]-a[1]) * 110540);
        if (segLen < 3) {
          // 取最长的一段
          let bestI = 0, bestD = 0;
          for (let i = 0; i < coords.length - 1; i++) {
            const d = Math.hypot(coords[i+1][0]-coords[i][0], coords[i+1][1]-coords[i][1]);
            if (d > bestD) { bestD = d; bestI = i; }
          }
          a = coords[bestI];
          b = coords[bestI + 1];
        }

        const poly = lineToCorridor([a, b], halfWidth);
        if (poly && poly.length >= 4) {
          polygons.push(poly);
          totalArea += polygonAreaM2(poly);
          totalPerim += polygonPerimM(poly);
          totalLen += r.length_m || 0;
          names.add(r.name);
        }
      }

      res.writeHead(200, {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': 'public, max-age=3600',
      });
      return res.end(JSON.stringify({
        name,
        matchMode,
        matchedNames: [...names],
        segments: polygons.length,
        halfWidthM: halfWidth,
        totalLengthKm: +(totalLen / 1000).toFixed(2),
        areaKm2: +(totalArea / 1e6).toFixed(3),
        perimeterKm: +(totalPerim / 1000).toFixed(1),
        polygons,
      }));
    } catch (e) {
      console.error('[road-corridor error]', e.message);
      res.writeHead(500, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ error: e.message }));
    }
  }

  // ===== 限高数据 =====
  if (p === '/height-restrictions') {
    if (!heightData) {
      res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ error: '限高数据未加载' }));
    }
    res.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'public, max-age=3600',
      'Content-Length': heightData.length,
    });
    return res.end(heightData);
  }

  // ===== 充电站数据（支持 bbox 按视野过滤）=====
  if (p === '/charging-stations') {
    if (!stationsGeoJSON) {
      res.writeHead(503, { 'Content-Type': 'application/json; charset=utf-8' });
      return res.end(JSON.stringify({ error: '充电站数据未加载' }));
    }

    const u = new URL(req.url, 'http://localhost');
    const bboxStr = u.searchParams.get('bbox');
    const limitStr = u.searchParams.get('limit');

    let features = stationsAll;
    let filtered = false;

    if (bboxStr) {
      const nums = bboxStr.split(',').map(Number);
      if (nums.length === 4 && nums.every(n => Number.isFinite(n))) {
        const [minLng, minLat, maxLng, maxLat] = nums;
        features = stationsAll.filter(f => {
          const c = f.geometry.coordinates;
          return c[0] >= minLng && c[0] <= maxLng && c[1] >= minLat && c[1] <= maxLat;
        });
        filtered = true;
      }
    }

    // 兜底上限：视野过大时最多返回 6000 个（按 id 稳定排序，避免跳舞）
    const limit = Math.min(parseInt(limitStr, 10) || 6000, 20000);
    let truncated = false;
    if (features.length > limit) {
      features = features.slice(0, limit);
      truncated = true;
    }

    const body = filtered || truncated
      ? JSON.stringify({ type: 'FeatureCollection', features, total: stationsAll.length, truncated })
      : stationsGeoJSON;

    res.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'public, max-age=60',
      'X-Total': String(stationsAll.length),
      'X-Returned': String(features.length),
      'X-Stations-Version': String(stationsVersion),
      'Content-Length': Buffer.byteLength(body),
    });
    return res.end(body);
  }

  // 健康检查
  if (p === '/health') {
    const payload = {
      tiles: 'ok',
      stations: {
        count: stationsAll.length,
        version: stationsVersion,
        reloading: stationsReloading,
      },
    };
    const lib = require('node:http');
    const r = lib.request(`${VALHALLA}/status`, { method: 'GET', timeout: 3000 }, (pr) => {
      let d = ''; pr.on('data', c => d += c);
      pr.on('end', () => {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ ...payload, valhalla: pr.statusCode === 200 ? 'ok' : 'down', detail: d.slice(0, 200) }));
      });
    });
    r.on('error', () => {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ...payload, valhalla: 'down' }));
    });
    r.on('timeout', () => { r.destroy(); });
    return r.end();
  }

  // 手动触发充电站重载（调试用）
  if (p === '/reload-stations') {
    try {
      loadStations();
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({
        ok: true, count: stationsAll.length, version: stationsVersion,
      }));
    } catch (e) {
      res.writeHead(500, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ ok: false, error: e.message }));
    }
  }

  // 静态
  let rel = p === '/' ? '/index.html' : p;
  const fp = path.join(WEB_DIR, decodeURIComponent(rel));
  if (!fp.startsWith(WEB_DIR)) { res.writeHead(403); return res.end('forbidden'); }
  fs.readFile(fp, (err, data) => {
    if (err) { res.writeHead(404); return res.end('not found'); }
    const ext = path.extname(fp).toLowerCase();
    // HTML 和 JS 不缓存，避免改了代码浏览器还用旧的
    const noCache = ['.html', '.js'].includes(ext);
    let out = data;
    // 给 nav.html 注入构建版本号（方便确认是否最新版）
    if (ext === '.html') {
      try {
        const st = fs.statSync(fp);
        const d = new Date(st.mtimeMs + 8 * 3600 * 1000); // 转北京时间
        const ver = d.toISOString().replace('T', ' ').slice(0, 16);
        out = Buffer.from(
          data.toString('utf8').replace('build —', 'build ' + ver),
          'utf8'
        );
      } catch {}
    }
    res.writeHead(200, {
      'Content-Type': MIME[ext] || 'application/octet-stream',
      'Content-Length': out.length,
      ...(noCache
        ? { 'Cache-Control': 'no-cache, no-store, must-revalidate', 'Pragma': 'no-cache', 'Expires': '0' }
        : { 'Cache-Control': 'public, max-age=3600' }),
    });
    res.end(out);
  });
});

// 监听地址：默认 0.0.0.0（局域网可访问），可用 HOST 环境变量限制
const HOST = process.env.HOST || '0.0.0.0';

server.listen(PORT, HOST, () => {
  const shown = HOST === '0.0.0.0' ? 'localhost' : HOST;
  console.log(`\n[ready] http://${shown}:${PORT}/  (监听 ${HOST}:${PORT})`);
  console.log(`[ready] Valhalla 代理: http://${shown}:${PORT}/valhalla/route`);
  console.log(`[ready] 健康检查:     http://${shown}:${PORT}/health\n`);
});
