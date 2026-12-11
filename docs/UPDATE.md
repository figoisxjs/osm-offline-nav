# 数据更新

## 结论先说

**OSM 数据本身有增量，但我们这条链路的工具不支持增量重建。**

| 环节 | 支持增量？ | 实测耗时（广东） |
|---|---|---|
| 下载 pbf | ✅ Geofabrik 有 `.osc.gz` 日增量 | 增量 0.3 MB vs 全量 168 MB |
| 合并 pbf | ✅ `osmium apply-changes` | 1–2 秒（含 2 个增量） |
| **planetiler → mbtiles** | ❌ 只能全量 | **约 10 分钟** |
| places.db / roads.db | ⚠️ 理论上可改造 | 各约 30 秒 |
| **Valhalla → 路由瓦片** | ❌ 只能全量 | **约 25 分钟** |

所以：**下载能省 99.8%，重建时间一分不省。** 瓶颈在重建，不在下载。

---

## 实测数据（2026-12-10）

### Geofabrik 广东增量

```
https://download.geofabrik.de/asia/china/guangdong/updates/
├── state.txt                          seq=871, 2026-12-09T21:20:55Z
└── 000/000/                           132 个增量包
    ├── 740.osc.gz  0.38 MB
    ├── 800.osc.gz  0.12 MB
    ├── 850.osc.gz  0.77 MB
    ├── 870.osc.gz  0.34 MB
    └── 871.osc.gz  0.32 MB
```

- 序号范围 **740 ~ 871**（132 个）
- 单个大小 **0.1 ~ 0.8 MB**
- 保留策略：最近 7 天日增量 + 每周增量，**不是连续的**。落后太多就只能全量重下。

### osmium 合并验证

用 NAS 上的全量 pbf（2026-11-22 版本）应用 870 + 871：

```
原始:   22,039,489 nodes / 2,090,155 ways / 45,533 relations
应用后: 22,046,200 nodes / 2,090,711 ways / 45,549 relations
变化:   +6,711 nodes / +556 ways / +16 relations
```

`osmium apply-changes` 返回 exit=0，输出可正常被读取。

**注意**：因为跳过了中间的 120 个增量，`osmium check-refs` 会报少量悬空引用
（21 个 way 引用的 node 缺失等）。增量必须**从本地 pbf 对应的 seq 连续应用**，中间不能缺。

### 为什么 planetiler 不能增量

`planetiler --help` 里的 `append` 参数：

> `append=false (append to the output file - only supported by [files, csv, tsv, proto, pbf, json])`

**mbtiles 不在支持列表里。** 另一个 `reuse_featuredb` 只跳过"读源数据"阶段，
瓦片仍要重新生成。

### 为什么 Valhalla 不能增量

`valhalla_build_tiles` 只有全量流水线（initialize → parseways → parserelations
→ parsenodes → constructedges → build → enhance → filter → transit → bss → cleanup），
没有 update/incremental 选项，也没有对应的增量脚本。

---

## 周重建（已配置）

在 **192.168.0.106** 上已配置每周日 03:00 自动重建，全流程无人值守。

### 定时任务

```bash
$ crontab -l
# 每周日 03:00 全量重建（含 Valhalla，约 35 分钟）
0 3 * * 0 cd /home/carlos/osm-offline-nav && PROXY=http://127.0.0.1:7890 \
  bash tools/weekly-rebuild.sh --valhalla >> logs/cron.log 2>&1

# 开机 2 分钟后自检：数据超过 8 天没更新就自动补跑
@reboot sleep 120 && bash /home/carlos/osm-offline-nav/tools/ensure-fresh.sh \
  >> logs/ensure-fresh.log 2>&1

# 每天 04:30 清理 7 天前的日志
30 4 * * * find /home/carlos/osm-offline-nav/logs -name 'rebuild-*.log' -mtime +7 -delete
```

### 为什么需要 `@reboot` 补跑

cron 的 `0 3 * * 0` 只在周日 03:00 触发。**如果那一刻机器关着，这次重建就永远错过了**，
数据会一直停在上一周。

`tools/ensure-fresh.sh` 挂在 `@reboot`：

```
开机 → 等 2 分钟（网络/Docker 就绪）
     → 读 logs/rebuild-status.json 的 at 时间
     → 超过 8 天？→ 触发完整重建
     → 未超过   → 跳过
```

四个分支都实测过：

| status 内容 | 判定 |
|---|---|
| `at` 是 10 天前 | 触发补跑 |
| `at` 是 2 天前 | 跳过 |
| `ok:false`（上次失败） | 回退用最近日志的 mtime 判断 |
| 文件不存在 | 触发首次重建 |

手动检查：

```bash
bash tools/ensure-fresh.sh --dry
# [00:56:56] 上次成功重建: 2026-12-11T01:23:38+08:00（0 天前，阈值 8 天）
# [00:56:56] 数据足够新，跳过
```

### 手动触发

```bash
ssh carlos-pc
cd ~/osm-offline-nav

# 完整重建（下载 + 切片 + 索引 + 替换 + 重启，约 15 分钟）
PROXY=http://127.0.0.1:7890 bash tools/weekly-rebuild.sh

# 跳过下载（用已有 pbf）
bash tools/weekly-rebuild.sh --skip-download

# 同时重建 Valhalla（+25 分钟）
bash tools/weekly-rebuild.sh --valhalla

# 只检查环境
bash tools/weekly-rebuild.sh --dry
```

### 查看进度和结果

```bash
# 实时进度
tail -f ~/osm-offline-nav/logs/rebuild-*.log

# 最新状态（JSON）
cat ~/osm-offline-nav/logs/rebuild-status.json
# {"ok":true,"at":"2026-12-11T03:42:11+08:00","elapsed_sec":892,"pbf_mtime":"2026-12-10 23:13","tiles":1853766}
```

### 流程

```
1. 下载 pbf       168 MB，经 mihomo 代理（127.0.0.1:7890），校验 md5
2. planetiler     Docker 0.10.2，完全离线（--download=false），约 10 分钟
3. osmium 提取    名称要素 + 限高要素 → geojsonseq
4. Python 建索引  places.db（FTS5）+ roads.db + height_restrictions.geojson
5. 原子替换       先写 .new 到 NAS，全部成功后 mv 覆盖 —— 服务不中断
6. 重启 map-server
7. Valhalla       可选，构建到临时卷后替换（+25 分钟）
```

**失败时自动回滚**：任一步失败，NAS 上的旧文件不动，服务继续用旧数据。
状态写进 `rebuild-status.json`，`{"ok":false,"step":"...","at":"..."}`。

### 三个必须知道的坑

**1. planetiler 必须用 0.10.2 固定版本**

新版（latest）要求 natural_earth 的 **shapefile** 版，而我们只有 sqlite 版（810 MB 单文件）。
0.10.2 支持 sqlite 版，且 `--download=false` 能完全禁用联网。

```bash
ghcr.io/onthegomap/planetiler:0.10.2   # ✅ 用这个
ghcr.io/onthegomap/planetiler:latest   # ❌ 会要 shapefile
```

**2. 必须 `--download=false`，否则会联网超时**

planetiler 有个优化：不读完整 891 MB 的 water-polygons，而是只下载广东范围的
**9.4 MB** 部分数据。但 JVM 的 `-Dhttps.proxyHost` 对这个下载器无效，
在墙内会 `Connect timed out`。

`--download=false` + 完整的本地 sources 目录 → 完全不联网。

**3. 输出路径不能带 `.new` 后缀**

planetiler 只看最后一个扩展名：

```
--output=x.mbtiles.new   # ❌ ERROR Unknown tile archive format .new
--output=build/x.mbtiles # ✅ 先输出到临时目录，成功后 mv
```

### 辅助数据（只准备一次）

放在 `~/osm-offline-nav/data/sources/`（共 1.38 GB）：

| 文件 | 大小 | 说明 |
|---|---|---|
| `lake_centerline.shp.zip` | 77 MB | 湖泊中心线 |
| `water-polygons-split-3857.zip` | 891 MB | 水体多边形 |
| `natural_earth_vector.sqlite.zip` | 414 MB | Natural Earth 底图（**必须是 sqlite 版**）|

从已有部署拷贝即可 —— 不用重新下载。

### 环境要求

| 项目 | 106 上的状态 |
|---|---|
| Docker | ✅ 26.1.5 |
| Python | ✅ 3.12 |
| planetiler | ✅ Docker 镜像 `0.10.2` |
| osmium | ✅ Docker 镜像 `stefda/osmium-tool` |
| 代理 | ✅ mihomo `127.0.0.1:7890` |
| 磁盘 | 172 GB 可用（需要约 2 GB 临时空间）|
| 内存 | 6.7 GB（切片时 JVM 用 4 GB）|

---

## 三种更新策略对比

### 策略 A：全量重建（推荐，最省心）

```bash
# 1. 下载（约 1 分钟，3.9 MB/s）
curl -L -o guangdong-latest.osm.pbf \
  https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf

# 2. 切片（10 分钟）
java -Xmx4g -jar planetiler.jar --osm-path=guangdong-latest.osm.pbf \
  --output=guangdong_z16.mbtiles --maxzoom=16 --force

# 3. 索引（各 30 秒）
python tools/02-build-places-index.py
python tools/03-build-roads.py

# 4. Valhalla（25 分钟）
docker compose down valhalla
docker run --rm -v valhalla:/custom_files ... # 删掉 valhalla_tiles.tar 后重建
```

总耗时 **约 37 分钟**，放夜间计划任务即可。

**适合**：每周或每月更新一次。

### 策略 B：增量 pbf + 全量重建

用 `tools/update-osm-pbf.sh` 每天合并增量，但切片/Valhalla 仍全量。

```bash
# 首次：全量下载 + 保存 state
curl -L -o data/guangdong-latest.osm.pbf \
  https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf
curl -sSL https://download.geofabrik.de/asia/china/guangdong/updates/state.txt \
  > data/guangdong-latest.updates-state.txt

# 之后：每天合并增量（下载 0.3 MB）
PBF=./data/guangdong-latest.osm.pbf \
PROXY=http://127.0.0.1:7897 \
bash tools/update-osm-pbf.sh
```

下载成本 **168 MB → 0.3 MB**，但重建仍要 35 分钟。

**适合**：带宽紧张（比如流量计费），但不着急看更新。

### 策略 C：分层更新（最实用）

不同数据变化速度不同，分开处理：

| 数据 | 变化速度 | 更新方式 | 耗时 |
|---|---|---|---|
| **充电站**（我们自己的） | 每天 | 已有热重载，放 NAS 即可 | **0 秒** |
| places.db / roads.db | 每周 | 可改造成增量（用 diff 的 modified 元素直接改 SQLite） | 未实现 |
| mbtiles 底图 | 每月 | 全量重建 | 10 分钟 |
| Valhalla 路网 | 每月 | 全量重建 | 25 分钟 |

**理由**：骑手真正关心的是充电站和限高，这些不在 OSM 里（充电站来自厂商接口）。
道路变化（新修路、单行改向）一个月一次足够。

---

## 各数据的实际更新价值

| 变化类型 | 对导航的影响 | 建议频率 |
|---|---|---|
| 新增/关闭充电站 | 高（找电充） | 每天（已有热重载） |
| 限高杆新增 | 高（会被拦） | 每月（OSM 标注率本来就低） |
| 新修道路 | 中 | 每月 |
| 单行道/转向限制变化 | 高（会绕错） | 每月 |
| 道路名称变化 | 低 | 每季度 |
| 建筑轮廓/POI | 低（装饰性） | 每季度 |

---

## 如果一定要每天全量重建

用 cron 或计划任务，在低峰期跑：

```bash
# crontab: 每天 03:00
0 3 * * * cd /path/to/osm-offline-nav && \
  curl -sL -o data/guangdong-latest.osm.pbf \
    https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf && \
  java -Xmx4g -jar planetiler.jar --osm-path=data/guangdong-latest.osm.pbf \
    --output=data/guangdong_z16.mbtiles --maxzoom=16 --force && \
  python tools/02-build-places-index.py && \
  python tools/03-build-roads.py && \
  docker compose restart map-server
```

**注意**：切片期间旧 mbtiles 会被覆盖，服务会短暂读不到数据。
生产环境应该写到新文件再原子替换：

```bash
java ... --output=data/guangdong_z16.new.mbtiles --force
mv data/guangdong_z16.new.mbtiles data/guangdong_z16.mbtiles
docker compose restart map-server
```

Valhalla 也一样：先构建到新 tar，再替换。

---

## 相关脚本

| 脚本 | 用途 |
|---|---|
| `tools/update-osm-pbf.sh` | 增量合并 pbf（策略 B） |
| `tools/01-extract-names.sh` | 从 pbf 提取地名 |
| `tools/02-build-places-index.py` | 建 FTS5 索引 |
| `tools/03-build-roads.py` | 建道路几何库 |
| `tools/export-stations-csv.py` | 导出充电站 CSV |
