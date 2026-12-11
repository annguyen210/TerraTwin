// Test lịch ngập theo tháng (lib/monthGrid.ts) — 10/12/2026.
import assert from "node:assert/strict";
import { monthGrid } from "../lib/monthGrid.ts";

const series = [
  ["2020-09-05", -9, -11], ["2020-09-17", -19, -21], ["2020-10-10", -20, -22], ["2020-10-22", -9, -11],
  ["2021-10-05", -9, -11], ["2021-10-17", -18.5, -20],
];
const events = [{ start: "2020-09-17", dates: ["2020-09-17", "2020-10-10"] }, { start: "2021-10-17" }];
const g = monthGrid(series, events);
assert.deepEqual(g.years, [2020, 2021]);
assert.deepEqual(g.cells[2020][8], { scenes: 2, wet: 1, failed: 0 });         // tháng 9/2020: 2 cảnh, 1 cảnh trong đợt nước
assert.deepEqual(g.cells[2020][9], { scenes: 2, wet: 1, failed: 0 });
assert.deepEqual(g.cells[2021][9], { scenes: 2, wet: 1, failed: 0 });         // đợt không có danh sách ngày → dùng ngày bắt đầu
assert.deepEqual(g.cells[2021][0], { scenes: 0, wet: 0, failed: 0 });         // tháng không có cảnh = chưa quan sát
assert.equal(g.monthWetYears[9], 2);                                // tháng 10: 2/2 năm có nước
assert.equal(g.monthSeenYears[9], 2);
assert.equal(g.monthWetYears[8], 1);
assert.equal(g.monthSeenYears[0], 0);
// ảnh đọc lỗi: tháng chỉ có ảnh lỗi khác tháng không có ảnh; một năm cũng dựng được lưới
const f = monthGrid([["2022-05-03", -9, -11]], [], ["2022-06-10", "2022-05-15"]);
assert.deepEqual(f.years, [2022]);
assert.deepEqual(f.cells[2022][5], { scenes: 0, wet: 0, failed: 1 });
assert.deepEqual(f.cells[2022][4], { scenes: 1, wet: 0, failed: 1 });
assert.equal(f.monthSeenYears[5], 0);                               // ảnh lỗi không tính là đã quan sát
console.log("OK — lịch ngập theo tháng: đếm cảnh trong đợt nước, tháng không có cảnh là chưa quan sát.");
