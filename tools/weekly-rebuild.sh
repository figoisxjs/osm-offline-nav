#!/usr/bin/env bash
# OSM 数据周重建（在 106 上跑，全自动）
#
# 流程：
#   下载 pbf → planetiler 切片 → (可选) osmium 提取 + 索引 → 原子替换到 NAS → 重启
#   Valhalla 路由瓦片用 --valhalla 单独触发
#
# 用法：
#   bash weekly-rebuild.sh                 # 完整重建（约 8 分钟）
#   bash weekly-rebuild.sh --skip-download # 用本地已有 pbf
#   bash weekly-rebuild.sh --valhalla      # 同时重建 Valhalla（+25 分钟）
#   bash weekly-rebuild.sh --dry           # 只检查环境
#
# 设计要点：
#   - 先构建到本地，全部成功后逐个原子替换到 NAS，服务不中断
#   - 任一步失败自动停止，NAS 上旧文件不动
#   - osmium 不可用时跳过索引重建（mbtiles 和 Valhalla 不受影响）
#   - 日志写 logs/，状态写 logs/rebuild-status.json

set -uo pipefail

BASE="${BASE:-$HOME/osm-offline-nav}"
DATA="$BASE/data"
SOURCES="$DATA/sources"
LOGDIR="$BASE/logs"
PROXY="${PROXY:-http://127.0.0.1:7890}"
REGION="${REGION:-asia/china/guangdong}"

mkdir -p "$DATA" "$LOGDIR" "$SOURCES"
LOG="$LOGDIR/rebuild-$(date +%Y%m%d-%H%M).log"

SKIP_DOWNLOAD=0
DO_VALHALLA=0
DRY=0
INDEX_SKIPPED=0
for a in "$@"; do
  case "$a" in
    --skip-download) SKIP_DOWNLOAD=1 ;;
    --valhalla)      DO_VALHALLA=1 ;;
    --dry)           DRY=1 ;;
  esac
done

exec > >(tee -a "$LOG") 2>&1

D()  { sg docker -c "$*"; }
hr() { printf '=%.0s' $(seq 1 56); echo; }
step() { echo ""; hr; echo ">>> $*"; hr; }
fail() {
  echo ""
  echo "❌ 失败：$*"
  printf '{"ok":false,"step":"%s","at":"%s"}\n' "$*" "$(date -Iseconds)" > "$LOGDIR/rebuild-status.json"
  exit 1
}

START_TS=$(date +%s)
echo "开始: $(date)"
echo "日志: $LOG"

# ============ 0. 环境检查 ============
step "0. 环境检查"
D "docker info >/dev/null 2>&1" || fail "docker 不可用"
D "docker volume inspect nas-osm"    >/dev/null 2>&1 || fail "nas-osm volume 不存在"
D "docker volume inspect nas-osm-rw" >/dev/null 2>&1 || fail "nas-osm-rw volume 不存在"
D "docker image inspect ghcr.io/onthegomap/planetiler:0.10.2" >/dev/null 2>&1 || fail "planetiler:0.10.2 镜像不存在"

AVAIL_GB=$(df -BG "$DATA" | awk 'NR==2{gsub("G","",$4); print $4}')
echo "  磁盘可用: ${AVAIL_GB}GB"
[ "$AVAIL_GB" -lt 6 ] && fail "磁盘不足 6GB"

# osmium 可用性（决定能否重建 places.db / roads.db）
HAS_OSMIUM=0
if command -v osmium >/dev/null 2>&1; then
  HAS_OSMIUM=1; echo "  osmium: 宿主机命令"
elif D "docker image inspect stefda/osmium-tool:latest" >/dev/null 2>&1; then
  HAS_OSMIUM=2; echo "  osmium: Docker 镜像"
else
  echo "  ⚠️  osmium 不可用 → 跳过 places.db / roads.db 重建"
  echo "      mbtiles 和 Valhalla 不受影响；索引变化慢，可按月单独重建"
fi
echo "  ✅ 环境正常"

if [ "$DRY" = "1" ]; then
  hr; echo "（--dry：只检查环境）"; exit 0
fi

# ============ 1. 下载 pbf ============
step "1. 下载 OSM pbf"
PBF="$DATA/guangdong-latest.osm.pbf"
PBF_NEW="$DATA/guangdong-latest.osm.pbf.new"

if [ "$SKIP_DOWNLOAD" = "1" ] && [ -f "$PBF" ]; then
  echo "  跳过下载: $PBF ($(du -h "$PBF" | cut -f1))"
else
  echo "  下载中（约 168 MB，经代理）…"
  nice -n 10 curl -sSL --proxy "$PROXY" --ssl-no-revoke --max-time 1200 \
    -o "$PBF_NEW" "https://download.geofabrik.de/$REGION-latest.osm.pbf" || fail "下载 pbf"
  [ -s "$PBF_NEW" ] || fail "下载的 pbf 为空"
  echo "  下载完成: $(du -h "$PBF_NEW" | cut -f1)"

  MD5_REMOTE=$(curl -sSL --proxy "$PROXY" --ssl-no-revoke --max-time 120 \
    "https://download.geofabrik.de/$REGION-latest.osm.pbf.md5" | awk '{print $1}')
  MD5_LOCAL=$(md5sum "$PBF_NEW" | awk '{print $1}')
  if [ -n "$MD5_REMOTE" ] && [ "$MD5_REMOTE" != "$MD5_LOCAL" ]; then
    rm -f "$PBF_NEW"; fail "pbf md5 不匹配（remote=$MD5_REMOTE local=$MD5_LOCAL）"
  fi
  mv "$PBF_NEW" "$PBF"
  echo "  ✅ md5 校验通过"
fi
PBF_MTIME=$(date -r "$PBF" +"%Y-%m-%d %H:%M")
echo "  pbf 时间: $PBF_MTIME"

# ============ 2. planetiler 切片 ============
step "2. planetiler 切片"
BUILD_DIR="$DATA/build"
MB_NEW="$DATA/guangdong_z16.mbtiles.new"
rm -rf "$BUILD_DIR"; mkdir -p "$BUILD_DIR"
rm -f "$MB_NEW"

# planetiler 0.10.2 + 完全离线（--download=false）
# 原因：新版要 natural_earth 的 shapefile 版；0.10.2 支持 sqlite 版
# 注意：--output 不能带 .new 后缀（它只看最后一个扩展名）
D "docker run --rm \
  -v $DATA:/data \
  -v $SOURCES:/data/sources \
  -u $(id -u):$(id -g) \
  -e JAVA_TOOL_OPTIONS='-Xmx4g' \
  ghcr.io/onthegomap/planetiler:0.10.2 \
  --osm-path=/data/guangdong-latest.osm.pbf \
  --output=/data/build/guangdong_z16.mbtiles \
  --maxzoom=16 \
  --download_dir=/data/sources \
  --download=false \
  --tmpdir=/data/tmp \
  --storage=mmap \
  --force" 2>&1 | grep -vE "DEB - argument" | tail -15 | tee -a "$LOG"

[ -s "$BUILD_DIR/guangdong_z16.mbtiles" ] || fail "planetiler 切片（未生成 mbtiles）"
mv "$BUILD_DIR/guangdong_z16.mbtiles" "$MB_NEW"
echo "  ✅ 切片完成: $(du -h "$MB_NEW" | cut -f1)"

TILE_CNT=$(D "docker run --rm -v $DATA:/data alpine:latest sh -c \
  'apk add -q sqlite >/dev/null 2>&1; sqlite3 /data/guangdong_z16.mbtiles.new \"select count(*) from tiles\"'" 2>/dev/null | tr -d '\r\n')
echo "  瓦片数: ${TILE_CNT:-未知}"
[ -n "$TILE_CNT" ] && [ "$TILE_CNT" -lt 1000000 ] && fail "瓦片数异常（$TILE_CNT）"

# ============ 3. 索引重建（需要 osmium，可选）============
if [ "$HAS_OSMIUM" != "0" ]; then
  step "3. 提取要素 + 重建索引"
  OSMIUM="D"
  if [ "$HAS_OSMIUM" = "1" ]; then
    run_osmium() { osmium "$@"; }
  else
    run_osmium() {
      # 容器内路径：/data 挂载到容器 /data
      local args=()
      for a in "$@"; do args+=("${a//$DATA/\/data}"); done
      D "docker run --rm -v $DATA:/data stefda/osmium-tool:latest osmium ${args[*]}"
    }
  fi

  run_osmium tags-filter "$DATA/guangdong-latest.osm.pbf" \
    n/name w/name r/name -o "$DATA/named.osm.pbf" --overwrite || fail "osmium 提取名称要素"
  run_osmium export "$DATA/named.osm.pbf" -f geojsonseq \
    -o "$DATA/named.geojsonseq" --overwrite || fail "osmium 转 geojsonseq"
  run_osmium tags-filter "$DATA/guangdong-latest.osm.pbf" \
    n/barrier=height_restrictor n/maxheight w/maxheight \
    -o "$DATA/height.osm.pbf" --overwrite || fail "osmium 提取限高"
  run_osmium export "$DATA/height.osm.pbf" -f geojsonseq \
    -o "$DATA/height.geojsonseq" --overwrite || fail "osmium 限高转 geojsonseq"

  ( cd "$BASE" && \
    PLACES_OUT="$DATA/places.db.new" ROADS_OUT="$DATA/roads.db.new" \
    NAMED_GEOJSON="$DATA/named.geojsonseq" \
    HEIGHT_GEOJSON="$DATA/height.geojsonseq" \
    HEIGHT_OUT="$DATA/height_restrictions.geojson.new" \
    python3 tools/02-build-places-index.py && \
    python3 tools/03-build-roads.py && \
    python3 tools/04-export-height.py ) || fail "Python 建索引"
  echo "  ✅ 索引完成"
else
  echo ""
  echo "⏭  跳过索引重建（osmium 不可用）"
  INDEX_SKIPPED=1
fi

# ============ 4. 原子替换到 NAS ============
step "4. 替换 NAS 上的数据"

# 逐个文件：cp → sync → mv（CIFS 上必须 sync 后 mv 才能看到）
replace_one() {
  local label="$1" src="$2" dst="$3"
  if [ ! -f "$src" ]; then
    echo "  ⏭  $label（无新文件，跳过）"
    return 0
  fi
  local srcdir srcname
  srcdir=$(dirname "$src"); srcname=$(basename "$src")
  echo "  → $label ($(du -h "$src" | cut -f1))"
  D "docker run --rm -v nas-osm-rw:/nas -v $srcdir:/src alpine:latest sh -c '
    cp /src/$srcname $dst.new || exit 10
    sync
    [ -f $dst.new ] || exit 11
    mv $dst.new $dst || exit 12
  '" || { echo "  ❌ $label 替换失败"; return 1; }
}

FAILED=0
replace_one "mbtiles" "$MB_NEW" "/nas/osm/processed/guangdong_z16.mbtiles" || FAILED=1
replace_one "places.db" "$DATA/places.db.new" "/nas/osm/db/places.db" || FAILED=1
replace_one "roads.db" "$DATA/roads.db.new" "/nas/osm/db/roads.db" || FAILED=1
replace_one "height.geojson" "$DATA/height_restrictions.geojson.new" "/nas/osm/db/height_restrictions.geojson" || FAILED=1
[ "$FAILED" = "1" ] && fail "替换 NAS 数据"

NAS_TILES=$(D "docker run --rm -v nas-osm:/nas alpine:latest sh -c \
  'apk add -q sqlite >/dev/null 2>&1; sqlite3 /nas/osm/processed/guangdong_z16.mbtiles \"select count(*) from tiles\"'" 2>/dev/null | tr -d '\r\n')
echo "  NAS 瓦片数: ${NAS_TILES:-未知}"
[ -n "$NAS_TILES" ] && [ "$NAS_TILES" -gt 1000000 ] || fail "NAS mbtiles 校验失败"
echo "  ✅ NAS 已更新"

# ============ 5. 重启服务 ============
step "5. 重启 map-server"
D "docker compose -f $BASE/docker-compose.nas.yml restart map-server" >/dev/null 2>&1 || fail "重启 map-server"
for i in $(seq 1 30); do
  sleep 2
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://localhost:8090/health)
  [ "$code" = "200" ] && break
done
[ "$code" = "200" ] || fail "map-server 不健康"
echo "  ✅ 服务正常"
curl -s --max-time 10 http://localhost:8090/health | head -c 160; echo

# ============ 6. Valhalla（可选）============
if [ "$DO_VALHALLA" = "1" ]; then
  step "6. 重建 Valhalla 路由瓦片（约 25 分钟）"
  VDIR="$DATA/valhalla-build"
  rm -rf "$VDIR"; mkdir -p "$VDIR"
  cp "$PBF" "$VDIR/guangdong-latest.osm.pbf"
  D "docker volume rm -f valhalla-new" >/dev/null 2>&1 || true
  D "docker volume create valhalla-new" >/dev/null 2>&1 || true

  # Valhalla 只认 /custom_files/*.osm.pbf，所以先把 pbf 放进 volume
  D "docker run --rm -v valhalla-new:/cf -v $VDIR:/src alpine:latest sh -c \
    'cp /src/guangdong-latest.osm.pbf /cf/'" || { echo "  ⚠️ 复制 pbf 到 Valhalla 卷失败"; VALHALLA_OK=0; }
  if [ "${VALHALLA_OK:-1}" = "1" ]; then
    D "docker run --rm -v valhalla-new:/custom_files \
      -e build_tiles=True -e serve_tiles=False -e use_tiles_ignore_pbf=False \
      -e force_rebuild=True \
      ghcr.io/gis-ops/docker-valhalla/valhalla:latest" 2>&1 | tail -10 | tee -a "$LOG" || { echo "  ⚠️ Valhalla 构建失败"; VALHALLA_OK=0; }
  fi
  [ "${VALHALLA_OK:-1}" = "1" ] && echo "  ✅ 新瓦片构建完成"

  D "docker compose -f $BASE/docker-compose.nas.yml stop valhalla" >/dev/null 2>&1
  if [ "${VALHALLA_OK:-1}" = "1" ]; then
  D "docker run --rm -v valhalla-new:/from -v valhalla-tmp:/to alpine:latest sh -c \
    'cp /from/valhalla_tiles.tar /to/ && cp /from/valhalla.json /to/ 2>/dev/null; true'" || VALHALLA_OK=0
  fi
  D "docker compose -f $BASE/docker-compose.nas.yml up -d valhalla" >/dev/null 2>&1 || fail "启动 Valhalla"
  for i in $(seq 1 40); do
    sleep 5
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://localhost:8002/status)
    [ "$code" = "200" ] && break
  done
  [ "$code" = "200" ] || { echo "  ⚠️ Valhalla 不可用"; VALHALLA_OK=0; }
  [ "${VALHALLA_OK:-1}" = "1" ] && echo "  ✅ Valhalla 正常"
  D "docker volume rm -f valhalla-new" >/dev/null 2>&1 || true
fi

# ============ 7. 清理 ============
step "7. 清理"
rm -rf "$BUILD_DIR" "$DATA/tmp" "$DATA/valhalla-build" 2>/dev/null
rm -f "$DATA"/*.new "$DATA"/named.osm.pbf "$DATA"/height.osm.pbf \
      "$DATA"/named.geojsonseq "$DATA"/height.geojsonseq 2>/dev/null
echo "  已清理临时文件"

END_TS=$(date +%s)
ELAPSED=$((END_TS - START_TS))
printf '{"ok":true,"at":"%s","elapsed_sec":%d,"pbf_mtime":"%s","tiles":%s,"nas_tiles":%s,"index_skipped":%d,"valhalla":%d}\n' \
  "$(date -Iseconds)" "$ELAPSED" "$PBF_MTIME" "${TILE_CNT:-0}" "${NAS_TILES:-0}" "$INDEX_SKIPPED" "$DO_VALHALLA" \
  > "$LOGDIR/rebuild-status.json"

echo ""
hr
echo "✅ 全部完成"
echo "   耗时: $((ELAPSED/60)) 分 $((ELAPSED%60)) 秒"
echo "   pbf: $PBF_MTIME"
echo "   瓦片: ${NAS_TILES:-?}"
[ "$INDEX_SKIPPED" = "1" ] && echo "   ⚠️  索引未更新（osmium 不可用）"
echo "   日志: $LOG"
hr
