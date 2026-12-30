"use client";

/**
 * BẢNG ĐIỀU KHIỂN "HÔM NAY" (v1.19, 14/12/2026) — cho người đã lưu thửa. Kiểm Chrome 14/12 (tài khoản người dùng): /hom-nay chỉ
 * hiện 4 thửa đầu, mỗi thửa một khối nhật ký dài — đọc như sổ ghi chép, thửa thứ 5 trở đi phải sang trang khác. Nay một màn:
 *   • 4 ô: thửa đang canh · đang có cảnh báo · radar từng thấy nước · việc chờ;
 *   • bản đồ vệ tinh MỌI thửa tô theo mức cảnh báo (bấm chấm mở bảng điều khiển thửa) + cột "Cần chú ý";
 *   • lưới thẻ TẤT CẢ thửa (nặng trước): mức, câu cảnh báo, nước radar đếm theo mùa như sổ tay thửa; nhật ký gập, bấm mới tải.
 * Một lượt gọi /api/plots/dashboard (cùng nguồn với /danh-muc) — không gọi nhật ký từng thửa khi chưa mở.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { AlertTriangle, ChevronDown, ClipboardList, Eye, Waves } from "lucide-react";
import PlotJournal from "@/components/PlotJournal";
import { getPlotsDashboard, type DashboardPlot, type PlotsDashboard } from "@/lib/api";
import type { MapPlot } from "@/components/PortfolioMap";
import { useLang } from "@/lib/i18n";
import { downNote } from "@/lib/retry";
import { useServerPaused } from "@/lib/serverPaused";

const PortfolioMap = dynamic(() => import("@/components/PortfolioMap"), { ssr: false });

const LV: Record<string, { vi: string; en: string; cls: string; rank: number }> = {
  danger: { vi: "Nguy hiểm", en: "Danger", cls: "pd-danger", rank: 0 }, warning: { vi: "Cảnh báo", en: "Warning", cls: "pd-warning", rank: 1 },
  unknown: { vi: "Chưa rà soát", en: "Not reviewed", cls: "pd-unknown", rank: 2 }, safe: { vi: "An toàn", en: "Safe", cls: "pd-safe", rank: 3 },
};

export default function TodayBoard({ tasks }: { tasks: number }) {
  const { t, lang } = useLang();
  const paused = useServerPaused();      // vẽ lại khi phát hiện máy chủ bị đình chỉ / hoạt động lại
  const [d, setD] = useState<PlotsDashboard | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<number>>(new Set());
  const load = useCallback(() => { setErr(null); getPlotsDashboard().then(setD).catch((e) => setErr((e as Error).message)); }, []);
  useEffect(() => { load(); }, [load]);

  const nf = (x: number) => x.toLocaleString(lang === "en" ? "en-GB" : "vi-VN");
  // nước radar đếm theo mùa như khối Lịch sử nước của sổ tay thửa (v1.16): có lớp mùa lũ thì tách trong / ngoài mùa
  const water = (w: DashboardPlot["water"]) => {
    if (!w.cached) return t("chưa đọc radar — mở thửa để đọc", "radar not read — open the plot to read it");
    // radar mù giữa nhà cửa / dưới tán cây: "chưa thấy nước" ở đây dễ đọc thành "không ngập" (kiểm Chrome 15/12/2026)
    if (!w.n_events && w.blind) return w.blind.kind === "urban"
      ? t("radar không kết luận được — thửa giữa nhà cửa", "radar inconclusive — plot among buildings")
      : t("radar không kết luận được — dưới tán cây dày", "radar inconclusive — under dense canopy");
    if (!w.n_events) return t("radar chưa thấy nước phủ thửa", "radar has not seen water on the plot");
    if (w.n_in != null && w.n_out) return t(`${w.n_in} đợt nước trong mùa lũ (+${w.n_out} ngoài mùa)`, `${w.n_in} water events in flood season (+${w.n_out} off-season)`);
    return t(`${w.n_in ?? w.n_events} đợt nước${w.n_in != null ? " trong mùa lũ" : ""}`, `${w.n_in ?? w.n_events} water events${w.n_in != null ? " in flood season" : ""}`);
  };
  const plots = useMemo(() => [...(d?.plots ?? [])].sort((a, b) => (LV[a.level]?.rank ?? 9) - (LV[b.level]?.rank ?? 9)
    || ((b.water.n_in ?? b.water.n_events ?? 0) - (a.water.n_in ?? a.water.n_events ?? 0))), [d]);
  const attention = plots.filter((p) => p.level === "danger" || p.level === "warning");
  const mapPlots: MapPlot[] = useMemo(() => plots.map((p) => ({ id: p.id, name: p.name, lat: p.lat, lon: p.lon, level: p.level,
    wet: !!(p.water.n_in ?? p.water.n_events) })), [plots]);
  const openPlot = useCallback((p: MapPlot) => { window.location.href = `/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`; }, []);
  const toggle = (id: number) => setOpen((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  if (err) return (
    <p className="bat-err" role="status">{t(`Chưa tải được bảng điều khiển thửa (${downNote("vi", paused)}). `, `Couldn't load the plot board (${downNote("en", paused)}). `)}
      <button type="button" className="bat-btn ghost" onClick={load}>{t("Thử lại", "Retry")}</button></p>
  );
  if (!d) return <div className="hn-skel"><div className="tt-skel" /><div className="tt-skel" /></div>;
  if (!d.available) return null;
  const k = d.kpis;

  return (
    <section className="tb" aria-label={t("Thửa của bạn hôm nay", "Your plots today")}>
      <div className="tb-kpis">
        <div className="qp-tile tone-ok"><span className="qp-ic"><Eye size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Thửa đang được canh", "Plots being watched")}</span>
          <span className="qp-num">{nf(k.plots)}</span><span className="qp-sub">{t("radar + mưa + cảnh báo, mỗi ngày", "radar + rain + alerts, daily")}</span></div>
        <div className={`qp-tile ${k.at_risk ? "tone-bad" : "tone-ok"}`}><span className="qp-ic"><AlertTriangle size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Đang có cảnh báo", "With an alert")}</span>
          <span className="qp-num">{nf(k.at_risk)}<small>/{nf(k.plots)}</small></span><span className="qp-sub">{t("theo lượt rà soát 7 ngày tới gần nhất", "from the latest 7-day review")}</span></div>
        <div className={`qp-tile ${k.radar_wet ? "tone-warn" : "tone-ok"}`}><span className="qp-ic"><Waves size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Radar từng thấy nước phủ", "Radar saw water on")}</span>
          <span className="qp-num">{nf(k.radar_wet)}<small>/{nf(k.radar_read)}</small></span><span className="qp-sub">{t("thửa đã đọc radar, từ 2017", "plots read by radar, since 2017")}</span></div>
        <div className={`qp-tile ${tasks ? "tone-warn" : "tone-ok"}`}><span className="qp-ic"><ClipboardList size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Việc đang chờ bạn", "Tasks waiting")}</span>
          <span className="qp-num">{nf(tasks)}</span><span className="qp-sub">{tasks ? t("xem danh sách bên dưới", "see the list below") : t("không có việc gấp", "nothing urgent")}</span></div>
      </div>

      <div className="tb-grid">
        <div className="tb-map">
          <PortfolioMap plots={mapPlots} onOpen={openPlot} label={t(`Bản đồ ${k.plots} thửa của bạn, tô theo mức cảnh báo`, `Map of your ${k.plots} plots coloured by alert level`)} />
          <p className="pd-legend">
            {(["danger", "warning", "safe", "unknown"] as const).map((x) => (
              <span key={x}><i className={`pd-dot ${LV[x].cls}`} aria-hidden="true" />{t(LV[x].vi, LV[x].en)} · {d.levels[x] ?? 0}</span>))}
            <span><i className="pd-dot pd-ring" aria-hidden="true" />{t("viền xanh: radar từng thấy nước", "blue ring: radar saw water")}</span>
          </p>
        </div>
        <div className="tb-attn">
          <h2>{t("Cần chú ý", "Needs attention")}</h2>
          {attention.length ? attention.map((p) => (
            <Link key={p.id} href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`} className={`tb-attn-item ${LV[p.level]?.cls ?? ""}`}>
              <b>{p.name}</b><span>{p.headline ?? t(LV[p.level]?.vi ?? p.level, LV[p.level]?.en ?? p.level)}</span>
            </Link>
          )) : <p className="tb-calm">{t("Không thửa nào có cảnh báo trong lượt rà soát gần nhất.", "No plot has an alert in the latest review.")}</p>}
          <p className="doc-note">{d.headline} <Link href="/danh-muc">{t("Toàn cảnh danh mục →", "Full portfolio →")}</Link></p>
        </div>
      </div>

      <h2 className="tb-h2">{t(`Từng thửa (${plots.length})`, `Each plot (${plots.length})`)}</h2>
      <div className="tb-cards">
        {plots.map((p) => (
          <article key={p.id} className="tb-card">
            <div className="tb-card-head">
              <i className={`pd-dot ${LV[p.level]?.cls ?? "pd-unknown"}`} aria-hidden="true" />
              <Link href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`} className="tb-name">{p.name}</Link>
              <span className={`pd-badge ${LV[p.level]?.cls ?? "pd-unknown"}`}>{t(LV[p.level]?.vi ?? p.level, LV[p.level]?.en ?? p.level)}</span>
            </div>
            {p.headline && p.level !== "safe" && <p className="tb-alert">{p.headline}</p>}
            <p className="tb-water"><Waves size={14} aria-hidden="true" />{water(p.water)}</p>
            <div className="tb-card-foot">
              <Link href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`} className="tb-open">{t("Mở bảng điều khiển thửa →", "Open plot dashboard →")}</Link>
              <button type="button" className="tb-log" aria-expanded={open.has(p.id)} onClick={() => toggle(p.id)}>
                {t("Nhật ký", "Journal")}<ChevronDown size={14} aria-hidden="true" className={open.has(p.id) ? "rot" : ""} /></button>
            </div>
            {open.has(p.id) && <PlotJournal plotId={p.id} compact />}
          </article>
        ))}
      </div>
    </section>
  );
}
