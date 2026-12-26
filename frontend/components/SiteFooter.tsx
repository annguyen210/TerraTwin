"use client";

/**
 * CHÂN TRANG CHUNG (v1.38.0, 26/12/2026) — thay hàng 6 nút liên kết dài + dòng chân trang chỉ có ở trang đầu. Bốn cột
 * như một sản phẩm thật: Sản phẩm · Doanh nghiệp · Minh bạch · Về TerraTwin. AppShell vẽ nó dưới mọi trang không "wide"
 * (trang bản đồ thửa toàn màn không có chân trang).
 */
import Link from "next/link";
import { useLang } from "@/lib/i18n";
import { DataSaverToggle } from "@/lib/net";

const COLS: { vi: string; en: string; links: [string, string, string][] }[] = [
  { vi: "Sản phẩm", en: "Product", links: [
    ["/hom-nay", "Hôm nay", "Today"], ["/so-sanh", "So sánh thửa", "Compare plots"], ["/so-sanh-tin", "So sánh tin rao", "Compare listings"],
    ["/gia-dat", "Giá đất × ngập", "Price × flooding"], ["/kiem", "Kiểm hồ sơ", "Verify a dossier"], ["/ban-do-lu", "Bản đồ sổ lũ", "Flood log map"]] },
  { vi: "Doanh nghiệp", en: "Business", links: [
    ["/eudr", "Hồ sơ EUDR", "EUDR dossiers"], ["/lo", "Lô hàng", "Shipment lots"], ["/batch", "Sàng lọc hàng loạt", "Batch screening"],
    ["/danh-muc", "Danh mục thửa", "Portfolio"], ["/chi-so-bao-hiem", "Bảo hiểm chỉ số", "Index insurance"], ["/vay-von", "Vay vốn thế chấp", "Land-backed loans"]] },
  { vi: "Minh bạch", en: "Transparency", links: [
    ["/mo-hinh", "Thẻ mô hình AI", "AI model cards"], ["/eudr?tab=phuong-phap", "Phương pháp & kiểm định", "Method & validation"],
    ["/he-thong", "Trung tâm hệ thống", "System centre"], ["/status", "Trạng thái", "Status"], ["/nha-phat-trien", "Nhà phát triển (API)", "Developers (API)"]] },
  { vi: "Về TerraTwin", en: "About", links: [
    ["/about", "Cách hoạt động", "How it works"], ["/help", "Trợ giúp", "Help"], ["/pricing", "Bảng giá", "Pricing"],
    ["/privacy", "Quyền riêng tư", "Privacy"], ["/terms", "Điều khoản", "Terms"]] },
];

export default function SiteFooter() {
  const { t } = useLang();
  return (
    <footer className="sf">
      <div className="sf-in">
        <div className="sf-brand">
          <Link href="/" className="tt-brand" aria-label="TerraTwin"><span className="tt-logo" aria-hidden="true"><span /></span><b>TerraTwin</b></Link>
          <p>{t("Sự thật về một mảnh đất — hạ tầng niềm tin cho đất đai Việt Nam.", "The truth about a plot of land — trust infrastructure for Vietnam's land.")}</p>
          <DataSaverToggle />
        </div>
        {COLS.map((c) => (
          <nav key={c.vi} className="sf-col" aria-label={t(c.vi, c.en)}>
            <b>{t(c.vi, c.en)}</b>
            <ul>{c.links.map(([href, vi, en]) => <li key={href}><Link href={href} prefetch={false}>{t(vi, en)}</Link></li>)}</ul>
          </nav>
        ))}
      </div>
      <p className="sf-legal">
        {t("Cảnh báo thiên tai chỉ để tham khảo — bản tin chính thức: nchmf.gov.vn. Ảnh vệ tinh chứa dữ liệu Copernicus Sentinel đã xử lý.",
           "Disaster alerts are for reference — official bulletins: nchmf.gov.vn. Imagery contains modified Copernicus Sentinel data.")}
      </p>
    </footer>
  );
}
