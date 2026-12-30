// TOẠ ĐỘ GÓC THỬA TRÊN SỔ ĐỎ (VN-2000) → VỊ TRÍ THẬT (v1.63.0). Chạy TRONG TRÌNH DUYỆT — toạ độ thửa không rời máy, dùng được cả
// khi máy chủ ngưng. Cùng công thức với backend/app/services/vn2000.py (bài kiểm: khớp PROJ/EPSG, phép chuyển EPSG:6960 =
// QĐ 05/2007/QĐ-BTNMT, scripts/test-vn2000.mjs). Kinh tuyến trục theo tỉnh CŨ (Thông tư 973/2001/TT-TCĐC; EPSG 5897–5899, 9205–9218).

const A = 6378137.0, F = 1 / 298.257223563, E2 = F * (2 - F), K0 = 0.9999, FE = 500000.0;

export const MERIDIAN: Record<string, number> = {
  "Lai Châu": 103, "Điện Biên": 103, "Sơn La": 104, "Kiên Giang": 104.5, "Cà Mau": 104.5,
  "Lào Cai": 104.75, "Yên Bái": 104.75, "Phú Thọ": 104.75, "Nghệ An": 104.75, "An Giang": 104.75,
  "Hà Nội": 105, "Hà Nam": 105, "Ninh Bình": 105, "Thanh Hóa": 105, "Vĩnh Phúc": 105, "Đồng Tháp": 105, "Cần Thơ": 105,
  "Hậu Giang": 105, "Bạc Liêu": 105,
  "Hà Giang": 105.5, "Bắc Ninh": 105.5, "Hưng Yên": 105.5, "Hải Dương": 105.5, "Nam Định": 105.5, "Thái Bình": 105.5,
  "Hà Tĩnh": 105.5, "Tây Ninh": 105.5, "Vĩnh Long": 105.5, "Trà Vinh": 105.5, "Sóc Trăng": 105.5,
  "Cao Bằng": 105.75, "Long An": 105.75, "Tiền Giang": 105.75, "Bến Tre": 105.75, "Hải Phòng": 105.75, "TP Hồ Chí Minh": 105.75,
  "Bình Dương": 105.75,
  "Tuyên Quang": 106, "Hòa Bình": 106, "Quảng Bình": 106, "Quảng Trị": 106.25, "Bình Phước": 106.25,
  "Bắc Kạn": 106.5, "Thái Nguyên": 106.5, "Bắc Giang": 107, "Thừa Thiên Huế": 107, "Lạng Sơn": 107.25, "Kon Tum": 107.5,
  "Quảng Ninh": 107.75, "Đồng Nai": 107.75, "Bà Rịa – Vũng Tàu": 107.75, "Quảng Nam": 107.75, "Lâm Đồng": 107.75, "Đà Nẵng": 107.75,
  "Quảng Ngãi": 108, "Khánh Hòa": 108.25, "Bình Định": 108.25, "Ninh Thuận": 108.25,
  "Phú Yên": 108.5, "Gia Lai": 108.5, "Đắk Lắk": 108.5, "Đắk Nông": 108.5, "Bình Thuận": 108.5,
};
const HELMERT = [-191.90441429, -39.30318279, -111.45032835, -0.00928836, 0.01975479, -0.00427372, 0.252906278];

function tmInverse(northing: number, easting: number, lon0: number): [number, number] {
  const n = F / (2 - F);
  const a_ = A / (1 + n) * (1 + n ** 2 / 4 + n ** 4 / 64 + n ** 6 / 256);
  const beta = [n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96 - n ** 4 / 360 - 81 * n ** 5 / 512 + 96199 * n ** 6 / 604800,
    n ** 2 / 48 + n ** 3 / 15 - 437 * n ** 4 / 1440 + 46 * n ** 5 / 105 - 1118711 * n ** 6 / 3870720,
    17 * n ** 3 / 480 - 37 * n ** 4 / 840 - 209 * n ** 5 / 4480 + 5569 * n ** 6 / 90720,
    4397 * n ** 4 / 161280 - 11 * n ** 5 / 504 - 830251 * n ** 6 / 7257600,
    4583 * n ** 5 / 161280 - 108847 * n ** 6 / 3991680, 20648693 * n ** 6 / 638668800];
  const xi = northing / (K0 * a_), eta = (easting - FE) / (K0 * a_);
  let xp = xi, ep = eta;
  beta.forEach((b, i) => { const j = i + 1; xp -= b * Math.sin(2 * j * xi) * Math.cosh(2 * j * eta); ep -= b * Math.cos(2 * j * xi) * Math.sinh(2 * j * eta); });
  const chi = Math.asin(Math.sin(xp) / Math.cosh(ep));
  const lam = Math.atan2(Math.sinh(ep), Math.cos(xp));
  const e = Math.sqrt(E2), tp0 = Math.tan(chi);
  let tau = tp0;
  for (let k = 0; k < 8; k++) {
    const sig = Math.sinh(e * Math.atanh(e * tau / Math.sqrt(1 + tau ** 2)));
    const tp = tau * Math.sqrt(1 + sig ** 2) - sig * Math.sqrt(1 + tau ** 2);
    const d = (tp0 - tp) / Math.sqrt(1 + tp ** 2) * (1 + (1 - E2) * tau ** 2) / ((1 - E2) * Math.sqrt(1 + tau ** 2));
    tau += d;
    if (Math.abs(d) < 1e-14) break;
  }
  return [Math.atan(tau) * 180 / Math.PI, lon0 + lam * 180 / Math.PI];
}

function helmert(lat: number, lon: number): [number, number] {
  const r = Math.PI / 180, phi = lat * r, lam = lon * r;
  const N = A / Math.sqrt(1 - E2 * Math.sin(phi) ** 2);
  const X = N * Math.cos(phi) * Math.cos(lam), Y = N * Math.cos(phi) * Math.sin(lam), Z = N * (1 - E2) * Math.sin(phi);
  const [tx, ty, tz, rxs, rys, rzs, s] = HELMERT;
  const rx = rxs / 3600 * r, ry = rys / 3600 * r, rz = rzs / 3600 * r, m = 1 + s * 1e-6;
  const X2 = tx + m * (X + rz * Y - ry * Z), Y2 = ty + m * (-rz * X + Y + rx * Z), Z2 = tz + m * (ry * X - rx * Y + Z);
  const p = Math.hypot(X2, Y2);
  let phi2 = Math.atan2(Z2, p * (1 - E2));
  for (let k = 0; k < 10; k++) {
    const N2 = A / Math.sqrt(1 - E2 * Math.sin(phi2) ** 2), h = p / Math.cos(phi2) - N2;
    const nx = Math.atan2(Z2, p * (1 - E2 * N2 / (N2 + h)));
    if (Math.abs(nx - phi2) < 1e-13) { phi2 = nx; break; }
    phi2 = nx;
  }
  return [phi2 / r, Math.atan2(Y2, X2) / r];
}

/** Một góc thửa (X bắc, Y đông, mét) + kinh tuyến trục → [vĩ độ, kinh độ] WGS-84 như Google Maps. */
export function toWgs84(x: number, y: number, lon0: number): [number, number] {
  const [la, lo] = tmInverse(x, y, lon0);
  return helmert(la, lo);
}

/** Số kiểu Việt / Anh: "1.200,5" = "1200.5" = "1,200.5". */
export function num(s: string): number | null {
  let t = s.trim();
  if (/^\d{1,3}(?:\.\d{3})+,\d+$/.test(t)) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d+,\d+$/.test(t)) t = t.replace(",", ".");
  else t = t.replace(/,/g, "");
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}

/** Bảng toạ độ dán / gõ → [[X, Y]]. X 900 000–2 700 000 m, Y 300 000–900 000 m; bỏ điểm khép kín lặp ở cuối. */
export function parsePoints(text: string): [number, number][] { return parseTable(text).points; }

/** Như parsePoints + các dòng CÓ SỐ LỚN mà không đọc thành cặp X–Y (rà mã PR #161: thiếu một góc làm thửa 4 góc thành tam giác
 *  mà không ai hay) — giao diện phải báo, không âm thầm bỏ. */
export function parseTable(text: string): { points: [number, number][]; skipped: number[] } {
  const out: [number, number][] = [];
  const skipped: number[] = [];
  (text || "").split(/\r?\n/).forEach((line, li) => {
    const nums = (line.match(/\d+(?:[.,]\d+)*/g) || []).map(num).filter((v): v is number => v !== null);
    const xs = nums.filter((v) => v >= 900_000 && v <= 2_700_000), ys = nums.filter((v) => v >= 300_000 && v < 900_000);
    if (!xs.length || !ys.length) { if (nums.some((v) => v >= 10_000)) skipped.push(li + 1); return; }
    const p: [number, number] = [xs[0], ys[0]];
    const last = out[out.length - 1];
    if (!last || Math.abs(last[0] - p[0]) > 1e-3 || Math.abs(last[1] - p[1]) > 1e-3) out.push(p);
  });
  if (out.length > 2 && Math.abs(out[0][0] - out[out.length - 1][0]) < 1e-3 && Math.abs(out[0][1] - out[out.length - 1][1]) < 1e-3) out.pop();
  return { points: out, skipped };
}

function fold(s: string): string {
  return s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ");
}
const ALIAS: Record<string, string[]> = { "TP Hồ Chí Minh": ["ho chi minh"], "Bà Rịa – Vũng Tàu": ["ba ria", "vung tau"] };

/** Tên tỉnh CŨ duy nhất trong chữ trên sổ (địa chỉ thửa); nhiều tỉnh → null (không đoán). */
export function provinceInText(text: string): string | null {
  const t = fold(text || "");
  const hit = Object.keys(MERIDIAN).filter((p) => (ALIAS[p] ?? [fold(p)]).some((a) => t.includes(a)));
  return hit.length === 1 ? hit[0] : null;
}

/** Diện tích theo toạ độ phẳng (công thức Gauss) — đúng cách sổ đỏ tính. */
export function areaM2(pts: [number, number][]): number {
  let s = 0;
  pts.forEach(([x1, y1], i) => { const [x2, y2] = pts[(i + 1) % pts.length]; s += y1 * x2 - y2 * x1; });
  return Math.abs(s) / 2;
}

/** Chiều dài từng cạnh (m) — so được với "kích thước cạnh" ghi trên sơ đồ thửa của sổ. */
export function edgesM(pts: [number, number][]): number[] {
  return pts.map(([x1, y1], i) => { const [x2, y2] = pts[(i + 1) % pts.length]; return Math.hypot(x2 - x1, y2 - y1); });
}

export function distM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const k = Math.PI / 180;
  return Math.hypot((lon2 - lon1) * k * Math.cos((lat1 + lat2) / 2 * k) * 6371008.8, (lat2 - lat1) * k * 6371008.8);
}

export function inside(lat: number, lon: number, ring: [number, number][]): boolean {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [yi, xi] = ring[i], [yj, xj] = ring[j];
    if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-30) + xi) c = !c;
  }
  return c;
}

/** Khoảng cách (m) từ một điểm tới CẠNH gần nhất của thửa — dùng thay khoảng cách tới tâm (rà mã PR #161: thửa rộng thì đứng
 *  sát mép vẫn có thể cách tâm > 100 m). */
export function distToRingM(lat: number, lon: number, ring: [number, number][]): number {
  const k = Math.PI / 180, R = 6371008.8, c = Math.cos(lat * k);
  const xy = ring.map(([la, lo]) => [(lo - lon) * k * c * R, (la - lat) * k * R]);
  let best = Infinity;
  for (let i = 0; i < xy.length; i++) {
    const [ax, ay] = xy[i], [bx, by] = xy[(i + 1) % xy.length];
    const dx = bx - ax, dy = by - ay, L = dx * dx + dy * dy || 1;
    const t = Math.max(0, Math.min(1, -(ax * dx + ay * dy) / L));
    best = Math.min(best, Math.hypot(ax + t * dx, ay + t * dy));
  }
  return best;
}

export type Located = { lon0: number; ring: [number, number][]; lat: number; lon: number };

export function locateBy(pts: [number, number][], lon0: number): Located {
  const ring = pts.map(([x, y]) => toWgs84(x, y, lon0));
  return { lon0, ring, lat: ring.reduce((s, p) => s + p[0], 0) / ring.length, lon: ring.reduce((s, p) => s + p[1], 0) / ring.length };
}

/** Không chọn tỉnh nhưng có GPS: kinh tuyến DUY NHẤT cho kết quả cách chỗ đứng ≤ 10 km (hai kinh tuyến kề nhau cách 0,25° ≈ 26 km); không thì null (không đoán). Đo 30/12/2026:
 *  toạ độ một thửa ở Hà Nội đổi theo kinh tuyến Sơn La vẫn rơi vào Sơn La (lệch 104 km) — vì vậy không bao giờ tự chọn khi mơ hồ. */
export function meridianByGps(pts: [number, number][], lat: number, lon: number, km = 10): number | null {
  const near = [...new Set(Object.values(MERIDIAN))].map((m) => locateBy(pts, m)).filter((r) => distM(lat, lon, r.lat, r.lon) <= km * 1000);
  return near.length === 1 ? near[0].lon0 : null;
}
