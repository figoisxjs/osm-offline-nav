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

### 前置条件

- **Node.js** ≥ 22（用到内置 `node:sqlite`）
- **WSL2 + Docker**（跑 Valhalla）
- 磁盘约 **1.2 GB**（数据文件）

### 1. 准备数据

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
| `STATIONS_DB` | `Z:\f60\data\stations.db` | 充电站数据库 |

---

## 目录结构

```
osm-offline-nav/
├── server/
│   └── server_nav.js          # HTTP 服务（瓦片/搜索/代理）
├── web/
│   ├── nav.html               # 地图主页面
│   ├── maneuver_zh.js         # Valhalla 转向类型 → 中文
│   ├── poi_icons.js           # POI class → 图标映射
│   ├── corridor.js            # 道路走廊生成算法
│   ├── maplibre-gl.{js,css}   # 渲染引擎（本地副本）
│   └── sprites/               # 图标雪碧图
├── tools/                     # 数据处理工具链
│   ├── 01-extract-names.sh    # pbf → 有名称要素
│   ├── 01b-extract-height.sh  # pbf → 限高要素
│   ├── 02-build-places-index.py  # → places.db (FTS5)
│   ├── 03-build-roads.py      # → roads.db (几何)
│   ├── 04-export-height.py    # → height_restrictions.geojson
│   ├── 05-build-sprites.py    # → 图标雪碧图
│   └── 06*-start-*.sh         # Docker/Valhalla 启动
└── docs/
    └── SETUP.md               # 完整部署步骤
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
