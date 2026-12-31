"use client";
/**
 * v1.58.0 — "LÀM GÌ VỚI THỬA NÀY": thay hàng nút nhỏ ở trang thửa bằng lưới việc làm được ngay, mỗi ô dẫn THẲNG vào luồng với toạ
 * độ của chính thửa (không phải tìm lại). Mỗi ô: động từ + kết quả người dùng cầm được.
 */
import Link from "next/link";
import { ArrowLeftRight, CloudRain, CloudSun, FileSearch, FileSignature, Footprints, Handshake, ScanText, Share2 } from "lucide-react";
import { useLang } from "@/lib/i18n";

type Act = { key: string; icon: typeof ScanText; tone: string; vi: [string, string]; en: [string, string]; href?: string; onClick?: () => void; main?: boolean };

export default function PlotActions({ lat, lon, onListing, onCompare, onShare, copied }: {
  lat: number; lon: number; onListing: () => void; onCompare: () => void; onShare: () => void; copied: boolean;
}) {
  const { t, lang } = useLang();
  const q = `lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}`;
  const acts: Act[] = [
    { key: "tin", icon: FileSearch, tone: "accent", main: true, onClick: onListing,
      vi: ["Kiểm tin rao bán", "Phiếu kiểm: dừng / hỏi thêm / ổn, giá nên trả"], en: ["Check the listing", "Check card: stop / ask / clear, fair price"] },
    { key: "so-do", icon: ScanText, tone: "accent", href: `/so-do?${q}`,
      vi: ["Chụp sổ đỏ", "Đất ở thật, thế chấp, người đứng tên"], en: ["Scan the certificate", "Real residential area, mortgage, holder"] },
    { key: "dat-coc", icon: FileSignature, tone: "gold", href: `/dat-coc?${q}`,       // khoá thửa: /dat-coc không dùng điểm vênh của thửa khác
      vi: ["Soạn phụ lục đặt cọc", "Điểm vênh thành điều khoản hoàn cọc"], en: ["Draft deposit clauses", "Findings become refund clauses"] },
    { key: "giao-dich", icon: Handshake, tone: "gold", href: `/giao-dich?${q}`,       // v1.68.0
      vi: ["Phòng giao dịch với người bán", "Hỏi – đáp, từng bước tới sang tên, có nhật ký"], en: ["Deal room with the seller", "Q&A, every step to title transfer, logged"] },
    { key: "di-xem", icon: Footprints, tone: "water", href: `/di-xem?${q}`,
      vi: ["Đi xem đất", "Mũi tên GPS, hướng nắng, quanh thửa"], en: ["Site visit", "GPS arrow, sun, surroundings"] },
    { key: "thiet-hai", icon: CloudRain, tone: "bad", href: `/thiet-hai?${q}`,
      vi: ["Hồ sơ thiệt hại", "Sau lũ: bằng chứng ký số cho đúng đợt"], en: ["Damage report", "After a flood: signed evidence"] },
    { key: "7-ngay", icon: CloudSun, tone: "ok", href: `/?${q}`,
      vi: ["Rủi ro 7 ngày tới", "Mưa, ngập, sạt lở, việc đồng"], en: ["Next 7 days", "Rain, flood, landslide, field work"] },
    { key: "so-sanh", icon: ArrowLeftRight, tone: "water", onClick: onCompare,
      vi: ["So với thửa khác", "Đặt cạnh tối đa 4 thửa"], en: ["Compare", "Side by side, up to 4 plots"] },
    { key: "chia-se", icon: Share2, tone: "dim", onClick: onShare,
      vi: [copied ? "Đã chép liên kết" : "Chia sẻ thửa", "Một link, ai cũng mở được"], en: [copied ? "Link copied" : "Share the plot", "One link anyone can open"] },
  ];
  return (
    <section className="pa" aria-label={t("Làm gì với thửa này", "What to do with this plot")}>
      <h2 className="pa-h">{t("Làm gì với thửa này", "What to do with this plot")}</h2>
      <div className="pa-grid">
        {acts.map((a, i) => {
          const I = a.icon, [title, sub] = lang === "en" ? a.en : a.vi;
          const body = (<><span className="pa-ic" aria-hidden="true"><I size={19} /></span><span className="pa-txt"><b>{title}</b><small>{sub}</small></span></>);
          const cls = `pa-it pa-${a.tone}${a.main ? " main" : ""}`;
          return a.href
            ? <Link key={a.key} href={a.href} className={cls} style={{ ["--i" as string]: i }}>{body}</Link>
            : <button key={a.key} type="button" className={cls} style={{ ["--i" as string]: i }} onClick={a.onClick}>{body}</button>;
        })}
      </div>
    </section>
  );
}
