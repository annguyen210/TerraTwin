// Test CSV dùng chung (lib/csv.ts) — 13/12/2026: chặn công thức khi mở bằng Excel, thoát dấu nháy/xuống dòng.
import assert from "node:assert/strict";
import { csvCell } from "../lib/csv.ts";

assert.equal(csvCell("=HYPERLINK(1)"), "'=HYPERLINK(1)");
assert.equal(csvCell("-5"), "'-5");
assert.equal(csvCell("@x"), "'@x");
assert.equal(csvCell('Thửa "A", Huế'), '"Thửa ""A"", Huế"');
assert.equal(csvCell("dòng 1\ndòng 2"), '"dòng 1\ndòng 2"');
assert.equal(csvCell(null), "");
assert.equal(csvCell(10.3), "10.3");
console.log("OK — CSV: chặn công thức, thoát dấu nháy và xuống dòng.");
