import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Sổ tay thửa đất",
  description: "Mọi thửa đã lưu ở một chỗ: hôm nay thửa nào cần lo, bật/tắt cảnh báo từng thửa, kênh nhận cảnh báo; bản đồ vệ tinh theo mức cảnh báo, năm nhiều thửa cùng có nước radar, cụm thửa gần nhau, xuất CSV.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
