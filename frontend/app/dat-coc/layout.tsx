import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Phụ lục điều kiện đặt cọc",
  description: "Biến các điểm vênh trên sổ đỏ và tin rao thành điều khoản hoàn cọc / phạt cọc kèm giấy đặt cọc — in, lưu PDF, tải Word. Chạy trên máy.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
