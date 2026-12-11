import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Triển khai tại chỗ",
  description: "Chạy TerraTwin trong hạ tầng của ngân hàng, bảo hiểm, cơ quan quản lý: Docker Compose, Kubernetes + Helm (tự giãn, khoá phân tán), LLM nội bộ Ollama.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
