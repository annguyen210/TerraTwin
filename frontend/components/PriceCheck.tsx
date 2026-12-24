"use client";

/**
 * GIÁ NÀY CÓ HỢP LÝ KHÔNG? (v1.29.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có").
 *
 * PriceBlock — trong ô kiểm tin rao: giá/m² máy đọc được từ chữ tin, đặt trên dải phân bố GIÁ RAO đất cùng cỡ cùng huyện
 * (153 291 tin đất thật 6–9/2025, backend services/price_ref.py). Giá thấp bất thường thì nối với chính những dấu hiệu vừa
 * tìm ở tin này (radar bác "không ngập", rủi ro giấy tờ) — trang rao bán cho xem giá, TerraTwin cho xem giá CẠNH lý do.
 * PriceRef — thẻ "Giá rao đất quanh đây" trên trang thửa (GET /api/price/at).
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { Tags } from "lucide-react";
import { priceAt, type PriceAt, type PriceBand, type PriceCompare } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const TONE: Record<string, string> = { very_low: "bad", low: "warn", typical: "ok", high: "warn", very_high: "bad" };

function money(v: number, en: boolean): string {
  if (v >= 1e6) {
    const s = v < 1e8 ? (v / 1e6).toFixed(1).replace(/\.0$/, "") : (v / 1e6).toFixed(0);
    return en ? `${s} million/m²` : `${s.replace(".", ",")} triệu/m²`;
  }
  return en ? `${(v / 1e3).toFixed(0)} thousand/m²` : `${(v / 1e3).toFixed(0)} nghìn/m²`;
}

/** Dải phân bố trên thang log: 10–90% nhạt, 25–75% đậm, vạch trung vị, chấm = giá trong tin. */
function Strip({ q, v, label, tone }: { q: number[]; v: number; label: string; tone: string }) {
  const { t, lang } = useLang();
  const en = lang === "en";
  const lo = Math.log(Math.min(q[0], v) / 1.25), hi = Math.log(Math.max(q[6], v) * 1.25);
  const x = (p: number) => `${(100 * (Math.log(p) - lo)) / (hi - lo)}%`;
  const w = (a: number, b: number) => `${(100 * (Math.log(b) - Math.log(a))) / (hi - lo)}%`;
  return (
    <div className="px-strip" role="img" aria-label={label}>
      <div className="px-track">
        <span className="px-outer" style={{ left: x(q[1]), width: w(q[1], q[5]) }} />
        <span className="px-mid" style={{ left: x(q[2]), width: w(q[2], q[4]) }} />
        <span className="px-median" style={{ left: x(q[3]) }} />
        <span className={`px-dot px-${tone}`} style={{ left: x(v) }} />
      </div>
      <div className="px-axis" aria-hidden="true">
        <span style={{ left: x(q[1]) }}>{money(q[1], en)}</span>
        <span style={{ left: x(q[3]) }}><b>{t("trung vị", "median")}</b> {money(q[3], en)}</span>
        <span style={{ left: x(q[5]) }}>{money(q[5], en)}</span>
      </div>
      <p className="px-legend" aria-hidden="true">
        <span className="px-k px-k-outer" />{t("10–90% số tin", "10–90% of listings")}
        <span className="px-k px-k-mid" />{t("25–75% số tin", "25–75% of listings")}
        <span className={`px-k px-k-dot px-${tone}`} />{t("tin này", "this listing")}
      </p>
    </div>
  );
}

export function PriceBlock({ p }: { p: PriceCompare }) {
  const { t } = useLang();
  const read = [p.read.price_said, p.read.area_said, p.read.ppm2_said].filter(Boolean) as string[];
  const tone = TONE[p.verdict] ?? "na";
  return (
    <section className="pr px" aria-labelledby="px-h">
      <h3 id="px-h"><Tags size={18} aria-hidden /> {t("Giá này so với khu vực", "This price vs the area")}</h3>
      {read.length > 0 && (
        <p className="px-read">{t("Máy đọc được trong tin: ", "Read from the listing: ")}{read.map((s, i) => <q key={i} className="pr-q">{s}</q>)}</p>
      )}
      <p className={p.available ? `px-msg px-msg-${tone}` : "doc-note"} role="status">{p.message}</p>
      {p.available && p.q && p.ppm2 != null && (
        <Strip q={p.q} v={p.ppm2} tone={tone} label={p.message} />
      )}
      {p.advice && <p className="px-advice"><b>{p.advice}</b></p>}
      {(p.linked?.length ?? 0) > 0 && (
        <div className="pr-item pr-high">
          <div className="pr-top"><span className="pr-sev">{t("Có thể vì sao rẻ", "Possible reasons it is cheap")}</span>
            <b>{t("Chính tin này đã có dấu hiệu:", "This listing already shows:")}</b></div>
          <ul className="px-why">{p.linked!.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </div>
      )}
      {p.assumed_note && <p className="doc-note">{p.assumed_note}</p>}
      {p.note && <p className="eu-src">{p.note}</p>}
    </section>
  );
}

/** Tổng tiền kiểu Việt: "2,4 tỷ", "850 triệu" (cùng quy tắc price_ref.total ở backend). */
function moneyTotal(v: number, en: boolean): string {
  if (v >= 1e9) { const s = (v / 1e9).toFixed(1).replace(/\.0$/, ""); return en ? `${s} billion VND` : `${s.replace(".", ",")} tỷ`; }
  return en ? `${Math.round(v / 1e6)} million VND` : `${Math.round(v / 1e6)} triệu`;
}

/** Ô tính (24/12/2026, KE_HOACH 2.2e): nhập diện tích → khoảng giá RAO thường gặp cho thửa cỡ đó ở huyện. Chọn đúng nhóm cỡ
 *  (≤ / > 1.000 m², như backend price_ref.estimate); thiếu nhóm thì dùng nhóm còn lại và nói rõ. KHÔNG phải định giá. */
function AreaEstimate({ bands }: { bands: PriceBand[] }) {
  const { t, lang } = useLang();
  const [raw, setRaw] = useState("");
  // Đọc số theo ngôn ngữ đang dùng (rà mã PR #122): vi "1.000,5" (chấm nghìn, phẩy thập phân), en "1,000.5" (ngược lại)
  const area = Number(lang === "en" ? raw.replace(/,/g, "") : raw.replace(/\./g, "").replace(",", "."));
  const ok = Number.isFinite(area) && area >= 10 && area <= 10_000_000;     // dữ liệu giá bỏ tin dưới 10 m²
  const want = area <= 1000 ? "nho" : "lon";
  const b = bands.find((x) => x.band === want);         // thiếu nhóm cỡ đúng → không ước (giá/m² cỡ khác chênh quá nhiều)
  const en = lang === "en";
  return (
    <div className="px-est">
      <label>{t("Thửa bạn định mua rộng bao nhiêu m²?", "How many m² is the plot you are looking at?")}
        <input className="bat-input" inputMode="decimal" value={raw} onChange={(e) => setRaw(e.target.value)} placeholder={t("vd 250", "e.g. 250")}
               aria-describedby="px-est-out" />
      </label>
      <p id="px-est-out" aria-live="polite">{ok && !b ? t(
        `Chưa đủ tin rao ${want === "lon" ? "đất > 1.000 m²" : "lô ≤ 1.000 m²"} ở khu vực này để ước — giá/m² của cỡ đất khác chênh nhiều nên không dùng thay.`,
        `Not enough listings for ${want === "lon" ? "land > 1,000 m²" : "plots ≤ 1,000 m²"} here to estimate — other sizes' per-m² prices differ too much.`)
        : ok && b ? (
        <>{t(`Đất ${area.toLocaleString("vi-VN")} m² ở đây thường được RAO khoảng `, `${area.toLocaleString("en-GB")} m² here is usually ADVERTISED at about `)}
          <b>{moneyTotal(b.p25 * area, en)} – {moneyTotal(b.p75 * area, en)}</b>{t(` (trung vị ${moneyTotal(b.p50 * area, en)})`, ` (median ${moneyTotal(b.p50 * area, en)})`)}
          <small> · {t("giá người bán tự đặt, chưa mặc cả — không phải định giá", "sellers' asking prices before haggling — not a valuation")}</small></>
      ) : raw ? t("Nhập diện tích từ 10 m² (vd 250 hoặc 1.200).", "Enter an area of at least 10 m² (e.g. 250 or 1,200).") : null}</p>
    </div>
  );
}

export function PriceRef({ lat, lon }: { lat: number; lon: number }) {
  const { t } = useLang();
  const [d, setD] = useState<PriceAt | null>(null);
  useEffect(() => {
    let live = true;
    setD(null);
    priceAt(lat, lon).then((x) => { if (live) setD(x); }).catch(() => { if (live) setD(null); });
    return () => { live = false; };
  }, [lat, lon]);
  if (!d) return null;
  return (
    <section className="lc2 px-ref" aria-labelledby="pxr-h">
      <h2 className="ph-h2" id="pxr-h"><Tags size={18} aria-hidden className="ui-ic" /> {t("Giá rao đất quanh đây", "Asking prices for land nearby")}</h2>
      {!d.available ? <p className="doc-note">{d.message}</p> : (
        <>
          <div className="pp-grid">
            {d.bands!.map((b) => (
              <div className="pp-cell" key={b.band}>
                <b>{b.median}</b>
                <span>{t(`trung vị · ${b.label}`, `median · ${b.label}`)}</span>
                <small>{t(`khoảng giữa ${b.range}`, `middle half ${b.range}`)}</small>
                <small>{b.level === "district"
                  ? t(`${b.n.toLocaleString("vi-VN")} tin ở huyện ${b.place} (cũ)`, `${b.n.toLocaleString("en-GB")} listings in ${b.place} district (former)`)
                  : t(`${b.n.toLocaleString("vi-VN")} tin cả tỉnh ${b.place}`, `${b.n.toLocaleString("en-GB")} listings in ${b.place} province`)}</small>
              </div>
            ))}
          </div>
          <AreaEstimate bands={d.bands!} />
          <p className="doc-note">{t("Có tin rao cụ thể? Dán vào thẻ “Kiểm tin rao” — TerraTwin đọc giá trong tin và đặt cạnh dải giá này, cùng lịch sử ngập và rủi ro giấy tờ.",
                                     "Have a specific listing? Paste it into the “Check a listing” tab — TerraTwin reads its price and places it on this range, next to the flood history and paperwork risks.")}</p>
          <p className="px-more"><Link href="/gia-dat">{t("Xem bản đồ giá rao × ngập cả nước →", "See the nationwide price × flooding map →")}</Link></p>
          <p className="eu-src">{d.note}</p>
        </>
      )}
    </section>
  );
}
