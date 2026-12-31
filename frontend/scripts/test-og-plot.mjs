// v1.67.0 — thẻ chia sẻ một thửa (lib/ogPlotData.ts): chỉ in số đo khi máy chủ có sẵn, radar mù thì nói rõ, không đoán.
import assert from "node:assert/strict";
import { parseCoord, plotCard } from "../lib/ogPlotData.ts";

assert.deepEqual(parseCoord("21.02860,105.85433"), { lat: 21.0286, lon: 105.85433 });
assert.deepEqual(parseCoord("21.02860%2C105.85433"), { lat: 21.0286, lon: 105.85433 });
assert.equal(parseCoord("48.85,2.35"), null);                                   // ngoài Việt Nam
assert.equal(parseCoord("abc"), null);

const H = "terratwin-web.vercel.app";
// chưa có trong bộ nhớ đệm / máy chủ ngừng → không số, không dải năm
for (const w of [null, { cached: false }, { cached: true, available: false }]) {
  const c = plotCard(20.97, 106.28, w, null, H, 2026);
  assert.equal(c.measured, false); assert.equal(c.years, null);
  assert.ok(!/\d+ đợt/.test(c.lines.map((l) => l.text).join(" ")));
  assert.equal(c.title, "Thửa 20.97000, 106.28000");
}
// có số đo: dải 10 năm, năm có đợt nước sáng, số đợt đúng
const w = { cached: true, available: true, n_events: 3, first: "2017-01-04", last: "2026-12-20", last_event: "2024-09-10",
  events: [{ start: "2020-10-12" }, { start: "2024-09-10" }, { start: "2024-09-22" }] };
const c = plotCard(20.97, 106.28, w, { available: true, label: "Tuệ Tĩnh, Hải Phòng" }, H, 2026);
assert.equal(c.title, "Tuệ Tĩnh, Hải Phòng");
assert.equal(c.years.length, 10); assert.equal(c.years[0].year, 2017); assert.equal(c.years.at(-1).year, 2026);
assert.deepEqual(c.years.filter((y) => y.wet).map((y) => y.year), [2020, 2024]);
assert.match(c.lines[0].text, /3 đợt từ năm 2017/); assert.match(c.lines[1].text, /10\/09\/2024/);
// không đợt nào → nói radar chưa thấy, kèm giới hạn chụp lại
const z = plotCard(20.97, 106.28, { ...w, n_events: 0, events: [], last_event: null }, null, H, 2026);
assert.match(z.lines[0].text, /chưa thấy nước/); assert.ok(z.years.every((y) => !y.wet));
// radar mù mà không thấy đợt nào → không vẽ dải năm, nói rõ không kết luận được
const b = plotCard(21.03, 105.85, { ...w, n_events: 0, events: [], last_event: null, blind: { kind: "urban", pct: 80 } }, null, H, 2026);
assert.equal(b.years, null); assert.match(b.lines[0].text, /KHÔNG có nghĩa là không ngập/);
// radar mù nhưng CÓ thấy đợt → vẫn báo đúng số đợt + lưu ý có thể sót (không được nói "0 đợt")
const bw = plotCard(21.03, 105.85, { ...w, blind: { kind: "canopy", pct: 60 } }, null, H, 2026);
assert.match(bw.lines[0].text, /3 đợt/); assert.ok(bw.years.length === 10); assert.match(bw.lines.at(-1).text, /có thể còn đợt bị sót/);
// mặt nước thường xuyên → không nói "chưa thấy nước", không dải năm
const ws = plotCard(10.03, 105.78, { ...w, n_events: 0, events: [], water_surface: true }, null, H, 2026);
assert.equal(ws.years, null); assert.ok(!/chưa thấy nước/.test(ws.lines[0].text)); assert.match(ws.lines[0].text, /mặt nước thường xuyên/);
// đợt kéo qua năm mới → sáng cả hai năm
const ny = plotCard(20.97, 106.28, { ...w, n_events: 1, events: [{ start: "2021-12-28", end: "2022-01-09" }], last_event: "2021-12-28" }, null, H, 2026);
assert.deepEqual(ny.years.filter((y) => y.wet).map((y) => y.year), [2021, 2022]);
assert.equal(parseCoord("21.0%ZZ,105.8"), null);                                // "%" lẻ không làm hỏng
console.log("test-og-plot: ok");
