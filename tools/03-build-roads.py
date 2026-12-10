#!/usr/bin/env python3
"""
从 GeoJSONSeq 提取道路完整几何，存入 SQLite
- 只保留有名称的道路
- 几何坐标抽稀（默认 15 米一个点）
- 支持按名称查询
"""
import json, sqlite3, sys, io, math, os, time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)

import os
SRC = os.environ.get('NAMED_GEOJSON', '/home/dsh/osm-index/named.geojsonseq')
DB  = os.environ.get('ROADS_OUT', '/home/dsh/osm-index/roads.db')

SIMPLIFY_M = 15.0   # 抽稀阈值（米）

def bigrams(s):
    if not s or len(s) <= 1:
        return s or ''
    return ' '.join(s[i:i+2] for i in range(len(s)-1))

def pick_name(props):
    for k in ('name:zh', 'name:zh-Hans', 'name'):
        v = props.get(k)
        if v and isinstance(v, str) and v.strip():
            return v.strip()
    return None

def is_road(props):
    return bool(props.get('highway')) or props.get('railway') in ('rail', 'subway', 'light_rail')

def approx_dist_m(p1, p2):
    """经纬度两点近似距离（米）"""
    dx = (p2[0] - p1[0]) * 111320 * math.cos(math.radians((p1[1] + p2[1]) / 2))
    dy = (p2[1] - p1[1]) * 110540
    return math.hypot(dx, dy)

def simplify(coords, threshold_m):
    """Douglas-Peucker 简化"""
    if len(coords) <= 2:
        return coords
    # 保留首尾，中间按距离抽稀
    out = [coords[0]]
    last = coords[0]
    for i in range(1, len(coords) - 1):
        if approx_dist_m(last, coords[i]) >= threshold_m:
            out.append(coords[i])
            last = coords[i]
    out.append(coords[-1])
    return out

def line_length(coords):
    total = 0
    for i in range(len(coords) - 1):
        total += approx_dist_m(coords[i], coords[i+1])
    return total

# 建库
if os.path.exists(DB):
    os.remove(DB)

con = sqlite3.connect(DB)
con.execute('PRAGMA journal_mode = OFF')
con.execute('PRAGMA synchronous = OFF')
con.execute('PRAGMA cache_size = -300000')

con.execute('''
CREATE TABLE roads (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT,
    subclass TEXT,
    length_m REAL,
    n_points INTEGER,
    geom TEXT NOT NULL      -- JSON: [[lon,lat],...]
)
''')

print(f'解析 {SRC}，抽稀阈值 {SIMPLIFY_M}m')
t0 = time.time()
count = 0
batch = []
BATCH = 2000

with open(SRC, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            feat = json.loads(line)
        except json.JSONDecodeError:
            continue

        props = feat.get('properties') or {}
        if not is_road(props):
            continue
        name = pick_name(props)
        if not name:
            continue

        geom = feat.get('geometry') or {}
        gtype = geom.get('type')
        raw = geom.get('coordinates')

        # 收集所有线段（可能是 MultiLineString）
        lines = []
        if gtype == 'LineString' and raw:
            lines = [raw]
        elif gtype == 'MultiLineString' and raw:
            lines = raw
        elif gtype == 'Polygon' and raw:
            lines = [raw[0]]   # 面的外环当线用
        elif gtype == 'MultiPolygon' and raw:
            lines = [r[0] for r in raw if r]

        if not lines:
            continue

        # 用最长的那条线
        best = None
        best_len = -1
        for ln in lines:
            if len(ln) < 2:
                continue
            L = line_length(ln)
            if L > best_len:
                best_len = L
                best = ln

        if best is None or best_len < 5:
            continue

        # 边界检查
        if not (108 < best[0][0] < 120 and 19 < best[0][1] < 27):
            continue

        simp = simplify(best, SIMPLIFY_M)
        count += 1

        batch.append((
            count, name,
            'highway' if props.get('highway') else 'railway',
            props.get('highway') or props.get('railway') or '',
            round(best_len, 1),
            len(simp),
            json.dumps(simp, separators=(',', ':'))
        ))

        if len(batch) >= BATCH:
            con.executemany(
                'INSERT INTO roads(id,name,category,subclass,length_m,n_points,geom) VALUES (?,?,?,?,?,?,?)',
                batch)
            batch.clear()
            if count % 20000 == 0:
                print(f'  {count} 条 | {time.time()-t0:.0f}s', flush=True)

if batch:
    con.executemany(
        'INSERT INTO roads(id,name,category,subclass,length_m,n_points,geom) VALUES (?,?,?,?,?,?,?)',
        batch)

con.commit()

print()
print(f'===== 完成 =====')
print(f'道路条数: {count}')
print(f'耗时: {time.time()-t0:.1f}s')

# 建全文索引
print('建全文索引...')
con.execute('''
CREATE VIRTUAL TABLE roads_fts USING fts5(
    name, name_bg, content='', tokenize="unicode61"
)
''')

rows = con.execute('SELECT id, name FROM roads').fetchall()
con.executemany('INSERT INTO roads_fts(rowid,name,name_bg) VALUES (?,?,?)',
                [(r[0], r[1], bigrams(r[1])) for r in rows])
con.commit()
con.execute("INSERT INTO roads_fts(roads_fts) VALUES('optimize')")
con.commit()

con.execute('CREATE INDEX idx_roads_name ON roads(name)')
con.commit()

# 统计
print()
print('=== Top 15 最长道路 ===')
for r in con.execute('SELECT name, length_m, n_points FROM roads ORDER BY length_m DESC LIMIT 15'):
    print(f'  {r[0]:24s} {r[1]/1000:6.1f} km  {r[2]} 点')

con.close()
print()
print(f'数据库: {DB} ({os.path.getsize(DB)/1024/1024:.1f} MB)')
