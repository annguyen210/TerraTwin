// v1.66.0 — Hỏi TerraTwin khi máy chủ tạm ngừng (lib/askMatch.ts): cùng kết quả định tuyến với services/ask.py trên cùng bảng chủ đề.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { localAskWith, localTopics } from "../lib/askMatch.ts";

const table = JSON.parse(readFileSync(new URL("../lib/askTopics.json", import.meta.url), "utf8"));
const back = readFileSync(new URL("../../backend/data/ask_topics.json", import.meta.url), "utf8");
assert.equal(readFileSync(new URL("../lib/askTopics.json", import.meta.url), "utf8"), back);   // một bảng, hai nơi dùng

const first = (q) => localAskWith(table, q, "vi")?.tools?.[0]?.code;
assert.equal(first("Làm sao biết đất có đang thế chấp hay bị kê biên không?"), "registry");
assert.equal(first("Đặt cọc 100 triệu thì cần ghi gì để không mất cọc?"), "deposit");
assert.equal(first("Giá đất ở đây 18 triệu/m² là đắt hay rẻ?"), "price");
const fl = localAskWith(table, "Đất này có bị ngập không?", "vi");
assert.ok(fl.needs_plot && fl.offline && fl.tools[0].code === "flood");
assert.ok(!localTopics(table, "Luật đất đai mới nhất có gì đổi?").includes("farm"));          // nguyên từ: luật ≠ lúa
assert.deepEqual(localAskWith(table, "Giá đất trung tâm huyện này bao nhiêu?", "vi").tools.map((t) => t.code), ["price"]);
assert.equal(localAskWith(table, "Thửa 20.9716, 106.2834 có ngập không?", "vi"), null);       // có toạ độ → cần máy chủ
assert.equal(localAskWith(table, "Cà phê xuất khẩu sang châu Âu cần giấy tờ gì?", "vi"), null); // EUDR → cần máy chủ
assert.equal(localAskWith(table, "xin chào", "vi"), null);
assert.equal(localAskWith(table, "How do I check a deposit (dat coc)?", "en").tools[0].title, table.topics.find((t) => t.code === "deposit").title[1]);
console.log("test-ask-local: ok");
