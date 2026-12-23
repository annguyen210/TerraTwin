import path from "node:path";
import { fileURLToPath } from "node:url";

// Thư mục chứa file này = gốc frontend, bất kể tiến trình chạy ở đâu.
const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Security headers cho MỌI phản hồi. Không thêm Content-Security-Policy ở đây:
// CSP chặt cần nonce cho script/style nội tuyến của Next + MapLibre, làm sai một
// dòng là trắng trang — để riêng, cần test kỹ. Các header dưới đây an toàn, bật
// được ngay: chống clickjacking, chống suy đoán MIME, giữ referrer, khoá quyền
// trình duyệt (chỉ cho geolocation của chính trang — tính năng "dùng vị trí").
// Content-Security-Policy. Đây là header khó nhất: sai một chỉ thị là trắng
// trang. Đã kiểm bằng trình duyệt trên cả bản đồ MapLibre trước khi bật.
//   · script/style 'unsafe-inline': Next nhúng script bootstrap nội tuyến và
//     React/MapLibre chèn style nội tuyến; không dùng nonce nên phải cho phép.
//     KHÔNG có 'unsafe-eval' — app production không cần, giữ chặt hơn.
//   · img-src https + data + blob: tile bản đồ (arcgisonline) và ảnh vệ tinh
//     tải từ nhiều host công khai; ảnh dựng tại chỗ là data:/blob:.
//   · connect-src: chỉ 'self' + đúng API backend. Không mở rộng bừa.
//   · worker-src blob:: MapLibre chạy web worker từ blob URL.
//   · frame-ancestors/base-uri/form-action/object-src: siết khung, chống chèn.
// connect-src phải khớp ĐÚNG backend đang cấu hình, không hardcode: lấy origin
// từ NEXT_PUBLIC_API (prod = https://terratwin-api.onrender.com, dev = localhost).
// Hardcode một URL cố định là lỗi ẩn — đổi api hoặc fork là CSP chặn backend.
// Mặc định PHẢI trùng lib/api.ts (BASE = localhost:8000 khi chưa đặt biến) — lệch
// là chạy local không .env thì CSP chặn mọi lời gọi API, trang trống số liệu.
let API_ORIGIN = "http://localhost:8000";
try { if (process.env.NEXT_PUBLIC_API) API_ORIGIN = new URL(process.env.NEXT_PUBLIC_API).origin; } catch {}

// Lỗi dev-mode đã báo trước: `next dev` biên dịch bundle bằng eval() (webpack
// devtool eval-source-map) để Fast Refresh vá module tại chỗ mà không tải lại
// trang — CSP không có 'unsafe-eval' thì trình duyệt chặn eval, Fast Refresh
// gãy và console ngập lỗi "unsafe-eval". Production KHÔNG dùng eval để build
// (Next tự đổi devtool khi build) nên production giữ chặt, không nới.
const IS_DEV = process.env.NODE_ENV !== "production";

const CSP = [
  "default-src 'self'",
  // 'wasm-unsafe-eval' (25/11/2026): chỉ cho biên dịch WebAssembly (onnxruntime-web — kiểm ảnh ruộng trên máy), KHÔNG mở eval JS.
  // accounts.google.com/gsi/*: nút "Tiếp tục với Google" (6/12/2026) — đúng 4 chỉ thị Google ghi trong tài liệu
  // "Content Security Policy" của Google Identity Services (script, khung, kết nối, kiểu chữ), không mở cả miền google.com.
  `script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval' https://accounts.google.com/gsi/client${IS_DEV ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style",
  "frame-src 'self' https://accounts.google.com/gsi/",
  // API_ORIGIN: ảnh thực địa thu nhỏ phục vụ từ API (dev là http://localhost:8000,
  // không lọt "https:").
  `img-src 'self' data: blob: https: ${API_ORIGIN}`.trim(),
  "font-src 'self' data:",
  // Các host trình duyệt thật sự fetch (không mở 'https:' bừa):
  //   · API_ORIGIN: backend đang cấu hình.
  //   · server.arcgisonline.com: MapLibre tải TILE bản đồ bằng fetch (không phải
  //     <img>), nên tile dính connect-src — thiếu host này là bản đồ trắng.
  //   · planetarycomputer.microsoft.com: ảnh vệ tinh Sentinel-2 /api/imagery trả về.
  //   · s3.amazonaws.com (elevation-tiles-prod): tile độ cao Terrain Tiles cho địa hình 3D và mô phỏng nước dâng
  //     (nâng cấp 24/11/2026) — MapLibre tải bằng fetch như tile ảnh nền.
  //   · raw.githubusercontent.com: /kiem đọc mục lục neo Bitcoin + tệp đầu cây trên nhánh transparency-log công khai (23/12/2026)
  //     — chính là điểm của phép kiểm: gốc cây lấy từ GitHub, KHÔNG qua máy chủ TerraTwin. Chỉ đọc, GitHub trả CORS *.
  // Phòng dữ liệu /du-lieu (DuckDB-WASM + phần mở rộng parquet/json) tự host ở /duckdb/ → chỉ cần 'self', không thêm host.
  // Mọi nguồn khác (Open-Meteo, NASA, Overpass, LLM…) là fetch phía SERVER, không
  // qua trình duyệt nên không cần ở đây.
  ["connect-src 'self'", API_ORIGIN, "https://server.arcgisonline.com",
   "https://planetarycomputer.microsoft.com", "https://s3.amazonaws.com", "https://accounts.google.com/gsi/",
   "https://raw.githubusercontent.com"].filter(Boolean).join(" "),
  "worker-src 'self' blob:",
  "frame-ancestors 'self'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

// 7/11/2026: Vercel tự gắn `Access-Control-Allow-Origin: *` vào MỌI phản hồi (HTML, robots, manifest, chunk JS) → ZAP 10098
// (CORS cấu hình sai) đỏ hằng ngày từ 30/10. Trang web không có API nào cho site khác gọi bằng trình duyệt, nên ghi đè
// bằng đúng nguồn của chính web (API ở Render có CORS riêng, không dính header này).
const WEB_ORIGIN = (() => {
  try { return new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://terratwin-web.vercel.app").origin; }
  catch { return "https://terratwin-web.vercel.app"; }
})();

const SECURITY_HEADERS = [
  { key: "Access-Control-Allow-Origin", value: WEB_ORIGIN },
  { key: "Content-Security-Policy", value: CSP },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "SAMEORIGIN" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // 29/11/2026: microphone=(self) — trước là () nên nút 🎤 hỏi trợ lý + nhập giọng nói ở chế độ thực địa bị CHÍNH trang chặn
  // (báo "chưa cấp quyền micro" mà người dùng không sửa được). Chỉ trang TerraTwin được hỏi micro; khung nhúng ngoài vẫn bị chặn.
  // Camera vẫn () — ảnh thực địa chụp qua <input capture>, không dùng getUserMedia.
  { key: "Permissions-Policy", value: "geolocation=(self), camera=(), microphone=(self)" },
  // Render phục vụ toàn bộ qua HTTPS nên HSTS an toàn. 2 năm + áp cho subdomain.
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
];

// M3 — widget /embed/* PHẢI nhúng được ở site khác, nên KHÔNG chặn khung: bỏ
// X-Frame-Options (di sản, chỉ same-origin) và mở frame-ancestors *. Giữ nguyên
// nosniff + HSTS. Chỉ /embed mới nới; phần còn lại vẫn khoá khung chặt.
const EMBED_CSP = CSP.replace("frame-ancestors 'self'", "frame-ancestors *");
const EMBED_HEADERS = [
  { key: "Access-Control-Allow-Origin", value: WEB_ORIGIN },
  { key: "Content-Security-Policy", value: EMBED_CSP },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
];

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // GĐ7 — không quảng cáo khung phần mềm cho người dò lỗ hổng (ZAP 10037).
  poweredByHeader: false,
  async headers() {
    return [
      // /embed trước để header nới khung của nó thắng (Next lấy match đầu tiên).
      { source: "/embed/:path*", headers: EMBED_HEADERS },
      { source: "/:path*", headers: SECURITY_HEADERS },
    ];
  },
  // 28/10/2026: web chuyển sang Vercel (không ngủ, không tính vào 750 giờ miễn phí/tháng của Render — hết giờ là Render
  // đình chỉ cả web lẫn api). Bản còn chạy trên Render (Render đặt RENDER=true) chỉ CHUYỂN HƯỚNG sang Vercel để QR,
  // liên kết trong slide và trong hồ sơ đất số đã ký vẫn dùng được. 307 (không vĩnh viễn) để sau này đổi tên miền riêng.
  async redirects() {
    if (!process.env.RENDER) return [];
    const to = (process.env.TERRATWIN_WEB_CANONICAL || "https://terratwin-web.vercel.app").replace(/\/$/, "");
    return [{ source: "/:path*", destination: `${to}/:path*`, permanent: false }];
  },
  webpack: (config) => {
    // Khai báo alias @/ TƯỜNG MINH cho webpack thay vì trông chờ Next tự đọc
    // "paths" trong tsconfig. Việc đọc tsconfig đó nhạy cảm với phiên bản Node:
    // Node 20 (CI) và Node 22 (máy dev) phân giải được @/lib/*, nhưng Node 24
    // mặc định của Render thì KHÔNG — build đỏ "Can't resolve '@/lib/i18n'".
    // Gán thẳng ở đây thì @/ luôn trỏ về gốc frontend, đúng trên mọi Node.
    config.resolve.alias["@"] = __dirname;
    return config;
  },
};

export default nextConfig;
