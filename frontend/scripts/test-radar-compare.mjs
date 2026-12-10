// Test chọn cặp cảnh radar trước – sau cho một đợt nước (lib/radarCompare.ts) — 10/12/2026.
import assert from "node:assert/strict";
import { comparePair, dryBefore, wettest } from "../lib/radarCompare.ts";

const series = [
  ["2024-07-01", -9.0, -11.0],   // khô, quá xa? (73 ngày) — vẫn trong 120 ngày
  ["2024-08-20", -9.5, -11.5],   // khô, gần nhất đủ cách
  ["2024-09-08", -16.0, -19.0],  // p25 < −18 → không phải cảnh khô
  ["2024-09-10", -12.0, -14.0],  // khô nhưng chỉ cách 2 ngày → bỏ (có thể đã ngập sớm)
  ["2024-09-12", -19.5, -21.0],  // ngày bắt đầu đợt
  ["2024-09-18", -21.0, -23.0],  // ướt nhất
];
assert.equal(dryBefore(series, "2024-09-12"), "2024-08-20");
assert.equal(wettest(series, ["2024-09-12", "2024-09-18"]), "2024-09-18");
assert.deepEqual(comparePair(series, { start: "2024-09-12", dates: ["2024-09-12", "2024-09-18"] }),
  { before: "2024-08-20", after: "2024-09-18" });
// không có cảnh khô trong 120 ngày trước → không bịa cặp so sánh
assert.equal(comparePair([["2024-01-01", -9, -11], ["2024-09-12", -20, -22]], { start: "2024-09-12" }), null);
// đợt không có danh sách ngày → dùng ngày bắt đầu
assert.deepEqual(comparePair(series, { start: "2024-09-12" }), { before: "2024-08-20", after: "2024-09-12" });
// cảnh khô theo p50/p25 nhưng nằm TRONG một đợt nước đã ghi (ướt ở phân vị 10) → không được làm cảnh "trước"
assert.equal(dryBefore(series, "2024-09-12", [{ start: "2024-08-18", end: "2024-08-22" }]), "2024-07-01");
// cảnh "sau" = ngày quyết định mức phủ cao nhất của đợt khi có
assert.deepEqual(comparePair(series, { start: "2024-09-12", dates: ["2024-09-12", "2024-09-18"], flag_date: "2024-09-12" }),
  { before: "2024-08-20", after: "2024-09-12" });
console.log("OK — cặp radar trước–sau: cảnh khô gần nhất cách ≥ 5 ngày, cảnh ướt nhất của đợt; không có cảnh khô thì không so.");
