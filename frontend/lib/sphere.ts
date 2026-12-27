/** Hình học trên mặt cầu cho "Đi xem đất" (v1.48.0) — chạy trên điện thoại theo từng lần GPS cập nhật, không cần mạng. Tách riêng khỏi geo.ts (đọc toạ độ) cho gọn. */

const R = 6371008.8; // bán kính Trái Đất trung bình (m)
const rad = (d: number) => (d * Math.PI) / 180;

/** Khoảng cách đường tròn lớn (haversine), mét. */
export function distanceM(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const dLat = rad(lat2 - lat1), dLon = rad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Phương vị ban đầu từ điểm 1 tới điểm 2 (độ, 0 = Bắc, theo chiều kim đồng hồ). */
export function bearingDeg(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const y = Math.sin(rad(lon2 - lon1)) * Math.cos(rad(lat2));
  const x = Math.cos(rad(lat1)) * Math.sin(rad(lat2)) - Math.sin(rad(lat1)) * Math.cos(rad(lat2)) * Math.cos(rad(lon2 - lon1));
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

const VI = ["Bắc", "Đông Bắc", "Đông", "Đông Nam", "Nam", "Tây Nam", "Tây", "Tây Bắc"];
const EN = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"];
export function compassName(deg: number, en = false): string {
  const i = Math.floor((((deg % 360) + 360) % 360 + 22.5) / 45) % 8;
  return (en ? EN : VI)[i];
}

/** Người đang đứng ở mảnh đất chưa — THẬN TRỌNG (rà mã PR #143): chỉ "đã tới" khi cả vị trí ước lượng nằm trong bán kính `r`
 *  VÀ GPS đủ chính xác (±30 m); GPS kém hơn ±60 m thì "chưa chắc"; vị trí cũ hơn 30 giây thì "chưa chắc". */
export function arrival(distM: number, accM: number, ageMs = 0, r = 25): "here" | "near" | "far" | "unsure" {
  if (accM > 60 || ageMs > 30_000) return "unsure";
  if (distM <= r && accM <= 30) return "here";
  if (distM <= 150) return "near";
  return "far";
}
