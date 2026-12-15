/**
 * NHỚ BẢN GẦN NHẤT TRÊN MÁY (v1.23.0, 15/12/2026) — mở lại thửa đã xem thì hiện NGAY số liệu lần trước (ghi rõ giờ), rồi tự thay
 * bằng bản mới khi máy chủ miễn phí thức dậy (30–60 giây). Chỉ là tiện lợi cho từng người xem: dữ liệu công khai theo toạ độ
 * (hồ sơ thửa), không có gì riêng tư; bộ nhớ trình duyệt đầy / bị chặn thì lặng lẽ bỏ qua. Giữ tối đa MAX bản (bỏ bản cũ nhất).
 */
const PREFIX = "tt-last:";
const INDEX = "tt-last:index";
const MAX = 30;

export type Remembered<T> = { at: string; v: T };

export function recall<T>(key: string): Remembered<T> | null {
  try {
    const raw = localStorage.getItem(PREFIX + key);
    return raw ? (JSON.parse(raw) as Remembered<T>) : null;
  } catch { return null; }
}

export function remember<T>(key: string, value: T): void {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify({ at: new Date().toISOString(), v: value }));
    const idx = (JSON.parse(localStorage.getItem(INDEX) || "[]") as string[]).filter((k) => k !== key);
    idx.push(key);
    while (idx.length > MAX) localStorage.removeItem(PREFIX + idx.shift()!);
    localStorage.setItem(INDEX, JSON.stringify(idx));
  } catch { /* bộ nhớ đầy / chế độ riêng tư — không nhớ, trang vẫn chạy */ }
}
