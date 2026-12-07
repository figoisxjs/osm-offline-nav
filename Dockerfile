# 广东离线地图导航 · 服务端镜像
#
# 数据文件（mbtiles / places.db / roads.db / stations_all.db）不打进镜像，
# 通过 volume 挂载到 /data。
#
# 构建：
#   docker build -t osm-offline-nav .
#
# 运行：
#   docker run -d -p 8090:8090 \
#     -v /path/to/data:/data:ro \
#     -e VALHALLA=http://host.docker.internal:8002 \
#     osm-offline-nav

FROM node:24-alpine

# wget 用于健康检查
RUN apk add --no-cache wget

WORKDIR /app/server

# 服务端代码
COPY server/ ./

# 前端静态资源（含 sprites）
COPY web/ ./web/

# 字体：优先使用本地已有的（构建上下文里有就复制），否则构建时下载
# 中文地名能否显示取决于这些字形分片
ARG FONTS_SOURCE=none
RUN set -eux; \
    if [ -d /app/server/web/fonts ] && [ -n "$(ls -A /app/server/web/fonts 2>/dev/null || true)" ]; then \
      echo "使用构建上下文中的字体"; \
    else \
      echo "构建上下文中无字体，开始下载…"; \
      mkdir -p /app/server/web/fonts; \
      for FONT in "Noto Sans Regular" "Noto Sans Bold" "Noto Sans Italic"; do \
        ENC=$(echo "$FONT" | sed 's/ /%20/g'); \
        DIR="/app/server/web/fonts/$FONT"; \
        mkdir -p "$DIR"; \
        START=0; \
        while [ $START -le 40960 ]; do \
          END=$((START + 255)); \
          wget -q -O "$DIR/$START-$END.pbf" \
            "https://demotiles.maplibre.org/font/$ENC/$START-$END.pbf" || rm -f "$DIR/$START-$END.pbf"; \
          START=$((START + 256)); \
        done; \
      done; \
      echo "字体下载完成"; \
    fi

# 数据目录（运行时挂载）
RUN mkdir -p /data

ENV PORT=8090 \
    MBTILES=/data/guangdong_z16.mbtiles \
    PLACES_DB=/data/places.db \
    ROADS_DB=/data/roads.db \
    STATIONS_DB=/data/stations.db \
    STATIONS_ALL_DB=/data/stations_all.db \
    HEIGHT_GEOJSON=/data/height_restrictions.geojson \
    VALHALLA=http://valhalla:8002 \
    NODE_OPTIONS="--max-old-space-size=2048"

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD wget -qO- http://localhost:8090/health > /dev/null 2>&1 || exit 1

# 非 root 运行
RUN addgroup -S mapuser && adduser -S mapuser -G mapuser && chown -R mapuser:mapuser /app
USER mapuser

CMD ["node", "server_nav.js"]
