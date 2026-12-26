"use client";
/**
 * v1.47.0 — PHIẾU KIỂM ĐẤT 30 GIÂY. Kết luận trước (dừng lại / cần kiểm / chưa thấy bất lợi), cờ theo 6 mặt có nguồn, thanh giá
 * P5–P95 của tin cùng loại cùng huyện với vạch giá rao + trung vị để trả giá, 3 câu phải hỏi người bán. Toàn bộ số do máy chủ
 * tính (services/land_card.py); ở đây chỉ vẽ. Không phải lời khuyên mua.
 */
import { useState } from "react";
import { BadgeCheck, CircleAlert, Copy, FileText, Gavel, Landmark, MapPin, Megaphone, OctagonAlert, Scale, Waves } from "lucide-react";
import type { LandCard as LC, LandFlag } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const ICON = { place: MapPin, flood: Waves, price: Scale, paper: FileText, zoning: Landmark, hype: Megaphone } as const;

function fmtM2(v: number, en: boolean) {
  return v >= 1e6 ? `${(v / 1e6).toLocaleString(en ? "en-GB" : "vi-VN", { maximumFractionDigits: 1 })} ${en ? "M" : "tr"}`
                  : `${Math.round(v / 1e3)}k`;
}
function fmtTotal(v: number, en: boolean) {
  return v >= 1e9 ? `${(v / 1e9).toLocaleString(en ? "en-GB" : "vi-VN", { maximumFractionDigits: 2 })} ${en ? "bn" : "tỷ"}`
                  : `${Math.round(v / 1e6).toLocaleString(en ? "en-GB" : "vi-VN")} ${en ? "M" : "triệu"}`;
}

const LV = { red: ["cờ đỏ", "red flag"], amber: ["cờ vàng", "amber flag"], green: ["ổn", "ok"] } as const;

function Flag({ f }: { f: LandFlag }) {
  const { lang } = useLang();
  const [open, setOpen] = useState(false);
  const I = ICON[f.area];
  return (
    <li className={`lcd-flag ${f.level}`}>
      <button type="button" className="lcd-flag-btn" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <span className="lcd-flag-ic" aria-hidden="true"><I size={16} strokeWidth={2} /></span>
        <span className="lcd-flag-txt"><small>{f.area_label} · <em className={`lcd-lv ${f.level}`}>{LV[f.level][lang === "en" ? 1 : 0]}</em></small><b>{f.title}</b></span>
        <span className={`lcd-dot ${f.level}`} aria-hidden="true" />
      </button>
      {open && <p className="lcd-why">{f.why}{f.source && <small> · {f.source}</small>}</p>}
    </li>
  );
}

/** Vạch sát mép thanh: neo nhãn vào trong để không bị khung thẻ cắt (rà mã PR #142). */
const edge = (p: number) => (p < 14 ? " el" : p > 86 ? " er" : "");

export default function LandCard({ c }: { c: LC }) {
  const { t, lang } = useLang();
  const en = lang === "en";
  const [copied, setCopied] = useState(false);
  const S = c.signal === "stop" ? OctagonAlert : c.signal === "check" ? CircleAlert : BadgeCheck;
  const n = c.negotiate;
  // Thanh giá: trục P5 → P95 (kéo dài nếu giá rao nằm ngoài), vùng P25–P75, vạch trung vị + giá rao.
  let bar: { pos: (v: number) => number } | null = null;
  if (n) {
    const lo = Math.min(n.q[0], n.ask_ppm2) * 0.95, hi = Math.max(n.q[6], n.ask_ppm2) * 1.05;
    bar = { pos: (v: number) => Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100)) };
  }
  async function copyQs() {
    try {
      await navigator.clipboard.writeText(c.questions.map((q, i) => `${i + 1}. ${q}`).join("\n"));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch { /* trình duyệt chặn chép */ }
  }
  return (
    <section className={`lcd lcd-${c.signal}`} aria-label={t("Phiếu kiểm đất", "Land check card")}>
      <header className="lcd-head">
        <span className="lcd-sig" aria-hidden="true"><S size={26} strokeWidth={2} /></span>
        <div className="lcd-head-txt">
          <p className="lcd-eyebrow">{t("Phiếu kiểm đất", "Land check card")}</p>
          <h3 className="lcd-title">{c.title}</h3>
          <p className="lcd-sub">{c.subtitle}</p>
        </div>
        {c.coverage.pct != null && (
          <div className="lcd-cov" style={{ ["--p" as string]: `${c.coverage.pct}%` }}
               title={t("Phần câu trong tin kiểm được bằng số đo", "Share of listing claims checked against data")}>
            <b>{c.coverage.pct}%</b><small>{t("kiểm được", "checked")}</small>
          </div>
        )}
      </header>

      {c.flags.length > 0 && <ul className="lcd-flags">{c.flags.map((f, i) => <Flag key={i} f={f} />)}</ul>}

      {n && bar && (
        <div className="lcd-neg">
          <p className="lcd-h"><Gavel size={16} strokeWidth={2} aria-hidden="true" /> {n.stance === "negotiate" ? t("Trả giá có căn cứ", "Negotiate with evidence")
            : n.stance === "too_cheap" ? t("Rẻ bất thường — tìm lý do", "Unusually cheap — find out why") : t("Giá so với khu vực", "Price vs the area")}</p>
          <div className="lcd-bar" role="img" aria-label={n.message}>
            <span className="lcd-iqr" style={{ left: `${bar.pos(n.p25)}%`, width: `${bar.pos(n.p75) - bar.pos(n.p25)}%` }} />
            <span className={`lcd-mk med${edge(bar.pos(n.p50))}`} style={{ left: `${bar.pos(n.p50)}%` }}><i>{t("trung vị", "median")} {fmtM2(n.p50, en)}</i></span>
            <span className={`lcd-mk ask ${n.stance}${edge(bar.pos(n.ask_ppm2))}`} style={{ left: `${bar.pos(n.ask_ppm2)}%` }}><i>{t("giá rao", "asking")} {fmtM2(n.ask_ppm2, en)}</i></span>
          </div>
          <p className="lcd-bar-cap">{t(`${n.n} tin ${n.band_label} ở ${n.place} · vùng đậm = 50% tin ở giữa (P25–P75) · đồng/m²`,
                                       `${n.n} listings, ${n.band_label}, ${n.place} · dark band = middle 50% (P25–P75) · VND/m²`)}</p>
          <p className="lcd-msg">{n.message}</p>
          {n.stance === "negotiate" && n.anchor_total != null && n.ask_total != null && n.range_total && (
            <div className="lcd-tot">
              <span><small>{t("Giá rao", "Asking")}</small><b>{fmtTotal(n.ask_total, en)}</b></span>
              <span className="go"><small>{t("Mở đầu trả", "Open at")}</small><b>{fmtTotal(n.anchor_total, en)}</b></span>
              <span><small>{t("Mặt bằng", "Typical")}</small><b>{fmtTotal(n.range_total[0], en)} – {fmtTotal(n.range_total[1], en)}</b></span>
            </div>
          )}
          {n.reasons.length > 0 && n.stance !== "too_cheap" && (
            <p className="lcd-reasons"><b>{t("Lý do để trả giá:", "Reasons to negotiate:")}</b> {n.reasons.join(" · ")}</p>
          )}
          <p className="lcd-note">{n.note}</p>
        </div>
      )}

      {c.questions.length > 0 && (
        <div className="lcd-qs">
          <p className="lcd-h">{t("Câu phải hỏi người bán", "Questions to ask the seller")}
            <button type="button" className="lcd-copy" onClick={copyQs}><Copy size={14} aria-hidden="true" /> {copied ? t("Đã chép", "Copied") : t("Chép", "Copy")}</button></p>
          <ol>{c.questions.map((q, i) => <li key={i}>{q}</li>)}</ol>
        </div>
      )}
      <p className="lcd-foot">{c.note}</p>
    </section>
  );
}
