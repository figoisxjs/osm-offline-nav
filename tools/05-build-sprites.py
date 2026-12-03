#!/usr/bin/env python3
"""
在 WSL 里把 Maki SVG 打包成 MapLibre sprite
- 用 rsvg-convert 渲染 SVG 为 PNG
- 用 Pillow 合成雪碧图
- 生成 sprite.json 索引
"""
import os, json, subprocess, tempfile
from PIL import Image, ImageDraw

ICON_DIR = '/mnt/c/Users/Administrator/osm-tools/maki/maki-main/icons'
OUT_DIR = '/mnt/c/Users/Administrator/osm-tools/viewer/web/sprites'
os.makedirs(OUT_DIR, exist_ok=True)

SIZE = 32
PAD = 3

CATEGORY_COLORS = {
    'transport': (58, 95, 160),
    'food':      (224, 120, 74),
    'shop':      (160, 106, 192),
    'health':    (224, 90, 90),
    'education': (224, 160, 74),
    'nature':    (90, 160, 90),
    'culture':   (150, 110, 160),
    'service':   (100, 120, 140),
    'other':     (122, 122, 176),
}

ICON_MAP = {
    # 交通
    'parking':        ('parking', 'transport'),
    'bus':            ('bus', 'transport'),
    'railway':        ('rail', 'transport'),
    'entrance':       ('entrance', 'transport'),
    'gate':           ('gate', 'transport'),
    'lift_gate':      ('gate', 'transport'),
    'bollard':        ('marker', 'transport'),
    'fuel':           ('fuel', 'transport'),
    'ferry_terminal': ('ferry', 'transport'),
    'toll_booth':     ('toll', 'transport'),
    'aeroway':        ('airfield', 'transport'),
    'airport':        ('airport', 'transport'),
    'border_control': ('entrance', 'transport'),
    'harbor':         ('harbor', 'transport'),
    'bicycle':        ('bicycle', 'transport'),
    'taxi':           ('taxi', 'transport'),
    # 餐饮
    'restaurant':     ('restaurant', 'food'),
    'fast_food':      ('fast-food', 'food'),
    'cafe':           ('cafe', 'food'),
    'bar':            ('bar', 'food'),
    'beer':           ('beer', 'food'),
    'bakery':         ('bakery', 'food'),
    'ice_cream':      ('ice-cream', 'food'),
    'drinking_water': ('drinking-water', 'food'),
    # 购物
    'shop':           ('shop', 'shop'),
    'grocery':        ('grocery', 'shop'),
    'clothing_store': ('clothing-store', 'shop'),
    'convenience':    ('shop', 'shop'),
    'department_store': ('shop', 'shop'),
    'marketplace':    ('shop', 'shop'),
    # 医疗
    'hospital':       ('hospital', 'health'),
    'clinic':         ('hospital', 'health'),
    'pharmacy':       ('pharmacy', 'health'),
    'doctors':        ('hospital', 'health'),
    'dentist':        ('dentist', 'health'),
    'veterinary':     ('veterinary', 'health'),
    # 教育
    'school':         ('school', 'education'),
    'college':        ('college', 'education'),
    'library':        ('library', 'education'),
    'kindergarten':   ('school', 'education'),
    # 自然休闲
    'park':           ('park', 'nature'),
    'garden':         ('garden', 'nature'),
    'playground':     ('playground', 'nature'),
    'attraction':     ('attraction', 'nature'),
    'viewpoint':      ('viewpoint', 'nature'),
    'pitch':          ('baseball', 'nature'),
    'swimming_pool':  ('swimming', 'nature'),
    'running':        ('marker', 'nature'),
    'fitness_centre': ('fitness-centre', 'nature'),
    'golf':           ('golf', 'nature'),
    'sports_centre':  ('baseball', 'nature'),
    # 文化宗教
    'museum':           ('museum', 'culture'),
    'art_gallery':      ('art-gallery', 'culture'),
    'cinema':           ('cinema', 'culture'),
    'theatre':          ('theatre', 'culture'),
    'place_of_worship': ('place-of-worship', 'culture'),
    'cemetery':         ('cemetery', 'culture'),
    'monument':         ('monument', 'culture'),
    'castle':           ('castle', 'culture'),
    'historic':         ('monument', 'culture'),
    # 公共服务
    'bank':          ('bank', 'service'),
    'atm':           ('bank', 'service'),
    'post':          ('post', 'service'),
    'police':        ('police', 'service'),
    'fire_station':  ('fire-station', 'service'),
    'town_hall':     ('town-hall', 'service'),
    'office':        ('commercial', 'service'),
    'information':   ('information', 'service'),
    'toilets':       ('toilet', 'service'),
    'shelter':       ('shelter', 'service'),
    'lodging':       ('lodging', 'service'),
    'car':           ('car-repair', 'service'),
    'laundry':       ('laundry', 'service'),
}

# 重着色后的 SVG 模板：Maki 原图是黑色，我们要白色
SVG_TEMPLATE = '''<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 15 15">{content}</svg>'''

def load_svg_inner(path):
    """读取 Maki SVG 的内部内容（去掉外层 svg 标签）"""
    with open(path, 'r', encoding='utf-8') as f:
        s = f.read()
    import re
    m = re.search(r'<svg[^>]*>(.*)</svg>', s, re.S)
    return m.group(1) if m else s

def render_icon(maki_name, bg_color):
    """渲染一个图标：圆底 + 白色 Maki 符号"""
    svg_path = os.path.join(ICON_DIR, maki_name + '.svg')
    if not os.path.exists(svg_path):
        return None

    inner = load_svg_inner(svg_path)
    # 把 Maki 的黑色改成白色
    inner = inner.replace('fill="#000"', 'fill="#fff"')
    inner = inner.replace('fill:#000', 'fill:#fff')
    # 如果没有 fill 属性，加一个全局 fill
    if 'fill=' not in inner:
        inner = inner.replace('<path', '<path fill="#fff"')
    # 保险：加一个 group 级别的 fill 覆盖（只对没有显式 fill 的生效）
    wrapped = f'<g fill="#ffffff">{inner}</g>'

    icon_size = SIZE - 2 * PAD
    svg = SVG_TEMPLATE.format(size=icon_size, content=wrapped)

    with tempfile.NamedTemporaryFile('w', suffix='.svg', delete=False, encoding='utf-8') as f:
        f.write(svg)
        tmp_svg = f.name
    tmp_png = tmp_svg.replace('.svg', '.png')
    try:
        subprocess.run(['rsvg-convert', '-w', str(icon_size), '-h', str(icon_size),
                        '-o', tmp_png, tmp_svg], check=True, capture_output=True)
        fg = Image.open(tmp_png).convert('RGBA')
    except Exception as e:
        print(f'    [warn] 渲染失败 {maki_name}: {e}')
        fg = None
    finally:
        for p in [tmp_svg, tmp_png]:
            try: os.unlink(p)
            except: pass

    # 合成：圆底 + 前景
    bg = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(bg)
    d.ellipse([0, 0, SIZE - 1, SIZE - 1], fill=bg_color + (255,),
              outline=(255, 255, 255, 230), width=1)
    if fg is not None:
        bg.alpha_composite(fg, (PAD, PAD))
    else:
        # 兜底：画个问号
        d.text((SIZE // 2 - 3, SIZE // 2 - 5), '?', fill=(255, 255, 255, 255))
    return bg


def main():
    print(f'开始生成 sprite，共 {len(ICON_MAP)} 个图标...')
    images = []
    missing = []
    for cls, (maki_name, cat) in sorted(ICON_MAP.items()):
        bg = CATEGORY_COLORS[cat]
        img = render_icon(maki_name, bg)
        if img is None:
            missing.append((cls, maki_name))
            continue
        images.append(('poi-' + cls, img))
        print(f'  poi-{cls:22s} <- {maki_name}.svg  [{cat}]')

    if missing:
        print(f'\n[警告] {len(missing)} 个图标缺失: {missing}')

    # 打包雪碧图（竖排，1列 N 行）
    W, H = SIZE, SIZE * len(images)
    sprite1x = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    entries = []
    for i, (icon_id, img) in enumerate(images):
        sprite1x.paste(img, (0, i * SIZE))
        entries.append({'id': icon_id, 'x': 0, 'y': i * SIZE,
                        'width': SIZE, 'height': SIZE, 'pixelRatio': 1})

    sprite2x = sprite1x.resize((W * 2, H * 2), Image.LANCZOS)
    entries2x = [{**e, 'x': e['x'] * 2, 'y': e['y'] * 2,
                  'width': SIZE * 2, 'height': SIZE * 2, 'pixelRatio': 2}
                 for e in entries]

    sprite1x.save(os.path.join(OUT_DIR, 'ospoi.png'))
    sprite2x.save(os.path.join(OUT_DIR, 'ospoi@2x.png'))
    with open(os.path.join(OUT_DIR, 'ospoi.json'), 'w', encoding='utf-8') as f:
        json.dump({'ospoi': entries, 'ospoi@2x': entries2x}, f,
                  ensure_ascii=False, indent=1)

    print(f'\n完成!')
    print(f'  图标数: {len(images)}')
    print(f'  雪碧图: {W}x{H} (2x: {W*2}x{H*2})')
    for fn in ['ospoi.png', 'ospoi@2x.png', 'ospoi.json']:
        p = os.path.join(OUT_DIR, fn)
        print(f'  {fn}: {os.path.getsize(p)} 字节')


if __name__ == '__main__':
    main()
