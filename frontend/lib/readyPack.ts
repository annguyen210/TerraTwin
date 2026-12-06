/**
 * Gói sẵn sàng thiên tai cất trên máy (6/12/2026). Khoá "tt-ready-packs" dùng CHUNG với public/offline.html — trang offline
 * đọc thẳng localStorage để hiện gói khi mất mạng. Tối đa 3 nơi (nhà, rẫy, nhà người thân); gói ~vài KB.
 */
import type { ReadyPack } from "@/lib/api";

export const PACK_KEY = "tt-ready-packs";
export type SavedPack = { id: string; name: string; saved_at: string; pack: ReadyPack };

export function loadPacks(): SavedPack[] {
  try { return JSON.parse(localStorage.getItem(PACK_KEY) || "[]") as SavedPack[]; } catch { return []; }
}

export function savePack(name: string, pack: ReadyPack): SavedPack[] {
  const id = `${pack.lat.toFixed(4)},${pack.lon.toFixed(4)}`;
  const rest = loadPacks().filter((p) => p.id !== id);
  const next = [{ id, name: name.trim() || id, saved_at: new Date().toISOString(), pack }, ...rest].slice(0, 3);
  try { localStorage.setItem(PACK_KEY, JSON.stringify(next)); } catch { /* bộ nhớ trình duyệt bị chặn */ }
  return next;
}

export function removePack(id: string): SavedPack[] {
  const next = loadPacks().filter((p) => p.id !== id);
  try { localStorage.setItem(PACK_KEY, JSON.stringify(next)); } catch { /* bỏ qua */ }
  return next;
}
