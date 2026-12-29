// v1.62.0 — máy chủ bị ĐÌNH CHỈ khác máy chủ đang NGỦ (lib/serverState.ts, lib/retry.ts). Chạy Node 22, không gọi mạng.
import assert from "node:assert/strict";
import { classify } from "../lib/serverState.ts";
import { getRetry, markSuspended, NetworkError, offlineMessage } from "../lib/retry.ts";

const SUSP = '<!DOCTYPE html><html><head><title>Service Suspended</title></head><body>This service has been suspended.</body></html>';
assert.equal(classify(200, null, "{}"), "up");
assert.equal(classify(503, "suspend", SUSP), "suspended");                  // đúng phản hồi Render đo 29/12/2026
assert.equal(classify(503, null, SUSP), "suspended");                       // mất header vẫn nhận ra từ trang
assert.equal(classify(503, null, '{"detail":"model off"}'), "waking");       // 503 JSON của chính máy chủ — không phải đình chỉ
assert.equal(classify(502, null, ""), "waking");
assert.equal(classify(null, null, ""), "waking");                           // quá giờ chờ = có thể đang thức

// đang ngủ: lời báo vẫn là "thử lại"; bị đình chỉ: nói thật + chỉ chỗ vẫn dùng được, và KHÔNG bắt chờ
assert.match(offlineMessage("vi"), /Thử lại sau ít giây/);
markSuspended(true);
assert.match(offlineMessage("vi"), /tạm ngưng/);
assert.match(offlineMessage("vi"), /\/so-do/);
assert.doesNotMatch(offlineMessage("vi"), /ít giây/);
const waits = [];
let calls = 0;
await assert.rejects(
  getRetry("u", undefined, { fetchFn: async () => { calls++; return new Response("<html>", { status: 503, headers: { "content-type": "text/html" } }); },
                             sleep: async (ms) => { waits.push(ms); } }),
  (e) => e instanceof NetworkError && /tạm ngưng/.test(e.message));
assert.equal(calls, 1); assert.deepEqual(waits, []);                         // một lần gọi, không chờ 75 giây
markSuspended(false);
assert.match(offlineMessage("vi"), /Thử lại sau ít giây/);
console.log("test-server-state: OK");
