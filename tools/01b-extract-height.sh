#!/bin/bash
# 提取所有含限高相关标签的要素
set -e
SRC=/home/dsh/valhalla/custom_files/guangdong-latest.osm.pbf
OUT=/home/dsh/osm-index

echo "===== 提取限高相关要素 ====="
# barrier=height_restrictor / maxheight / maxheight:physical / maxheight:legal
osmium tags-filter $SRC \
  nwr/barrier=height_restrictor \
  nwr/maxheight \
  nwr/maxheight:physical \
  nwr/maxheight:legal \
  nwr/barrier=gate \
  nwr/barrier=lift_gate \
  nwr/barrier=bollard \
  -o $OUT/height_limits.osm.pbf --overwrite 2>&1 | tail -3

echo
echo "===== 统计 ====="
osmium fileinfo -e $OUT/height_limits.osm.pbf 2>&1 | grep -E "Number of|Bounding"

echo
echo "===== 转成 GeoJSON 查看 ====="
osmium export $OUT/height_limits.osm.pbf -f geojsonseq -o $OUT/height_limits.geojsonseq --overwrite 2>&1 | tail -2
ls -lh $OUT/height_limits.geojsonseq
