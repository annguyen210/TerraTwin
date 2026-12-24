/**
 * NGÀY & GIỜ KIỂU VIỆT, THEO GIỜ VIỆT NAM (v1.20, 14/12/2026). Kiểm Chrome 14/12: nhật ký thửa in giờ theo múi giờ của MÁY
 * (máy đặt −07:00 → lệch 14 tiếng so với Việt Nam) và khối Lịch sử nước in ngày máy "2025-10-01" cạnh "1/10/2025".
 */
const VN = "Asia/Ho_Chi_Minh";

/** "2025-10-01" → "1/10/2025" (vi) / "1 Oct 2025" (en) — ngày lịch, không đổi múi giờ. Không có ngày → "" (không in "undefined"). */
export function dmy(iso: string | null | undefined, en = false): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return iso;
  return en ? `${d} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]} ${y}` : `${d}/${m}/${y}`;
}

/** Câu/ô chữ từ máy chủ hiển thị tiếng Việt: ngày ISO đứng riêng → d/m/yyyy, số thập phân kèm đơn vị → dấu phẩy (cùng quy tắc
 *  backend textfix.vi_text). Không đụng toạ độ (không đơn vị), số phiên bản, ngày giờ ISO đầy đủ. */
export function viStr(s: string): string {
  if (typeof s !== "string") return s;     // v1.28.2: dữ liệu máy chủ đôi khi là số — không làm sập trang (sự cố /mo-hinh 16/12)
  return s
    // cặp "125.7/125.2 mm" (v1.28.3, kiểm Chrome 17/12 trên /mo-hinh): đơn vị chỉ đứng sau số thứ hai
    .replace(/(?<![\w.,/])(-?\d+)\.(\d+)\/(-?\d+)\.(\d+)(?=\s?(?:mm|km|ha|dB|°C|°|%|m|ngày|giờ|lần)(?![\p{L}\d]))/gu, "$1,$2/$3,$4")
    // "2/69.6 mm" (v1.28.4): số nguyên trước dấu /, số thập phân sau
    .replace(/(?<=(?<![\w.,/])\d+\/)(\d+)\.(\d+)(?=\s?(?:mm|km|ha|dB|°C|°|%|m|ngày|giờ|lần)(?![\p{L}\d]))/gu, "$1,$2")
    .replace(/(?<![\w.,/])(-?\d+)\.(\d+)(?=\s?(?:mm|km|ha|dB|°C|°|%|m|ngày|giờ|lần)(?![\p{L}\d]))/gu, "$1,$2")
    .replace(/(?<![\w/-])(\d{4})-(\d{2})-(\d{2})(?![\w-])/g, (_m, y, mo, d) => `${Number(d)}/${Number(mo)}/${y}`);
}

/** Thời điểm ISO (UTC "…Z") → "dd/mm HH:MM" theo giờ Việt Nam. */
/** "18:09 ngày 23/12/2026" (vi) / "23 December 2026 at 18:09" (en), theo giờ Việt Nam. Kiểm Chrome 24/12/2026: báo cáo in
 *  "Lập lúc lúc 18:09 23 tháng 12, 2026" — toLocaleString("vi-VN", dateStyle+timeStyle) tự chèn chữ "lúc". */
export function vnStamp(iso: string, en = false): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  if (en) return d.toLocaleString("en-GB", { timeZone: VN, dateStyle: "long", timeStyle: "short" });
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: VN, day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.hour}:${p.minute} ngày ${Number(p.day)}/${Number(p.month)}/${p.year}`;
}

export function vnDayTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: VN, day: "2-digit", month: "2-digit", hour: "2-digit",
    minute: "2-digit", hourCycle: "h23" }).formatToParts(d).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month} ${p.hour}:${p.minute}`;
}
