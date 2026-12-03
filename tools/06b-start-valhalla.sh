#!/bin/bash
# 启动 Valhalla 容器并等待就绪
echo "===== 启动 valhalla 容器 ====="
sudo docker start valhalla 2>&1

echo
echo "===== 等待服务就绪 ====="
for i in $(seq 1 40); do
  sleep 2
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 3 http://localhost:8002/status 2>/dev/null)
  if [ "$code" = "200" ]; then
    echo "Valhalla 就绪 (${i}次检查, $((i*2))s)"
    break
  fi
  if [ $((i % 5)) -eq 0 ]; then
    echo "  等待中... ${i}次 (${code:-timeout})"
  fi
done

echo
echo "===== 状态 ====="
curl -s --max-time 5 http://localhost:8002/status 2>&1 | head -c 300
echo
echo
echo "===== 容器状态 ====="
sudo docker ps --filter name=valhalla --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'

echo
echo "===== 测试路线 ====="
curl -s --max-time 20 'http://localhost:8002/route?json={"locations":[{"lat":22.5431,"lon":114.0579},{"lat":22.5431,"lon":114.0579}],"costing":"auto"}' 2>&1 | head -c 150
