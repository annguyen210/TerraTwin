import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Chỉ số ngập viễn thám",
  description: "Thử ngược một ngưỡng bảo hiểm chỉ số viễn thám (Nghị định 346/2026) trên ảnh radar Sentinel-1 từ 2017 của đúng một thửa: bao nhiêu năm sẽ chi trả, khoảng tin cậy, rủi ro cơ sở.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
