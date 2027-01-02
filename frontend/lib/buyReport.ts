/**
 * BÁO CÁO MUA ĐẤT MỘT CHẠM (23/12/2026). Kết quả kiểm tin rao đã có trên màn hình → chuyển sang /bao-cao?…&mua=1 để in kèm báo
 * cáo thẩm định thửa. Đi qua sessionStorage (cùng tab), KHÔNG qua URL: chữ tin rao có thể kèm số điện thoại người bán, và
 * KHÔNG gọi kiểm lại (mỗi lần kiểm ghi một dấu vân tay tin vào kho — in báo cáo không được đếm thành một lần kiểm mới).
 */
import type { ListingCheckResult } from "./api";

const KEY = "tt-buy-report";

// areaPick (v1.73.0): toạ độ là ĐIỂM GIỮA một khu vực, chưa phải thửa — báo cáo in không đưa bước quy hoạch cho điểm đó (rà mã PR #177)
export type BuyReport = { lat: number; lon: number; text: string; r: ListingCheckResult; at: string; areaPick?: boolean };

export function saveBuyReport(x: BuyReport): boolean {
  try { sessionStorage.setItem(KEY, JSON.stringify({ ...x, text: x.text.slice(0, 5000) })); return true; } catch { return false; }
}

/** Kết quả đã lưu cho ĐÚNG thửa này (lệch toạ độ > ~1 m thì không dùng — tránh in tin của thửa khác vào báo cáo). */
export function takeBuyReport(lat: number, lon: number): BuyReport | null {
  try {
    const x = JSON.parse(sessionStorage.getItem(KEY) || "null") as BuyReport | null;
    if (!x || !x.r || Math.abs(x.lat - lat) > 1e-5 || Math.abs(x.lon - lon) > 1e-5) return null;
    return x;
  } catch { return null; }
}
