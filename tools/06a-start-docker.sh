#!/bin/bash
# 启动 Docker daemon 并检查 Valhalla 容器
echo "===== 检查 docker 二进制 ====="
which docker dockerd 2>/dev/null || echo "未安装"

echo
echo "===== 启动 dockerd ====="
if pgrep -x dockerd > /dev/null; then
  echo "dockerd 已在运行 (PID $(pgrep -x dockerd))"
else
  sudo nohup dockerd > /tmp/dockerd.log 2>&1 &
  echo "已后台启动 dockerd，等待就绪..."
  for i in $(seq 1 20); do
    sleep 1
    if sudo docker info > /dev/null 2>&1; then
      echo "dockerd 就绪 (${i}s)"
      break
    fi
  done
fi

echo
echo "===== Docker 版本 ====="
sudo docker info --format '{{.ServerVersion}}' 2>&1 | head -2

echo
echo "===== 容器列表 ====="
sudo docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}' 2>&1

echo
echo "===== dockerd 日志尾部（如果启动失败）====="
if ! sudo docker info > /dev/null 2>&1; then
  tail -20 /tmp/dockerd.log 2>/dev/null
fi
