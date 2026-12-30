"use client";

/**
 * VIỆC ĐỒNG 7 NGÀY TỚI (24/12/2026, NGUOI_DUNG_MUON_GI.md mục 5: "app nhắc tôi việc cần làm tuần này") — trong Kế hoạch thửa.
 * Mỗi ngày: phun thuốc được / không / chỉ sáng sớm / chưa rõ, bón phân được / không / chưa rõ, có cần tưới. Quy tắc + ngưỡng ở
 * backend services/field_week.py — hiện lại dưới khối; lý do từng ô hiện bằng chữ (không chỉ trong title — rà mã PR #124).
 */
import { useCallback, useEffect, useState } from "react";
import { Sprout } from "lucide-react";
import { getFieldWeek, type FieldWeek as FW } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import SpeakButton from "@/components/SpeakButton";
import { downNote } from "@/lib/retry";
import { useServerPaused } from "@/lib/serverPaused";

export default function FieldWeek({ lat, lon }: { lat: number; lon: number }) {
  const { t, lang } = useLang();
  const paused = useServerPaused();      // vẽ lại khi phát hiện máy chủ bị đình chỉ / hoạt động lại
  const [d, setD] = useState<FW | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => {
    let live = true;
    setD(null); setFailed(false);
    getFieldWeek(lat, lon).then((x) => { if (live) setD(x); }).catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [lat, lon]);
  useEffect(() => load(), [load, lang]);
  const spray = { ok: ["Phun được", "Spray OK", "ok"], avoid: ["Đừng phun", "Don't spray", "bad"], cool: ["Phun sáng sớm", "Early only", "mid"],
                  unknown: ["Chưa rõ", "Unclear", "unk"] } as const;
  const fert = { ok: ["Bón được", "Fertilise OK", "ok"], avoid: ["Đừng bón", "Don't fertilise", "bad"], unknown: ["Chưa rõ", "Unclear", "unk"] } as const;
  const nf = (v: number) => v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN");
  const n = d?.n_days ?? d?.days.length ?? 7;
  return (
    <section className="plan-sec fw">
      <h4 className="plan-h"><Sprout size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(`Việc đồng ${n} ngày tới`, `Field work, next ${n} days`)}</h4>
      {failed ? (
        <p className="plan-note">{t(`Chưa tải được dự báo cho việc đồng (${downNote("vi", paused)}). `, `Could not load the field-work forecast (${downNote("en", paused)}). `)}
          <button type="button" className="bat-btn ghost" onClick={load}>{t("Thử lại", "Retry")}</button></p>
      ) : !d ? (
        <p className="plan-note" role="status">{t("Đang đọc dự báo 7 ngày của thửa…", "Reading the plot's 7-day forecast…")}</p>
      ) : !d.available ? <p className="plan-note">{d.message}</p> : (
        <>
          <ul className="fw-sum">{d.summary.map((s, i) => <li key={i}>{s}</li>)}</ul>
          {/* D15 (danh sách A–Z): nông dân, người lớn tuổi nghe dễ hơn đọc — đọc tóm tắt + việc từng ngày bằng giọng của máy. */}
          <div className="fw-speak">
            <SpeakButton lang={lang === "en" ? "en-GB" : "vi-VN"} text={[t(`Việc đồng ${n} ngày tới.`, `Field work, next ${n} days.`), ...d.summary,
              ...d.days.map((x) => `${x.label}: ${(spray[x.spray] ?? spray.unknown)[lang === "en" ? 1 : 0]}, ${(fert[x.fertilize] ?? fert.unknown)[lang === "en" ? 1 : 0]}.`)].join(" ")} />
          </div>
          <div className="fw-grid" role="table" aria-label={t("Việc đồng từng ngày", "Field work per day")}>
            {d.days.map((x) => {
              const s = spray[x.spray], f = fert[x.fertilize];
              return (
                <div key={x.date} className="fw-day" role="row">
                  <b role="rowheader">{x.label}</b>
                  <span role="cell" className="fw-rain">{x.precip_mm == null ? t("chưa có số mưa", "rain n/a") : x.precip_mm > 0 ? `${nf(x.precip_mm)} mm` : t("không mưa", "no rain")}
                    {x.tmax_c != null ? ` · ${Math.round(x.tmax_c)}°` : ""}</span>
                  <span role="cell" className={`fw-tag fw-${s[2]}`}>{t(s[0], s[1])}</span>
                  <span role="cell" className={`fw-tag fw-${f[2]}`}>{t(f[0], f[1])}</span>
                  {x.irrigate === true && <span role="cell" className="fw-tag fw-mid">{t("Nên tưới", "Water")}</span>}
                  {/* lý do hiện bằng chữ cho ngày không "được" — chạm, bàn phím, trình đọc màn hình đều đọc được */}
                  {(x.spray !== "ok" || x.fertilize !== "ok") && (
                    <small role="cell" className="fw-why">{[x.spray !== "ok" ? x.spray_why : "", x.fertilize !== "ok" ? x.fertilize_why : ""].filter(Boolean).join(" · ")}</small>
                  )}
                </div>
              );
            })}
          </div>
          {d.rules && (
            <p className="plan-note">{t(
              `Ngưỡng: mưa ≥ ${nf(d.rules.spray_rain_mm)} mm hôm đó hoặc hôm sau → không phun; ≥ ${nf(d.rules.hot_c)} °C → chỉ phun sáng sớm; 2 ngày mưa ≥ ${nf(d.rules.fertilize_rain_2d_mm)} mm → không bón; mưa ≥ ${nf(d.rules.harvest_rain_mm)} mm trong 3 ngày → gặt trước; mưa trừ bốc hơi 3 ngày < ${nf(d.rules.irrigate_balance_mm)} mm → tưới.`,
              `Thresholds: rain ≥ ${d.rules.spray_rain_mm} mm that day or the next → no spraying; ≥ ${d.rules.hot_c} °C → spray early only; ≥ ${d.rules.fertilize_rain_2d_mm} mm over 2 days → no fertiliser; ≥ ${d.rules.harvest_rain_mm} mm within 3 days → harvest first; rain minus evaporation over 3 days < ${d.rules.irrigate_balance_mm} mm → water.`)}</p>
          )}
          <p className="plan-note">{d.note}</p>
        </>
      )}
    </section>
  );
}
