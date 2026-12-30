// v1.63.0 — toạ độ sổ đỏ VN-2000 → WGS-84 (lib/vn2000.ts) khớp PROJ/EPSG (EPSG:6960 = QĐ 05/2007) trên bộ điểm đối chiếu đã commit.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { areaM2, distM, edgesM, inside, locateBy, MERIDIAN, meridianByGps, parsePoints, provinceInText, toWgs84 } from "../lib/vn2000.ts";

const ref = JSON.parse(readFileSync(new URL("../../backend/tests/data_vn2000_ref.json", import.meta.url), "utf8"));
let worst = 0;
for (const p of ref.points) {
  const [la, lo] = toWgs84(p.X, p.Y, p.lon0);
  worst = Math.max(worst, distM(p.lat, p.lon, la, lo));
}
assert.ok(worst < 0.01, `lệch PROJ ${worst} m`);                                   // dưới 1 cm ở cả 17 kinh tuyến trục

for (const pl of ref.plots) {
  const pts = pl.corners_XY.map(([x, y]) => [x, y]);
  const r = locateBy(pts, MERIDIAN[pl.province]);
  assert.ok(distM(pl.lat, pl.lon, r.ring[0][0], r.ring[0][1]) < 0.05, pl.province);
  const want = 0.0002 * 111320 * 0.00025 * 111320 * Math.cos(pl.lat * Math.PI / 180);   // thửa mẫu dựng 0,0002° × 0,00025°
  assert.ok(Math.abs(areaM2(pts) - want) / want < 0.01, `${pl.province} diện tích ${areaM2(pts)} vs ${want}`);
  assert.equal(meridianByGps(pts, pl.lat + 0.001, pl.lon), MERIDIAN[pl.province]);   // đứng gần thửa → đúng kinh tuyến
  assert.equal(inside(r.lat, r.lon, r.ring), true);
}
assert.equal(meridianByGps(ref.plots[0].corners_XY, 15, 108), null);                 // GPS ở xa → không đoán

assert.deepEqual(parsePoints("1  2345678.90  567890.12\n2 2.345.700,10 567.910,55\n3; 2345690,5; 567930,0\n4 2345678.90 567890.12"),
  [[2345678.9, 567890.12], [2345700.1, 567910.55], [2345690.5, 567930]]);
assert.equal(provinceInText("xã Hiệp An, huyện Đức Trọng, tỉnh Lâm Đồng"), "Lâm Đồng");
assert.equal(provinceInText("thửa ở tỉnh Lâm Đồng, chủ ở TP Hồ Chí Minh"), null);  // hai tỉnh → không đoán
assert.deepEqual(edgesM([[0, 0], [0, 20], [30, 20], [30, 0]]).map(Math.round), [20, 30, 20, 30]);
console.log("test-vn2000: OK — lệch PROJ lớn nhất", (worst * 100).toFixed(4), "cm");

// rà mã PR #161: dòng đọc sót được báo; số kiểu Việt; khoảng cách tới cạnh
import { distToRingM, num, parseTable } from "../lib/vn2000.ts";
const pt = parseTable("1 2345678.90 567890.12\n2 2345700.10\n3 2345690.5 567930.0\n4 2345660.0 567910.0");
assert.deepEqual(pt.skipped, [2]); assert.equal(pt.points.length, 3);
assert.equal(num("1.200,5"), 1200.5); assert.equal(num("1,200.5"), 1200.5); assert.equal(num("605"), 605);
const sq = [[10, 106], [10, 106.001], [10.001, 106.001], [10.001, 106]];
assert.ok(Math.abs(distToRingM(10.0005, 106.0005, sq) - 54.7) < 2);            // giữa ô ~110 m: cách cạnh ~55 m
assert.ok(Math.abs(distToRingM(10.0005, 106.002, sq) - 109.5) < 3);           // ngoài, cách cạnh đông ~110 m
console.log("test-vn2000: rà mã PR #161 OK");
