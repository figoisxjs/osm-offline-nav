# 广东离线地图导航 · OpenStreetMap + Valhalla

完全离线、自托管的地图与导航系统，覆盖广东省（含港澳）。

底图数据来自 **OpenStreetMap**，路线规划用 **Valhalla**，前端用 **MapLibre GL JS**。
所有计算在本地进行，不依赖任何在线地图服务。

---

## 功能

| 功能 | 说明 |
|---|---|
| **离线底图** | 广东全省 z0–z16 矢量瓦片，含建筑轮廓、门牌号 |
| **中文标注** | 本地 CJK 字体，POI 名称完整显示 |
| **路线规划** | 驾车 / 骑行 / 步行，支持途经点、排除区、排除整条道路 |
| **中文导航** | 转向提示（"左转进入 广卫路"）+ 语音播报 |
| **地名搜索** | 87.9 万条中文地名全文检索（FTS5，1–10 ms） |
| **POI 图标** | 82 种 Maki 图标，按类别上色 |
| **限高数据** | 4,686 个限高点，按车高自动避开 |
| **充电站** | 327 个两轮车充电站（惠州/中山） |
| **天桥/隧道** | 立体渲染，桥梁天蓝色、隧道虚线 |

---

## 架构

```
┌─────────────────────────────────────────────────────────┐
│  浏览器（MapLibre GL JS）                                │
│  ├── 矢量瓦片渲染                                        │
│  ├── POI 图标 + 交互菜单                                 │
│  └── 语音播报（Web Speech API）                          │
└───────────────┬─────────────────────────────────────────┘
                │ HTTP :8090
┌───────────────▼─────────────────────────────────────────┐
│  Node.js 服务（server_nav.js）                           │
│  ├── /tiles/{z}/{x}/{y}.pbf   ← 读 mbtiles（SQLite）     │
│  ├── /fonts/{stack}/{range}   ← 本地字体分片             │
│  ├── /sprites/*               ← 图标雪碧图               │
│  ├── /search?q=               ← FTS5 地名检索            │
│  ├── /road-corridor?name=     ← 道路走廊生成             │
│  ├── /height-restrictions     ← 限高数据                 │
│  ├── /charging-stations       ← 充电站                   │
│  └── /valhalla/*              ← 代理到 Valhalla          │
└───────────────┬─────────────────────────────────────────┘
                │
┌───────────────▼─────────────────────────────────────────┐
│  Valhalla 3.5.1（WSL Docker）                            │
│  └── 广东路网：156 万节点 / 414 万有向边                  │
└─────────────────────────────────────────────────────────┘

数据存储（NAS 或本地磁盘）
├── guangdong_z16.mbtiles     873 MB   矢量瓦片
├── places.db                 111 MB   地名索引（FTS5）
├── roads.db                   77 MB   道路几何
└── height_restrictions.geojson 837 KB 限高点
```

**设计原则**：计算（切片/渲染/路由）全在本地，网络盘只做存储。

---

## 快速开始

### 方式 A：Docker（推荐）

```bash
# 1. 准备数据（见 docs/SETUP.md 第 1-5 章）
mkdir -p data valhalla
# 把 mbtiles / places.db / roads.db / stations_all.db 放进 data/
# 把 guangdong-latest.osm.pbf 放进 valhalla/

# 2. 启动
docker compose up -d

# 3. 访问
open http://localhost:8090/nav.html
```

详见 [docs/DOCKER.md](docs/DOCKER.md)

### 方式 B：手动部署

#### 前置条件

- **Node.js** ≥ 24（用到内置 `node:sqlite`）
- **WSL2 + Docker**（跑 Valhalla）
- 磁盘约 **1.2 GB**（数据文件）

#### 1. 准备数据

数据文件较大，不随仓库分发，需要自己生成。详见 [docs/SETUP.md](docs/SETUP.md)。

简要流程：

```bash
# 下载广东 OSM 数据（约 168 MB）
curl -L -o guangdong.osm.pbf \
  https://download.geofabrik.de/asia/china/guangdong/guangdong-latest.osm.pbf

# 生成矢量瓦片（需要 planetiler.jar）
java -Xmx4g -jar planetiler.jar --osm-path=guangdong.osm.pbf \
  --output=guangdong_z16.mbtiles --maxzoom=16 --force

# 生成地名索引
python tools/02-build-places-index.py

# 生成道路几何
python tools/03-build-roads.py

# 生成限高数据
bash tools/01b-extract-height.sh
python tools/04-export-height.py
```

### 2. 启动 Valhalla

```bash
bash tools/06a-start-docker.sh
bash tools/06b-start-valhalla.sh
```

### 3. 启动服务

```bash
cd server
MBTILES=/path/to/guangdong_z16.mbtiles \
PLACES_DB=/path/to/places.db \
ROADS_DB=/path/to/roads.db \
node server_nav.js
```

打开 **http://localhost:8090/nav.html**

---

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MBTILES` | `Z:\osm\processed\guangdong_z16.mbtiles` | 矢量瓦片文件 |
| `PORT` | `8090` | HTTP 端口 |
| `VALHALLA` | `http://localhost:8002` | Valhalla 地址 |
| `PLACES_DB` | `./data/places.db` | 地名索引 |
| `ROADS_DB` | `./data/roads.db` | 道路几何 |
| `STATIONS_DB` | `Z:\f60\data\stations.db` | 充电站（驴充充旧库） |
| `STATIONS_ALL_DB` | `Z:\f60\data\stations_all.db` | 充电站（多厂商合并） |
| `HEIGHT_GEOJSON` | `./data/height_restrictions.geojson` | 限高数据 |

---

## 目录结构

```
osm-offline-nav/
├── Dockerfile                 # 服务端镜像（node:24-alpine）
├── docker-compose.yml         # 一键启动（地图 + Valhalla）
├── .dockerignore
├── server/
│   └── server_nav.js          # HTTP 服务（瓦片/搜索/代理）
├── web/
│   ├── nav.html               # 地图主页面
│   ├── maneuver_zh.js         # Valhalla 转向类型 → 中文
│   ├── poi_icons.js           # POI class → 图标映射
│   ├── corridor.js            # 道路走廊生成算法
│   ├── maplibre-gl.{js,css}   # 渲染引擎（本地副本）
│   └── sprites/               # 图标雪碧图
├── data/
│   └── stations.csv           # 充电站数据（29,880 站）
├── tools/                     # 数据处理工具链
│   ├── 01-extract-names.sh    # pbf → 有名称要素
│   ├── 01b-extract-height.sh  # pbf → 限高要素
│   ├── 02-build-places-index.py  # → places.db (FTS5)
│   ├── 03-build-roads.py      # → roads.db (几何)
│   ├── 04-export-height.py    # → height_restrictions.geojson
│   ├── 05-build-sprites.py    # → 图标雪碧图
│   ├── export-stations-csv.py # → data/stations.csv
│   └── 06*-start-*.sh         # Docker/Valhalla 启动
└── docs/
    ├── SETUP.md               # 完整部署步骤（手动）
    └── DOCKER.md              # Docker 部署
```

---

## 关键技术点

### 中文搜索用 bigram + FTS5

中文没有空格分词，所以把词切成双字：

```
"深圳湾体育中心" → "深圳 圳湾 湾体 体育 育中 中心"
搜 "体育" → 切 "体育" → 命中
```

性能：10 万条数据 FTS5 2ms vs LIKE 20ms。

### 道路走廊（排除整条路）

Valhalla 的 `exclude_polygons` 只能排除多边形。要排除"整条深南大道"：

1. 从 pbf 提取该路所有段的几何
2. 每段取首尾两点，沿法线偏移 ±40m 生成四边形
3. 283 个四边形一起传给 Valhalla

**性能教训**：合并成少数大多边形反而更慢（25.7s），保持多个简单四边形最快（4.7s）。

### 天桥/隧道立体渲染

OSM 有 `brunnel`（bridge/tunnel）和 `layer` 字段：

- 桥梁：天蓝色 + 阴影偏移（浮起感）
- 隧道：虚线 + 半透明（地下感）

---

## 充电站数据

仓库附带 `data/stations.csv`（**29,880 站**，3.5 MB），来自多厂商合并去重。

### 覆盖范围

| 城市 | 站数 |
|---|---|
| 东莞市 | 6,697 |
| 深圳市 | 5,293 |
| 佛山市 | 5,048 |
| 广州市 | 4,728 |
| 中山市 | 3,089 |
| 惠州市 | 2,736 |
| 江门市 | 810 |
| 珠海市 | 335 |
| 其他（汕尾/肇庆/阳江/清远等） | 555 |

### 数据来源

| 厂商 | 原始记录 | 说明 |
|---|---|---|
| NBlinks（涌鑫白牌） | 19,386 | 免登录接口，20 km 搜索半径 |
| 小兔充充 xtcc | 6,262 | HMAC-SHA1 签名，3 km 半径 |
| 乐摇摇 leyaoyao | 4,268 | 免登录，5 km 半径 |
| 驴充充 lvcchong | 679 | 免登录，60 条/点 |
| 毛豆充 hmc | 655 | 免登录，20 km 半径 |

**多源交叉验证**：338 站被 2 个以上厂商同时收录（`n_sources > 1`），可信度更高。

### CSV 字段

| 字段 | 说明 |
|---|---|
| `cluster_id` | 站点 ID（去重后） |
| `name` / `address` | 名称 / 地址 |
| `city` | 城市（采集时按坐标推断） |
| `lat` / `lng` | 经纬度（**GCJ-02 坐标系**，与高德/腾讯一致，不是 WGS84） |
| `ports_total` / `ports_free` | 端口总数 / 空闲数（**采集那一刻的快照**，非实时） |
| `sources` | 数据来源，多个用逗号分隔 |
| `n_sources` | 被几个厂商收录（>1 表示交叉验证） |
| `geo_trusted` | 坐标是否可信（0 表示该源坐标是填充的假点） |

### 导入数据库

CSV 可以直接导入 SQLite 或 Excel：

```python
import csv, sqlite3

con = sqlite3.connect('stations.db')
con.execute('''CREATE TABLE stations (
  cluster_id INTEGER PRIMARY KEY, name TEXT, address TEXT, city TEXT,
  lat REAL, lng REAL, ports_total INTEGER, ports_free INTEGER,
  sources TEXT, n_sources INTEGER, geo_trusted INTEGER)''')

with open('data/stations.csv', encoding='utf-8-sig') as f:
    rows = list(csv.DictReader(f))
con.executemany('INSERT INTO stations VALUES (?,?,?,?,?,?,?,?,?,?,?)',
    [(r['cluster_id'], r['name'], r['address'], r['city'],
      r['lat'], r['lng'], r['ports_total'], r['ports_free'],
      r['sources'], r['n_sources'], r['geo_trusted']) for r in rows])
con.commit()
```

### 重新导出

```bash
python tools/export-stations-csv.py
```

### 数据时效

- **端口空闲数是采集时刻快照**，不是实时数据
- 站点坐标来自厂商接口，可能有个别偏差
- 去重按 0.001°（约 111 m）网格聚类，同格视为同一物理站

---

## 设计系统

界面遵循 Apple HIG 的基础层（无障碍、颜色、字体、布局、动效），不套用 iOS/macOS 的导航组件约定。

### 设计令牌

全部颜色、字号、圆角、阴影定义在 `web/nav.html` 的 `:root` 里，light / dark 双套。

```css
/* 表面 */
--surface / --surface-2 / --surface-3
/* 文字（对比度实测）*/
--label       17.01:1   --label-2   5.23:1   --label-3   3.26:1（仅装饰）
/* 语义色 */
--accent  4.70:1   --green  5.39:1   --red  5.38:1   --orange  5.20:1
/* 字号（7 档，最小 11px）*/
--t-xs 11 / --t-sm 12 / --t-base 13 / --t-md 15 / --t-lg 17 / --t-xl 20 / --t-2xl 26
/* 圆角（4 档）*/
--r-sm 6 / --r-md 10 / --r-lg 14 / --r-pill 999
```

### 无障碍

| 项目 | 实现 |
|---|---|
| 对比度 | 所有文字 ≥4.5:1（装饰性 ≥3:1），实测值写在 CSS 注释里 |
| 最小字号 | 11px（≈8.25pt），地图标注除外 |
| 焦点 | `:focus-visible` 统一 2px accent 环，输入框自定义（覆盖浏览器默认黑环） |
| 减少动效 | `prefers-reduced-motion: reduce` 关闭所有动画，transition 降到 0.01ms |
| 暗色模式 | `prefers-color-scheme: dark` 切换整套 token，**地图底图同步变暗**（`applyMapTheme()`） |
| 触摸目标 | 移动端 ≥44px，桌面 ≥28px |
| 语义标签 | 图层开关带 `aria-pressed`，按钮带 `aria-label` |

### 暗色地图

UI 跟随系统外观时，地图底图也必须跟着变，否则深色面板配浅色地图会割裂。
`server_nav.js` 之后前端用 `DARK_MAP` 覆盖表通过 `setPaintProperty` 切换 25 个图层颜色，
并监听 `matchMedia('(prefers-color-scheme: dark)')` 实时响应。

### 地图信息密度

充电站开启 `cluster: true`：z13 及以下聚合成带数量的绿点，z14+ 散开成单体图标。
解决密集区（深圳福田 z14 有 60+ 站）图标互相压盖的问题。

### 签名元素：图层开关即状态指示器

右下角三个按钮不是普通悬浮按钮，而是**有状态的约束指示器**：

- 开启时整颗按钮变成对应语义色（充电=绿、限高=橙、定位=蓝）
- 附带当前状态数值（充电站点数 / 当前车高）
- 一眼能看出"我现在开着哪些约束层"

其余界面保持中性，把颜色留给状态 —— 符合 Apple 的 "branding defers to content"。

---

## 已知限制

| 限制 | 说明 |
|---|---|
| **只覆盖广东** | 数据源是 Geofabrik 广东提取（含港澳） |
| **字体需自备** | CJK 字体 46 MB，不随仓库分发，见 SETUP |
| **Valhalla 需 Docker** | 仅 Linux 构建，Windows 需 WSL2 |
| **限高数据稀疏** | 大陆 OSM 对限高设施标注率低 |
| **充电站仅惠州/中山** | 327 站，来自驴充充接口 |

---

## 数据许可

- **地图数据**：© OpenStreetMap contributors，[ODbL 许可](https://www.openstreetmap.org/copyright)
- **矢量瓦片规范**：© [OpenMapTiles](https://openmaptiles.org/)
- **图标**：© [Mapbox Maki](https://github.com/mapbox/maki)，CC0

---

## 致谢

- [OpenStreetMap](https://www.openstreetmap.org/) — 地图数据
- [Geofabrik](https://download.geofabrik.de/) — 数据分发
- [Valhalla](https://github.com/valhalla/valhalla) — 路线引擎
- [MapLibre GL JS](https://maplibre.org/) — 渲染引擎
- [Planetiler](https://github.com/onthegomap/planetiler) — 瓦片生成
- [Maki](https://github.com/mapbox/maki) — POI 图标
