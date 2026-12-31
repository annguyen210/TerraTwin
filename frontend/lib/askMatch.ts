/**
 * HỎI TERRATWIN KHI MÁY CHỦ TẠM NGỪNG (v1.66.0) — cùng bảng chủ đề với máy chủ (askTopics.json = backend/data/ask_topics.json, bài kiểm
 * backend giữ hai bản giống hệt) và cùng cách khớp NGUYÊN TỪ như services/ask.py. Chỉ làm phần không cần số đo: đưa tới đúng công cụ.

 * Hàm thuần (nhận bảng làm tham số) để scripts/test-ask-local.mjs chạy được bằng node; lib/askLocalTable.ts gắn bảng JSON.
 * Câu có toạ độ / EUDR / bảng toạ độ sổ đỏ cần máy chủ (hoặc trang riêng) → trả null để nơi gọi báo lỗi như cũ, không đoán.
 */
import type { TerraAsk } from "./api";

type Lang = "vi" | "en";
export type AskTable = { topics: { code: string; keys: string[]; href: string; title: string[]; why: string[] }[];
  eudr: string[]; eudr_crop: string[]; eudr_market: string[] };

export function fold(s: string): string {
  return (s || "").toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
}

function words(s: string): string {
  return " " + fold(s).replace(/[^a-z0-9]+/g, " ") + " ";
}

const has = (f: string, keys: string[]) => keys.some((k) => f.includes(` ${k.trim()} `));

export function localTopics(table: AskTable, text: string): string[] {
  const f = words(text);
  return table.topics.filter((t) => has(f, t.keys)).map((t) => t.code);
}

export function localAskWith(table: AskTable, text: string, lang: Lang): TerraAsk | null {
  const f = words(text);
  if (/\d{1,2}\.\d{3,}\s*[,;\s]\s*\d{2,3}\.\d{3,}/.test(text)) return null;                     // có toạ độ → cần số đo của máy chủ
  if (has(f, table.eudr) || (has(f, table.eudr_crop) && has(f, table.eudr_market))) return null;  // EUDR → trợ lý có trích dẫn
  const i = lang === "en" ? 1 : 0;
  const tools = table.topics.filter((t) => has(f, t.keys)).slice(0, 3)
    .map((t) => ({ code: t.code, href: t.href, title: t.title[i], why: t.why[i] }));
  if (!tools.length) return null;
  const needsPlot = tools.some((t) => ["flood", "watch", "farm"].includes(t.code));
  return {
    kind: "tools", tools, needs_plot: needsPlot, offline: true,
    say: needsPlot
      ? (lang === "en" ? "This needs the EXACT plot to answer with measurements — or pick a tool below."
                       : "Câu này cần ĐÚNG thửa để trả lời bằng số đo — hoặc chọn công cụ dưới đây.")
      : (lang === "en" ? "TerraTwin handles this with the tool below:" : "Việc này TerraTwin làm bằng công cụ dưới đây:"),
  };
}
