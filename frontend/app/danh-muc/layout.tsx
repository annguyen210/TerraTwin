import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Bảng điều khiển danh mục",
  description: "Toàn cảnh mọi thửa đã lưu: bản đồ vệ tinh theo mức cảnh báo, năm nhiều thửa cùng có nước radar, cụm thửa gần nhau, xuất CSV.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
