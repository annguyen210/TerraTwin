/**
 * v1.68.0 — Phòng giao dịch: các phòng đã mở / đã vào trên MÁY NÀY (khoá nằm ở đây, không ở máy chủ) + dựng link + mã băm tệp.
 * Hàm thuần dùng được bằng node (scripts/test-deal.mjs); phần localStorage bọc try vì chế độ riêng tư có thể chặn.
 */
export type DealRef = { id: string; key: string; role: "buyer" | "seller"; lat: number; lon: number; title: string; at: string };

const STORE = "tt-deals";

/** Khoá đặt sau dấu # — trình duyệt KHÔNG gửi phần này lên máy chủ khi mở link, nên không vào nhật ký truy cập. */
export function dealLink(origin: string, id: string, key: string): string {
  return `${origin.replace(/\/$/, "")}/giao-dich/${encodeURIComponent(id)}#k=${encodeURIComponent(key)}`;
}

export function keyFromHash(hash: string): string | null {
  const m = (hash || "").replace(/^#/, "").match(/(?:^|&)k=([^&]+)/);
  if (!m) return null;
  try { return decodeURIComponent(m[1]); } catch { return null; }
}

export function listDeals(): DealRef[] {
  try { const v = JSON.parse(localStorage.getItem(STORE) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}

export function saveDeal(d: DealRef): void {
  try {
    const cur = listDeals().filter((x) => !(x.id === d.id && x.role === d.role));
    localStorage.setItem(STORE, JSON.stringify([d, ...cur].slice(0, 30)));
  } catch { /* chế độ riêng tư */ }
}

export function findDeal(id: string): DealRef | null {
  return listDeals().find((x) => x.id === id) ?? null;
}

/** SHA-256 của tệp, tính NGAY TRÊN MÁY (Web Crypto) — tệp không gửi đi đâu. */
export async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
