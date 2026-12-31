/** v1.66.0 — gắn bảng chủ đề dùng chung (askTopics.json) vào bộ khớp thuần lib/askMatch.ts. */
import table from "@/lib/askTopics.json";
import type { TerraAsk } from "@/lib/api";
import { localAskWith } from "@/lib/askMatch";

export function localAsk(text: string, lang: "vi" | "en"): TerraAsk | null {
  return localAskWith(table, text, lang);
}
