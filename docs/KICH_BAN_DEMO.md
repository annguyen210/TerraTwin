# Kịch bản demo 3 phút + hỏi–đáp giám khảo

Một câu chuyện duy nhất: **"Định mua đất? Kiểm lời rao trước khi xuống tiền."** Mọi thứ khác (canh đất, so sánh,
hàng loạt, EUDR, 18 công cụ chuyên sâu) chỉ nhắc khi giám khảo hỏi. Trang đầu đã gọt theo đúng câu chuyện này
(29/10/2026): nút đầu tiên là "Kiểm một tin đăng mẫu — ruộng ngập bão Yagi".

**Thửa demo:** ruộng xã Tuệ Tĩnh, Hải Phòng (Cẩm Giàng, Hải Dương cũ), toạ độ `20.9716, 106.2834`. Bản đồ ngập UNOSAT
ngày 10/9/2024 (bão Yagi) ghi điểm này ngập. Thửa dự phòng: Hoàn Lão, Quảng Trị `17.6118, 106.5026` (lũ 28/10/2020,
UNOSAT 29/10/2020). Cả hai được hâm nóng tự động mỗi 6 giờ (`backend/app/services/demo_plots.py`).

**Tin mẫu** (`frontend/lib/demo.ts`) do TerraTwin soạn để minh hoạ, **không phải tin rao thật**. Ô kiểm tin tự ghi
dòng đó; khi nói cũng phải nói rõ như vậy.

## Chuẩn bị

| Khi nào | Việc |
|---|---|
| Ngày trước | Chạy thử toàn bộ kịch bản trên bản thật, ghi lại kết quả thật vào cột "Kết quả thật" bên dưới. Quay màn hình một lượt chạy trơn tru làm **video dự phòng**. |
| Ngày trước | Mở `/status`: API, CSDL, email đều xanh. Render miễn phí có 750 giờ/tháng cho cả workspace — nếu tháng thi đã dùng gần hết thì cân nhắc gói Starter cho riêng tháng đó. |
| 15 phút trước | GitHub → Actions → **Keep warm** → Run workflow (mặc định giữ 90 phút, đọc sẵn 3 thửa demo). |
| (từ 5/12/2026) | Quên Keep warm hoặc giám khảo tự mở trên điện thoại: số liệu trang đầu và kết quả **tin mẫu** vẫn hiện ngay từ bản lưu sẵn (ghi "Kết quả lưu sẵn, tính lúc …") trong lúc máy chủ thức ~45 giây; các bước sau (lịch sử nước, hồ sơ) vẫn cần máy chủ thức — Keep warm vẫn là bước bắt buộc. |
| 5 phút trước | Mở sẵn 3 tab: trang đầu `terratwin-web.vercel.app`, `/kiem`, `/mo-hinh`. Tắt thông báo máy. Không đăng nhập tài khoản quản trị trên máy trình chiếu. |
| Nếu API không trả lời | Chiếu video dự phòng, nói thẳng: "máy chủ miễn phí đang ngủ — đây là bản quay lúc nó chạy". |

## Kịch bản (3 phút)

| Thời gian | Bấm | Nói (ý chính, không đọc thuộc) | Kết quả thật (điền khi tập) |
|---|---|---|---|
| 0:00–0:20 | (trang đầu) | "Sau bão Yagi, người bán đất ở đồng bằng Bắc Bộ vẫn viết 'đất cao ráo, không bao giờ ngập'. Người mua kiểm câu đó bằng cách nào? Hỏi hàng xóm. TerraTwin cho họ cách khác: hỏi vệ tinh." | |
| 0:20–1:00 | **Kiểm một tin đăng mẫu — ruộng ngập bão Yagi** → **Đối chiếu với số đo** | "Đây là tin mẫu chúng tôi soạn, nhưng thửa là thật. Máy tách năm lời khẳng định và đặt từng câu cạnh số đo." Chỉ vào câu **"không bao giờ ngập" → Mâu thuẫn**: radar thấy nước phủ, có ngày 12/9/2024. Chỉ câu **"thổ cư" → Không đủ dữ liệu**: "Pháp lý chúng tôi không đoán — dữ liệu địa chính không công khai." | 2/11/2026 (gọi API bản thật): Mâu thuẫn 2 ("không bao giờ ngập", "cao ráo") · Khớp 2 ("gần sông" 510 m, "bằng phẳng" 0,1°) · Không đủ 1 ("thổ cư"). Ngay sau khi API khởi động lại thì "không ngập" ra **Không đủ — chưa đọc lịch sử nước** cho tới khi radar đọc xong (~1 phút) → bắt buộc chạy Keep warm trước. |
| 1:00–1:45 | Tab **Hồ sơ** → dải lịch sử nước → bấm đợt **9/2024** | "Đây là 9 năm ảnh radar Sentinel-1 của đúng thửa này, nhìn xuyên mây, chụp được cả giữa bão. Mỗi chấm là một ngày nước phủ." Bấm đợt → ảnh radar ngày đó hiện trên bản đồ. "Bản đồ ngập UNOSAT của Liên Hợp Quốc ngày 10/9/2024 cũng ghi điểm này ngập — đó là bản đồ của người khác, không phải của chúng tôi." | 2/11/2026: 285 cảnh (1/2017–10/2026), **5 đợt, cả 5 trong mùa lũ** (tháng 7–10): 7/2017, 7/2018, 7/2024, **12/9/2024**, 1/10/2025 · U-Net bản 3 ngày 12/9/2024: ~99% khung thửa là nước (mùa khô ~0%). |
| 1:45–2:25 | Quay lại **Kiểm chứng** → **Đưa kết quả vào Hồ sơ đất số ký số** → trang hồ sơ → tab `/kiem` dán mã | "Kết quả thành hồ sơ có chữ ký số, ghi vào sổ minh bạch, neo thời gian lên Bitcoin. Người bán, ngân hàng quét QR là kiểm lại được — sửa một chữ là báo đỏ, kể cả chúng tôi sửa." | Mã hồ sơ: … · "Bản gốc — đã kiểm chứng" |
| 2:25–3:00 | (cuộn trang đầu tới **Vì sao tin được**) | "Chúng tôi tự chấm bằng dữ liệu người khác làm ra: 60/80 điểm ngập trên bản đồ UNOSAT radar bắt được, 0/73 điểm khô bị báo nhầm. Chỗ yếu cũng công khai: vệ tinh khác Sentinel-1 chỉ khớp 6/16. TerraTwin không nói đất tốt hay xấu — nó đưa bằng chứng để người mua tự quyết, và ai cũng kiểm lại được." | |

**Tổng duyệt 7/12/2026** (Chrome, bản thật, sau khi đánh thức máy chủ — tương đương Keep warm):
1. Kiểm tin mẫu: kết quả sau **7,1 giây** — Mâu thuẫn 2 · Khớp 2 · Không đủ 1, giống hệt 2/11.
2. Lịch sử nước: **5 đợt trong mùa lũ**; bấm đợt 2024-09-12 → lớp nước radar hiện trên bản đồ; mức nặng nhất (≥ 50% thửa) 3 lần:
   22/7/2018, 12/9/2024, 1/10/2025.
3. Nút "Đưa kết quả vào Hồ sơ đất số ký số" có (KHÔNG bấm khi tập: sổ hồ sơ công khai không xoá được — chỉ phát hành thật trên sân khấu).
4. Trang đầu có đủ 60/80 · 0/73 · 6/16 · 0,88.

**Video dự phòng:** `D:\tt-scratch\demo\terratwin-demo-7-12-2026.webm` (1 phút 35 giây, 1280×720, phụ đề tiếng Việt; quay trên bản thật
bằng `D:\tt-scratch\demo_video.py`, chỉ đọc — không phát hành hồ sơ). Mở bằng Chrome, VLC hoặc Windows Media Player; cần MP4 thì đổi
bằng ffmpeg. Thứ tự cảnh: tin mẫu → kết luận từng câu → 9 năm radar, ngày 12/9/2024 → hồ sơ ký số, trang /kiem → gói mất sóng và
phiếu in dán tường → "Vì sao tin được".

Ba điều **không nói**: "chính xác 100%"; số người dùng hay số khách khi chưa có thật; "thay sổ đỏ / thay thẩm định
viên". Con số kiểm tin rao chỉ dùng lần 12 (nhãn người độc lập).

## Hỏi–đáp giám khảo hay hỏi

**1. Khác gì Google Earth hay chụp ảnh gửi ChatGPT?**
Google Earth cho xem ảnh, không đếm số lần nước phủ một thửa qua 9 năm; ảnh quang học bị mây che đúng lúc bão.
Chatbot đoán theo hiểu biết chung về vùng, không ai chấm điểm câu trả lời và đoạn chữ ai cũng sửa được. TerraTwin đọc
radar của đúng thửa, công bố tỉ lệ sai, ký số kết quả. (Bảng so sánh có ngay trên trang đầu.)

**2. Radar sai thì sao? Chính xác bao nhiêu?**
Đối chiếu 10 trận lũ 2020–2025 trên bản đồ UNOSAT: 60/80 điểm ngập có đợt nước (0,75), 0/73 điểm khô bị báo nhầm.
Phần thật sự độc lập — bản đồ từ vệ tinh khác Sentinel-1 — chỉ 6/16. Sai nhiều ở đô thị, rừng rậm, sườn dốc; chu kỳ
chụp 6–12 ngày nên lọt đợt ngập ngắn. Tất cả có trên `/mo-hinh`.

**3. Kiểm tin rao "F1 0,88" nghĩa là gì?**
Đó là độ đúng của việc **nhận ra câu khẳng định** "không ngập" và "cao ráo" trong tin, trên 42 tin rao Facebook thật ở vùng
ngập hằng năm (Huế, Quảng Nam cũ, Quảng Bình cũ, miền Tây), **nhãn người độc lập** (lần 12, 13/11/2026): chủ dự án tự gán,
không dùng công cụ nào; luật khoá trước khi thu tin; chấm đúng một lần. 30 tin có câu đích, 15 tin "không ngập".
"Không ngập" F1 0,89 (12 đúng, 0 bắt nhầm, 3 sót), "cao ráo" 0,86 (15 đúng, 1 bắt nhầm, 4 sót). Nó **không phải** độ đúng
của phán quyết Khớp/Mâu thuẫn — phán quyết dựa trên radar và địa hình ở câu 2. Nếu bị hỏi chỗ yếu: "Máy ít bắt nhầm nhưng
còn sót cách nói vòng như 'nói không với ngập lụt', 'cao lụt'; mẫu chọn theo chữ ngập/cao ráo nên chỉ đo câu có những chữ
đó." Các lần 1–10 là tập phát triển luật (mẫu đã dùng để sửa luật), không tính kết quả — chỉ dùng số lần 11–12. Có lần
trượt, lần chưa kết luận, đều công bố trên `/mo-hinh`.

**Lần 10 (9/11/2026), lần đầu có nhãn người** — nhưng người gán (chủ dự án) đã xem kết quả máy trước khi gán,
khớp 28/29 tin, nên **không độc lập**. 29 tin ở 5 vùng hay ngập; chỉ 6 tin có câu "không ngập"/"cao ráo", dưới ngưỡng 8
→ **CHƯA KẾT LUẬN**. Số thật vẫn nói: máy **sót cả 2 câu "không ngập"**, "cao ráo" F1 0,92. Nếu bị hỏi: "Đây là chỗ yếu
chúng tôi tự công bố; lần sau sửa luật, chấm trên tin mới, người gán chưa thấy câu trả lời nào."

**Lần 11 (10/11/2026), lần đầu có nhãn người ĐỘC LẬP** — chủ dự án tự gán 25 tin, không dùng công cụ nào. Luật đã
sửa theo lỗi lần 10. Máy khớp người **24/25 tin, không bắt nhầm tin nào**; "cao ráo" 3/3. Nhưng chỉ 3 tin có câu đích (không tin
nào nói "không ngập") → vẫn **CHƯA KẾT LUẬN**. Nếu bị hỏi: "Tin rao thật rất ít khi hứa 'không ngập'; chúng tôi không gom thêm cho
đủ sau khi đã thấy dữ liệu — số thật là vậy."

**Lần 12 (13/11/2026), ĐẠT trên nhãn người độc lập** — không gom thêm vào mẫu cũ: đăng ký giao thức MỚI trước khi mở trang nào,
chọn vùng ngập hằng năm và lọc bằng gốc chữ hẹp ("ngập", "lụt", "cao ráo"… — bỏ "cao" đứng riêng), luật máy giữ nguyên. 42 tin,
30 tin có câu đích, 15 "không ngập" → đủ cả hai ngưỡng → **F1 0,88, ĐẠT**. Khớp từng mã 31/42 tin.

**4. Sao không kiểm được thổ cư, quy hoạch?**
Cần dữ liệu địa chính, không công khai qua mạng. TerraTwin trả lời "Không đủ dữ liệu" thay vì đoán, và ghi rõ người
mua phải hỏi văn phòng đăng ký đất đai.

**5. Dữ liệu từ đâu, có hợp pháp không?**
Sentinel-1/2 (Copernicus, mở miễn phí), ERA5 (khí hậu tái phân tích), ESA WorldCover, bản đồ ngập UNOSAT công khai,
OpenStreetMap. Ghi nguồn ở từng câu kết quả.

**6. Đã có ai dùng chưa?**
Trả lời đúng số thật tại thời điểm thi (phiếu góp ý ở `/thi-diem`, xác nhận thực địa từng đợt nước). Nếu chưa có thì
nói "đang thí điểm" — đừng làm tròn lên.

**7. Kiếm tiền thế nào?**
Giai đoạn thử nghiệm: miễn phí, mọi tài khoản đủ tính năng, chưa thu tiền. Hướng khách trả tiền là tổ chức: ngân hàng
và công ty bảo hiểm thẩm định nhiều thửa (`/batch`, API có khoá), doanh nghiệp xuất khẩu cà phê, cao su cần hồ sơ
không phá rừng cho EU (`/eudr`), môi giới muốn chứng minh đất "sạch". Người mua lẻ dùng miễn phí.

**8. Chi phí vận hành?**
0 đồng hiện nay: web trên Vercel, API trên Render miễn phí, CSDL Neon. Giới hạn: API ngủ sau 15 phút không dùng, 750
giờ/tháng cho cả workspace. Ra thị trường thì trả gói máy chủ — chi phí nhỏ so với một lần thẩm định.

**9. Mở rộng được không?**
Mỗi thửa mới đọc radar lần đầu mất 1–3 phút, sau đó giữ 6 ngày; chạy qua hàng đợi bền. Nhiều người dùng thì tăng máy
chủ và số luồng đọc — không phải viết lại.

**10. Chữ ký số chứng minh được gì?**
Chứng minh hồ sơ **không bị sửa** sau khi phát hành và **phát hành lúc nào** (sổ Merkle RFC 6962, neo OpenTimestamps
lên Bitcoin, script kiểm độc lập `ops/verify_dossier.py`). Nó **không** chứng minh đất sẽ không ngập trong tương lai,
và không thay giấy chứng nhận quyền sử dụng đất.

**11. AI nằm ở đâu?**
U-Net trên ảnh radar cho ý kiến thứ hai từng đợt nước; mô hình loại đất từ AlphaEarth; mô hình ngôn ngữ chỉ viết lại lời
từ bằng chứng có sẵn, câu nào có con số lạ bị bỏ. Mỗi mô hình chỉ bật khi qua ngưỡng đặt trước; các bản trượt vẫn nằm
trên `/mo-hinh`.

**12. Quyền riêng tư?**
Không lưu nguyên văn tin rao người dùng dán; hồ sơ vườn ẩn tên chủ hộ mặc định; tuân Luật Bảo vệ dữ liệu cá nhân
91/2025 (`/privacy`).

**13. Zillow từng gắn điểm rủi ro khí hậu rồi phải gỡ — sao TerraTwin khác?**
Không đưa một điểm số hộp đen: mỗi câu kết quả bấm ra số đo, ngày, nguồn; tự công bố tỉ lệ sai trên dữ liệu độc lập.

**14. Ai làm phần nào?**
Tự trả lời thật: phần bạn quyết định (hướng sản phẩm, thửa demo, gán nhãn tin rao, thí điểm) và phần dùng công cụ hỗ
trợ lập trình. Giám khảo đánh giá cao sự rõ ràng hơn là nói quá.

**15. Thử với tin rao THẬT chưa? Có phải tin nào ghi "không ngập" cũng bị tô đỏ?**
Đã thử (2/11/2026) với một tin rao công khai ở thị trấn Sịa (Quảng Điền, Huế), đăng 30/10/2026: "cao ráo, không bao
giờ ngập lụt", trên đường Trần Bá Song. Tin không có toạ độ thửa nên đo ba điểm dọc đường (đầu tây, giữa, đầu đông;
vị trí lấy từ Google Maps). Kết quả **không bác bỏ** lời rao:
- Radar 330 ảnh (1/2017–10/2026): **0 đợt nước trong mùa lũ** ở cả ba điểm. Ngay ngày lũ lịch sử 28/10/2020 và mùa
  lũ 10–11/2025, tín hiệu vẫn ở mức đất khô (−6 đến −9 dB, ngưỡng nước −18 dB).
- Bản đồ ngập UNOSAT 29/10/2020, 4/11 và 10/11/2020: chính con đường **không** nằm trong vùng ngập; ruộng xung quanh
  ngập, cách đường 12–220 m ngày 29/10 (đầu đông có 37% vòng 100 m bị ngập).
- Hai trên ba điểm có 40–45% là nhà cửa → TerraTwin tự ghi "radar không thấy được ngập giữa nhà cửa — 0 đợt không có
  nghĩa là không ngập".
- Ô kiểm tin trên bản thật (2/11/2026, dán đúng tiêu đề tin): ở cả ba điểm, "cao ráo" và "không bao giờ ngập lụt" đều
  **Không đủ dữ liệu** — 0 khớp, 0 mâu thuẫn. Địa hình: thửa ở mức trung bình (thấp hơn 33–38% đất xung quanh).

Câu trả lời: "Không. Chúng tôi thử một tin thật ở Huế — dữ liệu không bác bỏ, nên TerraTwin không tô đỏ; nó nói thẳng
chỗ radar không nhìn thấy và bảo người mua hỏi người dân. Tin mẫu trên sân khấu là do chúng tôi soạn, vì tin rao công
khai hầu như không ghi toạ độ thửa." Không nêu tên trang, mã tin hay người bán.

Cũng từ ca này: hai điểm cách nhau 1 km cùng "có nước" đúng một ảnh 31/5/2026 (8 ngày trước đó mưa tổng ~10 mm, ERA5)
→ nhiều khả năng nhiễu. TerraTwin xếp nó "ngoài mùa lũ" và câu lời thường ghi "không tính — có thể là nhiễu".
Đã kiểm (2/11/2026): cảnh đó do **Sentinel-1D** chụp (vệ tinh mới, có trên Planetary Computer từ 19/5/2026). Ở đầu tây
Sịa, 14 ảnh S1D chỉ riêng 31/5 tụt mạnh (−14 dB); 84 ảnh S1A/S1C năm 2025–2026 không ảnh nào tụt ≥ 6 dB. So với ảnh
S1C chụp 30/5 (cùng quỹ đạo, cách 1 ngày): 4/30 ô quanh Sịa tụt ≥ 5 dB nhưng cũng có ô TĂNG tới 12 dB — kiểu lệch hai
chiều ở vùng xen ao/ruộng (lệch vị trí giữa hai sản phẩm hoặc gió làm mặt ao gợn); vùng đồng nhất (gò Đông Hà, cùng
cảnh) và quỹ đạo khác (S1A) không lệch. Cà Mau không có ảnh S1D nào tụt ≥ 6 dB. Kết luận: lỗi LẺ cục bộ của một ảnh,
không phải lỗi cả vệ tinh hay cả lượt chụp; chưa xác định được cơ chế. Bộ phát hiện không đổi (đổi phải qua cổng
đăng ký trước).

**"Radar không thấy nước thì sao TerraTwin không nói 'khớp, đất không ngập'?"** — Từ 15/11/2026 câu "không ngập" ở thửa
radar 0 đợt được chấm **Chưa đủ để khẳng định**, kèm lời khuyên hỏi hàng xóm, cán bộ xã. Lý do có số: hai phép kiểm hồ sơ
công khai có đối chứng, đăng ký trước, đều TRƯỢT (v1: báo nêu đúng huyện 0/20 ngày radar so với 1/20 ngày đối chứng; v2: ở
ruộng ngẫu nhiên trong huyện có tin ngập, radar thấy nước 3/30 lần so với 3/60 ngày đối chứng). Radar chụp lại 6–12 ngày
một lần nên giỏi bắt NGẬP CÓ THẬT (UNOSAT: 75% điểm ngập, 0% báo nhầm) hơn là chứng minh KHÔNG ngập.

## Sau mỗi lần tập

- Điền cột "Kết quả thật"; nếu kết quả khác kịch bản (ví dụ radar không thấy đợt 9/2024) thì **sửa lời nói theo dữ
  liệu**, không sửa dữ liệu theo lời nói.
- Ghi thời gian thật của từng đoạn; quá 3 phút thì bỏ đoạn hồ sơ ký số, chỉ nói một câu.
