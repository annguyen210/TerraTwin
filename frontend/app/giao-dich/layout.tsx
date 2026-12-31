import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Phòng giao dịch mua – bán đất",
  description: "Một link chung cho người mua và người bán: hỏi – đáp, từng bước từ xem đất tới sang tên (đặt cọc, công chứng theo Luật Đất đai 2024), giấy tờ đối chiếu bằng mã băm, nhật ký nối chuỗi băm có biên bản ký số. Không cần tài khoản, không lưu giấy tờ.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
