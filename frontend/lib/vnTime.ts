/**
 * NGÀY & GIỜ KIỂU VIỆT, THEO GIỜ VIỆT NAM (v1.20, 14/12/2026). Kiểm Chrome 14/12: nhật ký thửa in giờ theo múi giờ của MÁY
 * (máy đặt −07:00 → lệch 14 tiếng so với Việt Nam) và khối Lịch sử nước in ngày máy "2025-10-01" cạnh "1/10/2025".
 */
const VN = "Asia/Ho_Chi_Minh";

/** "2025-10-01" → "1/10/2025" (vi) / "1 Oct 2025" (en) — ngày lịch, không đổi múi giờ. */
export function dmy(iso: string, en = false): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return iso;
  return en ? `${d} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]} ${y}` : `${d}/${m}/${y}`;
}

/** Thời điểm ISO (UTC "…Z") → "dd/mm HH:MM" theo giờ Việt Nam. */
export function vnDayTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: VN, day: "2-digit", month: "2-digit", hour: "2-digit",
    minute: "2-digit", hourCycle: "h23" }).formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month} ${p.hour}:${p.minute}`;
}
