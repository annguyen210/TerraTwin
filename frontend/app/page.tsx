"use client";
import { Brain, Clapperboard, Dna, Handshake, Hourglass, Palette, ScrollText, TreePine, Save, FileText, LifeBuoy, LayoutGrid, FileSignature, Radar, ShieldCheck, Layers, Crosshair, Copy, Check } from "lucide-react";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import {
  assess,
  fetchMeRetry,
  getModules,
  getTerraScore,
  getToken,
  trackEvent,
  type Assessment,
  type AuthUser,
  type ModuleInfo,
  type TerraScore,
} from "@/lib/api";
import type { HeatmapResult, WaterScene } from "@/lib/api";
import AppShell from "@/components/AppShell";
import Link from "next/link";
import Start from "@/components/Start";
import Landing from "@/components/Landing";
import { useLang } from "@/lib/i18n";
import TerraBadge from "@/components/TerraBadge";
import PlotSummary from "@/components/PlotSummary";
import PlotHeadline from "@/components/PlotHeadline";
import ModuleIcon from "@/components/ModuleIcon";
import { inVietnam, outsideMessage } from "@/lib/geo";

const MapView = dynamic(() => import("@/components/MapView"), { ssr: false });

// Trang chủ cho khách MỚI chỉ hiện Landing. Khu làm việc thửa (kế hoạch, bằng chứng, công cụ chuyên sâu,
// thửa đã lưu) chỉ tải mã khi người dùng chọn thửa — trước đây tất cả nằm trong bundle đầu, Lighthouse đo
// TBT 970 ms trên điện thoại (9/10/2026).
const Answer = dynamic(() => import("@/components/Answer"));
const ListingCheck = dynamic(() => import("@/components/ListingCheck"));
const LegalCheck = dynamic(() => import("@/components/LegalCheck"));
const WaterHistory = dynamic(() => import("@/components/WaterHistory"));
const LandChangeAI = dynamic(() => import("@/components/LandChangeAI"));
const SimilarPlaces = dynamic(() => import("@/components/SimilarPlaces"));
const Climate2050 = dynamic(() => import("@/components/Climate2050"));
const PhotoCheckLocal = dynamic(() => import("@/components/PhotoCheckLocal"), { ssr: false });
const PlotPlan = dynamic(() => import("@/components/PlotPlan"));
const Story = dynamic(() => import("@/components/Story"));
const MyLand = dynamic(() => import("@/components/MyLand"));
const Onboarding = dynamic(() => import("@/components/Onboarding"));
const Alerts = dynamic(() => import("@/components/Alerts"));
const Heatmap = dynamic(() => import("@/components/Heatmap"));
const ResultsPanel = dynamic(() => import("@/components/ResultsPanel"));
const Copilot = dynamic(() => import("@/components/Copilot"));
const Backtest = dynamic(() => import("@/components/Backtest"));
const Overview = dynamic(() => import("@/components/Overview"));
const Portfolio = dynamic(() => import("@/components/Portfolio"));
const WatchHere = dynamic(() => import("@/components/WatchHere"));
const ModelCard = dynamic(() => import("@/components/ModelCard"));
const ChangeDetect = dynamic(() => import("@/components/ChangeDetect"));

// P4 — 13 panel "xem sâu" chỉ tải mã khi người dùng THỰC SỰ bấm vào (mỗi cái
// gate sau `deep === "..."` hoặc mở như lớp phủ riêng, xem DEEP/Workspace bên
// dưới) — trước đây cả 13 nằm chung bundle ban đầu dù phần lớn người dùng
// không bao giờ mở tới quá vài cái, nặng cho trang đón vốn cần tải nhanh.
const FieldMode = dynamic(() => import("@/components/FieldMode"));
const WhatIf = dynamic(() => import("@/components/WhatIf"));
const Future = dynamic(() => import("@/components/Future"));
const Insights = dynamic(() => import("@/components/Insights"));
const TimeLapse = dynamic(() => import("@/components/TimeLapse"));
const Genome = dynamic(() => import("@/components/Genome"));
const DesignStudio = dynamic(() => import("@/components/DesignStudio"));
const Knowledge = dynamic(() => import("@/components/Knowledge"));
const Feedback = dynamic(() => import("@/components/Feedback"));
const Mrv = dynamic(() => import("@/components/Mrv"));
const Provenance = dynamic(() => import("@/components/Provenance"));
const Timeline = dynamic(() => import("@/components/Timeline"));
const Workspace = dynamic(() => import("@/components/Workspace"));
const MoistureMap = dynamic(() => import("@/components/MoistureMap"));
const BasemapInfo = dynamic(() => import("@/components/BasemapInfo"));

// Sáu luồng "xem sâu" gắn với một thửa cụ thể. Gom vào một dãy nút thay vì đổ
// hết ra: mỗi cái tốn từ vài giây tới hai phút để chạy, mở tất cả cùng lúc vừa
// chậm vừa đốt hạn mức của các nguồn dữ liệu miễn phí.
const DEEP = [
  { id: "playback", icon: Clapperboard, label: "Diễn tiến", flow: "C02+C06 trên bản đồ" },
  { id: "timelapse", icon: Hourglass, label: "Tua 10 năm", flow: "C04 Time-Lapse" },
  { id: "genome", icon: Dna, label: "Vùng giống", flow: "S04 Twin Genome" },
  { id: "design", icon: Palette, label: "Trồng gì", flow: "U03 Design Studio" },
  { id: "knowledge", icon: Handshake, label: "Kinh nghiệm", flow: "U02 Marketplace" },
  { id: "mrv", icon: TreePine, label: "Carbon", flow: "C07 MRV" },
  { id: "provenance", icon: ScrollText, label: "Truy xuất", flow: "SUP-12 Chuỗi cung ứng" },
  { id: "model", icon: Brain, label: "Mô hình", flow: "S09 Model đã huấn luyện" },
] as const;

// Nhóm theo THỨ NGƯỜI DÙNG ĐANG LO, không theo loại cảm biến.
//
// Trước đây là "Nhóm A · Quang học", "Nhóm B · Radar & địa hình" — cách phân
// loại của kỹ sư. Người trồng lúa không nghĩ "vấn đề của tôi thuộc quang học
// hay radar"; họ nghĩ "ruộng tôi sắp mặn không". Cùng một danh sách mô-đun,
// nhưng xếp theo nỗi lo thì người ta tự tìm được, xếp theo cảm biến thì phải
// học cấu trúc bên trong phần mềm trước đã.
const GROUPS: Record<string, [string, string]> = {
  A: ["Cây trồng & vật nuôi", "Crops & livestock"],
  B: ["Thiên tai & đất đai", "Disasters & land"],
  C: ["Tài chính & năng lượng", "Finance & energy"],
  D: ["Đô thị, mỏ & chuỗi cung ứng", "Urban, mining & supply chain"],
};

export default function Home() {
  const { t, lang } = useLang();
  const [modules, setModules] = useState<ModuleInfo[]>([]);
  const [active, setActive] = useState("salinity");
  const [result, setResult] = useState<Assessment | null>(null);
  const [terra, setTerra] = useState<TerraScore | null>(null);
  // Mối đe doạ ngoài 5 hiểm hoạ thời tiết của lượt QUÉT gần nhất (lượt sâu mới có lũ thượng nguồn). Giữ riêng: run() gọi
  // /api/terrascore khi đổi mô-đun và ghi đè terra bằng bản KHÔNG có other_threats — thẻ sẽ quay lại "yên" nhầm.
  // Gắn toạ độ: chỉ dùng khi khớp thửa đang mở — đổi thửa thì mối đe doạ của thửa cũ không hiện dù một nhịp (CodeAnt #66).
  const [threats, setThreats] = useState<Pick<TerraScore, "other_threats" | "observed_threats"> & { at?: { lat: number; lon: number } }>({});
  const [story, setStory] = useState(false);
  const [coord, setCoord] = useState<{ lat: number; lon: number } | null>(null);
  // Chốt chặn chung: toạ độ ngoài Việt Nam (từ bất kỳ nguồn nào) không được gửi lên API.
  const [outside, setOutside] = useState<string | null>(null);
  const [area, setArea] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [flyTo, setFlyTo] = useState<{ lat: number; lon: number; key: number } | null>(null);
  const [tab, setTab] = useState<"detail" | "overview">("detail");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [heat, setHeat] = useState<HeatmapResult | null>(null);
  const [workspace, setWorkspace] = useState(false);
  // Cột phải hẹp nên KHÔNG đổ hết mọi luồng ra cùng lúc: mở đủ thứ một lúc thì
  // người dùng phải cuộn qua sáu bảng mới thấy được kết quả module đang xem.
  const [placeLabel, setPlaceLabel] = useState<string | undefined>();
  // Góp ý dùng thử 7/11/2026: tìm "Châu Đốc" ra ĐIỂM GIỮA thành phố mà thẻ gọi là "Thửa đang xem" và chấm điểm luôn —
  // người mua tưởng là kết quả cho lô của mình. Điểm từ địa danh thì gọi là khu vực và nhắc kéo tới đúng thửa.
  const [areaPick, setAreaPick] = useState(false);
  // Danh sách mô-đun gập lại trên điện thoại — nó là công cụ đào sâu, không
  // phải cửa vào. Trên máy tính CSS bỏ qua trạng thái này.
  const [railOpen, setRailOpen] = useState(false);
  // Mức rủi ro cao nhất của thửa vừa quét — dùng để tô khung trên bản đồ.
  const [plotRisk, setPlotRisk] = useState<string>("safe");
  // Bố cục 3.0: bản đồ lớn làm phần chính, nội dung chia CHƯƠNG (thay ba cột "danh sách
  // mô-đun trái / phân tích phải" — người dùng thấy giống công cụ phụ thuộc AI, rối mắt).
  const [chapter, setChapter] = useState<"plan" | "mine" | "verify" | "tools">("plan");
  // GĐ1 — thẻ thửa trên điện thoại là TẤM TRƯỢT 3 nấc (thấy tên thửa · nửa màn · toàn màn); máy tính bỏ qua.
  const [sheet, setSheet] = useState<"peek" | "half" | "full">("half");
  const drag = useRef<{ y: number } | null>(null);
  const SNAPS = ["peek", "half", "full"] as const;
  // v1.71.0 — Lịch sử nước nay gắn sẵn ở mọi tab: rời tab Hồ sơ thì gỡ cảnh radar đang chọn khỏi bản đồ chung (rà mã PR #173)
  useEffect(() => { if (chapter !== "plan") setRadar(null); }, [chapter]);

  function switchChapter(id: "plan" | "mine" | "verify" | "tools") {
    if (sheet === "peek") setSheet("half");
    // View Transitions: đổi chương mờ chéo < 300 ms; trình duyệt không hỗ trợ hoặc bật giảm chuyển động thì đổi ngay.
    const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown };
    if (doc.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) doc.startViewTransition(() => setChapter(id));
    else setChapter(id);
  }
  function gripDown(e: React.PointerEvent) { drag.current = { y: e.clientY }; (e.target as HTMLElement).setPointerCapture?.(e.pointerId); }
  function gripUp(e: React.PointerEvent) {
    const start = drag.current; drag.current = null;
    const i = SNAPS.indexOf(sheet);
    if (!start) return;
    const dy = e.clientY - start.y;
    if (Math.abs(dy) < 8) setSheet(SNAPS[(i + 1) % 3]);                 // chạm = sang nấc kế tiếp
    else if (dy < -40) setSheet(SNAPS[Math.min(2, i + 1)]);            // kéo lên
    else if (dy > 40) setSheet(SNAPS[Math.max(0, i - 1)]);             // kéo xuống
  }
  const [radar, setRadar] = useState<WaterScene | null>(null);   // GĐ2 — lớp radar theo thanh thời gian
  const [deep, setDeep] = useState<
    | "none" | "playback" | "timelapse" | "genome" | "design" | "knowledge"
    | "mrv" | "provenance" | "model"
  >("none");

  const [modErr, setModErr] = useState<string | null>(null);
  // v1.42.0: nút chép toạ độ ở đầu thẻ thửa — nhớ ĐÚNG toạ độ đã chép (đổi thửa thì dấu ✓ không còn — rà mã PR #135)
  const [copiedAt, setCopiedAt] = useState<string | null>(null);
  const loadModules = useCallback(() => {
    setModErr(null);
    getModules()
      .then(setModules)
      .catch((e) => setModErr(e.message));
  }, []);
  useEffect(() => { loadModules(); }, [lang, loadModules]);

  // Khôi phục phiên đăng nhập nếu token còn hiệu lực.
  useEffect(() => {
    if (!getToken()) return;
    fetchMeRetry()                                     // máy chủ đang thức → thử lại, không tự coi là đăng xuất
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  const run = useCallback(
    async (moduleId: string, lat: number, lon: number, areaHa?: number) => {
      setLoading(true);
      setErr(null);
      try {
        const [a, t] = await Promise.all([
          assess(moduleId, lat, lon, areaHa),
          getTerraScore(lat, lon),
        ]);
        setResult(a);
        setTerra(t);
      } catch (e: any) {
        setErr(e.message);
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  // Đổi ngôn ngữ khi tab "Chi tiết module" đã có kết quả rồi thì phải gọi lại
  // — nếu không, assess/terrascore vẫn giữ nguyên bản tiếng Việt đã tải trước
  // đó (URL có ?lang= nhưng không ai gọi lại thì vô nghĩa).
  useEffect(() => {
    if (coord && result) run(active, coord.lat, coord.lon, area);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang]);

  const onPick = useCallback(
    (lat: number, lon: number, areaHa?: number) => {
      if (!inVietnam(lat, lon)) { setOutside(outsideMessage(lat, lon)); return; }
      setOutside(null);
      trackEvent("pick_plot");                          // GĐ7 — bước "chọn thửa" của phễu (ẩn danh)
      setCoord({ lat, lon });
      setTerra(null);                                   // v1.71.0 — điểm số thửa cũ không được chặn radar của thửa mới (rà mã PR #173)
      setArea(areaHa);
      setPlaceLabel(undefined);
      setAreaPick(false);
      // KHÔNG gọi run() ở đây nữa. Khối Answer bên phải chạy /api/scan, mà
      // scan đã tính sẵn CẢ TerraScore lẫn kết quả từng mô-đun. Gọi thêm
      // assess + terrascore là làm lại đúng việc đó lần thứ hai, và ba lời gọi
      // nặng tranh nhau sáu khe mạng: đo trong trình duyệt thật thấy câu trả
      // lời đầu tiên ở một tỉnh mới mất 84 giây, trong khi gọi tuần tự chỉ 17.
    },
    [],
  );

  // Từ màn hình đầu: có tên nơi, và bay bản đồ tới đó.
  const onStart = useCallback(
    (lat: number, lon: number, label?: string, ch?: "plan" | "mine" | "verify" | "tools", area?: boolean) => {
      if (!inVietnam(lat, lon)) { setOutside(outsideMessage(lat, lon)); return; }
      setOutside(null);
      trackEvent("pick_plot");
      if (ch) setChapter(ch);                           // "Thử ngay" ở trang đầu mở đúng tab của thửa
      setCoord({ lat, lon });
      setTerra(null);
      setArea(undefined);
      setPlaceLabel(label);
      setAreaPick(!!area);
      setFlyTo({ lat, lon, key: Date.now() });
    },
    [],
  );

  // v1.58.0 — /?lat=…&lon=… mở thẳng thửa đó (nút "Rủi ro 7 ngày tới" ở trang thửa từng dẫn về trang đầu trống)
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const la = parseFloat(q.get("lat") ?? ""), lo = parseFloat(q.get("lon") ?? "");
    // chỉ toạ độ TerraTwin phục vụ (Việt Nam) — ngoài vùng thì onStart chỉ đặt thông báo mà trang đầu không hiện → bỏ qua cho rõ
    if (Number.isFinite(la) && Number.isFinite(lo) && inVietnam(la, lo)) onStart(la, lo, undefined, "plan");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function selectModule(id: string) {
    setActive(id);
    setTab("detail");
    setChapter("tools");
    if (coord) run(id, coord.lat, coord.lon, area);
    // 30/11/2026 — kết quả hiện bên dưới lưới 18 công cụ mà trang không cuộn tới: người dùng tưởng bấm không ăn.
    window.setTimeout(() => document.querySelector(".pw-detail")?.scrollIntoView({ behavior: "smooth", block: "start" }), 350);
  }

  const loadPlot = useCallback(
    (lat: number, lon: number) => {
      if (!inVietnam(lat, lon)) { setOutside(outsideMessage(lat, lon)); return; }
      setOutside(null);
      setCoord({ lat, lon });
      setArea(undefined);
      setAreaPick(false);                               // thửa đã lưu là thửa thật, không phải điểm giữa khu vực
      setFlyTo({ lat, lon, key: Date.now() });
      run(active, lat, lon, undefined);
    },
    [active, run],
  );

  const grouped: Record<string, ModuleInfo[]> = {};
  for (const m of modules) (grouped[m.group] ??= []).push(m);

  // CHƯA chọn thửa → trang ĐÓN rộng, phân mục rõ (thay 3 cột chật). Chọn xong
  // (coord có giá trị) mới rơi xuống bố cục app làm việc bên dưới.
  // Hook phải đứng TRƯỚC mọi lệnh return sớm (E2E #178: đặt sau "if (!coord) return" làm vỡ trang khi mở thửa).
  useEffect(() => { setThreats({}); }, [coord?.lat, coord?.lon]);   // đổi thửa → bỏ mối đe doạ của thửa cũ
  // Hàm ổn định: viết thẳng trong JSX thì mỗi lần vẽ lại là hàm mới → effect trong Answer chạy lại → setTerra → vẽ lại
  // → "Maximum update depth exceeded".
  const onTerra = useCallback((x: TerraScore) => {
    setTerra(x);
    setThreats({ other_threats: x.other_threats ?? [], observed_threats: x.observed_threats ?? [], at: x.location });
  }, []);
  const onDetail = useCallback(() => { setTab("overview"); setChapter("tools"); }, []);
  if (!coord) {
    return (
      <>
        {story && (
          <Story onClose={() => setStory(false)} onExplore={onStart} />
        )}
        {workspace && (
          <Workspace
            user={user}
            coord={coord}
            area={area}
            onClose={() => setWorkspace(false)}
            onOpenPlot={(lat, lon) => {
              setWorkspace(false);
              loadPlot(lat, lon);
            }}
          />
        )}
        <Landing
          user={user}
          onAuth={setUser}
          onStart={onStart}
          onStory={() => setStory(true)}
          onLoad={loadPlot}
          onWorkspace={() => setWorkspace(true)}
          modules={modules}
        />
      </>
    );
  }

  const serviceable = terra?.region?.serviceable !== false;
  // GĐ1 kế hoạch tổng — thẻ thửa: Hồ sơ · Canh đất · Kiểm chứng; 18 công cụ lùi vào "Chuyên sâu".
  const CHAPTERS: { id: "plan" | "mine" | "verify" | "tools"; vi: string; en: string; icon: typeof FileText; n?: number }[] = [
    { id: "plan", vi: "Hồ sơ", en: "Dossier", icon: FileText },
    { id: "mine", vi: "Canh đất", en: "Watch", icon: Radar },
    { id: "verify", vi: "Kiểm chứng", en: "Verify", icon: ShieldCheck },
    // E2E tìm tab theo tên "Chuyên sâu" — số công cụ thành huy hiệu, tên tab vẫn bắt đầu bằng "Chuyên sâu"
    { id: "tools", vi: "Chuyên sâu", en: "In depth", icon: Layers, n: modules.length || 18 },
  ];
  function compareHere() {
    // Thêm thửa đang xem vào danh sách so sánh (tối đa 4, lưu trên máy) rồi mở /so-sanh.
    let cur: { lat: number; lon: number; name?: string }[] = [];
    try { cur = JSON.parse(localStorage.getItem("tt-compare") || "[]"); } catch { /* bỏ qua */ }
    if (!cur.some((x) => Math.abs(x.lat - coord!.lat) < 1e-5 && Math.abs(x.lon - coord!.lon) < 1e-5))
      cur = [...cur, { lat: coord!.lat, lon: coord!.lon, name: placeLabel ?? undefined }].slice(-4);
    try { localStorage.setItem("tt-compare", JSON.stringify(cur)); } catch { /* bỏ qua */ }
    window.location.href = "/so-sanh";
  }

  return (
    <AppShell user={user} onAuth={setUser} wide>
      {story && <Story onClose={() => setStory(false)} onExplore={onStart} />}
      <div className={`pw pw-full sheet-${sheet}`}>
        <section className="pw-hero">
          <div className="pw-map">
            <MapView onPick={onPick} flyTo={flyTo} heat={heat} plot={coord ? { ...coord, spanM: 1000, risk: plotRisk } : null} radar={radar}
                     onMove={() => { if (window.matchMedia("(max-width: 860px)").matches) setSheet("peek"); }} />
          </div>
        </section>

        <aside className="pw-panel" aria-label={t("Thẻ thửa", "Plot card")}>
          <button type="button" className="pw-grip" onPointerDown={gripDown} onPointerUp={gripUp}
                  onKeyDown={(e) => { if (e.key === "ArrowUp") setSheet(SNAPS[Math.min(2, SNAPS.indexOf(sheet) + 1)]); if (e.key === "ArrowDown") setSheet(SNAPS[Math.max(0, SNAPS.indexOf(sheet) - 1)]); }}
                  aria-label={t(`Kéo hoặc bấm để đổi cỡ thẻ thửa (đang: ${{ peek: "thu gọn", half: "nửa màn", full: "toàn màn" }[sheet]})`,
                                `Drag or tap to resize the plot card (now: ${sheet})`)}><span /></button>
          {/* 30/11/2026: ch-<tab> — bản điện thoại ẩn ô "7 ngày tới" ở tab Hồ sơ (Bức tranh nhanh đã có ô này) cho thẻ đầu gọn. */}
          <div className={`pw-card tt-reveal ch-${chapter}`}>
            {outside && <p className="bat-err" role="alert">{outside}</p>}
            <p className="eu-eyebrow pw-eyebrow"><span className="pw-live" aria-hidden="true" />{areaPick ? t("Khu vực đang xem", "Area in view") : t("Thửa đang xem", "Current plot")}</p>
            <h1>{placeLabel ?? t("Thửa đã chọn", "Selected plot")}</h1>
            {/* v1.71.0 — câu trả lời (hoặc tiến độ radar thật) ngay dưới tên thửa, ở MỌI tab: đo 1/1/2027, người mới gõ toạ độ thửa
                mình thấy tab "Kiểm chứng" không một con số; thửa mẫu thì câu trả lời nằm dưới mép màn hình điện thoại. */}
            {serviceable && !areaPick && (
              <PlotHeadline lat={coord.lat} lon={coord.lon} onOpen={() => {
                switchChapter("plan");
                // v1.71.1 — kiểm production: cuộn lúc 350 ms khi hiệu ứng chuyển tab chưa xong → khối còn ẩn, không cuộn. Dò tới khi
                // khối Lịch sử nước HIỆN (≤ 8 giây) rồi mới cuộn.
                let tries = 0;
                const seek = () => {
                  const el = document.querySelector<HTMLElement>(".pw-body-keep .wh");
                  if (el && el.offsetParent !== null) {
                    el.scrollIntoView({ behavior: "smooth", block: "start" });
                    // tiêu điểm bàn phím / trình đọc màn hình tới đúng phần vừa cuộn tới (rà mã PR #174)
                    if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
                    el.focus({ preventScroll: true });
                  } else if (++tries < 40) window.setTimeout(seek, 200);      // ≤ 8 giây (rà mã PR #174)
                };
                window.setTimeout(seek, 100);
              }} />
            )}
            {areaPick && <p className="pw-area-note">{t("Đây là điểm giữa của khu vực, CHƯA phải thửa của bạn — kéo bản đồ cho đúng thửa vào ô ngắm ✛ rồi bấm “Phân tích đúng thửa ở giữa”.",
              "This is the centre of the area, NOT your plot yet — drag the map so your plot sits in the ✛ crosshair, then tap “Analyze the plot at center”.")}</p>}
            <p className="pw-coord">
              <Crosshair size={14} aria-hidden="true" className="ui-ic" />
              <span>{coord.lat.toFixed(5)}, {coord.lon.toFixed(5)}{area != null ? ` · ${area} ha` : ""}</span>
              <button type="button" className="pw-copy" aria-label={t("Chép toạ độ", "Copy coordinates")} title={t("Chép toạ độ", "Copy coordinates")}
                      onClick={() => {
                        const txt = `${coord.lat.toFixed(5)}, ${coord.lon.toFixed(5)}`;
                        // Trình duyệt không cho dùng bộ nhớ tạm (http, khung nhúng…) → bỏ qua êm, không văng lỗi
                        if (!navigator.clipboard?.writeText) return;
                        navigator.clipboard.writeText(txt).then(() => { setCopiedAt(txt); window.setTimeout(() => setCopiedAt((v) => (v === txt ? null : v)), 1500); }).catch(() => {});
                      }}>
                {copiedAt === `${coord.lat.toFixed(5)}, ${coord.lon.toFixed(5)}` ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
              </button>
            </p>
            <BasemapInfo lat={coord.lat} lon={coord.lon} />
            {terra && serviceable && terra.grade !== "—" && <TerraBadge t={{ ...terra, ...(threats.at && Math.abs(threats.at.lat - coord.lat) < 1e-4 && Math.abs(threats.at.lon - coord.lon) < 1e-4 ? threats : {}) }} />}
            <div className="pw-card-actions">
              {/* Trục chính là HỒ SƠ ĐẤT (báo cáo 12/10/2026, mục 9) — EUDR nằm trong mục Doanh nghiệp. */}
              {/* Kiểm như người dùng 26/12/2026: tìm "Ba Tri" ra ĐIỂM GIỮA thị trấn mà nút phát hành hồ sơ vẫn bấm được — hồ sơ ký số
                  phải cho ĐÚNG thửa, không cho tâm một địa danh. Kéo bản đồ cho thửa vào ô ngắm rồi bấm phân tích mới mở. */}
              <button className="bat-btn" disabled={!serviceable || areaPick}
                      title={areaPick ? t("Đây mới là điểm giữa khu vực — kéo bản đồ cho đúng thửa vào ô ngắm ✛ rồi bấm “Phân tích đúng thửa ở giữa” để phát hành hồ sơ.",
                                          "This is only the centre of the area — move your plot into the ✛ crosshair and tap “Analyze the plot at center” to issue a dossier.")
                             : serviceable ? undefined : t("Không phát hành hồ sơ cho điểm này — xem lý do bên dưới.", "No dossier for this point — see why below.")}
                      onClick={() => {
                switchChapter("plan");
                window.setTimeout(() => {
                  const b = document.querySelector<HTMLButtonElement>(".plan-issue-btn");
                  b?.scrollIntoView({ behavior: "smooth", block: "center" }); b?.focus({ preventScroll: true });
                }, 400);
              }}><FileSignature size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Phát hành hồ sơ đất", "Issue land dossier")}</button>
              {/* Góp ý dùng thử 7/11/2026: nút lưu nằm sâu dưới tab Canh đất, sau cả phần độ ẩm tán lá — người dùng không thấy. */}
              <button className="bat-btn ghost" disabled={!serviceable} onClick={() => {
                switchChapter("mine");
                // Danh mục thửa nạp động: dò lại mỗi 200 ms tới 4 giây thay vì một lần sau 400 ms.
                let tries = 0;
                const seek = () => {
                  const b = document.querySelector<HTMLButtonElement>(".pf-actions button");
                  if (b) { b.scrollIntoView({ behavior: "smooth", block: "center" }); b.focus({ preventScroll: true }); }
                  else if (++tries < 20) window.setTimeout(seek, 200);
                };
                window.setTimeout(seek, 200);
              }}><Save size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Lưu thửa", "Save plot")}</button>
              {/* 6/12/2026: báo cáo thẩm định in A4 / PDF cho ngân hàng, bảo hiểm (app/bao-cao) */}
              <Link prefetch={false} className={`bat-btn ghost${serviceable ? "" : " disabled"}`} aria-disabled={!serviceable} title={t("Báo cáo thẩm định in A4 / PDF", "Printable appraisal report")}
                    href={serviceable ? `/bao-cao?lat=${coord.lat.toFixed(6)}&lon=${coord.lon.toFixed(6)}` : "#"}>
                <FileText size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Báo cáo", "Report")}</Link>
              {/* 6/12/2026: gói dùng khi mất sóng cho đúng chỗ này (app/san-sang) */}
              <Link prefetch={false} className={`bat-btn ghost${serviceable ? "" : " disabled"}`} aria-disabled={!serviceable} title={t("Gói dùng khi mất sóng cho đúng chỗ này", "No-signal pack for this spot")}
                    href={serviceable ? `/san-sang?lat=${coord.lat.toFixed(5)}&lon=${coord.lon.toFixed(5)}` : "#"}>
                <LifeBuoy size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Gói mất sóng", "Offline pack")}</Link>
              <button className="bat-btn ghost pw-ws-btn" onClick={() => setWorkspace(true)}><LayoutGrid size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Khu làm việc", "Workspace")}</button>
            </div>
            <small className="pw-tip">{t("Bấm vào bản đồ để đổi thửa, hoặc vẽ một vùng.", "Click the map to change plot, or draw an area.")}</small>
          </div>

        {loading && <div className="pw-loading"><div className="tt-skel" /></div>}
        {err && <p className="err pw-err">{err}</p>}
        {terra?.region && terra.region.serviceable === false && (
          <div className="offsite pw-err">
            <b>{terra.region.kind === "sea" ? t("Đây là mặt nước", "This is open water")
              : terra.region.kind === "inland_water" ? t("Điểm này nằm trên mặt nước thường xuyên (sông/kênh/ao)", "This point is on permanent water (river/canal/pond)")
              : `${t("Ngoài phạm vi phục vụ", "Outside service area")}${terra.region.country ? ` (${terra.region.country.toUpperCase()})` : ""}`}</b>
            <p>{terra.region.note}</p>
            {terra.region.caveat && <p className="doc-note">{terra.region.caveat}</p>}
          </div>
        )}

        <nav className="pw-tabs" role="tablist">
          {CHAPTERS.map((c) => (
            <button key={c.id} role="tab" aria-selected={chapter === c.id} className={chapter === c.id ? "on" : ""} onClick={() => switchChapter(c.id)}>
              <c.icon size={15} strokeWidth={2} aria-hidden="true" className="pw-tab-ic" /> <span>{t(c.vi, c.en)}</span>
              {c.n ? <i className="pw-tab-n" aria-label={t(`${c.n} công cụ`, `${c.n} tools`)}>{c.n}</i> : null}
            </button>
          ))}
        </nav>

        {/* Gợi ý lần đầu NẰM TRONG thẻ thửa, dưới hàng tab — không ghim đè lên bản đồ / nút kéo / tab (trên điện thoại
            bản ghim cũ che nút kéo tấm thẻ khi mở toàn màn — E2E 13/10/2026). */}
        <Onboarding />

        {/* v1.71.0 — Bức tranh nhanh + Lịch sử nước GẮN SẴN ở mọi tab (ẩn khi không ở Hồ sơ): radar bắt đầu đọc NGAY khi mở thửa,
            không đợi người dùng tự chuyển sang tab Hồ sơ (đo 1/1/2027: radar ngồi không 37 giây vì thửa mở ở tab Kiểm chứng).
            Máy chủ gộp lượt đọc trùng toạ độ — không thêm việc. */}
        {/* điểm giữa một khu vực (areaPick) chưa phải thửa: chỉ đọc radar khi người dùng mở tab Hồ sơ (rà mã PR #173) */}
        {(chapter === "plan" || !areaPick) && (
          <div className="pw-body pw-body-keep" hidden={chapter !== "plan"}>
            {/* 29/11/2026: "Bức tranh nhanh" — 4 ô nhìn là hiểu, lịch sử nước radar to nhất (bằng chứng trước, điểm số sau). */}
            {serviceable && <PlotSummary lat={coord.lat} lon={coord.lon} terra={terra} onVerify={() => switchChapter("verify")} />}
            {/* Bằng chứng trước, điểm số sau: dải lịch sử nước radar luôn ở trên cùng tab Hồ sơ. */}
            {serviceable && <WaterHistory lat={coord.lat} lon={coord.lon} onScene={setRadar} active={chapter === "plan"} />}
          </div>
        )}
        <div className="pw-body tt-reveal" key={chapter}>
          {chapter === "plan" && (
            <>
              {serviceable && <LandChangeAI lat={coord.lat} lon={coord.lon} />}
              {serviceable && <SimilarPlaces lat={coord.lat} lon={coord.lon} />}
              {serviceable && <Climate2050 lat={coord.lat} lon={coord.lon} />}
              <PhotoCheckLocal />
              {serviceable && <PlotPlan lat={coord.lat} lon={coord.lon} area={area} onSelectModule={selectModule} areaPick={areaPick} />}
              {serviceable && <h3 className="ev-h">{t("Bằng chứng chi tiết — lưới mũi nhọn", "Detailed evidence — the spearhead grid")}</h3>}
              <Answer lat={coord.lat} lon={coord.lon} area={area} label={placeLabel} modules={modules}
                      onSelectModule={selectModule} onDetail={onDetail} onRisk={setPlotRisk} onTerra={onTerra} />
            </>
          )}

          {chapter === "tools" && (
            <>
              {/* 21/10/2026: API khởi động lại → danh sách công cụ hỏng → tab trống trơn, không lời giải thích. */}
              {!modules.length && modErr && (
                <div className="wh-start">
                  <p className="bat-err">{modErr}</p>
                  <button className="bat-btn ghost" onClick={loadModules}>{t("Tải lại danh sách công cụ", "Reload the tool list")}</button>
                </div>
              )}
              <div className="pw-mods">
                {Object.keys(grouped).sort().map((g) => (
                  <div key={g} className="pw-mod-group">
                    <span className="pw-mod-h">{GROUPS[g] ? t(GROUPS[g][0], GROUPS[g][1]) : g}</span>
                    <div className="pw-mod-row">
                      {grouped[g].map((m) => (
                        <button key={m.id} className={`pw-mod ${m.id === active ? "on" : ""}`} onClick={() => selectModule(m.id)}
                                aria-pressed={m.id === active} title={m.description}>
                          <span className="ic"><ModuleIcon id={m.id} fallback={m.icon} /></span>
                          <span className="pw-mod-txt"><b>{m.name}</b>{m.description && <small>{m.description}</small>}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
              <div className="tabs">
                <button className={tab === "detail" ? "on" : ""} onClick={() => { setTab("detail"); if (!result) run(active, coord.lat, coord.lon, area); }}>
                  {t("Chi tiết công cụ", "Tool detail")}
                </button>
                <button className={tab === "overview" ? "on" : ""} onClick={() => setTab("overview")}>
                  {t("Toàn cảnh", "Overview")}
                </button>
              </div>
              {tab === "overview" && <Overview lat={coord.lat} lon={coord.lon} area={area} onSelectModule={selectModule} />}
              {tab === "detail" && (
                <div className="pw-detail">
                  {!result && !loading && <p className="hint">{t("Chọn một công cụ ở trên để xem chi tiết.", "Pick a tool above to see details.")}</p>}
                  {result && <ResultsPanel a={result} threat={modules.find((m) => m.id === result.module_id)?.threat ?? true} />}
                  {result && active === "carbon" && <ChangeDetect lat={coord.lat} lon={coord.lon} />}
                  {result && <WhatIf moduleId={active} lat={coord.lat} lon={coord.lon} />}
                  {result && <Future moduleId={active} lat={coord.lat} lon={coord.lon} />}
                  {result && <FieldMode moduleId={active} lat={coord.lat} lon={coord.lon} />}
                  {result && <Heatmap moduleId={active} lat={coord.lat} lon={coord.lon} onResult={setHeat} />}
                  {result && <Insights moduleId={active} lat={coord.lat} lon={coord.lon} />}
                  {result && <Feedback moduleId={active} moduleName={result.module_name} recommendation={result.recommendation} lat={coord.lat} lon={coord.lon} user={user} />}
                  {result && (
                    <div className="deep">
                      <div className="deep-h">{t("Xem sâu hơn về thửa này", "Dig deeper into this plot")}</div>
                      <div className="deep-tabs">
                        {DEEP.map((d) => (
                          <button key={d.id} className={deep === d.id ? "on" : ""} onClick={() => setDeep(deep === d.id ? "none" : d.id)} title={d.flow}>
                            <d.icon size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {d.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {deep === "playback" && <Timeline moduleId={active} lat={coord.lat} lon={coord.lon} onHeat={setHeat} />}
                  {deep === "timelapse" && <TimeLapse moduleId={active} lat={coord.lat} lon={coord.lon} />}
                  {deep === "genome" && <Genome lat={coord.lat} lon={coord.lon} />}
                  {deep === "design" && <DesignStudio lat={coord.lat} lon={coord.lon} />}
                  {deep === "knowledge" && <Knowledge lat={coord.lat} lon={coord.lon} user={user} />}
                  {deep === "mrv" && <Mrv lat={coord.lat} lon={coord.lon} />}
                  {deep === "model" && <ModelCard />}
                  {deep === "provenance" && <Provenance lat={coord.lat} lon={coord.lon} />}
                  <Copilot lat={coord.lat} lon={coord.lon} />
                </div>
              )}
              <Backtest />
            </>
          )}

          {chapter === "verify" && (
            <div className="pw-verify">
              <ListingCheck lat={coord.lat} lon={coord.lon} areaPick={areaPick} areaHa={area} />
              {/* v1.73.0 — quy hoạch & pháp lý: TerraTwin không có dữ liệu này, nói thẳng + đưa tới đúng chỗ kiểm */}
              {!areaPick && <LegalCheck lat={coord.lat} lon={coord.lon} />}
              <div className="pw-vlinks">
                <Link href="/kiem" className="pw-vlink"><b>{t("Kiểm một hồ sơ", "Check a dossier")}</b>
                  <span>{t("Dán mã, quét QR hoặc thả tệp JSON đã ký — biết ngay bản gốc hay đã bị sửa.", "Paste an ID, scan the QR or drop the signed JSON — know at once if it is the original.")}</span></Link>
                <button type="button" className="pw-vlink" onClick={compareHere}><b>{t("So sánh với thửa khác", "Compare with other plots")}</b>
                  <span>{t("Đặt 2–4 thửa cạnh nhau: nước phủ, độ cao, sông/biển, mặn, lũ, sạt lở.", "2–4 plots side by side: water, elevation, river/sea, salinity, floods, landslides.")}</span></button>
                <Link href="/batch" className="pw-vlink"><b>{t("Thẩm định hàng loạt", "Batch appraisal")}</b>
                  <span>{t("Tệp CSV nhiều thửa cho ngân hàng, bảo hiểm.", "A CSV of many plots for banks and insurers.")}</span></Link>
                <Link href="/eudr" className="pw-vlink"><b>{t("Hồ sơ EUDR", "EUDR dossier")}</b>
                  <span>{t("Vườn cà phê, cao su: sàng lọc phá rừng sau 31/12/2020.", "Coffee and rubber plots: deforestation screening after 31/12/2020.")}</span></Link>
              </div>
            </div>
          )}

          {chapter === "mine" && (
            <div className="pw-mine">
              <WatchHere user={user} coord={coord} onOpen={(lat, lon, label) => onStart(lat, lon, label, "mine")} />
              {serviceable && <MoistureMap lat={coord.lat} lon={coord.lon} />}
              <Alerts user={user} />
              <Portfolio user={user} coord={coord} area={area} terra={terra} onLoad={loadPlot} label={placeLabel} />
              <MyLand user={user} onOpen={onStart} />
              <button className="ws-open" onClick={() => setWorkspace(true)}>
                {t("Khu làm việc", "Workspace")}
                <small>{t("Twin đã lưu · dữ liệu · kênh cảnh báo · khoá API · vòng học", "Saved twins · data · alert channels · API keys · learning loop")}</small>
              </button>
            </div>
          )}
        </div>
        </aside>
      </div>

      {workspace && (
        <Workspace user={user} coord={coord} area={area} onClose={() => setWorkspace(false)}
                   onOpenPlot={(lat, lon) => { setWorkspace(false); loadPlot(lat, lon); }} />
      )}
    </AppShell>
  );
}
