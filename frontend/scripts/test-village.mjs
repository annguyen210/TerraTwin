// Test tách danh sách nhà cho "In phiếu cho cả thôn" (lib/village.ts) — 7/12/2026.
import assert from "node:assert/strict";
import { parseVillage, VILLAGE_MAX } from "../lib/village.ts";

// dấu phẩy, chấm phẩy, tab, khoảng trắng; tên có dấu phẩy bên trong; dòng tiêu đề bị bỏ qua
const r = parseVillage([
  "tên, vĩ độ, kinh độ",
  "Nhà ông Lò Văn A, 22.360112, 103.590221",
  "Nhà bà Mai; 22.3611;103.5915",
  "Nhà C\t22.3620\t103.5930",
  "Nhà Giàng A Pó, bản Sì Thâu 22.3633 103.5944",
  "22.3640, 103.5950",
].join("\n"));
assert.deepEqual(r.bad, []);
assert.deepEqual(r.rows.map((x) => x.name), ["Nhà ông Lò Văn A", "Nhà bà Mai", "Nhà C", "Nhà Giàng A Pó, bản Sì Thâu", "Nhà 5"]);
assert.deepEqual([r.rows[0].lat, r.rows[0].lon], [22.360112, 103.590221]);

// dấu phẩy thập phân kiểu Việt, thiếu số, toạ độ ngoài khoảng → báo dòng sai, KHÔNG đoán
const s = parseVillage("Nhà D, 22,36, 103,59\nNhà E\nNhà F, 95.1, 103.5");
assert.equal(s.rows.length, 0);
assert.equal(s.bad.length, 3);

// trần số nhà một lượt
const many = Array.from({ length: VILLAGE_MAX + 5 }, (_, i) => `Nhà ${i}, 22.${1000 + i}, 103.5`).join("\n");
const m = parseVillage(many);
assert.equal(m.rows.length, VILLAGE_MAX);
assert.equal(m.bad.length, 5);
console.log("test-village: đạt");
