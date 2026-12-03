// Valhalla 转向类型 → 中文（官方类型定义）
// 来源: valhalla/proto/tripdirections.proto DirectionsType
const MANEUVER_ZH = {
  0:  { icon: '🚩', text: '出发',        fmt: '出发' },
  1:  { icon: '⬆️', text: '继续直行',    fmt: '继续{V}行驶' },
  2:  { icon: '⬆️', text: '继续直行',    fmt: '继续沿{V}直行' },
  3:  { icon: '↗️', text: '靠右',        fmt: '靠右进入{V}' },
  4:  { icon: '🏁', text: '到达目的地',  fmt: '已到达目的地' },
  5:  { icon: '➡️', text: '向右转',      fmt: '右转' },
  6:  { icon: '↪️', text: '右转',        fmt: '右转进入{V}' },
  7:  { icon: '⬅️', text: '向左转',      fmt: '左转' },
  8:  { icon: '↩️', text: '左转',        fmt: '左转进入{V}' },
  9:  { icon: '↩️', text: '稍向左偏',    fmt: '稍向左偏至{V}' },
  10: { icon: '↪️', text: '稍向右偏',    fmt: '稍向右偏至{V}' },
  11: { icon: '🔙', text: '掉头',        fmt: '掉头进入{V}' },
  12: { icon: '↩️', text: '左掉头',      fmt: '向左掉头进入{V}' },
  13: { icon: '↪️', text: '右掉头',      fmt: '向右掉头进入{V}' },
  14: { icon: '➡️', text: '靠右',        fmt: '靠右进入{V}' },
  15: { icon: '⬅️', text: '左转',        fmt: '左转进入{V}' },
  16: { icon: '↖️', text: '稍向左偏',    fmt: '稍向左偏进入{V}' },
  17: { icon: '↗️', text: '稍向右偏',    fmt: '稍向右偏进入{V}' },
  18: { icon: '🛣️', text: '上匝道',      fmt: '上匝道进入{V}' },
  19: { icon: '🛣️', text: '下匝道',      fmt: '下匝道进入{V}' },
  20: { icon: '🛣️', text: '下高速',      fmt: '驶出高速{V}' },
  21: { icon: '🛣️', text: '上高速',      fmt: '驶入高速{V}' },
  22: { icon: '⏩', text: '继续',        fmt: '继续沿{V}行驶' },
  23: { icon: '↗️', text: '靠右保持',    fmt: '靠右保持{V}' },
  24: { icon: '↖️', text: '靠左保持',    fmt: '靠左保持{V}' },
  25: { icon: '🛣️', text: '走匝道',      fmt: '走匝道{V}' },
  26: { icon: '⬆️', text: '继续直行',    fmt: '继续沿{V}直行' },
  27: { icon: '↪️', text: '环岛右转',    fmt: '进入环岛，第{N}个出口驶出' },
  28: { icon: '↩️', text: '环岛左转',    fmt: '进入环岛，第{N}个出口驶出' },
  29: { icon: '⭕', text: '环岛',        fmt: '进入环岛，第{N}个出口驶出' },
  30: { icon: '➡️', text: '右转',        fmt: '右转进入{V}' },
  31: { icon: '⬅️', text: '左转',        fmt: '左转进入{V}' },
  32: { icon: '↺', text: '左急转弯',     fmt: '向左急转弯进入{V}' },
  33: { icon: '↻', text: '右急转弯',     fmt: '向右急转弯进入{V}' },
  34: { icon: '⬆️', text: '直行',        fmt: '继续沿{V}直行' },
  35: { icon: '🏁', text: '到达目的地',  fmt: '已到达目的地' },
  36: { icon: '🚦', text: '经过路口',    fmt: '经过{V}路口' },
  37: { icon: '🚦', text: '红绿灯',      fmt: '前方有红绿灯' },
  38: { icon: '⛴️', text: '乘渡轮',      fmt: '乘坐渡轮{V}' },
  39: { icon: '🚉', text: '换乘',        fmt: '在此换乘' },
  40: { icon: '🚶', text: '步行',        fmt: '步行沿{V}' },
  41: { icon: '🚲', text: '骑行',        fmt: '骑行沿{V}' },
  42: { icon: '🅿️', text: '停车',        fmt: '停车' },
  43: { icon: '⛽', text: '加油',        fmt: '加油' },
  44: { icon: '🍽️', text: '用餐',        fmt: '用餐' },
  45: { icon: '👣', text: '步行楼梯',    fmt: '走楼梯' },
  46: { icon: '🛗', text: '电梯',        fmt: '乘电梯' },
  47: { icon: '🔒', text: '通过闸机',    fmt: '通过闸机' },
  48: { icon: '🚏', text: '公交站',      fmt: '在{V}下车' },
  49: { icon: '🚉', text: '地铁站',      fmt: '在{V}下车' },
  50: { icon: '👤', text: '到站',        fmt: '在{V}下车' },
  51: { icon: '🚏', text: '转乘',        fmt: '转乘{V}' },
  52: { icon: '🏁', text: '到达',        fmt: '已到达目的地' },
  53: { icon: '🔙', text: '返回',        fmt: '返回{V}' },
  54: { icon: '🅿️', text: '取车',        fmt: '取车后出发' },
};

// 处理特殊动词
function maneuverToChinese(m) {
  const t = m.type;
  const preset = MANEUVER_ZH[t];
  if (!preset) {
    // 未识别类型，做个降级处理
    return m.instruction
      ? m.instruction
          .replace(/^Turn left onto /, '左转进入 ')
          .replace(/^Turn right onto /, '右转进入 ')
          .replace(/^Turn left\.$/, '左转')
          .replace(/^Turn right\.$/, '右转')
          .replace(/^Drive north\.$/, '向北行驶')
          .replace(/^Drive south\.$/, '向南行驶')
          .replace(/^Drive east\.$/, '向东行驶')
          .replace(/^Drive west\.$/, '向西行驶')
      : '继续前行';
  }

  // 构建街道名（Valhalla 3.x 用 street_names 数组，兼容旧版 street）
  let street = '';
  if (Array.isArray(m.street_names) && m.street_names.length) {
    street = m.street_names.join(' / ');
  } else if (Array.isArray(m.street) && m.street.length) {
    street = m.street.join(' / ');
  } else if (m.name) {
    street = m.name;
  }

  // 处理 ref（路号）
  if (!street && m.ref) street = m.ref;
  if (!street && m.exit_number) street = '出口 ' + m.exit_number;

  // 处理环岛出口序号
  const exitNum = m.roundabout_exit_count || m.exit_number;
  let txt = preset.fmt;
  txt = txt.replace(/\{V\}/g, street || '前方道路');
  txt = txt.replace(/\{N\}/g, exitNum || '');

  // 括号处理：如果没街道名，去掉"进入前方道路"
  if (!street) {
    txt = txt.replace(/进入前方道路/g, '').replace(/至前方道路/g, '').replace(/沿前方道路/g, '').replace(/保持前方道路/g, '');
    if (!txt || txt.trim() === preset.fmt) {
      txt = preset.text;
    }
  }

  // 清理多余空格和标点
  txt = txt.replace(/\s+/g, ' ').replace(/ 进入 /, ' 进入 ').trim();
  txt = txt.replace(/[，,]$/, '');

  return txt;
}

// 计算转向方向图标
function maneuverIcon(m) {
  const p = MANEUVER_ZH[m.type];
  return p ? p.icon : '➡️';
}

// 格式化距离
function fmtDist(meters) {
  if (meters == null) return '--';
  if (meters < 100) return `不到100米`;
  if (meters < 1000) return `${Math.round(meters / 10) * 10}米`;
  return `${(meters / 1000).toFixed(1)}公里`;
}

// 距离转语音播报
function distToSpeak(meters) {
  if (meters == null) return '';
  if (meters < 50) return '';
  if (meters < 1000) return `${Math.round(meters / 100) * 100}米后`;
  return `${(meters / 1000).toFixed(1)}公里后`;
}
