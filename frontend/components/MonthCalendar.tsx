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
  // Mưa trung bình từng tháng (ERA5) mà mùa lũ của điểm được tính ra — đặt ngay dưới lưới nước (13/12/2026). Chỉ có khi lớp mùa
  // lũ đã tính cho điểm (có đợt nước + cổng mùa lũ đạt); không có thì không vẽ, không gọi thêm.
  const rain = r.flood_season?.monthly_mm?.length === 12 ? r.flood_season.monthly_mm
             : r.rain_monthly?.monthly_mm?.length === 12 ? r.rain_monthly.monthly_mm : null;      // thửa khô: mưa đã lưu (rà mã PR #84)
  const rainWindow = r.flood_season?.window ?? r.rain_monthly?.window ?? "";
  const rainMax = Math.max(1, ...(rain ?? [0]));
  const season = new Set(r.flood_season?.months ?? []);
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
        {rain && (
          <div className="mcal-row mcal-rainrow" role="row">
            <span className="mcal-y" role="rowheader">{t("Mưa TB", "Rain")}</span>
            {rain.map((mm, m) => (
              <span key={m} role="cell" className={`mcal-rain${season.has(m + 1) ? " in" : ""}`} title={t(`${M[m]}: mưa trung bình ${Math.round(mm)} mm`, `${M[m]}: mean rainfall ${Math.round(mm)} mm`)}>
                <i style={{ height: `${Math.max(4, (100 * mm) / rainMax)}%` }} aria-hidden="true" />
                <span className="sr-only">{M[m]}: {Math.round(mm)} mm</span>
              </span>))}
          </div>
        )}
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
      {rain && <p className="doc-note">{t(`Hàng "Mưa TB": lượng mưa trung bình từng tháng ${rainWindow} — tái phân tích ERA5 / ERA5-Land qua Open-Meteo (chế độ best match)${season.size ? "; cột đậm là mùa lũ của điểm" : ""}. Đặt cạnh lịch nước để so tháng mưa lớn với tháng radar thấy nước.`,
                                          `"Rain" row: mean monthly rainfall ${rainWindow} — ERA5 / ERA5-Land reanalysis via Open-Meteo (best match)${season.size ? "; dark bars are the point's flood season" : ""}. Set beside the water calendar to compare rainy months with months radar saw water.`)}</p>}
      <p className="doc-note">{t("Cùng các đợt nước ở trên, xếp theo tháng — không thêm phép đo. Ở ruộng lúa, tháng có nước có thể là lúc cho nước vào ruộng đầu vụ.",
                                 "The same water events as above, laid out by month — no extra measurement. On rice fields a wet month may be season-start irrigation.")}</p>
    </details>
  );
}
