/* TerraTwin service worker — chỉ đủ để cài được lên màn hình chính.

   NGUYÊN TẮC: KHÔNG cache phản hồi /api/. Đây là ứng dụng cảnh báo thiên tai;
   phục vụ lại một cảnh báo cũ từ cache còn nguy hiểm hơn là báo lỗi mạng.
   Chỉ cache vỏ ứng dụng (tài nguyên tĩnh) để mở nhanh và hiện được trang
   offline tử tế.
*/
const CACHE = "terratwin-shell-v5";   // v5 (27/12/2026): thêm /so-do (chụp sổ đỏ tại chỗ khi đi xem đất)
// v4 (27/12/2026): lưu trang thực địa /di-xem, /thuc-dia để mở lại khi mất sóng   // v3 (6/12/2026): trang offline hiện Gói sẵn sàng thiên tai; v2 (2/11/2026): bỏ manifest cũ
const OFFLINE_URL = "/offline.html";
const FIELD_PAGES = ["/di-xem", "/thuc-dia", "/so-do"];
// P3 — đệm TILE bản đồ (cross-origin, ArcGIS World Imagery). Người dùng mở lại
// quanh thửa đã lưu thì bản đồ hiện ngay, không tải lại từng ô — quan trọng với
// sóng yếu. Bucket riêng, giữ trần ~300 ô để không phình vô hạn.
const TILE_CACHE = "terratwin-tiles-v1";
const TILE_MAX = 300;
const TILE_HOSTS = ["server.arcgisonline.com"];
// Kiểm ảnh ruộng NGAY TRÊN MÁY (25/11/2026): mô hình + runtime AI lưu sau lần dùng đầu → chạy được khi mất sóng.
// Tên tệp cố định theo phiên bản (đổi mô hình → đổi tên tệp), nên cache-first an toàn. Không phải dữ liệu cảnh báo.
// Bộ đọc chữ /ocr/ (Tesseract.js, đọc sổ đỏ — 27/12/2026) dùng CHUNG bộ nhớ này nhưng đi MẠNG TRƯỚC: tên tệp không mang phiên
// bản, cache-first sẽ giữ worker cũ lệch bộ máy mới khi nâng tesseract.js; mất mạng thì lấy bản đã lưu. KHÔNG đổi tên AI_CACHE
// (đổi là xoá mô hình kiểm ảnh ruộng người dùng đã tải để dùng ngoại tuyến).
const AI_CACHE = "terratwin-ai-v1";
const AI_PATHS = ["/models/", "/ort/", "/fieldcheck.js"];
const OCR_PATH = "/ocr/";

async function _cap(cacheName, max) {
  const c = await caches.open(cacheName);
  const keys = await c.keys();
  // FIFO: xoá cái cũ nhất khi vượt trần.
  for (let i = 0; i < keys.length - max; i++) await c.delete(keys[i]);
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll([OFFLINE_URL, "/manifest.webmanifest", "/fieldcheck.js"])),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  const keep = new Set([CACHE, TILE_CACHE, AI_CACHE]);
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => !keep.has(k)).map((k) => caches.delete(k))),
    ),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);

  // Dữ liệu cảnh báo: LUÔN đi mạng, không bao giờ lấy từ cache.
  if (url.pathname.startsWith("/api/")) return;

  // P3 — TILE bản đồ: cache-first, bucket riêng có trần. Ô đã xem hiện ngay khi
  // mở lại; ô mới vẫn tải mạng rồi lưu. Không đụng nguyên tắc "không cache /api/".
  if (TILE_HOSTS.includes(url.hostname)) {
    event.respondWith(
      caches.open(TILE_CACHE).then((c) =>
        c.match(req).then((hit) =>
          hit ||
          fetch(req).then((res) => {
            if (res.ok) { c.put(req, res.clone()); _cap(TILE_CACHE, TILE_MAX); }
            return res;
          }).catch(() => hit),
        ),
      ),
    );
    return;
  }

  // Điều hướng trang: thử mạng trước, hỏng thì hiện trang offline.
  // v1.48.0: trang dùng NGOÀI THỰC ĐỊA (/di-xem, /thuc-dia) — lần mở có mạng được lưu lại (bỏ qua ?lat=…), mất sóng thì mở
  // lại đúng trang đó để đọc nhật ký IndexedDB / in báo cáo, thay vì trang "mất mạng" chung (rà mã PR #143).
  if (req.mode === "navigate") {
    const field = FIELD_PAGES.some((p) => url.pathname === p || url.pathname.startsWith(p + "/"));
    event.respondWith(
      fetch(req).then((res) => {
        if (field && res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(url.pathname, copy)); }
        return res;
      }).catch(() => (field ? caches.match(url.pathname).then((hit) => hit || caches.match(OFFLINE_URL)) : caches.match(OFFLINE_URL))),
    );
    return;
  }

  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith(OCR_PATH) && req.method === "GET") {
    event.respondWith(
      caches.open(AI_CACHE).then((c) =>
        fetch(req).then((res) => { if (res.ok) c.put(req, res.clone()); return res; })
          .catch(() => c.match(req, { ignoreSearch: true }).then((hit) => hit || Response.error()))),
    );
    return;
  }

  if (AI_PATHS.some((p) => url.pathname.startsWith(p))) {
    event.respondWith(
      caches.open(AI_CACHE).then((c) =>
        c.match(req).then((hit) => hit || fetch(req).then((res) => {
          if (res.ok) c.put(req, res.clone());
          return res;
        }).catch(() => caches.match(req, { ignoreSearch: true }))),
      ),
    );
    return;
  }

  // Chỉ tệp tĩnh KHÔNG ĐỔI theo tên (chunk có mã băm của Next, ảnh, phông) mới cache-first. Mọi thứ khác cùng nguồn —
  // manifest, dữ liệu trang khi chuyển trang (?_rsc=), sitemap… — đi mạng trước (2/11/2026: trước đây cache-first cả
  // manifest và ?_rsc=, máy đã cài có thể giữ tên app / nội dung trang cũ sau mỗi lần cập nhật).
  const fixed = url.pathname.startsWith("/_next/static/") || /\.(?:png|jpe?g|webp|svg|ico|woff2?)$/.test(url.pathname);
  if (!fixed) {
    event.respondWith(fetch(req).catch(() => caches.match(req).then((hit) => hit || Response.error())));
    return;
  }
  event.respondWith(
    caches.match(req).then(
      (hit) =>
        hit ||
        fetch(req).then((res) => {
          if (res.ok && res.type === "basic") {
            const copy = res.clone();
            caches.open(CACHE).then((c) => c.put(req, copy));
          }
          return res;
        }),
    ),
  );
});

// M1 — WEB PUSH. Nhận payload {title, body, url} từ máy chủ và hiện thông báo,
// kể cả khi app đã đóng. Thông báo thiên tai là lý do PWA này tồn tại.
self.addEventListener("push", (event) => {
  let d = {};
  try { d = event.data ? event.data.json() : {}; } catch (e) { d = {}; }
  const title = d.title || "TerraTwin";
  const body = d.body || "Có cảnh báo mới cho thửa của bạn.";
  const url = d.url || "/";
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      data: { url },
      tag: "terratwin-alert",
    }),
  );
});

// Bấm vào thông báo → mở app (dùng lại tab đang mở nếu có).
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(
    clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
      for (const w of wins) {
        if ("focus" in w) { w.navigate(url); return w.focus(); }
      }
      return clients.openWindow(url);
    }),
  );
});
