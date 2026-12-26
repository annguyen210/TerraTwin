# Tiện ích trình duyệt "TerraTwin — Kiểm tin rao đất" (A–Z mục C9)

Gắn nút **Kiểm bằng TerraTwin** lên trang rao bán đất (batdongsan, nhatot/chotot, alonhadat, muaban, homedy, guland). Bấm → mở
TerraTwin ở thẻ mới với nội dung tin điền sẵn vào ô tìm; TerraTwin tìm toạ độ / link bản đồ trong tin và chuyển sang tab
Kiểm chứng để đối chiếu từng câu với số đo radar, địa hình, giá rao khu vực.

**Riêng tư:** chữ của tin đi qua phần `#tin=` của đường dẫn — trình duyệt KHÔNG gửi phần sau `#` lên máy chủ nào. Tiện ích chỉ
xin quyền `activeTab` + `scripting`, không đọc cookie, không gửi dữ liệu đi đâu khác.

## Dùng thử (chế độ nhà phát triển)
1. Chrome / Edge → `chrome://extensions` → bật **Chế độ dành cho nhà phát triển**.
2. **Tải tiện ích đã giải nén** → chọn thư mục `extension/` này.
3. Mở một tin rao trên các trang trên → nút xanh góc dưới phải.

## Đưa lên Chrome Web Store (việc của chủ dự án)
Cần tài khoản nhà phát triển Chrome Web Store (phí đăng ký một lần) — nén thư mục này thành `.zip` rồi tải lên. Ảnh biểu tượng
`icon-128.png` lấy từ biểu tượng ứng dụng; trang chính sách quyền riêng tư: https://terratwin-web.vercel.app/privacy.
