import type { Metadata } from "next";

// page.tsx là "use client" nên không xuất metadata được → tiêu đề tab rơi về tiêu đề trang chủ.
export const metadata: Metadata = {
  title: "Gói sẵn sàng thiên tai",
  description: "Tải gói vài KB cho nơi ở hoặc một thửa khi còn sóng — mất mạng vẫn mở được: chỗ đất cao gần nhất, dấu hiệu sạt lở và lũ quét, số khẩn cấp, nguy cơ đọc lần cuối.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
