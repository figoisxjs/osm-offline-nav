#!/bin/bash
# 开机自检：如果上次重建超过 N 天，自动补跑
#
# 背景：cron 只在周日 03:00 触发，如果那时机器关机就永远错过。
# 这个脚本挂在 @reboot，开机后检查数据新鲜度，过期就补。
#
# 用法：bash ensure-fresh.sh [--max-age-days 8] [--dry]

set -uo pipefail

BASE="${BASE:-$HOME/osm-offline-nav}"
STATUS="$BASE/logs/rebuild-status.json"
MAX_AGE_DAYS=8
DRY=0
for a in "$@"; do
  case "$a" in
    --max-age-days) shift; MAX_AGE_DAYS="$1" ;;
    --dry) DRY=1 ;;
  esac
done

log() { echo "[$(date '+%F %T')] $*"; }

# ---- 读取上次成功重建时间 ----
LAST_OK=""
if [ -f "$STATUS" ]; then
  LAST_OK=$(python3 -c "
import json
try:
    d = json.load(open('$STATUS'))
    print(d.get('at','') if d.get('ok') else '')
except Exception:
    print('')
" 2>/dev/null)
fi

# ---- 如果 status 不可用，回退到日志文件时间 ----
if [ -z "$LAST_OK" ]; then
  LAST_LOG=$(ls -t "$BASE"/logs/rebuild-*.log 2>/dev/null | head -1)
  if [ -n "$LAST_LOG" ]; then
    LAST_OK=$(date -r "$LAST_LOG" '+%Y-%m-%dT%H:%M:%S+08:00')
    log "status 无记录，回退用日志时间: $LAST_OK"
  fi
fi

if [ -z "$LAST_OK" ]; then
  log "没有历史重建记录 → 触发首次重建"
  NEED=1
else
  # 计算天数差
  DAYS=$(python3 -c "
from datetime import datetime, timezone, timedelta
import sys
try:
    t = datetime.fromisoformat('$LAST_OK')
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone(timedelta(hours=8)))
    age = (datetime.now(timezone.utc) - t.astimezone(timezone.utc)).total_seconds() / 86400
    print(int(age))
except Exception:
    print(999)
" 2>/dev/null)
  log "上次成功重建: $LAST_OK（$DAYS 天前，阈值 $MAX_AGE_DAYS 天）"
  if [ "${DAYS:-999}" -ge "$MAX_AGE_DAYS" ]; then
    NEED=1
  else
    NEED=0
  fi
fi

if [ "$NEED" = "0" ]; then
  log "数据足够新，跳过"
  exit 0
fi

log "数据过期 → 开始补跑重建"

if [ "$DRY" = "1" ]; then
  log "（--dry：不实际执行）"
  exit 0
fi

# 等网络和 Docker 完全就绪
for i in $(seq 1 30); do
  if curl -s -o /dev/null --max-time 3 https://download.geofabrik.de/ 2>/dev/null \
     || curl -s -o /dev/null --max-time 3 --proxy http://127.0.0.1:7890 https://download.geofabrik.de/ 2>/dev/null; then
    break
  fi
  sleep 10
done
sleep 15

cd "$BASE" || exit 1
PROXY=http://127.0.0.1:7890 nice -n 10 bash tools/weekly-rebuild.sh \
  >> "$BASE/logs/ensure-fresh.log" 2>&1
log "补跑结束，exit=$?"
