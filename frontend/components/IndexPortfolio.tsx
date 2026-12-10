"use client";

/**
 * THỬ NGƯỢC CHỈ SỐ CHO CẢ DANH MỤC (12/12/2026, trong /chi-so-bao-hiem) — cùng ngưỡng RADAR ở biểu mẫu phía trên cho mọi thửa đã
 * lưu có lịch sử nước radar: mỗi mùa bao nhiêu thửa chạm ngưỡng, tiền phải chi, NĂM TỆ NHẤT, chi trả kỳ vọng mỗi năm. Backend
 * services/index_portfolio.py — chỉ đọc lịch sử nước đã có.
 * Rà mã PR #83: kết quả xoá khi đổi ngưỡng hoặc đổi tài khoản, trả lời của lượt cũ bị bỏ; số tiền sai báo lỗi như biểu mẫu
 * từng thửa; chế độ mưa ở trên chưa áp dụng cho cả danh mục thì nói thẳng; mọi thửa không thử ngược được đều có lý do.
 */
import { useEffect, useRef, useState } from "react";
import { Layers } from "lucide-react";
import { getIndexPortfolio, getToken, type IndexMode, type IndexPortfolio as Res } from "@/lib/api";
import { useLang } from "@/lib/i18n";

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
    window.addEventListener("tt-auth", sync);
    return () => window.removeEventListener("tt-auth", sync);
  }, []);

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
