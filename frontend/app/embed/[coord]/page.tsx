"use client";
import { Waves } from "lucide-react";

/**
 * M3 — WIDGET NHÚNG. Một thẻ rủi ro gọn cho website khác nhúng qua <iframe>:
 *   <iframe src="https://terratwin-web.vercel.app/embed/16.46,107.59"
 *           width="320" height="220" style="border:0"></iframe>
 *
 * Không có app chrome, không đăng nhập, chỉ TerraScore + mức rủi ro cao nhất +
 * link về bản đầy đủ. Đây là kênh phân phối: mỗi trang nhúng là một cửa vào.
 * URL chỉ chứa TOẠ ĐỘ (dữ liệu về ĐẤT, không về người) — công khai an toàn.
 */
import { isForecast } from "@/lib/terraBadge";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { scanAll, type ScanResult } from "@/lib/api";
import { floodKey, floodLine, hazardScope, useFloodSummaries } from "@/components/FloodCount";

const vi = (v: string) => v;   // widget nhúng chỉ tiếng Việt

const GRADE: Record<string, string> = {
  A: "#2E9E67", B: "#3aa0a0", C: "#B07A2E", D: "#C2412E",
};
const RISK: Record<string, [string, string]> = {
  danger: ["Nguy hiểm", "#C2412E"],
  warning: ["Cảnh báo", "#B07A2E"],
  safe: ["An toàn", "#2E9E67"],
};

export default function EmbedPage() {
  // Next 15+: params của trang là Promise ở phía máy chủ — trang client dùng useParams().
  const params = useParams();
  const coord = String(Array.isArray(params.coord) ? params.coord[0] : (params.coord ?? ""));
  const nums = decodeURIComponent(coord).match(/-?\d+(\.\d+)?/g) || [];
  const lat = parseFloat(nums[0] ?? "");
  const lon = parseFloat(nums[1] ?? "");
  const valid = Number.isFinite(lat) && Number.isFinite(lon);
  const [d, setD] = useState<ScanResult | null>(null);
  const [err, setErr] = useState<"" | "coord" | "net">("");
  // Kiểm 24/10/2026: "100/100 hạng A" đứng một mình ở Quảng Điền (7 đợt nước trong mùa lũ) — đặt lịch sử ngập cạnh điểm.
  const floods = useFloodSummaries(valid ? [{ lat, lon }] : []);
  const flood = floods?.get(floodKey(lat, lon));

  useEffect(() => {
    if (!valid) { setErr("coord"); return; }
    let live = true;
    // Lượt nhanh có hạn chót: nguồn chậm thì hiểm hoạ còn "đang kiểm tra" và chưa có
    // điểm — khi đó chờ lượt đầy đủ thay vì hiện một thẻ không điểm.
    scanAll(lat, lon)
      .then((r) => {
        if (r.terrascore.grade === "—" && r.modules.some((m) => m.status === "pending")) {
          return scanAll(lat, lon, undefined, true);
        }
        return r;
      })
      .then((r) => {
        if (!live) return;
        setD(r);
        // Kiểm A–Z lần 2: lượt nhanh bỏ mô-đun nặng (lũ từ thượng nguồn) — chạy tiếp lượt sâu để widget không "yên" nhầm.
        if (r.skipped_heavy && r.skipped_heavy.length) {
          scanAll(lat, lon, undefined, true).then((s) => live && setD(s)).catch(() => {});
        }
      })
      .catch(() => live && setErr("net"));
    return () => { live = false; };
  }, [lat, lon, valid]);

  const site = process.env.NEXT_PUBLIC_SITE_URL || "https://terratwin-web.vercel.app";
  const full = `${site}/plot/${lat},${lon}`;

  const wrap: React.CSSProperties = {
    fontFamily: "system-ui, sans-serif", padding: 14, boxSizing: "border-box",
    border: "1px solid #d7ddd8", borderRadius: 10, background: "#fff", color: "#0f1411",
    height: "100%", display: "flex", flexDirection: "column", gap: 8,
  };

  if (err) return <div style={wrap}><b>◵ TerraTwin</b><p style={{ margin: 0, fontSize: 13, color: "#66716a" }}>{err === "coord" ? "Toạ độ không hợp lệ." : "Chưa kết nối được máy chủ — thử tải lại sau ít phút."}</p></div>;
  if (!d) return <div style={wrap}><b>◵ TerraTwin</b><p style={{ margin: 0, fontSize: 13, color: "#66716a" }}>Đang kiểm rủi ro…</p></div>;

  // Kiểm A–Z lần 3 (22/11/2026): "… 7 ngày tới" chỉ từ mối DỰ BÁO — sâu bệnh từ ảnh / mỏ gần thửa là quan sát.
  const fc = d.alerts.filter((a) => isForecast(a.id));
  const observed = d.alerts.filter((a) => !isForecast(a.id) && (a.risk_level === "danger" || a.risk_level === "warning"));
  const topRisk = fc.some((a) => a.risk_level === "danger") ? "danger"
    : fc.some((a) => a.risk_level === "warning") ? "warning" : "safe";
  const [riskLabel, riskColor] = RISK[topRisk];
  const g = d.terrascore.grade;
  // Kiểm 18/11/2026: vòng xanh "89/100 hạng A" đứng cạnh "Rủi ro 7 ngày tới: Cảnh báo" — hai tín hiệu ngược nhau. TerraScore
  // gộp 5 hiểm hoạ (một cảnh báo chỉ trừ 11 điểm, vẫn hạng A). Có cảnh báo thì CẢNH BÁO dẫn đầu, nêu tên, tô vòng theo
  // màu cảnh báo; điểm lùi xuống thành dòng giải thích, không còn "hạng A" màu xanh đứng riêng.
  const flagged = fc.filter((a) => a.risk_level === topRisk).map((a) => a.name);
  const ring = topRisk === "safe" ? (GRADE[g] ?? "#567") : riskColor;

  return (
    <a href={full} target="_blank" rel="noopener" style={{ textDecoration: "none", color: "inherit", display: "block", height: "100%" }}>
      <div style={wrap}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <b style={{ fontSize: 14 }}>◵ TerraTwin</b>
          <span style={{ fontSize: 11, color: "#66716a" }}>{lat.toFixed(3)}, {lon.toFixed(3)}</span>
        </div>
        <div style={{ fontSize: 11, fontWeight: 700, color: "#66716a", textTransform: "uppercase", letterSpacing: 0.3 }}>
          {hazardScope(vi)}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 54, height: 54, borderRadius: "50%", border: `3px solid ${ring}`,
            color: ring, display: "flex", flexDirection: "column",
            alignItems: "center", justifyContent: "center", fontWeight: 800, flexShrink: 0 }}>
            <span style={{ fontSize: 18, lineHeight: 1 }}>{d.terrascore.score}</span>
            <span style={{ fontSize: 9 }}>/100</span>
          </div>
          {topRisk === "safe" ? (
            <div>
              <div style={{ fontWeight: 700, color: ring }}>TerraScore hạng {g}</div>
              <div style={{ fontSize: 13 }}>Rủi ro 7 ngày tới:{" "}
                <b style={{ color: riskColor }}>{riskLabel}</b></div>
            </div>
          ) : (
            <div>
              <div style={{ fontWeight: 700, color: riskColor }}>{riskLabel} 7 ngày tới{flagged.length ? `: ${flagged.slice(0, 2).join(", ")}` : ""}</div>
              <div style={{ fontSize: 12, color: "#66716a" }}>TerraScore {d.terrascore.score}/100 gộp 5 hiểm hoạ — vẫn còn {flagged.length || 1} mối cần theo dõi</div>
            </div>
          )}
        </div>
        {observed.length > 0 && (
          <div style={{ fontSize: 12, color: "#66716a" }}>Quan sát, không phải dự báo: {observed.map((a) => a.name).join(", ")}</div>
        )}
        {floods && (
          <div style={{ fontSize: 13, fontWeight: 600, color: (flood?.n_events ?? 0) > 0 ? "#1F5F8B" : "#33403a" }}>
            <Waves size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {floodLine(flood, vi)}
          </div>
        )}
        <div style={{ marginTop: "auto", fontSize: 11, color: "#66716a" }}>
          Dữ liệu vệ tinh & khí hậu thật · bấm để xem đầy đủ →
        </div>
      </div>
    </a>
  );
}
