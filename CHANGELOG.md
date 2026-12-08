# Nhật ký thay đổi — TerraTwin

Theo [Keep a Changelog 1.1.0](https://keepachangelog.com/vi/1.1.0/) và [Semantic Versioning 2.0.0](https://semver.org/lang/vi/).
Lịch sử chi tiết từng thay đổi: các commit trên nhánh `main` (mỗi commit ghi lý do và cách đã kiểm).

## [1.0.0] — 2026-12-08

Phiên bản phát hành chính thức đầu tiên. Phần mềm chạy công khai tại https://terratwin-web.vercel.app; mọi số kiểm định
dưới đây xem lại được trên `/mo-hinh`, bảng đối chiếu công nghệ trên `/cong-nghe`.

### Năng lực chính

**Hồ sơ đất số — sự thật về một mảnh đất**
- Lịch sử nước radar Sentinel-1 (nhìn xuyên mây) của đúng một thửa từ 2017, tách đợt trong/ngoài mùa lũ, chỉ số
  "số mùa lũ có nước" kèm khoảng tin cậy 95% (Wilson).
- Kiểm lời rao bán đất: từng câu được chấm Khớp / Mâu thuẫn / Không đủ dữ liệu cạnh số đo; đối chiếu địa danh trong tin với
  vị trí thật của thửa.
- Hồ sơ ký số Ed25519, sổ minh bạch Merkle neo GitHub và Bitcoin (OpenTimestamps); xuất W3C Verifiable Credential 2.0
  (eddsa-jcs-2022) và ISO 19152 LADM; trình duyệt tự kiểm hồ sơ, kể cả khi không có mạng.

**EUDR — hồ sơ vườn cà phê, cao su xuất khẩu**
- Vẽ hoặc nhập ranh vườn, kiểm tệp GeoJSON theo quy cách hệ thống thông tin EU (TRACES).
- Sàng lọc mất rừng sau 31/12/2020 (JRC GFC2020; JRC TMF và Hansen làm tham chiếu), khu bảo tồn; lô hàng với chứng thư
  Merkle; bản nháp tờ khai thẩm định (DDS).

**Ngân hàng, bảo hiểm**
- Báo cáo thẩm định in A4; thẩm định hàng loạt tới 50 thửa mỗi lượt, tiến độ đẩy về trực tiếp (Server-Sent Events).
- Giám sát danh mục hằng tuần; **rủi ro tập trung theo vị trí** (DBSCAN + Union-Find).
- API có tài liệu (`/nha-phat-trien`), **OGC API – Features** cho QGIS / ArcGIS / GDAL, máy chủ MCP chỉ đọc cho trợ lý AI.

**Vùng cao mất sóng**
- Gói dùng khi mất sóng (offline), phiếu in dán tường và **in phiếu cho cả thôn** (tới 40 nhà một lượt).
- Chỗ đất cao gần nhất (A* trên lưới độ cao) kèm **độ chắc chắn Monte Carlo** (1.000 lần mô phỏng sai số ±2 m).
- Cảnh báo qua SMS (cổng eSMS hoặc điện thoại Android làm trạm, số phải xác minh), Zalo, Telegram, ntfy, email, webhook,
  thông báo đẩy.

**Thí điểm và đo hiệu quả**
- Đợt thí điểm với link mời; báo cáo số đếm thật (người tham gia, người quay lại, hồ sơ, thửa, mức hài lòng, thời gian tiết
  kiệm), công khai khi quản trị bật.

**Tài khoản và bảo mật**
- Mật khẩu Argon2id, xác thực hai lớp, passkey (vân tay / khuôn mặt), đăng nhập Google (OIDC, bật khi có mã ứng dụng),
  khoá đăng nhập sai, CSP chặt, quét OWASP ZAP mỗi ngày.

**Chất lượng và vận hành**
- Hơn 1.000 kiểm thử tự động trên SQLite và PostgreSQL; E2E trình duyệt thật trên bản cục bộ (có tài khoản) và bản
  production (chỉ đọc); Lighthouse truy cập 100; quét trợ năng axe.
- SBOM CycloneDX 1.5 + quét giấy phép thư viện, đo độ phủ kiểm thử, sao lưu mã hoá mỗi đêm kèm khôi phục thử.

### Kiểm định đã công bố
- Lịch sử nước radar so bản đồ ngập UNOSAT, 10 trận: bắt 60/80 điểm ngập, 0/73 điểm khô báo nhầm; bản đồ từ vệ tinh khác
  Sentinel-1 chỉ khớp 6/16.
- Nhận câu "không ngập", "cao ráo" trong tin rao: F1 0,88 (42 tin thật, nhãn người độc lập).
- Khả năng ngập theo độ cao: AUC 0,82 (122 điểm ở 13 tỉnh giữ riêng).
- Xác suất lũ đã hiệu chuẩn: Brier 0,081 (khí hậu nền 0,132).

### Giới hạn đã biết
- Chưa có khách trả tiền; kiểm thực địa 0/30 đợt người dùng xác nhận.
- Mô hình đã trượt và công bố: U-Net radar bản 1 và 2, sàng lọc EUDR bản 2, "chạm một điểm là có ranh vườn"; xác suất sạt
  lở chưa đạt chuẩn nên không hiển thị.
- Chạy trên hạ tầng miễn phí: máy chủ ngủ (~45 giây để thức), Open-Meteo hay chặn địa chỉ IP dùng chung (có nguồn dự phòng
  MET Norway). Cần máy chủ trả phí và khoá Open-Meteo thương mại trước khi bán.
- Điều khoản và chính sách dữ liệu là bản nháp chờ luật sư duyệt; máy chủ đặt ngoài Việt Nam — hồ sơ chuyển dữ liệu ra nước
  ngoài theo Luật 91/2025/QH15 chưa làm.
- Cảnh báo SMS và đăng nhập Google đã xong mã, chỉ bật khi chủ dự án đặt khoá.

### Đối chiếu danh sách công nghệ ("terratwin full upgrade", 413 mục)
117 đang dùng · 45 do nền tảng cung cấp · 8 có kế hoạch (chờ tài khoản: Google, Kaggle, Grafana, Langfuse…) · 243 không
áp dụng, mỗi mục ghi lý do — `/cong-nghe`.

[1.0.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.0.0
