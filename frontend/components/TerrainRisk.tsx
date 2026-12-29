"use client";

/**
 * DỄ NGẬP THEO ĐỘ CAO — KÈM ĐỘ CHẮC CHẮN (v1.61.0). Mô hình v3 đã qua cổng (AUC 0,82, 13 tỉnh giữ riêng) xếp thửa trong 1 000+
 * điểm mẫu toàn quốc; dải mờ là khoảng 95 % do số điểm mẫu có hạn — Hessian của hàm mục tiêu tại trọng số đã chốt, đẩy qua
 * Jacobian của điểm số (ops/flood_susceptibility_uncertainty.py, đã đối chiếu bootstrap). Xếp hạng, không phải xác suất ngập.
 * Chỉ gọi API khi khối sắp hiện.
 */
import { useEffect, useRef, useState } from "react";
import { Mountain } from "lucide-react";
import { floodSusceptibility, type FloodSusceptibility } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function TerrainRisk({ lat, lon }: { lat: number; lon: number }) {
  const { t, lang } = useLang();
  const [r, setR] = useState<FloodSusceptibility | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [seen, setSeen] = useState(false);
  const box = useRef<HTMLElement>(null);
  const nf = (x: number) => x.toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 1 });

  useEffect(() => {
    if (seen || !box.current) return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } },
                                        { rootMargin: "300px" });
    io.observe(box.current);
    return () => io.disconnect();
  }, [seen]);

  useEffect(() => {
    if (!seen) return;
    let live = true;
    setR(null); setErr(null);
    floodSusceptibility(lat, lon).then((x) => { if (live) setR(x); }).catch((e) => { if (live) setErr((e as Error).message); });
    return () => { live = false; };
  }, [seen, lat, lon]);

  // thang: trái = dễ ngập nhất (nhóm 1 %), phải = khó ngập nhất (100 %)
  const pos = (p: number) => `${Math.min(100, Math.max(0, p))}%`;
  return (
    <section ref={box} className="tr-box" aria-labelledby="tr-h">
      <h3 id="tr-h"><Mountain size={18} aria-hidden="true" className="ui-ic" /> {t("Dễ ngập theo độ cao — và chắc đến đâu", "Water-prone by elevation — and how sure")}</h3>
      {!r && !err && <p className="ws-hint" role="status">{seen ? t("Đang đọc độ cao thửa…", "Reading the plot's elevation…") : ""}</p>}
      {err && <p className="ws-hint">{err}</p>}
      {r && (
        <>
          <div className="tr-head">
            <b className="tr-big">{t(`nhóm ${r.top_pct}%`, `top ${r.top_pct}%`)}</b>
            <span>{t("dễ có nước phủ nhất trong", "most water-prone of")} {r.n_ref.toLocaleString(lang === "en" ? "en-US" : "vi-VN")} {t("điểm mẫu toàn quốc", "nationwide sample points")}
              {r.elev_m != null && <> · {t("độ cao", "elevation")} {nf(r.elev_m)} m</>}</span>
          </div>
          <div className="tr-scale" role="img"
               aria-label={r.top_lo != null ? t(`Nhóm ${r.top_pct}%, khoảng 95% từ ${r.top_lo}% đến ${r.top_hi}%`, `Top ${r.top_pct}%, 95% range ${r.top_lo}% to ${r.top_hi}%`)
                                            : t(`Nhóm ${r.top_pct}%`, `Top ${r.top_pct}%`)}>
            {r.top_lo != null && r.top_hi != null &&
              <span className="tr-band" style={{ left: pos(r.top_lo), width: `max(4px, ${Math.max(0, r.top_hi - r.top_lo)}%)` }} />}
            <span className="tr-dot" style={{ left: pos(r.top_pct) }} />
          </div>
          <div className="tr-ends"><span>{t("dễ ngập nhất", "most prone")}</span><span>{t("khó ngập nhất", "least prone")}</span></div>
          <p className="tr-note">
            {r.top_lo != null
              ? t(`Khoảng 95 %: nhóm ${r.top_lo}–${r.top_hi}% — độ bất định do mô hình học từ ${r.n_train ?? "?"} điểm mẫu (tính bằng ma trận Hessian, đã đối chiếu bootstrap). `,
                  `95% range: top ${r.top_lo}–${r.top_hi}% — uncertainty from learning on ${r.n_train ?? "?"} sample points (Hessian-based, checked against bootstrap). `)
              : ""}
            {t(`Mô hình chỉ biết độ cao (AUC ${String(r.auc_test).replace(".", ",")} trên các tỉnh giữ riêng) — không biết đê, kênh, san lấp; lịch sử nước radar ở trên là số đo của chính thửa, đáng tin hơn.`,
               `The model only knows elevation (AUC ${r.auc_test} on held-out provinces) — not dykes, canals or fill; the radar water history above is this plot's own measurement and more reliable.`)}
          </p>
        </>
      )}
    </section>
  );
}
