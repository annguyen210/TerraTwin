// Test hàng đợi phiếu thực địa ngoại tuyến (lib/fieldOutbox.ts) — 11/12/2026.
import assert from "node:assert/strict";
import { accountOf, applyServer, conflicts, emptyOutbox, eventKey, record } from "../lib/fieldOutbox.ts";

const k = eventKey(10.3, 105.23, "2025-10-05");
assert.equal(k, "ev:10.30000,105.23000:2025-10-05");
let b = record(emptyOutbox(), "mayA1", k, "yes");
assert.deepEqual(b.queue, [{ key: k, value: "yes", lamport: 1, vclock: { mayA1: 1 } }]);
b = record(b, "mayA1", k, "no");                                     // sửa khi còn ngoại tuyến: thay bản chờ, đồng hồ tăng
assert.equal(b.queue.length, 1);
assert.deepEqual(b.queue[0], { key: k, value: "no", lamport: 2, vclock: { mayA1: 2 } });
const sent = [...b.queue];
b = record(b, "mayA1", k, "unsure");                                 // ghi thêm trong lúc lô đang gửi → phải ở lại hàng đợi
const resp = { lamport: 5, state: [{ key: k, value: "no", lamport: 2, device: "mayA1", vclock: { mayA1: 2, mayB2: 1 },
  conflict: { stored: { value: "yes", device: "mayB2" }, incoming: { value: "no", device: "mayA1" } } }] };
b = applyServer(b, sent, resp);
assert.equal(b.lamport, 5);
assert.equal(b.queue.length, 1);
assert.equal(b.queue[0].value, "unsure");
assert.equal(conflicts(b).length, 1);
b = record(applyServer(b, b.queue, { lamport: 5, state: resp.state }), "mayA1", k, "yes");
assert.deepEqual(b.queue[0].vclock, { mayA1: 3, mayB2: 1 });         // dựa trên bản máy chủ đã biết → nhân quả "sau"
assert.equal(b.queue[0].lamport, 6);
// tài khoản từ token (tách hàng đợi theo người dùng, rà mã PR #89)
const tok = ["x", Buffer.from(JSON.stringify({ sub: "42", exp: 1 })).toString("base64url"), "y"].join(".");
assert.equal(accountOf(tok), "42");
assert.equal(accountOf(null), null);
assert.equal(accountOf("khong-phai-jwt"), null);
console.log("OK — hàng đợi ngoại tuyến: Lamport, đồng hồ vector, giữ mục ghi trong lúc gửi, báo xung đột.");
