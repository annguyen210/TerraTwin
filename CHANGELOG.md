# Nhật ký thay đổi — TerraTwin

Theo [Keep a Changelog 1.1.0](https://keepachangelog.com/vi/1.1.0/) và [Semantic Versioning 2.0.0](https://semver.org/lang/vi/).
Lịch sử chi tiết từng thay đổi: các commit trên nhánh `main` (mỗi commit ghi lý do và cách đã kiểm).

## [1.73.0] — 2027-01-02

### Quy hoạch & pháp lý — bước TerraTwin không làm thay được, nay nói thẳng và dẫn tới đúng chỗ
- Tra nhanh thị trường 2/1/2027: người mua đất tra QUY HOẠCH đầu tiên (Guland, Meey Map, Quy hoạch Việt…); TerraTwin không có dữ liệu
  quy hoạch / địa chính. Khối "Quy hoạch & pháp lý" (tab Kiểm chứng của thửa + báo cáo mua đất in A4): mở đúng vị trí thửa trên bản đồ
  quy hoạch Guland (đường link đã thử trên Chrome: mở đúng Xã Tuệ Tĩnh, lớp QH 2030), chỉ nơi xin thông tin chính thức (Văn phòng
  đăng ký đất đai / Cổng Dịch vụ công quốc gia), 4 câu phải hỏi để chép. Ghi rõ đây là dịch vụ bên ngoài, chỉ tham khảo nhanh.

### Giảm lưu lượng Neon — đo rồi mới sửa
- Đo 2/1/2027 trên Neon: 0,51 GB lưu lượng trong ~1,5 ngày (≈ 10 GB/tháng, gấp đôi hạn mức miễn phí 5 GB — tháng 11 từng sập vì
  đúng lý do này). Bảng kv_cache: 75 000 dòng / 101 MB; khối "osm" trung bình 332 KB, lớn nhất 8,5 MB; 4 723/6 939 khối "realdata"
  đã hết hạn mà không ai dọn.
- Sửa: (1) khối lớn nay được nhớ trong RAM (trước: khối > 1/4 bộ nhớ bị bỏ qua → kéo lại từ CSDL MỖI lần), bộ nhớ 12 → 24 MB;
  (2) ghi đè bằng INSERT … ON CONFLICT (trước đọc nguyên giá trị cũ về rồi mới ghi); (3) phản hồi OpenStreetMap chỉ giữ phần dùng
  tới, toạ độ 6 chữ số (~0,1 m); (4) lượt quét nền 6 giờ/lần dọn bản ghi hết hạn (trước không ai gọi); (5) đếm bằng COUNT.
- Bản đồ công nghệ: OAuth 2.0 + OpenID Connect chuyển "Có kế hoạch" → "Đang dùng" (đăng nhập Google chạy trên production từ
  2/1/2027) — 212 đang dùng / 150 chưa dùng / 6 có kế hoạch.
- Sửa theo rà mã PR #177: bản in A4 của khối quy hoạch chữ đen nền trắng, bỏ nút chép, link in kèm địa chỉ thật; báo cáo mua đất
  in từ ĐIỂM GIỮA khu vực (chưa phải thửa) không đưa bước quy hoạch. Giữ nguyên: dọn bộ nhớ đệm chạy trong lượt quét nền sweep_all —
  chính là lượt lịch radar.yml gọi mỗi 6 giờ (/api/radar/sweep-all), nên production vẫn được dọn đều.

## [1.72.1] — 2027-01-02

### Kiểm production sau 1.72.0 — chỉ đúng chỗ
- Token Telegram trên production ĐÚNG: /api/channels/telegram/link trả bot terratwin_canhbao_bot (getMe).
- Sửa: lời bot Telegram, thông báo "đã tắt email" (v1.70) và trang /tat-email chỉ "Tài khoản → Kênh nhận cảnh báo" nhưng khung kênh
  chỉ có ở trang Danh mục — và ở đó chỉ hiện khi ĐÃ lưu thửa (người mới không thấy; rà mã PR #176). Nay trang Tài khoản có khung Kênh
  nhận cảnh báo (ai đăng nhập cũng vào được), mọi lời chỉ đường kèm link /tai-khoan#kenh (tự cuộn tới, chuyển tiêu điểm); chưa đặt
  URL công khai thì chỉ đường bằng chữ, không gửi link localhost. Link /danh-muc#kenh cũng tự mở khung, chờ tới ~1 phút khi máy chủ ngủ.

## [1.72.0] — 2027-01-02

### Nối Telegram một chạm
- 2/1/2027 đã có bot Telegram trên máy chủ (TERRATWIN_TELEGRAM_TOKEN, /api/channels/status → telegram: true), nhưng giao diện vẫn
  bảo người dùng tự lấy chat_id qua @userinfobot rồi TỰ DỰNG webhook trung gian — người thường không làm nổi.
- Nay: Tài khoản → Kênh nhận cảnh báo → Telegram → "Mở Telegram và nối" → mở đúng bot kèm mã nối có chữ ký của tài khoản (hết hạn
  30 phút, không giả được) → bấm Start → bot trả lời "Đã nối TerraTwin ✅", kênh tự hiện trong danh sách. Máy chủ đọc tin bằng
  getUpdates (không cần webhook, hợp máy chủ miễn phí ngủ khi vắng); tên bot tự hỏi Telegram từ token (getMe).
- Bấm Start không kèm mã / mã hết hạn → bot trả lời hướng dẫn. Cùng tài khoản + cùng Telegram không tạo kênh thứ hai.
- Bài kiểm: backend tests/test_telegram_link.py (mã nối đúng tài khoản / hết hạn / không giả được, /start tạo kênh không trùng,
  trả lời hướng dẫn, link + claim qua API, 503 khi chưa bật).
- Sửa theo rà mã PR #175: một tin "/start" ký tự lạ từng làm nổ vòng đọc và KẸT việc nối của mọi người → kiểm dạng mã trước, mỗi
  tin xử lý riêng, tin hỏng bị bỏ qua; chỉ nối trong tin nhắn riêng (nhóm không nhận cảnh báo kèm link thửa); mã nối dùng MỘT lần
  và có phần ngẫu nhiên (hai lần bấm cùng giây từng ra cùng mã); không gắn kênh cho tài khoản đã xoá; giao diện hỏi theo ĐÚNG mã
  nối (nối Telegram thứ hai không báo xong nhầm), hỏi lặp tới hết hạn 30 phút (3 giây rồi 15 giây), cửa sổ bị chặn thì hiện link
  bấm tay thay vì rời trang, báo khi máy chủ không hỏi được Telegram, bấm lại được khi đang chờ; lượt quét radar nền cũng đọc tin
  bot (bấm Start sau khi đóng trang vẫn được nối). Giữ nguyên: mức gửi mặc định "cảnh báo" (các kênh khác cũng chưa đổi mức sau khi
  tạo), chưa có ràng buộc duy nhất ở CSDL (mã dùng một lần đã chặn phần lớn trường hợp trùng).

## [1.71.1] — 2027-01-01

### Kiểm production sau 1.71.0
- Đo lại trên production (khung 390×844, gõ toạ độ ruộng mới chưa từng đọc): 1 giây sau khi gõ đã có dòng tiến độ ngay dưới tên thửa
  (trong màn hình), radar đọc ngay cả khi đang ở tab Kiểm chứng (20/473 cảnh ở giây 20), câu trả lời hiện ở giây 94 — không phải
  đổi tab. Trước 1.71.0: tab không số, radar không chạy tới khi tự sang tab Hồ sơ.
- Sửa: bấm "Xem →" chuyển sang tab Hồ sơ nhưng KHÔNG cuộn tới Lịch sử nước (cuộn lúc 350 ms khi hiệu ứng chuyển tab chưa xong, khối
  còn ẩn) → dò tới khi khối hiện rồi mới cuộn.

## [1.71.0] — 2027-01-01

### 60 giây đầu của người mới — đo trên production rồi mới sửa
- Đo 1/1/2027 trên khung điện thoại 390×844: người mới gõ toạ độ thửa của mình → thửa mở ở tab "Kiểm chứng" (ý định mặc định
  "Mua đất") không một con số; radar CHỈ bắt đầu đọc khi tự chuyển sang tab "Hồ sơ" (ngồi không 37 giây), rồi chờ thêm ~66 giây.
  Thửa mẫu: câu trả lời chính nằm ở 836 px — dưới mép màn hình 844 px.
- Radar đọc NGAY khi mở thửa, ở mọi tab (Bức tranh nhanh + Lịch sử nước gắn sẵn, ẩn khi không ở tab Hồ sơ; máy chủ gộp lượt đọc trùng).
- Câu trả lời ngay dưới tên thửa, ở mọi tab: đang đọc → tiến độ thật (số cảnh đã đọc / tổng, thời gian đã chạy, thanh tiến độ);
  xong → câu lời thường máy chủ đã viết, tô màu theo mức, bấm là tới phần chi tiết. Không gọi mạng thêm lượt nào (lib/plotFacts).
- Phòng hờ khi máy chủ không trả lời: trước đây lượt hỏi đầu của Lịch sử nước lỗi (sau khi lớp gọi mạng đã chờ máy chủ thức dậy)
  là radar DỪNG HẲN chờ bấm "Thử lại" — nút nằm ở tab Hồ sơ mà người mới không mở. Nay tự thử lại mỗi 10 giây (hỏi trạng thái ≤ 4
  phút, bắt đầu / hỏi tiến độ ≤ 6 lần); dòng dưới tên thửa báo "máy chủ chưa trả lời — tự thử lại" thay vì biến mất. (Tình huống
  này thấy trên bản xem trước Vercel — bị CORS chặn gọi máy chủ — CHƯA quan sát được trên production.)
- Sửa theo rà mã PR #173: lớp CSS đổi thành .plot-ans (.ph trùng bảng điều khiển ở trang chia sẻ /plot/… — sẽ vỡ bố cục); đồng hồ
  không còn đọc to mỗi giây; đồng hồ theo lượt đọc thật trên máy chủ khi vào giữa chừng; thửa mới bỏ điểm số thửa cũ (không chặn
  radar nhầm); điểm giữa khu vực không đọc radar nền; "xem nhanh" chỉ gọi khi đang ở tab Hồ sơ; rời tab Hồ sơ gỡ cảnh radar khỏi
  bản đồ; "Xem →" tới đúng phần Lịch sử nước; bấm "Thử đọc lại" xoá lỗi cũ ở dòng dưới tên thửa. Giữ nguyên: câu lời thường theo
  ngôn ngữ lúc đọc (giống Bức tranh nhanh có sẵn).

## [1.70.0] — 2027-01-01

### Cảnh báo tới tận tay — lý do để người dùng quay lại
- Lỗ hổng tìm được: email đã chạy thật (Brevo), nhưng người dùng MỚI không có kênh nhận tin nào theo mặc định — lưu thửa, radar thấy
  nguy cơ, mà không một tin nào tới tay trừ khi tự tìm vào cài đặt. Và email cảnh báo KHÔNG có link nào để bấm quay lại thửa.
- Xác thực email xong (hoặc đăng nhập Google lần đầu) → TỰ có kênh email nhận cảnh báo mức "cảnh báo" trở lên cho các thửa đã lưu;
  đã có kênh email (kể cả đã tắt) thì không tạo lại — tôn trọng lựa chọn tắt.
- Mọi tin cảnh báo (email, Zalo, Telegram, ntfy, thông báo đẩy) có link mở ĐÚNG thửa. Mỗi email có link "tắt email cảnh báo" — mở ra
  trang có NÚT BẤM (POST /api/channels/unsubscribe, token ký chỉ tắt đúng một kênh), không tự tắt khi mở vì bộ lọc thư hay tự mở link.
- ĐO được cảnh báo có kéo người dùng quay lại không: link mang ?src=alert&via=<kênh> → sự kiện ẩn danh "return_alert" (một lần mỗi
  link) → trang quản trị hiện "Quay lại nhờ cảnh báo" cạnh tỉ lệ quay lại 7 ngày.
- Bài kiểm: backend tests/test_account.py (tự bật kênh, link đúng thửa + link tắt, token sai / khác loại không tắt được, tắt rồi không
  bật lại ngầm, sự kiện được đếm); frontend scripts/test-return-alert.mjs.
- Sửa theo rà mã PR #172: token tắt gắn cả chủ kênh + mã băm địa chỉ (id kênh bị dùng lại không tắt nhầm kênh người khác); nút
  "Tắt / Bật lại" từng kênh trong trang Tài khoản (POST /api/channels/{id}/enable); không tự bật khi người dùng đã chọn không nhận
  cảnh báo, và báo danh mục cũng tôn trọng lựa chọn đó; chỉ tự bật ở lần xác thực ĐẦU (mở lại link cũ không tạo lại kênh đã xoá);
  đăng nhập Google xác thực tài khoản cũ cũng bật; link Zalo/Telegram đặt ngay dòng 2 (Zalo cắt 400 ký tự) và mang đúng tên kênh;
  link có id cảnh báo (mỗi tin đếm riêng), được xoá khỏi thanh địa chỉ (chia sẻ không thổi số), đếm sau 3 giây (không đếm quản trị);
  chưa đặt TERRATWIN_PUBLIC_URL thì không gắn link (không gửi link localhost). SMS giữ nguyên: 160 ký tự, thêm link mất câu "gọi 112".

## [1.69.1] — 2027-01-01

### Số liệu công khai không còn trống "—" hơn 40 giây sau mỗi lần triển khai
- Kiểm production 1/1/2027: mở /he-thong ngay sau bản mới, mọi ô số liệu hiện "—" hơn 40 giây dù máy chủ trả lời dưới 1 giây — bộ đệm
  web còn trống và lời gọi qua bộ đệm chờ tới 60 giây mới rơi về gọi thẳng máy chủ. Nay bộ đệm chưa về sau 5 giây thì gọi thẳng máy
  chủ SONG SONG, bên nào về trước thì dùng (ảnh hưởng mọi số liệu công khai: hệ thống, thẻ mô hình, độ tin cậy, thống kê EUDR…).
- Rà lại toàn bộ trang production khi máy chủ sống (hệ thống, mô hình, so sánh, khám phá, bản đồ lũ, trạng thái, phòng dữ liệu, so sánh
  tin, lô hàng, thiết bị, gói sẵn sàng, một chạm, thí điểm, người mua): không còn ô trống, "đang tải" treo, hay chữ lỗi.

## [1.69.0] — 2027-01-01

### Canh máy chủ tự động + kiểm trên điện thoại trong trình duyệt nhúng Zalo
- CANH MÁY CHỦ (ops/watch_api.py, chạy trong radar.yml NGAY SAU lượt quét 6 giờ/lần — api đã thức sẵn, không thêm lượt đánh thức, không
  tốn thêm giờ Render): bị ĐÌNH CHỈ (503 + x-render-routing: suspend) / không trả lời / KẸT BẢN CŨ (commit backend đang chạy khác main
  đã ≥ 3 giờ) → mở / cập nhật issue nhãn `api-watch` (GitHub gửi email cho chủ repo — báo được cả khi chưa có khoá Telegram / Zalo);
  kẹt bản → tự chạy lại deploy-api.yml; bình thường lại → tự đóng issue. Hai lần trước không ai biết: đình chỉ 27/12/2026 → 1/1/2027, và
  1/1/2027 api sống lại nhưng kẹt bản 1.46.0. Bài kiểm backend/tests/test_ops_watch_api.py.
- E2E mới "trình duyệt NHÚNG ZALO": WebView Android (chuỗi nhận dạng Zalo thật), màn cảm ứng, KHÔNG có nhận giọng trong trình duyệt;
  9 trang người dùng hay mở (trang đầu, sổ đỏ, phòng giao dịch, đặt cọc, đi xem đất, vay vốn, thiệt hại, trang thửa, mẫu) — không vỡ (kể cả
  mã HTTP lỗi), không tràn ngang, nút chính ≥ 44 px; hỏi một câu qua ô trang đầu ra thẻ trả lời; micro ẩn hoặc đi đường dự phòng có báo trước.
- Rà mã PR #170: canh máy chủ là JOB RIÊNG (lượt quét lâu không chiếm hết giờ, báo đỏ không bỏ qua bước hâm nóng); chỉ đóng sự cố khi ĐÃ
  XÁC MINH đúng bản; "kẹt bản" đo từ lúc bản mới ĐỦ ĐIỀU KIỆN (CI + E2E đạt) ≥ 1,5 giờ; bản quá cũ chưa có /api/version cũng là kẹt bản;
  MỘT issue cho một sự cố (đổi tiêu đề khi trạng thái đổi), giao cho chủ repo; lệnh GitHub hỏng thì báo đỏ, không im lặng.
- Sửa thấy được khi đo production ở khổ 390 px: nút chính chỉ cao 37–40 px trên điện thoại → tối thiểu 44 px khi bấm bằng ngón tay.

## [1.68.1] — 2027-01-01

### Sửa theo lần rà production 1/1/2027 (máy chủ dữ liệu chạy lại)
- Máy chủ dữ liệu kẹt bản 1.46.0 suốt thời gian bị đình chỉ (Deploy Hook trả 409) — đã triển khai lại bản 1.68.0 bằng workflow
  "Bảo đảm backend lên đúng bản"; rà lại các luồng có số đo trên production.
- Rào chắn chống số bịa của trợ lý che nhầm NGÀY THẬT khi câu trả lời là danh sách: "- 12 / 7 / 2017" (gạch đầu dòng) và
  "2017 – 13 / 9 / 2017" (gạch nối khoảng) bị đọc thành số âm → "[số đã ẩn] / 7 / 2017". Nay gạch đầu dòng và gạch nối giữa hai số
  không còn bị hiểu là dấu âm; dấu âm thật sau chữ ("thay đổi - 7,3") vẫn được kiểm như cũ. Bài kiểm tests/test_guard.py.
- Trợ lý EUDR trả "chưa có đoạn nào" cho câu hay gặp nhất "Cà phê xuất khẩu sang châu Âu cần giấy tờ gì?" (không khớp đủ 60 % âm tiết
  với đoạn luật). Thêm câu hỏi mẫu theo cách nông dân hỏi vào Điều 9 (thông tin phải khai) và Điều 3 (điều kiện bán vào EU) — nay trả lời
  có trích dẫn; câu lạc đề ("giá cà phê hôm nay") vẫn không trả bừa. Bài kiểm tests/test_trust_infra.py.
- "Bom ngày" 1/1/2027: hai bài kiểm so với năm của HÔM NAY nên đỏ đúng dịp sang năm (ghép ERA5: "hôm nay − 10 ngày" còn ở năm cũ;
  ảnh đối chiếu: so với năm nay thay vì năm của ảnh tìm được) — phần mềm đúng, bài kiểm sửa cho không phụ thuộc ngày. CI đỏ sẽ chặn luôn
  việc triển khai backend, nên sửa ngay.
- Rà mã PR #168: câu hỏi GIÁ ("giá cà phê xuất khẩu sang châu Âu") không bị trả bằng đoạn luật về giấy tờ; dấu trừ toán học "−" đầu dòng
  và "năm 2050 −2,5" vẫn là số âm.

## [1.68.0] — 2026-12-31

### Phòng giao dịch mua – bán — một link chung cho người mua và người bán
- Nỗi lo lớn nhất khi mua đất: mất cọc, bị dẫn đi xem một mảnh nhưng sổ là mảnh khác, giấy tờ đưa lúc đầu khác lúc công chứng. Từ
  trang thửa bấm "Phòng giao dịch với người bán" → hai link: của mình (giữ riêng) và gửi người bán (Zalo / tin nhắn).
- Trong phòng: 5 bước xem đất → hỏi Văn phòng đăng ký → đặt cọc bằng văn bản (Điều 328 BLDS 2015) → công chứng (Luật Đất đai 2024) →
  đăng ký biến động trong 30 ngày; MỖI BÊN tự đánh dấu, bước chỉ "xong" khi CẢ HAI xác nhận. Hỏi – đáp (người mua có câu gợi ý: thế chấp,
  tranh chấp, quy hoạch, vợ/chồng cùng ký, nước lên), ghi chú / cam kết, mỗi mục có giờ.
- Giấy tờ đối chiếu bằng MÃ BĂM: máy tự tính SHA-256 của ảnh sổ, hợp đồng cọc — tệp KHÔNG gửi đi đâu; đến lúc công chứng chọn lại tệp
  để biết "khớp / không khớp" với tệp đã ghi.
- Nhật ký NỐI CHUỖI BĂM có số thứ tự (sửa / chèn một mục là lộ đúng số mục đó; xoá mục CUỐI cũng lộ vì đầu chuỗi ghi riêng ở phòng)
  + biên bản JSON ký Ed25519, ai cầm cũng kiểm được ở POST /api/deal/verify (chỉ nhận đúng loại biên bản giao dịch — hồ sơ khác ký cùng
  khoá không lọt; tệp sai dạng → không hợp lệ, không lỗi máy chủ). Hai bên ghi cùng lúc → ràng buộc một mắt xích một kế tiếp, mục sau
  tự thử lại trên đầu chuỗi mới — chuỗi không rẽ nhánh (rà mã PR #167).
- Kiểm tệp so với ĐÚNG giấy tờ gốc (từng mục), không phải "khớp bất kỳ tệp nào"; ô chọn tệp dùng được bằng bàn phím; một máy giữ cả hai
  link thì hỏi vào với vai nào; đổi link (#) trong cùng tab đổi vai ngay; link mời người bán lưu lại ở "Phòng của bạn"; phòng không gắn
  tài khoản nào; phản hồi không lưu đệm (no-store).
- Không cần tài khoản: khoá mỗi bên nằm sau dấu # của link (không vào nhật ký máy chủ), máy chủ chỉ giữ SHA-256 của khoá; sai khoá và
  không có phòng trả cùng một câu (không dò được mã phòng). Nói rõ: nhật ký hai bên tự ghi, KHÔNG thay hợp đồng công chứng.
- Bài kiểm: backend tests/test_phong_giao_dich.py (vai theo khoá, hỏi – đáp, bước hai bên, chỉ mã băm, chuỗi băm lộ khi sửa CSDL, biên
  bản sửa một chữ → chữ ký hỏng); frontend scripts/test-deal.mjs; E2E hai trình duyệt (mua hỏi → bán đáp + xác nhận → chuỗi khớp).

## [1.67.0] — 2026-12-31

### Thẻ chia sẻ Zalo / Facebook — link TerraTwin hiện ảnh xem trước có số đo thật
- Trước đây dán link TerraTwin vào Zalo / Facebook / Messenger chỉ hiện chữ trơn (không có og:image) — người Việt truyền tai nhau
  bằng nhóm Zalo, link không có ảnh thì không ai bấm.
- Link một thửa (/plot/<lat>,<lon>) nay hiện THẺ: tên nơi, "Radar thấy nước N đợt từ năm …", đợt gần nhất, dải 10 năm (ô sáng = năm
  radar thấy nước). Số đo CHỈ lấy từ bộ nhớ đệm máy chủ (/api/water/summary — không chạy radar, không tốn hạn mức); chưa có / máy chủ
  ngừng → thẻ mời bấm vào xem, không đoán; radar mù (nhà cửa / tán cây) → nói rõ "0 đợt không có nghĩa là không ngập", không vẽ dải năm.
- Trang chủ có thẻ riêng. Chữ tiếng Việt có dấu bằng Be Vietnam Pro (tải đúng các chữ cần vẽ lúc dựng ảnh).
- Nút "Chia sẻ thửa" trên điện thoại mở bảng chia sẻ của máy (Zalo, Messenger…); máy tính vẫn chép link. Link thửa có tiêu đề riêng.
- Trung thực của thẻ (rà mã PR #166): khung đo có mặt nước thường xuyên (ao, sông, kênh — cờ mới `water_surface` trong
  /api/water/summary) → không nói "chưa thấy nước"; radar mù một phần nhưng CÓ thấy đợt → vẫn báo đúng số đợt kèm lưu ý có thể sót;
  đợt kéo qua năm mới sáng cả hai năm; toạ độ gửi nguyên để máy chủ làm tròn đúng khoá bộ nhớ đệm; chỉ tra tên nơi khi thửa đã có số đo.
- Riêng tư: font tải theo BỘ CHỮ CỐ ĐỊNH (đủ tiếng Việt có dấu) — không gửi nội dung thẻ (toạ độ, tên nơi, số đợt) cho Google Fonts.
- Bài kiểm scripts/test-og-plot.mjs (không số khi chưa đo, dải năm đúng đợt, radar mù / mặt nước thường xuyên, link hỏng) + backend.

## [1.66.1] — 2026-12-31

### Sửa theo lần rà production 30–31/12 (các trang không cần API, cả khổ điện thoại 390 px)
- Rà 35 đường dẫn trên production: tất cả trả 200 (hoặc 404 đúng ý ở đường chỉ có trang con); 13 trang chính không lỗi khi chạy, không chữ
  "undefined / NaN", không tràn ngang ở cả máy tính và khổ điện thoại; "Sổ ghi thửa này ở đâu?" chạy trên máy khi API ngừng.
- Khối "Máy chủ dữ liệu đang tạm ngưng" đã thu gọn thì GIỮ thu gọn suốt phiên — trước đây sang trang nào cũng bung lại giữa màn
  hình, trên điện thoại che khoảng 1/3 trang.
- Máy chủ bị đình chỉ mà máy vẫn giữ phiên: nút tài khoản hiện "Tài khoản · chờ máy chủ" (đọc được cả trên điện thoại) thay vì đổi thành
  "Đăng nhập" sau 95 giây (người dùng tưởng bị đăng xuất); máy chủ chạy lại → "Máy chủ đã chạy lại · tải tài khoản".
- Hình thể thửa: nhãn cạnh đặt ra NGOÀI theo pháp tuyến của từng cạnh (đúng cả thửa chữ L), lề ngang đủ rộng — trước nằm đè lên nét viền,
  "26,0 m" đọc thành "26,0,m", nhãn cạnh bên bị cắt.

## [1.66.0] — 2026-12-30

### Nói thay gõ ở ô trang đầu + đọc to câu trả lời
- Người làm nông, người lớn tuổi ít gõ chữ: nút micro ngay trong ô tìm trang đầu. Nói câu hỏi ("đất này có ngập không") → hỏi TerraTwin
  luôn; nói tên xã / huyện → điền vào ô để chọn kết quả như khi gõ (chỉ câu ĐÃ CHỐT vào ô — câu dở dang không bị gửi đi tìm địa danh).
  Nói thật nơi âm thanh đi: nhận giọng của TRÌNH DUYỆT — TerraTwin không nhận âm thanh, nhưng Chrome gửi tới dịch vụ nhận giọng của
  Google (thẻ ghi rõ); trình duyệt nhúng Zalo/Facebook không có thì ghi ≤ 20 giây gửi qua máy chủ tới nhà cung cấp chuyển chữ — báo
  TRƯỚC khi bấm, TerraTwin không lưu. Rời trang / gõ tay giữa chừng → bỏ kết quả cũ, không tải đoạn ghi lên; bấm hai lần không ra hai bản ghi;
  không nghe được gì → nói rõ, không im lặng.
- Thẻ "TerraTwin trả lời" có nút "Đọc to" chỉ khi máy có giọng tiếng Việt CHẠY TRÊN MÁY (localService) — không gửi chữ tới dịch vụ đọc
  của hãng; không có thì ẩn nút. Trợ lý cũ cũng ưu tiên giọng trên máy.
- Máy chủ dữ liệu tạm ngừng (Render hết giờ miễn phí, Neon hết hạn mức) thì "Hỏi TerraTwin" KHÔNG chết hẳn: phần đưa tới đúng công cụ
  chạy ngay trên máy với CÙNG bảng chủ đề (backend/data/ask_topics.json = frontend/lib/askTopics.json, bài kiểm hai phía giữ giống hệt) và
  cùng cách khớp nguyên từ; thẻ nói rõ câu trả lời bằng số đo sẽ có khi máy chủ chạy lại. Câu có toạ độ / EUDR vẫn cần máy chủ — không đoán.
- Hỏi xong không còn dòng "Chưa tìm được nơi này" của ô tìm địa danh chồng lên thẻ trả lời (thấy khi kiểm production v1.65.0).
- Hook dùng chung `lib/useVoice.ts` (đường chính + đường dự phòng, báo lỗi micro bị chặn, không tự gửi câu rỗng).

## [1.65.0] — 2026-12-30

### "Hỏi TerraTwin" — cửa vào kiểu AI ở ô tìm trang đầu
- Người dùng nói "hỏi AI cho nhanh": AI trả lời chung chung; TerraTwin trả lời bằng SỐ ĐO của đúng thửa. Nay ô tìm trang đầu nhận cả CÂU
  HỎI: bấm Enter → thẻ trả lời ngay dưới ô.
- `POST /api/hoi` (services/ask.py), định tuyến TẤT ĐỊNH, có bài kiểm từng nhánh: bảng toạ độ sổ đỏ → "Sổ ghi thửa này ở đâu?"; câu có
  toạ độ / link bản đồ → trợ lý theo thửa (số đo thật, rào chắn gỡ số bịa); câu EUDR → trợ lý EUDR có trích dẫn văn bản; thế chấp /
  quy hoạch / đặt cọc / giá / vay / bảo hiểm / sau lũ / đi xem đất / canh đất / làm nông → đúng công cụ đã đo được kèm một câu vì sao;
  hỏi về ngập / canh đất mà CHƯA có thửa → mời chọn đúng thửa (không lấy một điểm giữa huyện để đoán). Mọi câu qua rào chắn đầu vào (che
  số điện thoại / CCCD / email, bỏ câu chèn lệnh). Đường `/api/ask` cũ (hỏi kịch bản giả định) giữ nguyên.
- Câu cần ĐÚNG thửa mà chưa có thửa ("đất này có ngập không?") được GIỮ lại: gõ toạ độ / dán link bản đồ / bấm "Vị trí của tôi" (GPS sai số ≤ 1,5 km)
  là trả lời luôn bằng số đo, không gõ lại câu hỏi; địa danh (điểm giữa xã/huyện) và vị trí đoán theo mạng không tính là thửa.
- Tin rao dài (≥ 80 ký tự, không có "?") vẫn đi luồng kiểm tin. Bước E2E mới: câu hỏi đặt cọc → đúng `/dat-coc`.

## [1.64.0] — 2026-12-30

### "Hỏi đúng nơi": phiếu chuẩn bị đi hỏi Văn phòng đăng ký đất đai (`/so-do`)
- Từ tìm hiểu nhu cầu thật: nỗi sợ lớn của người mua là đất đang thế chấp, bị kê biên / ngăn chặn giao dịch, tranh chấp, nằm trong kế
  hoạch thu hồi, vừa sang tay, hay sổ đã bị thu hồi (một đất bán cho nhiều người, sổ giả) — ảnh vệ tinh và mọi app ngoài nhà nước đều
  không biết; chỉ Văn phòng đăng ký đất đai trả lời được, dữ liệu có sẵn trả trong ngày.
- Khối mới điền sẵn thông tin thửa từ sổ vừa đọc (số thửa, tờ bản đồ, địa chỉ, số phát hành, diện tích) + đúng 6 câu phải hỏi, hướng dẫn
  điền vào phiếu yêu cầu cung cấp thông tin, dữ liệu đất đai — **Mẫu số 14, Phụ lục II Nghị định 151/2025/NĐ-CP** (áp dụng từ 1/7/2025,
  thay Mẫu 13/ĐK cũ), nộp trực tiếp hoặc trên Cổng dịch vụ công quốc gia, quét QR sổ mẫu mới bằng VNeID. In riêng tờ phiếu.
  Ghi rõ: phiếu chuẩn bị, không phải mẫu đơn chính thức; chưa có trả lời bằng văn bản thì chưa đặt cọc.

### Ô tìm trang đầu nhận bảng toạ độ sổ đỏ
- Dán bảng toạ độ góc thửa (VN-2000) vào ô tìm → mở thẳng "Sổ ghi thửa này ở đâu?" đã điền sẵn (chuyển qua sessionStorage, không lên
  URL / máy chủ). Chỉ nhận khi ≥ nửa số dòng là cặp X–Y — tin rao nhiều con số giá không bị nhận nhầm.

## [1.63.0] — 2026-12-30

### "Sổ ghi thửa này ở đâu?" — đổi toạ độ góc thửa trên sổ đỏ (VN-2000) ra vị trí thật (`/so-do`)
- Từ tìm hiểu nhu cầu thật (báo chí, diễn đàn nhà đất, 30/12/2026): chiêu lừa hay gặp là "lô đất có diện tích bằng với lô đã cọc, nhưng
  vị trí lại không nằm ở chỗ đã xem"; người mua được dặn so "hình thể thửa trên giấy chứng nhận và thực tế"; ngân hàng gặp "hồ sơ thế
  chấp khác xa thực tế"; EUDR đòi toạ độ vườn chính xác. Toạ độ in trên sổ là hệ VN-2000 — người dân phải dùng app riêng để đổi.
- Dán / gõ bảng toạ độ góc thửa → vị trí thật (mở Google Maps, mở lịch sử nước radar của ĐÚNG thửa đó), hình thể + chiều dài từng cạnh,
  diện tích theo toạ độ so với số ghi trên sổ (lệch > 5% báo đỏ), **"bạn có đang đứng đúng mảnh trên sổ không"** (GPS: cách > 100 m
  → "mảnh đang xem KHÔNG phải mảnh trên sổ, đừng đặt cọc"), và so với vị trí thửa đang kiểm từ tin rao.
- Tính ngay trong trình duyệt (lib/vn2000.ts) — toạ độ không rời máy, dùng được khi máy chủ ngưng. Đường `POST /api/so-do/toa-do` cùng
  công thức cho đối tác tích hợp (services/vn2000.py).
- Chính xác: múi 3°, k0 = 0,9999, kinh tuyến trục 63 tỉnh cũ (Thông tư 973/2001/TT-TCĐC; vùng áp dụng EPSG 5897–5899, 9205–9218),
  7 tham số Quyết định 05/2007/QĐ-BTNMT (EPSG:6960). Đối chiếu PROJ/EPSG trên 51 điểm ở 17 kinh tuyến trục: lệch lớn nhất 0,0065 cm.
  Lưu ý đo được: bộ mặc định của pyproj là bộ tham số KHÁC (lệch 82 cm) — bài kiểm so với đúng bộ QĐ 05/2007.
- KHÔNG đoán kinh tuyến khi mơ hồ — đo được: toạ độ một thửa ở Hà Nội đổi theo kinh tuyến Sơn La vẫn rơi đúng vào Sơn La (lệch 104 km).
  Thứ tự: tỉnh người dùng chọn → tên tỉnh duy nhất trong chữ trên sổ → GPS đứng gần thửa (≤ 10 km; hai kinh tuyến kề nhau cách ~26 km)
  → còn lại thì hỏi người dùng.
- Giới hạn ghi trên trang: độ chính xác là của chính toạ độ trên sổ; ảnh vệ tinh lệch vài mét; sổ rất cũ hệ HN-72 không đổi được; đây là
  đối chiếu, không thay đo đạc hay xác minh của Văn phòng đăng ký đất đai.
- Sửa theo rà mã PR #161 (17 nhận xét): tên tỉnh đọc từ chữ trên sổ chỉ là GỢI Ý (có thể là địa chỉ chủ / tên sau sáp nhập), bấm mới
  dùng; kinh tuyến lấy từ GPS thì KHÔNG kết luận "đúng mảnh" (vòng tròn); kết luận tính theo khoảng cách tới CẠNH thửa và trừ SAI SỐ GPS
  ("chưa chắc" khi sai số lớn hơn khoảng cách); đo lại thì bỏ kết luận cũ; dòng có số mà không đọc thành cặp X–Y được báo, không âm
  thầm thành tam giác; diện tích kiểu Việt "1.200,5"; ghim tin rao so với CẠNH thửa; nói rõ vị trí chỉ rời máy khi bấm mở bản đồ và lịch
  sử nước đo trên ô ~100 m quanh tâm; hình thể giới hạn cả hai chiều, chiều dài cạnh là chữ thật; API kiểm từng cặp toạ độ (422).

## [1.62.2] — 2026-12-30

### Sửa — mọi khối báo cùng một tình trạng máy chủ
- Rà sau 1.62.0: còn 6 khối tự viết sẵn câu "máy chủ có thể đang thức dậy — thử lại sau ít phút" (Hôm nay, bảng điều khiển thửa, việc
  đồng 7 ngày, đi xem đất, phòng dữ liệu, trung tâm hệ thống) — lúc máy chủ bị đình chỉ, các câu đó vẫn bảo người dùng chờ. Nay cùng
  dùng `downNote()` (lib/retry.ts): bị đình chỉ → "đang tạm ngưng — chờ chưa giúp được; trang sẽ báo khi hoạt động lại", còn lại giữ
  lời cũ. Bài kiểm trong scripts/test-server-state.mjs.

## [1.62.1] — 2026-12-30

### Sửa — trợ lý EUDR trích nguồn bằng link chết
- Ba nguồn trong kho tài liệu của trợ lý EUDR (backend/data/eudr_corpus.json) trỏ tới bản web trên Render (`terratwin-web.onrender.com`)
  — bản đó đang bị đình chỉ (cùng 750 giờ miễn phí của tài khoản Render với API), người bấm link trích nguồn gặp trang lỗi. Nay trỏ
  tới giao diện thật trên Vercel (`terratwin-web.vercel.app`).
- Đo 30/12/2026: cả ba dịch vụ miễn phí trong tài khoản Render (terratwin-api, terratwin-web, một dự án khác) cùng trả 503
  `x-render-routing: suspend` — dùng chung 750 giờ/tháng. Bản web trên Render là thừa (giao diện chạy trên Vercel); việc tắt nó
  là việc của chủ dự án trên trang quản trị Render (xem DEPLOY.md).

## [1.62.0] — 2026-12-29

### Máy chủ dữ liệu bị ngưng: nói thật với người dùng và chỉ chỗ vẫn dùng được
- Kiểm như người dùng thật lúc API đang bị Render đình chỉ (27/12/2026, hết giờ miễn phí): trang thửa báo "Đang đánh thức máy chủ…
  30–60 giây" rồi "Không kết nối được máy chủ — thử lại sau ít giây" — trong khi máy chủ ngưng NHIỀU NGÀY; mỗi lần bấm lại chờ ~75 giây.
- Render trả 503 kèm `x-render-routing: suspend` (trang "Service Suspended") nhưng trình duyệt không đọc được (không có CORS) → thêm
  `GET /c/may-chu` chạy ở máy chủ web, phân loại ĐANG THỨC / ĐANG NGỦ / BỊ ĐÌNH CHỈ (lib/serverState.ts).
- Bị đình chỉ: khối thông báo nói rõ "không phải đang khởi động — chờ hay tải lại chưa giúp được", liệt kê những gì VẪN dùng được ngay
  (đọc sổ đỏ trên điện thoại `/so-do`, kiểm hồ sơ ký số `/kiem`, số liệu thửa đã xem trên máy này); mọi yêu cầu báo
  ngay thay vì bắt chờ 75 giây; trang tự kiểm lại 5 phút một lần và báo "đã hoạt động lại — tải lại" khi thông.
- Bài kiểm (scripts/test-server-state.mjs): đúng phản hồi Render đo 29/12, 503 JSON của chính máy chủ không bị nhầm, bị đình chỉ
  thì một lần gọi, không chờ.
- Sửa theo rà mã PR #158: kiểm cờ đình chỉ TRƯỚC mỗi lần gọi (kể cả yêu cầu đang chờ giữa lịch); còn chậm thì dò lại 20 s một lần;
  máy chủ đang khởi động lại thì bỏ cờ để lịch đánh thức chạy; bỏ `/mau` khỏi danh sách (các mẫu vẫn cần máy chủ); trên điện thoại
  khối nằm trên thanh tab; có nút thu gọn thành một dòng; lỗi gọi máy chủ không còn hiện thành "lịch sử nước đang tắt".

### Bản đồ rừng của EU (JRC) sập không còn kéo sàng lọc EUDR quá 3–4 phút
- Gốc rễ thật của E2E #397 và #403 trượt 2 bước EUDR (v1.61.1 chưa đủ): đo trên máy với bộ nhớ đệm trống — cả lượt sàng lọc 23,5 s,
  nhưng hai bản đồ của JRC (rừng 2020 của EU, rừng ẩm TMF) HỎNG vì máy chủ JRC đang tạm ngưng (mọi đường dẫn chuyển sang trang
  "temporary-unavailability"); mỗi lượt vẫn gọi, thử lại, chờ tới 45–60 s.
- Sửa: `services/jrc_wms.py` — CẦU DAO chung: bị chuyển hướng khỏi máy chủ WMS thì nhận ra ngay, không thử lại; hỏng thì 10 phút
  không gọi nữa (trả "chưa đọc được" tức thì); lỗi XML của WMS không mở cầu dao; thời gian chờ 25 s. Kết quả đã lưu lúc JRC sập
  được ĐỌC BỔ SUNG đúng phần thiếu khi JRC sống lại (mỗi giờ tối đa một lần), không đo lại 14 nguồn. Bài kiểm: tests/test_cau_dao_jrc.py.

## [1.61.1] — 2026-12-29

### Sửa — một người mở thửa mới không còn làm nghẽn sàng lọc EUDR của mọi người khác
- Gốc rễ (E2E #397 trên main trượt 2 bước EUDR, quá 180–240 s; cùng commit đã đạt trên nhánh): mọi lượt gọi Planetary Computer dùng
  chung trần 16. Đọc lịch sử nước radar của một thửa mới (~340 cảnh, vài phút) giữ 14/16 lượt; sàng lọc EUDR cần ~16 lượt ngắn, mỗi
  lượt chỉ chờ tối đa 30 s rồi bỏ → kết quả chậm hoặc "chưa đủ dữ liệu". Trên production cũng vậy: ai đó mở thửa mới là EUDR, canh
  đất, ảnh 10 m của người khác chậm theo.
- Sửa: radar hàng loạt đi LÀN RIÊNG tối đa 10 lượt, ảnh quang học làn riêng 4 lượt (cùng trong trần 16) → luôn còn ≥ 2 lượt CHẮC
  CHẮN cho lượt gọi trực tiếp (EUDR, tìm ảnh, WorldCover); việc hàng loạt và lượt lồng bên trong nó chờ tới 180 s thay vì bỏ cảnh sau
  30 s. Số luồng đọc radar = 10: thửa mới ~4 phút thay vì ~3 — đổi lấy việc không chặn ai.
- Hàng đợi việc nền chạy 2 việc song song (TERRATWIN_JOB_RUNNERS): sàng lọc EUDR theo lô, thẩm định hàng loạt không còn xếp hàng sau
  một lần đọc radar dài. Giành việc trên SQLite nay nguyên tử (khoá + UPDATE có điều kiện); PostgreSQL vẫn SKIP LOCKED.
- Bài kiểm: lấp đầy làn hàng loạt → lượt gọi ngắn vào ngay; lượt lồng trong làn chờ 180 s; 4 luồng giành 40 việc — mỗi việc đúng
  một lần. Sửa theo rà mã PR #157 (3 điểm).

## [1.61.0] — 2026-12-29

### Đợt H của danh sách "terratwin full upgrade" — 3 mục thành tính năng thật (bản đồ công nghệ 210 đang dùng / 150 chưa dùng)
Đối chiếu lại tệp gốc (262 dòng, 413 mục — khớp đủ với `/cong-nghe`). Chỉ chuyển "đang dùng" khi có mã chạy thật + bài kiểm;
150 mục còn lại giữ lý do và điều kiện (cần quy mô lớn, cần dữ liệu thật, đã có cách tương đương, hoặc không bao giờ dùng).

- **"Các tin có chép nhau không?"** (`/so-sanh-tin`, mục *Suffix Array*): bấm So sánh là thấy từng cặp tin trùng NGUYÊN VĂN bao
  nhiêu % và **con số nào bị đổi trong đoạn chép** (vd diện tích 120 → 95, giá 1,2 → 950) — chiêu cò đất đăng một bài cho nhiều
  mảnh. Mảng hậu tố tổng quát (nhân đôi tiền tố) + LCP Kasai trên chuỗi từ, mọi con số coi như nhau để bắt kiểu "chỉ đổi giá";
  số điện thoại / CCCD đổi chỉ báo "khác", không in ra. Không cần vị trí, không gọi nguồn ngoài, không lưu chữ.
  `POST /api/listing/copy-check`; bài kiểm khớp vét cạn mảng hậu tố + LCP.
- **"Dễ ngập theo độ cao — và chắc đến đâu"** (trang thửa, thẻ Nước; mục *Hessian*, *Jacobian*): mô hình v3 đã qua cổng (AUC 0,82)
  nay có khối riêng với thang xếp hạng và **dải 95 %** do số điểm mẫu có hạn. Không huấn luyện lại — tại đúng trọng số đã chốt
  (dựng lại tập 872 điểm cho đúng y trọng số), Hessian của hàm mục tiêu → hiệp phương sai Laplace; Jacobian của điểm số → phương
  sai từng thửa. Đối chiếu bootstrap 300 lần: tỉ số độ lệch chuẩn 0,87–1,02 (cần 1 ± 0,25) → ĐẠT, nên mới hiện. Thẻ mô hình thêm
  dòng đo. `GET /api/flood-susceptibility`. Giới hạn ghi trên khối: dải chỉ phản ánh số điểm mẫu, không tính đê, kênh, san lấp.

## [1.60.0] — 2026-12-28

### Đo thật: "canh đất" bắt được bao nhiêu vụ RUỘNG BỊ SAN LẤP / XÂY? — TRƯỢT, và giao diện nói thẳng (cổng đăng ký trước 30553a0)
- Câu hỏi người có đất ở xa quan tâm nhất. Nhãn độc lập: bản đồ lớp phủ đất TỪNG NĂM 2017–2023 của Impact Observatory / Esri (10 m,
  hãng khác với AlphaEarth). 64 ô 70 m ở 8 vùng ven đô (Đông Anh, Văn Giang, Bình Dương, Nhơn Trạch, Thuỷ Nguyên, Điện Bàn, Việt Yên,
  Bình Xuyên): là ruộng từ 2017, thành đất xây dựng từ năm Y (2019–2022) tới 2023.
- Kết quả (một lần, đúng giao thức): ở ngưỡng ruộng P97 **chỉ bắt 14/64 = 22 %** (cần ≥ 60 %) → TRƯỢT; ở P90 bắt 24/64 = 38 % — gần
  mức ngẫu nhiên. Trong 12 ca mà ESA WorldCover (nguồn thứ ba, chỉ kiểm được một phía — 2020/2021 nằm sau hoặc trước lúc xây)
  không mâu thuẫn với nhãn: 4/12 ở P97. Mức đổi khác tuyệt đối cũng không
  tách được (trung vị ca xây 0,097, ruộng ổn định P95 0,105) → không mở cổng thứ hai.
- Giao diện (đúng hành động ghi trước khi chấm): thửa ruộng thấy thêm vòng đỏ "bắt được ruộng bị san lấp / xây mới 14/64" và lời
  khuyên cụ thể — đừng chỉ chờ cảnh báo, nên có người xem đất mỗi mùa hoặc gửi ảnh hiện trường. Thẻ mô hình thêm 2 dòng đo + nhãn
  trạng thái "ruộng bị san lấp / xây: chỉ bắt 14/64".
- GHSL (JRC) đã được phép tải nhưng máy chủ của JRC đang tạm ngưng (28/12/2026) và chỉ có mốc 5 năm — không dùng được làm nhãn năm.
- Giới hạn: nhãn Impact Observatory là bản đồ do mô hình làm (WorldCover chỉ không mâu thuẫn ở 12/64) — con số là ước lượng, không
  phải nhãn người. Số đo là TÍN HIỆU theo năm vượt ngưỡng trong cửa sổ rộng Y−1…Y+1; đường gửi cảnh báo thật chỉ xét năm mới nhất và
  cần thửa thuần ruộng → chỉ bắt được BẰNG HOẶC ÍT HƠN 14/64 — đây là mức trần.

## [1.59.0] — 2026-12-28

### Canh đất cho RUỘNG — ngưỡng riêng ĐÃ ĐO, nay tự gửi cảnh báo (cổng đăng ký trước 828d753)
- v1.58.0 đo được ruộng ổn định báo nhầm 15 % ở ngưỡng chung P90 (luân canh, đổi cây trồng) nên thửa ruộng — nhóm người dùng đông
  nhất — không được tự báo. Nay: chọn ngưỡng riêng trên 60 ô ruộng đã chấm (P95 8,3 % · **P97 3,3 %** · P99 1,7 % → chọn P97), rồi kiểm
  một lần trên **60 ô ruộng MỚI ở 7 vùng khác** (Long An, Hậu Giang, Sóc Trăng, Hải Dương, Bắc Ninh, Thanh Hoá, Quảng Ngãi): **báo nhầm
  2/60 = 3,3 %** → ĐẠT. Thửa ruộng tự gửi cảnh báo khi năm mới nhất vượt P97; rừng / khu dân cư giữ P90. Chỉ áp cho ô thửa THUẦN
  một loại đất (≥ 90 %, đúng quần thể đã đo) — đất pha vẫn hiện, không tự gửi. Cổng chỉ đạt khi đọc được mọi ca test.
- Giới hạn ghi thẳng: độ nhạy trên ruộng chưa đo (chưa có nhãn độc lập cho ruộng bị san lấp / xây) — ngưỡng cao nghĩa là chỉ báo thay
  đổi rất lớn. Giao diện Canh đất: thửa ruộng thấy vòng "báo nhầm ở ngưỡng riêng P97 (2/60) — tự báo"; đổi khác chưa vượt ngưỡng thì
  ghi rõ "chưa vượt ngưỡng riêng cho ruộng". Thẻ mô hình thêm dòng đo.

### Lịch sử nước radar nhanh hơn với thửa mới
- Đo 28/12/2026: mỗi lượt thống kê radar Sentinel-1 trên Planetary Computer nay ~6–7 s; đọc lạnh 341 cảnh của một thửa mất ~344 s.
  Nâng số luồng đọc 12 → 14 (chừa 2 lượt trong trần chung 16 cho tìm ảnh, WorldCover, ảnh 10 m).
- E2E: máy chủ thử bắt đầu đọc radar thửa mẫu ngay khi khởi động (như production hâm nóng thửa mẫu theo lịch) — bước "lịch sử nước"
  trượt từ #380 vì đọc lạnh vượt 180 s chờ, kể cả trên main.

## [1.58.0] — 2026-12-28

### Sửa lỗi nặng: MỌI chuỗi chỉ số Sentinel-2 im lặng trả rỗng
- Planetary Computer giới hạn tham số `expression` 384 ký tự (trả 400). `mpc.masked_stats` gửi 5 biểu thức một lượt (851 ký tự
  với ảnh từ 2022) → NDVI / NDBI… của hồ sơ thiệt hại, lớp 60 ngày "canh đất" và các mô-đun cây trồng đều ra "mây che / không có
  dữ liệu". Cổng mới dưới đây lộ ra (lượt đầu 0/160 điểm đọc được). Sửa: mặt nạ mây viết gọn (cùng tập lớp SCL), `pack_expressions`
  chia lượt gọi ≤ 384 ký tự rồi ghép; bài kiểm `tests/test_mpc_bieu_thuc.py` khoá giới hạn cho mọi chỉ số.

### Hồ sơ thiệt hại — khối cây trồng ĐÃ ĐO (cổng đăng ký trước 42055e7, nhãn UNOSAT)
- Gọi đúng hàm production trên 160 điểm UNOSAT đã chốt (10 đợt 2020–2025, ngập vs không ngập cùng vùng, cùng mùa): điểm ngập sụt
  NDVI trung vị **41 %**, điểm không ngập **5 %**; **AUC 0,77** (95 %: 0,63–0,89) → ĐẠT. Đọc được 86/160 (mây che sau bão).
- `/thiet-hai`: số to cho radar (ảnh, % thửa thấy nước, ha ngập) và mưa (tổng, ngày lớn nhất); **hai thanh NDVI trước – sau**; **thước
  đặt mức sụt của thửa giữa hai mốc đo được** (không ngập 5 % · ngập 41 %). Kết quả đo đi kèm trong tệp ký số. Thẻ mô hình mới.

### "Canh đất" trên ruộng và khu dân cư ĐÃ ĐO (cổng đăng ký trước 7dc9693, nhãn ESA WorldCover 2020+2021)
- 95 ô ổn định (60 ruộng ở 6 vùng đồng bằng, 35 khu dân cư ở 6 thành phố), năm 2021, ngưỡng P90 giữ nguyên: **khu dân cư báo nhầm
  0/35 → ĐẠT**; **ruộng báo nhầm 9/60 = 15 % → TRƯỢT** (đổi cây trồng, luân canh).
- Theo kết quả: chỉ TỰ GỬI cảnh báo theo năm cho thửa có loại đất chính (WorldCover ô 70 m) là cây / rừng hoặc khu dân cư; ruộng và
  loại chưa đo vẫn hiện, ghi rõ lý do, không gửi. Giao diện Canh đất thêm vòng "báo nhầm trên ruộng 15 %" cho thửa ruộng.

### Trang thửa — "Làm gì với thửa này"
- Lưới 8 việc thay hàng nút nhỏ: kiểm tin rao, chụp sổ đỏ, soạn phụ lục đặt cọc, đi xem đất, hồ sơ thiệt hại, rủi ro 7 ngày, so sánh,
  chia sẻ — mỗi ô vào thẳng luồng với toạ độ của thửa.
- Sửa: `/?lat=&lon=` (nút "Rủi ro 7 ngày tới") từng mở trang đầu trống — nay mở đúng thửa.

## [1.57.0] — 2026-12-27

### Phụ lục điều kiện đặt cọc (`/dat-coc`) — điểm vênh thành điều khoản lấy lại tiền
- Mỗi điểm TerraTwin tìm thấy thành MỘT điều khoản hoàn cọc / phạt cọc (Điều 328 Bộ luật Dân sự 2015, phần "thỏa thuận khác"):
  sổ còn thế chấp chưa xoá → xoá trước ngày công chứng, quá hạn thì trả cọc + phạt cọc; đất ở ít hơn lời rao → ghi rõ diện tích đất
  ở theo sổ, ít hơn thì hoàn cọc; sử dụng chung → đủ chữ ký mọi người có tên; người nhận cọc phải là người đứng tên (có tên đọc từ
  sổ); thời hạn sắp hết / đã qua; đo đạc thực địa lệch > 5 %; quy hoạch (từ phiếu kiểm tin rao); lời rao về giấy tờ ("sổ chung", vi
  bằng). Hai điều luôn có: xuất trình giấy tờ gốc, tra cứu tại Văn phòng đăng ký đất đai.
- Giao diện "phòng soạn văn bản": bảng điều khiển (số điều khoản, số điểm nặng, điền hai bên / tiền cọc / ngày hẹn công chứng, công tắc
  từng điều) + tờ A4 xem trực tiếp; **In / lưu PDF** (chỉ in tờ phụ lục), **tải Word**, **chép**. Ghi rõ: bản tham khảo, nhờ công
  chứng viên / luật sư xem lại. Chạy trên máy, không gửi máy chủ.
- Lối vào: nút "Soạn phụ lục đặt cọc từ N điểm này" ở `/so-do` (thay khối chữ "việc chỉ bạn làm được") và dưới phiếu kiểm tin rao.

### Gọt chữ, thay bằng số và hình
- `/di-xem`: tiện ích quanh đất thành **thanh khoảng cách** (màu theo gần / vừa / xa); nước & địa hình thành **số đợt ngập radar ghi
  to** + **thước "thấp hơn bao nhiêu % vùng quanh"**; bỏ câu nắng chiều, ghi chú nguồn, câu khuyên hỏi hàng xóm (nguồn vào chú thích).
- Bản tin sáng: mỗi thửa một hàng có **biểu tượng theo loại việc** (nguy hiểm, mưa lớn, đừng phun, tưới, bón…) và **thanh điểm ưu
  tiên 0–100** đúng điểm máy chủ tính.
- Phiếu kiểm đất: chú thích thanh giá và ghi chú dài vào chú thích "Nguồn & giới hạn".

## [1.56.0] — 2026-12-27

### "Canh đất từ xa" ĐÃ ĐO độ chính xác — cổng đăng ký trước, nhãn độc lập
- **Bộ ca** (`ops/land_change_cases.py`, `data/eval/land_change_cases.json`): 150 ca ở 12 vùng, nhãn Hansen/UMD Global Forest Change
  v1.12 (không do TerraTwin gán) — 69 khối 3×3 điểm ảnh cùng mất tán cây một năm 2018–2024, 81 khối rừng ổn định 2001–2024. Giao
  thức (ngưỡng ứng viên P90/95/97/99, chọn trên dev, điều kiện đạt trên test) commit ed6f246 TRƯỚC khi chấm.
- **Kết quả** (`ops/land_change_gate.py`): chọn P90 trên dev; trên test **bắt 72 % vụ mất cây thật (23/32)**, **báo nhầm 4,6 % mỗi
  năm–thửa (13/280)** → ĐẠT (ngưỡng ≥ 60 % và ≤ 5 %; biên báo nhầm mỏng).
- **Sản phẩm theo kết quả đo:** chỉ lớp theo năm (đã đạt) được TỰ GỬI cảnh báo; lớp 60 ngày gần đây Sentinel-2 và loại "xây dựng /
  san lấp" chưa có nhãn độc lập → vẫn hiện trên trang với nhãn "chưa đo · không tự báo", không gửi cảnh báo.
- Giao diện Canh đất: **hai vòng số đo** (bắt được 72 %, báo nhầm 4,6 %) thay đoạn giải thích phương pháp; thẻ mô hình mới ở
  `/mo-hinh`. Giới hạn ghi thẳng: âm tính chỉ là rừng ổn định, chưa đo trên ruộng / khu dân cư.

## [1.55.0] — 2026-12-27

### Xem mẫu từng luồng (`/mau`) + sổ mẫu minh hoạ
- **`/mau`**: 7 thẻ luồng — Mua đất (kiểm tin rao), Chụp sổ đỏ, Đi xem đất, Canh đất từ xa, Làm nông, Sau lũ (hồ sơ thiệt hại), So sánh
  hai thửa. Bấm là mở THẲNG luồng đó trên một ruộng có thật (xã Tuệ Tĩnh, Hải Phòng — UNOSAT ghi ngập 10/9/2024, bão Yagi), không
  phải tự tìm thửa. Mỗi thẻ nói người dùng sẽ thấy gì. Số đo là số đo thật của thửa; tin rao mẫu và sổ mẫu ghi rõ là minh hoạ.
- Trang đầu nhận `/?y=<ý định>&mau=1` (Mua đất kèm tin mẫu điền sẵn); dòng gợi ý dưới bộ chọn ý định có lối "Chưa có thửa? Xem mẫu
  từng luồng →".
- **"Thử với sổ mẫu"** ở `/so-do` (và `/so-do?mau=1` tự chạy): sổ minh hoạ vẽ trên máy (`lib/sampleSoDo.ts`) — không phải mẫu giấy
  chứng nhận của nhà nước, địa chỉ / tên đều bịa, có dấu nước đỏ "MẪU MINH HOẠ — KHÔNG PHẢI GIẤY TỜ THẬT" chéo qua chữ. Bộ lọc kênh đỏ
  xoá dấu nước và con dấu trước khi đọc; số liệu khớp tin mẫu "250m2 thổ cư 100%" nên người thử thấy ngay bộ đọc bắt được sổ chỉ có
  80 m² đất ở → DỪNG.
- `/mau`, `/so-do` vào sitemap.

## [1.54.0] — 2026-12-27

### Chụp sổ đỏ — đọc ngay trên máy, đối chiếu với tin rao (`/so-do`)
- **Đọc chữ trong trình duyệt** (`lib/ocr.ts`): Tesseract.js 7 (WebAssembly, LSTM tiếng Việt `tessdata_fast` 531 KB, Apache-2.0),
  tự host ở `public/ocr/` (CSP không cho CDN). Ảnh và chữ KHÔNG rời máy. Tiền xử lý: xoay theo EXIF, đưa cạnh dài về ~2000 px,
  **lọc kênh đỏ** (nền hồng và con dấu đỏ biến mất, mực đen/xanh giữ lại), **nhị phân Sauvola bằng ảnh tích phân** (chịu bóng tay
  và sáng không đều). Bộ máy ~4 MB chỉ tải ở lần bấm đầu, service worker giữ lại → lần sau đọc được khi mất sóng.
- **Tách trường từ chữ OCR lỗi** (`lib/soDo.ts`): gấp chữ bỏ dấu giữ nguyên chỉ số, tìm nhãn gần đúng bằng **quy hoạch động Sellers**
  (chịu ⌊độ dài/5⌋ lỗi — "thira dat so" vẫn là "thửa đất số"), sửa số (o→0, l→1, "rn2"→m²), số kiểu Việt "1.250,5". Đọc được cả
  mẫu cũ (mục đích sử dụng) lẫn mẫu theo Luật Đất đai 2024 (loại đất, ký hiệu trong ngoặc). Lấy địa chỉ THỬA, không lấy địa chỉ
  thường trú của chủ. Trường nào không thấy để trống — không đoán.
- **Đối chiếu cho người mua:** bao nhiêu m² là ĐẤT Ở THẬT (sổ ghi "đất ở 100 m², cây lâu năm 250 m²" mà tin rao "350 m² full thổ cư"
  → DỪNG), đất nông nghiệp / lúa / rừng phòng hộ, thời hạn đã qua hoặc sắp hết, sử dụng chung (cần đủ chữ ký), diện tích sổ ↔ tin
  rao ↔ ranh vẽ trên bản đồ, **thế chấp chưa thấy dòng xoá**, sổ đã sang tên, người bán ↔ người đứng tên. Ba mức: Dừng / Cần hỏi
  thêm / Chữ trên sổ khớp — kèm 3 việc chỉ người mua làm được (văn phòng đăng ký đất đai, sổ gốc, không đăng ảnh sổ).
- Giao diện 3 bước: chụp tới 4 trang (ảnh nhỏ là thứ máy thấy sau khi lọc, nút xoay 90°, độ tin cậy từng trang) → kiểm từng ô
  (mỗi ô ghi "đọc từ ảnh" / "gần đúng — kiểm lại" / "không thấy — điền tay" / "bạn sửa", sửa là kết luận tính lại ngay) → kết luận.
- **Lối vào:** thẻ "Có ảnh sổ đỏ? Chụp sổ — đối chiếu với tin này" dưới phiếu kiểm tin rao (mang theo diện tích tin và cờ "thổ cư");
  dòng gợi ý của ý định "Mua đất" ở trang đầu.
- **EUDR:** form sổ đỏ có thêm nút "Đọc trên máy (không cần AI)" — trước đây chỉ đọc được khi máy chủ có khoá AI đọc ảnh.
- Bài kiểm `scripts/test-sodo.mjs` (chữ OCR giả lập: mẫu cũ sạch, mẫu cũ lỗi OCR, mẫu 2024, trang thế chấp, ảnh không phải sổ).
  **Chưa đo độ chính xác trên ảnh sổ thật** — vì vậy mỗi ô đều ghi nguồn và người dùng phải kiểm lại trước khi tin kết luận.

## [1.53.0] — 2026-12-27

### "Bạn cần gì hôm nay?" — một cửa vào cho mọi luồng
- **5 thẻ ý định thay 3 nút tab nhỏ** ở ô tìm trang đầu (`components/IntentPicker.tsx`): Mua đất · Đi xem đất · Canh đất từ xa ·
  Làm nông · Sau lũ. Mỗi thẻ nói người dùng NHẬN được gì (không nói tên tính năng); thẻ đang chọn sáng theo màu của luồng, có dấu chọn.
- **Chọn thửa một lần là vào đúng luồng:** Mua đất → tab kiểm tin rao (phiếu kiểm đất); Canh đất → tab canh đất; Làm nông → kế
  hoạch thửa; Đi xem đất → `/di-xem`; Sau lũ → `/thiet-hai`. Câu gợi ý dưới thẻ đổi theo ý định. Áp cả khi mở thửa từ "Thửa của bạn".
- **Phím tắt ứng dụng đã cài** (nhấn giữ biểu tượng TerraTwin trên điện thoại): Kiểm đất · Đi xem đất · Canh đất · Sau lũ · Kiểm hồ
  sơ — mở trang đầu với ý định chọn sẵn (`/?y=visit|watch|flood`).
- Điện thoại: lưới 2 cột, ẩn dòng phụ cho gọn; tôn trọng "giảm chuyển động".

## [1.52.0] — 2026-12-27

### Giao diện cho 5 luồng mới (chủ dự án: "phải hiện đại, chuyên nghiệp, đừng như AI làm")
- Ảnh chụp trang thật cho thấy `/di-xem`, `/thiet-hai` dồn sát mép trái, chờ chỉ là chữ "Đang tính…", đầu trang một dòng.
- **Khung trang `.pd-page` căn giữa** (sửa luôn `/tai-cho`, `/thuc-dia` cùng lỗi).
- **`FeatureHero`** — đầu trang tính năng: ô biểu tượng phát sáng theo màu luồng, nhãn, tiêu đề lớn, câu nói tính năng giải quyết
  gì, 3 bước đánh số nối bằng đường (xếp dọc trên điện thoại); quả cầu sáng trôi chậm phía sau.
- **`Skeleton`** — khung chờ có ánh sáng chạy thay cho chữ "Đang…" ở hướng nắng, tiện ích, nước & địa hình, danh sách đợt nước,
  canh đất từ xa.
- Thẻ thông tin `.dx-card` đậm hơn: viền màu mảnh ở đầu, biểu tượng trong ô màu.
- Tôn trọng "giảm chuyển động"; chế độ sáng / tối theo token v8.

## [1.51.0] — 2026-12-27

### Luồng 5 — Bản tin sáng theo từng thửa (lý do mở TerraTwin mỗi ngày)
- **Việc cần làm hôm nay, không chỉ đếm:** bản cũ chỉ báo "Đang canh 3 thửa, 2 cảnh báo". Bản mới (`services/brief_plan.py`) cho
  mỗi thửa đang bật chuông (tối đa 5) gom: cảnh báo còn hiệu lực, mưa 48 giờ tới (≥ 50 mm là mưa lớn — khơi rãnh, kê cao đồ đạc),
  việc đồng hôm nay (đừng phun / phun được, cần tưới, bón được). Mỗi mục một điểm ưu tiên CÔNG KHAI (nguy hiểm 100 > cảnh báo 70 >
  mưa lớn 60 > đừng phun 30 > tưới 25 > phun 10 > bón 8); mỗi thửa giữ 2 mục cao nhất, thửa gấp lên trước. Nhật ký thửa 24 giờ qua
  ("Từ hôm qua: …") vẫn nêu trước.
- **Gửi cả email** (máy chủ thật đã gửi được) cùng thông báo đẩy — bản đầy đủ mọi thửa; chỉ khi email đã xác thực và đồng ý nhận
  cảnh báo. Nút bật bản tin hiện khi có thông báo đẩy HOẶC kênh email.
- **Thẻ "Bản tin sáng hôm nay"** ở mục Thửa của bạn — chấm màu theo mức, nút **đọc to** bằng giọng tiếng Việt của máy.
- `/api/brief/today`, `tests/test_ban_tin_theo_thua.py`; bộ kiểm không gọi dự báo thời tiết thật (kết quả không phụ thuộc trời hôm
  chạy).
- Sửa theo rà mã PR #146: chấm MỌI thửa (tới 20) rồi mới cắt 5 — thửa nguy hiểm thứ 6 không rơi mất; không lấy được dự báo → "chưa
  rõ việc đồng" (không còn ghi "không có gì bất thường"), mưa thiếu số ≠ 0 mm; email CHỈ gửi tới đúng email tài khoản đã xác thực
  (kênh email tạo không cần xác minh địa chỉ), bản email đủ mọi thửa / mục, lỗi soạn / gửi được ghi nhật ký, link về trang chủ;
  nút bật bản tin chỉ hiện khi có đường gửi thật (thông báo đẩy, hoặc kênh email đúng địa chỉ tài khoản); mức của từng thửa đọc
  được bằng chữ (không chỉ màu), cả trong giọng đọc; thẻ tải lại khi thêm / xoá thửa.

## [1.50.0] — 2026-12-27

### Luồng 4 — Bằng chứng thiệt hại thiên tai (nông dân / chủ đất sau lũ, ngập)
- **Trang `/thiet-hai`** (lối vào ở khối lịch sử nước khi radar đã ghi đợt nào): chọn một đợt nước, nhập diện tích thửa (không bắt
  buộc) → hồ sơ gom SỐ ĐO độc lập cho đúng đợt đó (`services/damage_report.py`):
  · **Radar Sentinel-1** — ngày bắt đầu / kết thúc, số cảnh chụp thấy nước, % khung đo ~100 m bị phủ lúc nặng nhất; × diện tích →
    diện tích ước bị ngập.
  · **Mưa ERA5** — tổng và ngày mưa lớn nhất từ 7 ngày trước đợt tới hết đợt (đợt quá mới thì nói rõ ERA5 trễ ~5 ngày).
  · **Cây trồng** — NDVI Sentinel-2 30 ngày trước đợt so với 15–45 ngày sau khi nước rút → % sụt; ghi rõ sụt có thể do thu hoạch.
  · **Báo chí** — bài trong sổ lũ công khai nêu đúng huyện / tỉnh trong cửa sổ của đợt.
- **Ký Ed25519** (khoá TerraTwin, như Hồ sơ đất số): tải JSON đã ký, in; ô **kiểm chữ ký** công khai cho UBND xã / công ty bảo hiểm
  — sửa bất kỳ con số nào là chữ ký hỏng. Ghi rõ giới hạn: tài liệu KÈM THEO, không thay biên bản của xã hay giám định bảo hiểm.
- Lập hồ sơ cần đăng nhập + một lượt hạn mức sàng lọc. `/api/damage-report`, `/api/damage-report/verify`,
  `/api/damage-report/events`, `tests/test_ho_so_thiet_hai.py`.
- Sửa theo rà mã PR #145: chuẩn hoá số trước khi ký / kiểm (JSON tải về ghi 2.0 thành 2 — trước đây hồ sơ KHÔNG sửa vẫn báo chữ
  ký sai); kiểm cả mã băm sha256 ghi trong hồ sơ; dữ liệu sai dạng → "không hợp lệ" thay vì lỗi máy chủ; % khung đo là NẤC ngưỡng
  (10 / 25 / 50%) → ghi "ít nhất", diện tích ngập là cận dưới; bài báo đúng tên trường (đầu báo, ngày, tóm tắt); chú thích radar mù
  lấy từ bản đã annotate; cửa sổ ảnh "sau đợt" không lùi về trước ngày +15, dò ≤ 8 cảnh; NDVI trước đợt quá thấp thì nói thẳng
  không tính %; chỉ trừ hạn mức khi thật sự có đợt để lập; lỗi tải danh sách đợt không hiện thành "không có đợt"; bản in có toạ độ
  thửa và ngày đợt.

## [1.49.0] — 2026-12-27

### Luồng 3 — Canh đất từ xa (đất ở quê / ở xa, sợ lấn chiếm, xây trái phép, san lấp)
- **Đổi khác theo năm — AlphaEarth 2017–2025** (`services/land_change.py`): mỗi năm đọc lưới vectơ 64 chiều / 10 m quanh thửa
  (±600 m); mức đổi khác của từng điểm ảnh = 1 − cos(vectơ năm trước, năm này); mức của THỬA (trung vị ô ~70 × 70 m) so với PHÂN
  BỐ của mọi điểm ảnh xung quanh trong cùng năm → phân vị. "Bất thường" = ≥ P90 của chính vùng quanh thửa (không phải hằng số
  đặt tay) — cả vùng cùng đổi (mùa vụ, khác cảm biến giữa các năm) thì thửa không bị báo.
- **Gần đây — Sentinel-2** (đã lọc mây): NDVI và NDBI 60 ngày gần nhất so CÙNG KỲ năm trước (khử mùa vụ) → "có thể xây dựng /
  san lấp", "mất cây xanh", "cây xanh tăng" hoặc "không đổi rõ"; thiếu ảnh không mây thì nói thẳng.
- **Báo tự động:** thửa đã lưu + bật chuông cảnh báo được lượt rà soát định kỳ kiểm lại ≤ 1 lần / 30 ngày (tối đa 2 thửa mỗi
  lượt — máy chủ miễn phí); đổi khác bất thường → cảnh báo `land_change` qua các kênh đã bật.
- **Giao diện:** khối "Canh đất từ xa" ở tab Đất & địa hình — cột mỗi năm (% đất quanh mà thửa đổi khác hơn) với vạch P90, dòng
  60 ngày gần nhất kèm ΔNDVI/ΔNDBI, cách tính + ghi công AlphaEarth. Chỉ chạy khi mở tab (không tải nặng mỗi lần mở thửa);
  thửa chưa có trong bộ đệm tháng tính một lượt hạn mức sàng lọc.
- `/api/land-change`, `tests/test_canh_dat_tu_xa.py` (bắt đúng năm thửa đổi; cả vùng cùng đổi thì không báo; lượt quét chỉ báo
  một lần mỗi 30 ngày).
- Sửa theo rà mã PR #144: chỉ BÁO khi có điều mới (xây dựng / mất cây trong 60 ngày gần nhất, hoặc năm ảnh mới nhất bất thường);
  đổi khác ở năm cũ là lịch sử, không báo lại; tiêu đề nói đúng lý do báo (kèm tháng / năm) và chống báo lặp theo tiêu đề; thửa
  tắt chuông vẫn được kiểm và lưu cảnh báo trong app (tắt tiếng); thiếu ảnh thì lượt sau thử lại (không khoá 30 ngày); cảnh báo
  canh đất có trong "còn hiệu lực"; bản tiếng Anh cho khuyến nghị; Sentinel-2 dò ≤ 8 cảnh mỗi chuỗi và chỉ đọc NDBI khi NDVI đã
  đổi (trước: tới 96 lượt gọi ảnh); vạch P90 đúng chỗ; chữ thay thế cho trình đọc màn hình.

## [1.48.0] — 2026-12-27

### Luồng 2 — Đi xem đất (người mua đứng tại mảnh đất)
- **Trang `/di-xem`** (nút "Đi xem đất" trên trang thửa): GPS liên tục → khoảng cách lớn + mũi tên tới đúng mảnh đất, xoay theo la
  bàn điện thoại (Android `deviceorientationabsolute`, iOS `webkitCompassHeading`); trạng thái "đang đứng tại mảnh đất / sắp tới /
  còn cách / GPS chưa chắc" có trừ sai số GPS (không kết luận "đã tới" khi GPS ±80 m). Khoảng cách haversine, phương vị ban đầu
  tính trên máy (`lib/sphere.ts`), không cần mạng.
- **Hướng nắng** — thuật toán vị trí mặt trời NOAA (`services/site_visit.py`, khớp giờ mọc/lặn công bố của Hà Nội trong 2 phút):
  vòng SVG với cung mọc→lặn hôm nay, hạ chí, đông chí và tia nắng 15 giờ; câu "mặt nhà nhìn về phía … sẽ nóng nhất".
- **Quanh mảnh đất** — trường học, chợ/siêu thị, y tế, đường lớn gần nhất (OpenStreetMap, MỘT truy vấn Overpass gộp), kèm giới hạn
  "OSM nông thôn thưa".
- **Nước & địa hình** — lịch sử nước radar CHỈ từ bộ đệm (không khởi chạy việc đọc 1–2 phút) + độ cao so với đất quanh.
- **Nhật ký xem đất** — ảnh + ghi chú gắn giờ, toạ độ và khoảng cách tới mảnh đất lúc chụp, lưu TRONG MÁY (IndexedDB, chạy khi
  mất sóng, không gửi lên máy chủ), in thành báo cáo buổi xem đất.
- `/api/site-brief`, `tests/test_di_xem_dat.py`.
- Sửa theo rà mã PR #143: đường lớn đo tới ĐIỂM GẦN NHẤT của đường (hình học Overpass), không tới tâm; có cả relation; bỏ chỗ
  ngoài bán kính 3 km; Overpass chậm có hạn 20 s, các phần chạy song song (không kéo sập cả trang); nước ghi đúng năm cảnh đầu
  tiên + cảnh chưa đọc được, radar mù cảnh báo cả khi có đợt; giờ mọc/lặn làm tròn mang sang giờ; `lang` cho tiếng Anh.
  "Đang đứng tại mảnh đất" chỉ khi vị trí ≤ 25 m VÀ GPS ±30 m; vị trí cũ > 30 s hoặc lỗi GPS → "chưa chắc" (không giữ số cũ);
  la bàn bù góc xoay màn hình; vùng đọc tự động chỉ báo trạng thái; ô ghi chú có tên; lưu ảnh hỏng thì báo; trang `/di-xem`,
  `/thuc-dia` mở lại được khi mất sóng (service worker lưu lần mở có mạng).

## [1.47.0] — 2026-12-26

### Luồng 1 — Phiếu kiểm đất 30 giây (người mua đất)
- **Kết luận trước:** đầu kết quả kiểm tin rao là một phiếu: "Dừng lại — làm rõ trước khi đặt cọc" (có cờ đỏ) / "Cần kiểm thêm"
  (cờ vàng) / "Chưa thấy dấu hiệu bất lợi trong phần kiểm được" — kèm vòng ĐỘ PHỦ (bao nhiêu câu trong tin kiểm được bằng số đo)
  để "không thấy gì" không bị đọc thành "an toàn". Không phải lời khuyên mua.
- **Cờ theo 6 mặt** (vị trí · ngập · giá · giấy tờ · quy hoạch · lời rao), mỗi cờ một câu lý do + nguồn, bấm để mở. Luật cờ cố
  định, công khai trong `services/land_card.py` — không có trọng số học máy chưa qua cổng.
- **Trả giá có căn cứ:** thanh giá P5–P95 của tin đất cùng cỡ cùng huyện (153 291 tin) với vùng P25–P75, vạch trung vị và vạch
  giá rao. Giá rao > P75 → mức mở đầu = trung vị, đổi ra tổng tiền khi đọc được diện tích, kèm các cờ làm lý do trả giá; < P25 →
  không gợi ý trả giá mà cảnh báo "rẻ bất thường — tìm lý do". Không bịa % giảm giá cho từng rủi ro.
- **Câu phải hỏi người bán** (3 câu quan trọng nhất từ chính tin này) + nút chép.
- `tests/test_phieu_kiem_dat.py`.
- Sửa theo rà mã PR #142: vị trí "không đủ dữ liệu" → cờ vàng (không còn ra "chưa thấy bất lợi"); "huyện/tỉnh khớp" ghi rõ
  không phải bằng chứng đúng mảnh; giá thấp/cao hơn mặt bằng → cờ vàng (chỉ giá điển hình mới xanh); giục đặt cọc và góp vốn /
  phân lô lên phiếu (góp vốn kèm cờ quy hoạch); tin đã kiểm cho mảnh ở nơi khác (vân tay) → cờ đỏ và dựng lại phiếu; diện tích
  suy đoán ghi trong phần trả giá; phiếu hỏng thì ghi nhật ký; phiếu hiện cả khi tin không có câu kiểm được; chữ mức cờ cho
  trình đọc màn hình; nhãn vạch giá không bị cắt ở mép; báo cáo in có phiếu; bản lưu sẵn cũ (chưa có phiếu) không dùng.

## [1.46.0] — 2026-12-26

### 5 điểm chặn ra thị trường (phần làm được bằng mã)
- **1 · Đất đô thị radar mù — "Người ở đây biết":** khi radar không nhìn thấy nước (nhà cửa / tán cây), trang thửa có khối để người
  biết chỗ đó báo một lần (tháng ngập + nước tới mắt cá / đầu gối / quá đầu gối, lưu vào bảng quan sát thực địa có sẵn). Số chỉ
  công bố khi ≥ 3 người KHÁC NHAU báo trong 1 km (riêng tư, chống một tài khoản tự tạo "bằng chứng"); ghi rõ là lời kể, không phải
  số đo. Kiểm tin rao ở đất đô thị kèm câu này (nguồn "người dân báo"). `/api/ground-flood`, `tests/test_nguoi_dan_bao_ngap.py`.
  Sửa theo rà mã PR #140: chỉ đếm lời báo người dùng ĐỒNG Ý công khai (gửi từ khối này, `share` → source `local_report`) của
  tài khoản đã xác thực email — quan sát một chạm / phản hồi cảnh báo vẫn riêng tư; một người = một phiếu (lần mới nhất); chỉ
  nhận toạ độ trong Việt Nam; kết quả gửi về muộn không ghi đè thửa vừa đổi; làm mới lỗi không báo thành gửi lỗi; focus + aria.
- **2 · Cảnh báo sai ngữ cảnh:** đã xong ở 1.44.0 (cháy rừng lọc theo loại đất, mặn).
- **3 · Kênh cảnh báo ngoài app:** máy chủ thật đã gửi được email; người chưa có kênh nào thấy thẻ "Cảnh báo chưa có đường tới bạn
  khi không mở TerraTwin" với nút một chạm "Gửi về email <email tài khoản>", thông báo trên trình duyệt, và lối tới kênh khác.
  Đếm lại kênh theo tài khoản hiện tại (đăng nhập sau / đổi tài khoản), khách không gọi.
- **4 · Hạ tầng miễn phí:** không sửa được bằng mã (giữ ấm 24/24 trên gói free từng làm Render đình chỉ 28–29/9) — cần quyết chi phí.
- **5 · Thửa mới chờ ~1–2 phút:** trong lúc radar đọc 461 cảnh, khối "Xem nhanh trong lúc chờ radar" hiện sau vài giây: radar có
  mù ở khung đo không (WorldCover), xếp hạng dễ ngập theo độ cao, báo chí / người dân báo đúng khu vực — ghi rõ chưa phải kết luận.
  `/api/water/quick`, `tests/test_xem_nhanh_khi_cho_radar.py`.
  Chỉ gọi khi việc đọc radar thật sự lâu (thửa có bộ đệm không gọi); chịu giới hạn tần suất theo IP chung của `/api/`.

## [1.45.0] — 2026-12-26

### Song ngữ (danh sách nâng cấp A–Z)
- **Cảnh báo tiếng Anh:** cảnh báo do radar quét nền (không có request, luôn tiếng Việt) nay lưu thêm bản tiếng Anh — trong
  lượt quét mọi cặp `tr(vi, en)` được ghi vào một sổ tạm, lúc tạo cảnh báo tra đúng câu. Chọn EN → API cảnh báo, sổ niềm tin,
  một chạm trả bản tiếng Anh. Câu ghép từ nhiều mảnh hoặc cảnh báo cũ (trước bản này) chưa có bản EN → giữ tiếng Việt, không
  dịch máy. Cột mới `alerts.headline_en`, `alerts.recommendation_en` (tự thêm khi khởi động). `tests/test_canh_bao_tieng_anh.py`.

- Sửa theo rà mã PR #138: luồng con của `jobs.gather` nhận cùng sổ cặp (trước đây chỉ chép ngôn ngữ → bản EN gần như luôn
  rỗng); lượt quét luôn lưu câu gốc tiếng Việt kể cả khi người dùng EN bấm chạy (bản EN đi vào `headline_en`); dọn sổ sau
  lượt quét; tiêu đề "còn hiệu lực" (`alert_state`) cũng có bản EN; trang một chạm gửi `lang` cả khi trả lời.

### Nông dân (D15)
- **Đọc to việc đồng 7 ngày:** nút loa dưới tóm tắt "Việc đồng 7 ngày tới" đọc tóm tắt + việc từng ngày (phun / bón) bằng giọng
  tiếng Việt của máy (Web Speech, không gửi gì đi). Máy không có giọng đọc → nút tự ẩn.

### Pháp lý (G24)
- **Điều khoản:** thêm "Giới hạn trách nhiệm" (không phải thẩm định giá / đo đạc địa chính / ý kiến pháp lý; "không đủ dữ liệu"
  ≠ an toàn; nguồn dữ liệu hỏng thì nói rõ), "Bảo hiểm trách nhiệm nghề nghiệp" (nói thẳng: CHƯA mua trong giai đoạn thử
  nghiệm) và "Báo sai, khiếu nại và sửa sai" (nút Sai / trang Dùng thử → sổ điểm công khai; hồ sơ đã phát hành không sửa được,
  chưa có cơ chế đính chính gắn vào hồ sơ — ghi rõ là sẽ bổ sung).

## [1.44.0] — 2026-12-26

### Độ chính xác (danh sách nâng cấp A–Z, đợt 1 — từ kiểm như người dùng thật 26/12)
- **Cảnh báo cháy rừng lọc theo loại đất (B6):** trước đây giữa thị trấn Ba Tri (97,9% nhà cửa) và ruộng lúa vẫn "7 ngày tới:
  cần để ý — nguy cơ cháy rừng" vì chỉ số chỉ đọc nhiệt độ + khô hạn. Nay chỉ chấm khi quanh điểm có rừng, cây bụi, cỏ, rừng ngập
  mặn ≥ 20% (ESA WorldCover); khu nhà cửa / ruộng / mặt nước → "Không áp dụng" kèm lý do, không vào TerraScore, không báo.
  Không đọc được WorldCover thì vẫn chấm như cũ (không suy diễn).
- **"Không nhiễm mặn" trong vùng mặn (B7):** tin rao ghi "không nhiễm mặn" mà thửa nằm TRONG vùng xâm nhập mặn và ≤ 25 km từ biển
  → "Mâu thuẫn" (trước: luôn "không đủ dữ liệu"), kèm điều kiện: chỉ đúng nếu người bán đưa được số đo độ mặn mùa khô.
- **So sánh thửa — "Khác biệt chính" (C11):** mỗi thửa thuận lợi hơn ở tiêu chí nào, kèm số đo. Giữ nguyên tắc: không chấm điểm
  tổng, không khuyên mua.
- **Không phát hành hồ sơ ký số cho điểm giữa một địa danh:** tìm "Ba Tri" ra tâm thị trấn mà nút phát hành vẫn bấm được — nay
  khoá cả hai nút cho tới khi đưa đúng thửa vào ô ngắm và bấm phân tích.
- **Đất đô thị có ngữ cảnh ngập (B5):** radar mù giữa nhà cửa → câu "không ngập / cao ráo" vẫn "không đủ dữ liệu" (không đoán)
  nhưng kèm bằng chứng có nguồn: xếp hạng dễ ngập theo độ cao (mô hình đã qua cổng) + số bài báo trong sổ lũ ghi ĐÚNG huyện cũ đó
  ngập (kèm ngày đợt).

### Sửa theo rà mã PR #137 (CodeAnt, Qodo)
- Nút "Đưa kết quả vào Hồ sơ đất số ký số" trong ô kiểm tin rao cũng khoá khi đang ở điểm giữa địa danh.
- Chỉ lời phủ định "không (nhiễm) mặn" mới thành Mâu thuẫn; "có giếng khoan nước ngọt" (có thể là nước ngầm thật) vẫn là
  "cần kiểm" kèm câu vùng mặn.
- Ngữ cảnh ngập đô thị: nguồn chỉ ghi phần thật sự góp câu (độ cao / báo chí / sổ lũ); cũng kèm cả khi có radar mà vẫn chưa kết luận.
- Báo động E2E: tự tạo nhãn `e2e-main` nếu chưa có; job báo động lỗi không làm trượt lượt trên main; lời đóng issue không hứa
  "Render sẽ triển khai" (còn phụ thuộc CI).
- Tiện ích: bấm biểu tượng trên thanh công cụ mở tab qua `chrome.tabs.create` (window.open bị chặn khi không có cử chỉ người dùng);
  tin chuyển từ tiện ích luôn coi là tin rao kể cả khi ngắn — không gửi lên ô tìm địa danh.

### Vận hành
- **Báo động E2E trên main (A2):** E2E trượt trên main → tự mở / bình luận issue "E2E main đang trượt" (render.yaml chỉ triển
  khai API khi mọi check trên main đạt — trượt từ 1.37.5 tới 1.42 làm API kẹt 1.37.3 mà không ai biết); xanh lại → tự đóng.

### Mới
- **Tiện ích trình duyệt "Kiểm bằng TerraTwin" (C9, thư mục `extension/`):** nút nổi trên batdongsan, nhatot/chotot, alonhadat,
  muaban, homedy, guland — mở TerraTwin với nội dung tin điền sẵn (qua `#tin=`, không gửi lên máy chủ). Trang đầu đọc `#tin=` một
  lần rồi xoá khỏi thanh địa chỉ. Đưa lên Chrome Web Store là việc của chủ dự án (xem extension/README.md).

## [1.43.0] — 2026-12-26

### Giao diện — mục "Thửa của bạn" (chủ dự án: nội dung "bọc và phân bố xấu")
- Mỗi thửa một thẻ 3 tầng: vòng điểm TerraScore (màu theo mức cảnh báo, "!" khi có cảnh báo 7 ngày) + tên + dòng cảnh báo màu ·
  chip thông tin (hạng + giờ chấm · lịch sử nước radar · toạ độ, diện tích) · chân thẻ có công tắc "So sánh", nút Nhật ký, nút Mở thửa.
- Thẻ hiện lần lượt, rê chuột nổi lên; thẻ đã chọn so sánh có viền sáng. Thanh so sánh nổi trượt lên ở đáy màn hình khi đã chọn thửa
  (4 chấm = tối đa 4, nút Bỏ chọn, "So sánh ngay"). Nhật ký thửa mở ngay trong thẻ.

### Sửa (E2E trên main trượt từ 1.39.0 → Render không triển khai API, API kẹt ở 1.37.3)
- Trang đầu trên điện thoại 390 px rộng 405 px: khối "Nhìn như vệ tinh nhìn" nở theo hai nút chọn lớp không xuống dòng → tràn ngang,
  điện thoại giả lập thu nhỏ trang nên nút "nơi có sẵn" không đứng yên để bấm (2 bước E2E trượt). Cho các con của khối co về 0.

## [1.42.0] — 2026-12-26

### Giao diện — thẻ thửa ở trang chủ (chủ dự án: "sửa thẻ thửa ở trang chủ cho xịn")
- Tấm thẻ kính nổi trên bản đồ (mờ nền, bo 22 px, thanh cuộn mảnh). Đầu thẻ: quầng sáng góc, chấm "đang xem" nhấp nháy, toạ độ thành
  chip đơn cách + nút chép toạ độ.
- Ô "7 ngày tới" thành thẻ trạng thái: viền + nền theo ĐÚNG màu mức cảnh báo (không mặc định xanh khi nguy hiểm).
- Hàng tab có biểu tượng (Hồ sơ · Canh đất · Kiểm chứng · Chuyên sâu) + huy hiệu số công cụ; tab chọn nổi.
- Bức tranh nhanh: ô số liệu lớn có vạch màu theo mức, rê chuột nổi lên. Kế hoạch thửa: đầu khối nổi, "Việc cần làm" có biểu tượng
  thay ký tự ▶. Lưới 18 mũi nhọn và 18 công cụ: ô bo tròn, chấm trạng thái có quầng, ô chọn có vòng sáng.

## [1.41.0] — 2026-12-26

### Giao diện — khối tính năng + trang Kiểm (chủ dự án: "hiện đại, xịn, sắc nét"; ô thả tệp/dán link ở /kiem "quá nghiệp dư")
- /kiem: vùng thả tệp lớn (quả cầu khiên có hai vòng quỹ đạo, viền sáng chạy quanh khi rê chuột/kéo tệp, chip loại tệp, tên tệp đã
  chọn) và ô dán mã/link liền khối (biểu tượng đầu ô + nút, ba dấu tin cậy), ngăn bằng "hoặc". Kết quả kiểm thành dòng thời gian
  từng phép kiểm, vạch màu theo kết luận.
- Hệ khối tính năng dùng chung (thẻ thửa, sổ tay thửa…): thẻ kính có viền sáng mảnh phía trên, biểu tượng tiêu đề trong ô màu,
  câu kết luận nổi khối, danh sách đợt nước thành thẻ đánh số, nút trả lời / Đúng–Sai dạng viên thuốc, mục gập có mũi tên xoay, ghi
  chú thành ô thông tin, bảng số, ô nhập chữ, dòng báo lỗi thành ô cảnh báo. Chỉ CSS — dữ liệu và chữ giữ nguyên.

## [1.40.0] — 2026-12-26

### Giao diện — nền "Trái Đất nhìn từ quỹ đạo" (chủ dự án: màu nền "xịn, đúng kiểu TerraTwin", chuyển động "một tí nhưng rất tĩnh")
- Màu mới: tối "Không gian quỹ đạo" (đêm xanh sâu #060b16, nhấn xanh khí quyển #4cc9f0, vàng đất #f2c46d); sáng "Bình minh trên quỹ
  đạo" (trời xanh sương → cát đất, nhấn #0b5cad) — thay tông ngọc lam/bạc hà của 1.39.0.
- Nền động `components/OrbitBackdrop.tsx` (SVG, trang trí, aria-hidden): địa cầu lưới kinh–vĩ tuyến quay 160 s/vòng + quầng khí
  quyển thở chậm, 3 vệ tinh bay theo quỹ đạo nghiêng (84–150 s/vòng) chiếu chùm quét xuống mặt đất, xung radar toả từ một điểm,
  sao lấp lánh (chỉ giao diện tối). Vẽ tĩnh khi máy bật "giảm chuyển động"; ẩn khi in.

## [1.39.0] — 2026-12-26

### Giao diện — màu thương hiệu riêng + ảnh vệ tinh tương tác (chủ dự án: nền trắng/tối "giống vibe coding")
- Bảng màu TerraTwin: tối "Đêm quỹ đạo" (xanh than ngả ngọc #061a20, nhấn ngọc lam #2ed3b7), sáng "Giấy khảo sát" (trắng ngả bạc hà
  #edf5f2, nhấn ngọc lam đậm #0b7a6f thay xanh dương mặc định). Nền có quầng màu thương hiệu và đường đồng mức địa hình trôi rất chậm;
  thẻ dạng kính ở giao diện tối; đèn rọi theo con trỏ trên thẻ năng lực. Tắt hết khi máy bật "giảm chuyển động".
- Khối mới "Nhìn như vệ tinh nhìn" ở trang đầu: kéo thanh so ảnh màu thật Sentinel-2 với radar Sentinel-1 lúc bão Yagi (12/9/2024,
  12,2% điểm ảnh dưới ngưỡng nước, gồm cả sông) / mùa khô (17/12/2024, cùng quỹ đạo, 1,4%) ở thửa mẫu Tuệ Tĩnh, hoặc NDVI cùng cảnh ở Lâm Hà; toạ độ thật dưới
  con trỏ; điểm sáng bấm vào ra thẻ thông tin. Ảnh radar lấy bằng `ops/radar_images.py` (Planetary Computer, mặt nạ nước VV < −18 dB).
- Ảnh đầu trang con "sống": rê chuột hiện toạ độ thật, bấm ghim điểm + thẻ thông tin cảnh chụp (mã cảnh, ngày, mây) + nút mở hồ sơ
  thửa ở đúng điểm đó.

## [1.38.1] — 2026-12-26

### Giao diện (kiểm Chrome trên bản thật ngay sau khi gộp 1.38.0, tài khoản đã đăng nhập)
- Trang đầu người đã đăng nhập: phần dưới hero vẫn là một cột dài (5 câu cần xác nhận, cảnh báo, "từ lần mở trước", 10 thửa)
  → lưới thẻ: mỗi câu hỏi / cảnh báo / thửa một thẻ, thẻ thửa liền khối (ô chọn so sánh · thửa · nhật ký); bỏ dòng "hoặc xem
  một thửa mới" (ô tìm đã ở ngay trên). Chỉ CSS, dữ liệu và nút giữ nguyên; điện thoại về một cột (không tràn ngang).

## [1.38.0] — 2026-12-26

### Giao diện v8 — "gọn như sản phẩm" (chủ dự án: giao diện như "tập sớ", "như vibe coding")
- Trang đầu viết lại: ~2.700 → 926 chữ, 7.872 → 5.455 px (đo trên bản xem trước). Mỗi khối một ý: hero ảnh vệ tinh (tiêu đề + 1 câu + 2 nút thử +
  ô tìm thửa) → 3 bước → 8 năng lực dạng lưới bento (ô to có ảnh Sentinel-2 thửa mẫu và 3 nhãn kết luận) → vì sao tin được
  (4 số kiểm chứng, sổ điểm tự chấm gập lại nhưng dòng tóm tắt luôn hiện cả tỉ lệ báo bừa) → vai trò dạng tab → EUDR gọn →
  TerraTwin ↔ chatbot AI → lời kêu gọi cuối. Số liệu giữ nguyên, chỗ yếu (UNOSAT 6/16) vẫn công bố.
- Ô tìm thửa: một ô duy nhất nhận tên xã, toạ độ, link Google Maps hoặc nguyên tin rao (gộp ô toạ độ riêng), nút định vị +
  "Xem 90 giây" một hàng, nơi có sẵn thành viên thuốc.
- Chân trang chung 4 cột (Sản phẩm · Doanh nghiệp · Minh bạch · Về TerraTwin) dưới mọi trang không phải bản đồ toàn màn.
- Trang con: ảnh vệ tinh đầu trang thành dải bìa mỏng có chú thích nổi — công cụ hiện ngay màn đầu; chữ dẫn 19 trang gọn còn
  một câu; tiêu đề, nhãn, khoảng cách thống nhất; mục lục trong trang dính khi cuộn.
- Thẻ thửa trên bản đồ: 1 nút chính "Phát hành hồ sơ đất" + 4 nút phụ một hàng (Lưu thửa · Báo cáo · Gói mất sóng · Khu làm
  việc); câu hướng dẫn trên bản đồ ngắn lại.
- Chuyển động có chủ đích: khối hiện dần khi cuộn tới (`animation-timeline: view()`, trình duyệt cũ hiện ngay), ảnh nền trôi
  chậm, vệt quét radar trên hero, thẻ nổi khi rê chuột; tắt hết khi máy bật "giảm chuyển động". Bóng 3 bậc; giữ luật v7: không
  chữ gradient, không phát sáng.

## [1.37.5] — 2026-12-26

### Giao diện (chủ dự án chỉnh)
- Trang đầu: ảnh vệ tinh Sentinel-2 làm NỀN cả khối đầu trang (lớp tối phủ + đường đồng mức), chip số liệu nằm trong khối — chỉ
  khách thấy; người đã đăng nhập giữ khối gọn.

### Sửa trước khi phát hành (kiểm bản xem trước Vercel ở giao diện sáng)
- Tiêu đề "Sự thật về một mảnh đất." (#16202a), dòng xanh (#1d5f8a), đoạn giới thiệu, dòng "Mọi tài khoản…" và ghi nguồn nằm trên
  nền ảnh tối nhưng dùng màu chữ của giao diện sáng → gần như không đọc được. Cột chữ trong khối đầu trang nay luôn chữ sáng; thẻ
  tìm thửa màu trắng bên phải giữ nguyên.

## [1.37.4] — 2026-12-25

### Sửa (kiểm Chrome trên trang thật sau khi gộp 1.37.3)
- Chip số liệu trên banner trang đầu không đọc được ở giao diện sáng: nền chip tối nhưng chữ dùng `--text` (giao diện sáng = màu
  tối) → tối trên tối; số màu `--accent-2` xanh đậm cũng mờ. Lớp phủ trên ảnh vệ tinh nay cố định chữ sáng (#e6edf3) và số xanh
  nhạt (#8fd0f5) ở cả hai giao diện.

## [1.37.3] — 2026-12-25

### Giao diện (chủ dự án chỉnh) — art direction "trắc địa"
- Trang đầu: ảnh vệ tinh thành banner có đường đồng mức SVG + 4 chip số liệu chữ đơn cách (9 năm ảnh radar · 60/80 điểm UNOSAT ·
  153.291 tin rao có giá · 3 bản đồ rừng 2020 bỏ phiếu), chú thích nguồn dưới ảnh.
- Ô số liệu trang đầu kiểu "đồng hồ đo" (vạch màu nhấn, số đơn cách); dòng mở đầu trang (eyebrow) có vạch ngắn nhận diện ở mọi trang.

### Sửa số trên chip trước khi phát hành
- "4 bản đồ rừng bỏ phiếu" → 3: sàng lọc EUDR bỏ phiếu bằng ESA WorldCover 2020, ALOS PALSAR 2020, Impact Observatory; JRC
  GFC2020 chỉ là tham chiếu, không bỏ phiếu (services/eudr_forest.py) — trang đầu cũng ghi "ba bản đồ".
- "153.291 tin giá thật" → "tin rao có giá": đó là giá RAO người bán tự đặt, không phải giá giao dịch.

## [1.37.2] — 2026-12-25

### Giao diện (chủ dự án chỉnh)
- 9 ảnh vệ tinh Sentinel-2 THẬT mới (ops/page_images.py đợt 2): trang đầu, Hôm nay, Lô hàng, Vay vốn, Thẩm định hàng loạt, Giá
  đất, Bản đồ lũ, So sánh, Thực địa — chú thích ghi nơi, ngày chụp, % mây, nguồn.
- /thuc-dia khi chưa đăng nhập: khung giới thiệu (GuestPreview) + khung chờ kiểm tài khoản thay cho một dòng chữ.
- Thẻ trang đầu: biểu tượng màu nhấn, nhấc nhẹ khi rê chuột (tắt khi người dùng chọn giảm chuyển động).

### Sửa chú thích trước khi phát hành
- Ảnh trang Hôm nay ghi "Vườn trái cây Cai Lậy, Tiền Giang" nhưng toạ độ 10,52°B 105,14°Đ là An Giang (Cai Lậy ~106,1°Đ) và ảnh là
  ruộng lúa có kênh → "Ruộng lúa An Giang — vùng chuyên canh lúa".
- Bỏ hai câu khẳng định không có số liệu: "khu vực hay thế chấp vay vốn" (Thuận An), "giá đất biến động" (Cần Thơ).

## [1.37.1] — 2026-12-24

### Sửa (kiểm Chrome trên trang thật sau khi gộp 1.37.0)
- Khối "Việc đồng 7 ngày tới" chỉ nằm trong Kế hoạch thửa (trang chính, chương Kế hoạch, hiện sau lượt quét) — trang sổ tay thửa
  công khai /plot/… (nơi nhiều người vào nhất) không có. Nay đặt đầu tab "Thời tiết, việc đồng & khí hậu" (đổi tên từ "Khí hậu &
  hiểm hoạ" cho dễ thấy). Đo trên trang thật 1.37.0: /api/field-week thửa Tuệ Tĩnh trả 7 ngày, ngày cuối "chưa rõ" đúng.

## [1.37.0] — 2026-12-24

### Thêm (theo NGUOI_DUNG_MUON_GI.md — nhu cầu nông hộ còn thiếu)
- **Việc đồng 7 ngày tới** (Kế hoạch thửa, `GET /api/field-week`, services/field_week.py): mỗi ngày phun thuốc được / đừng
  phun / chỉ sáng sớm, bón phân được / đừng bón, có nên tưới; tóm tắt "gặt TRƯỚC ngày mưa ≥ 50 mm", "ngày phun được". Dự báo 7
  ngày THẬT của đúng thửa; ngưỡng công khai (mưa ≥ 5 mm hôm đó/hôm sau → không phun; ≥ 35 °C → chỉ sáng sớm; 2 ngày ≥ 20 mm → không
  bón; mưa − ET0 3 ngày < −12 mm → tưới). Nguồn không có gió → câu nói rõ "chưa xét gió".
- **Hồ sơ vay vốn thế chấp đất** (/vay-von): 5 giấy tờ ngân hàng thường hỏi kèm căn cứ (Luật Đất đai 2024, Nghị định 99/2022/NĐ-CP),
  đánh dấu đã chuẩn bị; chọn thửa đã lưu → báo cáo thẩm định PDF / phát hành hồ sơ ký số. Nói thẳng: bằng chứng BỔ SUNG, không
  thay sổ đỏ hay thẩm định giá của ngân hàng. Lối vào từ sổ tay thửa và trang báo cáo.

### Chưa làm (lý do)
- Tự động canh biến động mặt đất (lấn chiếm, xây trái phép) cho mọi thửa đã lưu: mô hình U-Net (`/api/landchange`) đã có và
  chạy theo yêu cầu; chạy nền cho mọi thửa trên máy chủ miễn phí 512 MB dễ hết bộ nhớ — cần một tác vụ GitHub Actions riêng.
- Bot Zalo OA: cần chủ dự án đăng ký Zalo Official Account. Chẩn đoán bệnh cây: cần bộ ảnh có nhãn + kiểm định trước khi bật.

## [1.36.1] — 2026-12-24

### Giao diện (chủ dự án chỉnh)
- /danh-muc khi chưa đăng nhập: khung giới thiệu (vì sao cần tài khoản, 3 bước, nhận được gì) thay cho một dòng chữ.
- Bóng thẻ (`--card-lift`) thêm cho thẻ ở trang đầu (`.rg-card`, `.tt-card`, `.lp4-cap`).

## [1.36.0] — 2026-12-24

### Thêm (nốt các mục làm được ngay trong KE_HOACH_NANG_CAP.md)
- **Khoảng giá rao cho thửa** (thẻ "Giá rao đất quanh đây"): nhập diện tích → "Đất 250 m² ở đây thường được RAO khoảng 3,4 tỷ –
  7,2 tỷ (trung vị 4,6 tỷ)" — giá/m² của đúng nhóm cỡ (≤ / > 1.000 m²) ở huyện × diện tích; thiếu nhóm thì nói rõ. Ghi thẳng: giá
  người bán tự đặt, chưa mặc cả — không phải định giá. Khu vực thiếu tin đúng nhóm cỡ thì nói rõ, KHÔNG lấy giá/m² cỡ khác
  thay (lô nhỏ × 5.000 m² từng ra "68–144 tỷ"). Từ 10 m²; số đọc theo ngôn ngữ (vi "1.200", en "1,200"). `price_ref.estimate()`.
- **Các bước mua an toàn đánh dấu được**: ô đánh dấu từng bước + thanh "Đã làm 3/8 bước", nhớ trên máy theo từng thửa
  (localStorage, không gửi đi).
- **Máy chủ MCP thêm công cụ thứ 7 `price_reference`**: trợ lý AI bên ngoài (Claude, ChatGPT…) tra giá rao đất quanh một điểm,
  kèm khoảng giá tổng khi có diện tích; mô tả công cụ bắt trợ lý nói rõ đây không phải định giá.

### Không làm (đã nói rõ với chủ dự án)
- Chẩn đoán bệnh cây bằng ảnh: mô hình đọc ảnh đang TẮT (Groq vision) và chưa có bộ ảnh lá có nhãn để kiểm định — bật lên mà
  không chấm được là đoán bệnh không kiểm chứng.
- Chia gói trả phí / bật thu tiền / hạn mức theo gói: giai đoạn thử nghiệm không thu tiền.
- Điểm uy tín người bán, mô phỏng 2050, dự báo giá, đồ thị quan hệ đất, học liên kết: cần dữ liệu thật chưa có.

## [1.35.2] — 2026-12-24

### Sửa
- Kiểm Chrome trang thật 1.35.1: tiêu đề tab /bao-cao một thửa VẪN ghi "danh mục" — đặt `document.title` lúc trang vừa gắn thì
  Next ghi đè bằng tiêu đề layout ngay sau đó. Nay đặt khi báo cáo đã về ("Báo cáo thẩm định thửa" / "Báo cáo mua đất" /
  "Báo cáo thẩm định danh mục"); tiêu đề mặc định của layout đổi thành "Báo cáo thẩm định" (đúng cho cả hai loại).

## [1.35.1] — 2026-12-24

### Sửa (kiểm Chrome trên trang thật sau khi gộp 1.35.0)
- Báo cáo in "Lập lúc lúc 18:09 23 tháng 12, 2026" (và "Kiểm lúc lúc …" ở phần lời rao): `toLocaleString("vi-VN")` tự chèn
  chữ "lúc". Nay `vnStamp()` (lib/vnTime.ts) in "18:09 ngày 23/12/2026" theo giờ Việt Nam.
- Tiêu đề tab /bao-cao cho một thửa ghi "Báo cáo thẩm định danh mục" — cũng là tên tệp khi lưu PDF. Nay "Báo cáo thẩm định thửa"
  hoặc "Báo cáo mua đất" theo đúng loại.

## [1.35.0] — 2026-12-23

### Thêm (theo KE_HOACH_NANG_CAP.md — mục làm ngay được, nền backend đã có)
- **Sổ tay thửa đất** (/danh-muc): khối "Hôm nay cần lo" (thửa nguy hiểm/cảnh báo xếp trước, kèm lý do, bấm là mở thửa),
  đếm thửa ổn / chưa rà soát / đã tắt cảnh báo; bảng từng thửa có lọc (Cần lo / Ổn / Chưa rà soát) + tìm theo tên; kênh nhận
  cảnh báo (email, Zalo, ntfy, SMS, webhook) đặt ngay trong trang — trước chỉ có trong Workspace ở trang thửa. Không thêm "điểm
  tổng hợp gộp pháp lý + giá": từng thửa chưa có dữ liệu đó, chỉ dùng TerraScore đã đo.
- **Bật/tắt cảnh báo theo từng thửa**: cột `plots.alerts_on` (mặc định bật), `PATCH /api/plots/{id}/alerts`. Thửa tắt vẫn được rà
  soát, cảnh báo vẫn lưu và hiện trong app — chỉ không gửi ra email/Zalo/Telegram/ntfy/Web Push.
- **/kiem — dấu neo Bitcoin kiểm độc lập**: sau khi tệp hồ sơ qua kiểm offline, trình duyệt lấy mục lục neo + tệp đầu cây THẲNG
  từ nhánh `transparency-log` trên GitHub (không qua máy chủ TerraTwin), băm lại tệp đầu cây so với mã băm đã neo, kiểm đường
  Merkle từ `entry_hash` của tệp tới gốc đó, rồi hiện số khối Bitcoin + hai tệp để tự kiểm ở opentimestamps.org. CSP mở đúng
  `raw.githubusercontent.com`.
- **Báo cáo mua đất một chạm**: nút "In báo cáo mua đất (PDF)" dưới kết quả kiểm tin rao → /bao-cao?…&mua=1 in thêm phần "Lời rao
  của người bán, đối chiếu với số đo" (từng câu khớp/mâu thuẫn + bằng chứng, giá so với khu vực, rủi ro giấy tờ, câu hỏi người
  bán có ô đánh dấu, các bước mua an toàn) trước các mục thẩm định. Kết quả chuyển qua sessionStorage (không qua URL — chữ tin
  có thể kèm số điện thoại; không kiểm lại — không đếm thêm một lần kiểm tin).

## [1.34.0] — 2026-12-23

### Sửa (spec P0 của chủ dự án)
- Trang thửa: "Maximum update depth exceeded" — `onTerra` viết thẳng trong JSX nên mỗi lần vẽ lại là hàm mới → effect trong
  Answer báo lại → `setTerra` → vẽ lại. `app/page.tsx` dùng `useCallback`; `Answer.tsx` chỉ báo lên khi KẾT QUẢ đổi (ref nhớ
  kết quả đã báo), dù cha truyền hàm mới.
- /eudr: tải tệp ranh (GeoJSON, KML) xong nút "Kiểm chuẩn EU" vẫn khoá tới khi bấm "Mở bản đồ" (bản đồ nằm trong
  WhenVisible, chưa gắn thì không gọi onChange). Nay đặt ranh ngay sau khi máy chủ kiểm tệp hợp lệ.
- /tap (không mã) trả 404 → trang giải thích link một chạm chưa đủ + nút về trang đầu.
- Tiêu đề tab /bao-cao ("Báo cáo thẩm định danh mục") và /san-sang ("Gói sẵn sàng thiên tai") rơi về tiêu đề trang chủ vì trang
  là "use client" → thêm layout.tsx xuất metadata.
- /thiet-bi, /lo: chớp "Tạo tài khoản miễn phí" 1–2 giây trước khi nhận đăng nhập → khung chờ "Đang kiểm tài khoản…".
- Bản đồ trắng vài giây lúc mở → khung chờ nhấp nháy + "Đang tải bản đồ…" tới khi vẽ xong lần đầu (mọi bản đồ gọi trackReady;
  quá 15 giây cũng gỡ).
- Thẻ "Cài TerraTwin" bật ngay khi mở trang, che nội dung, ở mọi trang → chờ 20 giây, mỗi phiên mời một lần (bấm ✕ vẫn im 30 ngày).

### Thêm
- Ảnh vệ tinh Sentinel-2 THẬT đầu trang /kiem (Tuệ Tĩnh), /eudr (vườn cà phê Lâm Hà), /danh-muc (Đông Anh), /mo-hinh (NDVI Lâm
  Hà) — ops/page_images.py lấy cảnh ít mây nhất mùa khô 12/2025–4/2026 qua Planetary Computer; chú thích ghi nơi, ngày chụp, %
  mây, nguồn (đọc từ lib/page-images.json, không gõ tay). Không dùng ảnh AI hay ảnh kho.
- /he-thong: sơ đồ kiến trúc Nguồn đo → Máy chủ → Người dùng (chỉ thành phần đang chạy thật), thanh mục lục dính, "Chi tiết kỹ
  thuật" (nguồn theo mô-đun, đường API theo nhóm) thu gọn mặc định.
- /mo-hinh: thẻ tóm tắt "N mô hình · đạt · đang thử · trượt" ở đầu trang, thanh mục lục dính có lối tắt lọc Đạt/Đang thử/Trượt.
- Thẻ nổi (kết quả, biểu mẫu, thẻ mô hình, ô số liệu) có bóng nhẹ thay vì phẳng — giao diện sáng và tối mỗi bên một mức bóng.

## [1.33.1] — 2026-12-21

### Sửa (kiểm checklist trong Chrome, tài khoản quản trị)
- Khổ điện thoại 390 px: thanh đầu trang (nút Quản trị, tìm, giao diện, VI/EN, tài khoản + nhãn "Quản trị") rộng ~490 px →
  MỌI trang tràn ngang 103 px, nút tài khoản bị đẩy ra ngoài màn hình. Màn ≤ 480 px nay chỉ giữ biểu tượng logo, ẩn nhãn vai trò
  ở thanh đầu (vẫn có trong menu tài khoản), thu khoảng cách và nút ngôn ngữ; ≤ 360 px ẩn nút đổi giao diện.

## [1.33.0] — 2026-12-21

### Thêm
- **Trang `/so-sanh-tin` — "So sánh tin rao"**: người mua phân vân giữa 2–3 mảnh dán từng tin kèm vị trí (toạ độ / link Google
  Maps, hoặc toạ độ có sẵn trong chữ tin); TerraTwin kiểm từng tin bằng đúng bộ kiểm tin rao rồi đặt cạnh nhau trên một bảng:
  giá so với khu vực, câu trái với số đo, câu vệ tinh chưa kiểm được, rủi ro giấy tờ mức cao, tin tự mâu thuẫn, độ "nổ", số
  bước phải thêm khi mua — ô kém hơn tô nhạt. Đếm **dấu hiệu rủi ro** từng tin và nói tin nào ít nhất (kèm "ít dấu hiệu chưa
  phải bảo đảm"). Tin cần lịch sử nước radar có nút đọc (~2 phút) rồi so lại. Chữ tin không lưu.
- Lối vào: thẻ trang đầu, bảng lệnh, sơ đồ trang, dòng "Đang phân vân với tin khác?" dưới kết quả kiểm tin rao.
- E2E cục bộ: 2 tin thử → bảng 2 cột (không chạy trên production — kiểm tin ghi dấu vân tay).

## [1.32.1] — 2026-12-21

### Sửa (người dùng báo)
- Người dùng ở trường học tại Việt Nam bấm "Dùng vị trí của tôi" → trình duyệt báo 40.0496, −105.0337 (Colorado, Mỹ): máy tính
  không có GPS đoán vị trí theo mạng/VPN. Câu báo nay nói rõ "dù có thể bạn đang ở Việt Nam", lệch "tới hàng nghìn km", nhắc tắt
  VPN; trang đầu tự đưa con trỏ vào ô gõ tên xã để đi tiếp bằng một thao tác.
- Hai chỗ khác dùng vị trí trình duyệt mà chưa kiểm khung Việt Nam: nút định vị khi vẽ ranh vườn (bản đồ bay sang nước ngoài
  không báo gì) và `/san-sang` (điền toạ độ nước ngoài vào ô) — nay báo cùng câu, không bay / không điền.

## [1.32.0] — 2026-12-20

Đợt G7 của file full upgrade — 3 mục "chưa dùng" thành tính năng thật (bản đồ công nghệ 207 đang dùng / 153 chưa dùng).

### Thêm
- **"Máy đọc tin thành thẻ thông tin" (CRF)**: mô hình CRF chuỗi (python-crfsuite, 1,9 MB) gán nhãn từng từ trong tin rao —
  diện tích, mặt tiền, chiều sâu, đường trước đất, giá, hướng — rồi **bắt tin tự mâu thuẫn** ("ngang 5 m × dài 20 m = 100 m²
  nhưng ghi 120 m² — lệch 20 m²"). Học 39.404 tin đất thật với nhãn YẾU từ cột có cấu trúc của chính tin (không gán tay);
  giao thức + ngưỡng đăng ký trước (`listing_crf_protocol.json`, commit 970bdfa) rồi mới học; chấm MỘT lần trên 5.000 tin kiểm:
  giá **0,942 vs luật 0,892**, diện tích 0,907 vs 0,896, mặt tiền 0,964, chiều sâu 0,975, đường 0,870 (chỉ đọc ra 3,5%) — ĐẠT;
  hướng 0,773 — TRƯỢT, không hiện. Bộ so giá khu vực nay dùng giá/diện tích CRF đọc (đọc đúng "Hạ giá 500tr … giá 2tỷ950tr"
  là 2,95 tỷ — luật cũ đọc nhầm 500 triệu). Thẻ mô hình mới ở `/mo-hinh`. Chiều sâu thiếu thì luật phụ đọc "A x B" / "dài N m"
  (ghi rõ "(luật)" trên thẻ).
- **"Khu vực thay thế cùng tầm giá, ít thấy nước hơn"** (gợi ý theo nội dung): khi radar bác câu "không ngập" hoặc giá rẻ bất
  thường, gợi ý ≤ 3 huyện trong 45 km, giá rao trung vị ±35%, tỉ lệ điểm radar thấy nước thấp hơn — kèm nút mở hồ sơ thửa ở đó.
  Không dựa vào hành vi người dùng khác. Ghi rõ: điểm radar thưa, "0 điểm thấy nước" không có nghĩa cả huyện không bao giờ ngập.
- **"Lời rao 'nổ' tới đâu"** (phân tích cảm xúc theo từ điển): cụm cường điệu, cụm giục, dấu chấm than, chữ in hoa, biểu tượng
  / 100 từ, đặt vào phân bố 59.965 tin đất thật — "nổ hơn khoảng X% tin". Không phải bằng chứng gian dối ("thổ cư 100%" không tính).
- E2E: tin mẫu phải có thẻ thông tin (250 m², 1,9 tỷ) và khối độ "nổ".

## [1.31.1] — 2026-12-20

### Sửa (vận hành)
- **Neon hết 5 GB truyền dữ liệu/tháng lần 2** (sao lưu 19/12 21:46 UTC: "Your account or project has exceeded the quota" →
  API không kết nối được CSDL). Gốc: sao lưu hằng ngày kéo NGUYÊN bảng nhớ đệm `kv_cache` ra khỏi Neon (bản nén 44 MB/lần).
  `ops/backup.sh` nay chỉ sao lưu cấu trúc của bảng nhớ đệm (`TERRATWIN_BACKUP_EXCLUDE_DATA`, mặc định `kv_cache`; nhớ đệm
  tự đầy lại khi có người xem); diễn tập khôi phục đòi bảng đó có mặt và rỗng; `backup.yml` ghi 8 bảng lớn nhất mỗi lượt.
  CI (`ops/ci-test-backup.sh`) thêm ca nhớ đệm có dữ liệu. `ops/RESTORE.md` mục 7 ghi lần 2.

## [1.31.0] — 2026-12-17

Đợt G6 "chỉ TerraTwin có" — bản 3/3.

### Thêm
- **Trang `/gia-dat` — "Bản đồ giá rao đất × ngập"**: 708 huyện (ranh 2020) tô theo giá rao đất trung vị lô ≤ 1.000 m² (348 huyện
  đủ ≥ 20 tin; thang một họ màu vàng → nâu, ngưỡng cố định 2/5/10/20/50 triệu/m²; xám = chưa đủ tin), chồng 1.098 điểm radar
  Sentinel-1 đã đo nước 2017→2025 (chấm xanh = đã thấy nước, to theo số đợt). Bấm một huyện → giá trung vị, khoảng giữa, số tin,
  số điểm radar thấy nước, nút mở hồ sơ một thửa ở giữa huyện. Danh sách "giá trên trung vị cả nước (13,3 triệu/m²) mà radar đã
  thấy nước" (45 huyện) và bảng đầy đủ có ô tìm huyện/tỉnh (đọc được không cần bản đồ).
- Dữ liệu tĩnh `frontend/public/data/gia-huyen.json` (468 KB) dựng bằng `ops/price_map.py` từ bảng giá v1.29 + điểm radar của
  `/kham-pha`; ranh huyện giản lược ~1 km chỉ để tô màu.
- Lối vào: thẻ "Giá đất × ngập" ở trang đầu, bảng lệnh (Ctrl+K), sơ đồ trang, thẻ "Giá rao đất quanh đây" trên trang thửa.
- E2E: `/gia-dat` có bảng 25 huyện, tìm "Cẩm Giàng" ra đúng 1 dòng, bấm ra thẻ có liên kết hồ sơ thửa.

### Sửa trong lúc làm
- Hoàng Sa, Trường Sa nằm ngoài khung toạ độ máy chủ dựng hồ sơ thửa (102–110,5°Đ) → thẻ huyện ở đó không hiện nút mở hồ sơ.

### Giới hạn (ghi trên trang)
- Không tính "điểm rủi ro giá": chỉ đặt hai lớp số đo cạnh nhau. Điểm radar thưa (1.098 điểm / 708 huyện) — huyện không có chấm
  xanh KHÔNG có nghĩa là không ngập.

## [1.30.0] — 2026-12-17

Đợt G6 "chỉ TerraTwin có" — bản 2/3.

### Thêm
- **"Câu nên hỏi người bán"** trong kết quả kiểm tin rao: tối đa 8 câu, mỗi câu sinh từ MỘT dấu hiệu của chính tin đó — lệch vị
  trí (hỏi số tờ, số thửa), radar bác câu "không ngập" (lần nước lên gần nhất, tới đâu, mấy ngày rút), giá thấp bất thường (vì
  sao rẻ), từng nhóm rủi ro giấy tờ (vi bằng, giấy tay, chưa có sổ, góp vốn, sổ chung, đất nông nghiệp, lộ giới, thế chấp ↔
  tranh chấp tách riêng, giục cọc) — cộng hai câu nền ai mua đất cũng nên hỏi (sổ gốc + số tờ/số thửa; lối đi). Kèm "vì sao hỏi"
  và nút chép cả danh sách (`services/seller_questions.py`).
- **"Gửi kết quả cho người thân (ảnh)"**: dựng một ảnh 1080×1350 ngay trên máy (câu đầu, số câu khớp/mâu thuẫn, giá so với khu
  vực, 3 câu hỏi đầu, liên kết trang thửa) rồi mở bảng chia sẻ của điện thoại (Zalo, Messenger…); máy tính thì tải ảnh + chép
  liên kết. Chữ tin rao không gửi lên đâu; tin mẫu in rõ "TIN MẪU … không phải tin rao thật" trên ảnh.
- E2E: tin mẫu phải ra ≥ 3 câu hỏi (có câu về giá) và có nút gửi kết quả.

## [1.29.0] — 2026-12-17

Đợt G6 "chỉ TerraTwin có" — bản 1/3.

### Thêm
- **"Giá này so với khu vực"** trong ô kiểm tin rao: máy đọc giá + diện tích trong chữ tin ("2,5 tỷ", "2 tỷ 5", "850 triệu",
  "18 tr/m²", "120 m²", "5x20", "2,2 ha"…; bỏ qua giá thuê "/tháng"; không đoán "sào/công"), in ra đúng cụm đã đọc, đổi ra
  giá/m² rồi đặt trên dải phân bố GIÁ RAO đất cùng cỡ (lô ≤ 1.000 m² / đất > 1.000 m²) ở cùng huyện — thấp hơn/cao hơn khoảng
  bao nhiêu % tin, trung vị, dải 10–90% và 25–75%. Giá thấp bất thường được **nối với chính các dấu hiệu của tin đó** (radar bác
  câu "không ngập / cao ráo", rủi ro giấy tờ mức cao, quy hoạch / đất nông nghiệp) — trang rao bán cho xem giá, TerraTwin cho
  xem giá cạnh lý do nó có thể rẻ.
- Các bước mua an toàn: giá thấp hơn ~90% tin cùng khu vực → thêm bước "Hỏi rõ vì sao giá thấp hơn hẳn khu vực, kiểm từng lý do"
  trước khi đặt cọc.
- Trang thửa, thẻ "Đất & địa hình": **"Giá rao đất quanh đây"** — trung vị + khoảng giữa theo cỡ đất, số tin, huyện (`GET /api/price/at`).
- Bảng `backend/data/price_reference.json` (85 KB) dựng bằng `ops/price_reference.py` từ 3 shard đã ghim của bộ công khai
  tinixai/vietnam-real-estates (CC BY-NC 4.0): 153.291 tin đất sau lọc + bỏ trùng, 353 huyện (ranh 2020) + 60 tỉnh; nhóm < 20 tin
  thì lên cấp tỉnh. Quy tắc làm sạch ghi trong đầu tệp script.
- Tin mẫu trang đầu thêm giá "1,9 tỷ" (250 m² → 7,6 triệu/m², thấp hơn khoảng 95% tin cùng cỡ ở Cẩm Giàng); khoá đệm `/c/tin-mau`
  đổi sang `tin-mau-v4-price`. E2E kiểm khối giá ra "thấp hơn khoảng … Cẩm Giàng".

### Giới hạn (ghi rõ trên giao diện)
- Giá RAO (người bán đặt) trên tin 6–9/2025 — không phải giá giao dịch, không phải bảng giá Nhà nước; giá có thể đã đổi.
- Giấy phép nguồn là phi thương mại: dùng được khi TerraTwin miễn phí (`TERRATWIN_BILLING` tắt); trước khi thu tiền phải thay nguồn.

## [1.28.4] — 2026-12-17

### Sửa
- Dạng "2/69.6 mm" (số nguyên trước dấu /, số thập phân sau) trong bảng lượt mưa của thẻ mô hình ở `/mo-hinh` → "2/69,6 mm" (máy
  chủ + giao diện). Kiểm Chrome 17/12 sau 1.28.3: "(125,7/125,2 mm)" đã đúng, mở hết mục thu gọn còn sót dạng này.

## [1.28.3] — 2026-12-17

### Sửa
- Cặp số chung một đơn vị "125.7/125.2 mm" (thẻ mô hình mưa cực đoan ở `/mo-hinh`) nay đổi đủ cả hai số: "125,7/125,2 mm" —
  máy chủ (`textfix.vi_text`) và giao diện (`viStr`). Kiểm Chrome 17/12 sau bản sửa khẩn: `/mo-hinh` 26 thẻ, không lỗi console.

## [1.28.2] — 2026-12-16

### Sửa khẩn
- **`/mo-hinh` sập** sau 1.28.1 ("e.replace is not a function" → màn "Có gì đó trục trặc"): hàm đổi số kiểu Việt được gọi cả trên ô
  số liệu là SỐ chứ không phải chuỗi. Nay chỉ đổi khi là chuỗi; `viStr` tự bỏ qua đầu vào không phải chuỗi. Phát hiện khi kiểm
  Chrome trên production ngay sau khi gộp.
- E2E (bước "trang công khai"): đòi không trang nào hiện màn lỗi và `/mo-hinh` có ít nhất 5 thẻ — trước đây trang sập vẫn đạt.

## [1.28.1] — 2026-12-16

### Sửa (kiểm production v1.28 trong Chrome)
- `/thuc-dia`, đội có đúng 2 thửa: trang in "Weiszfeld và PSO lệch nhau 63.034,9 m" như một lỗi — với 2 điểm, mọi chỗ trên đoạn
  nối đều có cùng tổng quãng (bài toán Weber không có nghiệm duy nhất) nên hai cách giải dừng ở hai chỗ khác nhau. Nay lấy điểm
  giữa và nói rõ "với 2 thửa, mọi điểm trên đoạn nối đều có cùng tổng quãng đường".
- Lượt rà 22 trang production (Chrome, tài khoản người dùng, 16/12) còn số/ngày kiểu máy ở 3 chỗ:
  - `/hom-nay`, `/danh-muc`: câu cảnh báo lưu từ lượt rà soát "Bê tông hoá 55.3% … mưa 71.4 mm … gấp 2.0 lần" → nay qua bộ đổi
    kiểu Việt khi đọc ra ("55,3%", "71,4 mm", "gấp 2,0 lần"); thêm đơn vị "lần" vào bộ đổi (máy chủ + giao diện).
  - `/mo-hinh`: tên thẻ "Loại đất — U-Net (2026-10-01)", ô số "90.2%", "125.2 mm", bảng xếp hạng "0.825" → "1/10/2026",
    "90,2%", "0,825" khi xem tiếng Việt.
  - `/he-thong`: tên mô hình có ngày ISO → d/m/yyyy.
  Các trang còn lại (trang đầu, thửa 6 thẻ, /kham-pha, /so-sanh, /batch, /du-lieu, /bao-cao, /eudr, /lo, /kiem, /tai-khoan,
  /chi-so-bao-hiem, /ban-do-lu, /status, /nha-phat-trien, /dung-thu, /tai-cho, /thuc-dia, /cong-nghe): không tràn ngang, không
  "undefined/NaN", không lỗi console.

## [1.28.0] — 2026-12-16

### Mới — từ điển rủi ro giấy tờ học thêm từ tin rao thật (đợt G5)
- Từ điển của khối "Giấy tờ: chữ trong tin nói gì" do người viết — chắc chắn sót cách nói. `ops/risk_lexicon.py` học **vectơ từ**
  trên 60 000 tin rao đất thật (cùng kho 247 438 tin của bảng đo): đồng xuất hiện ±3 vị trí → PPMI → **SVD rút gọn 200 chiều**
  (tương đương Word2Vec về toán học), rồi gợi ý láng giềng của các cụm hạt giống. Máy chỉ gợi ý; **18 cụm** được giữ sau khi duyệt
  tay (Claude duyệt, chưa có chuyên gia pháp lý duyệt) — bỏ nhiễu như tên phố "Cầu Giấy, Tây Hồ" bị kéo theo chữ "giấy tay":
  viết khác "qui hoạch", viết tắt "qh" (dính/vướng/nằm trong qh), "chỉ giới" (dính/lùi/trong), "đang/diện đền bù", "đất (trồng) cây
  lâu năm", "đất rừng", tiếng lóng giục bán "kẹt tiền", "chủ ngộp", "cần tiền gấp".
- Kết quả trên kho tin thật: từ điển 92 → **110 cụm**, chỗ khớp 1 058 → 1 088 trên mẫu 2 000 tin; tỉ lệ tin nhắc **đất nông nghiệp
  1,15% → 2,10%**, quy hoạch 0,17% → 0,19%, giục cọc 7,80% → 8,39%. Câu phủ định ("không dính qh") vẫn là lời cam kết.
- Trên trang: ghi chú cuối khối giấy tờ nói rõ bao nhiêu cụm do máy gợi ý rồi duyệt tay.
- Rà mã PR #107: "không **thuộc** diện đền bù" là phủ định (trước bị báo rủi ro); điểm cosin của tệp gợi ý chuẩn hoá đúng.
- Đính chính mục 1.25.0: sau 4 lượt đo, thứ tự **không** cố định như đã ghi — Aho-Corasick luôn nhanh nhất trong Python thuần,
  Boyer-Moore luôn nhanh hơn KMP, nhưng Z và Rabin-Karp đổi chỗ tuỳ lượt (ghi trong `string_arena.json` → `timing_note`).
- Bản đồ công nghệ: Matrix Factorization (SVD), Query Expansion → **đang dùng** (204 / 156 / 45 / 8); Word2Vec/GloVe/FastText vẫn
  "không dùng" (vectơ dựng bằng đếm + phân rã, ghi rõ).

### Sửa — trợ năng (lượt kiểm production theo lịch 14/12 báo đỏ)
- `/batch` (và mọi bản đồ): khung bản đồ khai `role="img"` nhưng chứa nút phóng to/thu nhỏ → "nested-interactive"; nay
  `role="region"`.
- `/so-sanh`, bảng "Lịch sử nước radar, đặt cạnh nhau": tiêu đề cột nằm thẳng trong bảng (thiếu hàng) → 12 lỗi ARIA nghiêm trọng;
  nay có hàng tiêu đề `role="row"` (giữ nguyên lưới).
- Bộ kiểm `ops/a11y_axe.py` kết thúc mọi hiệu ứng hiện dần trước khi đo — lỗi "tương phản 1,75:1" ở thẻ thửa nền tối là đo giữa
  chừng hiệu ứng mờ → rõ, màu thật đạt.
- Lỗi "/so-sanh tràn ngang 417 px" của lượt rà trang 14/12 chạy trên bản cũ (a421b75); kiểm Chrome 16/12 trên production: không tràn.
- Chẩn đoán E2E: hai bài EUDR quá giờ 3 lượt liền trên CI (máy dev đo 16 nguồn đều ≤ 8 giây) mà nhật ký không cho biết vì sao —
  nay bài kiểm in chữ đang hiện trên trang khi quá giờ, bước "Nhật ký máy chủ khi trượt" lọc riêng dòng EUDR / lỗi / 429.

## [1.27.0] — 2026-12-16

### Mới — "Các bước mua an toàn — theo đúng thứ tự" ở ô kiểm tin rao (đợt G4)
- Kiểm tin rao nay kết thúc bằng **danh sách việc phải làm, xếp đúng thứ tự**: xem sổ gốc → tra quy hoạch → hỏi văn phòng đăng
  ký đất đai → xem tận nơi → đặt cọc có điều kiện hoàn cọc → công chứng → nộp thuế phí, sang tên.
- **Bước thêm theo đúng tin đang kiểm** (gắn nhãn "thêm vì tin này"): tin nhắc vi bằng / giấy tay / chưa có sổ / góp vốn → "chờ
  có sổ đứng tên người bán — chưa đặt cọc"; sổ chung → "có văn bản đồng ý của đồng sở hữu hoặc tách thửa trước"; đất nông nghiệp
  → "hỏi có được chuyển lên đất ở, ước tiền sử dụng đất"; đang thế chấp ngân hàng → "người bán giải chấp" (trước công chứng);
  tranh chấp / kê biên → "chờ giải quyết xong, có văn bản" (trước đặt cọc — rà mã PR #106); câu "không
  ngập / cao ráo" trái số đo radar → "hỏi hàng xóm về mùa lũ, xem lại lịch sử nước radar" (trước đặt cọc); tin giục cọc → bước
  đặt cọc nhắc "đừng để bị giục bỏ qua các bước trên".
- Thứ tự là **sắp xếp tô-pô** (Kahn, hàng đợi ưu tiên — bước từ rủi ro mức cao lên trước khi cùng sẵn sàng) trên đồ thị "bước
  này phải sau bước nào"; đồ thị có vòng báo lỗi ngay (`services/buy_steps.py`). Không thay luật sư/công chứng viên; không vào hồ
  sơ ký số.
- Gọt: khối "Giấy tờ" không còn lặp câu "Không thấy cụm từ rủi ro…" (dòng tóm tắt chỉ để trình đọc màn hình đọc khi không có gì).
- Sửa (kiểm production v1.26 ngày 16/12): tiêu đề đội ở `/thuc-dia` in "636.547 km" kiểu máy — đọc như 636 nghìn km; nay số kiểu
  Việt "636,55 km" (cả cận dưới, độ lệch điểm tập kết, bảng so thuật toán).
- Bài kiểm `tests/test_cac_buoc_mua_dat.py`: 300 đồ thị ngẫu nhiên không vòng, bắt vòng, thứ tự từng ca rủi ro, gắn vào kiểm tin.
  Bản đồ công nghệ: Topological Sort → đang dùng (202 / 158 / 45 / 8).

## [1.26.0] — 2026-12-15

### Mới — Chia đội thực địa đều tải `/thuc-dia` (đợt G3)
- Trước đây kế hoạch thực địa chia đội bằng cách cắt cây khung (Kruskal) — gom thửa gần nhau nhưng có thể **dồn 10 thửa cho một
  đội, 1 thửa cho đội kia**. Nay có lựa chọn **"Đều tải — mỗi đội số thửa ngang nhau"** (mặc định trên trang): mỗi đội tối đa
  ⌈n/K⌉ thửa, giao thửa sao cho tổng quãng từ điểm tập kết tới thửa nhỏ nhất — **luồng chi phí nhỏ nhất**, đường tăng luồng rẻ
  nhất tìm bằng **Bellman-Ford**; lặp giao thửa ↔ tính lại điểm tập kết (Weiszfeld/PSO) tới khi cách giao không đổi.
- **Bán kính tối đa mỗi đội (km, tuỳ chọn)**: **luồng cực đại Dinic** cho số thửa giao được nhiều nhất; trang báo riêng thửa NGOÀI
  TẦM mọi đội và thửa trong tầm nhưng các đội gần đã đủ — gợi ý thêm đội hoặc nới bán kính.
- Bảng so hai cách chia: số thửa mỗi đội và tổng quãng thửa → điểm tập kết. Ghi thẳng cái giá: chia đều thường làm tổng quãng
  dài hơn (ca mẫu: 10/1/1 → 4/4/4, 40,2 → 117,7 km) — đổi lại không đội nào ôm hết việc.
- API `POST /api/field/plan` nhận thêm `split` ("nearest" | "balanced") và `max_km`; mặc định giữ cách cũ cho người gọi API sẵn có.
- `services/flow.py` (Dinic + luồng chi phí nhỏ nhất, thuần Python, số nguyên mét → tất định). Bài kiểm: đồ thị CLRS (luồng 23),
  khớp vét cạn trên 150 ca ngẫu nhiên, ca lệch tải, bán kính, API. Bản đồ công nghệ: Ford-Fulkerson/Dinic, Bellman-Ford → đang
  dùng (201 / 159 / 45 / 8).

## [1.25.0] — 2026-12-15

### Mới — "Giấy tờ: chữ trong tin nói gì" ở ô kiểm tin rao (đợt G2)
- Vệ tinh không đọc được sổ đỏ, nhưng **chữ trong tin rao thường tự nói ra rủi ro pháp lý**. Kiểm tin rao nay dò một lượt 92 cụm
  từ chia 9 nhóm: mua bán bằng **vi bằng**, **giấy tay**, **chưa có sổ / đang làm sổ**, **góp vốn / phân lô tự phát** (mức cao);
  **sổ chung / chưa tách sổ**, **đất nông nghiệp / chưa lên thổ cư** (kể cả mã CLN, HNK), **nằm trong quy hoạch / lộ giới /
  hành lang**, **đang thế chấp / tranh chấp** (cần hỏi rõ); **bán gấp / cọc giữ chỗ** (lưu ý). Mỗi nhóm hiện đoạn trích nguyên
  văn từ tin, vì sao đáng để ý và **tự kiểm thế nào** (xem sổ gốc, công chứng, văn phòng đăng ký đất đai, cổng quy hoạch chính
  thức — nút cổng quy hoạch hiện luôn khi tin nhắc quy hoạch / đất nông nghiệp / góp vốn).
- Câu phủ định ("không dính quy hoạch", "không tranh chấp") và "sổ riêng, pháp lý sạch, công chứng ngay" tách riêng thành **lời
  cam kết của người bán — hãy tự kiểm**, không tính là rủi ro mà cũng không tính là bằng chứng.
- "Chưa / hỗ trợ / cần giải chấp" là đang thế chấp; "đã giải chấp" là lời cam kết; "chưa lên thổ được" không bị tách nửa sau
  thành cam kết (rà mã PR #104). Không nhầm chữ trùng khi bỏ dấu: "kế biển" (sát biển) ≠ "kê biên"; "lộ giới 13m" (bề rộng đường) không tính, chỉ tính khi
  đất NẰM TRONG / DÍNH / VƯỚNG / phải LÙI lộ giới; cụm từ dính liền chữ khác không tính.
- Mỗi nhóm kèm **tỉ lệ nhắc tới trong 247 438 tin rao đất công khai** (bộ tinixai/vietnam-real-estates, đã dùng cho cổng GĐ3):
  vi bằng 0,05%, giấy tay 0,05%, chưa có sổ 0,21%, góp vốn/phân lô 0,18%, sổ chung 0,21%, đất nông nghiệp 1,15%, quy hoạch/lộ
  giới 0,17%, thế chấp/tranh chấp 0,18%, giục cọc 7,8%; 31% tin có lời cam kết giấy tờ sạch. Chữ tin không lưu, không chép vào repo.
- Dò bằng **Aho-Corasick** tự cài (`services/textsearch.py`); bảng đo `ops/string_arena.py` chạy thêm **KMP, Boyer-Moore, thuật
  toán Z, Rabin-Karp** và `str.find` trên mẫu 2 000 tin thật: cả 6 cách ra đúng cùng 1 058 chỗ khớp. Qua 2 lần đo, thứ tự các
  cách Python thuần giữ nguyên — Aho-Corasick (0,29–0,50 ms/tin) < Boyer-Moore < KMP < Z < Rabin-Karp (88–117 ms/tin); ghi thẳng:
  `str.find` (viết bằng C) cùng cỡ Aho-Corasick, lúc nhanh hơn lúc chậm hơn tuỳ tải máy. Aho-Corasick một lượt cho mọi cụm, không
  tăng theo số cụm từ.
- Không kết luận người bán gian dối, không thay luật sư/công chứng viên; không vào hồ sơ ký số. Bản đồ công nghệ: Aho-Corasick,
  KMP, Boyer-Moore, Z-Algorithm, Rabin-Karp → **đang dùng** (199 / 161 / 45 / 8).

## [1.24.0] — 2026-12-15

### Mới — Bản đồ tương đồng đất Việt Nam `/kham-pha` (đợt G1: áp tiếp các mục "không dùng" của file full upgrade theo hướng mới)
- **1 098 điểm đất đã đo nước phủ bằng radar Sentinel-1, xếp theo độ giống nhau nhìn từ vệ tinh**: biểu đồ chấm (UMAP trên 64 đặc
  trưng AlphaEarth 2025), tô theo cụm hoặc theo "radar từng thấy nước"; rê chuột xem huyện/tỉnh + số đợt nước, bấm chấm để giữ và
  **mở thửa đó**. Chú giải + bảng số liệu đi kèm, không đọc bằng màu một mình.
- **7 nhóm đất máy tự chia** (HDBSCAN trên UMAP 10 chiều; số đợt nước KHÔNG dùng khi chia): từ đồi núi Tây Bắc 4,4% từng có nước
  tới đồng bằng thấp An Giang–Đồng Tháp–Kiên Giang 94,7%. Bấm tên cụm để lọc biểu đồ và xem danh sách điểm (mở thẳng trang thửa).
  Kiểm chéo bằng OPTICS: 18 cụm nhỏ, độ khớp ARI 0,28 — trang ghi thẳng "nhóm lớn có thật, ranh giới cụm chỉ tương đối".
- **Luật địa hình dữ liệu tự tìm ra** (FP-Growth, ngưỡng 2%; Apriori chạy đối chiếu ra đúng 1 503 tập mục): chỉ dùng thứ người
  dùng tự đối chiếu được — độ cao, độ dốc, cách sông/biển, vĩ độ — vd "36/40 điểm thấp dưới 2 m ở phía Nam từng có nước (90%),
  gấp 4,0 lần mức chung 22,4%"; 6 luật "chưa thấy nước lần nào".
- **Một trục địa hình tách nơi từng có nước** (LDA trên 5 số địa hình): độ chính xác cân bằng 73,1% ± 2,5 qua 5 lần chia (đoán mò
  50%), tỉ lệ có nước dọc trục 2,4% → 94,1%, trọng số có chú thích đa cộng tuyến; ghi rõ trục KHÔNG dùng để chấm thửa.
- Từ trang thửa: khối **"Nơi giống thửa này"** có lối "Xem những nơi này trên bản đồ tương đồng đất" (`/kham-pha?lat=&lon=`) —
  khoanh 8 nơi giống nhất và nói đa số thuộc cụm nào, cụm đó từng có nước bao nhiêu. Lối vào thêm ở trang chủ (vai HTX–xuất khẩu),
  `/du-lieu`, `/he-thong`, bảng lệnh Ctrl K, sitemap, bài kiểm a11y.
- Dựng bằng `ops/similarity_map.py` (umap-learn, scikit-learn, mlxtend — chạy lúc dựng, máy chủ không cài) từ kho đóng băng
  analog_v1; tệp `frontend/public/data/ban-do-tuong-dong.json` mang SHA-256 nguồn. Bài kiểm `tests/test_ban_do_tuong_dong.py`
  đếm lại từng luật từ kho, khớp toạ độ + nhãn nước 1 098 điểm, số đếm từng cụm.
- Bản đồ công nghệ: UMAP, HDBSCAN, OPTICS, LDA, Apriori, FP-Growth → **đang dùng** (194 đang dùng / 166 không dùng / 45 nền tảng
  / 8 kế hoạch). Là phân tích mô tả — không vào điểm rủi ro của thửa nào.

## [1.23.0] — 2026-12-15

### Mới — dùng được ngoài đời thật
- **"Kết luận này có đúng với thực tế không?"** — dưới 4 loại kết luận ở trang thửa (nước phủ, loại đất & lớp phủ, lịch vụ lúa,
  câu đầu hồ sơ): người ở đó bấm Đúng / Sai / Không chắc, sai thì ghi vì sao. Cần đăng nhập (một người một câu mỗi thửa, bấm lại
  = sửa), công khai chỉ số đếm (`/api/verdict/check`, `/checks`, `/stats`; bảng `verdict_checks`, xoá theo tài khoản).
  Trang **/mo-hinh** có mục "Người dùng thật đối chiếu với thực tế" — tách khỏi kiểm định đăng ký trước, tỉ lệ đúng chỉ hiện từ
  10 câu đúng/sai.
- **Mở thửa là có số ngay**: hồ sơ thửa đọc qua lớp đệm của trang web (`GET /api/passport/at`) — thửa đã có ai xem gần đây hiện
  ngay cả khi máy chủ miễn phí đang ngủ; thêm nữa trình duyệt nhớ bản lần trước bạn xem, hiện ngay kèm giờ "Đang hiện số liệu lúc
  … — đang cập nhật…", có bản mới thì tự thay (`lib/lastKnown.ts`, tối đa 30 thửa).
- **Bắt đầu theo vai trò** ở trang chủ: nông dân / người mua đất / ngân hàng–bảo hiểm / hợp tác xã–xuất khẩu — mỗi vai đi thẳng
  tới 3 trang của mình.

### Sửa (kiểm Chrome 15/12 bằng tài khoản người dùng, đọc radar cho 4 thửa mẫu)
- **Danh mục / Hôm nay ghi "0 đợt" ở nơi radar không nhìn thấy nước**: Bảo Lộc (nhà cửa 84,7% khung đo), Mỹ Xuyên (98,7%) hiện
  "Lịch sử ngập radar: 0 đợt" / "radar chưa thấy nước phủ thửa" trong khi trang thửa nói đúng "vệ tinh KHÔNG kết luận được" —
  dễ đọc thành "không ngập". Nay tóm tắt mang cờ radar mù (đọc WorldCover CHỈ từ bộ nhớ đệm, không gọi mạng) và ghi
  "không kết luận được — nhà cửa chiếm …% khung đo"; có đợt thì ghi "ít nhất N đợt … radar còn bỏ sót".
- Câu "nhà cửa chiếm 79.3% khung đo" (radar mù giữa nhà) → "79,3%" (thửa Hội An).
- **Báo cáo thẩm định `/bao-cao`**: đầu báo cáo ghi tên xã/phường + tỉnh (OpenStreetMap) thay vì chỉ toạ độ; số đo kiểu Việt
  ("0,1°", "54,4 km" — trước "0.1°", "54.4 km"); khoảng ảnh radar d/m/yyyy (trước "2017-01-04 đến 2026-12-02").

## [1.22.0] — 2026-12-15

### Mới — Phòng dữ liệu `/du-lieu` (đợt D, đợt cuối của file full upgrade)
- **Tự hỏi dữ liệu của TerraTwin bằng SQL, ngay trong trình duyệt** — DuckDB-WASM 1.32 (bản "eh", tự host ở `/duckdb/`, chép từ
  node_modules lúc cài như onnxruntime; CSP không mở CDN). Câu truy vấn không gửi về máy chủ.
- Phần mở rộng **parquet** và **json** của DuckDB (bản wasm không nhúng sẵn) cũng tự host ở `/duckdb/ext/v1.4.3/wasm_eh/`: tải
  lúc cài và **kiểm SHA-256 ghim** trong `scripts/copy-duckdb.mjs`. Thử trên bản xem trước Vercel: tải thẳng từ extensions.duckdb.org
  hỏng, và nạp 4 bảng song song làm hỏng cả phiên → nay nạp phần mở rộng trước, nạp bảng lần lượt; lỗi từng bảng hiện rõ.
  Đã thử trên bản xem trước: 4 bảng nạp đủ (1.098 / 49 / 26 / 413 dòng), câu mẫu chạy 120–270 ms.
- **5 bảng dữ liệu thật**: `diem_radar` — 1 098 điểm đã đo nước phủ bằng radar Sentinel-1 2017→2025 (tệp Parquet tĩnh 38 KB dựng
  bằng `ops/build_radar_parquet.py` từ kho đóng băng analog_v1, SHA-256 nguồn + tệp ghi trong `diem-radar-1098.json`); `so_lu` —
  sổ lũ công khai; `mo_hinh` — thẻ mô hình, kể cả mô hình trượt; `cong_nghe` — bản đồ 413 công nghệ; `thua_cua_toi` — thửa đã lưu
  (khi đăng nhập, chỉ nằm trong trình duyệt).
- **8 câu hỏi mẫu một chạm**: tỉnh radar thấy nước phủ nhiều nhất, đất càng thấp càng hay ngập (dưới 2 m: 88,1 % điểm từng có
  nước; 2–5 m: 54,1 %), gần sông, sổ lũ theo năm / theo tỉnh, mô hình đạt–trượt, công nghệ theo phần, điểm radar gần nhất với từng
  thửa của tôi (nối hai bảng, khoảng cách Haversine).
- Bảng kết quả + biểu đồ cột tự vẽ khi kết quả có một cột chữ và một cột số; **tải CSV** (BOM UTF-8 cho Excel) và **tải Parquet**
  (`COPY … TO` ngay trong trình duyệt, nén zstd). Mỗi bảng mở ra xem cột, kiểu, mô tả tiếng Việt.
- Bản đồ công nghệ: **DuckDB → đang dùng** (188 dùng / 172 không dùng). Máy chủ vẫn một PostgreSQL.

### Sửa
- `/he-thong`: lúc máy chủ đang thức dậy, ô mô hình ghi "0 đạt · 0 đang thử · 0 trượt" ~30 giây → nay ghi "đang tải…".
- `/chi-so-bao-hiem`: Nghị định 346/2026/NĐ-CP nay kèm nguồn (VnEconomy — hiệu lực 20/10/2026; VietnamPlus — chỉ số viễn thám).

## [1.21.2] — 2026-12-14

### Sửa (kiểm Chrome sau khi 1.21.1 lên)
- Dòng tin báo ở Lịch sử nước và ở dải Tua lại trên trang thửa còn in ngày đăng bài kiểu máy ("Mekong ASEAN 2024-09-15") →
  d/m/yyyy ("15/9/2024"; tiếng Anh "15 Sep 2024").
- Đã kiểm trên production (1.21.1): /so-sanh 0 ngày ISO ("27/7/2017", "12/9/2024"); trang thửa "gần nhất 1/10/2025".

## [1.21.1] — 2026-12-14

### Sửa (kiểm Chrome sau khi 1.21.0 lên)
- **Ngày ISO "2024-09-12" còn sót ở 13 chỗ hiển thị** → d/m/yyyy (tiếng Anh "12 Sep 2024"): ngày chụp ảnh vệ tinh trên trang
  thửa, câu "gần nhất …" và "Ảnh radar ngày …" ở Lịch sử nước, dòng thời gian nước trang So sánh, bản đồ ẩm, Tương lai,
  Câu chuyện Huế, báo cáo `/bao-cao`, hồ sơ công khai `/h/…`, khoảng số liệu `/chi-so-bao-hiem`, bảng lịch sử mô hình
  `/eudr`, ngày huấn luyện mô hình rừng/vườn, `/gan-nhan`.
- `dmy()` nhận ngày rỗng → "" (trước in "undefined" nếu thiếu ngày).
- Đã kiểm trên production: `/he-thong` ghi 1.21.0 · e7b7eb9 khoảng 5 phút sau khi lên (trước: gần 1 giờ); `/so-sanh` cột chỉ
  có toạ độ hiện "Phường Thuận Hoá, Huế", số "0,5 km", "54,4 km".

## [1.21.0] — 2026-12-14

### Sửa (rà bằng Chrome, tài khoản người dùng)
- **`/so-sanh`**: số kiểu máy ("0.5 km", "54.4 km", "0.1°") → kiểu Việt; ngày "2024-09-12" → d/m/yyyy (`lib/vnTime.viStr`);
  cột chỉ có toạ độ (thửa dán vào) hiện **tên xã/phường + tỉnh** (OpenStreetMap, `/api/place/at`).
- **`/chi-so-bao-hiem`**: bảng kết quả — ngày đợt nước, ngày mưa d/m/yyyy, lượng mưa 3 ngày dấu phẩy.
- **`/he-thong` ghi phiên bản cũ** ("1.19.0" gần một giờ sau khi 1.20.0 lên): số liệu hệ thống lưu trong CSDL dưới khoá cố
  định nên sống qua các lần triển khai → khoá kèm phiên bản + commit, phiên bản / commit luôn lấy lúc chạy.
- Đã rà `/eudr`, `/danh-muc`: không còn số dấu chấm hay ngày ISO.

## [1.20.0] — 2026-12-14

### Sửa — số, ngày, giờ kiểu Việt
- **Vì sao**: kiểm Chrome 14/12 — cùng một trang có "mưa tổng 24.1 mm", "NDVI 0.3236 → 0.199", "cao 3.0 m" (dấu chấm thập
  phân), ngày máy "2026-12-10" cạnh "1/10/2025"; nhật ký thửa ghi **giờ UTC** ("Từ 07/12 13:13" lúc 20:13 ở Việt Nam) và giờ
  sự kiện theo múi giờ của máy người xem.
- `textfix.vi_text` / `vi_if` (chỉ khi trả tiếng Việt): số thập phân kèm đơn vị (mm, m, km, ha, dB, °C, °, %, ngày, giờ) và
  khoảng số ("1580,2–1700,4 mm") → dấu phẩy; số ngay sau chỉ số (NDVI, NDMI, NDWI, EVI, AUC, chỉ số, "3 mô hình:") → dấu phẩy;
  ngày ISO đứng riêng → d/m/yyyy. Không đụng toạ độ, số phiên bản, ngày giờ ISO đầy đủ, đường dẫn. Áp cho: câu cảnh báo (mọi
  nơi dùng `alert_text`), tóm tắt + từng sự kiện nhật ký thửa, dòng đầu sổ tay thửa (`passport._CACHE_V` 5 → 6), việc trong
  "Hôm nay", chuỗi số khối Khí hậu 2050. Rào chắn trợ lý vốn đọc "4,2" = "4.2" nên không che nhầm.
- **Giờ Việt Nam**: tóm tắt nhật ký ("Từ dd/mm HH:MM") đổi UTC → UTC+7; giờ sự kiện nhật ký trên giao diện theo
  `Asia/Ho_Chi_Minh` (`lib/vnTime.ts`); ngày từng đợt nước ở khối Lịch sử nước viết d/m/yyyy.

## [1.19.0] — 2026-12-14

### Thay đổi — "Hôm nay" thành bảng điều khiển (`/hom-nay`, người đã lưu thửa)
- **Vì sao**: kiểm Chrome 14/12 — trang chỉ hiện 4 thửa đầu, mỗi thửa một khối nhật ký dài (đọc như sổ ghi chép), thửa thứ 5
  trở đi phải sang trang khác.
- **Mới** (`components/TodayBoard.tsx`, một lượt `/api/plots/dashboard` — cùng nguồn với `/danh-muc`): 4 ô số (thửa đang canh ·
  đang có cảnh báo · radar từng thấy nước · việc chờ); **bản đồ vệ tinh mọi thửa** tô theo mức cảnh báo (bấm chấm mở bảng điều
  khiển thửa) + cột **"Cần chú ý"**; **lưới thẻ TẤT CẢ thửa** (nặng trước) với mức, câu cảnh báo, nước radar đếm theo mùa như sổ
  tay thửa; nhật ký từng thửa gập lại, bấm mới tải.
- **Giờ Việt Nam**: ngày và câu chào tính theo `Asia/Ho_Chi_Minh`, không theo múi giờ của máy (kiểm: máy đặt −07:00 nên 8 giờ
  sáng thứ Hai hiện "Chủ nhật 13/12, chào buổi tối").
- Bản đồ danh mục (`/hom-nay`, `/danh-muc`): cuộn chuột cuộn trang, phóng bằng Ctrl/⌘ + cuộn.

## [1.18.0] — 2026-12-14

### Thêm — Tua lại 2017 → nay trên bản đồ thửa
- Nút **"Tua lại 2017 → nay · N đợt nước"** dưới ảnh vệ tinh của bảng điều khiển thửa: chạy qua từng đợt nước radar đã ghi,
  mỗi đợt phủ **ảnh radar Sentinel-1 thật của ngày ướt nhất** (xám) + **mặt nạ nước** (xanh, VV < −18 dB) lên bản đồ lớn —
  cùng cách chọn cảnh "sau" của So sánh radar trước – sau. Phát / dừng / đợt trước–sau; dải thời gian có chấm từng đợt (đậm
  = trong mùa lũ, nhạt = ngoài mùa), bấm chấm để nhảy; chú thích ngày, mức phủ, trong/ngoài mùa và tin báo trùng đợt (nếu có).
  Mỗi cảnh gọi `/api/water/scene` một lần, nhớ lại khi chiếu vòng sau.

### Sửa (kiểm v1.17.0 trên production)
- **Tên nơi**: trên Render, Photon không trả lời → đầu trang hiện "Ninh Thuận (ranh 2020)" (tỉnh đã sáp nhập); Photon còn
  theo `Accept-Language: vi,en` trả tên tiếng Anh ("Khanh Hoa province"). Nay **Nominatim** (tra theo ranh hành chính chứa
  điểm, tiếng Việt) là nguồn chính — "Xã Tuệ Tĩnh, Hải Phòng", "Châu Đốc, An Giang" — Photon `lang=default` dự phòng, ranh 2020
  cuối cùng có ghi "… cũ". Đệm khoá mới (bản cũ ghi sai không còn dùng).
- **Bố cục**: bản đồ cao bằng cột ô số (hết khoảng trống dưới bản đồ), ô thứ tư trải hết hàng; bản đồ tự vẽ lại khi khung đổi cỡ.

## [1.17.0] — 2026-12-14

### Thay đổi — Sổ tay thửa thành bảng điều khiển (`/plot/…`)
- **Vì sao**: kiểm bằng Chrome 14/12 (tài khoản người dùng) — trang thửa là một cột chữ dài ~5 500 px, mở ra chỉ thấy toạ độ, đọc
  như một cuốn nhật ký; chủ dự án: "chưa đỉnh cao".
- **Màn đầu mới** (`components/PlotDashboard.tsx`): tên thửa đã lưu hoặc tên xã/phường + tỉnh sau sáp nhập (OpenStreetMap, mới:
  `GET /api/place/at`, đệm 30 ngày, hỏng thì lùi về ranh huyện 2020); câu kết luận = câu lời thường máy chủ viết cho lịch sử
  nước (không tự bịa), tô màu theo mức; **ảnh vệ tinh lớn của chính thửa** với khung đo radar 200 × 200 m và lớp "vùng giống
  thửa" AlphaEarth bật/tắt (`components/PlotHeroMap.tsx`); **4 ô**: nước phủ (radar, đo thật — dải năm, chỉ số ngập đo thật),
  nơi giống (AlphaEarth), địa hình, khí hậu 2050 — bấm ô nào mở thẻ đó.
- **Hàng hành động**: Kiểm tin rao bán · Thêm vào so sánh · Chia sẻ · Rủi ro 7 ngày tới.
- **Chi tiết chia thẻ** thay cho cuộn dài: Nước · Đất & địa hình · Nơi giống · Khí hậu & hiểm hoạ · Kiểm tin rao · Vì sao tin
  được. Thẻ ghi vào `#hash` để chia sẻ đúng thẻ; `?xac-nhan=1` vẫn mở thẻ Nước. Mọi khối vẫn tự tải như trước và phát số lên
  bảng điều khiển (lib/plotFacts); Nơi giống chỉ tải khi mở thẻ (tốn một lượt hạn mức).
- Ngày trong bảng 10 năm hiểm hoạ viết kiểu Việt (d/m/yyyy); số địa hình dấu phẩy thập phân.

## [1.16.2] — 2026-12-14

### Sửa (kiểm bằng Chrome trên production, tài khoản người dùng)
- **Bản đồ "Quanh thửa" của khối Nơi giống thửa này không có lớp độ giống** — chỉ thấy ảnh vệ tinh. MapLibre tải ảnh `data:`
  bằng fetch và CSP `connect-src` chặn ("AJAXError: Failed to fetch"). Không nới CSP: nạp ảnh qua `<img>` (img-src vốn cho
  `data:`), vẽ lên canvas, dùng nguồn `canvas` của MapLibre — không còn yêu cầu mạng nào.
- **Cuộn chuột qua bản đồ bị kẹt** (bản đồ phóng to thay vì cuộn trang): bật cử chỉ hợp tác — phóng bằng Ctrl/⌘ + cuộn hoặc
  nút +/−, điện thoại dùng hai ngón; lời nhắc tiếng Việt.

## [1.16.1] — 2026-12-14

### Sửa
- Dòng đầu sổ tay thửa vẫn ghi câu cũ ("5 lần … 2025-10-01") sau khi v1.16.0 lên production: hồ sơ thửa lưu đệm 30 ngày theo
  khoá phiên bản → tăng khoá (`passport._CACHE_V` 4 → 5) để câu đếm theo mùa, ngày kiểu Việt hiện ngay. Kiểm lại trên production.
- Câu chỉ báo "Nơi giống thửa này": "AUC 0.909" → "AUC 0,909" (dấu phẩy thập phân kiểu Việt).

## [1.16.0] — 2026-12-14

### Thêm — Nơi giống thửa này (trang thửa + trang đầu)
- **Phương pháp so sánh của thẩm định đất, bằng vectơ vệ tinh**: với mỗi thửa, tìm trong 1 098 điểm ngẫu nhiên toàn
  quốc đã đo nước phủ bằng radar Sentinel-1 2017–2025 (bộ khả năng ngập v1–v3) **8 nơi có vectơ AlphaEarth cả năm 2025 giống thửa
  nhất** (tìm chính xác) — mỗi nơi kèm số đợt nước phủ ĐÃ ĐO ở chính nơi đó; đối chiếu với **8 điểm đo gần nhất** (cây KD
  trên toạ độ cầu 3 chiều): gần chưa chắc đã giống. Tỉnh đã sáp nhập ghi "… cũ"; huyện theo ranh 2020.
- **Bản đồ độ giống quanh thửa** (±1,2 km, mỗi điểm ảnh 10 m): cosine giữa vectơ của thửa với từng điểm ảnh, phủ lên ảnh vệ tinh;
  chuyển khung "Quanh thửa" / "Cả nước". `GET /api/analogs`, tính hạn mức như một lượt quét, nhớ đệm 30 ngày.
- **Đăng ký trước khi tải dữ liệu** (giao thức `analog_v1_protocol.json`, commit 499ce2c): cùng cách chia tỉnh và cùng cổng với mô
  hình độ cao v3. Kho vectơ đóng băng và commit (0e85ee7) trước khi chấm. **Kết quả: ĐẠT cổng** — AUC 0,909 trên 13 tỉnh giữ riêng (≥ 0,75), kỹ năng Brier 0,485 (> 0), k = 40 chọn bằng kiểm định chéo theo tỉnh → khối hiện câu "X trong 40 nơi giống nhất từng có nước phủ" như chỉ báo PHỤ.
- Đối chiếu (không thuộc cổng): mô hình độ cao đang chạy AUC 0,820 trên cùng điểm; chênh AUC
  (so sánh − độ cao) 0,088, KTC 95 % [0,019;
  0,160]; láng giềng theo địa hình 0,822, theo vị trí
  0,728.
- **Bảng đo chỉ mục vectơ** trên 35 136 vectơ AlphaEarth thật (`/mo-hinh`): vét cạn, cây KD, cây Ball, cây VP, HNSW, IVF-Flat,
  IVF-PQ — tự cài bằng numpy (`services/vindex.py`), đo recall@10, thời gian truy vấn, thời gian dựng, byte / vectơ. HNSW
  recall@10 1,000, 5,35 ms / truy vấn, 364 byte / vectơ; IVF-PQ recall@10 0,644, 3,27 ms / truy vấn, 20 byte / vectơ. Phát hiện: ở 64 chiều mọi cây chính xác (KD, Ball, VP) CHẬM hơn vét cạn (lời
  nguyền số chiều) → sản phẩm tìm 64 chiều bằng vét cạn (0,65 ms trên 1 098 vectơ, cùng kết quả với cây Ball đã ghi trong giao
  thức — ghi là chỗ lệch giao thức), giữ cây KD cho toạ độ 3 chiều.
- Rà mã PR #91 (CodeAnt): bước chấm ghim mã băm kết quả v3 (13 tỉnh kiểm tra + mô hình độ cao) và dừng nếu kết quả đã có
  (giao thức chỉ cho chạy một lần) — không đổi kết quả đã chạy.
- Bản đồ công nghệ: 6 mục chuyển sang **đang dùng** (cây KD trong sản phẩm; cây Ball trong phần chấm; cây VP, HNSW, IVF-Flat, IVF-PQ
  trong bảng đo)
  — 187 đang dùng, 173 không dùng kèm lý do.

## [1.15.0] — 2026-12-13

### Thêm — Bảng đấu dự báo mưa tháng (`/mo-hinh`)
- **Đăng ký trước khi tải dữ liệu** (giao thức `rain_forecast_v1_protocol.json`, commit 375f78f, 11/12/2026): 9 mô hình chuỗi thời
  gian — ARIMA, SARIMA, SARIMAX + ENSO Niño 3.4, Holt-Winters, Prophet, RNN, LSTM, Bi-LSTM, GRU — dự báo tổng mưa tháng tới (và 3
  tháng tới) ở 17 điểm mẫu, so với **trung bình khí hậu** của chính tháng đó. Chọn ứng viên trên 2016–2020, chấm cổng trên 2021–2025.
- **Dữ liệu**: mưa ngày ERA5 (Open-Meteo Archive) 1991–2025 × 17 điểm, cộng theo tháng — 0 tháng thiếu; Niño 3.4 từ NOAA PSL. Tải
  theo khúc 7 năm qua nhiều phiên vì hạn mức miễn phí; **đóng băng và commit (18f3f99) trước khi chạy mô hình nào**.
- **Kết quả: TRƯỢT cổng — không mô hình nào thắng trung bình khí hậu.** Ứng viên chọn trên kiểm định là ARIMA (kỹ năng −0,005);
  trên 2021–2025 sai số 70,7 mm so với 66,0 mm của khí hậu, KTC 95 % của chênh MAE [−8,1; −1,2] mm — tệ hơn có ý nghĩa. Mạng nơ-ron
  tệ hơn 17–21 %, Holt-Winters 14 %, "cùng tháng năm trước" 34 %. Sản phẩm không thay đổi; bảng đầy đủ trên thẻ mô hình. Bài học:
  dự báo mưa tháng ở Việt Nam cần mô hình khí hậu vật lý (ECMWF SEAS5…), mô hình thống kê thuần không hơn trung bình nhiều năm.
- Trước lần chạy thật, chạy thử mã trên **chuỗi giả lập** (`RFC_DRYRUN`) bắt được lỗi cắt mảng ENSO cho bước dự báo SARIMAX ở cuối
  chuỗi — sửa trước khi chạy, không đổi mô hình; chạy theo từng điểm / giai đoạn, lưu phần đã xong (kết quả không đổi).
- Bài kiểm `test_bang_dau_du_bao_mua.py` ghim mã băm giao thức + dữ liệu đóng băng, kiểm cổng và ứng viên từ số, thẻ mô hình khớp.
- Bản đồ công nghệ: 9 mục chuyển sang **đang dùng** — ghi rõ "trong bảng đấu, trượt, sản phẩm không dùng" — 181 đang dùng,
  179 không dùng kèm lý do.

### Sửa theo rà mã tự động (4 nhận xét CodeAnt trên PR #90)
- **Đính chính đánh giá**: giai đoạn kiểm định và kiểm tra dùng chung 2 điểm gốc (10–11/2020); ở mạng nơ-ron, dự báo kiểm định tại 2
  điểm đó bị mô hình học cho giai đoạn kiểm tra (đã thấy dữ liệu đến 12/2020) ghi đè — rò rỉ 2/60 tháng kiểm định, theo hướng có lợi
  cho mạng nơ-ron. Sửa (dự báo lưu theo giai đoạn), chạy lại 4 mạng nơ-ron và tổng hợp: kỹ năng kiểm định đổi nhẹ (LSTM −0,085 →
  −0,094; RNN, Bi-LSTM, GRU lệch ≤ 0,002), kiểm tra không đổi, **ứng viên (ARIMA) và kết luận TRƯỢT không đổi**. Ghi trong kết quả.
- Chạy thử (`RFC_DRYRUN`) bị chặn nếu trỏ vào dữ liệu / kết quả / bộ nhớ đệm thật; tệp lưu dở ghi nguyên tử (tệp tạm rồi đổi tên).
- Bảng xếp hạng trên `/mo-hinh` cuộn ngang được bằng bàn phím (vùng có nhãn, nhận tiêu điểm).

## [1.14.0] — 2026-12-13

### Thêm — Phiếu thực địa ngoại tuyến (`/thuc-dia`)
Ngoài ruộng hay mất sóng: trước đây bấm trả lời khi không có mạng là báo lỗi, câu trả lời mất.
- **Hàng đợi trên máy** (`lib/fieldOutbox.ts`): mỗi câu trả lời mang **dấu thời gian Lamport** và **đồng hồ vector** {máy: số lần
  sửa}; lưu trong trình duyệt, sống qua tải lại trang; có sóng thì tự gửi (khi trả lời, khi mạng trở lại, nút "Đồng bộ ngay").
- **Đồng bộ ở máy chủ** (`POST /api/field/sync`, `services/field_sync.py`, bảng `field_entries`): bản tới sau theo nhân quả thì
  thay, bản cũ gửi lại bị bỏ; hai người cùng đội trả lời **đồng thời** khác nhau → giữ bản (Lamport, máy) lớn hơn để mọi máy hội
  tụ, **và ghi xung đột kèm cả hai câu trả lời** — trang báo để người xem quyết, không ghi đè im lặng. Bản thắng ghi sang xác nhận
  đợt nước / quan sát thực địa sẵn có (đi qua đúng kiểm tra của các endpoint đó).
- Câu "không ngập" ở ca đối chứng nay lưu trên máy chủ (phiếu đồng bộ) thay vì chỉ trên máy.
- `field_entries` nằm trong danh sách dữ liệu của người dùng (xuất dữ liệu + xoá tài khoản).
- Bài kiểm: so sánh / gộp đồng hồ vector, đồng bộ – gửi lại – xung đột – gỡ xung đột theo nhân quả, mục sai bị từ chối
  (`test_dong_bo_thuc_dia.py`); hàng đợi giữ mục ghi trong lúc lô đang gửi (`scripts/test-field-outbox.mjs`).
- Bản đồ công nghệ: Lamport Timestamps + Vector Clocks chuyển sang **đang dùng** — 172 đang dùng, 188 không dùng kèm lý do.

### Sửa theo rà mã tự động (CodeAnt trên PR #89)
- **Hàng đợi tách theo tài khoản** (trường `sub` của token): người A đăng xuất, người B đăng nhập trên cùng máy thì câu trả lời còn
  chờ của A không bị gửi dưới tài khoản B; đổi tài khoản giữa lúc đồng bộ thì bỏ kết quả lượt đó.
- Hai tab cùng máy: mã máy = máy + tab, hàng đợi đọc/ghi thẳng bộ nhớ trình duyệt mỗi lần; máy chủ gặp đồng hồ vector trùng mà giá
  trị khác thì ghi xung đột (trước bị coi là bản cũ, câu trả lời sau mất im lặng).
- Ca đối chứng giữ **đúng một** quan sát cho mỗi mục phiếu: sửa ngày hay đổi sang "không ngập" thì gỡ quan sát cũ (và ca kiểm mùa lũ
  gắn với nó) — không để sự thật mặt đất cũ còn hiệu lực.
- Đồng bộ kéo về câu trả lời từ máy / tab khác → phiếu đang mở hiện đúng câu trả lời và đánh dấu "đã hỏi".
- Không sửa: cờ `--experimental-strip-types` của các script kiểm frontend cần Node ≥ 22.6 trong khi `engines` ghi `22.x` — có sẵn
  từ trước ở mọi script kiểm, chỉ ảnh hưởng máy lập trình; đổi `engines` có thể làm Vercel chọn sai bản Node khi dựng.

## [1.13.0] — 2026-12-11

### Thêm — Triển khai tại chỗ (`/tai-cho`)
Cho ngân hàng, bảo hiểm, cơ quan quản lý muốn chạy TerraTwin trong hạ tầng của mình.
- **Helm chart** `deploy/helm/terratwin`: backend + frontend (chạy bằng người dùng thường, bỏ mọi đặc quyền Linux), Service,
  **HorizontalPodAutoscaler** giãn backend 2–6 bản sao theo CPU, **PodDisruptionBudget**, Ingress tuỳ chọn, **LLM nội bộ Ollama**
  tuỳ chọn (kèm Job kéo mô hình) — trợ lý hỏi đáp không gửi câu hỏi ra nhà cung cấp ngoài.
- **Khoá phân tán cho việc định kỳ** (`services/leader_lock.py`): khoá tư vấn PostgreSQL — nhiều bản sao thì chỉ bản giữ khoá
  chạy rà soát radar / thử lại mỗi lượt (không quét trùng, không gọi nguồn ngoài N lần); tiến trình chết → PostgreSQL tự nhả
  khoá. Chạy cả trên production; bài kiểm trên PostgreSQL thật trong CI.
- `docker compose --profile llm-local`: thêm Ollama một máy. Dockerfile backend cài driver PostgreSQL (tuỳ chọn) và chạy bằng
  uid 10001; Dockerfile frontend nhận `NEXT_PUBLIC_API` lúc dựng, chạy bằng `node`. Render không dùng Dockerfile — production
  không đổi.
- CI thêm job **"Triển khai tại chỗ — Helm + Compose"**: `helm lint --strict`, `helm template` 3 bộ giá trị, `kubeconform -strict`
  (Kubernetes 1.30), `docker compose config` hai profile. Nói đúng mức: chưa chạy thử trên cụm Kubernetes thật của khách hàng.
- `deploy/README.md` + trang `/tai-cho`; lối vào từ cổng nhà phát triển và bảng lệnh.
- Bản đồ công nghệ: 5 mục chuyển sang **đang dùng** (Kubernetes, Helm, tự giãn HPA, khoá phân tán, Ollama) — 170 đang dùng,
  190 không dùng kèm lý do.

### Sửa theo rà mã tự động (3 nhận xét CodeAnt trên PR #88)
- **Lỗi có sẵn**: `TERRATWIN_LLM_PROVIDER=ollama` bị `llm.py` loại thẳng, và máy chủ LLM không khoá chỉ được nhận khi gốc URL chứa
  "localhost" — trợ lý im lặng không dùng LLM nội bộ dù tài liệu nói có. Nay nhận các tên openai-compatible (ollama, groq…), Ollama
  không cần khoá kể cả khi gốc URL là tên dịch vụ nội bộ; bài kiểm `test_llm_ollama.py`.
- Helm: kiểm "còn sống" bằng `/api/version` (rẻ), `/api/health` chỉ cho "sẵn sàng" — kiểm phụ chậm không còn làm Kubernetes khởi
  động lại máy đang sống.
- Docker Compose: LLM nội bộ chuyển sang tệp phủ `docker-compose.llm-local.yml` đặt sẵn biến `TERRATWIN_LLM_*` cho backend (profile
  cũ chỉ chạy Ollama, backend không dùng); CI kiểm backend nhận đúng biến.

### Đăng ký trước — bảng đấu dự báo mưa tháng
- Giao thức `backend/data/eval/rain_forecast_v1_protocol.json` (commit 375f78f) đẩy lên TRƯỚC khi tải dữ liệu. Dữ liệu ERA5 17
  điểm × 35 năm đang tải theo khúc để nằm dưới hạn mức miễn phí của Open-Meteo (≈ 15 500 lượt tính phí > 10 000 / ngày) —
  kết quả sẽ phát hành ở bản sau.

## [1.12.0] — 2026-12-11

### Thêm — Bảng đấu 17 mô hình học máy (`/mo-hinh`)
- **Giao thức đăng ký trước** (`backend/data/eval/model_arena_v1_protocol.json`, commit 178eb2b — đẩy lên TRƯỚC khi chạy): cùng dữ
  liệu và cách chia của khả năng ngập v3 (872 điểm huấn luyện, 122 điểm kiểm tra ở 13 tỉnh giữ riêng), 5 đặc trưng địa hình +
  vùng kinh tế – xã hội; chọn MỘT ứng viên bằng kiểm định chéo nhóm theo tỉnh trên tập huấn luyện; cổng: AUC ≥ cơ sở + 0,02,
  cận dưới KTC 95 % của ΔAUC (bootstrap ghép cặp 2000) > 0, Brier không tệ hơn.
- **17 mô hình thách đấu** logistic 1 biến đang chạy: logistic 5 biến, đa thức bậc 2, Lasso, ElasticNet, Naive Bayes, KNN, SVM RBF,
  cây CART, Random Forest, Extra Trees, AdaBoost, Gradient Boosting, XGBoost, LightGBM, CatBoost, bỏ phiếu mềm, xếp chồng.
  Thí nghiệm phụ: 4 cách mã hoá vùng (one-hot, target, tần suất, băm đặc trưng), 3 cách chuẩn hoá cho KNN (z, Min-Max, Robust),
  soát dữ liệu bằng LOF + One-Class SVM.
- **Kết quả: TRƯỢT cổng.** Ứng viên chọn bằng kiểm định chéo là Random Forest (AUC kiểm định chéo 0,887) — trên tỉnh giữ riêng
  0,825 so với 0,820 của logistic 1 biến, KTC 95 % của ΔAUC [−0,030; +0,042]. Sản phẩm giữ logistic 1 biến. Bảng xếp hạng đầy
  đủ công bố trên thẻ mô hình (logistic đa thức đứng đầu điểm kiểm tra 0,836 nhưng không phải ứng viên chọn trước — không đổi
  luật sau khi xem kết quả). Lần chạy đầu dừng sau 3 mô hình vì scikit-learn 1.10 bỏ tham số `penalty`; sửa cú pháp tương đương,
  chạy lại toàn bộ một lần — ghi trong kết quả.
- `ops/model_arena.py` + `ops/requirements-arena.txt` (chạy ngoài máy chủ, không thêm thư viện vào máy chủ); bài kiểm
  `test_bang_dau_mo_hinh.py` soát kết quả trong CI: giao thức không bị sửa sau khi chạy (SHA-256), cổng tính đúng từ số, ứng viên
  đúng là mô hình kiểm định chéo cao nhất, thẻ mô hình khớp.
- Bản đồ công nghệ: 23 mục chuyển sang **đang dùng** — ghi rõ "trong bảng đấu, cổng trượt, không chạy trên sản phẩm" — 165 đang
  dùng, 195 không dùng kèm lý do.

### Sửa theo rà mã tự động (4 nhận xét CodeAnt trên PR #87)
- **Đính chính ngày**: các ngày 12–15/12/2026 ghi trong CHANGELOG (1.7.0 → 1.12.0), bản đồ công nghệ và chú thích mã là ghi sai
  (tự tăng nhầm qua các đợt) — sửa về ngày thật theo git: 1.7.0–1.10.0 ngày 10/12/2026, 1.11.0–1.12.0 ngày 11/12/2026 (UTC).
  Trường "registered" của giao thức bảng đấu cũng sai nhưng KHÔNG sửa tệp (giữ mã băm đã chạy) — đính chính ghi trong kết quả và
  thẻ mô hình: giao thức commit 178eb2b lúc 04:52 UTC, lần chạy 05:05 UTC.
- Bài kiểm ghim mã băm + commit của giao thức; script dừng nếu giao thức có sửa chưa commit hoặc khác bản đã commit.
- Phân tích bổ sung (không dùng cho cổng): bootstrap theo cụm 13 tỉnh — KTC 95 % của ΔAUC [−0,040; +0,040], cùng kết luận.

## [1.11.0] — 2026-12-11

### Thêm — Rủi ro tương quan của danh mục (`/danh-muc`)
Câu hỏi số một của công ty bảo hiểm: thửa nào ngập cùng nhau (một trận lũ đánh nhiều hợp đồng một lúc).
- **Mạng ngập cùng nhau trên bản đồ**: cạnh nối hai thửa có đợt nước trong cùng năm (trọng số Jaccard, chỉ trên năm cả hai
  cùng có ảnh, ≥ 3 năm chung). **Louvain** tìm nhóm rủi ro (modularity), **PageRank** chỉ thửa trung tâm, **phân cụm phổ**
  (trị riêng Laplace, số nhóm theo khoảng trống trị riêng) đối chiếu — trang nói rõ hai cách chia trùng hay lệch. Bảng nhóm:
  năm ≥ 2 thửa cùng có nước, năm tệ nhất của nhóm.
- **Năm sau có ngập tiếp không**: chuỗi Markov 2 trạng thái gộp danh mục, xác suất chuyển là hậu nghiệm Beta có khoảng tin cậy
  90 %; xác suất năm sau của từng thửa theo năm gần nhất.
- **Chế độ nước theo tháng**: PCA và t-SNE chiếu véc-tơ 12 tháng của các thửa; 4 thuật toán phân cụm (K-Means lô nhỏ, GMM,
  phân cấp gộp, phổ) × k = 2…5 so bằng silhouette, lấy cách tốt nhất; hồ sơ 12 tháng của từng kiểu; NMF tách các "mùa nước".
- Thuật toán **tự cài bằng numpy** (`services/ml_lite.py`) vì máy chủ 512 MB không gánh scikit-learn + scipy; 12 bài kiểm tính
  chất (PCA, t-SNE tách cụm, 4 phân cụm khôi phục cụm, trị riêng λ₁ = 0 + khoảng trống, NMF khôi phục, Louvain + modularity,
  PageRank, API đầu–cuối). `GET /api/plots/risk-network` (`services/risk_network.py`) — chỉ đọc lịch sử nước đã có.
- Màu nhóm: bảng màu phân loại đã chạy bộ kiểm (mù màu kề nhau ≥ 9, cả nền sáng/tối), 4 nhóm đông nhất có màu, còn lại xám —
  không lặp vòng; mọi màu kèm nhãn chữ và bảng số.
- Bản đồ công nghệ: 11 mục chuyển sang **đang dùng** (PageRank, Louvain, Markov, trị riêng, NMF, PCA, t-SNE, K-Means lô nhỏ,
  phân cấp gộp, GMM, phân cụm phổ) — 142 đang dùng, 218 không dùng kèm lý do.

### Sửa theo rà mã tự động (4 nhận xét CodeAnt trên PR #86)
- Laplace chuẩn hoá: thửa đứng riêng có trị riêng 0 (định nghĩa Chung) — khoảng trống trị riêng không còn chọn thiếu nhóm.
- Đợt nước vắt qua năm mới tính cho cả hai năm trong mạng và chuỗi Markov.
- Bản đồ mạng dựng lại khi bất kỳ toạ độ / cạnh / nhóm nào đổi; báo rõ khi danh mục quá 100 thửa chỉ phân tích 100 thửa đầu.

## [1.10.0] — 2026-12-10

### Thêm — Thực địa thông minh (`/thuc-dia`)
Vá điểm yếu lớn nhất (thực địa 0/30): lập kế hoạch đi hỏi tận ruộng để có sự thật mặt đất cho radar.
- **Chọn thửa cần hỏi** từ lịch sử nước đã có (không chạy radar): mỗi đợt nước 1–5 năm gần nhất chưa xác nhận, và **ca đối
  chứng** (thửa radar không thấy đợt nào — đo cả bỏ sót). Thửa radar không nhìn thấy (đô thị, tán cây, mặt nước) bị loại.
  Tầng: mức phủ × trong / ngoài / chưa rõ mùa lũ. Hậu nghiệm Bayes Beta(1 + radar sai, 1 + radar đúng) theo tầng, đếm từ xác
  nhận đã có. Hai chế độ: **ước lượng** (lấy mẫu phân tầng, phân bổ Neyman — số đo không thiên lệch) và **săn lỗi** (Thompson
  Sampling — dồn vào nhóm dễ sai, ghi rõ không dùng để báo độ chính xác).
- **Lộ trình**: chia đội bằng Kruskal (cắt K−1 cạnh dài nhất của cây khung), điểm tập kết bằng Weiszfeld kiểm chéo PSO, và 6 bộ
  giải TSP chạy thật trên cùng ma trận — nhánh và cận (chính xác ≤ 10 điểm, cận dưới Prim), cây khung ×2, láng giềng gần + 2-opt,
  luyện kim mô phỏng, di truyền, đàn kiến; bảng so sánh độ dài + thời gian; công bố cận dưới và khoảng cách tối đa tới tối ưu.
  Ngân sách vòng lặp cố định → cùng hạt giống ra cùng kế hoạch; 60 điểm ≈ 2 giây.
- **Bản đồ lộ trình** (mỗi đội một màu, điểm dừng đánh số, điểm tập kết ★), **tải GPX** cho ứng dụng bản đồ điện thoại, phiếu
  CSV, nút chỉ đường.
- **Phiếu tại ruộng**: mỗi điểm dừng một máy trạng thái (chưa tới → đã tới → đã hỏi / không tới được); câu trả lời ghi vào xác
  nhận đợt nước (`/api/water/confirm`) và quan sát thực địa (`/api/observations`) sẵn có — lần lập sau hậu nghiệm cập nhật.
- `POST /api/field/plan` (`services/field_campaign.py`, `services/route_opt.py`); 15 bài kiểm (nhánh và cận khớp vét cạn, Kruskal
  = Prim, 2-xấp xỉ, Weiszfeld khớp PSO, Neyman, Thompson lặp lại được, máy trạng thái, API).
- Bản đồ công nghệ: 12 mục chuyển sang **đang dùng** vì có mã chạy thật + bài kiểm (DFS, Prim/Kruskal, quay lui, nhánh và cận,
  luyện kim, di truyền, PSO, đàn kiến, định lý Bayes, bandit nhiều tay, Thompson Sampling, máy trạng thái) — 131 đang dùng,
  229 không dùng kèm lý do.

### Sửa theo rà mã tự động (2 nhận xét trên PR #85)
- Màu đội tách khỏi tệp bản đồ — trang không còn kéo MapLibre vào gói đầu dù bản đồ nạp động.
- Bản đồ lộ trình chỉ dựng lại khi hình lộ trình đổi; đánh dấu "đã hỏi" chỉ đổi marker (không mất góc nhìn, không tải lại ảnh).

## [1.9.0] — 2026-12-10

### Thêm
- **Bản đồ tần suất chi trả** trong mục "Cả danh mục của bạn" (`/chi-so-bao-hiem`): mỗi thửa một chấm trên ảnh vệ tinh — đỏ
  chạm ngưỡng ≥ 1/3 số mùa, cam có mùa chạm, xanh chưa mùa nào chạm, xám chưa thử ngược được; viền xanh khi có mùa chỉ chạm nhờ
  đợt trùng đầu vụ. Bấm chấm mở thửa. **Xuất CSV theo thửa** (mùa quan sát, mùa chạm, tần suất, chi trả kỳ vọng) và **theo mùa**
  (thửa chạm ngưỡng, tiền phải chi) để gửi công ty bảo hiểm.
- **Lịch nước theo tháng của cả danh mục** (`/danh-muc`): mỗi thửa một hàng, 12 cột tháng — số năm tháng đó radar thấy nước /
  số năm có ảnh; hàng tổng "% thửa-năm có nước" và 3 tháng cả danh mục hay có nước nhất. Thửa đô thị, dưới tán cây, mặt nước
  ghi rõ lý do, không vẽ thành khô; xuất CSV. `GET /api/plots/month-board` (`services/month_board.py`) — chỉ đọc lịch sử nước đã
  có, lớp phủ đất đọc mới tối đa 10 thửa mỗi lượt.
- **Mưa trung bình theo tháng** (tái phân tích ERA5 / ERA5-Land qua Open-Meteo, chế độ best match) ngay dưới lịch nước theo
  tháng của từng thửa — cột đậm là mùa lũ của điểm, để so tháng mưa lớn với tháng radar thấy nước. Lấy từ số mưa mùa lũ đã tính
  sẵn (`flood_season.monthly_mm`), không gọi thêm; thửa chưa có đợt nước cũng hiện nếu số mưa đã lưu (`rain_monthly`).
- `lib/csv.ts` dùng chung cho các nút xuất CSV (chặn công thức Excel, BOM UTF-8) + bài kiểm `test-csv.mjs`.

### Sửa theo rà mã tự động (11 nhận xét trên PR #84)
- Đăng xuất hay đổi tài khoản ở thẻ trình duyệt khác cũng xoá kết quả cả danh mục đang mở.
- WorldCover đọc lỗi: thửa ghi "chưa có lớp phủ đất" thay vì bị đếm như thửa thường (đô thị có thể bị tính là khô) — áp cho cả
  bảo hiểm cả danh mục, lịch tháng cả danh mục và bảng lịch vụ (`water_history.landcover_ready`).
- CSV bảo hiểm kèm điều khoản đã chạy trên mỗi dòng (mức phủ, số lần, tháng, bỏ đợt đầu vụ, số tiền, số thửa); CSV lịch tháng
  tách hai cột số mỗi tháng (ô "1/2" bị Excel đổi thành ngày).
- Bản đồ: không dựng lại mỗi lần trang vẽ lại; vùng chạm 28 px cho mỗi chấm; danh sách thửa dạng liên kết cho bàn phím và trình
  đọc màn hình.
- Lịch tháng cả danh mục: chưa quan sát được thửa nào thì không nói "chưa thấy nước"; màu ô đạt độ tương phản 4,5:1.

## [1.8.0] — 2026-12-10

### Thêm
- **Lịch nước theo tháng** trong lịch sử nước của mỗi thửa: lưới năm × 12 tháng từ chuỗi radar đã đọc — ô đậm là tháng có cảnh
  nằm trong một đợt nước, ô gạch là tháng không có ảnh (chưa quan sát, không phải khô); hàng cuối "mấy năm có nước / mấy năm
  quan sát" và dòng tóm tắt 3 tháng hay có nước nhất. Cùng các đợt nước đã có, không thêm phép đo. `lib/monthGrid.ts` + bài kiểm.
- **Thử ngược chỉ số bảo hiểm cho cả danh mục** (`/chi-so-bao-hiem`, mục "Cả danh mục của bạn"): cùng ngưỡng cho mọi thửa đã lưu
  có lịch sử radar — mỗi mùa bao nhiêu thửa chạm ngưỡng, tiền phải chi, **năm tệ nhất** (chỉ xét mùa ≥ một nửa số thửa quan sát
  được), chi trả kỳ vọng mỗi năm, số thửa chỉ chạm ngưỡng nhờ đợt trùng đầu vụ. `GET /api/plots/index-portfolio` — chỉ đọc lịch
  sử nước đã có (trần 100 thửa).
- **"Đang chạy lúc này" trên trang đầu**: lượt đọc cảnh radar, số đường API, số bài kiểm thử, số bài trong sổ lũ — đếm từ máy chủ
  đang chạy; chưa tải được thì không hiện (không bày số giả).

### Sửa theo rà mã tự động (14 nhận xét trên PR #83)
- Cả danh mục: kết quả xoá khi đổi ngưỡng hoặc đổi tài khoản, trả lời của lượt cũ bị bỏ; số tiền sai báo lỗi; chế độ mưa ở
  trên chưa áp dụng cho cả danh mục thì nói thẳng; ghi ngưỡng đã chạy; mọi thửa không thử ngược được có lý do (chưa đọc radar,
  radar không nhìn thấy, chưa có mùa lũ, chưa có lớp phủ đất, dưới 3 mùa, quá 100 thửa).
- Thửa khô chưa có mùa lũ đã lưu không còn bị bỏ qua lặng lẽ (ghi "chưa có mùa lũ — chọn tháng bảo hiểm"); mùa gộp theo năm
  bắt đầu khi mỗi thửa dùng mùa lũ riêng; chi trả kỳ vọng từ tỉ lệ chưa làm tròn; số thửa "chỉ chạm nhờ đợt đầu vụ" lấy từ
  bộ đếm của chỉ số; câu truy vấn có trần 100 thửa.
- Lớp phủ đất WorldCover: cả danh mục và bảng lịch vụ chỉ đọc mới tối đa 10 thửa mỗi lượt (`landuse.cached_raw`), quá thì
  ghi rõ — một lượt không còn gọi ra ngoài hàng trăm lần.
- Lịch nước theo tháng: lịch sử một năm cũng có lưới; tháng chỉ có ảnh đọc lỗi tách khỏi tháng không có ảnh.
- Trang đầu: số lượt đọc radar ghi rõ gồm cả lượt không ra số đo.

## [1.7.0] — 2026-12-10

### Thêm
- **Bản đồ kết quả thẩm định hàng loạt** (`/batch`, kể cả kết quả mẫu cho khách): mọi thửa của lượt thẩm định trên ảnh vệ
  tinh, tô theo mức rủi ro, viền xanh khi từng có đợt mưa vượt ngưỡng lũ trong 10 năm; bấm chấm để mở thửa.
- **Bảng lịch vụ lúa của cả danh mục** (trong `/danh-muc`, cho hợp tác xã / hồ sơ MRV): mỗi thửa một hàng, mỗi năm một cột —
  số lần nước mặt ruộng đầu vụ radar thấy; ô gạch cho năm ảnh thưa; thửa chưa đọc radar, khu đô thị, dưới tán cây, không phải
  ruộng đều ghi rõ lý do; xuất CSV có dòng ghi chú "cận dưới". `GET /api/plots/rice-calendar` — chỉ đọc lịch sử nước đã có,
  không khởi chạy radar (trần 100 thửa).
- **Dòng thời gian nước radar** ở `/so-sanh`: 2–4 thửa đặt cạnh nhau theo năm, mỗi chấm là một đợt nước tô theo mức phủ;
  thửa chưa đọc radar là ô gạch chéo, không vẽ thành "không có nước". Chỉ đọc bộ nhớ đệm.

### Sửa theo rà mã tự động (17 nhận xét trên PR #82)
- Bảng lịch vụ: ruộng chưa dựng được lịch vụ (ít ảnh, nền radar tối) không còn bị ghi nhầm "không phải ruộng"; chỉ đọc các lớp
  cần (đô thị, tán cây, mặt nước, ruộng) thay vì chú giải đầy đủ từng thửa; CSV không còn dòng ghi chú trước tiêu đề, thêm cột
  độ phủ ảnh từng năm (đủ / thưa / năm dở); năm ảnh thưa có dấu † (in được); nút làm mới.
- Dòng thời gian nước: đọc lại khi trang So sánh biết thêm thửa đã đọc radar; năm ngoài khoảng radar đã đọc là "chưa quan
  sát" (ô gạch), không phải năm khô; năm có trên 4 đợt hiện "+N"; lỗi tải thì báo; bảng có vai trò và chữ đọc cho trình đọc
  màn hình.
- Bản đồ kết quả thẩm định: thửa thẩm định lỗi vẫn hiện (xám); không dựng lại bản đồ mỗi lần trang vẽ lại; bản in báo cáo
  không còn ô bản đồ trống.

## [1.6.0] — 2026-12-10

### Thêm
- **So sánh radar trước – sau một đợt nước**: mỗi đợt trong lịch sử nước có nút mở hai bản đồ ảnh radar Sentinel-1 chồng
  nhau — trái là cảnh KHÔ gần nhất trước đợt (cách ≥ 5 ngày, trong 120 ngày), phải là cảnh ướt nhất của đợt; kéo thanh để
  so, bật/tắt lớp nước (xanh: VV < −18 dB), kéo hoặc phóng một bên thì bên kia theo. Chỉ dùng chuỗi radar đã đọc; không có
  cảnh khô thì không hiện nút (không bịa cặp so sánh). `lib/radarCompare.ts` + bài kiểm.
- **Bản đồ sổ lũ công khai** `/ban-do-lu`: 49 bài báo ghi ngập trên bản đồ Việt Nam — ranh huyện 2020 tô theo năm, lọc theo
  năm / tỉnh, bấm vùng hoặc dòng để đọc tóm tắt và mở bài gốc, biểu đồ số bài theo năm. Dữ liệu từ OGC API – Features của
  chính TerraTwin; ghi rõ đây là bằng chứng báo chí, không phải bản đồ vùng ngập đo được.
- **In / lưu PDF báo cáo danh mục** ở `/danh-muc`: bản in nền trắng có tiêu đề, giờ in, chỉ số, biểu đồ năm, cụm và bảng từng
  thửa (bản đồ WebGL không in được nên ẩn).
- Lối vào bản đồ sổ lũ ở trang đầu và ô tìm nhanh; bước E2E cho `/ban-do-lu`.

### Sửa
- CHANGELOG 1.5.0: bỏ dòng còn nhắc nút "quét lại toàn bộ" (đã bỏ khi sửa theo rà mã) và ký hiệu CR hiển thị sai.

### Sửa theo rà mã tự động (14 nhận xét trên PR #81)
- Ba bản đồ mới (danh mục, so sánh radar, sổ lũ) gọi `trackReady` — thiếu thì bật/tắt lớp nước, tô bài đã chọn không chạy
  sau lần nạp đầu; hai bản đồ so sánh luôn chồng khít (CSS thắng quy tắc của thư viện bản đồ).
- Cảnh "trước" không được nằm trong bất kỳ đợt nước nào bộ dò đã ghi; cảnh "sau" là ngày quyết định mức phủ cao nhất của đợt.
- Ô ảnh radar tải lỗi thì báo rõ (chỗ trống chỉ là ảnh nền quang học, không phải radar).
- Bản đồ sổ lũ: bấm chỗ nhiều bài chồng nhau hiện HẾT các bài; ghi nguồn ranh huyện (geoBoundaries ADM2 2020, CC BY 3.0 IGO);
  đếm riêng bài có ranh huyện; lọc theo tỉnh thì nói rõ bài nhiều tỉnh tô cả tỉnh khác.
- In báo cáo danh mục: giờ in là lúc bấm in; danh sách cụm không bị cắt khi in.

## [1.5.0] — 2026-12-09

### Thêm
- **Bảng điều khiển danh mục** `/danh-muc` cho ngân hàng, bảo hiểm, hợp tác xã: bản đồ ảnh vệ tinh mọi thửa đã lưu, tô màu
  theo mức cảnh báo của lượt rà soát gần nhất (viền xanh khi radar từng thấy nước); ô chỉ số (thửa, % đang cảnh báo, điểm
  trung bình, thửa radar từng thấy nước, mã định danh đã khai); **năm nào nhiều thửa cùng có nước radar** (rủi ro tương quan
  — một trận lũ đánh nhiều thửa); cụm thửa gần nhau (DBSCAN); bảng từng thửa, xuất CSV. Mở TỨC THÌ từ
  dữ liệu đã có (`GET /api/plots/dashboard`), không quét lại 18 mô-đun khi mở trang.
- **Trung tâm hệ thống** `/he-thong`: số liệu SỐNG của phần phía sau, đếm lúc mở trang — 289 đường API (đếm từ OpenAPI của
  chính ứng dụng), 18 mô-đun và nguồn dữ liệu của từng mô-đun, 23 mô hình & quy tắc kèm kết quả kiểm định (kể cả cái trượt),
  lượt đọc cảnh radar đã lưu, hồ sơ ký số, số bài kiểm thử tự động, công cụ MCP, sơ đồ luồng dữ liệu 5 bước, vận hành lúc
  này (nguồn dự phòng, mô hình ngôn ngữ, bộ nhớ máy chủ). `GET /api/system/inventory` — chỉ số tổng, không dữ liệu riêng,
  không đếm tài khoản.
- Mục "Hệ thống" trên thanh điều hướng (máy tính); lối vào bảng điều khiển từ danh mục thửa, trang đầu và ô tìm nhanh;
  bước E2E kiểm trang hệ thống (đường API > 200).

### Sửa theo rà mã tự động (19 nhận xét trên PR #80)
- Bảng điều khiển: đăng xuất / đổi tài khoản thì xoá danh mục cũ ngay; cảnh báo quá 48 giờ không còn tính là đang cảnh báo
  (cùng quy tắc với cảnh báo hiện hành); thửa đã rà soát mà không có cảnh báo hiện "an toàn" thay vì "chưa rà soát"; nói
  "trong cùng năm" thay vì "cùng lúc"; đợt nước vắt qua năm mới tính cả năm sau; bỏ nút "quét lại toàn bộ" (quét xem không
  cập nhật bảng — gây hiểu nhầm); danh mục trên 500 thửa không xét cụm trên trang; CSV bọc cả ký tự về đầu dòng (CR).
- Kiểm kê hệ thống: chỉ trả những số trang hiển thị (bỏ số đếm nội bộ); mục bộ nhớ đệm hết hạn không tính; truy vấn lỗi
  trả "—" chứ không phải số 0 giả; làm mới nền dùng phiên CSDL riêng.
- Trang hệ thống: nhãn mô hình theo kết quả kiểm định ("đạt / trượt kiểm định"), không khẳng định "đang chạy"; mỗi nguồn số
  liệu hiện ngay khi về; E2E chờ số về rồi mới chấm; bài E2E trang đầu đếm 6 mục điều hướng.

## [1.4.0] — 2026-12-09

### Thêm
- **Đổi tên thửa đã lưu** (`PATCH /api/plots/{id}/name`, ô "Tên thửa" trong danh mục thửa): chỉ đổi tên, không đụng điểm,
  hạng, giờ chấm, mã định danh. Trước đây muốn đổi tên phải lưu lại cùng toạ độ, việc đó ghi giờ chấm thành "vừa chấm" —
  nói sai về độ mới của điểm số.

### Sửa
- Tên 10 thửa trong tài khoản chủ dự án còn đuôi "(Claude chọn)" do một phiên kiểm thử trước lưu vào — chữ đã bỏ khỏi mã
  nguồn từ trước nhưng còn trong dữ liệu đã lưu. Bỏ đuôi đó bằng chức năng đổi tên mới (không đổi điểm, giờ chấm).

## [1.3.0] — 2026-12-09

### Thêm
- **Chỉ số mưa chạy tức thì, không cần radar:** chế độ "chỉ mưa" ở `/chi-so-bao-hiem` trả kết quả ngay ở bất kỳ điểm nào có số
  liệu mưa — không xếp việc đọc ảnh radar (vài phút), không trừ hạn mức radar. Đo thật ở Thoại Sơn (An Giang), tháng 7–11:
  2/11 mùa chạm ngưỡng (2021, 2023), ngưỡng tự đặt 100,7 mm; mùa 10–1: 2/10 (2020–21, 2023–24). Bảng tự ẩn cột radar và ghi
  rõ là chỉ số đứng một mình.

### Sửa theo rà mã tự động (PR #78)
- Chế độ "chỉ mưa" độc lập hẳn với radar: không bị cắt theo mùa radar khi thửa đã có lịch sử, không bị chặn khi radar tắt;
  để trống tháng thì dùng mùa lũ của điểm (cùng bản ERA5, không tốn thêm lượt).
- Mỗi lượt tính có thể tải 10 năm số liệu mưa từ nguồn dùng chung → tính vào hạn mức thao tác nặng theo IP / tài khoản.
- Ngưỡng mưa tự đặt chỉ dùng các mùa nằm trọn trong 2016–2025 (mùa 10/2025–1/2026 không còn lấy mưa 2026); tháng phải đủ
  mọi ngày; tổng 3 ngày phải cùng một mùa (hợp đồng cả năm không cộng mưa 31/12 sang năm sau); nhập ngưỡng tay không cần
  5 mùa nền. Trang ghi "số liệu mưa" thay vì "radar" cho khoảng ngày của chỉ số đứng một mình.

## [1.2.0] — 2026-12-09

### Thêm
- **Chỉ số thứ hai — mưa** cho công cụ bảo hiểm `/chi-so-bao-hiem`: tổng mưa 3 ngày lớn nhất trong tháng bảo hiểm (ERA5 tại
  điểm, dùng chung bản lớp mùa lũ đã đọc), ngưỡng mặc định ≈ 5 năm mới vượt một lần; bảng khớp nhau giữa radar và mưa từng
  năm; chọn cách chi trả: chỉ radar, chỉ mưa, **cả hai cùng năm** (ít chi sai) hoặc **một trong hai** (ít bỏ sót). Đo thật ở
  Thoại Sơn (An Giang), tháng 7–11, với cách đếm mùa đã sửa (chỉ mùa radar quan sát đủ): radar chạm ngưỡng 2/8 mùa (2020,
  2025 — cả hai trùng lần nước mặt ruộng đầu vụ), mưa 1/8 (2021), **không mùa nào cả hai cùng báo** — đúng loại rủi ro cơ sở
  khách bảo hiểm cần thấy. (Bản nháp trước khi sửa cách đếm ghi "3 năm / 2 năm" — đã đính chính 9/12/2026.) Mưa **không** dùng để kết luận đợt nước nào là lũ: quy tắc đó đã trượt kiểm định đăng ký trước 17/10/2026.
- **Máy chủ MCP** thêm 2 công cụ chỉ đọc cho trợ lý AI của ngân hàng, bảo hiểm: `rice_calendar` và `flood_index_backtest`.
- Nút **"Dùng ruộng lúa mẫu"** trên trang bảo hiểm; ruộng mẫu Thoại Sơn được hâm sẵn radar cùng các thửa demo.
- Tài liệu `/nha-phat-trien`: thêm các đường dẫn chỉ số bảo hiểm, CSV lịch vụ, mã định danh địa điểm.
- Quét trợ năng axe hằng ngày thêm trang `/chi-so-bao-hiem` (đã chạy thử trên bản thật: 0 lỗi, cả giao diện sáng và tối).

### Sửa
- **Thửa demo có thể trống đúng lúc khách mở.** Kiểm trên bản thật 9/12/2026: lượt cron 18:27 UTC ghi thửa mẫu Tuệ Tĩnh "đã có",
  vài giờ sau bản lưu (hạn 6 ngày) hết hạn — vì cron GitHub chạy thưa hơn lịch (8–18 giờ/lần thay vì 6). Nay bản lưu cũ quá
  3 ngày là đọc lại ngay (chỉ tốn các cảnh radar mới), còn dư 3 ngày cho cron trễ.
- Máy chủ MCP báo đúng số phiên bản ứng dụng (trước đây ghi cứng 1.0.0).

### Sửa theo rà mã tự động (37 nhận xét của Qodo và CodeAnt trên PR #76, #77, đã đọc và sửa từng điểm đúng)
- **Chỉ số bảo hiểm đếm sai mẫu số:** năm chỉ được tính khi MỌI tháng bảo hiểm có ảnh radar đọc được, và bỏ tháng của
  cảnh cuối (còn dở). Trước đây 2026 (ảnh mới tới 21/11) vẫn được tính đủ tháng 11.
- **Mùa vắt qua năm mới** (vd tháng 10–1 ở miền Trung) nay đếm là MỘT mùa, nhãn "2024–25"; trước đây bị tách làm hai năm.
- **Lời cảnh báo "trùng đầu vụ" nói đúng mức bằng chứng:** lịch vụ dựng từ cùng ảnh radar nên sự trùng không chứng minh là
  nước tưới — chỉ cho thấy radar không tách được lũ với nước cho vào ruộng. Câu cho người mua giữ cả hai khả năng.
  Mùa có cả đợt trùng và đợt không trùng đầu vụ không còn bị đếm là "chỉ nhờ đợt trùng".
- **Lịch vụ lúa:** cảnh phải tụt ≥ 3 dB so với nền của chính thửa (như bộ dò lịch sử nước), bỏ qua khung có mặt nước
  thường xuyên; năm có khoảng trống ảnh > 30 ngày cũng ghi "ảnh thưa"; CSV ghi cảnh báo HAI chiều (lọt đầu vụ VÀ đầu vụ giả).
- **Khung đo có mặt nước thường xuyên** không còn ra "0 năm chạm ngưỡng" (không diễn giải được) mà báo rõ.
- **Mưa:** tổng 3 ngày phải nằm trọn trong tháng bảo hiểm; tháng nền phải đủ ngày; ngưỡng tự đặt ghi rõ là trong mẫu; ghi
  đúng nguồn (ERA5 / ERA5-Land, best match); chế độ chỉ radar không chờ tải mưa; chế độ chỉ mưa có lời giải thích rủi ro
  cơ sở riêng.
- **Mã định danh:** chỉ nhận chữ số ASCII; CSV ghi nhóm 4 số (Excel không làm mất số 0 đầu) kèm cột nguồn "user_declared";
  OGC API thêm `location_code_source`.
- **Trang bảo hiểm:** báo lý do khi radar không dựng được lịch sử; xoá kết quả cũ khi chạy lại, ghi toạ độ trên kết quả, khoá
  ô nhập khi đang chạy; không giữ tháng của thửa trước; chỉ nhận số đúng dạng (không còn "1e6" thành 16 đồng, "10.29x" thành
  10.29); bỏ nhãn "≈ n×6–12 ngày" (radar đếm số lần thấy nước, không đo được số ngày ngập); toạ độ gửi nguyên để khớp đúng
  ô nhớ đệm; có trong ô tìm nhanh (Ctrl+K).
- Làm mới thửa demo mà còn cảnh lỗi mạng thì giữ bản lưu đầy đủ, không ghi đè bằng bản thiếu ảnh; MCP từ chối `true` làm số.

## [1.1.0] — 2026-12-08

Bản nâng cấp sau đợt tra cứu công nghệ và chính sách mới năm 2026 (Sentinel-1C/1D, NISAR, Đề án 1 triệu ha lúa, Nghị định
346/2026 về bảo hiểm chỉ số viễn thám, Nghị định 326/2026 về mã định danh địa điểm). Mọi con số dưới đây đo trên ảnh radar
thật, kể cả những con số làm tính năng mới trông kém đi.

### Thêm
- **Lịch vụ lúa đo bằng radar** (`services/rice_calendar.py`): lần cho nước đầu vụ của đúng một thửa ruộng mỗi năm từ 2017,
  cùng chuỗi radar với lịch sử nước (không đọc thêm ảnh); tải CSV cho hồ sơ đo đạc – báo cáo – thẩm định (MRV) của đề án
  1 triệu ha lúa. Đo thật ở Thoại Sơn (An Giang): thấy đúng nhịp ba vụ tháng 4, 7–8, 11–12 trong các năm ảnh dày. Ghi rõ
  là **cận dưới** (các năm 2022–2025 chỉ còn một vệ tinh, 12 ngày một lần chụp, nên lọt nhiều đầu vụ), và **không** kiểm được
  tưới ngập – khô xen kẽ giữa vụ (radar băng C bị thân lúa lấn át; vệ tinh băng L NISAR mới làm được — đưa vào lộ trình).
- **Chỉ số ngập viễn thám cho bảo hiểm** (`/chi-so-bao-hiem`, `services/flood_index.py`): chọn ngưỡng (mức phủ, số lần
  chụp, tháng bảo hiểm, số tiền) → số năm sẽ chi trả từ 2017, khoảng tin cậy 95% Wilson, chi trả kỳ vọng (phí thuần), bảng
  từng năm. Tự phát hiện **rủi ro cơ sở**: đo trên hai ruộng lúa thật ở An Giang và Đồng Tháp, mọi năm chạm ngưỡng đều chồng
  lên lần cho nước đầu vụ — radar không tách được lũ với nước cho vào ruộng, và công cụ nói thẳng điều đó thay vì đưa một
  tần suất chi trả sai.
- **Mã định danh địa điểm 12 chữ số** (Nghị định 326/2026/NĐ-CP): khai cho thửa đã lưu, cột `ma_dinh_danh` trong CSV thẩm
  định hàng loạt (vào và ra), thuộc tính `location_code` trong OGC API. Đã đối chiếu hai nguồn: mã là 12 **chữ số** do Bộ
  Công an cấp, **không** phải GeoHash như vài bài viết nói — nên không suy toạ độ từ mã, và luôn ghi "người dùng khai, chưa
  đối chiếu".
- Bước E2E mới cho trang chỉ số (chỉ mở trang, không chạy radar).

### Thay đổi
- Câu lời thường cho người mua trên ruộng lúa: khi phần lớn các lần nước phủ trùng lần cho nước đầu vụ, không còn nói chắc
  "đất này có lịch sử ngập" mà nói rõ radar không tách được hai loại nước.
- Bảng công nghệ `/cong-nghe`: sửa 2 mục ghi sai thành "đang dùng" (Server-Sent Events, mô phỏng Monte Carlo); **mỗi** mục
  chưa dùng nay có lộ trình kèm điều kiện cụ thể — cần khi quy mô lớn lên, cần khi có dữ liệu/nhu cầu thật, đã có cách tương
  đương, hoặc không bao giờ dùng.
- Ghi chú chòm vệ tinh: Sentinel-1A dừng 29/6/2026, Sentinel-1C/1D thay; đã kiểm trên Planetary Computer chuỗi radar của thửa
  không đứt (tháng 7–12/2026 toàn cảnh Sentinel-1D).

### Đối chiếu danh sách công nghệ ("terratwin full upgrade", 413 mục)
119 đang dùng · 45 do nền tảng cung cấp · 8 có kế hoạch · 241 chưa dùng — trong đó 93 cần khi quy mô lớn lên, 82 cần khi có
dữ liệu/nhu cầu thật, 50 đã có cách tương đương đang chạy, 16 không bao giờ dùng (vd nhận diện khuôn mặt, ảnh tạo sinh làm
bằng chứng).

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

[1.23.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.23.0
[1.22.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.22.0
[1.21.2]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.21.2
[1.21.1]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.21.1
[1.21.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.21.0
[1.20.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.20.0
[1.19.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.19.0
[1.18.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.18.0
[1.17.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.17.0
[1.16.2]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.16.2
[1.16.1]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.16.1
[1.16.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.16.0
[1.15.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.15.0
[1.14.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.14.0
[1.13.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.13.0
[1.12.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.12.0
[1.11.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.11.0
[1.10.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.10.0
[1.9.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.9.0
[1.8.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.8.0
[1.7.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.7.0
[1.6.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.6.0
[1.5.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.5.0
[1.4.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.4.0
[1.3.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.3.0
[1.2.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.2.0
[1.1.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.1.0
[1.0.0]: https://github.com/annguyen210/TerraTwin/releases/tag/v1.0.0
