#!/usr/bin/env python3
"""生成充电站图标：有空闲(绿) / 无空闲(灰)"""
import os, json, subprocess, tempfile, re
from PIL import Image, ImageDraw

ICON_DIR = '/mnt/c/Users/Administrator/osm-tools/maki/maki-main/icons'
OUT_DIR = '/mnt/c/Users/Administrator/osm-tools/viewer/web/sprites'
SIZE = 32
PAD = 3

EXTRA = [
    ('cs-free', 'charging-station', (34, 166, 94)),    # 绿 - 有空闲
    ('cs-busy', 'charging-station', (140, 148, 158)),  # 灰 - 无空闲
]

SVG_TEMPLATE = '<svg xmlns="http://www.w3.org/2000/svg" width="{s}" height="{s}" viewBox="0 0 15 15">{c}</svg>'

def load_inner(path):
    with open(path, encoding='utf-8') as f:
        s = f.read()
    m = re.search(r'<svg[^>]*>(.*)</svg>', s, re.S)
    return m.group(1) if m else s

def render(maki, color):
    p = os.path.join(ICON_DIR, maki + '.svg')
    if not os.path.exists(p):
        print('  源图标不存在:', maki)
        return None
    inner = load_inner(p)
    inner = inner.replace('fill="#000"','fill="#fff"').replace('fill:#000','fill:#fff')
    if 'fill=' not in inner:
        inner = inner.replace('<path', '<path fill="#fff"')
    wrapped = '<g fill="#ffffff">' + inner + '</g>'
    isz = SIZE - 2*PAD
    svg = SVG_TEMPLATE.format(s=isz, c=wrapped)
    with tempfile.NamedTemporaryFile('w', suffix='.svg', delete=False, encoding='utf-8') as f:
        f.write(svg); tmp = f.name
    png = tmp.replace('.svg','.png')
    try:
        subprocess.run(['rsvg-convert','-w',str(isz),'-h',str(isz),'-o',png,tmp],
                       check=True, capture_output=True)
        fg = Image.open(png).convert('RGBA')
    except Exception as e:
        print('  渲染失败', e); fg = None
    finally:
        for x in [tmp,png]:
            try: os.unlink(x)
            except: pass
    bg = Image.new('RGBA',(SIZE,SIZE),(0,0,0,0))
    d = ImageDraw.Draw(bg)
    d.ellipse([0,0,SIZE-1,SIZE-1], fill=color+(255,), outline=(255,255,255,235), width=2)
    if fg: bg.alpha_composite(fg,(PAD,PAD))
    return bg

with open(os.path.join(OUT_DIR,'ospoi.json'), encoding='utf-8') as f:
    index = json.load(f)
old = Image.open(os.path.join(OUT_DIR,'ospoi.png')).convert('RGBA')
n = len(index)
new = []
for icon_id, maki, color in EXTRA:
    if icon_id in index:
        print(icon_id, '已存在'); continue
    img = render(maki, color)
    if img:
        new.append((icon_id, img))
        print('生成', icon_id, '<-', maki)

if not new:
    print('无新图标'); raise SystemExit

total = n + len(new)
combined = Image.new('RGBA',(SIZE, SIZE*total),(0,0,0,0))
combined.paste(old,(0,0))
new_index = dict(index)
for i,(iid,img) in enumerate(new):
    y = (n+i)*SIZE
    combined.paste(img,(0,y))
    new_index[iid] = {'x':0,'y':y,'width':SIZE,'height':SIZE,'pixelRatio':1}

combined.save(os.path.join(OUT_DIR,'ospoi.png'))
with open(os.path.join(OUT_DIR,'ospoi.json'),'w',encoding='utf-8') as f:
    json.dump(new_index,f,ensure_ascii=False,indent=1)
c2 = combined.resize((SIZE*2, total*SIZE*2), Image.LANCZOS)
c2.save(os.path.join(OUT_DIR,'ospoi@2x.png'))
idx2 = {k:{**v,'x':v['x']*2,'y':v['y']*2,'width':SIZE*2,'height':SIZE*2,'pixelRatio':2} for k,v in new_index.items()}
with open(os.path.join(OUT_DIR,'ospoi@2x.json'),'w',encoding='utf-8') as f:
    json.dump(idx2,f,ensure_ascii=False,indent=1)

print(f'\n完成: {total} 个图标')
