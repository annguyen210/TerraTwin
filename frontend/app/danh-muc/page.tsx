"use client";

/**
 * BẢNG ĐIỀU KHIỂN DANH MỤC — /danh-muc (9/12/2026) cho ngân hàng, bảo hiểm, hợp tác xã: mọi thửa đã lưu trên một màn —
 * bản đồ vệ tinh tô theo mức cảnh báo, chỉ số chính, phân bố mức/hạng, năm nào NHIỀU thửa cùng có nước radar (rủi ro tương
 * quan), cụm thửa gần nhau (DBSCAN), bảng thửa xuất CSV. Mở TỨC THÌ từ dữ liệu đã có (backend services/portfolio_dashboard.py);
 * mức cảnh báo cập nhật theo lượt rà soát nền (không có nút "quét lại" — quét xem không ghi vào thửa, rà mã PR #80).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Download, LayoutGrid, Printer } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { getPlotsDashboard, getToken, type PlotsDashboard } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type { MapPlot } from "@/components/PortfolioMap";
import RiceBoard from "@/components/RiceBoard";
import MonthBoard from "@/components/MonthBoard";
import RiskNetwork from "@/components/RiskNetwork";

const PortfolioMap = dynamic(() => import("@/components/PortfolioMap"), { ssr: false });

const LV: Record<string, { vi: string; en: string; cls: string }> = {
  danger: { vi: "Nguy hiểm", en: "Danger", cls: "pd-danger" }, warning: { vi: "Cảnh báo", en: "Warning", cls: "pd-warning" },
  safe: { vi: "An toàn", en: "Safe", cls: "pd-safe" }, unknown: { vi: "Chưa rà soát", en: "Not reviewed", cls: "pd-unknown" },
};

function csvCell(v: unknown): string {
  const s = v == null ? "" : String(v);
  const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;                       // chống công thức Excel
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;   // cả \r (rà mã PR #80)
}

export default function DashboardPage() {
  const { t, lang } = useLang();
  // Đếm theo mùa như khối Lịch sử nước của sổ tay thửa (kiểm 14/12/2026: Phan Rang ở đây "5 đợt", trong sổ tay "2 lần trong mùa
  // mưa lũ, không tính 3 lần ngoài mùa") — có lớp mùa lũ thì tách trong / ngoài mùa, chưa có thì giữ tổng số đợt.
  const waterCell = (w: PlotsDashboard["plots"][number]["water"]) => {
    const yrs = w.years.join(", ");
    if (w.n_in == null || !w.n_out) return t(`${w.n_events} đợt · ${yrs}`, `${w.n_events} events · ${yrs}`);
    return t(`${w.n_in} đợt trong mùa lũ (+${w.n_out} ngoài mùa) · ${yrs}`, `${w.n_in} in flood season (+${w.n_out} out of season) · ${yrs}`);
  };
  const [d, setD] = useState<PlotsDashboard | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [printedAt, setPrintedAt] = useState(() => new Date());
  useEffect(() => {
    // giờ in = lúc thật sự in (kể cả Ctrl+P), không phải lúc trang vẽ lần đầu (rà mã PR #81)
    const h = () => setPrintedAt(new Date());
    window.addEventListener("beforeprint", h);
    return () => window.removeEventListener("beforeprint", h);
  }, []);

  const load = useCallback(() => {
    setErr(null);
    getPlotsDashboard().then(setD).catch((e) => setErr((e as Error).message));
  }, []);
  useEffect(() => {
    // Đăng xuất / đăng nhập tài khoản khác ngay trong trang (setToken phát "tt-auth") → xoá danh mục cũ, nạp lại theo phiên
    // mới (rà mã PR #80: trước đây thửa, mã định danh, nút xuất CSV vẫn hiện sau khi đăng xuất).
    const sync = () => {
      const ok = !!getToken();
      setAuthed(ok);
      setD(null);
      if (ok) load();
    };
    sync();
    window.addEventListener("tt-auth", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("tt-auth", sync); window.removeEventListener("storage", sync); };
  }, [load]);

  const mapPlots: MapPlot[] = useMemo(() => (d?.plots ?? []).map((p) => ({ id: p.id, name: p.name, lat: p.lat, lon: p.lon, level: p.level,
    wet: !!p.water.n_events })), [d]);
  const openPlot = useCallback((p: MapPlot) => { window.location.href = `/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`; }, []);
  const fmt = (v: number | null | undefined, unit = "") => (v == null ? "—" : `${v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")}${unit}`);
  const maxYear = Math.max(1, ...(d?.flood_years ?? []).map((y) => y.plots));

  function exportCsv() {
    if (!d) return;
    const head = ["ten", "lat", "lon", "dien_tich_ha", "muc_canh_bao", "diem", "hang", "gio_cham", "dot_nuoc_radar", "nam_co_nuoc", "ma_dinh_danh"];
    const lines = d.plots.map((p) => [p.name, p.lat, p.lon, p.area_ha, p.level, p.score, p.grade, p.scored_at, p.water.n_events ?? "",
      p.water.years.join(" "), p.location_code ? p.location_code.replace(/(\d{4})(?=\d)/g, "$1 ") : ""].map(csvCell).join(","));
    const blob = new Blob(["﻿" + [head.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "terratwin-danh-muc.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <AppShell>
      <main className="mc-wrap pd-wrap">
        <p className="dos-eyebrow">{t("BẢNG ĐIỀU KHIỂN DANH MỤC · NGÂN HÀNG · BẢO HIỂM · HỢP TÁC XÃ", "PORTFOLIO DASHBOARD · BANKS · INSURERS · CO-OPS")}</p>
        <h1><LayoutGrid size={24} aria-hidden="true" className="ui-ic" /> {t("Toàn cảnh mọi thửa của bạn", "Your whole portfolio at a glance")}</h1>
        <PageImage name="danh-muc-dong-anh" />
        {authed === false && (
          <p className="doc-lede">{t("Đăng nhập để xem bảng điều khiển của các thửa bạn đã lưu. Mỗi tổ chức thấy danh mục của riêng mình.",
                                     "Sign in to see the dashboard of your saved plots. Each organisation sees only its own portfolio.")}</p>
        )}
        {err && <p className="bat-err">{err}</p>}
        {authed && !d && !err && <p className="ws-hint">{t("Đang tải… (máy chủ có thể cần ~45 giây để thức)", "Loading… (the server may need ~45 s to wake)")}</p>}
        {d && !d.available && <p className="doc-lede">{d.message} <Link href="/">{t("Mở bản đồ →", "Open the map →")}</Link></p>}
        {d && d.available && (
          <>
            {/* Chỉ hiện khi in (10/12/2026): báo cáo danh mục cho hội đồng tín dụng / thẩm định — bản đồ WebGL không in được nên ẩn */}
            <div className="pd-print-head" aria-hidden="true">
              <b>TerraTwin — {t("Báo cáo danh mục thửa", "Portfolio report")}</b>
              <span>{t("In lúc", "Printed")} {printedAt.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")} · {t(`${d.kpis.plots} thửa`, `${d.kpis.plots} plots`)} · terratwin-web.vercel.app/danh-muc</span>
            </div>
            <p className="doc-lede pd-head">{d.headline}</p>
            <section className="sys-kpis" aria-label={t("Chỉ số danh mục", "Portfolio figures")}>
              <div><b>{fmt(d.kpis.plots)}</b><span>{t("thửa trong danh mục", "plots in portfolio")}{d.kpis.area_ha ? ` · ${fmt(d.kpis.area_ha)} ha` : ""}</span></div>
              <div><b>{fmt(d.kpis.at_risk_pct, "%")}</b><span>{t(`đang có cảnh báo (${d.kpis.at_risk} thửa)`, `with an alert (${d.kpis.at_risk} plots)`)}</span></div>
              <div><b>{fmt(d.kpis.avg_score)}</b><span>{t("điểm TerraScore trung bình (7 ngày tới)", "average TerraScore (next 7 days)")}</span></div>
              <div><b>{fmt(d.kpis.radar_wet)}/{fmt(d.kpis.radar_read)}</b><span>{t("thửa radar từng thấy nước / đã đọc radar", "plots with radar water / radar read")}</span></div>
              <div><b>{d.worst_year ? `${d.worst_year.plots}` : "—"}</b><span>{d.worst_year ? t(`thửa có nước radar trong năm ${d.worst_year.year} — năm nhiều nhất`, `plots with radar water in ${d.worst_year.year} — the most in one year`) : t("chưa có năm nào nhiều thửa có nước", "no year with several plots wet")}</span></div>
              <div><b>{fmt(d.kpis.codes)}/{fmt(d.kpis.plots)}</b><span>{t("thửa đã khai mã định danh 12 số", "plots with a 12-digit location ID")}</span></div>
            </section>

            <div className="pd-grid">
              <section>
                <PortfolioMap plots={mapPlots} onOpen={openPlot} label={t(`Bản đồ ${d.kpis.plots} thửa, tô màu theo mức cảnh báo`, `Map of ${d.kpis.plots} plots coloured by alert level`)} />
                <p className="pd-legend">
                  {(["danger", "warning", "safe", "unknown"] as const).map((k) => (
                    <span key={k}><i className={`pd-dot ${LV[k].cls}`} aria-hidden="true" />{t(LV[k].vi, LV[k].en)} · {d.levels[k]}</span>))}
                  <span><i className="pd-dot pd-ring" aria-hidden="true" />{t("viền xanh: radar từng thấy nước", "blue ring: radar saw water")}</span>
                </p>
              </section>
              <section>
                <h2>{t("Mỗi năm bao nhiêu thửa có nước radar", "Plots with radar water, per year")}</h2>
                {d.flood_years.length ? (
                  <ul className="sys-bars">
                    {d.flood_years.map((y) => (
                      <li key={y.year}><span className="sys-bar-name">{y.year}</span>
                        <span className="sys-bar"><span style={{ width: `${(100 * y.plots) / maxYear}%` }} /></span><b>{y.plots}</b></li>))}
                  </ul>
                ) : <p className="doc-note">{d.kpis.radar_read
                  ? t(`Radar đã đọc ${d.kpis.radar_read} thửa, chưa thấy đợt nước nào.`, `Radar has read ${d.kpis.radar_read} plot(s); no water events seen.`)
                  : t("Chưa thửa nào được đọc radar — mở từng thửa trên bản đồ để đọc.", "No plot read by radar yet — open each plot on the map.")}</p>}
                <p className="doc-note">{d.notes.radar}</p>
                <h2>{t("Cụm thửa gần nhau", "Clusters of nearby plots")}</h2>
                {d.clusters.length ? (
                  <ul className="sys-list">
                    {d.clusters.map((c, i) => (
                      <li key={i}><b>{t(`${c.n} thửa (${c.share_pct}% danh mục) trong bán kính ~${Math.max(c.radius_km, 0.1)} km`, `${c.n} plots (${c.share_pct}%) within ~${Math.max(c.radius_km, 0.1)} km`)}</b>
                        <small>{t(`${c.at_risk} đang cảnh báo · ${c.with_water} radar từng thấy nước · `, `${c.at_risk} on alert · ${c.with_water} radar-wet · `)}{c.names.join(", ")}</small></li>))}
                  </ul>
                ) : <p className="doc-note">{d.clusters_skipped
                  ? t("Danh mục quá lớn để xét cụm ngay trên trang (trên 500 thửa) — dùng thẩm định hàng loạt.", "Portfolio too large to cluster on the page (over 500 plots) — use batch appraisal.")
                  : t(`Không có cụm ≥ ${d.min_pts} thửa trong bán kính ${d.eps_km} km.`, `No cluster of ≥ ${d.min_pts} plots within ${d.eps_km} km.`)}</p>}
                <p className="doc-note">{d.notes.clusters}</p>
              </section>
            </div>

            <section>
              <div className="pd-tablehead">
                <h2>{t("Từng thửa", "Each plot")}</h2>
                <span className="pd-actions">
                  <button className="bat-btn ghost" onClick={exportCsv}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Xuất CSV", "Export CSV")}</button>
                  <button className="bat-btn ghost" onClick={() => { setPrintedAt(new Date()); window.setTimeout(() => window.print(), 50); }}><Printer size={15} aria-hidden="true" className="ui-ic" /> {t("In / lưu PDF", "Print / save PDF")}</button>
                  <button className="bat-btn ghost" onClick={load}>{t("Tải lại", "Reload")}</button>
                </span>
              </div>
              <div className="pd-tablewrap">
                <table className="mc-table pd-table">
                  <thead><tr><th scope="col">{t("Thửa", "Plot")}</th><th scope="col">{t("Mức", "Level")}</th><th scope="col">{t("Điểm · hạng", "Score · grade")}</th>
                    <th scope="col">{t("Nước radar", "Radar water")}</th><th scope="col">{t("Mã định danh", "Location ID")}</th></tr></thead>
                  <tbody>{d.plots.map((p) => (
                    <tr key={p.id}>
                      <th scope="row"><Link href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`}>{p.name}</Link><small>{p.lat.toFixed(4)}, {p.lon.toFixed(4)}{p.area_ha ? ` · ${p.area_ha} ha` : ""}</small></th>
                      <td><span className={`pd-badge ${LV[p.level]?.cls ?? "pd-unknown"}`}>{t(LV[p.level]?.vi ?? p.level, LV[p.level]?.en ?? p.level)}</span>{p.headline && <small>{p.headline}</small>}</td>
                      <td>{p.score ?? "—"} · {p.grade ?? "—"}{p.stale && <small>{t("điểm cũ — chờ rà soát nền", "old score — awaiting review")}</small>}</td>
                      <td>{!p.water.cached ? <small>{t("chưa đọc radar", "radar not read")}</small> : p.water.n_events ? waterCell(p.water) : t("chưa thấy đợt nào", "none seen")}</td>
                      <td>{p.location_code ? p.location_code.replace(/(\d{4})(?=\d)/g, "$1 ") : "—"}</td>
                    </tr>))}</tbody>
                </table>
              </div>
              <p className="doc-note">{d.notes.level}</p>
            </section>
            <p className="pd-actions"><Link className="bat-btn ghost" href="/thuc-dia">{t("Lập kế hoạch đi thực địa cho danh mục →", "Plan a field campaign for this portfolio →")}</Link></p>
            <RiskNetwork />
            <MonthBoard />
            <RiceBoard />
          </>
        )}
      </main>
    </AppShell>
  );
}
