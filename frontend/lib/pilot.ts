// ĐỢT THÍ ĐIỂM (7/12/2026) — mã đợt đi theo link mời (?dot=MÃ). Lưu trên máy để phiếu góp ý và tài khoản tạo sau đó được
// gắn vào đúng đợt (backend/app/routes_pilot.py). Không lưu gì định danh: chỉ mã đợt do quản trị đặt.
import { getToken, joinPilot } from "./api";

const KEY = "tt-pilot-dot";

export function normCode(s: string | null | undefined): string | null {
  const c = (s ?? "").trim().toUpperCase();
  return /^[A-Z0-9-]{3,40}$/.test(c) ? c : null;
}

export function currentCohort(): string {
  try { return localStorage.getItem(KEY) || ""; } catch { return ""; }
}

export function saveCohort(code: string): void {
  try { localStorage.setItem(KEY, code); } catch { /* bộ nhớ trình duyệt bị chặn: phiếu vẫn gửi được, chỉ không gắn đợt */ }
}

/** Đã đăng nhập + có mã đợt → gắn tài khoản vào đợt một lần (máy chủ giữ đợt cũ nếu đã thuộc đợt khác). */
export async function joinIfNeeded(): Promise<void> {
  const c = currentCohort();
  if (!c || !getToken()) return;
  const done = `tt-pilot-joined:${c}`;
  try { if (localStorage.getItem(done)) return; } catch { return; }
  try {
    await joinPilot(c);
    localStorage.setItem(done, "1");
  } catch { /* máy chủ ngủ / mạng: lần mở sau thử lại */ }
}
