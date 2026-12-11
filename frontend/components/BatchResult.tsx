"use client";
/**
 * BẢNG KẾT QUẢ THẨM ĐỊNH DANH MỤC — dùng chung cho /batch (lượt thật + kết quả mẫu) và /bao-cao (báo cáo in, 6/12/2026).
 */
import Link from "next/link";
import dynamic from "next/dynamic";
import { useCallback, useMemo } from "react";
import type { BatchRow, BatchSummary, PortfolioConcentration } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { badgeBg, levelOf } from "@/lib/riskScale";

// Bản đồ kết quả (10/12/2026) — cùng thành phần với bảng điều khiển danh mục; maplibre chỉ nạp ở trình duyệt
const PortfolioMap = dynamic(() => import("@/components/PortfolioMap"), { ssr: false });

export const RANK: Record<string, number> = { danger: 0, warning: 1, safe: 2, unknown: 3 };
export const LAND_VI: Record<string, [string, string]> = {
  built: ["Xây dựng", "Built-up"], crop: ["Trồng trọt", "Cropland"], tree: ["Cây xanh", "Trees"],
  water: ["Mặt nước", "Water"], open: ["Đất trống / cỏ", "Open land"], mixed: ["Hỗn hợp", "Mixed"],
  unknown: ["Chưa rõ", "Unknown"],
};

export const sortRows = (rows: BatchRow[]) => [...rows].sort((a, b) =>
  (RANK[a.risk_level] ?? 9) - (RANK[b.risk_level] ?? 9) || (a.score ?? 999) - (b.score ?? 999));

/** Bảng kết quả thẩm định danh mục — dùng chung cho lượt thật và KẾT QUẢ MẪU (khách chưa đăng nhập, 6/12/2026). */
export function ResultView({ s, rows }: { s: BatchSummary; rows: BatchRow[] }) {
  const { t, lang } = useLang();
  const land = (g: string | null) => { const v = LAND_VI[g ?? "unknown"] ?? LAND_VI.unknown; return lang === "en" ? v[1] : v[0]; };
  return (
    <>
      <p className="bat-head">{s.headline}</p>
      <div className="bat-tiles">
        <div><b>{s.n_ok}</b><span>{t("thửa đã thẩm định", "plots appraised")}{s.n_failed ? ` · ${s.n_failed} ${t("lỗi", "failed")}` : ""}</span></div>
        <div><b>{s.at_risk_pct ?? "—"}%</b><span>{t("có mối đe doạ thật", "face a real threat")}</span></div>
        <div><b>{s.total_ha ? `${s.at_risk_ha} / ${s.total_ha} ha` : "—"}</b><span>{t("diện tích chịu rủi ro", "area at risk")}</span></div>
        <div><b>{s.history_10y_plots.flood ?? 0}</b><span>{t("thửa từng ngập trong 10 năm", "plots flooded in 10 years")}</span></div>
      </div>
      <div className="bat-dist" aria-label={t("Phân bố mức rủi ro", "Risk distribution")}>
        {(["danger", "warning", "safe", "unknown"] as const).map((k) => s.by_risk[k] ? (
          <span key={k} style={{ flex: s.by_risk[k], background: levelOf(k).color }}
                title={`${lang === "en" ? levelOf(k).en : levelOf(k).vi}: ${s.by_risk[k]}`} />) : null)}
      </div>
      <p className="bat-legend">
        {Object.entries(s.by_land).map(([g, n]) => `${land(g)} ${n}`).join(" · ")}
        {s.top_drivers.length > 0 && <> · {t("mối đe doạ hay gặp", "common threats")}: {s.top_drivers.map(([d, n]) => `${d} (${n})`).join(", ")}</>}
      </p>
      <BatchMap rows={rows} />
      {s.concentration?.available && <ConcentrationView c={s.concentration} />}
      <div className="bat-table-wrap">
        <table className="bat-table">
          <thead><tr>
            <th>{t("Mã", "Ref")}</th><th>{t("Loại đất", "Land")}</th><th>{t("Rủi ro", "Risk")}</th>
            <th title={t("TerraScore: hiểm hoạ 7 ngày tới, không phải lịch sử ngập", "TerraScore: next-7-day hazards, not flood history")}>{t("Điểm 7 ngày tới", "Score, next 7 days")}</th><th>{t("Đe doạ", "Threats")}</th>
            <th>{t("Ngập 10 năm", "Floods 10y")}</th><th>{t("Hạn 10 năm", "Droughts 10y")}</th><th></th>
          </tr></thead>
          <tbody>
            {rows.map((r: BatchRow, i) => {
              const lv = levelOf(r.risk_level);
              return (
                <tr key={`${r.ref}-${i}`} className={r.error ? "bat-failed" : ""}>
                  <td><b>{r.ref}</b><small>{r.lat.toFixed(4)}, {r.lon.toFixed(4)}{r.area_ha ? ` · ${r.area_ha} ha` : ""}</small></td>
                  <td>{r.land_label ?? land(r.land_group)}</td>
                  <td><span className="bat-badge" style={{ background: badgeBg(lv.color) }}>{lang === "en" ? lv.en : lv.vi}</span></td>
                  <td>{r.score ?? "—"}{r.grade ? ` · ${r.grade}` : ""}</td>
                  <td>{r.error ?? (r.drivers.join(", ") || "—")}</td>
                  <td className="num">{r.history_10y.flood ?? "—"}</td>
                  <td className="num">{r.history_10y.drought ?? "—"}</td>
                  <td><Link prefetch={false} href={`/plot/${r.lat.toFixed(5)},${r.lon.toFixed(5)}`}>{t("Sổ tay", "Passport")}</Link></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}


/** Mọi thửa của lượt thẩm định trên ảnh vệ tinh, tô theo mức rủi ro; viền xanh: từng có đợt mưa vượt ngưỡng lũ trong 10 năm.
 *  Thửa thẩm định lỗi vẫn hiện (xám "chưa rõ") nếu toạ độ hợp lệ — bản đồ khớp bảng (rà mã PR #82). */
function BatchMap({ rows }: { rows: BatchRow[] }) {
  const { t } = useLang();
  // nhớ mảng điểm + hàm mở theo rows — không dựng lại bản đồ mỗi lần trang vẽ lại (rà mã PR #82)
  const pts = useMemo(() => rows.filter((r) => Number.isFinite(r.lat) && Number.isFinite(r.lon))
    .map((r, i) => ({ id: i, name: r.ref, lat: r.lat, lon: r.lon, level: r.error ? "unknown" : r.risk_level,
                      wet: !r.error && (r.history_10y?.flood ?? 0) > 0 })), [rows]);
  const open = useCallback((p: { lat: number; lon: number }) => { window.location.href = `/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`; }, []);
  if (!pts.length) return null;
  return (
    <div className="bat-map">
      <PortfolioMap plots={pts} onOpen={open}
                    label={t(`Bản đồ ${pts.length} thửa của lượt thẩm định, tô theo mức rủi ro`, `Map of ${pts.length} appraised plots coloured by risk`)} />
      <p className="pd-legend">
        <span><i className="pd-dot pd-danger" aria-hidden="true" />{t("Nguy hiểm", "Danger")}</span>
        <span><i className="pd-dot pd-warning" aria-hidden="true" />{t("Cảnh báo", "Warning")}</span>
        <span><i className="pd-dot pd-safe" aria-hidden="true" />{t("An toàn", "Safe")}</span>
        <span><i className="pd-dot pd-unknown" aria-hidden="true" />{t("Chưa rõ", "Unknown")}</span>
        <span><i className="pd-dot pd-ring" aria-hidden="true" />{t("viền xanh: từng có đợt mưa vượt ngưỡng lũ trong 10 năm", "blue ring: flood-threshold rain in 10 years")}</span>
      </p>
    </div>
  );
}

/** RỦI RO TẬP TRUNG THEO VỊ TRÍ (7/12/2026): các thửa gần nhau có thể cùng gặp một trận thiên tai. */
function ConcentrationView({ c }: { c: PortfolioConcentration }) {
  const { t, lang } = useLang();
  const num = (x: number) => x.toLocaleString(lang === "en" ? "en-GB" : "vi-VN");
  return (
    <section className="bat-conc" aria-label={t("Rủi ro tập trung theo vị trí", "Concentration risk by location")}>
      <h3>{t("Rủi ro tập trung theo vị trí", "Concentration risk by location")}</h3>
      <p className={c.flagged ? "bat-conc-flag" : "ws-hint"}>{c.headline}</p>
      {c.clusters.length > 0 && (
        <div className="bat-table-wrap">
          <table className="bat-table">
            <thead><tr>
              <th>{t("Cụm", "Cluster")}</th><th>{t("Số thửa", "Plots")}</th><th>{t("Bán kính", "Radius")}</th>
              <th>{t("Đang có đe doạ", "Current threat")}</th><th>{t("Từng vượt ngưỡng lũ (10 năm)", "Flood-threshold rain (10y)")}</th>
              <th>{t("Mã thửa", "Refs")}</th>
            </tr></thead>
            <tbody>
              {c.clusters.map((k, i) => (
                <tr key={i}>
                  <td>{k.flagged ? <b>{t(`Cụm ${i + 1} — cần xem`, `Cluster ${i + 1} — review`)}</b> : t(`Cụm ${i + 1}`, `Cluster ${i + 1}`)}
                    <small>{k.center.lat.toFixed(4)}, {k.center.lon.toFixed(4)}</small></td>
                  <td className="num">{k.n} ({num(k.share_pct)}%)</td>
                  <td className="num">~{num(Math.max(k.radius_km, 0.1))} km</td>
                  <td className="num">{k.at_risk}</td>
                  <td className="num">{k.flood_history}</td>
                  <td>{k.refs.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="eu-src">{c.method} {c.note}</p>
    </section>
  );
}
