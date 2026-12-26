"use client";

/**
 * Phần "Lời rao đối chiếu với số đo" của BÁO CÁO MUA ĐẤT (/bao-cao?lat&lon&mua=1, 23/12/2026) — in kèm báo cáo thẩm định thửa
 * để người mua cầm đi xem đất, hỏi người bán ngay tại chỗ. Mọi dòng lấy NGUYÊN từ kết quả kiểm tin trên màn hình (lib/buyReport).
 */
import type { BuyReport } from "@/lib/buyReport";
import { useLang } from "@/lib/i18n";
import { vnStamp } from "@/lib/vnTime";

const VERDICT: Record<string, [string, string, string]> = {
  consistent: ["Khớp số đo", "Consistent", "ok"],
  contradicted: ["Mâu thuẫn với số đo", "Contradicted", "bad"],
  insufficient: ["Không đủ dữ liệu", "Not enough data", "unk"],
};

export default function BuyReportSection({ b }: { b: BuyReport }) {
  const { t, lang } = useLang();
  const r = b.r;
  const at = vnStamp(b.at, lang === "en");
  return (
    <section className="br-sec">
      <h2>{t("A · Lời rao của người bán, đối chiếu với số đo", "A · The seller's claims, checked against measurements")}</h2>
      {r.card && (
        <div className={`br-card br-card-${r.card.signal}`}>
          <p className="br-card-t"><b>{r.card.title}</b> — {r.card.subtitle}</p>
          {r.card.flags.length > 0 && (
            <ul>{r.card.flags.map((f, i) => (
              <li key={i}><b>[{f.level === "red" ? t("ĐỎ", "RED") : f.level === "amber" ? t("VÀNG", "AMBER") : t("ỔN", "OK")}] {f.area_label}:</b> {f.title}</li>))}</ul>
          )}
          {r.card.negotiate && <p>{r.card.negotiate.message}</p>}
        </div>
      )}
      {r.headline?.text && <p className={`br-head br-${r.headline.level}`}>{r.headline.text}</p>}
      <blockquote className="br-quote">{b.text}</blockquote>
      <p className="doc-note">{t(`Kiểm lúc ${at}. Phần A in nguyên kết quả kiểm tin trên màn hình; mã vân tay ở cuối báo cáo chỉ phủ phần số đo của thửa (mục 1–4).`,
                                 `Checked ${at}. Part A reprints the on-screen listing check; the fingerprint at the end covers only the plot measurements (sections 1–4).`)}</p>

      {r.claims.length > 0 && (
        <table className="bat-table rp-table">
          <thead><tr><th>{t("Câu trong tin", "Claim")}</th><th>{t("Kết luận", "Verdict")}</th><th>{t("Bằng chứng", "Evidence")}</th></tr></thead>
          <tbody>{r.claims.map((c, i) => {
            const v = VERDICT[c.verdict] ?? [c.verdict, c.verdict, "unk"];
            return (
              <tr key={i}><td>“{c.sentence}”</td><td><b className={`br-v br-v-${v[2]}`}>{t(v[0], v[1])}</b></td>
                <td>{c.evidence}{c.source && <small> · {c.source}</small>}</td></tr>);
          })}</tbody>
        </table>
      )}

      {r.price?.available && (
        <>
          <h3>{t("Giá so với khu vực", "Price vs the area")}</h3>
          <p>{r.price.message}{r.price.advice ? ` ${r.price.advice}` : ""}</p>
          {r.price.source && <p className="doc-note">{r.price.place ? `${r.price.place} · ` : ""}{r.price.n ? t(`${r.price.n} tin cùng cỡ`, `${r.price.n} same-size listings`) : ""}{r.price.period ? ` · ${r.price.period}` : ""} · {r.price.source}</p>}
        </>
      )}

      {(r.paper?.items.length ?? 0) > 0 && (
        <>
          <h3>{t("Rủi ro giấy tờ trong chữ tin", "Paperwork risks in the wording")}</h3>
          <ul className="br-list">{r.paper!.items.map((p) => <li key={p.id}><b>{p.label}</b> — {p.check}</li>)}</ul>
        </>
      )}

      {(r.questions?.questions.length ?? 0) > 0 && (
        <>
          <h3>{t("Câu cần hỏi người bán khi xem đất", "Questions to ask the seller on site")}</h3>
          <ol className="br-list br-ask">{r.questions!.questions.map((q, i) => <li key={i}>{q.q} <span className="br-box" aria-hidden="true">☐</span></li>)}</ol>
        </>
      )}

      {(r.buy_steps?.steps.length ?? 0) > 0 && (
        <>
          <h3>{t("Các bước mua an toàn cho tin này", "Safe buying steps for this listing")}</h3>
          <ol className="br-list">{r.buy_steps!.steps.map((s) => <li key={s.id}>{s.text}{s.added && <small> · {t("thêm vì dấu hiệu trong tin", "added for this listing")}</small>}</li>)}</ol>
        </>
      )}
    </section>
  );
}
