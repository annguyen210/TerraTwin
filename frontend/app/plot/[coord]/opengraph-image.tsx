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
  const [sum, place] = await Promise.all([
    apiJson<{ items?: OgWater[] }>(`/api/water/summary?points=${c.lat.toFixed(5)},${c.lon.toFixed(5)}&lang=vi`),
    apiJson<OgPlace>(`/api/place/at?lat=${c.lat}&lon=${c.lon}`, 3000),
  ]);
  const card = plotCard(c.lat, c.lon, sum?.items?.[0] ?? null, place, SITE_HOST, new Date().getFullYear());
  return renderCard(card);
}
