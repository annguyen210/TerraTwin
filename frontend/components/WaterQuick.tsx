"use client";
/**
 * Điểm chặn 5 (26/12/2026): thửa mới đợi radar ~1–2 phút. Trong lúc đó hiện ngay những gì biết được trong vài giây —
 * radar có mù ở đây không, xếp hạng dễ ngập theo độ cao, báo chí / người dân báo đúng khu vực. Ghi rõ: chưa phải kết luận.
 */
import { useEffect, useState } from "react";
import { Zap } from "lucide-react";
import { getWaterQuick, type WaterQuick as WQ } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function WaterQuick({ lat, lon }: { lat: number; lon: number }) {
  const { t } = useLang();
  const [q, setQ] = useState<WQ | null>(null);
  useEffect(() => {
    let live = true;
    setQ(null);
    getWaterQuick(lat, lon).then((d) => { if (live) setQ(d); }).catch(() => { /* máy chủ cũ chưa có API → ẩn */ });
    return () => { live = false; };
  }, [lat, lon]);
  if (!q || (!q.blind && !q.context)) return null;
  return (
    <div className="wq" role="note" aria-live="polite">
      <p className="wq-head"><Zap size={15} strokeWidth={2} aria-hidden="true" className="ui-ic" /> <b>{t("Xem nhanh trong lúc chờ radar", "Quick look while the radar loads")}</b></p>
      {q.blind && <p className="wq-blind"><b>{q.blind.kind === "urban" ? t("Radar gần như mù ở đây (nhà cửa).", "Radar is nearly blind here (buildings).")
                                                                    : t("Radar gần như mù ở đây (tán cây dày).", "Radar is nearly blind here (dense canopy).")}</b> {q.blind.note}</p>}
      {q.context && <p className="wq-ctx">{q.context}</p>}
      <p className="wq-note">{q.note}{q.sources ? ` · ${t("Nguồn", "Sources")}: ${q.sources}` : ""}</p>
    </div>
  );
}
