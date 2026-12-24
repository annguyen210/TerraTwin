import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Hồ sơ vay vốn thế chấp đất",
  description: "Giấy tờ ngân hàng thường hỏi khi thế chấp đất (căn cứ Luật Đất đai 2024, Nghị định 99/2022) và bằng chứng TerraTwin đo cho đúng thửa: báo cáo thẩm định PDF, hồ sơ ký số.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
