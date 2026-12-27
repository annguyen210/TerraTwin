import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Hồ sơ thiệt hại thiên tai",
  description: "Sau lũ, ngập: hồ sơ ký số gồm radar vệ tinh, mưa ERA5, cây trồng trước–sau và báo chí cho đúng đợt — tài liệu kèm theo khi xin hỗ trợ hoặc đòi bảo hiểm.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
