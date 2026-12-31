/** v1.67.0 — tiêu đề + mô tả riêng cho link một thửa (thẻ chia sẻ Zalo / Facebook đọc từ đây; ảnh ở opengraph-image.tsx). */
import type { Metadata } from "next";
import { parseCoord } from "@/lib/ogPlotData";

export async function generateMetadata({ params }: { params: Promise<{ coord: string }> }): Promise<Metadata> {
  const c = parseCoord((await params).coord);
  const where = c ? `${c.lat.toFixed(5)}, ${c.lon.toFixed(5)}` : "";
  const title = c ? `Thửa ${where} — lịch sử nước 9 năm` : "Thửa đất";
  const description = "Radar vệ tinh Sentinel-1 đếm số mùa thửa này có nước từ 2017, kèm loại đất, hiểm hoạ 10 năm và đối chiếu tin rao — mở để xem từng ngày.";
  const url = c ? `/plot/${c.lat},${c.lon}` : undefined;
  return { title, description, alternates: url ? { canonical: url } : undefined,
           openGraph: { title: `${title} · TerraTwin`, description, url }, twitter: { card: "summary_large_image", title, description } };
}

export default function PlotLayout({ children }: { children: React.ReactNode }) {
  return children;
}
