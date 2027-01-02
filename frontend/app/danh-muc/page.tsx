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
import { Bell, BellOff, Download, LayoutGrid, Printer } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { fetchMeRetry, getPlotsDashboard, getToken, setPlotAlerts, type AuthUser, type PlotsDashboard } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type { MapPlot } from "@/components/PortfolioMap";
import RiceBoard from "@/components/RiceBoard";
import MonthBoard from "@/components/MonthBoard";
import RiskNetwork from "@/components/RiskNetwork";
import GuestPreview from "@/components/GuestPreview";

const PortfolioMap = dynamic(() => import("@/components/PortfolioMap"), { ssr: false });
// Bảng kênh cảnh báo vốn chỉ nằm trong Workspace ở trang thửa (khó tìm) — sổ tay đưa ra đây, tải khi mở mục.
const ChannelsPanel = dynamic(() => import("@/components/Workspace").then((m) => m.ChannelsPanel), { ssr: false });

type Filter = "all" | "care" | "ok" | "unknown";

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
  // v1.72.1 — link /danh-muc#kenh (lời bot Telegram, email "đã tắt", trang /tat-email) mở SẴN khung Kênh nhận cảnh báo và cuộn tới
  useEffect(() => {
    if (window.location.hash !== "#kenh") return;
    let tries = 0;
    const open = () => {
      const el = document.getElementById("kenh") as HTMLDetailsElement | null;
      if (el) { el.open = true; el.scrollIntoView({ behavior: "smooth", block: "start" }); el.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true }); }
      else if (++tries < 300) window.setTimeout(open, 300);      // bảng dựng sau khi tải danh mục — máy chủ ngủ có thể ~1 phút (rà mã PR #176)
    };
    open();
  }, []);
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
  // Sổ tay thửa (23/12/2026): lọc + tìm trong bảng, bật/tắt cảnh báo từng thửa, kênh nhận cảnh báo
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [bellErr, setBellErr] = useState<string | null>(null);
  const [bellBusy, setBellBusy] = useState<Set<number>>(() => new Set());
  async function toggleBell(id: number, on: boolean) {
    if (bellBusy.has(id)) return;                                 // một lượt lưu mỗi thửa — chạm nhanh không đảo thứ tự (rà mã PR #119)
    setBellBusy((s) => new Set(s).add(id));
    setBellErr(null);
    const flip = (v: boolean) => setD((x) => x && { ...x, plots: x.plots.map((p) => (p.id === id ? { ...p, alerts_on: v } : p)) });
    flip(on);                                                     // đổi ngay trên màn hình, lỗi thì trả lại
    try { await setPlotAlerts(id, on); } catch (e) { flip(!on); setBellErr((e as Error).message); }
    finally { setBellBusy((s) => { const n = new Set(s); n.delete(id); return n; }); }
  }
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
      setUser(null);                       // đổi tài khoản: không giữ trạng thái xác minh / đồng ý của tài khoản cũ (rà mã PR #119)
      if (ok) { load(); fetchMeRetry().then(setUser).catch(() => setUser(null)); }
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
  const care = useMemo(() => (d?.plots ?? []).filter((p) => p.level === "danger" || p.level === "warning")
    .sort((a, b) => (a.level === "danger" ? 0 : 1) - (b.level === "danger" ? 0 : 1)), [d]);
  const muted = (d?.plots ?? []).filter((p) => p.alerts_on === false).length;
  const shown = useMemo(() => {
    const k = q.trim().toLowerCase();
    return (d?.plots ?? []).filter((p) => (filter === "all" || (filter === "care" ? p.level === "danger" || p.level === "warning"
      : filter === "ok" ? p.level === "safe" : p.level === "unknown")) && (!k || p.name.toLowerCase().includes(k)));
  }, [d, filter, q]);

  function exportCsv() {
    if (!d) return;
    const head = ["ten", "lat", "lon", "dien_tich_ha", "muc_canh_bao", "diem", "hang", "gio_cham", "dot_nuoc_radar", "nam_co_nuoc", "ma_dinh_danh", "gui_canh_bao"];
    const lines = d.plots.map((p) => [p.name, p.lat, p.lon, p.area_ha, p.level, p.score, p.grade, p.scored_at, p.water.n_events ?? "",
      p.water.years.join(" "), p.location_code ? p.location_code.replace(/(\d{4})(?=\d)/g, "$1 ") : "",
      p.alerts_on === false ? "tat" : "bat"].map(csvCell).join(","));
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
        <p className="dos-eyebrow">{t("SỔ TAY THỬA ĐẤT · NÔNG HỘ · NGÂN HÀNG · BẢO HIỂM · HỢP TÁC XÃ", "PLOT NOTEBOOK · FARMERS · BANKS · INSURERS · CO-OPS")}</p>
        <h1><LayoutGrid size={24} aria-hidden="true" className="ui-ic" /> {t("Toàn cảnh mọi thửa của bạn", "Your whole portfolio at a glance")}</h1>
        <PageImage name="danh-muc-dong-anh" />
        {authed === false && (
          <>
            <p className="doc-lede">{t("Đăng nhập để xem bảng điều khiển của các thửa bạn đã lưu. Mỗi tổ chức thấy danh mục của riêng mình.",
                                       "Sign in to see the dashboard of your saved plots. Each organisation sees only its own portfolio.")}</p>
            <GuestPreview
              why={{ vi: "Danh mục là của riêng bạn — mỗi tài khoản chỉ thấy thửa mình đã lưu.",
                     en: "Your portfolio is private — each account sees only the plots it saved." }}
              steps={[
                { vi: "Đăng nhập (miễn phí) rồi bấm Lưu thửa trên bản đồ — thửa vào danh mục ngay; mở lịch sử nước radar một lần để có cột “Nước radar”.",
                  en: "Sign in (free), then press Save on a plot — it joins the portfolio at once; open its radar water history once for the “Radar water” column." },
                { vi: "Trang này tự tổng hợp: bản đồ tô theo cảnh báo, chỉ số chính, năm nào nhiều thửa cùng có nước, cụm thửa gần nhau.",
                  en: "This page aggregates it all: a map coloured by alert level, key figures, the wettest year, clusters of nearby plots." },
                { vi: "Bật cảnh báo từng thửa, xuất CSV hoặc in báo cáo PDF cho ngân hàng / hợp tác xã.",
                  en: "Toggle alerts per plot, export CSV or print a PDF report for a bank or co-op." },
              ]}
              gets={[
                { vi: "Mở trang 10 giây biết thửa nào cần lo, thửa nào ổn", en: "See in 10 seconds which plots need attention" },
                { vi: "Cảnh báo chủ động qua email, Zalo, điện thoại", en: "Proactive alerts via email, Zalo, phone" },
              ]}
            />
          </>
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
            {/* HÔM NAY CẦN LO (sổ tay thửa, 23/12/2026) — mở trang 10 giây biết thửa nào cần lo, thửa nào ổn. Mức lấy từ lượt rà
                soát nền gần nhất (cùng nguồn với cột "Mức" bên dưới), không quét lại. */}
            <section className="pg-sum st-today" aria-label={t("Hôm nay cần lo", "Needs attention today")}>
              <div className={care.length ? "bad" : "ok"}><b>{care.length}</b><span>{t("thửa cần lo", "plots need attention")}</span></div>
              <div className="ok"><b>{d.levels.safe}</b><span>{t("thửa ổn", "plots fine")}</span></div>
              <div className="mid"><b>{d.levels.unknown}</b><span>{t("chưa rà soát", "not reviewed")}</span></div>
              <div><b>{muted}</b><span>{t("thửa đã tắt gửi cảnh báo", "plots with alerts muted")}</span></div>
              <p>{care.length
                ? t("Thửa nguy hiểm xếp trước. Bấm tên thửa để xem bằng chứng và việc nên làm.", "Danger first. Tap a plot for the evidence and what to do.")
                : t("Không thửa nào đang có cảnh báo theo lượt rà soát gần nhất.", "No plot has an alert in the latest review.")}</p>
            </section>
            {care.length > 0 && (
              <ul className="st-care">
                {care.slice(0, 8).map((p) => (
                  <li key={p.id}>
                    <span className={`pd-badge ${LV[p.level]?.cls ?? "pd-unknown"}`}>{t(LV[p.level]?.vi ?? p.level, LV[p.level]?.en ?? p.level)}</span>
                    <Link href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`}>{p.name}</Link>
                    {p.alerts_on === false && <small className="st-muted"><BellOff size={13} aria-hidden="true" /> {t("đã tắt gửi cảnh báo", "alerts muted")}</small>}
                    {p.headline && <small>{p.headline}</small>}
                  </li>))}
                {care.length > 8 && <li><button type="button" className="bat-btn ghost" onClick={() => { setFilter("care"); document.getElementById("tung-thua")?.scrollIntoView(); }}>
                  {t(`Xem cả ${care.length} thửa cần lo →`, `See all ${care.length} →`)}</button></li>}
              </ul>
            )}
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
                <h2 id="tung-thua">{t("Từng thửa", "Each plot")}</h2>
                <span className="pd-actions">
                  <button className="bat-btn ghost" onClick={exportCsv}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Xuất CSV", "Export CSV")}</button>
                  <button className="bat-btn ghost" onClick={() => { setPrintedAt(new Date()); window.setTimeout(() => window.print(), 50); }}><Printer size={15} aria-hidden="true" className="ui-ic" /> {t("In / lưu PDF", "Print / save PDF")}</button>
                  <button className="bat-btn ghost" onClick={load}>{t("Tải lại", "Reload")}</button>
                </span>
              </div>
              <div className="tm-filter st-filter" role="group" aria-label={t("Lọc thửa", "Filter plots")}>
                {([["all", t(`Tất cả (${d.plots.length})`, `All (${d.plots.length})`)], ["care", t(`Cần lo (${care.length})`, `Needs attention (${care.length})`)],
                   ["ok", t(`Ổn (${d.levels.safe})`, `Fine (${d.levels.safe})`)], ["unknown", t(`Chưa rà soát (${d.levels.unknown})`, `Not reviewed (${d.levels.unknown})`)]] as [Filter, string][]).map(([k, label]) => (
                  <button key={k} type="button" className={filter === k ? "on" : ""} aria-pressed={filter === k} onClick={() => setFilter(k)}>{label}</button>))}
                <input className="bat-input" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Tìm tên thửa…", "Search plot name…")}
                       aria-label={t("Tìm tên thửa", "Search plot name")} />
              </div>
              {bellErr && <p className="bat-err">{bellErr}</p>}
              {shown.length === 0 && <p className="doc-note">{t("Không thửa nào khớp bộ lọc.", "No plot matches the filter.")}</p>}
              <div className="pd-tablewrap">
                <table className="mc-table pd-table">
                  <thead><tr><th scope="col">{t("Thửa", "Plot")}</th><th scope="col">{t("Mức", "Level")}</th><th scope="col">{t("Điểm · hạng", "Score · grade")}</th>
                    <th scope="col">{t("Nước radar", "Radar water")}</th><th scope="col">{t("Mã định danh", "Location ID")}</th>
                    <th scope="col">{t("Gửi cảnh báo", "Send alerts")}</th></tr></thead>
                  <tbody>{shown.map((p) => (
                    <tr key={p.id}>
                      <th scope="row"><Link href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`}>{p.name}</Link><small>{p.lat.toFixed(4)}, {p.lon.toFixed(4)}{p.area_ha ? ` · ${p.area_ha} ha` : ""}</small></th>
                      <td><span className={`pd-badge ${LV[p.level]?.cls ?? "pd-unknown"}`}>{t(LV[p.level]?.vi ?? p.level, LV[p.level]?.en ?? p.level)}</span>{p.headline && <small>{p.headline}</small>}</td>
                      <td>{p.score ?? "—"} · {p.grade ?? "—"}{p.stale && <small>{t("điểm cũ — chờ rà soát nền", "old score — awaiting review")}</small>}</td>
                      <td>{!p.water.cached ? <small>{t("chưa đọc radar", "radar not read")}</small> : p.water.n_events ? waterCell(p.water) : t("chưa thấy đợt nào", "none seen")}</td>
                      <td>{p.location_code ? p.location_code.replace(/(\d{4})(?=\d)/g, "$1 ") : "—"}</td>
                      <td>
                        <button type="button" className={`st-bell${p.alerts_on === false ? "" : " on"}`} aria-pressed={p.alerts_on !== false}
                                disabled={bellBusy.has(p.id)}
                                aria-label={t(`Gửi cảnh báo của ${p.name}`, `Send alerts for ${p.name}`)} onClick={() => toggleBell(p.id, p.alerts_on === false)}>
                          {p.alerts_on === false ? <BellOff size={15} aria-hidden="true" /> : <Bell size={15} aria-hidden="true" />}
                          {p.alerts_on === false ? t("Đã tắt", "Muted") : t("Đang gửi", "On")}
                        </button>
                      </td>
                    </tr>))}</tbody>
                </table>
              </div>
              <p className="doc-note">{d.notes.level} {t("Tắt \"Gửi cảnh báo\" ở một thửa: thửa đó vẫn được rà soát và cảnh báo vẫn hiện ở đây, chỉ không gửi email / Zalo / thông báo điện thoại.",
                "Muting a plot: it is still reviewed and its alerts still show here — only email / Zalo / phone notifications stop.")}</p>
            </section>
            <details className="pg-more" id="kenh">
              <summary>{t("Kênh nhận cảnh báo — email, Zalo, điện thoại", "Alert channels — email, Zalo, phone")}</summary>
              {user && user.email_verified === false && (
                <p className="doc-note">{t("Email của bạn chưa xác minh — cảnh báo chưa được gửi ra ngoài tới khi xác minh (xem trang Tài khoản).",
                  "Your email is not verified — alerts are not sent out until it is (see the Account page).")}</p>)}
              {user && user.consent_alerts === false && (
                <p className="doc-note">{t("Bạn đang tắt \"nhận cảnh báo\" trong Tài khoản — bật lại để các kênh dưới đây nhận tin.",
                  "You turned off \"receive alerts\" in Account — turn it back on for these channels to get messages.")}</p>)}
              {/* dựng khi ĐÃ có người dùng (khoá theo id): bảng đọc trạng thái đồng ý lúc dựng — dựng với null thì công tắc sai */}
              {user ? <ChannelsPanel key={user.id} user={user} /> : <p className="doc-note">{t("Đang tải tài khoản…", "Loading account…")}</p>}
            </details>
            <p className="pd-actions"><Link className="bat-btn ghost" href="/thuc-dia">{t("Lập kế hoạch đi thực địa cho danh mục →", "Plan a field campaign for this portfolio →")}</Link>
              <Link className="bat-btn ghost" href="/vay-von">{t("Cần vay vốn? Chuẩn bị hồ sơ thế chấp →", "Need a loan? Prepare a mortgage file →")}</Link></p>
            <RiskNetwork />
            <MonthBoard />
            <RiceBoard />
          </>
        )}
      </main>
    </AppShell>
  );
}
