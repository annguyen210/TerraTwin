import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Trung tâm hệ thống",
  description: "Số liệu sống của TerraTwin: số đường API, mô hình AI và kết quả kiểm định, nguồn dữ liệu của từng mô-đun, cảnh radar đã xử lý, hồ sơ ký số, vận hành.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
