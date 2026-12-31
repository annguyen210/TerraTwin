/** THẺ CHIA SẺ TRANG CHỦ (v1.67.0) — trước đây link TerraTwin dán vào Zalo / Facebook không có ảnh xem trước. */
import { OG_SIZE, renderCard, SITE_HOST } from "@/lib/ogCard";

export const alt = "TerraTwin — Sự thật về một mảnh đất";
export const size = OG_SIZE;
export const contentType = "image/png";

export default async function Image() {
  return renderCard({
    kicker: "ĐỊNH MUA ĐẤT? KIỂM LỜI RAO TRƯỚC KHI XUỐNG TIỀN",
    title: "Thửa này từng ngập chưa? Tin rao có nói thật không?",
    lines: [
      { text: "9 năm radar vệ tinh của đúng thửa — nhìn xuyên mây, ra từng ngày.", tone: "water" },
      { text: "Đặt từng câu trong tin rao cạnh số đo thật · sổ đỏ ghi thửa ở đâu · phụ lục đặt cọc." },
      { text: "Hồ sơ ký số, ai cũng tự kiểm lại được.", tone: "gold" },
    ],
    foot: SITE_HOST,
  });
}
