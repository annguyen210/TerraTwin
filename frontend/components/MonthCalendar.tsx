"use client";

/**
 * LỊCH NƯỚC THEO THÁNG CỦA MỘT THỬA (12/12/2026) — lưới năm × 12 tháng từ chuỗi radar đã đọc (lib/monthGrid.ts). Ô đậm = tháng
 * có cảnh nằm trong một đợt nước; ô nhạt = có ảnh, không thấy nước; ô gạch = tháng không có ảnh nào (chưa quan sát). Hàng cuối:
 * mấy năm tháng đó có nước / mấy năm quan sát được — trả lời "tháng nào hay có nước".
 */
import { useMemo } from "react";
import { monthGrid } from "@/lib/monthGrid";
import type { WaterHistoryResult } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function MonthCalendar({ r }: { r: WaterHistoryResult }) {
  const { t } = useLang();
  const g = useMemo(() => monthGrid(r.series, r.events, r.failed_dates ?? []), [r]);
  if (!g.years.length) return null;                 // một năm cũng đủ dựng lưới (rà mã PR #83)
  const M = t("T1 T2 T3 T4 T5 T6 T7 T8 T9 T10 T11 T12", "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split(" ");
  const top = g.monthWetYears.map((k, m) => [m, k, g.monthSeenYears[m]] as const).filter(([, k]) => k > 0)
    .sort((a, b) => b[1] / Math.max(1, b[2]) - a[1] / Math.max(1, a[2])).slice(0, 3);
  return (
    <details className="mc-box">
      <summary><b>{t("Lịch nước theo tháng", "Water calendar by month")}</b>
        {top.length ? t(` — tháng hay có nước nhất: ${top.map(([m, k, n]) => `${M[m]} (${k}/${n} năm)`).join(", ")}`,
                        ` — wettest months: ${top.map(([m, k, n]) => `${M[m]} (${k}/${n} yrs)`).join(", ")}`)
                    : t(" — chưa tháng nào thấy nước", " — no month with water yet")}</summary>
      <div className="mcal" role="table" aria-label={t("Số cảnh radar có nước theo tháng và năm", "Radar scenes with water by month and year")}>
        <span role="columnheader"><span className="sr-only">{t("Năm", "Year")}</span></span>
        {M.map((m) => <span key={m} className="mcal-h" role="columnheader">{m}</span>)}
        {g.years.map((y) => (
          <div key={y} className="mcal-row" role="row">
            <span className="mcal-y" role="rowheader">{y}</span>
            {g.cells[y].map((c, m) => {
              const cls = c.scenes === 0 ? (c.failed ? "mcal-fail" : "mcal-none") : c.wet > 0 ? (c.wet >= 2 ? "mcal-wet2" : "mcal-wet1") : "mcal-dry";
              const lost = c.failed ? t(` (+${c.failed} ảnh đọc lỗi)`, ` (+${c.failed} failed)`) : "";
              const said = c.scenes === 0 ? (c.failed ? t(`chỉ có ${c.failed} ảnh đọc lỗi`, `only ${c.failed} failed image(s)`) : t("không có ảnh", "no image"))
                                          : t(`${c.wet}/${c.scenes} cảnh có nước`, `${c.wet}/${c.scenes} scenes wet`) + lost;
              return <span key={m} role="cell" className={`mcal-c ${cls}`} title={`${M[m]}/${y}: ${said}`}><span className="sr-only">{M[m]} {y}: {said}</span></span>;
            })}
          </div>
        ))}
        <div className="mcal-row mcal-sum" role="row">
          <span className="mcal-y" role="rowheader">{t("Số năm", "Years")}</span>
          {g.monthWetYears.map((k, m) => <span key={m} role="cell" className="mcal-n">{g.monthSeenYears[m] ? `${k}/${g.monthSeenYears[m]}` : "—"}</span>)}
        </div>
      </div>
      <p className="pd-legend">
        <span><i className="mcal-c mcal-wet2" aria-hidden="true" />{t("≥ 2 cảnh có nước", "≥ 2 wet scenes")}</span>
        <span><i className="mcal-c mcal-wet1" aria-hidden="true" />{t("1 cảnh có nước", "1 wet scene")}</span>
        <span><i className="mcal-c mcal-dry" aria-hidden="true" />{t("có ảnh, không thấy nước", "imaged, no water")}</span>
        <span><i className="mcal-c mcal-none" aria-hidden="true" />{t("không có ảnh", "no image")}</span>
        {(r.failed_dates?.length ?? 0) > 0 && <span><i className="mcal-c mcal-fail" aria-hidden="true" />{t("chỉ có ảnh đọc lỗi", "failed images only")}</span>}
      </p>
      <p className="doc-note">{t("Cùng các đợt nước ở trên, xếp theo tháng — không thêm phép đo. Ở ruộng lúa, tháng có nước có thể là lúc cho nước vào ruộng đầu vụ.",
                                 "The same water events as above, laid out by month — no extra measurement. On rice fields a wet month may be season-start irrigation.")}</p>
    </details>
  );
}
