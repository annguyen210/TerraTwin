import type { Metadata } from "next";

// page.tsx là "use client" nên không xuất metadata được → tiêu đề tab rơi về tiêu đề trang chủ.
export const metadata: Metadata = {
  title: "Báo cáo thẩm định",       // chung cho một thửa và danh mục; trang đặt lại "thửa" / "mua đất" khi báo cáo về
  description: "Báo cáo thẩm định in A4 / lưu PDF cho một thửa hoặc cả danh mục — mỗi số ghi nguồn dữ liệu.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
