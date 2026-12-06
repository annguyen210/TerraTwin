"use client";
/**
 * BẢNG KẾT QUẢ THẨM ĐỊNH DANH MỤC — dùng chung cho /batch (lượt thật + kết quả mẫu) và /bao-cao (báo cáo in, 6/12/2026).
 */
import Link from "next/link";
import type { BatchRow, BatchSummary } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { badgeBg, levelOf } from "@/lib/riskScale";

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

