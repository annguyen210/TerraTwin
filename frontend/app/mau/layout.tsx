import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Xem mẫu từng luồng",
  description: "Chưa có thửa của mình? Mở từng luồng của TerraTwin trên một ruộng có thật ngập trong bão Yagi: kiểm tin rao, chụp sổ đỏ, đi xem đất, canh đất từ xa, làm nông, hồ sơ thiệt hại.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
