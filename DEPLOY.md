# Đưa TerraTwin lên Internet (Render) — checklist từng bước

Mục tiêu: từ chạy trên máy bạn → chạy trên Internet để **người khác dùng được**.
Đây là mắt xích mở khoá mọi thứ còn lại (người dùng thật → quan sát thực địa → moat).
Toàn bộ ~1 giờ, **0 đồng** (gói free Render). File `render.yaml` đã dựng sẵn mọi thứ.

> Ba bẫy đã biết — đọc trước:
> 1. **Windows:** dừng server theo cổng bằng `Stop-Process`, KHÔNG dùng `pkill`.
> 2. **Đừng** `npm run build` khi `next dev` đang chạy (ghi đè `.next` → 500).
> 3. Ảnh vệ tinh chạy qua **Microsoft Planetary Computer — KHÔNG cần khoá Copernicus**.

---

## Bước 0 — Đưa mã lên GitHub (~10 phút)

```bash
cd D:\terratwin
git add -A && git commit -m "chuan bi deploy"    # nếu còn thay đổi
# Tạo repo rỗng trên github.com (New repository), rồi:
git remote add origin https://github.com/<tên-bạn>/terratwin.git
git branch -M main
git push -u origin main
```
✅ **Xong khi:** mở repo trên GitHub thấy đủ thư mục `backend/`, `frontend/`, và file `render.yaml` ở gốc.

---

## Bước 1 — Dựng bằng Blueprint (~15 phút, Render tự làm)

1. Vào https://render.com → đăng ký (login bằng GitHub cho nhanh).
2. **New → Blueprint** → chọn repo `terratwin`.
3. Render đọc `render.yaml` và hiện 2 thứ sẽ tạo: `terratwin-api` (backend), `terratwin-web` (frontend). Bấm **Apply**.
   CSDL **không** nằm ở Render (Postgres miễn phí của Render bị xoá sau 30 ngày + 14 ngày ân hạn): tạo project **Neon** gói miễn phí, Postgres 17 trở lên, lấy URL loại **Direct** (host không có `-pooler`, giữ đuôi `?sslmode=require`).
4. Chờ build (~5–10 phút). Backend cài xong sẽ tự chạy `uvicorn`; frontend chạy `npm run build` rồi `npm start`.

✅ **Xong khi:** cả `terratwin-api` và `terratwin-web` đều xanh (Live).

### Trước giờ thi / trình bày (10–15 phút trước)

GitHub → **Actions → Keep warm → Run workflow** (bấm được từ app GitHub trên điện thoại):

- **giu_phut** (mặc định 90): giữ cả web lẫn api thức chừng ấy phút rồi tự dừng — không còn lượt khởi động nguội ~1 phút
  giữa buổi. Đừng để chạy liên tục: gói miễn phí có 750 giờ/tháng cho cả workspace (đã bị đình chỉ 28–29/9/2026).
- **thua**: toạ độ các thửa sẽ mở trên sân khấu, dạng `lat,lon;lat,lon` — đọc sẵn lịch sử nước radar, loại đất, ảnh nền.
  Mặc định: thửa mẫu Quảng Điền (16.5751,107.4952) + hai thửa ngập THẬT đã được bản đồ UNOSAT xác nhận:
  **thửa demo chính** 20.9716,106.2834 — xã Tuệ Tĩnh, Hải Phòng (Cẩm Giàng, Hải Dương cũ): đợt 12/9/2024 (bão Yagi),
  U-Net 99% so với nền mùa khô 0%; bản đồ ngập UNOSAT ngày 10/9/2024 cho vùng bão Yagi cũng ghi điểm này ngập ("BacGiang"
  chỉ là tên tệp UNOSAT, vùng phủ rộng hơn). **Dự phòng** 17.6118,106.5026 — Hoàn Lão, Quảng Trị (Bố Trạch, Quảng Bình
  cũ): đợt 28/10/2020, cảnh ướt nhất 15/11/2020, UNOSAT ghi ngập 29/10/2020. Thay bằng thửa người quen nếu có.
- Xong khi bước "Đọc sẵn…" in ra số đợt nước cho từng thửa. Rồi mở trang chủ và một thửa trên máy trình bày.

### Deploy tự động chỉ sau khi kiểm thử qua (25/10/2026)

`render.yaml` đặt `autoDeployTrigger: checksPass` cho cả hai dịch vụ: đẩy code lên `main` thì Render **chờ mọi kiểm thử
GitHub của commit đó** (CI + E2E cục bộ) xanh rồi mới deploy; có kiểm thử đỏ thì commit đó không lên production. Trước
ngày này dashboard đặt "On Commit" — code lên ngay khi đẩy, trước cả CI. Kiểm trong Settings → Auto-Deploy của từng
dịch vụ: phải là **After CI Checks Pass**.

- **E2E đỏ vì nguồn ảnh vệ tinh chập chờn** (Planetary Computer: "ảnh vệ tinh: 0", "Chưa đọc được ảnh Sentinel-2", lịch sử
  nước quá 180 s): mở lượt chạy trên GitHub Actions → **Re-run failed jobs**. Xanh thì Render tự deploy. **Không deploy
  tay** để vượt kiểm thử — bản đỏ có thể là lỗi thật, và deploy tay làm production chạy bản chưa qua kiểm thử.
- Commit chỉ sửa ngoài `backend/` hoặc `frontend/` (vd. `ops/`, `.github/`) không làm dịch vụ nào deploy lại (rootDir).
- Sửa `render.yaml` thì Render đồng bộ Blueprint ngay (áp biến môi trường / cài đặt mới) — chạy test liên quan ở máy
  trước khi đẩy.

---

## Bước 2 — Nối frontend ↔ backend (~5 phút, BẮT BUỘC)

> **Từ 28/10/2026 web chạy trên Vercel** (`https://terratwin-web.vercel.app`, dự án Vercel `terratwin-web`, Root Directory
> `frontend`, biến `NEXT_PUBLIC_API`). Lý do: 750 giờ miễn phí/tháng của Render dùng chung cho cả workspace — web và api
> cùng thức là hết giờ, Render đình chỉ CẢ HAI (đã xảy ra 28/9 và 28/10). Vercel không ngủ và không tính giờ. Dịch vụ
> `terratwin-web` trên Render vẫn giữ nhưng chỉ chuyển hướng 307 sang Vercel (`next.config.mjs` → `redirects()` khi
> `RENDER` có mặt; đổi đích bằng `TERRATWIN_WEB_CANONICAL`) để QR, slide và hồ sơ đất số đã ký không gãy link.
> Mỗi lần đẩy lên `main`, Vercel tự build bản web mới. Bảng dưới vẫn đúng cho api; với web, thay "Render" bằng Vercel.

Render cấp cho bạn 2 URL, ví dụ:
- API: `https://terratwin-api.onrender.com`
- Web: `https://terratwin-web.vercel.app` (Vercel; bản Render cũ chuyển hướng sang đây)

Đặt 2 biến môi trường (dashboard Render → service → **Environment**):

| Service | Biến | Giá trị |
|---|---|---|
| `terratwin-web` | `NEXT_PUBLIC_API` | URL của **api** (vd `https://terratwin-api.onrender.com`) |
| `terratwin-api` | `TERRATWIN_DATABASE_URL` | URL Neon loại **Direct** — thiếu biến này app rơi về SQLite trên đĩa tạm và mất dữ liệu mỗi lần khởi động lại |
| `terratwin-api` | `TERRATWIN_SIGNING_KEY` | Khoá ký **Hồ sơ đất số** (Ed25519). Sinh trong terminal riêng: `cd backend && .venv/Scripts/python.exe ../ops/gen_signing_key.py` → dán dòng trong `backend/.signing-key.txt` rồi **xoá tệp đó**. Thiếu biến này thì máy chủ tự sinh khoá và lưu **trong CSDL** — ai sửa được CSDL cũng ký lại được hồ sơ đã sửa; `/status` báo "⚠️ tự sinh". Đặt xong, phần bí mật của khoá tự sinh cũ bị xoá khỏi CSDL (khoá công khai giữ lại để hồ sơ cũ vẫn kiểm được). |
> **30/12/2026 — 750 giờ miễn phí dùng chung cả tài khoản Render.** terratwin-api, terratwin-web (thừa — giao diện thật chạy trên
> Vercel) và mọi dịch vụ free khác cùng tài khoản bị ĐÌNH CHỈ cùng lúc khi hết giờ (đã xảy ra 28/9 và 27/12/2026). Để API không bị
> ngưng giữa tháng: tạm ngưng terratwin-web trên Render và chuyển dự án khác sang tài khoản riêng (API một mình: tối đa 744 giờ/tháng
> 31 ngày < 750), hoặc nâng API lên gói trả phí (không ngưng, không ngủ 30–60 giây).

| `terratwin-api` | `TERRATWIN_CORS` | URL của **web**, phân tách dấu phẩy (hiện `https://terratwin-web.onrender.com,https://terratwin-web.vercel.app`) |
| `terratwin-api` | `TERRATWIN_PUBLIC_URL` | URL của **web** — để link một chạm trong cảnh báo trỏ đúng |

Đặt xong bấm **Manual Deploy → Deploy latest** cho `terratwin-web` (vì `NEXT_PUBLIC_*` nhúng lúc build).

✅ **Xong khi:** mở URL web, bấm 1 nơi → ra kết quả (không lỗi CORS trong Console trình duyệt).

> `TERRATWIN_SECRET` Render tự sinh và giữ cố định — **đừng đặt tay**, đổi là mọi người bị đăng xuất.
> `TERRATWIN_ENV` để `render.yaml` đặt sẵn = `prod` — **đừng đổi thành `dev` trên production**, nếu không cảnh báo thật bị loại khỏi sổ điểm.

> **Toàn bộ biến môi trường** (kèm giải thích từng biến) nằm ở `backend/.env.example` — `render.yaml` đã ánh xạ sẵn. Đừng chép lại danh sách vào đây rồi để hai nơi lệch nhau; mở đúng một nguồn đó.

---

## Bước 3 — Kiểm tra volume (dữ liệu KHÔNG được mất khi deploy lại)

Đây là bài kiểm QUAN TRỌNG NHẤT — kho quan sát thực địa là thứ đối thủ không tải được.

1. Trên web đã deploy: **đăng ký** một tài khoản → **lưu một thửa đất**.
2. Vào Render → `terratwin-api` → **Manual Deploy → Deploy latest** (deploy lại lần nữa).
3. Sau khi Live lại: đăng nhập lại → **thửa đó còn không?**

✅ **Còn** → volume/DB đúng, an tâm mở cho người dùng.
❌ **Mất** → DỪNG LẠI, mở `/api/health`: trường `database.kind` phải là `postgresql` và `provider` là `neon`. Thấy `sqlite` là `TERRATWIN_DATABASE_URL` chưa đặt (trong `render.yaml` biến này là `sync: false` — đặt tay). Đừng mời người dùng khi còn mất dữ liệu.

---

## Bước 4 — Hâm nóng trên chính server (~35 phút, chạy 1 lần)

Xoá 15 giây chờ của người-dùng-đầu-tiên ở mỗi toạ độ.

- Render → `terratwin-api` → tab **Shell**:
```bash
cd backend
python -m app.warm --demo        # 8 nơi demo (~35 giây) — chạy trước buổi thi
python -m app.warm --provinces   # phủ cả nước (~35 phút)
```

✅ **Xong khi:** mở một tỉnh bất kỳ trên điện thoại → trả lời trong vài giây, không phải 15.

> Gói free Render KHÔNG có cron; `render.yaml` đã bật radar quét nền trong tiến trình
> (`TERRATWIN_RADAR_INTERVAL_H=6`). Nếu server "ngủ" do free tier, dùng cron ngoài
> (vd cron-job.org) gọi `GET https://terratwin-api.onrender.com/api/radar/run` mỗi 6h.

---

## Bước 5 — Bật cảnh báo tự động (tùy chọn, nhưng là "engine giữ chân")

Để TerraTwin **tự canh đất và báo trước** — thứ khiến người ta dùng mỗi ngày:
- Người dùng vào **Khu làm việc → Kênh cảnh báo** → thêm webhook (nối Zalo OA/Telegram)
  hoặc email SMTP. Radar nền quét thửa đã lưu và gửi khi có rủi ro.

---

## BẮT BUỘC trước khi thu tiền — khoá Open-Meteo trả phí

Gói miễn phí của Open-Meteo chỉ cho mục đích **phi thương mại**. Trước đồng doanh thu đầu tiên: mua gói
tại open-meteo.com rồi đặt `TERRATWIN_OPENMETEO_API_KEY` trên `terratwin-api`. Có khoá thì mọi lượt gọi
tự đổi sang máy chủ `customer-*.open-meteo.com` kèm `&apikey=` (`services/openmeteo.py`); khoá chỉ chèn ở
bước gửi đi, không vào khoá cache hay log. Kiểm: `GET /api/health` → `weather_data_plan.plan = "commercial"`.

## Thu tiền MIỄN PHÍ — VietQR + SePay tự xác nhận (không cần cổng thanh toán)

1. **VietQR** (mã QR chuyển khoản NAPAS, app ngân hàng nào cũng quét được, tiền vào thẳng tài khoản): đặt trên `terratwin-api`
   `TERRATWIN_VIETQR_BIN` (6 số, vd 970436 Vietcombank · 970422 MB · 970407 Techcombank · 970418 BIDV · 970415 VietinBank),
   `TERRATWIN_VIETQR_ACCOUNT` (số tài khoản nhận), `TERRATWIN_VIETQR_NAME` (tên chủ tài khoản, KHÔNG DẤU). Chưa đặt → trang
   Tài khoản ghi "chưa bật thanh toán", không bao giờ hiện tài khoản bịa.
2. **SePay tự xác nhận** (sepay.vn, có gói miễn phí): tự đăng ký tài khoản SePay, liên kết đúng tài khoản ngân hàng ở bước 1
   (bước này cần đăng nhập ngân hàng + OTP của chính chủ tài khoản). Vào **Tích hợp WebHooks → Thêm webhook**:
   - Sự kiện: *Có tiền vào* · URL: `https://terratwin-api.onrender.com/api/payments/sepay`
   - Kiểu chứng thực: **API Key** → tự đặt một chuỗi dài ngẫu nhiên, rồi đặt CHÍNH chuỗi đó vào `TERRATWIN_SEPAY_API_KEY` trên Render.
   - Bấm "Giả lập giao dịch" của SePay với nội dung `TT<số yêu cầu> PRO` để thử: /admin → Nâng hạn mức hiện giao dịch + kết quả.
   Từ đó: tiền vào đúng mã + đủ giá → gói tự kích hoạt 1 tháng; thiếu tiền / sai mã / chuyển lần hai → ghi "chưa khớp" cho
   quản trị, không cấp gói; SePay gửi lại cùng giao dịch → không cấp hai lần.
3. Thu tiền thật của khách vẫn là hoạt động kinh doanh: xem `docs/PHAP_NHAN.md` (đăng ký hộ kinh doanh online, kê khai thuế).

## Bảo mật tài khoản quản trị — xác thực hai lớp (GĐ7)

1. Đăng nhập bằng email quản trị → Khu làm việc → **Xác thực hai lớp** → quét QR bằng ứng dụng Authenticator,
   nhập mã 6 số → **lưu 8 mã khôi phục** (chỉ hiện một lần).
2. Đăng xuất, đăng nhập lại bằng mật khẩu + mã 6 số để chắc chắn chạy.
3. Render → `terratwin-api` → Environment: `TERRATWIN_ADMIN_REQUIRE_2FA` = `1`. Từ đó mục `/api/admin/*` từ chối
   tài khoản quản trị chưa bật hai lớp và mọi khoá API.

Bắt buộc có `TERRATWIN_SECRET` cố định (đã đặt khi triển khai) — thiếu thì máy chủ từ chối bật hai lớp, vì khởi
động lại sẽ không giải mã được bí mật TOTP. Mô hình mối đe doạ đầy đủ: [`THREAT_MODEL.md`](THREAT_MODEL.md).

## (Tùy chọn) Bật trợ lý LLM
`terratwin-api` → Environment, đặt theo nhà cung cấp:
- OpenAI-compatible (DeepSeek/Groq/OpenRouter…): `TERRATWIN_LLM_API_KEY` + `TERRATWIN_LLM_BASE_URL` + `TERRATWIN_LLM_MODEL`.
- Gemini/Anthropic: BẮT BUỘC thêm `TERRATWIN_LLM_PROVIDER=gemini|anthropic`.
Không đặt gì → Copilot tự chạy bằng luật tiếng Việt (vẫn hoạt động).

## (Tùy chọn) Bật 5 mũi nhọn quang học bằng model học sâu
Sau khi huấn luyện trên máy có GPU (xem `backend/app/dl/`), chép `data/landcover.onnx`
+ `data/landcover.json` vào `terratwin-api` → `/api/landcover` sẽ báo `available: true`.

---

## Kiểm tra SAU deploy (~10 phút — làm ngay khi Live)

Bốn phép thử này bắt đúng những kiểu hỏng "im lặng" — không có lỗi trong log,
chỉ là người dùng không nhận được gì:

1. **Sức khoẻ**: mở `https://<api>/api/health` → `"status":"ok"`. Nếu `degraded`
   thì đọc phần `quota` để biết là hết hạn mức nguồn (mai lại chạy) hay lỗi thật.
2. **Sổ điểm**: mở `https://<api>/api/scorecard` → trả JSON. Trên DB mới sẽ là
   `"enough":false` (chưa có cảnh báo prod tới hạn) — đúng, không phải lỗi.
3. **Cảnh báo + một chạm** (cần đã nối kênh ở Bước 5): đăng nhập → lưu một thửa
   → **Quét lại ngay** → nếu có rủi ro, nhận được tin. **Bấm link trong tin** →
   trang một chạm mở đúng (không phải `localhost` — nếu là localhost thì thiếu
   `TERRATWIN_PUBLIC_URL`, xem Bước 2).
4. **Đăng nhập lại được**: dùng trang **/forgot** → nhận email đặt lại (cần SMTP,
   xem `.env.example` mục 2) → đặt mật khẩu mới → đăng nhập lại.

✅ Cả bốn chạy → sản phẩm thật sự sống, không chỉ "Live" trên bảng Render.

---

### Tóm tắt "xong khi nào"
- [ ] Repo trên GitHub có `render.yaml`
- [ ] `terratwin-api` + `terratwin-web` đều Live
- [ ] `NEXT_PUBLIC_API` + `TERRATWIN_CORS` + `TERRATWIN_PUBLIC_URL` đã đặt đúng
- [ ] Đăng ký + lưu thửa → deploy lại → **thửa vẫn còn**
- [ ] Đã chạy `python -m app.warm --provinces`
- [ ] Bốn phép thử "Kiểm tra sau deploy" đều xanh
- [ ] (tùy chọn) Kênh cảnh báo đã nối
- [x] Sao lưu tự động (N2) đã diễn tập khôi phục — từ 21/10/2026 TỰ CHẠY mỗi ngày trong backup.yml
      (lần đầu trên dữ liệu thật: 34 bảng, 14.702 hàng khớp); test thật trong CI: `ops/ci-test-backup.sh`
