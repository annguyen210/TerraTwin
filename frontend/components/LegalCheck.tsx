"use client";
/**
 * QUY HOẠCH & PHÁP LÝ (v1.73.0) — bước TerraTwin KHÔNG làm thay được, nói thẳng và đưa tới đúng chỗ kiểm.
 * Tra nhanh thị trường 2/1/2027: người mua đất Việt Nam tra QUY HOẠCH đầu tiên (Guland, Meey Map, Quy hoạch Việt…) — TerraTwin không
 * có dữ liệu quy hoạch / địa chính (dữ liệu pháp lý của từng tỉnh). Thay vì im lặng để người mua tưởng "đã kiểm đủ", khối này:
 * mở đúng vị trí thửa trên bản đồ quy hoạch Guland (đường link đã thử: guland.vn/map?lat=…&lng=… mở đúng xã), chỉ nơi xin thông tin
 * chính thức, và danh sách câu cần hỏi để chép. Không gọi mạng, không lưu gì.
 */
import { useState } from "react";
import { Copy, ExternalLink, Landmark } from "lucide-react";
import { useLang } from "@/lib/i18n";

export default function LegalCheck({ lat, lon }: { lat: number; lon: number }) {
  const { t } = useLang();
  const [copied, setCopied] = useState(false);
  const la = lat.toFixed(5), lo = lon.toFixed(5);
  const asks = [
    t(`Thửa tại toạ độ ${la}, ${lo}: số tờ, số thửa trên Giấy chứng nhận là bao nhiêu? Đúng với thửa ngoài thực địa không?`,
      `Plot at ${la}, ${lo}: which map sheet and parcel number is on the certificate? Does it match the plot on the ground?`),
    t("Thửa có nằm trong quy hoạch đường, công trình công cộng, hành lang sông / điện không? Quy hoạch sử dụng đất kỳ hiện hành ghi loại đất gì?",
      "Is the plot inside planned roads, public works, river or power-line corridors? What land type does the current land-use plan show?"),
    t("Giấy chứng nhận có đang thế chấp ngân hàng, bị kê biên, hoặc có tranh chấp, khiếu nại không?",
      "Is the certificate mortgaged, under seizure, or subject to any dispute or complaint?"),
    t("Đất có được phép chuyển mục đích / xây dựng như người bán nói không?",
      "Is conversion / construction actually allowed as the seller says?"),
  ];
  async function copy() {
    try {
      await navigator.clipboard.writeText(asks.map((q, i) => `${i + 1}. ${q}`).join("\n"));
      setCopied(true); setTimeout(() => setCopied(false), 1800);
    } catch { /* trình duyệt chặn chép */ }
  }
  return (
    <section className="lgc" aria-label={t("Quy hoạch và pháp lý", "Zoning and legal status")}>
      <p className="lgc-h"><Landmark size={17} strokeWidth={2} aria-hidden="true" className="ui-ic" /> <b>{t("Quy hoạch & pháp lý — bước TerraTwin không làm thay được", "Zoning & legal status — a step TerraTwin cannot do for you")}</b></p>
      <p className="lgc-lede">{t("TerraTwin đo nước, địa hình và đối chiếu tin rao. TerraTwin KHÔNG có dữ liệu quy hoạch hay sổ địa chính — trước khi đặt cọc, kiểm hai việc dưới đây.",
                                 "TerraTwin measures water and terrain and checks the listing. It has NO zoning or cadastral records — before any deposit, check the two things below.")}</p>
      <ol className="lgc-steps">
        <li>
          <b>{t("Xem quy hoạch tại đúng vị trí thửa", "See the zoning at this exact spot")}</b>
          <a className="bat-btn ghost lgc-btn" href={`https://guland.vn/map?lat=${la}&lng=${lo}`} target="_blank" rel="noopener noreferrer">
            <ExternalLink size={15} aria-hidden="true" /> {t("Mở vị trí này trên bản đồ quy hoạch (Guland)", "Open this spot on a zoning map (Guland)")}</a>
          <small>{t("Dịch vụ bên ngoài, không thuộc TerraTwin — chỉ để tham khảo nhanh; đối chiếu với văn bản quy hoạch chính thức.",
                    "An outside service, not part of TerraTwin — a quick reference only; check against the official plan.")}</small>
        </li>
        <li>
          <b>{t("Xin thông tin chính thức", "Get the official record")}</b>
          <span>{t("Đề nghị cung cấp thông tin thửa đất (quy hoạch, thế chấp, tranh chấp) tại Văn phòng đăng ký đất đai nơi có đất — nộp trực tiếp hoặc qua Cổng Dịch vụ công quốc gia.",
                   "Request the parcel information (zoning, mortgage, disputes) from the land registration office where the plot is — in person or via the National Public Service Portal.")}</span>
          <a className="lgc-link" href="https://dichvucong.gov.vn" target="_blank" rel="noopener noreferrer">dichvucong.gov.vn <ExternalLink size={12} aria-hidden="true" /></a>
        </li>
      </ol>
      <div className="lgc-asks">
        <p className="lgc-sub">{t("Câu cần hỏi (người bán, cán bộ địa chính)", "Questions to ask (seller, land officer)")}
          <button type="button" className="lcd-copy" onClick={() => void copy()}><Copy size={14} aria-hidden="true" /> {copied ? t("Đã chép", "Copied") : t("Chép", "Copy")}</button></p>
        <ol>{asks.map((q, i) => <li key={i}>{q}</li>)}</ol>
      </div>
    </section>
  );
}
