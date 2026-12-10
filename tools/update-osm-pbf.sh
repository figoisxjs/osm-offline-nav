#!/usr/bin/env bash
# 增量更新本地 OSM pbf（用 Geofabrik 的 .osc.gz 日增量）
#
# ⚠️ 重要：这只省"下载"，不省"重建"。
#    planetiler 和 Valhalla 都只能全量重建，见 docs/UPDATE.md。
#    除非带宽紧张，否则全量重下通常更省心（168 MB，约 1 分钟）。
#
# 用法：
#   bash tools/update-osm-pbf.sh            # 应用增量
#   bash tools/update-osm-pbf.sh --dry      # 只下载不合并
#
# 环境变量：
#   PBF         本地 pbf 路径（默认 ./data/guangdong-latest.osm.pbf）
#   REGION      Geofabrik 区域（默认 asia/china/guangdong）
#   MAX_DAYS    最多追多少个增量（默认 40，超了建议全量重下）
#   PROXY       下载用的 HTTP 代理（可选，如 http://127.0.0.1:7897）
#
# 首次使用需要先全量下载一次并记录 state：
#   curl -L -o data/guangdong-latest.osm.pbf \
#     https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf
#   curl -sSL https://download.geofabrik.de/asia/china/guangdong/updates/state.txt \
#     > data/guangdong-latest.updates-state.txt

set -euo pipefail

REGION="${REGION:-asia/china/guangdong}"
PBF="${PBF:-./data/guangdong-latest.osm.pbf}"
MAX_DAYS="${MAX_DAYS:-40}"
PROXY="${PROXY:-}"
DRY=0
[ "${1:-}" = "--dry" ] && DRY=1

BASE="https://download.geofabrik.de/$REGION"
STATE_LOCAL="${PBF%.osm.pbf}.updates-state.txt"
CURL=(curl -sSL)
[ -n "$PROXY" ] && CURL=(curl -sSL --proxy "$PROXY" --ssl-no-revoke)

command -v osmium >/dev/null || { echo "需要 osmium-tool：sudo apt install osmium-tool"; exit 1; }
command -v curl   >/dev/null || { echo "需要 curl"; exit 1; }
[ -f "$PBF" ] || { echo "pbf 不存在：$PBF"; exit 1; }

hr() { printf '=%.0s' $(seq 1 50); echo; }

hr; echo "1. 读取远端 state"
REMOTE_STATE=$("${CURL[@]}" --max-time 60 "$BASE/updates/state.txt")
REMOTE_SEQ=$(echo "$REMOTE_STATE" | grep -oP 'sequenceNumber=\K\d+')
REMOTE_TS=$(echo "$REMOTE_STATE" | grep -oP 'timestamp=\K.*' | head -1)
echo "   远端 seq=$REMOTE_SEQ  ($REMOTE_TS)"

if [ -f "$STATE_LOCAL" ]; then
  LOCAL_SEQ=$(grep -oP 'sequenceNumber=\K\d+' "$STATE_LOCAL" | head -1 || echo 0)
else
  echo ""
  echo "   本地没有 state 文件：$STATE_LOCAL"
  echo "   无法确定本地 pbf 对应哪个增量序号，请先全量重下并保存 state。"
  exit 0
fi
echo "   本地 seq=$LOCAL_SEQ"

if [ "$REMOTE_SEQ" -le "$LOCAL_SEQ" ]; then
  echo "   已是最新，无需更新"; exit 0
fi

NEED=$((REMOTE_SEQ - LOCAL_SEQ))
echo "   需要应用 $NEED 个增量"
if [ "$NEED" -gt "$MAX_DAYS" ]; then
  echo "   ⚠️ 超过 MAX_DAYS=$MAX_DAYS，增量链可能不全"
  echo "   建议直接全量重下：${CURL[*]} -o \"$PBF\" \"$BASE-latest.osm.pbf\""
  exit 2
fi

# ---- 发现增量文件位置（Geofabrik 目录是多层嵌套，且层级会变）----
hr; echo "2. 定位增量文件"
# 抓顶层 updates 目录，找出所有子目录
subdirs=$("${CURL[@]}" --max-time 30 "$BASE/updates/" \
  | grep -oP 'href="\K[0-9]+/' | tr -d '/' | sort -u)
[ -z "$subdirs" ] && { echo "   无法列举 updates 子目录"; exit 1; }
echo "   updates 子目录: $(echo $subdirs | tr '\n' ' ')"

TMPDIR=$(mktemp -d); trap 'rm -rf "$TMPDIR"' EXIT

find_osc() {
  local seq="$1" d1 d2
  for d1 in $subdirs; do
    # 先试该子目录本身
    local code
    code=$("${CURL[@]}" -o /dev/null -w '%{http_code}' -I --max-time 12 \
      "$BASE/updates/$d1/$seq.osc.gz" 2>/dev/null || true)
    [ "$code" = "200" ] && { echo "updates/$d1/$seq.osc.gz"; return 0; }
    # 再试它的下一层子目录
    for d2 in $("${CURL[@]}" --max-time 12 "$BASE/updates/$d1/" \
                 | grep -oP 'href="\K[0-9]+/' | tr -d '/' | sort -u); do
      code=$("${CURL[@]}" -o /dev/null -w '%{http_code}' -I --max-time 12 \
        "$BASE/updates/$d1/$d2/$seq.osc.gz" 2>/dev/null || true)
      [ "$code" = "200" ] && { echo "updates/$d1/$d2/$seq.osc.gz"; return 0; }
    done
  done
  return 1
}

hr; echo "3. 下载增量"
OK=0
for (( s=LOCAL_SEQ+1; s<=REMOTE_SEQ; s++ )); do
  if ! rel=$(find_osc "$s"); then
    echo "   ❌ 找不到 $s.osc.gz —— 增量链断了，必须全量重下"
    exit 3
  fi
  out="$TMPDIR/$(printf '%06d' "$s").osc.gz"
  "${CURL[@]}" --max-time 180 -o "$out" "$BASE/$rel"
  sz=$(stat -c%s "$out" 2>/dev/null || stat -f%z "$out")
  echo "   ✔ $s  ${sz}B  ($rel)"
  OK=$((OK+1))
done
echo "   共 $OK 个，合计 $(du -sh "$TMPDIR" | cut -f1)"

if [ "$DRY" = "1" ]; then
  hr; echo "（--dry：只下载，不合并）"; exit 0
fi

# ---- 按序号顺序合并 ----
hr; echo "4. 合并到 pbf"
# shellcheck disable=SC2046
osmium apply-changes "$PBF" $(ls -1 "$TMPDIR"/*.osc.gz | sort) -o "$PBF.new" --overwrite
mv "$PBF.new" "$PBF"
echo "   ✅ 已合并"

hr; echo "5. 校验"
osmium fileinfo -e "$PBF" 2>&1 | grep -iE "number of (nodes|ways|relations)" | sed 's/^/   /'

echo "$REMOTE_STATE" > "$STATE_LOCAL"
echo "   state 已更新 → seq=$REMOTE_SEQ"

hr; echo "完成"
echo "   pbf: $PBF ($(du -h "$PBF" | cut -f1))"
echo ""
echo "   注意：切片和路由瓦片仍需全量重建（工具链限制）："
echo "     java -Xmx4g -jar planetiler.jar --osm-path=\"$PBF\" \\"
echo "       --output=guangdong_z16.mbtiles --maxzoom=16 --force"
echo "     python tools/02-build-places-index.py"
echo "     python tools/03-build-roads.py"
echo "   Valhalla 需删掉 valhalla_tiles.tar 让容器重建（约 25 分钟）"
