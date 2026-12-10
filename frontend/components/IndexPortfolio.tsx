"use client";

/**
 * THỬ NGƯỢC CHỈ SỐ CHO CẢ DANH MỤC (12/12/2026, trong /chi-so-bao-hiem) — cùng ngưỡng RADAR ở biểu mẫu phía trên cho mọi thửa đã
 * lưu có lịch sử nước radar: mỗi mùa bao nhiêu thửa chạm ngưỡng, tiền phải chi, NĂM TỆ NHẤT, chi trả kỳ vọng mỗi năm. Backend
 * services/index_portfolio.py — chỉ đọc lịch sử nước đã có.
 * Rà mã PR #83: kết quả xoá khi đổi ngưỡng hoặc đổi tài khoản, trả lời của lượt cũ bị bỏ; số tiền sai báo lỗi như biểu mẫu
 * từng thửa; chế độ mưa ở trên chưa áp dụng cho cả danh mục thì nói thẳng; mọi thửa không thử ngược được đều có lý do.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { Download, Layers } from "lucide-react";
import { downloadCsv } from "@/lib/csv";
import { getIndexPortfolio, getToken, type IndexMode, type IndexPortfolio as Res } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const PortfolioMap = dynamic(() => import("@/components/PortfolioMap"), { ssr: false });

// Màu chấm theo tần suất chạm ngưỡng (13/12/2026): đỏ ≥ 1/3 số mùa, cam có chạm, xanh chưa chạm, xám chưa thử ngược được
function level(p: Res["plots"][number]): string {
  if (p.state !== "ok" || !p.years_observed) return "unknown";
  const r = (p.years_triggered ?? 0) / p.years_observed;
  return r >= 1 / 3 ? "danger" : r > 0 ? "warning" : "safe";
}

export default function IndexPortfolio({ cover, minScenes, months, mode, sumInsured, excludeCrop }:
  { cover: string; minScenes: number; months: number[]; mode: IndexMode; sumInsured: number | null | undefined; excludeCrop: boolean }) {
  const { t, lang } = useLang();
  const [r, setR] = useState<Res | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const seq = useRef(0);                       // mỗi lần đổi ngưỡng / tài khoản tăng lên — trả lời của lượt cũ bị bỏ
  const fmt = (v: number) => v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN");
  const key = JSON.stringify([cover, minScenes, months, sumInsured ?? null, excludeCrop]);

  const reset = () => { seq.current += 1; setR(null); setErr(null); setBusy(false); };
  useEffect(reset, [key]);
  // đăng nhập chưa: kiểm SAU khi trang chạy ở trình duyệt (kiểm lúc vẽ thì bản máy chủ và trình duyệt lệch nhau)
  const [authed, setAuthed] = useState<boolean | null>(null);
  useEffect(() => {
    const sync = () => { setAuthed(!!getToken()); reset(); };
    setAuthed(!!getToken());
    // tt-auth: đổi phiên trong thẻ này; storage: đăng xuất / đổi tài khoản ở THẺ KHÁC (rà mã PR #84)
    window.addEventListener("tt-auth", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("tt-auth", sync); window.removeEventListener("storage", sync); };
  }, []);

  // hook phải đứng trước mọi lệnh return sớm; openPlot ổn định để bản đồ không dựng lại mỗi lần trang vẽ lại (rà mã PR #84)
  const openPlot = useCallback((p: { lat: number; lon: number }) => { window.location.href = `/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`; }, []);
  const pts = useMemo(() => (r?.plots ?? []).filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon))
    .map((p) => ({ id: p.id, name: p.name, lat: p.lat, lon: p.lon, level: level(p), wet: (p.crop_only_seasons ?? 0) > 0 })), [r]);

  if (authed === false) {
    return <section className="bat-card"><h2><Layers size={20} aria-hidden="true" className="ui-ic" /> {t("Cả danh mục của bạn", "Your whole portfolio")}</h2>
      <p className="doc-note">{t("Đăng nhập và lưu các thửa để thử ngược cùng một ngưỡng cho cả danh mục — năm nào phải chi bao nhiêu thửa, năm tệ nhất.",
                                 "Sign in and save plots to backtest one trigger across your portfolio — how many plots pay out each year, the worst year.")}</p></section>;
  }

  async function run() {
    if (sumInsured === undefined) {
      setErr(t("Số tiền bảo hiểm chỉ gồm chữ số (có thể có dấu chấm ngăn nghìn), vd 20.000.000.", "Sum insured must be digits (thousand separators allowed), e.g. 20,000,000."));
      return;
    }
    const my = ++seq.current;
    setBusy(true); setErr(null); setR(null);
    try {
      const res = await getIndexPortfolio({ cover, minScenes, months, sumInsured, excludeCrop });
      if (my === seq.current) setR(res);
    } catch (e) {
      if (my === seq.current) setErr((e as Error).message);
    } finally {
      if (my === seq.current) setBusy(false);
    }
  }
  const max = Math.max(1, ...(r?.seasons ?? []).map((s) => s.triggered));
  // Điều khoản đã chạy đi kèm MỖI dòng CSV — tệp chuyển đi không kèm trang vẫn biết ngưỡng nào ra số này (rà mã PR #84)
  const terms = r ? [r.trigger.cover, r.trigger.min_scenes, r.trigger.months?.length ? r.trigger.months.join(" ") : "mua_lu_tung_thua",
                     r.trigger.exclude_crop_starts ? "co" : "khong", r.sum_insured ?? "", `${r.evaluated}/${r.n_plots}${r.truncated ? ` (tran ${r.max_plots})` : ""}`] : [];
  const termHead = ["nguong_phu_%", "so_lan_thay_nuoc_toi_thieu", "thang_bao_hiem", "bo_dot_dau_vu", "so_tien_moi_thua_vnd", "thua_thu_nguoc/tong"];
  function exportPlots() {
    if (!r) return;
    downloadCsv("terratwin-chi-so-ca-danh-muc-theo-thua.csv",
      ["ten", "lat", "lon", "trang_thai", "mua_quan_sat", "mua_cham_nguong", "tan_suat", "mua_chi_cham_nho_dau_vu", "chi_tra_ky_vong_nam_vnd", ...termHead],
      r.plots.map((p) => [p.name, p.lat, p.lon, p.state, p.years_observed ?? "", p.years_triggered ?? "", p.freq ?? "", p.crop_only_seasons ?? "",
        r.sum_insured && p.years_observed ? Math.round(((p.years_triggered ?? 0) / p.years_observed) * r.sum_insured) : "", ...terms]));
  }
  function exportSeasons() {
    if (!r) return;
    downloadCsv("terratwin-chi-so-ca-danh-muc-theo-mua.csv", ["mua", "thua_quan_sat", "thua_cham_nguong", "ty_le_%", "tien_phai_chi_vnd", ...termHead],
      r.seasons.map((s) => [s.label, s.observed, s.triggered, s.share_pct, s.payout ?? "", ...terms]));
  }
  const CAT: Record<string, [string, string]> = { danger: ["chạm ≥ 1/3 số mùa", "triggers ≥ 1/3 of seasons"], warning: ["có mùa chạm", "some seasons trigger"],
                                                   safe: ["chưa mùa nào chạm", "no season triggered"], unknown: ["chưa thử ngược được", "not backtested"] };
  const why = r ? ([
    [r.unread, "chưa đọc radar", "radar not read"],
    [r.blind, "radar không nhìn thấy nước (đô thị, tán cây, mặt nước)", "radar-blind (urban, canopy, water)"],
    [r.no_season, "chưa có mùa lũ — chọn tháng bảo hiểm ở trên để tính", "flood season unknown — pick insured months above"],
    [r.no_landcover, "chưa có lớp phủ đất — bấm lại để đọc tiếp", "land cover not loaded — run again to continue"],
    [r.skipped, "dưới 3 mùa quan sát đủ", "fewer than 3 observed seasons"],
    [r.unavailable, "không có ảnh radar", "no radar imagery"],
  ] as const).filter(([n]) => n > 0) : [];

  return (
    <section className="bat-card" aria-live="polite">
      <h2><Layers size={20} aria-hidden="true" className="ui-ic" /> {t("Cả danh mục của bạn", "Your whole portfolio")}</h2>
      <p className="ws-hint">{t("Cùng ngưỡng radar ở trên (mức phủ, số lần thấy nước, tháng, số tiền, bỏ đợt trùng đầu vụ) cho mọi thửa đã lưu có lịch sử radar.",
                                "The same radar trigger as above (cover, detections, months, sum, exclusion) for every saved plot with a radar history.")}</p>
      {mode !== "radar" && <p className="bat-err">{t("Cả danh mục hiện chỉ chạy chỉ số radar — chế độ mưa / kết hợp chọn ở trên chưa áp dụng cho phần này.",
                                                       "The portfolio runs the radar index only — the rainfall / combined mode chosen above does not apply here.")}</p>}
      <button className="bat-btn" onClick={run} disabled={busy}>{busy ? t("Đang thử ngược cả danh mục…", "Backtesting the portfolio…") : t("Thử ngược cả danh mục", "Backtest the portfolio")}</button>
      {err && <p className="bat-err">{err}</p>}
      {r && (
        <>
          <p className="ip-skip">{t("Đã chạy: ", "Ran: ")}{t(`phủ ≥ ${r.trigger.cover}% · ≥ ${r.trigger.min_scenes} lần thấy nước · tháng ${r.trigger.months?.length ? r.trigger.months.join(", ") : "mùa lũ của từng thửa"}`,
                                                             `cover ≥ ${r.trigger.cover}% · ≥ ${r.trigger.min_scenes} detections · months ${r.trigger.months?.length ? r.trigger.months.join(", ") : "each plot's flood season"}`)}
            {r.trigger.exclude_crop_starts ? t(" · bỏ đợt trùng đầu vụ", " · season-start water excluded") : ""}</p>
          <div className="bat-tiles rp-tiles">
            <div><b>{r.evaluated}/{r.n_plots}</b><span>{t("thửa thử ngược được", "plots backtested")}{r.truncated ? t(` (chỉ xét ${r.max_plots} thửa đầu)`, ` (first ${r.max_plots} plots only)`) : ""}</span></div>
            {r.worst && <div><b>{r.worst.label}</b><span>{t(`năm tệ nhất: ${r.worst.triggered}/${r.worst.observed} thửa chạm ngưỡng`, `worst year: ${r.worst.triggered}/${r.worst.observed} plots triggered`)}{r.worst.payout != null ? ` · ${fmt(r.worst.payout)} đ` : ""}</span></div>}
            {r.expected_payout_per_year != null && <div><b>{fmt(r.expected_payout_per_year)} đ</b><span>{t(`chi trả kỳ vọng mỗi năm (phí thuần) trên tổng ${fmt(r.total_insured ?? 0)} đ bảo hiểm`, `expected payout per year (pure premium) on ${fmt(r.total_insured ?? 0)} VND insured`)}</span></div>}
            {r.crop_warning_plots > 0 && <div><b>{r.crop_warning_plots}</b><span>{t("thửa có mùa chạm ngưỡng chỉ nhờ đợt trùng đầu vụ — rủi ro cơ sở", "plots with seasons triggering only via season-start water — basis risk")}</span></div>}
          </div>
          {pts.length > 0 && (
            <div className="bat-map">
              <PortfolioMap plots={pts} onOpen={openPlot}
                            label={t(`Bản đồ ${pts.length} thửa, tô theo tần suất chạm ngưỡng chỉ số`, `Map of ${pts.length} plots coloured by trigger frequency`)} />
              <p className="pd-legend">
                <span><i className="pd-dot pd-danger" aria-hidden="true" />{t("chạm ngưỡng ≥ 1/3 số mùa", "triggers in ≥ 1/3 of seasons")}</span>
                <span><i className="pd-dot pd-warning" aria-hidden="true" />{t("có mùa chạm", "some seasons trigger")}</span>
                <span><i className="pd-dot pd-safe" aria-hidden="true" />{t("chưa mùa nào chạm", "no season triggered")}</span>
                <span><i className="pd-dot pd-unknown" aria-hidden="true" />{t("chưa thử ngược được", "not backtested")}</span>
                <span><i className="pd-dot pd-ring" aria-hidden="true" />{t("viền xanh: có mùa chỉ chạm nhờ đợt đầu vụ", "blue ring: a season triggers only via season-start water")}</span>
              </p>
              {/* cùng nội dung bản đồ dưới dạng liên kết — bàn phím và trình đọc màn hình mở được từng thửa (rà mã PR #84) */}
              <details className="ip-list">
                <summary>{t(`Danh sách ${pts.length} thửa theo tần suất chạm ngưỡng`, `List of ${pts.length} plots by trigger frequency`)}</summary>
                <ul>{[...r.plots].sort((a, b) => (b.state === "ok" ? (b.years_triggered ?? 0) / (b.years_observed || 1) : -1) - (a.state === "ok" ? (a.years_triggered ?? 0) / (a.years_observed || 1) : -1))
                  .map((p) => { const c = CAT[level(p)]; return (
                    <li key={p.id}><a href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`}>{p.name}</a> — {t(c[0], c[1])}
                      {p.state === "ok" ? t(` (${p.years_triggered}/${p.years_observed} mùa)`, ` (${p.years_triggered}/${p.years_observed} seasons)`) : ""}</li>); })}</ul>
              </details>
            </div>
          )}
          <p className="pd-actions">
            <button className="bat-btn ghost" onClick={exportPlots}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("CSV theo thửa", "CSV by plot")}</button>
            <button className="bat-btn ghost" onClick={exportSeasons} disabled={!r.seasons.length}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("CSV theo mùa", "CSV by season")}</button>
          </p>
          {why.length > 0 && <p className="ip-skip">{t("Chưa thử ngược: ", "Not backtested: ")}{why.map(([n, vi, en]) => `${n} ${t(vi, en)}`).join(" · ")}</p>}
          {r.seasons.length > 0 ? (
            <ul className="sys-bars ip-bars">
              {r.seasons.map((s) => (
                <li key={s.year}><span className="sys-bar-name">{s.label}</span>
                  <span className="sys-bar"><span style={{ width: `${(100 * s.triggered) / max}%`, background: s.year === r.worst?.year ? "#c2412e" : undefined }} /></span>
                  <b>{s.triggered}/{s.observed}{s.payout != null && s.triggered ? <small> · {fmt(s.payout)} đ</small> : null}</b></li>))}
            </ul>
          ) : <p className="doc-note">{t("Chưa thửa nào đủ dữ liệu radar để thử ngược — mở từng thửa trên bản đồ để radar đọc.", "No plot has enough radar data yet — open each plot on the map so radar reads it.")}</p>}
          <p className="doc-note">{r.note}</p>
        </>
      )}
    </section>
  );
}
