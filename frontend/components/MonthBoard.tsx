"use client";

/**
 * LỊCH NƯỚC THEO THÁNG CỦA CẢ DANH MỤC (13/12/2026, trong /danh-muc) — mỗi thửa một hàng, 12 cột tháng: số năm tháng đó radar
 * thấy nước / số năm có ảnh. Hàng tổng: tỉ lệ thửa-năm có nước → "tháng nào cả danh mục hay có nước" (lịch kiểm tra hiện trường,
 * lịch giải ngân). Backend services/month_board.py — chỉ đọc lịch sử nước đã có. Ô gạch: tháng không có ảnh (không phải khô).
 */
import { useState } from "react";
import { CalendarDays, Download } from "lucide-react";
import { getMonthBoard, type MonthBoard as Board } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { useLang } from "@/lib/i18n";

const STATE: Record<string, [string, string]> = {
  unread: ["chưa đọc radar — mở thửa để đọc", "radar not read — open the plot"],
  unavailable: ["radar không dựng được lịch sử", "radar could not build a history"],
  no_landcover: ["chưa có lớp phủ đất — bấm Làm mới để đọc tiếp", "land cover not loaded yet — press Refresh"],
  urban: ["khu đô thị — radar không nhìn thấy ngập giữa nhà cửa", "urban — radar cannot see flooding between buildings"],
  canopy: ["dưới tán cây dày — radar không nhìn thấy nước bên dưới", "dense canopy — radar cannot see water below"],
  water: ["mặt nước thường xuyên — luôn tối trên radar", "permanent water — always dark on radar"],
};

// Màu ô theo tỉ lệ năm có nước (cùng thang xanh với lịch tháng của từng thửa)
const shade = (wet: number, seen: number) =>
  !seen ? "mb-none" : !wet ? "mb-0" : wet / seen >= 0.5 ? "mb-3" : wet / seen >= 0.25 ? "mb-2" : "mb-1";

export default function MonthBoard() {
  const { t, lang } = useLang();
  const [b, setB] = useState<Board | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const M = t("T1 T2 T3 T4 T5 T6 T7 T8 T9 T10 T11 T12", "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split(" ");
  const st = (k: string) => { const v = STATE[k] ?? [k, k]; return lang === "en" ? v[1] : v[0]; };

  async function load() {
    setBusy(true); setErr(null);
    try { setB(await getMonthBoard()); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  function exportCsv() {
    if (!b) return;
    // Hai cột số mỗi tháng — ô "1/2" bị Excel tự đổi thành ngày (rà mã PR #84)
    const head = ["ten", "lat", "lon", "trang_thai", ...Array.from({ length: 12 }, (_, m) => [`t${m + 1}_nam_co_nuoc`, `t${m + 1}_nam_co_anh`]).flat()];
    const rows: unknown[][] = b.rows.map((r) => [r.name, r.lat, r.lon, r.state,
      ...(r.months ?? Array(12).fill(null)).flatMap((c) => (c ? [c.wet, c.seen] : ["", ""]))]);
    rows.push(["CA DANH MUC (thua-nam)", "", "", "", ...b.months.flatMap((x) => [x.plot_years_wet, x.plot_years_seen])]);
    downloadCsv("terratwin-lich-nuoc-theo-thang-danh-muc.csv", head, rows);
  }

  return (
    <section className="rb-box">
      <div className="pd-tablehead">
        <h2><CalendarDays size={20} aria-hidden="true" className="ui-ic" /> {t("Lịch nước theo tháng của cả danh mục", "Water calendar by month — whole portfolio")}</h2>
        <span className="pd-actions">
          <button className="bat-btn ghost" onClick={load} disabled={busy}>{busy ? t("Đang dựng…", "Building…") : b ? t("Làm mới", "Refresh") : t("Xem lịch theo tháng", "Show monthly calendar")}</button>
          {b && <button className="bat-btn ghost" onClick={exportCsv}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Xuất CSV", "Export CSV")}</button>}
        </span>
      </div>
      {err && <p className="bat-err">{err}</p>}
      {b && (
        <>
          <p className="ws-hint">
            {b.evaluated === 0
              ? t("Chưa thửa nào có lịch sử radar đọc được để dựng lịch — chưa nói được tháng nào có nước.", "No plot has a readable radar history yet — no month can be called wet or dry.")
              : b.peak_months.length
              ? t(`Tháng cả danh mục hay có nước nhất: ${b.peak_months.map((m) => `T${m} (${b.months[m - 1].share_pct}% thửa-năm)`).join(", ")}.`,
                  `Wettest months across the portfolio: ${b.peak_months.map((m) => `${M[m - 1]} (${b.months[m - 1].share_pct}% plot-years)`).join(", ")}.`)
              : t("Radar chưa thấy nước ở thửa nào trong các tháng có ảnh.", "Radar has not seen water on any plot in the imaged months.")}
            {" "}{t(`${b.evaluated}/${b.n_plots} thửa có lịch.`, `${b.evaluated}/${b.n_plots} plots with a calendar.`)}
            {b.truncated && t(` Chỉ xét ${b.max_plots} thửa đầu.`, ` First ${b.max_plots} plots only.`)}</p>
          <div className="pd-tablewrap">
            <table className="mc-table mb-table">
              <thead><tr><th scope="col">{t("Thửa", "Plot")}</th>{M.map((m) => <th key={m} scope="col">{m}</th>)}</tr></thead>
              <tbody>
                {b.rows.map((r) => (
                  <tr key={r.id}>
                    <th scope="row"><a href={`/plot/${r.lat.toFixed(5)},${r.lon.toFixed(5)}`}>{r.name}</a>
                      {r.state === "ok" && <small>{t(`${r.n_events} đợt · ${r.n_years} năm ảnh`, `${r.n_events} events · ${r.n_years} yrs`)}</small>}</th>
                    {r.state === "ok" && r.months
                      ? r.months.map((c, m) => (
                          <td key={m} className={`mb-cell ${shade(c.wet, c.seen)}`}
                              title={c.seen ? t(`${M[m]}: ${c.wet}/${c.seen} năm có nước`, `${M[m]}: water in ${c.wet}/${c.seen} yrs`) : t(`${M[m]}: không có ảnh`, `${M[m]}: no image`)}>
                            {c.seen ? `${c.wet}/${c.seen}` : <span className="sr-only">{t("không có ảnh", "no image")}</span>}</td>))
                      : <td colSpan={12} className="rb-state">{st(r.state)}</td>}
                  </tr>))}
                <tr className="mb-total">
                  <th scope="row">{t("Cả danh mục (% thửa-năm có nước)", "Portfolio (% plot-years wet)")}</th>
                  {b.months.map((x) => <td key={x.month} className={`mb-cell ${x.share_pct == null ? "mb-none" : shade(x.plot_years_wet, x.plot_years_seen)}`}>{x.share_pct == null ? "—" : `${Math.round(x.share_pct)}%`}</td>)}
                </tr>
              </tbody>
            </table>
          </div>
          <p className="pd-legend">
            <span><i className="mb-sw mb-3" aria-hidden="true" />{t("≥ 1/2 số năm", "≥ half the years")}</span>
            <span><i className="mb-sw mb-2" aria-hidden="true" />{t("1/4 – 1/2", "1/4 – 1/2")}</span>
            <span><i className="mb-sw mb-1" aria-hidden="true" />{t("dưới 1/4", "under 1/4")}</span>
            <span><i className="mb-sw mb-0" aria-hidden="true" />{t("có ảnh, không thấy nước", "imaged, no water")}</span>
            <span><i className="mb-sw mb-none" aria-hidden="true" />{t("không có ảnh", "no image")}</span>
          </p>
          <p className="doc-note">{b.note}</p>
        </>
      )}
    </section>
  );
}
