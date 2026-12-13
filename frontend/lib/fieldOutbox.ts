/**
 * HÀNG ĐỢI PHIẾU THỰC ĐỊA NGOẠI TUYẾN (11/12/2026, /thuc-dia) — phần thuần, có bài kiểm (scripts/test-field-outbox.mjs).
 * Mỗi câu trả lời: Lamport = max(đã thấy) + 1; đồng hồ vector = bản máy chủ đã biết của mục đó, tăng ô của máy này. Gửi lô khi
 * có sóng (POST /api/field/sync); máy chủ trả trạng thái gộp → cập nhật "đã biết", bỏ mục đã xử lý khỏi hàng đợi.
 * Máy chủ: backend/app/services/field_sync.py (xung đột đồng thời được ghi lại, không ghi đè im lặng).
 */
export type VClock = Record<string, number>;
export type OutboxEntry = { key: string; value: unknown; lamport: number; vclock: VClock };
export type ServerEntry = { key: string; value: unknown; lamport: number; device: string; vclock: VClock;
  conflict: { stored: { value: unknown; device: string }; incoming: { value: unknown; device: string } } | null };
export type Outbox = { lamport: number; known: Record<string, ServerEntry>; queue: OutboxEntry[] };

export const emptyOutbox = (): Outbox => ({ lamport: 0, known: {}, queue: [] });

export function eventKey(lat: number, lon: number, eventStart: string): string {
  return `ev:${lat.toFixed(5)},${lon.toFixed(5)}:${eventStart}`;
}
export function controlKey(lat: number, lon: number): string {
  return `ctl:${lat.toFixed(5)},${lon.toFixed(5)}`;
}

/** Ghi một câu trả lời vào hàng đợi (thay bản đang chờ của cùng câu hỏi — bản mới là hậu duệ của nó). */
export function record(box: Outbox, device: string, key: string, value: unknown): Outbox {
  const lamport = box.lamport + 1;
  const queued = box.queue.find((e) => e.key === key);
  const base = queued?.vclock ?? box.known[key]?.vclock ?? {};
  const vclock = { ...base, [device]: (base[device] ?? 0) + 1 };
  return { ...box, lamport, queue: [...box.queue.filter((e) => e.key !== key), { key, value, lamport, vclock }] };
}

/** Nhận trả lời đồng bộ: "đã biết" = trạng thái máy chủ; bỏ khỏi hàng đợi các mục đã gửi; Lamport = max(của mình, máy chủ). */
export function applyServer(box: Outbox, sent: OutboxEntry[], resp: { state: ServerEntry[]; lamport: number }): Outbox {
  const known = Object.fromEntries(resp.state.map((e) => [e.key, e]));
  const sentKeys = new Map(sent.map((e) => [e.key, e.lamport]));
  // mục được ghi lại SAU khi lô này rời máy (Lamport lớn hơn bản đã gửi) vẫn ở lại hàng đợi
  const queue = box.queue.filter((e) => !(sentKeys.has(e.key) && e.lamport <= sentKeys.get(e.key)!));
  return { lamport: Math.max(box.lamport, resp.lamport), known, queue };
}

export function conflicts(box: Outbox): ServerEntry[] {
  return Object.values(box.known).filter((e) => e.conflict);
}
