// 道路走廊生成：LineString → 排除用多边形
// 用「法线偏移」生成左右边界，形成贴合路面的走廊

/**
 * 沿折线生成走廊多边形
 * @param {number[][]} coords  [[lon, lat], ...]
 * @param {number} halfWidthM  半宽（米）
 * @returns {number[][]} 闭合多边形坐标
 */
function lineToCorridor(coords, halfWidthM = 35) {
  if (!coords || coords.length < 2) return null;

  const M_PER_DEG_LAT = 110540;

  // 计算每点的法向量（垂直方向）
  const normals = [];
  for (let i = 0; i < coords.length; i++) {
    const p = coords[i];
    let dx, dy;

    if (i === 0) {
      dx = coords[1][0] - p[0];
      dy = coords[1][1] - p[1];
    } else if (i === coords.length - 1) {
      dx = p[0] - coords[i - 1][0];
      dy = p[1] - coords[i - 1][1];
    } else {
      // 前后两段的归一化平均，避免拐角断裂
      const d1x = p[0] - coords[i - 1][0];
      const d1y = p[1] - coords[i - 1][1];
      const d2x = coords[i + 1][0] - p[0];
      const d2y = coords[i + 1][1] - p[1];
      const n1 = Math.hypot(d1x, d1y) || 1;
      const n2 = Math.hypot(d2x, d2y) || 1;
      dx = d1x / n1 + d2x / n2;
      dy = d1y / n1 + d2y / n2;
    }

    const len = Math.hypot(dx, dy);
    if (len < 1e-12) {
      normals.push([0, 0]);
    } else {
      // 法向量 = 切线旋转90度
      normals.push([-dy / len, dx / len]);
    }
  }

  // 分别向两侧偏移
  const left = [];
  const right = [];
  for (let i = 0; i < coords.length; i++) {
    const p = coords[i];
    const [nx, ny] = normals[i];
    const latRad = p[1] * Math.PI / 180;
    const mPerDegLon = 111320 * Math.cos(latRad);

    const dLat = (ny * halfWidthM) / M_PER_DEG_LAT;
    const dLon = (nx * halfWidthM) / (mPerDegLon || 1);

    left.push([p[0] + dLon, p[1] + dLat]);
    right.push([p[0] - dLon, p[1] - dLat]);
  }

  // 闭合：左正序 + 右倒序 + 回到起点
  const poly = [...left, ...right.reverse()];
  poly.push(poly[0]);
  return poly;
}

/** 近似面积（平方米） */
function polygonAreaM2(poly) {
  if (!poly || poly.length < 4) return 0;
  const lat0 = poly[0][1];
  const mPerDegLon = 111320 * Math.cos(lat0 * Math.PI / 180);
  let area = 0;
  for (let i = 0; i < poly.length - 1; i++) {
    const x1 = poly[i][0] * mPerDegLon;
    const y1 = poly[i][1] * 110540;
    const x2 = poly[i + 1][0] * mPerDegLon;
    const y2 = poly[i + 1][1] * 110540;
    area += x1 * y2 - x2 * y1;
  }
  return Math.abs(area / 2);
}

/** 近似周长（米） */
function polygonPerimM(poly) {
  if (!poly || poly.length < 2) return 0;
  const lat0 = poly[0][1];
  const mPerDegLon = 111320 * Math.cos(lat0 * Math.PI / 180);
  let perim = 0;
  for (let i = 0; i < poly.length - 1; i++) {
    const dx = (poly[i + 1][0] - poly[i][0]) * mPerDegLon;
    const dy = (poly[i + 1][1] - poly[i][1]) * 110540;
    perim += Math.hypot(dx, dy);
  }
  return perim;
}

module.exports = { lineToCorridor, polygonAreaM2, polygonPerimM };

// 自测
if (require.main === module) {
  // 一条 1km 的直线（东西向）
  const line = [];
  for (let i = 0; i <= 10; i++) {
    line.push([113.9 + i * 0.0009, 22.54]);   // 0.0009度 ≈ 93m
  }
  const corridor = lineToCorridor(line, 35);
  console.log('直线测试:');
  console.log('  输入点数:', line.length);
  console.log('  走廊点数:', corridor.length);
  console.log('  面积:', polygonAreaM2(corridor).toFixed(0), 'm²');
  console.log('  周长:', polygonPerimM(corridor).toFixed(0), 'm');
  console.log('  理论: 长度约 930m × 宽 70m = ', (930 * 70).toFixed(0), 'm²');

  // L 形弯道测试
  const lshape = [
    [113.90, 22.54],
    [113.905, 22.54],
    [113.905, 22.545],
  ];
  const c2 = lineToCorridor(lshape, 30);
  console.log('\nL形弯道测试:');
  console.log('  走廊点数:', c2.length);
  console.log('  面积:', polygonAreaM2(c2).toFixed(0), 'm²');
  console.log('  是否闭合:', c2[0][0] === c2[c2.length-1][0] && c2[0][1] === c2[c2.length-1][1]);
}
