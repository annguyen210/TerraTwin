"use client";
/**
 * v1.49.0 — CANH ĐẤT TỪ XA (luồng 3). Cột mỗi năm 2018–2025 = thửa đổi khác nhiều hơn bao nhiêu % đất trong 0,6 km (AlphaEarth,
 * 1 − cos giữa vectơ hai năm liền), vạch P90 = ngưỡng "bất thường"; thay đổi 60 ngày gần nhất so cùng kỳ năm trước (Sentinel-2
 * NDVI/NDBI). Thửa đã lưu + bật cảnh báo thì lượt rà soát tự kiểm lại mỗi 30 ngày và báo khi đổi khác bất thường.
 */
import { useEffect, useState } from "react";
import { Satellite, TreeDeciduous, Building2, Sprout, Minus } from "lucide-react";
import { getLandChange, type LandWatchResult } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { Skeleton } from "@/components/FeatureHero";

const REC = { built: Building2, cleared: TreeDeciduous, greener: Sprout, stable: Minus } as const;

export default function LandWatch({ lat, lon }: { lat: number; lon: number }) {
  const { t } = useLang();
  const [d, setD] = useState<LandWatchResult | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    let live = true;
    setD(null); setErr(false);
    getLandChange(lat, lon).then((x) => { if (live) setD(x); }).catch(() => { if (live) setErr(true); });
    return () => { live = false; };
  }, [lat, lon]);

  const y = d?.yearly;
  const r = d?.recent;
  const R = r?.label ? REC[r.label] : null;
  return (
    <section className="lc2 lw">
      <h2 className="ph-h2"><Satellite size={18} aria-hidden="true" className="ui-ic" /> {t("Canh đất từ xa", "Remote land watch")}</h2>
      {!d && !err && (<>
        <Skeleton lines={3} label={t("Đang so ảnh vệ tinh 9 năm của thửa với đất xung quanh", "Comparing 9 years of satellite imagery with surrounding land")} />
        <p className="lw-wait">{t("Đang so ảnh vệ tinh 9 năm của thửa với đất xung quanh… (lần đầu ~20–40 giây)",
                                  "Comparing 9 years of satellite imagery of the plot with surrounding land… (first time ~20–40 s)")}</p></>)}
      {err && <p className="lw-wait">{t("Chưa tải được — thử lại sau.", "Couldn't load — try later.")}</p>}
      {d && (
        <>
          <p className={`lw-head${d.alert ? " alert" : ""}`}>{d.headline}</p>
          {y && y.years.length > 0 && (
            <>
            {/* rà mã PR #144: chữ thay thế đầy đủ cho trình đọc màn hình — mỗi năm một dòng, không chỉ dựa vào màu / title */}
            <ul className="sr-only">{y.years.map((x) => (
              <li key={x.year}>{t(`Năm ${x.year}: thửa đổi khác nhiều hơn ${Math.round(x.pct)}% đất xung quanh${x.unusual ? " — bất thường" : ""}.`,
                                  `${x.year}: the plot changed more than ${Math.round(x.pct)}% of nearby land${x.unusual ? " — unusual" : ""}.`)}</li>))}</ul>
            <div className="lw-chart" aria-hidden="true">
              <div className="lw-plot">
              <span className="lw-p90"><i>P90</i></span>
              {y.years.map((x) => (
                <div key={x.year} className={`lw-col${x.unusual ? " hot" : ""}`} title={t(`${x.year}: đổi khác nhiều hơn ${Math.round(x.pct)}% đất quanh`, `${x.year}: changed more than ${Math.round(x.pct)}% of nearby land`)}>
                  <span className="lw-bar" style={{ height: `${Math.max(3, x.pct)}%` }} />
                  <small>{String(x.year).slice(2)}</small>
                </div>
              ))}
              </div>
            </div>
            </>
          )}
          {r && (
            <p className={`lw-recent ${r.label ?? "na"}`}>{R && <R size={16} aria-hidden="true" />} <b>{t("60 ngày gần nhất:", "Last 60 days:")}</b> {r.text}
              {r.d_ndvi != null && <small> (ΔNDVI {r.d_ndvi > 0 ? "+" : ""}{r.d_ndvi} · ΔNDBI {r.d_ndbi! > 0 ? "+" : ""}{r.d_ndbi})</small>}</p>
          )}
          <p className="lw-watch">{t("Lưu thửa và bật chuông cảnh báo: TerraTwin tự kiểm lại mỗi 30 ngày và báo khi đất đổi khác bất thường.",
                                     "Save the plot and turn its alerts on: TerraTwin re-checks every 30 days and alerts you on unusual change.")}</p>
          <p className="eu-src">{d.method} {d.note} {d.attribution}</p>
        </>
      )}
    </section>
  );
}
