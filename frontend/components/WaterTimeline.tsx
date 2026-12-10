"use client";

/**
 * DÒNG THỜI GIAN NƯỚC RADAR CỦA 2–4 THỬA (11/12/2026, trang /so-sanh). Mỗi thửa một hàng, mỗi năm một cột; mỗi chấm là một
 * đợt nước radar Sentinel-1 (màu theo mức phủ thửa). Chỉ đọc bộ nhớ đệm (/api/water/summary) — thửa chưa đọc radar ghi rõ
 * "chưa đọc", không vẽ thành "không có nước".
 */
import { useEffect, useMemo, useState } from "react";
import { waterSummary, type WaterSummary } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const COVER: Record<string, string> = { "≥50%": "#1d5e87", "25–50%": "#3d8fc4", "10–25%": "#8cc3e6" };

export default function WaterTimeline({ cols }: { cols: { name: string; lat: number; lon: number }[] }) {
  const { t } = useLang();
  const [items, setItems] = useState<WaterSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const key = cols.map((c) => `${c.lat.toFixed(5)},${c.lon.toFixed(5)}`).join(";");

  useEffect(() => {
    let live = true;
    setItems(null); setErr(null);
    waterSummary(cols).then((r) => { if (live) setItems(r.enabled ? r.items : []); }).catch((e) => { if (live) setErr((e as Error).message); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const years = useMemo(() => {
    const now = new Date().getFullYear();
    return Array.from({ length: now - 2017 + 1 }, (_, i) => 2017 + i);
  }, []);

  if (err) return null;
  if (!items) return <p className="ws-hint">{t("Đang tải lịch sử nước của các thửa…", "Loading the plots' water history…")}</p>;
  if (!items.length) return null;
  return (
    <section className="wt-box" aria-label={t("Dòng thời gian nước radar của các thửa", "Radar water timeline of the plots")}>
      <h2>{t("Lịch sử nước radar, đặt cạnh nhau", "Radar water history, side by side")}</h2>
      <div className="wt-grid" style={{ gridTemplateColumns: `minmax(120px, 1.4fr) repeat(${years.length}, minmax(26px, 1fr))` }}>
        <span className="wt-corner" />
        {years.map((y) => <span key={y} className="wt-year">{String(y).slice(2)}</span>)}
        {cols.map((c, i) => {
          const it = items[i];
          const read = it?.cached && it.available;
          const byYear = new Map<number, { cover: string; start: string }[]>();
          for (const e of it?.events ?? []) {
            const y = Number(e.start.slice(0, 4));
            byYear.set(y, [...(byYear.get(y) ?? []), { cover: e.cover ?? "10–25%", start: e.start }]);
          }
          return (
            <div key={c.name + i} className="wt-row" role="row">
              <span className="wt-name" role="rowheader">{c.name}
                <small>{!it?.cached ? t("chưa đọc radar", "radar not read") : !it.available ? t("radar không dựng được", "radar unavailable")
                  : t(`${it.n_events ?? 0} đợt từ ${(it.first ?? "").slice(0, 4)}`, `${it.n_events ?? 0} events since ${(it.first ?? "").slice(0, 4)}`)}</small></span>
              {years.map((y) => {
                const ev = byYear.get(y) ?? [];
                return (
                  <span key={y} className={`wt-cell${read ? "" : " wt-unread"}`} title={ev.map((e) => `${e.start} · ${e.cover}`).join("\n") || undefined}>
                    {ev.slice(0, 4).map((e, k) => <i key={k} style={{ background: COVER[e.cover] ?? COVER["10–25%"] }} aria-label={`${e.start} ${e.cover}`} />)}
                  </span>
                );
              })}
            </div>
          );
        })}
      </div>
      <p className="pd-legend">
        {Object.entries(COVER).map(([k, v]) => <span key={k}><i className="pd-dot" style={{ background: v }} aria-hidden="true" />{t(`phủ ${k} thửa`, `${k} of plot`)}</span>)}
        <span>{t("ô gạch chéo: thửa chưa đọc radar", "hatched cell: radar not read")}</span>
      </p>
      <p className="doc-note">{t("Mỗi chấm là một đợt nước radar Sentinel-1 đo được (nhìn xuyên mây), không phải dự báo. Ở ruộng lúa, đợt nước có thể là nước cho vào ruộng đầu vụ. Ảnh 6–12 ngày một lần nên đợt ngắn có thể lọt.",
                                 "Each dot is a measured Sentinel-1 radar water event (sees through cloud), not a forecast. On rice fields it may be season-start irrigation. Images every 6–12 days, so short events can be missed.")}</p>
    </section>
  );
}
