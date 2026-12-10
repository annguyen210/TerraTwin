"use client";

/**
 * THỬ NGƯỢC CHỈ SỐ CHO CẢ DANH MỤC (12/12/2026, trong /chi-so-bao-hiem) — cùng ngưỡng ở biểu mẫu phía trên cho mọi thửa đã lưu có
 * lịch sử nước radar: mỗi mùa bao nhiêu thửa chạm ngưỡng, tiền phải chi, NĂM TỆ NHẤT, chi trả kỳ vọng mỗi năm. Backend
 * services/index_portfolio.py — chỉ đọc lịch sử nước đã có.
 */
import { useEffect, useState } from "react";
import { Layers } from "lucide-react";
import { getIndexPortfolio, getToken, type IndexPortfolio as Res } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function IndexPortfolio({ cover, minScenes, months, sumInsured, excludeCrop }:
  { cover: string; minScenes: number; months: number[]; sumInsured: number | null; excludeCrop: boolean }) {
  const { t, lang } = useLang();
  const [r, setR] = useState<Res | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const fmt = (v: number) => v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN");

  // đăng nhập chưa: kiểm SAU khi trang chạy ở trình duyệt (kiểm lúc vẽ thì bản máy chủ và trình duyệt lệch nhau)
  const [authed, setAuthed] = useState<boolean | null>(null);
  useEffect(() => {
    const sync = () => setAuthed(!!getToken());
    sync();
    window.addEventListener("tt-auth", sync);
    return () => window.removeEventListener("tt-auth", sync);
  }, []);
  if (authed === false) {
    return <section className="bat-card"><h2><Layers size={20} aria-hidden="true" className="ui-ic" /> {t("Cả danh mục của bạn", "Your whole portfolio")}</h2>
      <p className="doc-note">{t("Đăng nhập và lưu các thửa để thử ngược cùng một ngưỡng cho cả danh mục — năm nào phải chi bao nhiêu thửa, năm tệ nhất.",
                                 "Sign in and save plots to backtest one trigger across your portfolio — how many plots pay out each year, the worst year.")}</p></section>;
  }

  async function run() {
    setBusy(true); setErr(null); setR(null);
    try {
      setR(await getIndexPortfolio({ cover, minScenes, months, sumInsured, excludeCrop }));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const max = Math.max(1, ...(r?.seasons ?? []).map((s) => s.triggered));

  return (
    <section className="bat-card" aria-live="polite">
      <h2><Layers size={20} aria-hidden="true" className="ui-ic" /> {t("Cả danh mục của bạn", "Your whole portfolio")}</h2>
      <p className="ws-hint">{t("Cùng ngưỡng ở trên (mức phủ, số lần thấy nước, tháng, số tiền, bỏ đợt trùng đầu vụ) cho mọi thửa đã lưu có lịch sử radar.",
                                "The same trigger as above (cover, detections, months, sum, exclusion) for every saved plot with a radar history.")}</p>
      <button className="bat-btn" onClick={run} disabled={busy}>{busy ? t("Đang thử ngược cả danh mục…", "Backtesting the portfolio…") : t("Thử ngược cả danh mục", "Backtest the portfolio")}</button>
      {err && <p className="bat-err">{err}</p>}
      {r && (
        <>
          <div className="bat-tiles rp-tiles">
            <div><b>{r.evaluated}/{r.n_plots}</b><span>{t(`thửa thử ngược được · ${r.unread} chưa đọc radar · ${r.blind} radar không thấy nước`, `plots backtested · ${r.unread} radar not read · ${r.blind} radar-blind`)}</span></div>
            {r.worst && <div><b>{r.worst.label}</b><span>{t(`năm tệ nhất: ${r.worst.triggered}/${r.worst.observed} thửa chạm ngưỡng`, `worst year: ${r.worst.triggered}/${r.worst.observed} plots triggered`)}{r.worst.payout != null ? ` · ${fmt(r.worst.payout)} đ` : ""}</span></div>}
            {r.expected_payout_per_year != null && <div><b>{fmt(r.expected_payout_per_year)} đ</b><span>{t(`chi trả kỳ vọng mỗi năm (phí thuần) trên tổng ${fmt(r.total_insured ?? 0)} đ bảo hiểm`, `expected payout per year (pure premium) on ${fmt(r.total_insured ?? 0)} VND insured`)}</span></div>}
            {r.crop_warning_plots > 0 && <div><b>{r.crop_warning_plots}</b><span>{t("thửa có năm chạm ngưỡng chỉ nhờ đợt trùng đầu vụ — rủi ro cơ sở", "plots triggering only via season-start water — basis risk")}</span></div>}
          </div>
          {r.seasons.length > 0 ? (
            <ul className="sys-bars ip-bars">
              {r.seasons.map((s) => (
                <li key={s.label}><span className="sys-bar-name">{s.label}</span>
                  <span className="sys-bar"><span style={{ width: `${(100 * s.triggered) / max}%`, background: s.label === r.worst?.label ? "#c2412e" : undefined }} /></span>
                  <b>{s.triggered}/{s.observed}{s.payout != null && s.triggered ? <small> · {fmt(s.payout)} đ</small> : null}</b></li>))}
            </ul>
          ) : <p className="doc-note">{t("Chưa thửa nào đủ dữ liệu radar để thử ngược — mở từng thửa trên bản đồ để radar đọc.", "No plot has enough radar data yet — open each plot on the map so radar reads it.")}</p>}
          <p className="doc-note">{r.note}</p>
        </>
      )}
    </section>
  );
}
