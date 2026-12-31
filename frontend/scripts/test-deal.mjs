// v1.68.0 — Phòng giao dịch (lib/dealStore.ts): khoá nằm sau dấu # (không vào đường dẫn gửi máy chủ), đọc lại đúng khoá, mã băm tệp.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { dealLink, keyFromHash, sha256Hex } from "../lib/dealStore.ts";

const url = dealLink("https://terratwin-web.vercel.app/", "a1b2c3d4e5f60718", "Ab-_x9+/=");
const u = new URL(url);
assert.equal(u.pathname, "/giao-dich/a1b2c3d4e5f60718");          // khoá KHÔNG nằm trong đường dẫn / truy vấn gửi máy chủ
assert.equal(u.search, "");
assert.equal(keyFromHash(u.hash), "Ab-_x9+/=");
assert.equal(keyFromHash("#x=1&k=abc"), "abc");
assert.equal(keyFromHash(""), null);
assert.equal(keyFromHash("#k=%E0%A4%A"), null);                    // mã hoá hỏng → không vỡ trang
const buf = new TextEncoder().encode("anh so do").buffer;
assert.equal(await sha256Hex(buf), createHash("sha256").update("anh so do").digest("hex"));
console.log("test-deal: ok");
