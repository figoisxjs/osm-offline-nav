# 完整部署步骤

从零搭建这套系统。预计耗时 **2–4 小时**（大部分是下载和切片）。

---

## 0. 环境准备

### 必需

| 组件 | 版本 | 说明 |
|---|---|---|
| Node.js | ≥ 22 | 需要内置 `node:sqlite`（FTS5 支持） |
| Java | ≥ 21 | 跑 planetiler |
| Python | ≥ 3.10 | 数据处理脚本 |
| WSL2 + Docker | 任意 | 跑 Valhalla |
| 磁盘 | ≥ 5 GB | 数据 + 中间产物 |

### 验证

```bash
node --version        # v22+
java -version         # 21+
python --version       # 3.10+
docker --version       # 任意
```

---

## 1. 获取 OSM 数据

广东 + 港澳，约 **168 MB**：

```bash
mkdir -p ~/osm && cd ~/osm
curl -L -o guangdong.osm.pbf \
  https://download.geofabrik.de/asia/china/guangdong/guangdong-latest.osm.pbf
```

> **国内网络**：GitHub / Geofabrik 可能需代理。也可用 `ghproxy.net` 镜像。

---

## 2. 生成矢量瓦片

### 2.1 下载 planetiler

```bash
curl -L -o planetiler.jar \
  https://github.com/onthegomap/planetiler/releases/latest/download/planetiler.jar
```

### 2.2 下载辅助数据

planetiler 需要三个全球底图文件（首次自动下载，共约 1.4 GB）：

| 文件 | 大小 | 来源 |
|---|---|---|
| `lake_centerline.shp.zip` | 77 MB | github.com/acalcutt/osm-lakelines |
| `water-polygons-split-3857.zip` | 891 MB | osmdata.openstreetmap.de |
| `natural_earth_vector.sqlite.zip` | 414 MB | naciscdn.org |

如果自动下载失败，手动放到 `data/sources/` 目录。

### 2.3 切片

```bash
java -Xmx4g -jar planetiler.jar \
  --osm-path=guangdong.osm.pbf \
  --output=guangdong_z16.mbtiles \
  --maxzoom=16 \
  --download_dir=data/sources \
  --force
```

- **耗时**：约 10 分钟（i5-9400F 实测 9分39秒）
- **输出**：约 873 MB
- **瓦片数**：185 万个

> **内存不足**：把 `-Xmx4g` 调小，或加 `--storage=mmap`（慢但省内存）。
>
> **只要 z14**：去掉 `--maxzoom=16`（默认 14），输出约 299 MB。

---

## 3. 生成地名索引

从 pbf 提取所有带名称的要素，建 SQLite FTS5 全文索引。

```bash
# 3.1 提取（约 13 秒）
bash tools/01-extract-names.sh

# 3.2 转 GeoJSON
bash tools/01-extract-names.sh   # 脚本内已含 osmium export

# 3.3 建索引（约 32 秒）
python tools/02-build-places-index.py
```

**输出**：`places.db`，约 **111 MB**，**87.9 万条**地名。

> **依赖**：`osmium-tool`
> ```bash
> sudo apt-get install osmium-tool   # Ubuntu/WSL
> ```

---

## 4. 生成道路几何

用于「排除整条路」功能。

```bash
python tools/03-build-roads.py
```

**输出**：`roads.db`，约 **77 MB**，**26.2 万条**道路（15m 精度抽稀）。

---

## 5. 生成限高数据

```bash
# 5.1 提取（含 barrier/maxheight 的要素）
bash tools/01b-extract-height.sh

# 5.2 转 GeoJSON
python tools/04-export-height.py
```

**输出**：`height_restrictions.geojson`，约 **837 KB**，**4,686 个**限高点。

---

## 6. 准备字体（关键）

**中文地名能否显示，取决于字体。**

MapLibre 需要 **SDF 字形分片**（`.pbf`），格式为 `{fontstack}/{range}.pbf`。

### 6.1 下载中文字体

从 [demotiles.maplibre.org](https://demotiles.maplibre.org/font/) 下载：

```bash
FONT_DIR=web/fonts
for FONT in "Noto Sans Regular" "Noto Sans Bold" "Noto Sans Italic"; do
  ENC=$(echo "$FONT" | sed 's/ /%20/g')
  mkdir -p "$FONT_DIR/$FONT"
  # 拉丁 + 中文范围都要下
  for RANGE in 0-255 256-511 512-767 ... 19968-20223 20224-20479 ... 40704-40959; do
    curl -s -o "$FONT_DIR/$FONT/$RANGE.pbf" \
      "https://demotiles.maplibre.org/font/$ENC/$RANGE.pbf"
  done
done
```

**完整 range 列表**：从 `0-255` 到 `40960-41215`，每 256 一段，共约 161 段。

**下载后大小**：三种字体合计约 **55 MB**。

> **验证**：中文范围 `19968-20223`（U+4E00–U+4FFF）必须有文件，否则中文全是方块。

### 6.2 如果不想下载

可以改用**在线字体服务**（需要联网）：

```javascript
// nav.html 里改
glyphs: 'https://fonts.openmaptiles.org/{fontstack}/{range}.pbf'
```

但国内访问不稳定，**不推荐**。

---

## 7. 生成图标雪碧图

```bash
python tools/05-build-sprites.py
python tools/05b-add-more-icons.py
python tools/05c-add-charging-icons.py
python tools/05d-add-height-icons.py
python tools/05e-add-marker-icon.py
```

**输出**：`web/sprites/ospoi.{json,png}` + `@2x`，合计约 **511 KB**，**82 个图标**。

> **依赖**：Maki 图标集
> ```bash
> curl -L -o maki.zip https://codeload.github.com/mapbox/maki/zip/refs/heads/main
> unzip maki.zip
> ```
> 脚本里 `ICON_DIR` 需指向 `maki-main/icons`。

---

## 8. 部署 Valhalla

### 8.1 启动 Docker

```bash
bash tools/06a-start-docker.sh
```

> WSL 里没有 systemd，`service docker start` 会失败，必须用 `dockerd` 后台启动。

### 8.2 启动 Valhalla

```bash
bash tools/06b-start-valhalla.sh
```

首次运行会从 pbf **构建路网**（约 25 分钟）：

```
节点数：1,562,979
有向边：4,136,576
输出：valhalla_tiles.tar（385 MB）
```

### 8.3 验证

```bash
curl http://localhost:8002/status
# {"version":"3.5.1","tileset_last_modified":...,"available_actions":[...]}
```

### 8.4 中文转向提示

Valhalla 官方镜像**不含中文语言包**，转向提示默认英文。

**当前方案**：前端在 `maneuver_zh.js` 里做映射（已实现，无需额外配置）。

---

## 9. 启动服务

```bash
cd server

MBTILES=/path/to/guangdong_z16.mbtiles \
PLACES_DB=/path/to/places.db \
ROADS_DB=/path/to/roads.db \
node server_nav.js
```

看到：

```
[init] MBTiles: /path/to/guangdong_z16.mbtiles
[init] Valhalla: http://localhost:8002
[init] 地名索引已加载: 879691 条
[init] 道路几何已加载: 262289 条
[init] 限高数据已加载: 4686 个点
[init] 充电站已加载: 327 个
[ready] http://localhost:8090/
```

打开 **http://localhost:8090/nav.html**

---

## 10. 验证清单

| 检查项 | 预期 |
|---|---|
| 地图能显示 | 广东全省轮廓、道路网 |
| 中文地名 | 广州、深圳等城市名正常（非方块） |
| 放大到 z16 | 看到建筑轮廓、门牌号 |
| 点 POI 图标 | 弹出菜单（4 个操作） |
| 规划路线 | 广州→深圳约 136 km / 82 分钟 |
| 转向提示 | 中文（"左转进入 广卫路"） |
| 地名搜索 | 搜「深南大道」有结果 |
| 限高开关 | 右下角「🚧 限高」，z12+ 显示红点 |

---

## 常见问题

### 地图空白 / 无瓦片

- 检查 `MBTILES` 路径是否正确
- 检查 `/tiles.json` 能否返回：

```bash
curl http://localhost:8090/tiles.json
```

### 中文全是方块 / 不显示

- **字体缺失**。检查 `web/fonts/Noto Sans Regular/19968-20223.pbf` 是否存在
- 打开浏览器 F12 → Network，看 `/fonts/` 请求是否 404

### 图标不显示

- 检查 `web/sprites/ospoi.json` 是否存在
- **常见错误**：sprite JSON 必须是**对象**（`{"id": {...}}`），不是数组
- 打开 F12 → Console，看是否有 "Image ... could not be loaded"

### 路线规划失败

```bash
curl http://localhost:8002/status   # Valhalla 是否在线
```

- `No suitable edges near location`：坐标不在路网范围内（超出广东）
- `No path could be found`：排除范围过大或无连通路径

### 服务启动报 `EADDRINUSE`

端口被占用：

```bash
netstat -ano | findstr :8090     # Windows
lsof -i :8090                     # Linux
```

---

## 性能参考

| 操作 | 耗时 |
|---|---|
| 瓦片切片（z0-16） | 9分39秒 |
| 地名索引构建 | 32 秒 |
| 道路几何构建 | 27 秒 |
| Valhalla 路网构建 | 25 分钟 |
| 地名搜索 | 1–10 ms |
| 路线规划（无排除） | 50–300 ms |
| 路线规划（排除整条路） | 4–7 秒 |

---

## 数据更新

OSM 每天更新。想同步最新数据：

```bash
# 1. 重新下载 pbf
curl -L -o guangdong.osm.pbf https://download.geofabrik.de/asia/china/guangdong/guangdong-latest.osm.pbf

# 2. 重新切片（约 10 分钟）
java -Xmx4g -jar planetiler.jar --osm-path=guangdong.osm.pbf \
  --output=guangdong_z16.mbtiles --maxzoom=16 --force

# 3. 重建索引（各约 30 秒）
python tools/02-build-places-index.py
python tools/03-build-roads.py

# 4. Valhalla 重建（约 25 分钟）
# 删掉容器里的 valhalla_tiles.tar 再重启
```
