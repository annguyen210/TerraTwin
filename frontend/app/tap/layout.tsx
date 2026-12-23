import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Một chạm — trả lời nhanh về thửa của bạn",
  description: "Trả lời một câu hỏi về thửa của bạn từ link trong tin cảnh báo — không cần đăng nhập.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
