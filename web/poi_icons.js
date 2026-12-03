// POI 图标映射：class → sprite 图标 id
// 与 wsl_gen_sprite.py 的 ICON_MAP 保持一致
const POI_ICON = [
  'match', ['get', 'class'],
  // 交通
  'parking', 'poi-parking',
  'bus', 'poi-bus',
  'railway', 'poi-railway',
  'entrance', 'poi-entrance',
  'gate', 'poi-gate',
  'lift_gate', 'poi-lift_gate',
  'bollard', 'poi-bollard',
  'fuel', 'poi-fuel',
  'ferry_terminal', 'poi-ferry_terminal',
  'toll_booth', 'poi-toll_booth',
  'aeroway', 'poi-aeroway',
  'airport', 'poi-airport',
  'border_control', 'poi-border_control',
  'harbor', 'poi-harbor',
  'bicycle', 'poi-bicycle',
  'taxi', 'poi-taxi',
  // 餐饮
  'restaurant', 'poi-restaurant',
  'fast_food', 'poi-fast_food',
  'cafe', 'poi-cafe',
  'bar', 'poi-bar',
  'beer', 'poi-beer',
  'bakery', 'poi-bakery',
  'ice_cream', 'poi-ice_cream',
  'drinking_water', 'poi-drinking_water',
  // 购物
  'shop', 'poi-shop',
  'grocery', 'poi-grocery',
  'clothing_store', 'poi-clothing_store',
  'convenience', 'poi-convenience',
  'department_store', 'poi-department_store',
  'marketplace', 'poi-marketplace',
  // 医疗
  'hospital', 'poi-hospital',
  'clinic', 'poi-clinic',
  'pharmacy', 'poi-pharmacy',
  'doctors', 'poi-doctors',
  'dentist', 'poi-dentist',
  'veterinary', 'poi-veterinary',
  // 教育
  'school', 'poi-school',
  'college', 'poi-college',
  'library', 'poi-library',
  'kindergarten', 'poi-kindergarten',
  // 自然
  'park', 'poi-park',
  'garden', 'poi-garden',
  'playground', 'poi-playground',
  'attraction', 'poi-attraction',
  'viewpoint', 'poi-viewpoint',
  'pitch', 'poi-pitch',
  'swimming_pool', 'poi-swimming_pool',
  'running', 'poi-running',
  'fitness_centre', 'poi-fitness_centre',
  'golf', 'poi-golf',
  'sports_centre', 'poi-sports_centre',
  // 文化
  'museum', 'poi-museum',
  'art_gallery', 'poi-art_gallery',
  'cinema', 'poi-cinema',
  'theatre', 'poi-theatre',
  'place_of_worship', 'poi-place_of_worship',
  'cemetery', 'poi-cemetery',
  'monument', 'poi-monument',
  'castle', 'poi-castle',
  'historic', 'poi-historic',
  // 服务
  'bank', 'poi-bank',
  'atm', 'poi-atm',
  'post', 'poi-post',
  'police', 'poi-police',
  'fire_station', 'poi-fire_station',
  'town_hall', 'poi-town_hall',
  'office', 'poi-office',
  'information', 'poi-information',
  'toilets', 'poi-toilets',
  'shelter', 'poi-shelter',
  'lodging', 'poi-lodging',
  'car', 'poi-car',
  'laundry', 'poi-laundry',
  // 补充类型
  'hairdresser', 'poi-hairdresser',
  'stadium', 'poi-stadium',
  'music', 'poi-music',
  // 兜底
  'poi-marker'
];

// 无名 POI 也值得显示的类型（厕所/停车/观景点等本来就没名字）
const UNNAMED_OK = [
  'parking', 'toilets', 'entrance', 'gate', 'lift_gate', 'bollard',
  'pitch', 'swimming_pool', 'playground', 'viewpoint', 'drinking_water',
  'shelter', 'cemetery', 'running', 'garden', 'attraction', 'information'
];
