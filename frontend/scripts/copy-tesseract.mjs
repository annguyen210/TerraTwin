// Tesseract.js (WebAssembly) cho ĐỌC SỔ ĐỎ NGAY TRÊN MÁY (v1.54.0, components/SoDoScan.tsx) — chép worker + bộ máy LSTM vào
// public/ocr/ sau mỗi lần cài, cùng cách copy-ort.mjs: tự host (CSP không cho tải từ CDN, chạy được khi mất mạng), luôn khớp
// đúng phiên bản đã cài. Ba biến thể LSTM (thường / SIMD / relaxed-SIMD) — Tesseract tự chọn theo trình duyệt; ~12 MB, chỉ
// tải khi người dùng bấm "Chụp sổ đỏ". Dữ liệu tiếng Việt public/ocr/vie.traineddata (tessdata_fast, 531 KB) nằm sẵn trong kho.
import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const nm = join(root, "node_modules");
const dst = join(root, "public", "ocr");
mkdirSync(dst, { recursive: true });
const files = [
  [join(nm, "tesseract.js", "dist", "worker.min.js"), "worker.min.js"],
  [join(nm, "tesseract.js-core", "tesseract-core-lstm.wasm.js"), "tesseract-core-lstm.wasm.js"],
  [join(nm, "tesseract.js-core", "tesseract-core-simd-lstm.wasm.js"), "tesseract-core-simd-lstm.wasm.js"],
  [join(nm, "tesseract.js-core", "tesseract-core-relaxedsimd-lstm.wasm.js"), "tesseract-core-relaxedsimd-lstm.wasm.js"],
];
for (const [src, name] of files) if (existsSync(src)) copyFileSync(src, join(dst, name));
console.log("tesseract.js → public/ocr/");
