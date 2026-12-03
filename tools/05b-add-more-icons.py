#!/usr/bin/env python3
"""追加更多 POI 图标（减少 other 类型）"""
import os, json, subprocess, tempfile, re
from PIL import Image, ImageDraw

ICON_DIR = '/mnt/c/Users/Administrator/osm-tools/maki/maki-main/icons'
OUT_DIR = '/mnt/c/Users/Administrator/osm-tools/viewer/web/sprites'
SIZE = 32
PAD = 3

# (icon_id, maki源, 背景色, 类别)
EXTRA = [
    ('poi-hairdresser', 'hairdresser', (160,106,192), 'shop'),      # 紫 - 理发店
    ('poi-stadium',     'stadium',     (90,160,90),   'leisure'),   # 绿 - 体育场
    ('poi-music',       'music',       (150,110,160), 'culture'),   # 紫红 - 音乐
    ('poi-cinema',      'cinema',      (150,110,160), 'culture'),
    ('poi-fast_food',   'fast-food',   (224,120,74),  'food'),
    ('poi-drinking_water','drinking-water',(70,140,190),'service'),
    ('poi-shelter',     'shelter',     (100,120,140), 'service'),
    ('poi-laundry',     'laundry',     (100,120,140), 'service'),
    ('poi-veterinary',  'veterinary',  (224,90,90),   'health'),
    ('poi-dentist',     'dentist',     (224,90,90),   'health'),
    ('poi-pharmacy',    'pharmacy',    (224,90,90),   'health'),
    ('poi-bicycle',     'bicycle',     (58,95,160),   'transport'),
    ('poi-harbor',      'harbor',      (58,95,160),   'transport'),
    ('poi-golf',        'golf',        (90,160,90),   'leisure'),
    ('poi-playground',  'playground',  (90,160,90),   'leisure'),
    ('poi-garden',      'garden',      (90,160,90),   'leisure'),
    ('poi-cemetery',    'cemetery',    (150,110,160), 'culture'),
    ('poi-monument',    'monument',    (150,110,160), 'culture'),
    ('poi-castle',      'castle',      (150,110,160), 'culture'),
    ('poi-museum',      'museum',      (150,110,160), 'culture'),
    ('poi-art_gallery', 'art-gallery', (150,110,160), 'culture'),
    ('poi-theatre',     'theatre',     (150,110,160), 'culture'),
    ('poi-place_of_worship','place-of-worship',(150,110,160),'culture'),
    ('poi-ice_cream',   'ice-cream',   (224,120,74),  'food'),
    ('poi-beer',        'beer',        (224,120,74),  'food'),
    ('poi-bakery',      'bakery',      (224,120,74),  'food'),
    ('poi-bar',         'bar',         (224,120,74),  'food'),
    ('poi-grocery',     'grocery',     (160,106,192), 'shop'),
    ('poi-clothing_store','clothing-store',(160,106,192),'shop'),
    ('poi-convenience', 'shop',        (160,106,192), 'shop'),
    ('poi-department_store','shop',    (160,106,192), 'shop'),
    ('poi-marketplace', 'shop',        (160,106,192), 'shop'),
    ('poi-college',     'college',     (224,160,74),  'education'),
    ('poi-kindergarten', 'school',     (224,160,74),  'education'),
    ('poi-library',     'library',     (224,160,74),  'education'),
    ('poi-clinic',      'hospital',    (224,90,90),   'health'),
    ('poi-doctors',     'hospital',    (224,90,90),   'health'),
    ('poi-town_hall',   'town-hall',   (100,120,140), 'service'),
    ('poi-office',      'commercial',  (100,120,140), 'service'),
    ('poi-information', 'information', (100,120,140), 'service'),
    ('poi-car',         'car-repair',  (100,120,140), 'service'),
    ('poi-ferry_terminal','ferry',     (58,95,160),   'transport'),
    ('poi-toll_booth',  'toll',        (58,95,160),   'transport'),
    ('poi-aeroway',     'airfield',    (58,95,160),   'transport'),
    ('poi-border_control','entrance',  (58,95,160),   'transport'),
    ('poi-attraction',  'attraction',  (90,160,90),   'nature'),
    ('poi-viewpoint',   'viewpoint',   (90,160,90),   'nature'),
    ('poi-pitch',       'baseball',    (90,160,90),   'leisure'),
    ('poi-swimming_pool','swimming',   (90,160,90),   'leisure'),
    ('poi-running',     'marker',      (90,160,90),   'leisure'),
    ('poi-fitness_centre','fitness-centre',(90,160,90),'leisure'),
    ('poi-sports_centre','baseball',   (90,160,90),   'leisure'),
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
        print('  渲染失败', maki, e); fg = None
    finally:
        for x in [tmp,png]:
            try: os.unlink(x)
            except: pass
    bg = Image.new('RGBA',(SIZE,SIZE),(0,0,0,0))
    d = ImageDraw.Draw(bg)
    d.ellipse([0,0,SIZE-1,SIZE-1], fill=color+(255,), outline=(255,255,255,230), width=1)
    if fg: bg.alpha_composite(fg,(PAD,PAD))
    return bg

with open(os.path.join(OUT_DIR,'ospoi.json'), encoding='utf-8') as f:
    index = json.load(f)
old = Image.open(os.path.join(OUT_DIR,'ospoi.png')).convert('RGBA')
n = len(index)
new = []
for icon_id, maki, color, cat in EXTRA:
    if icon_id in index:
        continue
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
