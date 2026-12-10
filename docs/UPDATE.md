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

## 三种更新策略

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
