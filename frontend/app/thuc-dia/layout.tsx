import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Thực địa thông minh",
  description: "Chọn thửa nên đến hỏi (lấy mẫu phân tầng hoặc săn lỗi radar), lộ trình ngắn nhất cho từng đội, phiếu ghi câu trả lời tại ruộng.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
