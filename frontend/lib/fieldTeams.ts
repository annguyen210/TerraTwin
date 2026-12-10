/**
 * Màu đội + kiểu lộ trình của trang /thuc-dia — tệp riêng, KHÔNG nằm trong components/FieldMap.tsx: trang nhập màu ngay lúc
 * vẽ, nếu lấy từ tệp bản đồ thì kéo luôn MapLibre vào gói đầu dù bản đồ nạp động (rà mã PR #85).
 */
export type FieldRoute = { team: number; depot: { lat: number; lon: number }; stops: { id: number; name: string; lat: number; lon: number; done: boolean }[] };
export const TEAM_COLORS = ["#e4572e", "#2e86de", "#17a673", "#a55eea", "#f0a202"];
