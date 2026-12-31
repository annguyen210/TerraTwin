"use client";

/**
 * HỎI TERRATWIN — thẻ trả lời dưới ô tìm trang đầu (v1.65.0). Có thửa → câu trả lời bằng số đo + mở hồ sơ thửa; EUDR → trả lời có
 * trích dẫn văn bản; chủ đề khác → đúng công cụ đã đo được kèm một câu vì sao. Máy chủ định tuyến tất định (services/ask.py).
 */
import Link from "next/link";
import { Sparkles } from "lucide-react";
import type { TerraAsk } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function AskAnswer({ r, busy, err }: { r: TerraAsk | null; busy: boolean; err: string | null }) {
  const { t } = useLang();
  if (!busy && !r && !err) return null;
  return (
    <section className="aa-box" aria-live="polite" aria-label={t("Trả lời của TerraTwin", "TerraTwin's answer")}>
      <p className="aa-head"><Sparkles size={16} aria-hidden="true" /> {t("TerraTwin trả lời", "TerraTwin answers")}</p>
      {busy && <p className="ws-hint">{t("Đang đọc câu hỏi, tìm đúng số đo…", "Reading the question, finding the right measurements…")}</p>}
      {err && <p className="bat-err">{err}</p>}
      {r && (
        <>
          {r.answer && <p className="aa-text">{r.answer}</p>}
          {r.say && <p className="aa-say">{r.say}</p>}
          {r.kind === "tools" && r.needs_plot && (
            <p className="aa-say"><b>{t("Câu hỏi được giữ lại:", "Question kept:")}</b> {t("gõ toạ độ hoặc dán link bản đồ của thửa vào ô trên là có câu trả lời.",
              "type the plot's coordinates or paste its maps link above to get the answer.")}</p>
          )}
          {r.kind === "eudr_answer" && (r.citations?.length ?? 0) > 0 && (
            <p className="eu-src">{t(`Dựa trên ${r.citations!.length} đoạn văn bản có nguồn trong kho EUDR của TerraTwin.`, `Based on ${r.citations!.length} sourced passages in TerraTwin's EUDR library.`)}</p>
          )}
          {r.kind === "plot_answer" && r.llm && (
            <p className="eu-src">{t("Câu chữ do mô hình ngôn ngữ viết TỪ số đo của thửa; con số được rào chắn kiểm, số nào không có trong dữ liệu bị gỡ.",
                                     "Wording by a language model FROM the plot's measurements; figures are checked by a guard that removes any number not in the data.")}</p>
          )}
          <div className="aa-tools">
            {r.kind === "plot_answer" && r.lat != null && r.lon != null && (
              <Link className="bat-btn" href={`/plot/${r.lat.toFixed(5)},${r.lon.toFixed(5)}`}>{t("Mở hồ sơ đúng thửa này", "Open this exact plot's record")}</Link>
            )}
            {r.kind === "so_do_coords" && r.next && <Link className="bat-btn" href={r.next}>{t("Xem thửa này thật sự nằm ở đâu", "See where this plot really is")}</Link>}
            {(r.tools ?? []).map((x) => (
              <Link key={x.code} className="aa-tool" href={x.href}><b>{x.title}</b><small>{x.why}</small></Link>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
