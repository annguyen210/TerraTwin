/**
 * Màu nhóm / cụm cho phân tích rủi ro tương quan (15/12/2026) — bảng màu phân loại đã chạy bộ kiểm (lệch sắc người mù màu
 * kề nhau ≥ 9, sàn nhìn thường ≥ 19, cả nền sáng lẫn tối). Thứ tự CỐ ĐỊNH theo số nhóm, không theo hạng. Nền sáng có 3 màu
 * dưới 3:1 → mọi chỗ dùng màu đều kèm nhãn chữ / bảng số. Bản đồ (nền ảnh vệ tinh tối) dùng bước tối.
 */
export const CAT_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"];
export const CAT_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181"];
export const catVar = (i: number) => `var(--cat-${(i % 5) + 1})`;
