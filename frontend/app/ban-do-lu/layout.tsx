import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Bản đồ sổ lũ công khai",
  description: "Các bài báo ghi ngập trên bản đồ Việt Nam: ranh huyện, năm, tóm tắt và đường dẫn bài gốc — bằng chứng công khai TerraTwin dùng để đối chiếu đợt nước radar.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
