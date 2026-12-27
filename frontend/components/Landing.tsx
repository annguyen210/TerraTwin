"use client";

/**
 * TRANG ĐẦU — v1.38.0 (26/12/2026) "gọn như sản phẩm": chủ dự án thấy trang đầu như "tập sớ" (2.700 chữ, 7.900 px).
 * Bố cục mới, mỗi khối MỘT ý, chữ giới thiệu ≤ 1 câu, chi tiết lùi vào nơi bấm mới mở:
 *   1. Hero ảnh vệ tinh: tiêu đề + 1 câu + 2 nút thử + ô tìm thửa.
 *   2. Ba bước (chọn thửa → đối chiếu → ký hồ sơ).
 *   3. Tám năng lực dạng lưới bento — tên + một dòng.
 *   4. Vì sao tin được: 4 số kiểm chứng + sổ điểm tự chấm (gập, mở ra đủ bảng) + số liệu sống.
 *   5. Cho ai: 4 vai trò dạng tab — chỉ hiện việc của vai đang chọn.
 *   6. Chương EUDR gọn + ảnh sàng lọc thật.
 *   7. TerraTwin ↔ chatbot AI, lời kêu gọi cuối, chân trang nhiều cột (SiteFooter).
 * Số liệu giữ NGUYÊN (không làm tròn), chỗ yếu vẫn công bố — chỉ đổi cách trình bày.
 */

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import {
  ArrowRight, BadgeCheck, Check, ChevronDown, ClipboardList, Cpu, FileSearch, FileSignature, Footprints, GitCompare, Landmark,
  Link2, MapPin, NotebookPen, Package, Radar, ScanSearch, Sprout, TreePine, Users, Waves, X, type LucideIcon,
} from "lucide-react";

import AppShell from "./AppShell";
import Scorecard from "./Scorecard";
import Start from "./Start";
import LiveStats from "./LiveStats";
import LandLens from "./LandLens";
import { eudrPublicStats, getScorecard, trackEvent, type AuthUser, type ModuleInfo, type Scorecard as SC } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { DEMO_LISTING, DEMO_PLOT } from "@/lib/demo";
import { saveListingDraft } from "@/lib/listingDraft";
import IntentPicker, { intentHint, intentSub, type Intent } from "./IntentPicker";

// Chỉ người ĐÃ đăng nhập mới thấy "Thửa của tôi" — khách mới không phải tải mã của nó (Lighthouse TBT).
const MyLand = dynamic(() => import("./MyLand"));

const HERO_IMG = "/hero-coffee-s2.png";

type Chapter = "plan" | "mine" | "verify" | "tools";

/** Vai trò → 3–4 trang ĐÃ CÓ. "verify" mở ô tìm thửa ở chế độ Kiểm chứng ngay trên trang này. */
const ROLES: { id: string; icon: LucideIcon; vi: string; en: string; whyVi: string; whyEn: string;
               go: { href?: string; want?: "verify"; vi: string; en: string }[] }[] = [
  { id: "farm", icon: Sprout, vi: "Nông dân, chủ đất", en: "Farmers",
    whyVi: "Thửa có ngập không, hôm nay cần làm gì, bảo hiểm chi trả ra sao.",
    whyEn: "Does the plot flood, what to do today, how insurance would pay.",
    go: [{ href: "/hom-nay", vi: "Cảnh báo & việc hôm nay", en: "Today's alerts & tasks" },
         { href: "/chi-so-bao-hiem", vi: "Bảo hiểm chỉ số ngập", en: "Flood index insurance" },
         { href: "/thuc-dia", vi: "Ghi thực địa ngoại tuyến", en: "Offline field notes" }] },
  { id: "buy", icon: FileSearch, vi: "Người mua đất", en: "Buyers",
    whyVi: "Câu nào trong tin rao trái với số đo thật của đúng thửa đó.",
    whyEn: "Which listing claims contradict the plot's real measurements.",
    go: [{ want: "verify", vi: "Kiểm một lời rao", en: "Check a listing" },
         { href: "/so-sanh", vi: "So sánh 2–4 thửa", en: "Compare 2–4 plots" },
         { href: "/kiem", vi: "Kiểm hồ sơ người bán đưa", en: "Verify a seller's dossier" }] },
  { id: "bank", icon: Landmark, vi: "Ngân hàng, bảo hiểm", en: "Banks & insurers",
    whyVi: "Sàng lọc cả danh mục thế chấp, báo cáo in được, chỉ số thử ngược trên radar.",
    whyEn: "Screen whole portfolios, printable reports, indices backtested on radar.",
    go: [{ href: "/batch", vi: "Sàng lọc hàng loạt", en: "Batch screening" },
         { href: "/danh-muc", vi: "Bảng điều khiển danh mục", en: "Portfolio dashboard" },
         { href: "/bao-cao", vi: "Báo cáo thẩm định", en: "Appraisal report" }] },
  { id: "coop", icon: Users, vi: "HTX, xuất khẩu", en: "Co-ops & exporters",
    whyVi: "Hồ sơ vườn chuẩn EUDR ký số, lô hàng, truy vấn dữ liệu cả vùng.",
    whyEn: "Signed EUDR dossiers, shipment lots, queries over the whole area.",
    go: [{ href: "/eudr", vi: "Hồ sơ vườn EUDR", en: "EUDR dossiers" },
         { href: "/lo", vi: "Lô hàng", en: "Shipment lots" },
         { href: "/du-lieu", vi: "Phòng dữ liệu (SQL)", en: "Data room (SQL)" }] },
];

// 8 năng lực — tên + MỘT dòng. Hai ô đầu to hơn (luồng chính của người mua đất).
const CAPS: { icon: LucideIcon; name: [string, string]; see: [string, string]; go: { ch?: Chapter; href?: string } }[] = [
  { icon: Waves, name: ["Lịch sử nước nhìn xuyên mây", "Water history through clouds"], go: { ch: "plan" },
    see: ["Radar Sentinel-1 từ 2017 của đúng thửa — kể cả giữa bão. Bấm từng đợt là thấy ảnh ngày đó.", "Sentinel-1 radar since 2017 for the exact plot — even mid-storm. Click an event to see that day."] },
  { icon: FileSearch, name: ["Kiểm chứng tin rao bán đất", "Listing check"], go: { ch: "verify" },
    see: ["Từng câu: Khớp · Mâu thuẫn · Không đủ dữ liệu — kèm số đo và ngày.", "Each claim: Consistent · Contradicted · Not enough data — with measurements."] },
  { icon: Link2, name: ["Hồ sơ không ai sửa được", "A dossier nobody can alter"], go: { href: "/kiem" },
    see: ["Ký số, sổ Merkle, neo Bitcoin.", "Signature, Merkle log, Bitcoin anchor."] },
  { icon: ScanSearch, name: ["Câu nào cũng có bằng chứng", "Every sentence has evidence"], go: { ch: "plan" },
    see: ["Số gốc, nguồn, ngày đo, cách tái lập.", "Raw value, source, date, how to reproduce."] },
  { icon: Radar, name: ["Đối chiếu ba chiều", "Three-way check"], go: { ch: "mine" },
    see: ["Lời người dân ↔ radar cùng tuần ↔ mưa đo được.", "People's answers ↔ same-week radar ↔ rain."] },
  { icon: NotebookPen, name: ["Nhật ký thửa mỗi sáng", "Morning plot journal"], go: { ch: "mine" },
    see: ["Có gì đổi mới báo — yên thì im.", "Speaks when something changed — silent otherwise."] },
  { icon: GitCompare, name: ["So sánh 2–4 thửa", "Compare 2–4 plots"], go: { href: "/so-sanh" },
    see: ["Nước, độ cao, mặn, lũ, sạt lở 10 năm.", "Water, elevation, salinity, floods, landslides."] },
  { icon: Cpu, name: ["Cảm biến ký từng số đo", "Sensors sign every reading"], go: { href: "/thiet-bi" },
    see: ["ESP32 + đầu đo EC ghi thẳng vào nhật ký.", "ESP32 + EC probe straight into the journal."] },
];

// Ba bước của người định mua đất.
const STEPS: { icon: LucideIcon; vi: string; en: string; subVi: string; subEn: string }[] = [
  { icon: MapPin, vi: "Chọn thửa", en: "Pick the plot", subVi: "Bấm bản đồ, dán toạ độ, link Google Maps — hoặc dán nguyên tin rao.", subEn: "Tap the map, paste coordinates, a maps link — or the whole listing." },
  { icon: FileSearch, vi: "Đối chiếu", en: "Cross-check", subVi: "Từng câu đặt cạnh 9 năm radar, độ cao, khoảng cách tới sông biển.", subEn: "Each claim next to 9 years of radar, elevation, distance to water." },
  { icon: FileSignature, vi: "Ký hồ sơ", en: "Sign the dossier", subVi: "Người bán, ngân hàng quét QR là kiểm lại được.", subEn: "Seller or bank scans the QR to re-check." },
];

// Bốn con số chấm MỘT lần, khoá trong repo (backend/data/eval/water_unosat_result.json, listing_gate_v12_result.json) + cơ chế
// ký — đổi số ở đây phải đổi từ tệp kết quả, không làm tròn đẹp. Dòng nhỏ giữ nguyên ý của câu dài cũ (kể cả chỗ còn yếu).
const PROOF: { b: string; bEn?: string; vi: string; en: string; subVi: string; subEn: string }[] = [
  { b: "60/80", vi: "điểm ngập UNOSAT — radar thấy nước đúng", en: "UNOSAT flood points — radar saw the water",
    subVi: "10 trận lũ 2020–2025 do Liên Hợp Quốc ghi", subEn: "10 floods 2020–2025 recorded by the UN" },
  { b: "0/73", vi: "điểm khô bị báo nhầm là có nước", en: "dry points falsely flagged as wet",
    subVi: "cách vùng nước ≥ 500 m — không báo động giả lần nào", subEn: "≥ 500 m from water — not one false alarm" },
  { b: "0,88", bEn: "0.88", vi: "F1 bắt câu “không ngập” trong tin rao", en: "F1 catching “never floods” claims",
    subVi: "42 tin thật vùng ngập, người chấm độc lập — còn sót cách nói vòng", subEn: "42 real ads, independent graders — indirect phrasings still slip" },
  { b: "Ký số", bEn: "Signed", vi: "Ed25519 + dấu thời gian neo Bitcoin", en: "Ed25519 + Bitcoin-anchored timestamp",
    subVi: "sửa một chữ là lộ ngay", subEn: "change one letter and it shows" },
];

// TerraTwin ↔ chatbot AI.
const VS: [string, string, string, string, string, string][] = [
  ["Thửa này từng ngập chưa?", "Has this plot flooded?", "Đoán theo hiểu biết chung", "Guesses from general knowledge", "9 năm radar của đúng thửa, chỉ ra từng ngày", "9 years of radar on the exact plot, day by day"],
  ["Con số có đúng không?", "Are the numbers right?", "Không ai chấm điểm", "Nobody scores it", "Sổ điểm công khai, kể cả mô hình trượt", "Public scorecard, failures included"],
  ["Đưa ngân hàng được không?", "Can a bank use it?", "Đoạn chữ ai cũng sửa được", "Text anyone can edit", "Ký số, sổ Merkle, neo Bitcoin, quét QR", "Signed, Merkle log, Bitcoin anchor, QR"],
  ["Canh đất khi mình ngủ", "Watching while you sleep", "Chỉ trả lời khi được hỏi", "Only answers when asked", "Radar định kỳ, nhật ký sáng, báo đẩy", "Scheduled radar, morning journal, push"],
];

const EUDR_STEPS: { icon: LucideIcon; vi: string; en: string }[] = [
  { icon: Footprints, vi: "Lấy ranh vườn", en: "Capture boundary" },
  { icon: ScanSearch, vi: "3 bản đồ rừng 2020 bỏ phiếu", en: "3 forest maps vote" },
  { icon: FileSignature, vi: "Hồ sơ ký số", en: "Signed dossier" },
  { icon: Package, vi: "Lô hàng & chứng thư", en: "Lots & certificate" },
];

function useCountUp(target: number, ms = 1200) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!target) return;
    const t0 = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const k = Math.min(1, (now - t0) / ms);
      setV(Math.round(target * (1 - Math.pow(1 - k, 3))));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return v;
}

function ScanDemo() {
  const { t } = useLang();
  const [ok, setOk] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);
  useEffect(() => { if (imgRef.current?.complete && imgRef.current.naturalWidth > 0) setOk(true); }, []);
  return (
    <figure className="lp-scan" aria-label={t("Minh hoạ sàng lọc một vườn cà phê thật", "Screening a real coffee plot")}>
      <div className="lp-scan-img">
        <img ref={imgRef} src={HERO_IMG} alt={t("Ảnh Sentinel-2 vườn cà phê gần Buôn Ma Thuột, 01/01/2026", "Sentinel-2 image of a coffee plot near Buôn Ma Thuột, 01/01/2026")}
             width={512} height={512} onLoad={() => setOk(true)} className={ok ? "on" : ""} />
        <svg viewBox="0 0 512 512" aria-hidden="true">
          <path className="lp-scan-poly" d="M210 208 L302 208 L302 304 L210 304 Z" />
          <circle className="lp-scan-dot" cx="256" cy="256" r="6" />
        </svg>
        <span className="lp-scan-line" aria-hidden="true" />
      </div>
      <div className="lp-scan-votes">
        <span className="v v1"><TreePine size={14} aria-hidden="true" /> WorldCover 2020 · 76% {t("tán cây", "tree cover")}</span>
        <span className="v v2"><Radar size={14} aria-hidden="true" /> ALOS radar 2020 · 0% {t("rừng", "forest")}</span>
        <span className="v v3"><ScanSearch size={14} aria-hidden="true" /> Impact Observatory · 0%</span>
        <span className="v v4 ok"><BadgeCheck size={15} aria-hidden="true" /> {t("Đạt sàng lọc — 1/3 phiếu, cây lâu năm che bóng", "Passed — 1/3 votes, shaded tree crop")}</span>
      </div>
      <figcaption>{t("Số liệu thật của một vườn cà phê gần Buôn Ma Thuột · Copernicus Sentinel-2 01/01/2026 đã xử lý", "Real figures for a coffee plot near Buôn Ma Thuột · modified Copernicus Sentinel-2 data, 01/01/2026")}</figcaption>
    </figure>
  );
}

/** Tiêu đề khối: nhãn nhỏ + tiêu đề + (tuỳ chọn) một câu. */
function SecHead({ eyebrow, title, sub, id }: { eyebrow: string; title: string; sub?: string; id?: string }) {
  return (
    <header className="hx-head">
      <p className="eu-eyebrow">{eyebrow}</p>
      <h2 className="hx-h2" id={id}>{title}</h2>
      {sub && <p className="hx-sub">{sub}</p>}
    </header>
  );
}

export default function Landing({
  user, onAuth, onStart, onStory, onWorkspace,
}: {
  user: AuthUser | null;
  onAuth: (u: AuthUser | null) => void;
  onStart: (lat: number, lon: number, label?: string, chapter?: Chapter, area?: boolean) => void;
  onStory: () => void;
  onLoad: (lat: number, lon: number) => void;
  onWorkspace: () => void;
  modules: ModuleInfo[];
}) {
  const { t, lang } = useLang();
  const [sc, setSc] = useState<SC | null>(null);
  const [ps, setPs] = useState<{ log_size: number; plot_dossiers: number; lot_certificates: number } | null>(null);
  // Số ngày tới hạn EUDR tính Ở TRÌNH DUYỆT theo ngày thật — trước đây tính lúc build trang tĩnh nên hiện 0/54/73 lẫn lộn.
  const [days, setDays] = useState<number | null>(null);
  const [want, setWant] = useState<Chapter>("verify");        // khớp ý định mặc định "Mua đất" (v1.53.0)
  // v1.53.0 — ý định của người dùng (5 thẻ). Mua đất / canh đất / làm nông mở khu thửa ở đúng tab; đi xem đất, sau lũ mở trang riêng.
  const [intent, setIntent] = useState<Intent>("buy");
  const CH: Record<Intent, Chapter> = { buy: "verify", visit: "plan", watch: "mine", farm: "plan", flood: "plan" };
  function pickIntent(v: Intent) { setIntent(v); setWant(CH[v]); }
  // ?y=visit|watch|farm|flood|buy — phím tắt của ứng dụng đã cài (manifest "shortcuts") chọn sẵn ý định
  useEffect(() => {
    const y = new URLSearchParams(window.location.search).get("y");
    if (y && ["buy", "visit", "watch", "farm", "flood"].includes(y)) {
      pickIntent(y as Intent);
      // v1.55.0 — /mau: "&mau=1" mở thẳng luồng trên thửa mẫu (Tuệ Tĩnh, Hải Phòng — UNOSAT ghi ngập Yagi), Mua đất kèm tin mẫu
      if (new URLSearchParams(window.location.search).get("mau") === "1") {
        if (y === "buy") saveListingDraft(DEMO_LISTING);
        goAs(y as Intent, DEMO_PLOT.lat, DEMO_PLOT.lon, DEMO_PLOT.label);
        return;
      }
      document.getElementById("tim-thua")?.scrollIntoView({ block: "start" });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  function go(la: number, lo: number, lab?: string, area?: boolean) { goAs(intent, la, lo, lab, area, want); }
  function goAs(v: Intent, la: number, lo: number, lab?: string, area?: boolean, ch: Chapter = CH[v]) {
    if (v === "visit") { window.location.href = `/di-xem?lat=${la.toFixed(5)}&lon=${lo.toFixed(5)}`; return; }
    if (v === "flood") { window.location.href = `/thiet-hai?lat=${la.toFixed(5)}&lon=${lo.toFixed(5)}`; return; }
    onStart(la, lo, lab, ch, area);
  }
  const [role, setRole] = useState(ROLES[1].id);
  // C9 (A–Z 26/12/2026): tiện ích trình duyệt "Kiểm bằng TerraTwin" mở /#tin=<nội dung tin rao>. Phần sau # KHÔNG gửi lên máy
  // chủ (không vào log); đọc một lần rồi xoá khỏi thanh địa chỉ, điền vào ô tìm như khi người dùng tự dán tin.
  const [fromExt, setFromExt] = useState<string | null>(null);
  useEffect(() => {
    const h = window.location.hash;
    if (!h.startsWith("#tin=")) return;
    try {
      const txt = decodeURIComponent(h.slice(5)).slice(0, 5000);
      if (txt.trim().length >= 20) { setFromExt(txt); setWant("verify"); setIntent("buy"); }
    } catch { /* chuỗi hỏng — bỏ qua */ }
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }, []);
  useEffect(() => {
    trackEvent("open");
    eudrPublicStats().then(setPs).catch(() => {});
    setDays(Math.max(0, Math.ceil((new Date("2026-12-30T00:00:00+07:00").getTime() - Date.now()) / 86_400_000)));
  }, []);
  useEffect(() => {
    let live = true;
    getScorecard(90).then((r) => live && setSc(r)).catch(() => {});
    return () => { live = false; };
  }, [lang]);
  const logCount = useCountUp(ps?.log_size ?? 0);

  // "Thử ngay": mở thẳng thửa mẫu (ruộng ngập bão Yagi, UNOSAT đã ghi) ở đúng tab. Tab Kiểm chứng thì điền sẵn TIN MẪU
  // (ô kiểm tin ghi rõ là tin soạn để minh hoạ).
  function tryNow(ch: Chapter) {
    if (ch === "verify") saveListingDraft(DEMO_LISTING);
    onStart(DEMO_PLOT.lat, DEMO_PLOT.lon, DEMO_PLOT.label, ch);
  }
  function toSearch(ch?: Chapter) {
    if (ch) setWant(ch);
    // tôn trọng "giảm chuyển động" của hệ điều hành (rà mã PR #102)
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    document.getElementById("tim-thua")?.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
  }
  const r = ROLES.find((x) => x.id === role) ?? ROLES[0];
  const hour = new Date().getHours();

  return (
    <AppShell user={user} onAuth={onAuth}>
      {/* Đèn rọi theo con trỏ trên thẻ năng lực / bước (CSS đọc --mx, --my) */}
      <div className="lp hx" onPointerMove={(e) => {
        const card = (e.target as HTMLElement).closest<HTMLElement>(".hx-cap, .hx-step");
        if (!card) return;
        const r = card.getBoundingClientRect();
        card.style.setProperty("--mx", `${e.clientX - r.left}px`);
        card.style.setProperty("--my", `${e.clientY - r.top}px`);
      }}>
        {/* ── 1. HERO: ảnh vệ tinh THẬT làm nền (ops/page_images.py, Sentinel-2 L2A — không ảnh AI) ── */}
        <section className={`hx-hero${user ? " member" : ""}`}>
          <div className="hx-hero-bg" aria-hidden="true">
            <img src="/img/home-tay-nguyen.webp" width={1200} height={440} alt="" />
            <span className="hx-scrim" />
            <span className="hx-grid" />
            <span className="hx-sweep" />
          </div>
          <div className="hx-copy">
            {user ? (
              <>
                <p className="hx-badge"><span className="lp3-pulse" aria-hidden="true" /> {hour < 11 ? t("Chào buổi sáng", "Good morning") : hour < 18 ? t("Chào buổi chiều", "Good afternoon") : t("Chào buổi tối", "Good evening")}{user.name ? `, ${user.name}` : ""}</p>
                <h1 className="hx-h1">{t("Sự thật về một mảnh đất.", "The truth about a plot of land.")} <span>{t("Hôm nay kiểm thửa nào?", "Which plot today?")}</span></h1>
              </>
            ) : (
              <>
                <p className="hx-badge"><span className="lp3-pulse" aria-hidden="true" /> {t("Radar vệ tinh · ký số · ai cũng kiểm lại được", "Satellite radar · signed · checkable by anyone")}</p>
                <h1 className="hx-h1">{t("Sự thật về một mảnh đất.", "The truth about a plot of land.")}<br />
                  <span>{t("Kiểm lời rao trước khi xuống tiền.", "Check the listing before you pay.")}</span></h1>
                <p className="hx-lede">{t("Đặt từng câu trong tin rao cạnh 9 năm ảnh radar của đúng thửa đó. Câu nào trái dữ liệu — tô đỏ, kèm ngày và nguồn.",
                  "Each claim in the listing, next to 9 years of radar on that exact plot. Contradicted claims turn red — with dates and sources.")}</p>
              </>
            )}
            <div className="hx-cta">
              <button type="button" className="hx-btn" onClick={() => tryNow("verify")}><FileSearch size={18} aria-hidden="true" /> {t("Kiểm một tin đăng mẫu", "Check a sample listing")}</button>
              <button type="button" className="hx-btn ghost" onClick={() => tryNow("plan")}><Waves size={18} aria-hidden="true" /> {t("Xem ngay 9 năm nước của thửa mẫu", "See 9 years of water now")}</button>
            </div>
            <p className="hx-note">{t("Thửa mẫu là thật — UNOSAT ghi ngập ngày 10/9/2024 (bão Yagi). Tin rao do TerraTwin soạn để minh hoạ.",
              "The sample plot is real — UNOSAT mapped it flooded on 10/9/2024 (Typhoon Yagi). The ad is written by TerraTwin for illustration.")}</p>
            {!user && (
              <ul className="hx-chips" aria-label={t("Số liệu thật", "Real figures")}>
                <li><b>9</b> {t("năm ảnh radar", "years of radar")}</li>
                <li><b>60/80</b> {t("điểm UNOSAT đúng", "UNOSAT points")}</li>
                <li><b>153.291</b> {t("tin rao có giá", "priced listings")}</li>
                <li><b>3</b> {t("bản đồ rừng bỏ phiếu", "forest maps vote")}</li>
              </ul>
            )}
          </div>
          <div className="hx-search" id="tim-thua">
            <IntentPicker value={intent} onChange={pickIntent} />
            <p className="ip-sel" aria-live="polite">{intentSub(intent, lang === "en")}
              {intent === "buy" && <> · <Link href="/so-do">{t("Đã có ảnh sổ đỏ? Chụp sổ đối chiếu →", "Have the certificate? Scan it →")}</Link></>}
              {" "}· <Link href="/mau">{t("Chưa có thửa? Xem mẫu từng luồng →", "No plot yet? See each flow on a sample →")}</Link></p>
            <p className="ip-hint">{intentHint(intent, lang === "en")}</p>
            <Start key={fromExt ? "ext" : "q"} initialQuery={fromExt ?? undefined}
                   onPick={(la, lo, lab, area) => go(la, lo, lab, area)} onStory={onStory} onListing={() => pickIntent("buy")} />
          </div>
          <p className="hx-credit">{t("Nền: Sentinel-2 3/2/2026 · mây 2,1% · Copernicus / Planetary Computer", "Backdrop: Sentinel-2 3/2/2026 · cloud 2.1% · Copernicus / Planetary Computer")}</p>
        </section>

        {/* Người quay lại: bảng thửa của mình ngay dưới hero, trải hết chiều ngang */}
        {user && <section className="hx-sec hx-mine"><MyLand user={user} onOpen={(la, lo, lab) => go(la, lo, lab)} /></section>}

        {/* ── 2. BA BƯỚC ── */}
        <section className="hx-sec" aria-labelledby="hx-how">
          <SecHead eyebrow={t("Cách hoạt động", "How it works")} title={t("Ba bước, một phút", "Three steps, one minute")} id="hx-how" />
          <ol className="hx-steps">
            {STEPS.map((s, i) => (
              <li key={s.vi} className="hx-step hx-in">
                <span className="hx-step-n">{String(i + 1).padStart(2, "0")}</span>
                <span className="hx-step-ic"><s.icon size={22} aria-hidden="true" /></span>
                <b>{t(s.vi, s.en)}</b>
                <p>{t(s.subVi, s.subEn)}</p>
              </li>
            ))}
          </ol>
        </section>

        {/* ── 2b. NHÌN NHƯ VỆ TINH NHÌN — ảnh vệ tinh thật, gạt so lớp, bấm điểm ra thông tin (v1.39.0) ── */}
        <section className="hx-sec" aria-labelledby="hx-lens">
          <SecHead eyebrow={t("Ảnh vệ tinh thật · kéo để so", "Real satellite imagery · drag to compare")} title={t("Nhìn như vệ tinh nhìn", "See it the way the satellite does")}
                   sub={t("Cùng một khung đất, hai con mắt: ảnh màu thật và lớp TerraTwin đọc ra — radar thấy nước xuyên mây bão, NDVI thấy cây khoẻ hay đất trống.",
                          "One frame, two eyes: true colour and the layer TerraTwin reads — radar sees water through storm clouds, NDVI sees healthy trees or bare soil.")} id="hx-lens" />
          <LandLens onOpenPlot={() => tryNow("plan")} />
        </section>

        {/* ── 3. TÁM NĂNG LỰC ── */}
        <section className="hx-sec" aria-labelledby="hx-caps">
          <SecHead eyebrow={t("Đang chạy, không phải bản vẽ", "Live, not a mock-up")} title={t("8 năng lực — bấm là chạy", "8 capabilities — click to run")} id="hx-caps" />
          <div className="hx-bento">
            {CAPS.map((c, i) => {
              const body = (
                <>
                  <span className="hx-cap-ic"><c.icon size={i < 2 ? 24 : 20} aria-hidden="true" /></span>
                  <b>{t(...c.name)}</b>
                  <p>{t(...c.see)}</p>
                  {i === 0 && (
                    <span className="hx-cap-img" aria-hidden="true">
                      <img src="/img/kiem-tue-tinh.webp" width={1200} height={440} alt="" loading="lazy" decoding="async" />
                      <small>{t("Thửa mẫu Tuệ Tĩnh, Hải Phòng · Sentinel-2", "Sample plot Tuệ Tĩnh, Hải Phòng · Sentinel-2")}</small>
                    </span>
                  )}
                  {i === 1 && (
                    <span className="hx-cap-verdicts" aria-hidden="true">
                      <span className="bad">{t("Mâu thuẫn", "Contradicted")}</span>
                      <span className="ok">{t("Khớp", "Consistent")}</span>
                      <span className="na">{t("Không đủ dữ liệu", "Not enough data")}</span>
                    </span>
                  )}
                  <span className="hx-cap-go">{t("Thử ngay", "Try it")} <ArrowRight size={14} aria-hidden="true" /></span>
                </>
              );
              const cls = `lp4-cap hx-cap hx-in${i < 2 ? " big" : ""}`;
              return c.go.href
                ? <Link key={c.name[0]} href={c.go.href} className={cls}>{body}</Link>
                : <button key={c.name[0]} type="button" className={cls} onClick={() => tryNow(c.go.ch!)}>{body}</button>;
            })}
          </div>
        </section>

        {/* ── 4. VÌ SAO TIN ĐƯỢC ── */}
        <section className="hx-sec hx-trust" aria-labelledby="hx-trust">
          <SecHead eyebrow={t("Vì sao tin được", "Why you can trust it")} title={t("Chấm bằng dữ liệu người khác làm ra", "Scored against other people's data")}
                   sub={t("Kể cả chỗ còn yếu — mọi lần chấm, cả lần trượt, đều công khai.", "Weak spots included — every evaluation, failures too, is public.")} id="hx-trust" />
          <div className="hx-proof">
            {PROOF.map((x) => (
              <div key={x.b} className="hx-in">
                <b>{lang === "en" && x.bEn ? x.bEn : x.b}</b>
                <span>{t(x.vi, x.en)}</span>
                <small>{t(x.subVi, x.subEn)}</small>
              </div>
            ))}
          </div>
          <p className="lp3-note hx-fine">{t("Chỗ yếu: bản đồ ngập UNOSAT làm từ vệ tinh khác chỉ khớp 6/16 điểm. ", "Weak spot: UNOSAT maps made from other satellites match only 6/16 points. ")}
            <Link href="/mo-hinh">{t("Xem thẻ mô hình", "See model cards")} →</Link></p>

          {/* Sổ điểm tự chấm: dòng tóm tắt luôn hiện, bảng đủ mở khi bấm (không giấu con số xấu — báo bừa hiện ngay dòng đầu) */}
          <details className="hx-score">
            <summary>
              <span className="hx-score-t"><ScanSearch size={18} aria-hidden="true" /> {t("Sổ điểm tự chấm · 90 ngày", "Self-scored log · 90 days")}</span>
              {sc ? (
                <span className="hx-score-k">
                  <span><b>{sc.pod_pct ?? "—"}{sc.pod_pct != null ? "%" : ""}</b> {t("bắt được", "detected")}</span>
                  <span className="bad"><b>{sc.far_pct ?? "—"}{sc.far_pct != null ? "%" : ""}</b> {t("báo bừa", "false alarms")}</span>
                  <span><b>{sc.csi_pct ?? "—"}{sc.csi_pct != null ? "%" : ""}</b> CSI</span>
                </span>
              ) : <span className="hx-score-k"><span>{t("đang tải…", "loading…")}</span></span>}
              <ChevronDown size={18} className="hx-chev" aria-hidden="true" />
            </summary>
            <div className="lp-score"><Scorecard data={sc} /></div>
          </details>

          <LiveStats />
        </section>

        {/* ── 5. CHO AI ── */}
        <section className="hx-sec" aria-labelledby="hx-roles">
          <SecHead eyebrow={t("Bắt đầu theo vai trò", "Start by role")} title={t("Bạn là ai?", "Who are you?")} id="hx-roles" />
          <div className="hx-roles">
            {/* Tab đúng mẫu ARIA (rà mã PR #130): mũi tên/Home/End chuyển vai, chỉ tab đang chọn nằm trong vòng Tab */}
            <div className="hx-role-tabs" role="tablist" aria-label={t("Vai trò", "Role")} aria-orientation="vertical"
                 onKeyDown={(e) => {
                   const i = ROLES.findIndex((x) => x.id === role);
                   const k = e.key === "ArrowDown" || e.key === "ArrowRight" ? i + 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? i - 1
                     : e.key === "Home" ? 0 : e.key === "End" ? ROLES.length - 1 : null;
                   if (k == null) return;
                   e.preventDefault();
                   const next = ROLES[(k + ROLES.length) % ROLES.length].id;
                   setRole(next);
                   document.getElementById(`hx-tab-${next}`)?.focus();
                 }}>
              {ROLES.map((x) => (
                <button key={x.id} id={`hx-tab-${x.id}`} type="button" role="tab" aria-selected={role === x.id} aria-controls="hx-role-panel"
                        tabIndex={role === x.id ? 0 : -1} className={role === x.id ? "on" : ""} onClick={() => setRole(x.id)}>
                  <x.icon size={18} aria-hidden="true" /> {t(x.vi, x.en)}
                </button>
              ))}
            </div>
            <div className="hx-role-body" role="tabpanel" id="hx-role-panel" aria-labelledby={`hx-tab-${r.id}`} key={r.id}>
              <p>{t(r.whyVi, r.whyEn)}</p>
              <div className="hx-role-go">
                {r.go.map((g) => g.href
                  ? <Link key={g.vi} href={g.href} className="hx-go">{t(g.vi, g.en)} <ArrowRight size={15} aria-hidden="true" /></Link>
                  : <button key={g.vi} type="button" className="hx-go" onClick={() => toSearch("verify")}>{t(g.vi, g.en)} <ArrowRight size={15} aria-hidden="true" /></button>)}
              </div>
            </div>
          </div>
        </section>

        {/* ── 6. EUDR ── */}
        <section className="hx-sec hx-eudr">
          <div className="hx-eudr-copy">
            <p className="eu-eyebrow">{t("Chương 2 · EUDR", "Chapter 2 · EUDR")}{days != null ? ` · ${t(`còn ${days} ngày tới hạn 30/12/2026`, `${days} days to 30/12/2026`)}` : ""}</p>
            <h2 className="hx-h2">{t("Chứng minh vườn không phá rừng", "Prove a plot is deforestation-free")}</h2>
            <p className="hx-sub">{t("Cà phê, cao su, gỗ, ca cao vào EU phải kèm toạ độ thửa và bằng chứng không phá rừng sau 31/12/2020.",
              "Coffee, rubber, wood and cocoa entering the EU need plot coordinates and proof of no deforestation after 31/12/2020.")}</p>
            <ol className="hx-flow">{EUDR_STEPS.map((s) => <li key={s.vi}><s.icon size={16} aria-hidden="true" /> {t(s.vi, s.en)}</li>)}</ol>
            <div className="hx-cta">
              <Link href="/eudr" className="hx-btn"><Footprints size={18} aria-hidden="true" /> {t("Lấy ranh và kiểm một vườn", "Map and check a plot")}</Link>
              <Link href="/eudr?tab=lo" className="hx-btn ghost"><ClipboardList size={18} aria-hidden="true" /> {t("Doanh nghiệp: kiểm cả lô", "Exporters: check a set")}</Link>
            </div>
            <dl className="hx-mini">
              <div><dt>{ps ? logCount.toLocaleString(lang === "en" ? "en-GB" : "vi-VN") : "—"}</dt><dd>{t("hồ sơ đã ký trong sổ công khai (RFC 6962)", "signed records in the public log (RFC 6962)")}</dd></div>
              <div><dt>{t("0đ", "$0")}</dt><dd>{t("cho nông hộ", "for farmers")}</dd></div>
            </dl>
          </div>
          <ScanDemo />
        </section>

        {/* ── 7. SO VỚI CHATBOT ── */}
        <section className="hx-sec" aria-labelledby="hx-vs">
          <SecHead eyebrow={t("Câu hay được hỏi", "Often asked")} title={t("Sao không chụp ảnh gửi ChatGPT?", "Why not just ask ChatGPT?")} id="hx-vs" />
          <div className="hx-vs" role="table" aria-label={t("So sánh chatbot AI với TerraTwin", "AI chatbot vs TerraTwin")}>
            <div className="hx-vs-row head" role="row"><span role="columnheader" /><span role="columnheader">{t("Chatbot AI", "AI chatbot")}</span><span role="columnheader" className="tt">TerraTwin</span></div>
            {VS.map((row) => (
              <div key={row[0]} className="hx-vs-row hx-in" role="row">
                <b role="rowheader">{t(row[0], row[1])}</b>
                <span role="cell" className="no"><X size={14} aria-hidden="true" /> {t(row[2], row[3])}</span>
                <span role="cell" className="tt"><Check size={14} aria-hidden="true" /> {t(row[4], row[5])}</span>
              </div>
            ))}
          </div>
        </section>

        {/* ── Lời kêu gọi cuối ── */}
        <section className="hx-final">
          <h2>{t("Mảnh đất của bạn ở đâu?", "Where is your land?")}</h2>
          <p>{t("Mọi tài khoản đủ mọi tính năng — không cần nâng cấp.", "Every account gets every feature — no upgrade needed.")}</p>
          <div className="hx-cta">
            <button type="button" className="hx-btn" onClick={() => toSearch()}><MapPin size={18} aria-hidden="true" /> {t("Tìm thửa của tôi", "Find my plot")}</button>
            <button type="button" className="hx-btn ghost" onClick={onWorkspace}>{t("Khu làm việc", "Workspace")}</button>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
