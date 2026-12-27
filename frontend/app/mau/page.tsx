"use client";
/**
 * v1.55.0 — /mau: XEM MẪU TỪNG LUỒNG. Người mới chưa có thửa của mình vẫn mở được mọi luồng trên MỘT thửa có thật: ruộng xã
 * Tuệ Tĩnh, Hải Phòng — UNOSAT ghi ngập ngày 10/9/2024 (bão Yagi), lịch sử nước radar được hâm sẵn (backend demo_plots).
 * Số đo là số đo thật của thửa đó; chỉ TIN RAO MẪU và SỔ MẪU là do TerraTwin soạn để minh hoạ (ghi rõ ở từng nơi).
 */
import Link from "next/link";
import { ArrowRight, CloudRain, Columns2, Footprints, Satellite, ScanText, ShieldCheck, Sprout, Sparkles } from "lucide-react";
import AppShell from "@/components/AppShell";
import FeatureHero from "@/components/FeatureHero";
import { DEMO_PLOT } from "@/lib/demo";
import { useLang } from "@/lib/i18n";

type Flow = { href: string; icon: typeof ShieldCheck; tone: string; vi: [string, string, string[]]; en: [string, string, string[]]; offline?: boolean };

const FLOWS: Flow[] = [
  { href: "/?y=buy&mau=1", icon: ShieldCheck, tone: "accent",
    vi: ["Mua đất — kiểm tin rao", "Tin mẫu “250m2 thổ cư 100%, cao ráo, không bao giờ ngập” đặt cạnh 9 năm radar của chính thửa này.",
         ["Phiếu kiểm: Dừng / Cần hỏi / Ổn", "Giá nên trả so với tin rao cùng vùng", "Câu phải hỏi người bán"]],
    en: ["Buying — check a listing", "The sample ad “250m2, 100% residential, never floods” against 9 years of this plot's radar.",
         ["Check card: Stop / Ask / Clear", "Fair price vs nearby listings", "Questions for the seller"]] },
  { href: "/so-do?mau=1&dt=250&tc=1", icon: ScanText, tone: "accent", offline: true,
    vi: ["Chụp sổ đỏ", "Sổ mẫu minh hoạ được đọc ngay trên máy rồi đối chiếu với tin rao mẫu.",
         ["Lọc nền hồng, dấu đỏ rồi đọc chữ", "Bao nhiêu m² là đất ở thật", "Thế chấp, thời hạn, người đứng tên"]],
    en: ["Scan the certificate", "An illustrative certificate is read on your device and compared with the sample ad.",
         ["Pink background and stamps filtered", "How much is really residential", "Mortgage, term, named holder"]] },
  { href: "/?y=visit&mau=1", icon: Footprints, tone: "water",
    vi: ["Đi xem đất", "Mở như khi đứng ngoài đồng: mũi tên GPS tới đúng thửa, hướng nắng, quanh thửa có gì.",
         ["La bàn + khoảng cách tới thửa", "Giờ mặt trời mọc/lặn, hướng nắng", "Nhật ký ảnh lưu trên máy"]],
    en: ["Site visit", "As if standing in the field: GPS arrow to the plot, sun path, what's around.",
         ["Compass + distance to the plot", "Sunrise/sunset, sun direction", "Photo journal kept on device"]] },
  { href: "/?y=watch&mau=1", icon: Satellite, tone: "ok",
    vi: ["Canh đất từ xa", "Thửa này qua từng năm: khác thường so với chính nó, xây dựng, chặt cây, ngập.",
         ["Biến động từng năm 2017–2025", "Cảnh báo khi có thay đổi gần đây", "Lịch sử nước radar"]],
    en: ["Watch the land", "This plot year by year: unusual vs itself, construction, clearing, flooding.",
         ["Yearly change 2017–2025", "Alerts on recent change", "Radar water history"]] },
  { href: "/?y=farm&mau=1", icon: Sprout, tone: "gold",
    vi: ["Làm nông", "Kế hoạch cho chính ruộng này: việc đồng 7 ngày, thời tiết, mặn – hạn – lũ.",
         ["Việc nên làm / nên tránh 7 ngày", "Có nên phun, bón, tưới", "Rủi ro theo mùa"]],
    en: ["Farming", "A plan for this field: 7-day field work, weather, salinity – drought – flood.",
         ["Do / avoid for 7 days", "Spray, fertilise, irrigate?", "Seasonal risk"]] },
  { href: "/?y=flood&mau=1", icon: CloudRain, tone: "bad",
    vi: ["Sau lũ — hồ sơ thiệt hại", "Chọn đợt Yagi 9/2024 của thửa: radar, mưa, cây trồng trước–sau, báo chí — ký số.",
         ["Bằng chứng độc lập cho đúng đợt", "Tệp JSON ký số, ai cũng tự kiểm", "Kèm khi xin hỗ trợ / đòi bảo hiểm"]],
    en: ["After a flood — damage report", "Pick the plot's Yagi 9/2024 event: radar, rain, crops before/after, news — signed.",
         ["Independent evidence for that event", "Signed JSON anyone can verify", "For aid or insurance claims"]] },
  { href: "/so-sanh", icon: Columns2, tone: "water",
    vi: ["So sánh hai thửa", "Hai thửa mẫu có thật đặt cạnh nhau: ngập, khí hậu, rủi ro — chọn chỗ nào.",
         ["Bảng so sánh lưu sẵn hiện ngay", "Mỗi số kèm nguồn và ngày đo", ""]],
    en: ["Compare two plots", "Two real sample plots side by side: flooding, climate, risk — which one.",
         ["Cached table shows instantly", "Every number with source and date", ""]] },
];

export default function MauPage() {
  const { t, lang } = useLang();
  const en = lang === "en";
  return (
    <AppShell>
      <main className="pd-page mau-page">
        <FeatureHero tone="gold" icon={<Sparkles />} eyebrow={t("Chưa có thửa của mình?", "No plot of your own yet?")}
          title={t("Xem mẫu từng luồng", "See each flow on a sample")}
          lede={t("Mọi luồng mở trên MỘT ruộng có thật: xã Tuệ Tĩnh, Hải Phòng — UNOSAT ghi ngập ngày 10/9/2024 sau bão Yagi. Số đo là số đo thật của thửa đó; tin rao mẫu và sổ mẫu do TerraTwin soạn để minh hoạ.",
                  "Every flow opens on ONE real field: Tuệ Tĩnh commune, Hai Phong — flooded on 10/9/2024 per UNOSAT after typhoon Yagi. Measurements are real for that plot; the sample ad and certificate are written by TerraTwin for illustration.")}
          steps={[
            { title: t("Chọn một luồng", "Pick a flow"), text: t("Theo việc bạn cần làm", "By what you need to do") },
            { title: t("Xem trên thửa mẫu", "See it on the sample"), text: t("Số thật, nguồn và ngày đo", "Real numbers, sources, dates") },
            { title: t("Làm với thửa của bạn", "Do it on your plot"), text: t("Tìm thửa ở trang đầu", "Find your plot on the start page") },
          ]} />

        <p className="mau-plot"><span aria-hidden="true">📍</span> {DEMO_PLOT.lat.toFixed(4)}, {DEMO_PLOT.lon.toFixed(4)} · {en ? "Tuệ Tĩnh rice field, Hai Phong — typhoon Yagi 9/2024" : DEMO_PLOT.label}</p>

        <div className="mau-grid">
          {FLOWS.map((f, i) => {
            const I = f.icon, [title, lede, gets] = en ? f.en : f.vi;
            return (
              <Link key={f.href} href={f.href} className={`mau-card ip-${f.tone}`} style={{ ["--i" as string]: i }}>
                <span className="mau-ic" aria-hidden="true"><I size={22} /></span>
                <b className="mau-t">{title}</b>
                <span className="mau-l">{lede}</span>
                <ul className="mau-g">{gets.filter(Boolean).map((g) => <li key={g}>{g}</li>)}</ul>
                <span className="mau-go">{f.offline ? t("Chạy trên máy, không cần máy chủ", "Runs on device, no server") : t("Mở mẫu", "Open the sample")} <ArrowRight size={15} aria-hidden="true" /></span>
              </Link>
            );
          })}
        </div>
        <p className="mau-note">{t("Máy chủ miễn phí có lúc đang ngủ — lần mở đầu có thể chờ 30–60 giây. Phiếu kiểm tin mẫu và bảng so sánh mẫu có bản lưu sẵn, hiện ngay kèm giờ tính.",
                                  "The free server sometimes sleeps — the first open can take 30–60 seconds. The sample listing check and comparison table are cached and show instantly with their computed time.")}</p>
      </main>
    </AppShell>
  );
}
