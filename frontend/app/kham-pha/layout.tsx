import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Bản đồ tương đồng đất Việt Nam",
  description: "1 098 điểm đất Việt Nam đã đo nước phủ bằng radar Sentinel-1, xếp theo độ giống nhau nhìn từ vệ tinh (UMAP), chia nhóm (HDBSCAN, OPTICS kiểm chéo), luật địa hình tự tìm (FP-Growth, Apriori đối chiếu) và trục địa hình tách nơi từng có nước (LDA). Bấm một chấm để mở thửa đó.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
