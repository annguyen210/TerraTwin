import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Bản đồ giá rao đất × ngập",
  description: "Giá rao đất trung vị từng huyện từ 153.291 tin đất thật (6–9/2025) đặt cạnh nơi radar vệ tinh Sentinel-1 đã thấy nước "
    + "2017–2025. Danh sách huyện giá cao mà radar thấy nước, bảng tìm theo huyện, mở hồ sơ một thửa ở đó.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
