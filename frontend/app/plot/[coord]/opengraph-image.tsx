/**
 * THẺ CHIA SẺ MỘT THỬA (v1.67.0) — dán link /plot/<lat>,<lon> vào Zalo / Facebook là hiện thẻ: tên nơi, số đợt radar thấy nước, dải
 * 10 năm (ô sáng = năm có nước). Số đo CHỈ lấy từ bộ nhớ đệm máy chủ (/api/water/summary — không chạy radar, không tốn hạn mức);
 * chưa có / máy chủ ngừng → thẻ mời bấm vào xem, không đoán (lib/ogPlotData.ts).
 */
import { apiJson, OG_SIZE, renderCard, SITE_HOST } from "@/lib/ogCard";
import { parseCoord, plotCard, type OgPlace, type OgWater } from "@/lib/ogPlotData";

export const alt = "Lịch sử nước radar của thửa đất — TerraTwin";
export const size = OG_SIZE;
export const contentType = "image/png";
export const revalidate = 1800;

export default async function Image({ params }: { params: Promise<{ coord: string }> }) {
  const { coord } = await params;
  const c = parseCoord(coord);
  if (!c) {
    return renderCard({ kicker: "KIỂM ĐẤT TRƯỚC KHI XUỐNG TIỀN", title: "Sự thật về một mảnh đất",
      lines: [{ text: "Lịch sử nước 9 năm của đúng thửa từ radar vệ tinh." }], foot: SITE_HOST });
  }
  // toạ độ gửi NGUYÊN như trong link — máy chủ tự làm tròn đúng khoá bộ nhớ đệm (làm tròn ở đây có thể lấy nhầm ô bên cạnh)
  const sum = await apiJson<{ items?: OgWater[] }>(`/api/water/summary?points=${c.lat},${c.lon}&lang=vi`);
  const w = sum?.items?.[0] ?? null;
  // chỉ tra tên nơi khi thửa đã từng được mở (có số đo) — link lạ / máy dò quét không kéo dịch vụ đổi toạ độ ra tên (rà mã PR #166)
  const place = w?.cached ? await apiJson<OgPlace>(`/api/place/at?lat=${c.lat}&lon=${c.lon}`, 3000) : null;
  const card = plotCard(c.lat, c.lon, w, place, SITE_HOST, new Date().getFullYear());
  return renderCard(card);
}
