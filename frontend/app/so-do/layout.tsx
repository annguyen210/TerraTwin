import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Chụp sổ đỏ — đối chiếu với tin rao",
  description: "Chụp giấy chứng nhận quyền sử dụng đất, máy đọc chữ ngay trên điện thoại (không tải ảnh lên): loại đất, phần đất ở thật, thời hạn, thế chấp, người đứng tên — đặt cạnh tin rao để thấy chỗ vênh trước khi đặt cọc.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
