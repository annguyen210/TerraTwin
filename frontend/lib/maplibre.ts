/**
 * MapLibre dùng chung cho mọi bản đồ: trỏ web worker về /public/maplibre (xem
 * scripts/copy-maplibre-worker.mjs). Import maplibregl TỪ ĐÂY, không trực tiếp.
 */
import * as maplibregl from "maplibre-gl";

if (typeof window !== "undefined") {
  maplibregl.setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");
}

export default maplibregl;

// Bản đồ đã bắn "load" (nguồn/lớp tự thêm lúc nạp đã có). KHÔNG dùng map.isStyleLoaded() để hỏi việc này:
// ở MapLibre 6 nó trả false cả khi chỉ còn ô ảnh nền đang tải (Style.loaded() kiểm mọi nguồn), mà "load" chỉ
// bắn MỘT lần — nên `isStyleLoaded() ? fn() : map.once("load", fn)` sau lần nạp đầu không bao giờ chạy fn.
// Kiểm 24/11/2026: lớp radar "Ảnh radar ngày 12/9/2024" báo đã hiện nhưng bản đồ trống, khung thửa mất.
const READY = new WeakSet<object>();

/** Gọi NGAY sau `new maplibregl.Map(...)`, trước mọi map.on("load"). */
export function trackReady(map: maplibregl.Map): void {
  map.once("load", () => READY.add(map));
  // Khung chờ (23/12/2026): kiểm Chrome 21/12 — mở /eudr, khung bản đồ trắng vài giây trước khi ô ảnh vệ tinh về. Gắn lớp
  // tt-map-wait (nền nhấp nháy + chữ "Đang tải bản đồ…") tới khi bản đồ vẽ xong lần đầu ("idle"); quá 15 giây (mất mạng, ô
  // ảnh hỏng) cũng gỡ — không để chữ "đang tải" nằm đó mãi.
  const el = map.getContainer();
  el.dataset.wait = document.documentElement.lang === "en" ? "Loading map…" : "Đang tải bản đồ…";
  el.classList.add("tt-map-wait");
  const done = () => { el.classList.remove("tt-map-wait"); clearTimeout(timer); };
  const timer = setTimeout(done, 15000);
  map.once("idle", done);
}

/** Chạy fn khi bản đồ đã nạp xong kiểu (bất kể ô ảnh nền còn đang tải hay không). */
export function whenStyleReady(map: maplibregl.Map, fn: () => void): void {
  if (READY.has(map)) fn();
  else map.once("load", fn);
}
