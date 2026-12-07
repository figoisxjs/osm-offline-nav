#!/bin/bash
# 在目标 Linux 机器上部署「广东离线地图导航」（数据从 NAS 读）
#
# 用法：
#   bash deploy-nas.sh
#
# 环境变量（可覆盖）：
#   NAS_HOST=192.168.0.108
#   NAS_SHARE=downloads
#   NAS_USER=carlos.xie
#   NAS_PASS=***
#   MAP_PORT=8090
#
# 前置：Docker + docker compose 已安装；代码已 scp 到 ~/osm-offline-nav
set -euo pipefail

NAS_HOST="${NAS_HOST:-192.168.0.108}"
NAS_SHARE="${NAS_SHARE:-downloads}"
NAS_USER="${NAS_USER:-carlos.xie}"
NAS_PASS="${NAS_PASS:-}"
MAP_PORT="${MAP_PORT:-8090}"
APP_DIR="${APP_DIR:-$HOME/osm-offline-nav}"

if [ -z "$NAS_PASS" ]; then
  echo "错误：需要 NAS_PASS 环境变量"
  exit 1
fi

# docker 组在已登录会话中可能未生效，统一走 sg docker
D() { sg docker -c "$*"; }

echo "===== 1. 创建 NAS 的 CIFS volume ====="
if D "docker volume inspect nas-osm" >/dev/null 2>&1; then
  echo "  nas-osm 已存在，跳过"
else
  D "docker volume create --driver local \
    --opt type=cifs \
    --opt device=//$NAS_HOST/$NAS_SHARE \
    --opt o=username=$NAS_USER,password=$NAS_PASS,vers=2.0,ro,iocharset=utf8 \
    nas-osm"
  echo "  已创建"
fi

echo
echo "===== 2. 验证 NAS 可读 ====="
D "docker run --rm -v nas-osm:/nas alpine:latest ls -lh /nas/osm/processed/ /nas/osm/db/" 2>&1 | sed 's/^/  /'

echo
echo "===== 3. 准备 Valhalla 瓦片卷 ====="
HAVE_TAR=$(D "docker run --rm -v valhalla-tmp:/cf alpine:latest test -f /cf/valhalla_tiles.tar && echo yes || echo no" 2>/dev/null | tr -d '\r\n')
if [ "$HAVE_TAR" = "yes" ]; then
  echo "  valhalla_tmp 已有瓦片，跳过"
else
  echo "  从 NAS 复制瓦片（约 368 MB，30 秒）…"
  D "docker run --rm -v nas-osm:/nas:ro -v valhalla-tmp:/cf alpine:latest \
    sh -c 'cp /nas/osm/valhalla/valhalla_tiles.tar /cf/ && cp /nas/osm/valhalla/valhalla.json /cf/'"
  echo "  完成"
fi

echo
echo "===== 4. 构建镜像 ====="
cd "$APP_DIR"
# 基础镜像走国内加速
if ! D "docker image inspect node:24-alpine" >/dev/null 2>&1; then
  D "docker pull docker.m.daocloud.io/library/node:24-alpine"
  D "docker tag docker.m.daocloud.io/library/node:24-alpine node:24-alpine"
fi
D "docker build -t osm-offline-nav:latest ." 2>&1 | tail -3

echo
echo "===== 5. 启动 ====="
D "docker compose -f docker-compose.nas.yml up -d" 2>&1 | tail -6

echo
echo "===== 6. 等待就绪 ====="
for i in $(seq 1 40); do
  sleep 3
  h=$(curl -s --max-time 5 "http://localhost:$MAP_PORT/health" 2>/dev/null || true)
  if echo "$h" | grep -q '"valhalla":"ok"'; then
    echo "  就绪（$((i*3))s）"
    break
  fi
  [ $((i % 10)) -eq 0 ] && echo "  等待中 $((i*3))s…"
done

echo
echo "===== 7. 验证 ====="
echo -n "  health: "
curl -s --max-time 10 "http://localhost:$MAP_PORT/health" | head -c 200
echo
echo -n "  局域网 IP: "
IP=$(hostname -I | awk '{print $1}')
curl -s -o /dev/null -w "%{http_code}\n" --max-time 5 "http://$IP:$MAP_PORT/health"

echo
echo "部署完成："
echo "  本机     http://localhost:$MAP_PORT/nav.html"
echo "  局域网   http://$IP:$MAP_PORT/nav.html"
