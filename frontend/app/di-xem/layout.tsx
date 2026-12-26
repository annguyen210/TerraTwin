import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Đi xem đất",
  description: "Đứng tại mảnh đất: khoảng cách và hướng tới đúng thửa theo GPS, hướng nắng, tiện ích quanh đất, nước, nhật ký ảnh có toạ độ.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
