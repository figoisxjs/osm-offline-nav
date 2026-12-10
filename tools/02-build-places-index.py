#!/usr/bin/env python3
"""
解析 GeoJSONSeq，提取带名称的要素，建立 SQLite FTS5 索引
输出: /home/dsh/osm-index/places.db
"""
import json, sqlite3, sys, io, math, os, time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)

import os
SRC = os.environ.get('NAMED_GEOJSON', '/home/dsh/osm-index/named.geojsonseq')
DB  = os.environ.get('PLACES_OUT',  '/home/dsh/osm-index/places.db')

def bigrams(s):
    """中文 bigram"""
    if not s:
        return ''
    s = s.strip()
    if len(s) <= 1:
        return s
    return ' '.join(s[i:i+2] for i in range(len(s)-1))

def pick_name(props):
    """挑选显示名：优先中文"""
    for k in ('name:zh', 'name:zh-Hans', 'name'):
        v = props.get(k)
        if v and isinstance(v, str) and v.strip():
            return v.strip()
    return None

def pick_all_names(props):
    """收集所有别名用于搜索"""
    names = []
    for k, v in props.items():
        if k.startswith('name') or k.startswith('alt_name') or k.startswith('old_name'):
            if isinstance(v, str) and v.strip():
                names.append(v.strip())
    # 去重
    return ' | '.join(dict.fromkeys(names))

def classify(props):
    """分类：kind + category + subclass"""
    # 道路
    hw = props.get('highway')
    if hw:
        return 'road', 'highway', hw
    # 铁路
    if props.get('railway'):
        return 'road', 'railway', props['railway']
    # 水面
    if props.get('waterway') or props.get('natural') == 'water':
        return 'water', props.get('waterway') or 'water', props.get('waterway') or props.get('natural')
    # 行政区
    if props.get('admin_level') or props.get('place'):
        return 'place', 'place', props.get('place') or f"admin{props.get('admin_level')}"
    # 边界
    if props.get('boundary'):
        return 'place', 'boundary', props['boundary']
    # POI
    for cat in ('amenity', 'shop', 'tourism', 'leisure', 'office',
                'healthcare', 'historic', 'education', 'sport',
                'craft', 'emergency', 'man_made', 'military'):
        v = props.get(cat)
        if v:
            return 'poi', cat, v
    # 建筑
    if props.get('building'):
        return 'poi', 'building', props['building']
    # 其他
    return 'other', 'other', 'other'

def geometry_center(geom):
    """从几何中取一个代表坐标"""
    if not geom:
        return None
    t = geom.get('type')
    c = geom.get('coordinates')
    if not c:
        return None
    if t == 'Point':
        return c[0], c[1]
    if t == 'LineString':
        if len(c) >= 2:
            mid = len(c) // 2
            return c[mid][0], c[mid][1]
        return c[0][0], c[0][1]
    if t == 'MultiLineString':
        if c and c[0]:
            line = c[0]
            mid = len(line) // 2
            return line[mid][0], line[mid][1]
    if t == 'Polygon':
        # 用第一个环的质心近似
        ring = c[0] if c else []
        if ring:
            xs = [p[0] for p in ring]
            ys = [p[1] for p in ring]
            return sum(xs)/len(xs), sum(ys)/len(ys)
    if t == 'MultiPolygon':
        if c and c[0] and c[0][0]:
            ring = c[0][0]
            xs = [p[0] for p in ring]
            ys = [p[1] for p in ring]
            return sum(xs)/len(xs), sum(ys)/len(ys)
    return None

# ==== 建库 ====
if os.path.exists(DB):
    os.remove(DB)

con = sqlite3.connect(DB)
con.execute('PRAGMA journal_mode = OFF')
con.execute('PRAGMA synchronous = OFF')
con.execute('PRAGMA cache_size = -200000')  # 200MB cache

con.execute('''
CREATE TABLE places (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT,
    category TEXT,
    subclass TEXT,
    lat REAL,
    lon REAL
)
''')

con.execute('''
CREATE VIRTUAL TABLE places_fts USING fts5(
    name,
    name_bg,
    alt_names,
    content='',
    tokenize="unicode61"
)
''')

print(f'开始解析 {SRC}')
print(f'文件大小: {os.path.getsize(SRC)/1024/1024:.0f} MB')

t0 = time.time()
count = 0
skipped_no_name = 0
skipped_no_coord = 0
batch = []
fts_batch = []
BATCH_SIZE = 5000
kinds = {}
cats = {}

with open(SRC, 'r', encoding='utf-8', errors='ignore') as f:
    for line_no, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        try:
            feat = json.loads(line)
        except json.JSONDecodeError:
            continue

        props = feat.get('properties') or {}
        name = pick_name(props)
        if not name:
            skipped_no_name += 1
            continue

        center = geometry_center(feat.get('geometry'))
        if not center:
            skipped_no_coord += 1
            continue

        lon, lat = center
        if not (108 < lon < 120 and 19 < lat < 27):
            # 超出广东范围，跳过
            continue

        kind, cat, sub = classify(props)
        alt = pick_all_names(props)

        count += 1
        batch.append((count, name, kind, cat, sub, lat, lon))
        fts_batch.append((count, name, bigrams(name), alt))

        kinds[kind] = kinds.get(kind, 0) + 1
        cats[f'{cat}/{sub}'] = cats.get(f'{cat}/{sub}', 0) + 1

        if len(batch) >= BATCH_SIZE:
            con.executemany(
                'INSERT INTO places(id,name,kind,category,subclass,lat,lon) VALUES (?,?,?,?,?,?,?)',
                batch)
            con.executemany(
                'INSERT INTO places_fts(rowid,name,name_bg,alt_names) VALUES (?,?,?,?)',
                fts_batch)
            batch.clear()
            fts_batch.clear()

            if count % 50000 == 0:
                elapsed = time.time() - t0
                rate = count / elapsed
                print(f'  {count} 条 | {elapsed:.0f}s | {rate:.0f}/s', flush=True)

if batch:
    con.executemany(
        'INSERT INTO places(id,name,kind,category,subclass,lat,lon) VALUES (?,?,?,?,?,?,?)',
        batch)
    con.executemany(
        'INSERT INTO places_fts(rowid,name,name_bg,alt_names) VALUES (?,?,?,?)',
        fts_batch)

con.commit()

elapsed = time.time() - t0
print()
print(f'===== 完成 =====')
print(f'耗时: {elapsed:.1f}s')
print(f'索引条目: {count}')
print(f'跳过(无名称): {skipped_no_name}')
print(f'跳过(无坐标): {skipped_no_coord}')
print()
print('按 kind:')
for k, v in sorted(kinds.items(), key=lambda x: -x[1]):
    print(f'  {k:10s} {v}')
print()
print('Top 20 category:')
for k, v in sorted(cats.items(), key=lambda x: -x[1])[:20]:
    print(f'  {k:28s} {v}')

# 优化
print()
print('优化索引...')
con.execute("INSERT INTO places_fts(places_fts) VALUES('optimize')")
con.commit()
con.execute('CREATE INDEX idx_places_kind ON places(kind)')
con.commit()
con.close()

print(f'数据库: {DB} ({os.path.getsize(DB)/1024/1024:.1f} MB)')
