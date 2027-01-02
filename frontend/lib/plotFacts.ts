/**
 * SỐ LIỆU THỬA DÙNG CHUNG (29/11/2026) — mỗi khối (Lịch sử nước, Khí hậu 2050…) vẫn tự tải dữ liệu như cũ, xong thì PHÁT
 * kết quả ở đây; thẻ "Bức tranh nhanh" ở đầu tab Hồ sơ NGHE và vẽ lại bằng hình — không gọi mạng thêm lượt nào (máy chủ
 * miễn phí 0,1 CPU). Khoá theo toạ độ làm tròn: đổi thửa thì số của thửa cũ không lọt sang.
 */
import { useEffect, useState } from "react";

export type FactKind = "water" | "water_prog" | "climate" | "analogs";   // water_prog: tiến độ đọc radar (v1.71.0 — dòng trả lời dưới tên thửa)
export type Fact<T = unknown> = { state: "ok" | "error" | "off"; data?: T };

const store = new Map<string, Fact>();
const EVT = "tt-plot-fact";
const key = (kind: FactKind, lat: number, lon: number) => `${kind}:${lat.toFixed(5)},${lon.toFixed(5)}`;

export function publishFact<T>(kind: FactKind, lat: number, lon: number, fact: Fact<T>): void {
  const k = key(kind, lat, lon);
  store.set(k, fact);
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(EVT, { detail: k }));
}

/** v1.71.0 — xoá số của một khối (vd. lỗi "máy chủ chưa trả lời" khi lượt thử lại đã chạy được) → bên nghe về trạng thái "đang tải". */
export function clearFact(kind: FactKind, lat: number, lon: number): void {
  const k = key(kind, lat, lon);
  if (!store.delete(k)) return;
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(EVT, { detail: k }));
}

export function usePlotFact<T>(kind: FactKind, lat: number, lon: number): Fact<T> | undefined {
  const k = key(kind, lat, lon);
  const [f, setF] = useState<Fact<T> | undefined>(() => store.get(k) as Fact<T> | undefined);
  useEffect(() => {
    setF(store.get(k) as Fact<T> | undefined);
    const on = (e: Event) => { if ((e as CustomEvent<string>).detail === k) setF(store.get(k) as Fact<T> | undefined); };
    window.addEventListener(EVT, on);
    return () => window.removeEventListener(EVT, on);
  }, [k]);
  return f;
}
