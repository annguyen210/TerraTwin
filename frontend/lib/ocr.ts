/**
 * v1.54.0 — ĐỌC CHỮ TRÊN MÁY (Tesseract.js 7, WebAssembly, LSTM tiếng Việt tessdata_fast 531 KB). Ảnh KHÔNG rời trình duyệt.
 *
 * Tiền xử lý trước khi đọc (ảnh điện thoại chụp sổ đỏ: nền hồng hoa văn, con dấu đỏ, bóng tay, sáng không đều):
 *   1. Xoay theo EXIF, đưa cạnh dài về ~2000 px (phóng tối đa ×2 nếu ảnh nhỏ — LSTM đọc kém chữ cao < 20 px).
 *   2. LỌC KÊNH ĐỎ ("red dropout" của máy scan giấy tờ): lấy kênh R làm xám — nền hồng / đỏ và con dấu đỏ có R cao → gần
 *      trắng; mực đen và mực xanh có R thấp → vẫn đậm. Nền và dấu tự biến mất, chữ còn lại.
 *   3. NHỊ PHÂN SAUVOLA (2000) bằng ẢNH TÍCH PHÂN: ngưỡng từng điểm T = m·(1 + k·(s/R − 1)) theo trung bình m và độ lệch s
 *      trong cửa sổ quanh điểm — chịu được bóng đổ và sáng không đều, chỗ Otsu một ngưỡng toàn ảnh (mặc định của Tesseract)
 *      làm đen cả mảng. O(1) mỗi điểm nhờ tổng tích phân của giá trị và bình phương.
 * Bộ máy ~4 MB + dữ liệu 0,5 MB chỉ tải ở lần bấm đầu, rồi trình duyệt giữ (IndexedDB) — lần sau đọc được khi mất mạng.
 */
import type { Worker } from "tesseract.js";

export type OcrProgress = { stage: "load" | "read"; pct: number };
let worker: Promise<Worker> | null = null;
let onProg: ((p: OcrProgress) => void) | null = null;

function getWorker(): Promise<Worker> {
  if (!worker) {
    worker = (async () => {
      const { createWorker, OEM, PSM } = await import("tesseract.js");
      const o = window.location.origin;
      const w = await createWorker("vie", OEM.LSTM_ONLY, {          // chỉ LSTM → bộ máy *-lstm.wasm.js (nhẹ hơn)
        workerPath: `${o}/ocr/worker.min.js`, corePath: `${o}/ocr`, langPath: `${o}/ocr`, gzip: false, workerBlobURL: false,
        logger: (m: { status: string; progress: number }) => {
          onProg?.({ stage: m.status === "recognizing text" ? "read" : "load", pct: Math.round((m.progress || 0) * 100) });
        },
      });
      await w.setParameters({ tessedit_pageseg_mode: PSM.AUTO, preserve_interword_spaces: "1", user_defined_dpi: "300" });
      return w;
    })();
    worker.catch(() => { worker = null; });                          // lỗi tải (mất mạng lần đầu) → lần sau thử lại
  }
  return worker;
}

export async function stopOcr(): Promise<void> {
  const w = worker; worker = null;
  if (w) try { await (await w).terminate(); } catch { /* đã dừng */ }
}

/** Ảnh tích phân Sauvola. `g` là ảnh xám (0–255), trả mảng 0/255. */
export function sauvola(g: Uint8ClampedArray, w: number, h: number, win: number, k = 0.2, R = 128): Uint8ClampedArray {
  const W = w + 1;
  const S = new Float64Array(W * (h + 1)), Q = new Float64Array(W * (h + 1));
  for (let y = 0; y < h; y++) {
    let rs = 0, rq = 0;
    for (let x = 0; x < w; x++) {
      const v = g[y * w + x]; rs += v; rq += v * v;
      S[(y + 1) * W + x + 1] = S[y * W + x + 1] + rs;
      Q[(y + 1) * W + x + 1] = Q[y * W + x + 1] + rq;
    }
  }
  const r = win >> 1, out = new Uint8ClampedArray(w * h);
  for (let y = 0; y < h; y++) {
    const y0 = Math.max(0, y - r), y1 = Math.min(h, y + r + 1);
    for (let x = 0; x < w; x++) {
      const x0 = Math.max(0, x - r), x1 = Math.min(w, x + r + 1);
      const n = (x1 - x0) * (y1 - y0);
      const s = S[y1 * W + x1] - S[y0 * W + x1] - S[y1 * W + x0] + S[y0 * W + x0];
      const q = Q[y1 * W + x1] - Q[y0 * W + x1] - Q[y1 * W + x0] + Q[y0 * W + x0];
      const m = s / n, sd = Math.sqrt(Math.max(0, q / n - m * m));
      out[y * w + x] = g[y * w + x] > m * (1 + k * (sd / R - 1)) ? 255 : 0;
    }
  }
  return out;
}

/** Ảnh → canvas đã lọc kênh đỏ + nhị phân, sẵn để đọc. `rot` = 0/90/180/270 (người dùng bấm xoay). */
export async function prepare(file: Blob, rot = 0): Promise<HTMLCanvasElement> {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
  const k = Math.min(2, 2000 / Math.max(bmp.width, bmp.height));
  const bw = Math.round(bmp.width * k), bh = Math.round(bmp.height * k);
  const side = rot === 90 || rot === 270;
  const c = document.createElement("canvas");
  c.width = side ? bh : bw; c.height = side ? bw : bh;
  const ctx = c.getContext("2d", { willReadFrequently: true })!;
  ctx.translate(c.width / 2, c.height / 2); ctx.rotate((rot * Math.PI) / 180);
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(bmp, -bw / 2, -bh / 2, bw, bh);
  bmp.close();
  const img = ctx.getImageData(0, 0, c.width, c.height), d = img.data, n = c.width * c.height;
  const g = new Uint8ClampedArray(n);
  for (let i = 0; i < n; i++) g[i] = d[i * 4];                       // kênh R — lọc nền hồng và dấu đỏ
  const win = Math.max(15, (Math.round(Math.min(c.width, c.height) / 40)) | 1);
  const b = sauvola(g, c.width, c.height, win);
  for (let i = 0; i < n; i++) { const v = b[i]; d[i * 4] = v; d[i * 4 + 1] = v; d[i * 4 + 2] = v; d[i * 4 + 3] = 255; }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.putImageData(img, 0, 0);
  return c;
}

/** Đọc chữ một trang đã chuẩn bị. → chữ + độ tin cậy trung bình (0–100) của Tesseract. */
export async function readText(c: HTMLCanvasElement, progress?: (p: OcrProgress) => void): Promise<{ text: string; conf: number }> {
  onProg = progress ?? null;
  try {
    const w = await getWorker();
    const { data } = await w.recognize(c);
    return { text: data.text ?? "", conf: Math.round(data.confidence ?? 0) };
  } finally { onProg = null; }
}
