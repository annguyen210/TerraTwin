"use client";

/**
 * VIỆC ĐỒNG 7 NGÀY TỚI (24/12/2026, NGUOI_DUNG_MUON_GI.md mục 5: "app nhắc tôi việc cần làm tuần này") — trong Kế hoạch thửa.
 * Mỗi ngày: phun thuốc được / không / chỉ sáng sớm, bón phân được / không, có cần tưới. Quy tắc + ngưỡng ở backend
 * services/field_week.py, ghi lại dưới khối; dự báo không có gió nên câu nói rõ "chưa xét gió".
 */
import { useEffect, useState } from "react";
import { Sprout } from "lucide-react";
import { getFieldWeek, type FieldWeek as FW } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function FieldWeek({ lat, lon }: { lat: number; lon: number }) {
  const { t, lang } = useLang();
  const [d, setD] = useState<FW | null>(null);
  useEffect(() => {
    let live = true;
    setD(null);
    getFieldWeek(lat, lon).then((x) => { if (live) setD(x); }).catch(() => { if (live) setD(null); });
    return () => { live = false; };
  }, [lat, lon, lang]);
  if (!d) return null;
  const spray = { ok: ["Phun được", "Spray OK", "ok"], avoid: ["Đừng phun", "Don't spray", "bad"], cool: ["Phun sáng sớm", "Early only", "mid"] } as const;
  return (
    <section className="plan-sec fw">
      <h4 className="plan-h"><Sprout size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Việc đồng 7 ngày tới", "Field work, next 7 days")}</h4>
      {!d.available ? <p className="plan-note">{d.message}</p> : (
        <>
          <ul className="fw-sum">{d.summary.map((s, i) => <li key={i}>{s}</li>)}</ul>
          <div className="fw-grid" role="table" aria-label={t("Việc đồng từng ngày", "Field work per day")}>
            {d.days.map((x) => {
              const s = spray[x.spray];
              return (
                <div key={x.date} className="fw-day" role="row">
                  <b role="rowheader">{x.label}</b>
                  <span role="cell" className="fw-rain">{x.precip_mm > 0 ? `${x.precip_mm.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")} mm` : t("không mưa", "no rain")}{x.tmax_c != null ? ` · ${Math.round(x.tmax_c)}°` : ""}</span>
                  <span role="cell" className={`fw-tag fw-${s[2]}`} title={x.spray_why}>{t(s[0], s[1])}</span>
                  <span role="cell" className={`fw-tag fw-${x.fertilize === "ok" ? "ok" : "bad"}`} title={x.fertilize_why}>
                    {x.fertilize === "ok" ? t("Bón được", "Fertilise OK") : t("Đừng bón", "Don't fertilise")}</span>
                  {x.irrigate && <span role="cell" className="fw-tag fw-mid">{t("Nên tưới", "Water")}</span>}
                </div>
              );
            })}
          </div>
          <p className="plan-note">{d.note}</p>
        </>
      )}
    </section>
  );
}
