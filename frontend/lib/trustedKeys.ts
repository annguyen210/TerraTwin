/**
 * KHOÁ KÝ CỦA TERRATWIN — để kiểm "chữ ký đúng là của TerraTwin", không chỉ "chữ ký khớp một khoá nào đó" (4/12/2026).
 *
 * Lỗ hổng đã sửa: kiểm offline trước đây tin khoá công khai GHI TRONG CHÍNH TỆP. Ai cũng tự tạo được một hồ sơ giả, ký bằng
 * khoá của mình, nhét khoá đó vào tệp → trang báo "chữ ký hợp lệ". Nay khoá ký phải nằm trong danh sách khoá của TerraTwin:
 *   · GHIM sẵn ở đây (khoá CÔNG KHAI, không bí mật) — kiểm được cả khi tắt mạng;
 *   · khi có mạng, trang /kiem tải thêm GET /api/dossiers/keys (khoá mới sau xoay vòng) và nhớ trên máy.
 * Nguồn danh sách ghim: https://terratwin-api.onrender.com/api/dossiers/keys, đọc ngày 4/12/2026.
 * Đổi/thêm khoá ký trên máy chủ → thêm vào PINNED (trang vẫn nhận khoá mới qua mạng trong lúc chờ).
 */
import { BASE } from "@/lib/api";

export const PINNED_KEYS: { key_id: string; public_key_b64: string }[] = [
  { key_id: "cce532040f1ccd9a", public_key_b64: "RL0qmx6zajrdWMl33Z8Z4B1I1GnxYVfWUQYA/W1Ov4E=" },
  { key_id: "5d80ae0faefe32f4", public_key_b64: "d7ydhOnP2fujJ7RMzRUUwa9V3MYFwL628CstoiBEyYw=" },
];
const CACHE = "tt-signing-keys";

/** Khoá công khai (base64) → key_id: ghim + đã nhớ từ lần có mạng trước. */
export function knownKeys(): Map<string, string> {
  const m = new Map(PINNED_KEYS.map((k) => [k.public_key_b64, k.key_id]));
  try {
    for (const k of JSON.parse(localStorage.getItem(CACHE) || "[]") as { key_id: string; public_key_b64: string }[]) {
      m.set(k.public_key_b64, k.key_id);
    }
  } catch { /* không có bộ nhớ trình duyệt: chỉ dùng danh sách ghim */ }
  return m;
}

/** Tải danh sách khoá từ máy chủ (khi có mạng) rồi nhớ lại; lỗi mạng thì giữ danh sách sẵn có. */
export async function refreshKeys(timeoutMs = 8000): Promise<Map<string, string>> {
  try {
    const ctl = new AbortController();
    const tm = setTimeout(() => ctl.abort(), timeoutMs);
    const r = await fetch(`${BASE}/api/dossiers/keys`, { signal: ctl.signal });
    clearTimeout(tm);
    if (r.ok) {
      const keys = ((await r.json()).keys ?? []) as { key_id: string; public_key_b64: string }[];
      try { localStorage.setItem(CACHE, JSON.stringify(keys.map((k) => ({ key_id: k.key_id, public_key_b64: k.public_key_b64 })))); } catch { /* bỏ qua */ }
    }
  } catch { /* mất mạng: dùng danh sách sẵn có */ }
  return knownKeys();
}
