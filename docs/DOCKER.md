# Docker 部署

用 Docker Compose 一键启动整套系统（地图服务 + Valhalla 路由）。

---

## 前置条件

- Docker 20.10+
- Docker Compose v2（`docker compose` 命令）
- 磁盘 ≥ 3 GB（镜像 450 MB + 数据 1.1 GB）

---

## 1. 准备数据目录

数据文件**不打进镜像**，通过 volume 挂载。

```
data/
├── guangdong_z16.mbtiles        873 MB   矢量瓦片
├── places.db                    111 MB   地名索引
├── roads.db                      77 MB   道路几何
├── stations_all.db               45 MB   充电站（可选）
└── height_restrictions.geojson  837 KB   限高（可选）
```

**这些文件怎么来**：见 [SETUP.md](SETUP.md) 的 1-5 章（下载 OSM → 切片 → 建索引）。

**快速准备**（假设已有散落文件）：

```bash
mkdir -p data
cp /path/to/guangdong_z16.mbtiles   data/
cp /path/to/places.db               data/
cp /path/to/roads.db                data/
cp /path/to/stations_all.db         data/    # 可选
cp /path/to/height_restrictions.geojson data/ # 可选
```

> ⚠️ **重要**：`stations_all.db` 不要直接放在 SMB/NFS 网络盘上挂载。
> SQLite 在网络文件系统上读取可能报 `database disk image is malformed`。
> 先复制到本地磁盘。

---

## 2. 准备 Valhalla

Valhalla 首次启动需要从 pbf 构建路网（约 25 分钟）。

```bash
mkdir -p valhalla
cp /path/to/guangdong-latest.osm.pbf valhalla/
```

如果已有构建好的瓦片，把整个目录放进去：

```
valhalla/
├── guangdong-latest.osm.pbf
├── valhalla_tiles.tar          # 构建产物（385 MB）
└── valhalla.json               # 配置（可选，会自动生成）
```

---

## 3. 构建并启动

```bash
# 构建地图服务镜像（约 1 分钟）
docker compose build

# 启动（Valhalla 首次会构建路网，25 分钟）
docker compose up -d

# 查看进度
docker compose logs -f valhalla
```

Valhalla 出现 `Starting server` 后：

```bash
# 重启地图服务（连接 Valhalla）
docker compose restart map-server

# 检查
curl http://localhost:8090/health
```

期望输出：

```json
{
  "tiles": "ok",
  "stations": {"count": 29842, "version": 1, "reloading": false},
  "valhalla": "ok"
}
```

访问 **http://localhost:8090/nav.html**

---

## 4. 自定义路径和端口

通过环境变量覆盖：

```bash
# 数据放在 NAS
DATA_DIR=/volume1/osm/data \
VALHALLA_DIR=/volume1/osm/valhalla \
MAP_PORT=8080 \
docker compose up -d
```

或者建 `.env` 文件（compose 自动读取）：

```ini
DATA_DIR=/volume1/osm/data
VALHALLA_DIR=/volume1/osm/valhalla
MAP_PORT=8090
```

---

## NAS 存储版部署（推荐）

数据全部放 NAS，目标机只存代码、镜像和一个 Valhalla 瓦片缓存卷。

### 为什么大多数据能放 NAS

瓦片查询是**按索引的随机读**，不是全表扫描：

| 操作 | CIFS 上耗时 |
|---|---|
| 单个瓦片查询 | **1.4 ms** |
| 50 个瓦片 | **5 ms** |
| places.db 启动加载（87.9 万条） | 3.9 s（仅一次） |
| roads.db 启动加载 | 0.8 s |
| stations_all.db 启动加载 | 0.8 s |

> `SELECT COUNT(*) FROM tiles` 要 81 秒 —— 但那是全表扫描，真实服务不会这么做。

### NAS 目录布局

```
//192.168.0.108/downloads/
├── osm/processed/guangdong_z16.mbtiles     873 MB
├── osm/db/places.db                        112 MB
├── osm/db/roads.db                          77 MB
├── osm/db/stations_all.db                   46 MB
├── osm/db/height_restrictions.geojson      837 KB
└── osm/valhalla/valhalla_tiles.tar         368 MB
```

### 1. 创建 CIFS volume

在**目标机**上执行（不用挂载到文件系统，Docker 直接读）：

```bash
docker volume create --driver local \
  --opt type=cifs \
  --opt device=//192.168.0.108/downloads \
  --opt o=username=<user>,password=<pw>,vers=2.0,ro,iocharset=utf8 \
  nas-osm
```

验证：

```bash
docker run --rm -v nas-osm:/nas alpine:latest ls -lh /nas/osm/processed/
```

### 2. 准备 Valhalla 瓦片卷

Valhalla 镜像只认 `/custom_files/valhalla_tiles.tar`，不认环境变量指定的其他路径。
所以要从 NAS 复制一份到本地卷（一次性，约 30 秒）：

```bash
docker run --rm -v nas-osm:/nas:ro -v valhalla-tmp:/cf alpine:latest \
  sh -c 'cp /nas/osm/valhalla/valhalla_tiles.tar /cf/ && cp /nas/osm/valhalla/valhalla.json /cf/'
```

### 3. 启动

```bash
docker compose -f docker-compose.nas.yml up -d
curl http://localhost:8090/health
```

### ⚠️ compose 的 volume 命名坑

compose 默认给卷加**项目前缀**（`osm-offline-nav_valhalla-tmp`），
会导致容器挂到空的新卷上，表现为 Valhalla 报
`No routing tiles found`。

**必须显式指定 `name:`**：

```yaml
volumes:
  nas-osm:
    name: nas-osm
    external: true
  valhalla-tmp:
    name: valhalla-tmp
    driver: local
```

### 数据更新

- **充电站**：服务每 8 秒检查 NAS 上的 mtime，变化自动重载，前端 20 秒内自动刷新
- **瓦片 / 地名索引**：改了需要 `docker compose -f docker-compose.nas.yml restart map-server`

---

## 网络模式说明

compose 默认用 **`network_mode: host`**，两个容器共享宿主网络。

**为什么不用 bridge**：

| 模式 | 端口映射 | WSL2 可用 | 容器互访 |
|---|---|---|---|
| `bridge` | 需要 `ports:` | ❌ 实测不通 | 用服务名 |
| `host` | 直接监听 | ✅ 可靠 | 用 localhost |

在标准 Linux 上 bridge 模式可以工作，但 WSL2 环境下实测端口映射不生效（容器内部健康检查通过，但宿主访问立即失败）。

**如果要用 bridge 模式**（标准 Linux 服务器）：把两个服务的 `network_mode: host` 换成：

```yaml
services:
  map-server:
    ports:
      - "8090:8090"
    environment:
      VALHALLA: http://valhalla:8002    # 用服务名
    depends_on: [valhalla]
  valhalla:
    ports:
      - "8002:8002"
```

---

## 镜像说明

| 项目 | 值 |
|---|---|
| 基础镜像 | `node:24-alpine` |
| 镜像大小 | 446 MB |
| 包含 | 服务端代码 + 前端静态资源 + 中文字体（55 MB） |
| 不包含 | 地图数据（volume 挂载） |
| 运行用户 | 非 root（`mapuser`） |

### 字体

中文字体是**必需**的（否则地名显示为方块）。

Dockerfile 的逻辑：
1. 如果构建上下文有 `web/fonts/` → 直接复制（快）
2. 没有 → 构建时从 `demotiles.maplibre.org` 下载（483 个文件，约 3 分钟）

**国内构建建议**：先手动下载字体到 `web/fonts/`，再 build。

```bash
# 从已有的部署复制
cp -r /path/to/existing/fonts web/fonts/
docker compose build
```

---

## 常见问题

### 从局域网其他机器访问不到（502 / 连接被拒）

**三个地方都要对**，缺一个就失败：

1. **服务监听 `0.0.0.0`**（不是 `127.0.0.1`）
   ```bash
   ss -tlnp | grep :8090
   # 要看到 0.0.0.0:8090，不是 127.0.0.1:8090
   ```
   compose 里已设 `HOST: "0.0.0.0"`。

2. **前端不能用硬编码的 `localhost`**
   `web/nav.html` 里的 `glyphs` / `sprite` / `tiles.json` 必须是相对路径。
   如果写成 `http://localhost:8090/...`，浏览器会去请求**访问者自己**的机器。

3. **TileJSON 的瓦片地址要动态生成**
   `server_nav.js` 用请求头 `Host` 拼绝对 URL：
   ```js
   const host = req.headers['x-forwarded-host'] || req.headers.host;
   tiles: [`${proto}://${host}/tiles/{z}/{x}/{y}.pbf`]
   ```
   **不要用相对路径** `/tiles/{z}/{x}/{y}.pbf` —— MapLibre 对内联 style 的
   相对瓦片路径解析不可靠，实测会全部进入 `errored` 状态、且不发任何网络请求，
   表现为「底图空白但路线/POI 正常」。

**诊断命令**：

```bash
# 从客户端机器执行（注意加 --noproxy，否则可能被本地代理拦截返回 502）
curl --noproxy "*" -s http://<server-ip>:8090/tiles.json | grep -o '"tiles":\[[^]]*\]'
# 正确输出应包含客户端访问用的主机名/IP
```

### 容器启动后 8090 访问不了

```bash
# 1. 检查容器状态
docker ps --filter name=osm-map

# 2. 容器内自测
docker exec osm-map wget -qO- http://localhost:8090/health

# 3. 如果容器内通、宿主不通 → 用 host 网络模式
```

### `database disk image is malformed`

数据文件在网络盘（SMB/NFS）上。复制到本地磁盘再挂载。

### 中文显示成方块

字体缺失。检查：

```bash
docker exec osm-map ls /app/server/web/fonts/Noto*/
# 应该看到 19968-20223.pbf 等文件
```

### Valhalla 一直 starting

首次构建路网需要 25 分钟。看日志：

```bash
docker compose logs -f valhalla | grep -i "build\|tile"
```

### 路线规划返回 `No suitable edges`

Valhalla 还没构建完路网，或者起终点超出广东范围。

### 数据更新后要重启吗

**不用**。服务每 8 秒检查 `stations_all.db` 的 mtime，变化会自动重载。
前端每 20 秒轮询版本，自动刷新。

手动立即重载：

```bash
curl http://localhost:8090/reload-stations
```

---

## 生产部署建议

### 用 NAS 存储数据

```yaml
# docker-compose.override.yml
services:
  map-server:
    volumes:
      - /volume1/osm/data:/data:ro
  valhalla:
    volumes:
      - /volume1/osm/valhalla:/custom_files
```

### 反向代理

用 Nginx/Caddy 加 HTTPS（定位功能需要 HTTPS）：

```nginx
server {
    listen 443 ssl;
    server_name map.example.com;

    ssl_certificate     /etc/ssl/cert.pem;
    ssl_certificate_key /etc/ssl/key.pem;

    location / {
        proxy_pass http://127.0.0.1:8090;
        proxy_set_header Host $host;
    }
}
```

### 资源限制

```yaml
services:
  map-server:
    deploy:
      resources:
        limits:
          memory: 2G
  valhalla:
    deploy:
      resources:
        limits:
          memory: 4G
```

### 备份

真正需要备份的只有：

- `valhalla/valhalla_tiles.tar`（重建要 25 分钟）
- 自建的配置文件

数据都能从 OSM 重新生成。

---

## 更新流程

```bash
# 1. 拉取新代码
git pull

# 2. 重建镜像
docker compose build map-server

# 3. 重启
docker compose up -d map-server

# 4. 验证
curl http://localhost:8090/health
```
