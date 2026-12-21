import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "So sánh tin rao đất",
  description: "Đặt 2–3 tin rao đất cạnh nhau: giá so với khu vực, câu trái với số đo radar, rủi ro giấy tờ, tin tự mâu thuẫn, độ "
    + "“nổ” của lời rao — đếm dấu hiệu rủi ro của từng tin trên cùng một bảng.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
