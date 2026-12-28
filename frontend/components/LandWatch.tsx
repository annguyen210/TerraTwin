"use client";
/**
 * v1.49.0 — CANH ĐẤT TỪ XA (luồng 3). Cột mỗi năm 2018–2025 = thửa đổi khác nhiều hơn bao nhiêu % đất trong 0,6 km (AlphaEarth,
 * 1 − cos giữa vectơ hai năm liền), vạch P90 = ngưỡng "bất thường"; thay đổi 60 ngày gần nhất so cùng kỳ năm trước (Sentinel-2
 * NDVI/NDBI). Thửa đã lưu + bật cảnh báo thì lượt rà soát tự kiểm lại mỗi 30 ngày và báo khi đổi khác bất thường.
 */
import { useEffect, useState } from "react";
import { Satellite, TreeDeciduous, Building2, Sprout, Minus, ShieldCheck } from "lucide-react";
import { getLandChange, type LandWatchResult } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { Skeleton } from "@/components/FeatureHero";

const REC = { built: Building2, cleared: TreeDeciduous, greener: Sprout, stable: Minus } as const;

/** Vòng số đo: cung = tỉ lệ, số to ở giữa. */
function Ring({ pct, tone, big, label }: { pct: number; tone: "ok" | "bad"; big: string; label: string }) {
  const c = 2 * Math.PI * 26, p = Math.max(0, Math.min(100, pct));
  return (
    <figure className={`lw-ring ${tone}`}>
      <svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="26" className="bg" />
        <circle cx="32" cy="32" r="26" className="fg" strokeDasharray={`${(p / 100) * c} ${c}`} /></svg>
      <figcaption><b>{big}</b><small>{label}</small></figcaption>
    </figure>
  );
}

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
        <Skeleton lines={3} label={t("Đang so ảnh vệ tinh 9 năm của thửa với đất xung quanh (lần đầu ~20–40 giây)", "Comparing 9 years of satellite imagery with surrounding land (first time ~20–40 s)")} /></>)}
      {err && <p className="lw-wait">{t("Chưa tải được — thử lại sau.", "Couldn't load — try later.")}</p>}
      {d && (
        <>
          <p className={`lw-head${d.alert ? " alert" : ""}`}>{d.headline}</p>
          {d.alert_blocked && <p className="lw-blocked">{d.alert_blocked === "crop" && d.accuracy?.crop_threshold
            ? t(`Thửa ruộng: đổi khác năm nay chưa vượt ngưỡng riêng cho ruộng (P${d.accuracy.crop_threshold.T}) — luân canh, đổi cây trồng thường dừng ở mức này, nên chưa gửi cảnh báo.`,
                `Cropland: this year's change is below the cropland threshold (P${d.accuracy.crop_threshold.T}) — crop rotation usually stays below it, so no alert yet.`)
            : d.alert_blocked === "crop"
            ? t(`Thửa ruộng: đổi khác trên ruộng hay do đổi cây trồng / luân canh — đo được báo nhầm ${Math.round(100 * (d.accuracy?.by_class?.crop?.rate ?? 0.15))} %, nên TerraTwin hiện nhưng không tự gửi cảnh báo.`,
                `Cropland: changes on fields are often crop rotation — measured ${Math.round(100 * (d.accuracy?.by_class?.crop?.rate ?? 0.15))} % false alarms, so TerraTwin shows it but does not auto-alert.`)
            : d.alert_blocked === "unknown"
            ? t("Chưa đọc được loại đất của thửa (máy chủ bản đồ không trả lời) — chưa gửi cảnh báo, lượt rà soát sẽ thử lại sớm.",
                "Couldn't read the plot's land type (map server didn't answer) — no alert sent yet, the next sweep retries soon.")
            : d.alert_blocked === "mixed"
            ? t("Thửa nhiều loại đất xen nhau — độ chính xác chưa đo cho đất hỗn hợp, nên hiện, không tự gửi cảnh báo.",
                "Mixed land types — accuracy isn't measured for mixed land, so it's shown, no auto-alert.")
            : t("Loại đất của thửa chưa được đo độ chính xác — hiện, không tự gửi cảnh báo.", "This land type isn't measured yet — shown, no auto-alert.")}</p>}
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
          {/* v1.56.0 — độ chính xác ĐÃ ĐO (cổng đăng ký trước, nhãn độc lập Hansen GFC) thay đoạn giải thích */}
          {d.accuracy?.yearly?.passed && d.accuracy.yearly.recall != null && (
            <div className="lw-acc" title={t(`Đo ${d.accuracy.yearly.run_at?.slice(0, 10) ?? ""} trên ca có nhãn ${d.accuracy.yearly.labels ?? ""}; âm tính là rừng ổn định — chưa đo trên ruộng, khu dân cư.`,
                                              `Measured ${d.accuracy.yearly.run_at?.slice(0, 10) ?? ""} on cases labelled by ${d.accuracy.yearly.labels ?? ""}; negatives are stable forest — not yet measured on farmland or towns.`)}>
              <Ring pct={d.accuracy.yearly.recall * 100} tone="ok" big={`${Math.round(d.accuracy.yearly.recall * 100)}%`}
                    label={t(`bắt được vụ mất cây thật (${d.accuracy.yearly.hits}/${d.accuracy.yearly.n_pos})`, `real tree-loss events caught (${d.accuracy.yearly.hits}/${d.accuracy.yearly.n_pos})`)} />
              <Ring pct={(d.accuracy.yearly.false_alarm_per_year ?? 0) * 100} tone="bad" big={`${((d.accuracy.yearly.false_alarm_per_year ?? 0) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`}
                    label={t(`báo nhầm mỗi năm (${d.accuracy.yearly.false_alarms}/${d.accuracy.yearly.neg_years})`, `false alarms per year (${d.accuracy.yearly.false_alarms}/${d.accuracy.yearly.neg_years})`)} />
              {(() => {
                // v1.58.0 — thửa ruộng / khu dân cư: thêm vòng báo nhầm ĐO RIÊNG cho loại đất đó (WorldCover 2020+2021)
                const pc = d.accuracy?.plot_class, bc = pc ? d.accuracy?.by_class?.[pc] : undefined;
                const ct = pc === "crop" ? d.accuracy?.crop_threshold : null;
                // v1.59.0 — ruộng đã có ngưỡng RIÊNG đạt cổng: hiện báo nhầm ĐO ở ngưỡng đó (thay cho số ở P90)
                // v1.60.0 — thêm ĐỘ NHẠY đã đo trên ruộng bị san lấp / xây mới (nhãn Impact Observatory theo năm)
                const cs = pc === "crop" ? d.accuracy?.crop_sensitivity : null;
                if (ct) return (
                  <>
                    <Ring pct={ct.rate * 100} tone="ok" big={`${(ct.rate * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`}
                          label={t(`báo nhầm trên ruộng ở ngưỡng riêng P${ct.T} (${ct.false_alarms}/${ct.read}) — tự báo`, `false alarms on cropland at its own P${ct.T} threshold (${ct.false_alarms}/${ct.read}) — auto-alert`)} />
                    {cs && <Ring pct={cs.recall * 100} tone={cs.passed ? "ok" : "bad"} big={`${Math.round(cs.recall * 100)}%`}
                                 label={t(`ruộng bị san lấp / xây có tín hiệu vượt ngưỡng (${cs.hits}/${cs.n})`, `filled / built-over fields above the threshold (${cs.hits}/${cs.n})`)} />}
                    {cs && !cs.passed && (
                      <p className="lw-blocked lw-span">{t(
                        `Đừng chỉ chờ cảnh báo: đo trên ${cs.n} thửa ruộng bị san lấp / xây ở 8 vùng ven đô, tín hiệu vệ tinh chỉ vượt ngưỡng ruộng ở ${cs.hits} ca, kể cả khi xét rộng 3 năm quanh lúc xây — cảnh báo thật chỉ bắt bằng hoặc ít hơn. Nên có người xem đất tận nơi mỗi mùa, hoặc gửi ảnh chụp hiện trường để lưu bằng chứng.`,
                        `Don't rely on alerts alone: on ${cs.n} filled / built-over fields in 8 peri-urban areas, the satellite signal crossed the cropland threshold in only ${cs.hits}, even over a 3-year window around construction — real alerts catch that many or fewer. Have someone check the land in person each season, or send on-site photos as evidence.`)}</p>
                    )}
                  </>
                );
                if (!bc) return null;
                return <Ring pct={bc.rate * 100} tone="bad" big={`${Math.round(bc.rate * 100)}%`}
                             label={pc === "crop" ? t(`báo nhầm trên ruộng (${bc.false_alarms}/${bc.read}) — ${bc.passed ? "tự báo" : "không tự báo"}`, `false alarms on cropland (${bc.false_alarms}/${bc.read}) — ${bc.passed ? "auto-alert" : "no auto-alert"}`)
                                                  : t(`báo nhầm ở khu dân cư (${bc.false_alarms}/${bc.read})`, `false alarms in built-up areas (${bc.false_alarms}/${bc.read})`)} />;
              })()}
              <p className="lw-acc-src"><ShieldCheck size={14} aria-hidden="true" /> {t("Đo độc lập, đăng ký trước — Hansen GFC, ESA WorldCover, Impact Observatory", "Independently measured, pre-registered — Hansen GFC, ESA WorldCover, Impact Observatory")}</p>
            </div>
          )}
          {r && (
            <p className={`lw-recent ${r.label ?? "na"}`} title={r.d_ndvi != null ? `ΔNDVI ${r.d_ndvi} · ΔNDBI ${r.d_ndbi}` : undefined}>{R && <R size={16} aria-hidden="true" />} <b>{t("60 ngày:", "60 days:")}</b> {r.text}
              <em className="lw-unmeasured">{t("chưa đo · không tự báo", "not measured · no auto-alert")}</em></p>
          )}
          <p className="eu-src" title={`${d.method} ${d.note}`}>{d.attribution}</p>
        </>
      )}
    </section>
  );
}
