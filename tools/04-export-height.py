#!/usr/bin/env python3
"""
提取限高杆位置，生成前端用的 GeoJSON
包含：
- barrier=height_restrictor（真限高杆）
- barrier=lift_gate/gate + maxheight（带限高的道闸）
- highway/tunnel/bridge + maxheight（桥隧限高）
"""
import json, sys, io, re, os

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)

import os
SRC = os.environ.get('HEIGHT_GEOJSON', '/home/dsh/osm-index/height_limits.geojsonseq')
OUT = os.environ.get('HEIGHT_OUT', '/home/dsh/osm-index/height_restrictions.geojson')

def center(geom):
    if not geom: return None
    t = geom.get('type'); c = geom.get('coordinates')
    if not c: return None
    if t == 'Point': return c
    if t == 'LineString':
        if len(c) >= 2:
            m = len(c)//2
            return c[m]
        return c[0]
    if t == 'MultiLineString' and c and c[0]:
        line = c[0]; m = len(line)//2
        return line[m]
    if t == 'Polygon' and c and c[0]:
        ring = c[0]
        xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
        return [sum(xs)/len(xs), sum(ys)/len(ys)]
    return None

def parse_height(v):
    if v is None: return None
    m = re.match(r'^([\d.]+)', str(v).strip())
    if not m: return None
    try:
        f = float(m.group(1))
        if 0.5 <= f <= 30:
            return f
    except ValueError:
        pass
    return None

features = []
stats = {'height_restrictor':0, 'barrier_with_mh':0, 'road_limit':0, 'skipped':0}

with open(SRC, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        line = line.strip()
        if not line: continue
        try: feat = json.loads(line)
        except json.JSONDecodeError: continue
        props = feat.get('properties') or {}
        mh_raw = props.get('maxheight') or props.get('maxheight:physical') or props.get('maxheight:legal')
        mh = parse_height(mh_raw)
        if mh is None:
            stats['skipped'] += 1
            continue
        pt = center(feat.get('geometry'))
        if not pt: 
            stats['skipped'] += 1
            continue

        barrier = props.get('barrier')
        highway = props.get('highway')
        is_tunnel = bool(props.get('tunnel'))
        is_bridge = bool(props.get('bridge'))

        # 分类
        if barrier == 'height_restrictor':
            kind = 'restrictor'
            stats['height_restrictor'] += 1
        elif barrier in ('lift_gate', 'gate', 'yes', 'toll_booth'):
            kind = 'barrier'
            stats['barrier_with_mh'] += 1
        elif highway or is_tunnel or is_bridge:
            kind = 'road'
            stats['road_limit'] += 1
        else:
            kind = 'other'
            stats['skipped'] += 1
            continue

        features.append({
            'type': 'Feature',
            'geometry': {'type': 'Point', 'coordinates': [round(pt[0],6), round(pt[1],6)]},
            'properties': {
                'h': mh,
                'k': kind,
                'n': props.get('name') or '',
                'b': barrier or '',
                'hw': highway or '',
                't': 1 if is_tunnel else 0,
                'br': 1 if is_bridge else 0,
            }
        })

gj = {'type': 'FeatureCollection', 'features': features}
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(gj, f, ensure_ascii=False, separators=(',',':'))

print('===== 分类统计 =====')
for k, v in stats.items():
    print(f'  {k:22s} {v}')
print(f'\n输出: {OUT}')
print(f'  要素数: {len(features)}')
print(f'  文件大小: {os.path.getsize(OUT)/1024:.1f} KB')

# 高度分布
from collections import Counter
vals = [f['properties']['h'] for f in features]
vals.sort()
if vals:
    print(f'\n高度范围: {vals[0]} ~ {vals[-1]} 米')
    print('最常见限高值:')
    for v, n in Counter(vals).most_common(10):
        print(f'  {v} 米 × {n}')
