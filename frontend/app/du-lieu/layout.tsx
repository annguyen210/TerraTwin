import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Phòng dữ liệu",
  description: "Tự truy vấn SQL trên dữ liệu thật của TerraTwin — 1 098 điểm đo radar Sentinel-1, sổ lũ, thẻ mô hình AI, bản đồ công nghệ — bằng DuckDB chạy ngay trong trình duyệt; tải kết quả CSV hoặc Parquet.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
