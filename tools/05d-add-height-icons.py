#!/usr/bin/env python3
"""
在现有 sprite 基础上追加限高图标
- hl-restrictor: 限高杆（红底）
- hl-bridge: 桥隧限高（蓝底）
"""
import os, json, subprocess, tempfile, re
from PIL import Image, ImageDraw

ICON_DIR = '/mnt/c/Users/Administrator/osm-tools/maki/maki-main/icons'
OUT_DIR = '/mnt/c/Users/Administrator/osm-tools/viewer/web/sprites'

SIZE = 32
PAD = 3

# 额外图标：(id, maki源, 背景色)
EXTRA = [
    ('hl-restrictor', 'barrier', (214, 48, 49)),      # 红
    ('hl-bridge',     'tunnel',  (58, 95, 160)),      # 蓝
    ('hl-gate',       'lift-gate', (230, 126, 34)),   # 橙
]

SVG_TEMPLATE = '<svg xmlns="http://www.w3.org/2000/svg" width="{s}" height="{s}" viewBox="0 0 15 15">{c}</svg>'

def load_svg_inner(path):
    with open(path, 'r', encoding='utf-8') as f:
        s = f.read()
    m = re.search(r'<svg[^>]*>(.*)</svg>', s, re.S)
    return m.group(1) if m else s

def render(maki_name, bg_color):
    p = os.path.join(ICON_DIR, maki_name + '.svg')
    if not os.path.exists(p):
        return None
    inner = load_svg_inner(p)
    inner = inner.replace('fill="#000"', 'fill="#fff"').replace('fill:#000', 'fill:#fff')
    if 'fill=' not in inner:
        inner = inner.replace('<path', '<path fill="#fff"')
    wrapped = f'<g fill="#ffffff">{inner}</g>'
    isz = SIZE - 2 * PAD
    svg = SVG_TEMPLATE.format(s=isz, c=wrapped)

    with tempfile.NamedTemporaryFile('w', suffix='.svg', delete=False, encoding='utf-8') as f:
        f.write(svg); tmp_svg = f.name
    tmp_png = tmp_svg.replace('.svg', '.png')
    try:
        subprocess.run(['rsvg-convert', '-w', str(isz), '-h', str(isz), '-o', tmp_png, tmp_svg],
                       check=True, capture_output=True)
        fg = Image.open(tmp_png).convert('RGBA')
    except Exception as e:
        print(f'  渲染失败 {maki_name}: {e}')
        fg = None
    finally:
        for x in [tmp_svg, tmp_png]:
            try: os.unlink(x)
            except: pass

    bg = Image.new('RGBA', (SIZE, SIZE), (0,0,0,0))
    d = ImageDraw.Draw(bg)
    d.ellipse([0,0,SIZE-1,SIZE-1], fill=bg_color + (255,), outline=(255,255,255,230), width=1)
    if fg: bg.alpha_composite(fg, (PAD, PAD))
    return bg

def main():
    # 1. 读现有 sprite
    with open(os.path.join(OUT_DIR, 'ospoi.json'), encoding='utf-8') as f:
        index = json.load(f)
    print(f'现有图标: {len(index)}')

    # 2. 读现有 PNG
    old = Image.open(os.path.join(OUT_DIR, 'ospoi.png')).convert('RGBA')
    n = len(index)
    print(f'现有雪碧图: {old.width}x{old.height}')

    # 3. 生成新图标
    new_imgs = []
    for icon_id, maki, color in EXTRA:
        if icon_id in index:
            print(f'  {icon_id} 已存在，跳过')
            continue
        img = render(maki, color)
        if img:
            new_imgs.append((icon_id, img))
            print(f'  生成 {icon_id} <- {maki}.svg')

    if not new_imgs:
        print('没有新图标需要添加')
        return

    # 4. 合并
    total = n + len(new_imgs)
    combined = Image.new('RGBA', (SIZE, SIZE * total), (0,0,0,0))
    combined.paste(old, (0, 0))
    new_index = dict(index)
    for i, (icon_id, img) in enumerate(new_imgs):
        y = (n + i) * SIZE
        combined.paste(img, (0, y))
        new_index[icon_id] = {
            'x': 0, 'y': y, 'width': SIZE, 'height': SIZE, 'pixelRatio': 1
        }

    # 5. 保存 1x
    combined.save(os.path.join(OUT_DIR, 'ospoi.png'))
    with open(os.path.join(OUT_DIR, 'ospoi.json'), 'w', encoding='utf-8') as f:
        json.dump(new_index, f, ensure_ascii=False, indent=1)

    # 6. 保存 2x
    c2 = combined.resize((SIZE*2, total*SIZE*2), Image.LANCZOS)
    c2.save(os.path.join(OUT_DIR, 'ospoi@2x.png'))
    idx2 = {k: {**v, 'x': v['x']*2, 'y': v['y']*2,
                'width': SIZE*2, 'height': SIZE*2, 'pixelRatio': 2}
            for k, v in new_index.items()}
    with open(os.path.join(OUT_DIR, 'ospoi@2x.json'), 'w', encoding='utf-8') as f:
        json.dump(idx2, f, ensure_ascii=False, indent=1)

    print(f'\n完成: {total} 个图标')
    for fn in ['ospoi.png','ospoi@2x.png','ospoi.json','ospoi@2x.json']:
        p = os.path.join(OUT_DIR, fn)
        print(f'  {fn}: {os.path.getsize(p)} 字节')

if __name__ == '__main__':
    main()
