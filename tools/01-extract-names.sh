#!/bin/bash
set -e
SRC=/home/dsh/valhalla/custom_files/guangdong-latest.osm.pbf
OUT=/home/dsh/osm-index
mkdir -p $OUT

echo "===== 源文件 ====="
ls -lh $SRC

echo
echo "===== 步骤1: 提取带 name 的要素 ====="
time osmium tags-filter $SRC \
  n/name w/name r/name \
  -o $OUT/named.osm.pbf --overwrite 2>&1 | tail -5

echo
echo "===== 提取结果 ====="
ls -lh $OUT/named.osm.pbf

echo
echo "===== 统计 ====="
osmium fileinfo -e $OUT/named.osm.pbf 2>&1 | head -30
