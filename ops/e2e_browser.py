"""KIỂM THỬ ĐẦU-CUỐI BẰNG TRÌNH DUYỆT THẬT — bấm như người dùng, không gọi tắt API.

    python ops/e2e_browser.py <web> <api> [--headed]
    vd: python ops/e2e_browser.py http://localhost:1825 http://127.0.0.1:8000

Luồng: trang đầu → /eudr vẽ ranh trên bản đồ → kiểm chuẩn EU + sàng lọc → nhập sổ đỏ →
phát hành hồ sơ → trang hồ sơ (4 phép kiểm) → link đầy đủ (tên chủ hộ đã chứng minh,
đợt giao hàng) → tải JSON → /kiem kiểm offline → hỏi đáp → kiểm tệp cả lô → đăng nhập →
/lo ghép lô, phát hành chứng thư → kiểm vườn thuộc lô → ảnh chụp màn hình điện thoại.
Ghi lỗi console, lỗi trang, phản hồi HTTP ≥ 400; mỗi bước PASS/FAIL. Dùng Chrome có sẵn.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

WEB = sys.argv[1].rstrip("/")
API = sys.argv[2].rstrip("/")
HEADED = "--headed" in sys.argv
# --readonly: KHÔNG ghi gì (dùng cho production — sổ minh bạch chỉ thêm, không xoá được).
READONLY = "--readonly" in sys.argv
OUT = os.path.join(os.environ.get("TEMP", "."), "terratwin-e2e")
os.makedirs(OUT, exist_ok=True)
results: list[tuple[str, bool, str]] = []
console_errors: list[str] = []
bad_responses: list[str] = []


def step(name):
    def deco(fn):
        def run(*a, **k):
            t = time.time()
            try:
                info = fn(*a, **k) or ""
                results.append((name, True, f"{info} ({time.time() - t:.0f}s)"))
                print(f"PASS {name} {info} ({time.time() - t:.0f}s)", flush=True)
                return True
            except Exception as e:                       # noqa: BLE001
                results.append((name, False, repr(e)[:300]))
                print(f"FAIL {name}: {repr(e)[:300]}", flush=True)
                return False
        return run
    return deco


def api(method, path, body=None, tok=None):
    h = {"Content-Type": "application/json"}
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    r = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
    return json.load(urllib.request.urlopen(r, timeout=300))


def shot(page, name, full=True):
    page.screenshot(path=os.path.join(OUT, f"{name}.png"), full_page=full)


state: dict = {}

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=not HEADED)
    ctx = browser.new_context(viewport={"width": 1360, "height": 900}, accept_downloads=True,
                              geolocation={"latitude": 12.7530, "longitude": 108.1120}, permissions=["geolocation"])
    page = ctx.new_page()
    page.set_default_navigation_timeout(180_000)   # server dev biên dịch trang lần đầu có thể >30 giây
    def watch(pg):
        """Ghi lỗi console, lỗi trang, phản hồi ≥ 400 và yêu cầu HỎNG MẠNG — cả với trang của ngữ cảnh riêng (23/10/2026:
        hai bước ở ngữ cảnh riêng trượt vì API không trả lời mà báo cáo ghi '0 lỗi')."""
        pg.on("console", lambda m: m.type == "error" and console_errors.append(f"{pg.url} :: {m.text[:200]}"))
        pg.on("pageerror", lambda e: console_errors.append(f"{pg.url} :: PAGEERROR {str(e)[:200]}"))
        pg.on("response", lambda r: r.status >= 400 and bad_responses.append(f"{r.status} {r.request.method} {r.url[:140]}"))
        # ERR_ABORTED = yêu cầu bị HUỶ khi chuyển trang / đóng ngữ cảnh (ô bản đồ đang tải dở) — không phải lỗi; lượt
        # 25/10/2026 ghi 385 dòng loại này làm chìm 18 dòng API hỏng thật.
        pg.on("requestfailed", lambda r: "ERR_ABORTED" not in (r.failure or "")
              and bad_responses.append(f"FAILED {r.failure} {r.method} {r.url[:140]}"))
        return pg

    watch(page)

    @step("Trang đầu: sự thật về một mảnh đất + chương EUDR")
    def landing():
        page.goto(WEB + "/", wait_until="networkidle", timeout=180_000)
        page.get_by_text("Sự thật về một mảnh đất").first.wait_for(timeout=60_000)
        assert page.locator(".lp4-cap").count() == 8, "thiếu 8 năng lực"
        page.get_by_text("Chứng minh vườn không phá rừng").first.wait_for(timeout=60_000)
        page.get_by_role("link", name="Lấy ranh và kiểm một vườn").first.wait_for()
        # 9/12/2026: thêm mục "Hệ thống" (chỉ máy tính) → 6 mục; thanh tab điện thoại vẫn 5
        assert page.locator(".tt-nav a").count() == 6, "thiếu thanh điều hướng"
        page.wait_for_timeout(4500)                       # để màn quét vệ tinh chạy xong
        shot(page, "01-landing", full=False)
        shot(page, "01b-landing-full")
    landing()

    @step("Bộ đệm số liệu công khai của web: chỉ mở đúng danh sách")
    def public_cache():
        # 5/12/2026 (app/c/[...path]/route.ts): số liệu công khai trả ngay cả lúc máy chủ API ngủ; endpoint riêng → 404.
        for path in ("/c/api/guard/stats", "/c/api/eudr/public-stats", "/c/api/modules?lang=vi"):
            r = page.request.get(WEB + path, timeout=90_000)
            assert r.status == 200, (path, r.status)
        for path in ("/c/api/auth/me", "/c/api/dossiers/mine", "/c/api/admin/users"):
            assert page.request.get(WEB + path).status == 404, path
    public_cache()

    @step("/eudr 'Thử ngay với vườn cà phê mẫu': cú bấm ĐẦU TIÊN có tác dụng, ra kết quả, không phát hành được")
    def eudr_sample():
        # 6/12/2026: bản đồ hoãn nạp từng dựng ngay lúc nhấn xuống → bố cục xê dịch, cú bấm đầu tiên dưới bản đồ bị mất
        # (WhenVisible nay dựng sau "click"); vườn mẫu là ranh minh hoạ → nút phát hành khoá, backend cũng trả 422.
        # Chỉ đọc (sàng lọc không ghi) — chạy được cả production. Ngữ cảnh riêng: không để lại nháp ranh cho bước vẽ.
        ctx = browser.new_context(viewport={"width": 1366, "height": 900})
        pg = ctx.new_page()
        pg.goto(WEB + "/eudr", wait_until="networkidle", timeout=180_000)
        pg.get_by_role("button", name="Thử ngay với vườn cà phê mẫu").click()
        pg.locator(".eu-sample").wait_for(timeout=10_000)
        nut = pg.get_by_role("button", name="Phát hành Hồ sơ vườn ký số")
        try:
            nut.wait_for(timeout=180_000)
        except Exception:
            # 16/12/2026: hai lượt E2E liền đỏ ở đây mà nhật ký không nói trang đang hiện gì — in chữ đang hiện để chẩn đoán
            seen = pg.locator("main").inner_text()[:700].replace("\n", " | ")
            ctx.close()
            raise AssertionError(f"quá 180 s chưa có kết quả sàng lọc — trang đang hiện: {seen}")
        pg.wait_for_timeout(4000)                      # bản đồ nạp xong không được xoá kết quả
        khoa, con = nut.is_disabled(), pg.locator("main h2").count()
        ctx.close()
        assert khoa, "vườn mẫu vẫn bấm phát hành được"
        assert con >= 5, f"kết quả sàng lọc bị xoá sau khi bản đồ nạp ({con} mục)"
        return "cú bấm đầu có tác dụng · đủ 5 mục · nút phát hành khoá"
    eudr_sample()

    @step("Báo cáo thẩm định danh mục mẫu (/bao-cao?mau=1): đủ 8 thửa, có nút in PDF")
    def report_sample():
        # 6/12/2026: báo cáo in A4 cho ngân hàng (app/bao-cao). Bản mẫu đọc frontend/data/batch_sample.json — chỉ đọc.
        page.goto(WEB + "/bao-cao?mau=1", wait_until="domcontentloaded", timeout=120_000)
        page.locator(".rp-paper .bat-table tbody tr").first.wait_for(timeout=60_000)
        n = page.locator(".rp-paper .bat-table tbody tr").count()
        assert n == 8, n
        assert page.get_by_role("button", name="Tải PDF / In báo cáo").count() == 1
        # 23/12/2026 (v1.34): trang "use client" không xuất metadata → tiêu đề tab từng là tiêu đề trang chủ.
        assert page.title().startswith("Báo cáo thẩm định"), page.title()   # v1.35.2: "… danh mục" đặt khi báo cáo về
        return f"{n} thửa · nút in có · tiêu đề riêng"
    report_sample()

    @step("/tap không mã: trang giải thích link một chạm chưa đủ (không phải 404)")
    def tap_index():
        page.goto(WEB + "/tap", wait_until="domcontentloaded", timeout=120_000)
        page.get_by_role("heading", name="Liên kết một chạm chưa đủ").wait_for(timeout=60_000)
        return "có câu giải thích + nút về trang đầu"
    tap_index()

    @step("/vay-von: giấy tờ thế chấp + căn cứ luật, nói rõ TerraTwin không thay sổ đỏ / thẩm định ngân hàng")
    def loan_page():
        page.goto(WEB + "/vay-von", wait_until="domcontentloaded", timeout=120_000)
        page.get_by_role("heading", name="Hồ sơ vay vốn thế chấp đất").wait_for(timeout=60_000)
        assert page.title().startswith("Hồ sơ vay vốn thế chấp đất"), page.title()
        assert page.get_by_text("Nghị định 99/2022").count() >= 1
        assert page.get_by_text("không thay giấy chứng nhận quyền sử dụng đất").count() == 1
        return "5 giấy tờ + căn cứ + câu giới hạn"
    loan_page()

    @step("Gói sẵn sàng thiên tai (/san-sang): có ô vị trí, nút tải gói, nói rõ giới hạn khi mất sóng")
    def ready_pack_page():
        # 6/12/2026: gói dùng khi mất sóng (app/san-sang, public/offline.html). Chỉ mở trang — không tải gói (chỉ đọc).
        page.goto(WEB + "/san-sang?lat=22.36&lon=103.59", wait_until="domcontentloaded", timeout=120_000)
        page.get_by_role("button", name="Tải gói về máy").wait_for(timeout=60_000)
        assert page.title().startswith("Gói sẵn sàng thiên tai"), page.title()   # v1.34: trước rơi về tiêu đề trang chủ
        assert page.get_by_text("KHÔNG phần mềm nào nhận được cảnh báo MỚI").count() == 1
        # 7/12/2026: toạ độ từ ?lat&lon được điền SAU khi React chạy (useEffect) — nút "Tải gói" đã có từ HTML dựng sẵn nên
        # đọc ngay thì ô còn trống (E2E production #77 đỏ vì canh giờ). Hỏi lặp tới 20 s (CSP chặn wait_for_function chuỗi).
        lat = ""
        for _ in range(40):
            lat = page.get_by_label("Vĩ độ").input_value()
            if lat:
                break
            page.wait_for_timeout(500)
        assert lat == "22.36", lat
        # Phiếu in dán tường: gói MẪU chỉ đặt vào bộ nhớ trình duyệt (không gọi máy chủ, không ghi gì) → nút in → khi in chỉ
        # còn tờ phiếu, và tờ phiếu KHÔNG mang nguy cơ 7 ngày (giấy dán cả mùa).
        fixture = {"id": "e2e", "name": "Gói mẫu E2E", "saved_at": "2026-12-06T00:00:00Z", "pack": {
            "available": True, "lat": 22.36, "lon": 103.59, "generated_at": "2026-12-06T00:00:00+00:00",
            "forecast_valid_until": "2026-12-13T00:00:00+00:00",
            "hazards": [{"id": "landslide", "name": "Cảnh báo sạt lở", "risk_level": "danger", "headline": "NGUY-CO-7-NGAY",
                         "recommendation": "", "measured": True}],
            "high_ground": {"found": True, "text": "Chỗ cao gần nhất (cao hơn thửa ≥ 3 m): khoảng 125 m về hướng Bắc",
                            "caveat": "mô hình độ cao", "rise_m": 3, "radius_m": 600},
            "terrain": None, "history_10y": None, "emergency": [{"number": "112", "label": "Tìm kiếm cứu nạn"}],
            "signs": {"landslide": ["nứt"], "flash_flood": ["nước dâng"], "do": ["lên chỗ cao"]}, "note": ""}}
        page.evaluate("p => localStorage.setItem('tt-ready-packs', JSON.stringify([p]))", fixture)
        page.reload(wait_until="domcontentloaded")
        btn = page.get_by_role("button", name="In phiếu dán tường")
        btn.wait_for(timeout=60_000)
        page.evaluate("() => { window.print = () => { window.__printed = (window.__printed || 0) + 1; }; }")  # không mở hộp thoại in
        btn.click()
        page.wait_for_timeout(500)
        assert page.evaluate("() => window.__printed") == 1
        page.emulate_media(media="print")
        try:
            assert page.locator(".rp2-sheet").is_visible() and not page.locator(".rp2-wrap > .bat-card").first.is_visible()
            sheet = page.locator(".rp2-sheet").inner_text()
            assert "nơi này" in sheet and "112" in sheet and "NGUY-CO-7-NGAY" not in sheet, sheet[:300]
        finally:
            page.emulate_media(media="screen")
            page.evaluate("() => localStorage.removeItem('tt-ready-packs')")
        return "form + lời nói thật về giới hạn + phiếu in 1 tờ (không in nguy cơ 7 ngày)"
    ready_pack_page()

    @step("Chỉ số ngập viễn thám cho bảo hiểm (/chi-so-bao-hiem): ô toạ độ, ngưỡng, tháng, dẫn Nghị định 346/2026")
    def index_page():
        # 8/12/2026: chỉ mở trang — KHÔNG bấm thử ngược (thửa chưa đọc radar thì sẽ xếp việc đọc ảnh, tốn hạn mức nguồn).
        page.goto(WEB + "/chi-so-bao-hiem?lat=10.29500&lon=105.23000", wait_until="domcontentloaded", timeout=120_000)
        page.get_by_role("button", name="Thử ngược ngưỡng này").wait_for(timeout=60_000)
        lat = ""
        for _ in range(40):                       # toạ độ điền sau useEffect (cùng lý do ở /san-sang)
            lat = page.get_by_label("Vĩ độ").input_value()
            if lat:
                break
            page.wait_for_timeout(500)
        assert lat == "10.29500", lat
        assert page.get_by_text("346/2026", exact=False).count() >= 1
        assert page.get_by_label("T7", exact=True).count() == 1 and page.get_by_label("Mức nước phủ tối thiểu").count() == 1
        return "form đủ ô + dẫn nghị định, không chạy radar"
    index_page()

    @step("Trung tâm hệ thống (/he-thong): số đường API, mô-đun, mô hình đếm từ máy chủ đang chạy")
    def system_page():
        # 9/12/2026: chỉ đọc. Số đường API đếm từ OpenAPI của chính ứng dụng — phải > 200 (không sót router con).
        page.goto(WEB + "/he-thong", wait_until="domcontentloaded", timeout=120_000)
        page.get_by_text("đường API", exact=False).first.wait_for(timeout=90_000)
        kpis, api = [], 0
        for _ in range(60):                       # số về sau khi trang chạy + gọi API (CSP chặn wait_for_function chuỗi)
            kpis = page.locator(".sys-kpis b").all_inner_texts()
            if kpis and kpis[0][:1].isdigit() and page.locator(".sys-list li").count() >= 10:
                api = int(kpis[0].replace(".", "").replace(",", ""))
                break
            page.wait_for_timeout(1000)
        assert api > 200, kpis
        assert page.locator(".sys-list li").count() >= 10           # thẻ mô hình + nguồn dữ liệu
        return f"{api} đường API · {len(kpis)} ô số liệu"
    system_page()

    @step("Bản đồ sổ lũ công khai (/ban-do-lu): đủ bài, bấm một bài ra tóm tắt + đường dẫn gốc")
    def flood_map_page():
        # 10/12/2026: chỉ đọc — dữ liệu từ OGC API flood-reports (49 bài).
        page.goto(WEB + "/ban-do-lu", wait_until="domcontentloaded", timeout=120_000)
        rows = page.locator(".fm-row")
        n = 0
        for _ in range(90):
            n = rows.count()
            if n >= 40:
                break
            page.wait_for_timeout(1000)
        assert n >= 40, n
        rows.first.click()
        card = page.locator(".fm-card")
        card.wait_for(timeout=10_000)
        assert card.locator("a[href^='http']").count() == 1
        return f"{n} bài, bấm ra tóm tắt + bài gốc"
    flood_map_page()

    @step("Bản đồ giá rao × ngập (/gia-dat): bảng 25 huyện, tìm 'Cẩm Giàng' ra 1 dòng, bấm ra thẻ + liên kết hồ sơ thửa")
    def price_map_page():
        # v1.31.0 (17/12/2026): dữ liệu tĩnh /data/gia-huyen.json — không phụ thuộc máy chủ API
        page.goto(WEB + "/gia-dat", wait_until="domcontentloaded", timeout=120_000)
        page.locator(".gm-table tbody tr").first.wait_for(timeout=60_000)
        n = page.locator(".gm-table tbody tr").count()
        assert n == 25, n
        assert "Có gì đó trục trặc" not in page.inner_text("body")
        page.get_by_label("Tìm huyện / tỉnh").fill("Cẩm Giàng")
        page.wait_for_timeout(300)
        assert page.locator(".gm-table tbody tr").count() == 1
        page.locator(".gm-link").first.click()
        card = page.locator(".fm-card")
        card.wait_for(timeout=10_000)
        assert "Cẩm Giàng" in card.inner_text() and card.locator("a[href^='/plot/']").count() == 1
        return f"{n} dòng · Cẩm Giàng: {card.locator('p').nth(1).inner_text()[:70]}"
    price_map_page()

    @step("So sánh tin rao (/so-sanh-tin): 2 tin + toạ độ → bảng 2 cột, đếm dấu hiệu rủi ro")
    def compare_listings_page():
        # v1.33.0 (21/12/2026): hai tin tự soạn trên thửa mẫu (không lưu chữ tin); tin A giá rẻ bất thường, tin B bình thường
        page.goto(WEB + "/so-sanh-tin", wait_until="domcontentloaded", timeout=120_000)
        boxes, locs = page.locator(".sst-slot textarea"), page.locator(".sst-slot input")
        boxes.nth(0).fill("TIN THỬ E2E. Bán lô đất 250m2 thổ cư, không bao giờ ngập. Giá chỉ 1,9 tỷ.")
        locs.nth(0).fill("20.9716, 106.2834")
        boxes.nth(1).fill("TIN THỬ E2E. Bán đất 120m2 sổ đỏ chính chủ, đường bê tông 4m. Giá 2,3 tỷ.")
        locs.nth(1).fill("20.9716, 106.2834")
        page.get_by_role("button", name="So sánh các tin").click()
        page.locator(".cmp-table .cmp-headrow").wait_for(timeout=120_000)
        cols = page.locator(".cmp-table .cmp-headrow .cmp-col").count()
        assert cols == 2, cols
        msg = page.locator(".px-msg").first.inner_text()
        assert "dấu hiệu" in msg, msg
        return f"{cols} cột · {msg[:80]}"
    if not READONLY:          # kiểm tin GHI dấu vân tay tin (listing_print) — không gửi tin thử lên production
        compare_listings_page()

    @step("Hỏi TerraTwin (ô tìm trang đầu): câu hỏi về đặt cọc → trả lời + đúng công cụ /dat-coc")
    def ask_box():
        # v1.65.0 — cửa vào kiểu AI: câu hỏi không kèm thửa đi tới đúng công cụ (định tuyến tất định, nhánh này không gọi LLM)
        page.goto(WEB + "/", wait_until="domcontentloaded", timeout=120_000)
        box = page.get_by_role("textbox", name=re.compile("Tìm thửa"))
        box.fill("Đặt cọc mua đất cần ghi gì để không mất cọc?")
        box.press("Enter")
        page.locator(".aa-box .aa-tool").first.wait_for(timeout=90_000)
        href = page.locator(".aa-box .aa-tool").first.get_attribute("href")
        assert href == "/dat-coc", href
        return f"câu hỏi đặt cọc → {href}"
    ask_box()

    @step("Phòng giao dịch: người mua mở phòng + hỏi → người bán (trình duyệt khác) trả lời + xác nhận bước → hai bên thấy, chuỗi băm khớp")
    def deal_room():
        # v1.68.0 — hai vai ở HAI ngữ cảnh trình duyệt riêng (như hai điện thoại): khoá đi sau dấu # của link
        page.goto(WEB + "/giao-dich?lat=20.97160&lon=106.28340", wait_until="domcontentloaded", timeout=120_000)
        page.get_by_role("button", name=re.compile("Mở phòng giao dịch")).click()
        page.locator(".dl-made").wait_for(timeout=60_000)
        links = page.locator(".dl-link code").all_inner_texts()
        assert len(links) == 2 and all("#k=" in x for x in links), links
        mine, seller = links
        page.goto(mine, wait_until="domcontentloaded", timeout=120_000)
        page.get_by_label("Câu hỏi").fill("Sổ có đang thế chấp ngân hàng không?")
        page.get_by_role("button", name="Hỏi", exact=True).click()
        page.locator(".dr-qa li", has_text="thế chấp").first.wait_for(timeout=30_000)
        ctx2 = browser.new_context(viewport={"width": 390, "height": 844})
        try:
            p2 = ctx2.new_page()
            watch(p2)                                    # lỗi ở trình duyệt người bán cũng vào báo cáo (rà mã PR #167)
            p2.goto(seller, wait_until="domcontentloaded", timeout=120_000)
            p2.locator(".dr-role.dr-seller").wait_for(timeout=60_000)
            p2.get_by_label("Trả lời câu hỏi").first.fill("Không, đã giải chấp tháng 3")
            p2.get_by_role("button", name="Gửi", exact=True).first.click()
            p2.locator(".dr-a", has_text="giải chấp").wait_for(timeout=30_000)
            p2.get_by_role("button", name=re.compile("Tôi xác nhận bước này đã xong")).first.click()
            p2.locator(".dr-marks span.on").first.wait_for(timeout=30_000)
        finally:
            ctx2.close()
        page.reload(wait_until="domcontentloaded")
        page.locator(".dr-a", has_text="giải chấp").wait_for(timeout=60_000)
        chain = page.locator(".dr-chain").inner_text()
        assert "khớp" in chain, chain
        return f"hỏi → đáp qua 2 trình duyệt, {chain.strip()}"
    deal_room()

    @step("/eudr vẽ ranh trên bản đồ")
    def draw():
        page.goto(WEB + "/eudr", wait_until="networkidle", timeout=180_000)
        ph = page.locator(".wv-ph button")          # bản đồ hoãn nạp tới thao tác đầu tiên
        if ph.count():
            ph.first.click()
        canvas = page.locator(".eu-map canvas").first
        canvas.wait_for(timeout=60_000)
        page.wait_for_timeout(2500)
        # 26/12/2026 (lần 2): vẫn trượt ĐÚNG "2 điểm" — hai góc mất luôn là hai góc DƯỚI tâm: bản đồ bị đẩy xuống, nửa dưới
        # nằm NGOÀI khung nhìn nên cú bấm tọa độ ở đó không tới đâu (bấm lại cũng vậy). Cuộn bản đồ vào giữa màn hình rồi chỉ
        # bấm trong phần giao của bản đồ với khung nhìn.
        canvas.evaluate("el => el.scrollIntoView({block: 'center'})")
        page.wait_for_timeout(800)
        b = canvas.bounding_box()
        vp = page.viewport_size or {"width": 1280, "height": 800}
        top, bot = max(b["y"], 0) + 20, min(b["y"] + b["height"], vp["height"]) - 20
        cx, cy = b["x"] + b["width"] / 2, (top + bot) / 2
        half = max(20, min(50, (bot - top) / 2 - 10))
        # 26/12/2026: trượt 2/7 lượt với "… 2 điểm" — bấm cách nhau 300 ms lúc bản đồ còn đang nạp/chuyển động thì cú bấm bị
        # nuốt (kéo nhẹ / nhấp đúp phóng to), cả chuỗi EUDR phía sau trượt dây chuyền và chặn Render triển khai API.
        # Bấm từng góc rồi CHỜ số điểm tăng; chưa tăng thì bấm lại (tối đa 3 lần). Vẫn đòi đủ 4 điểm + diện tích như cũ.
        def n_pts() -> int:
            m = re.search(r"(\d+)\s*điểm", page.locator(".eu-draw-status").inner_text())
            return int(m[1]) if m else 0
        for dx, dy in ((-half, -half), (half, -half), (half, half), (-half, half)):
            before = n_pts()
            for _ in range(3):
                page.mouse.click(cx + dx, cy + dy)
                try:
                    page.wait_for_function(
                        r"([sel, n]) => { const m = (document.querySelector(sel)?.innerText || '').match(/(\d+)\s*điểm/);"
                        " return m ? +m[1] > n : false; }", arg=[".eu-draw-status", before], timeout=2500)
                    break
                except Exception:                     # noqa: BLE001 — cú bấm bị nuốt → bấm lại đúng chỗ đó
                    page.wait_for_timeout(700)
            page.wait_for_timeout(600)                # > ngưỡng nhấp đúp của bản đồ
        txt = page.locator(".eu-draw-status").inner_text()
        assert "4" in txt and "ha" in txt, txt
        return txt.strip()[-40:]
    draw()

    @step("Kiểm chuẩn EU + sàng lọc phá rừng")
    def screen():
        page.fill("input[placeholder*='Vườn rẫy']", "Vườn thử E2E")
        page.fill("input[placeholder='Họ tên chủ hộ']", "Nguyễn Văn Kiểm")
        page.get_by_role("button", name=re.compile("Kiểm chuẩn EU \\+ sàng lọc")).click()
        try:
            page.locator(".eu-verdict .eu-badge").wait_for(timeout=240_000)      # máy chủ miễn phí lạnh: ~1 phút
        except Exception:
            seen = page.locator("main").inner_text()[:700].replace("\n", " | ")  # 16/12/2026: chẩn đoán khi quá giờ
            raise AssertionError(f"quá 240 s chưa có kết luận EUDR — trang đang hiện: {seen}")
        lv = page.locator(".eu-verdict .eu-badge").inner_text()
        imgs = page.locator(".eu-img img").count()
        # Ảnh vệ tinh phải TẢI XONG thật (Planetary Computer dựng theo yêu cầu, mất vài giây).
        # (CSP production chặn eval → không dùng wait_for_function; hỏi lặp bằng evaluate.)
        for _ in range(90):
            if page.evaluate("() => [...document.querySelectorAll('.eu-img img')].every(i => i.complete && i.naturalWidth > 0)"):
                break
            page.wait_for_timeout(1000)
        else:
            raise AssertionError("ảnh vệ tinh không tải xong sau 90 giây")
        shot(page, "02-eudr-screen")
        return f"mức: {lv.strip()} · ảnh vệ tinh: {imgs}"
    screen()

    @step("Nhập sổ đỏ tay + đối chiếu")
    def landdoc():
        page.locator("label:has-text('Diện tích (m²)') input").fill("10.000")
        page.locator("label:has-text('Mục đích sử dụng') select").select_option("CLN")
        page.locator("label:has-text('Thời hạn') input").fill("lâu dài")
        page.locator("label:has-text('Tên người sử dụng đất') input").fill("Nguyễn Văn Kiểm")
        page.get_by_role("button", name="Đối chiếu với ranh đo").click()
        page.locator(".eu-landdoc .eu-badge").wait_for(timeout=30_000)
        return page.locator(".eu-landdoc .eu-badge").inner_text()
    if not READONLY:
        landdoc()

    @step("Phát hành hồ sơ vườn")
    def issue():
        page.get_by_role("button", name="Phát hành Hồ sơ vườn ký số").click()
        page.get_by_text("Đã phát hành hồ sơ số").wait_for(timeout=240_000)
        t = page.locator(".eu-issued b").first.inner_text()
        state["did"] = re.search(r"mã (\w+)", t).group(1)
        codes = page.locator(".eu-issued code").all_inner_texts()
        state["full"] = next(c for c in codes if "?d=" in c)
        shot(page, "03-issued")
        return state["did"]
    if not READONLY:
        issue()

    @step("Trang hồ sơ: 4 phép kiểm đạt, tên chủ hộ ẩn")
    def dossier_page():
        page.goto(f"{WEB}/h/{state['did']}", wait_until="networkidle", timeout=120_000)
        page.get_by_text("Bản gốc — đã kiểm chứng").wait_for(timeout=60_000)
        assert page.get_by_text("ẩn — chủ hồ sơ giữ đường link đầy đủ").count() == 1
        assert page.get_by_text("Giấy chứng nhận quyền sử dụng đất").count() >= 1
        assert page.get_by_text("Sổ minh bạch (RFC 6962)").count() == 1
        # 5/12/2026: bản lưu sẵn (Vercel) cho lúc máy chủ ngủ — chỉ phần đóng băng, không kèm kết quả kiểm của máy chủ.
        snap = page.request.get(f"{WEB}/h/{state['did']}/snap")
        assert snap.status == 200 and snap.json()["id"] == state["did"] and "verification" not in snap.json(), snap.status
        shot(page, "04-dossier")
    if not READONLY:
        dossier_page()

    @step("Link đầy đủ: chứng minh tên + mục giao hàng")
    def full_link():
        page.goto(state["full"].replace("http://localhost:3000", WEB), wait_until="networkidle", timeout=120_000)
        page.get_by_text("đã chứng minh").first.wait_for(timeout=60_000)
        page.get_by_text("Đợt giao hàng khai cho vườn của bạn").wait_for(timeout=30_000)
    if not READONLY:
        full_link()

    @step("Tải JSON đã ký → /kiem kiểm offline")
    def offline():
        with page.expect_download() as dl:
            page.get_by_role("button", name=re.compile("Tải (bản )?JSON đã ký")).click()
        path = os.path.join(OUT, "dossier.json")
        dl.value.save_as(path)
        page.goto(WEB + "/kiem", wait_until="networkidle")
        page.wait_for_timeout(1500)
        ctx.set_offline(True)                              # tắt mạng thật
        try:
            page.set_input_files("#verify-file", path)
            page.locator(".eu-checks li").first.wait_for(timeout=20_000)
            lines = page.locator(".eu-checks li").all_inner_texts()
        finally:
            ctx.set_offline(False)                         # luôn bật lại, kể cả khi bước này trượt
        shot(page, "05-kiem")
        assert all(l.startswith("✓") for l in lines), lines
        return f"{len(lines)} phép kiểm ✓ khi TẮT MẠNG"
    if not READONLY:
        offline()

    @step("Hỏi đáp EUDR")
    def ask():
        page.goto(WEB + "/eudr?tab=hoi-dap", wait_until="networkidle")
        page.get_by_role("button", name="Vi phạm EUDR bị phạt bao nhiêu?").click()
        page.locator(".eu-answer").wait_for(timeout=30_000)
        a = page.locator(".eu-answer p").inner_text()
        assert re.search(r"4\s*%", a), a           # trợ lý có lúc viết "4 %" (dấu cách hẹp) — e2e-prod 20/11, 22/11
        return a[:60]
    ask()

    @step("Kiểm tệp cả lô (không đăng nhập)")
    def setcheck():
        page.goto(WEB + "/eudr?tab=lo", wait_until="networkidle")
        page.fill("textarea.bat-csv", "ma,vi_do,kinh_do,dien_tich\nA,12.712345,108.061234,1.2\nB,108.061234,12.712345,2\nC,12.71,108.06,6\n")
        page.get_by_role("button", name="Kiểm chuẩn EU").click()
        page.locator(".bat-table").first.wait_for(timeout=30_000)
        head = page.locator(".bat-head").first.inner_text()
        shot(page, "06-set-validate")
        return head
    setcheck()

    @step("Đăng nhập → /lo ghép lô → phát hành chứng thư")
    def lots():
        tok = api("POST", "/api/auth/register", {"email": f"e2e{int(time.time())}@terratwin.vn", "password": "RuongLua#2026x", "name": "E2E"})["access_token"]
        page.goto(WEB + "/")
        page.evaluate(f"localStorage.setItem('terratwin_token', '{tok}')")
        page.goto(WEB + "/lo", wait_until="networkidle")
        page.locator("input[placeholder='EX-2026-001']").fill("EX-E2E-001")
        page.locator("label:has-text('Doanh nghiệp') input").fill("Cty Kiểm thử")
        page.fill("textarea.bat-csv", f"{state['did']}, 3000, 2026-12-10")
        page.get_by_role("button", name="Thêm vào bảng").click()
        page.get_by_role("button", name="Lưu & kiểm cân bằng khối lượng").click()
        page.locator(".bat-head").first.wait_for(timeout=60_000)
        head = page.locator(".bat-head").first.inner_text()
        shot(page, "07-lot")
        if "đủ điều kiện" not in head:
            return f"lô không đủ điều kiện (đúng nếu vườn 'cần xem lại'): {head}"
        page.get_by_role("button", name="Phát hành chứng thư lô hàng").click()
        page.locator(".eu-badge", has_text="Đã có chứng thư").wait_for(timeout=60_000)
        page.get_by_role("link", name="Mở chứng thư").click()
        page.get_by_text("CHỨNG THƯ LÔ HÀNG").first.wait_for(timeout=60_000)
        page.fill("#lot-check-did", state["did"])
        page.get_by_role("button", name="Kiểm", exact=True).click()
        page.locator(".dos-verify-inline").wait_for(timeout=30_000)
        r = page.locator(".dos-verify-inline").inner_text()
        shot(page, "08-lot-cert")
        assert r.startswith("✓"), r
        return r[:80]
    if not READONLY:
        lots()

    @step("Trang Hôm nay: đất trước — nhật ký sống các thửa mẫu (khách), EUDR chỉ là lối tắt Doanh nghiệp")
    def today():
        # Báo cáo 12/10/2026, mục 9: vòng đếm ngược EUDR (.hn-ring) chỉ hiện cho doanh nghiệp đã có bộ vườn / lô hàng.
        # Chế độ GHI (19/10/2026): bước lô hàng đã đăng nhập một doanh nghiệp CÓ lô → token còn trong trình duyệt. Kiểm
        # cả hai phía: doanh nghiệp có lô THẤY vòng đếm ngược; xoá token rồi kiểm phía khách như cũ.
        page.goto(WEB + "/")
        biz_tok = page.evaluate("localStorage.getItem('terratwin_token')")
        biz = ""
        if biz_tok:
            page.goto(WEB + "/hom-nay", wait_until="networkidle", timeout=120_000)
            page.locator(".hn-ring").first.wait_for(timeout=60_000)
            biz = " · doanh nghiệp có lô thấy vòng đếm ngược"
            page.evaluate("localStorage.removeItem('terratwin_token')")
        page.goto(WEB + "/hom-nay", wait_until="networkidle", timeout=120_000)
        page.locator(".hn-quick").first.wait_for(timeout=60_000)
        page.locator(".hn-sample").first.wait_for(timeout=60_000)          # 30/11/2026: lưới thẻ thay danh sách .wh-samples li
        n = page.locator(".hn-sample").count()
        rings = page.locator(".hn-ring").count()
        page.wait_for_timeout(800)
        shot(page, "13-today")
        assert n >= 6, f"{n} thửa mẫu"
        assert rings == 0, "khách thấy vòng đếm ngược EUDR"
        # Kiểm 24/10/2026 việc 3: câu mở đầu ghi "6 thửa mẫu" trong khi tiêu đề ghi 8 — một nguồn số cho cả ba chỗ.
        lede, h2 = page.locator(".hn-hero .doc-lede").first.inner_text(), page.locator(".hn-plots h2").first.inner_text()
        assert f"{n} thửa mẫu" in lede and h2.startswith(f"{n} thửa mẫu"), f"lệch số thửa mẫu: {n} dòng · '{lede[-40:]}' · '{h2[:40]}'"
        return f"{n} thửa mẫu sống · {page.locator('.hn-biz .hn-tile').count()} lối tắt Doanh nghiệp{biz}"
    today()

    @step("Trang công khai không mang chữ của bài dự thi; link 'thẻ mô hình' đủ tương phản")
    def public_wording():
        # Kiểm A–Z 21/11/2026, P0-3: "Câu giám khảo sẽ hỏi", "một phiên Claude khác gán"; link mặc định xanh đậm trên nền tối.
        bad = []
        for path in ("/", "/mo-hinh", "/dung-thu", "/thi-diem", "/kiem"):
            page.goto(WEB + path, wait_until="networkidle", timeout=120_000)
            page.wait_for_timeout(1500)
            # 30/11/2026: thẻ mô hình thu gọn bằng <details> — mở hết để chữ ẩn trong thẻ vẫn được kiểm.
            page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            txt = page.locator("body").inner_text()
            # 16/12/2026: v1.28.1 làm sập /mo-hinh ("e.replace is not a function") mà bước này vẫn đạt — trang lỗi không chứa
            # chữ cấm. Nay đòi trang KHÔNG hiện màn lỗi và /mo-hinh có thẻ mô hình thật.
            assert "Có gì đó trục trặc" not in txt, f"{path}: trang hiện màn lỗi"
            if path == "/mo-hinh":
                assert page.locator(".mc-card").count() >= 5, "/mo-hinh không hiện thẻ mô hình nào"
            bad += [f"{path}: {w}" for w in ("giám khảo", "cuộc thi", "Claude") if w.lower() in txt.lower()]
        page.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        col = page.locator(".lp3-note a").first.evaluate("e => getComputedStyle(e).color")
        assert not bad, bad
        assert col not in ("rgb(0, 0, 238)", "rgb(85, 26, 139)"), f"link vẫn màu mặc định {col}"
        return f"5 trang sạch · link {col}"
    public_wording()

    @step("Trang đầu → 'Kiểm một tin đăng' mở thửa mẫu đúng tab Kiểm chứng, tab không bị ép")
    def try_now():
        page.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        page.get_by_role("button", name=re.compile("Kiểm một tin đăng")).first.click()
        page.locator(".pw-tabs").wait_for(timeout=60_000)
        skip = page.get_by_role("button", name="Bỏ qua")
        if skip.count():
            skip.first.click()
        page.wait_for_timeout(1500)
        sel = page.get_by_role("tab", selected=True).inner_text()
        hgt = page.evaluate("Math.round(document.querySelector('.pw-tabs').getBoundingClientRect().height)")
        offsite = page.locator(".offsite").count()
        assert "Kiểm chứng" in sel, sel
        assert hgt >= 40, f"thanh tab bị ép còn {hgt}px"
        page.locator(".lc textarea").wait_for(timeout=30_000)
        # Kịch bản demo: dán tin ở Kiểm chứng → sang Hồ sơ xem radar → QUAY LẠI Kiểm chứng. Thẻ dựng lại theo tab từng làm
        # mất trắng chữ đã dán (26/10/2026).
        page.locator(".lc textarea").fill("Đất cao ráo, không bao giờ ngập.")
        page.get_by_role("tab", name=re.compile("Hồ sơ")).click()
        page.get_by_role("tab", name=re.compile("Kiểm chứng")).click()
        kept = page.locator(".lc textarea").input_value(timeout=30_000)
        assert "không bao giờ ngập" in kept, f"đổi tab mất chữ tin đã dán: '{kept}'"
        return f"tab {sel.strip()} · cao {hgt}px · khung 'ngoài phạm vi': {offsite} · đổi tab giữ chữ tin"
    try_now()

    @step("Thẻ thửa sau lượt quét sâu: lũ từ thượng nguồn NGUY HIỂM (giả lập) → không 'yên', có 'NGUY HIỂM'")
    def badge_upstream_danger():
        # Kiểm A–Z lần 2 (22/11/2026): 5 hiểm hoạ thời tiết yên + lũ thượng nguồn nguy hiểm mà thẻ vẫn "7 ngày tới: yên".
        # Giả lập TRONG TRÌNH DUYỆT: lượt quét sâu được thay bằng lượt nhanh (nhanh, cùng thửa) có chèn thêm mối nguy hiểm —
        # không ghi gì lên máy chủ, chạy được cả production.
        ctx5 = browser.new_context(viewport={"width": 1366, "height": 860})
        pg = watch(ctx5.new_page())

        def deep(route):
            url = route.request.url.replace("deep=true&", "").replace("?deep=true", "?")
            resp = route.fetch(url=url)
            j = resp.json()
            mod = {"id": "upstream_flood", "name": "Lũ từ thượng nguồn", "icon": "🏔️", "group": "B", "risk_level": "danger",
                   "headline": "Thượng nguồn đang mưa rất lớn và nước sẽ dồn về đây (giả lập E2E)", "recommendation": "Kê cao tài sản",
                   "is_real": True, "threat": True, "status": "ok", "risk_dates": []}
            j["modules"] = [m for m in j.get("modules", []) if m.get("id") != "upstream_flood"] + [mod]
            j["alerts"] = [mod] + [a for a in j.get("alerts", []) if a.get("id") != "upstream_flood"]
            j["terrascore"]["other_threats"] = [{"id": "upstream_flood", "name": "Lũ từ thượng nguồn", "risk_level": "danger"}]
            if j["terrascore"].get("grade") in (None, "—"):         # lượt nhanh chưa có điểm → thẻ không hiện; ca cần thử là hạng A
                j["terrascore"].update(score=100, grade="A", real_data_ratio=1.0)
            route.fulfill(response=resp, json=j)
        pg.route("**/api/scan?deep=true*", deep)
        try:
            pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
            pg.get_by_role("button", name=re.compile("Xem ngay")).first.click()
            pg.locator(".terra-7d .terra-grade").first.wait_for(timeout=120_000)
            pg.wait_for_function("() => /NGUY HIỂM/.test(document.querySelector('.terra-7d .terra-grade')?.textContent || '')",
                                 timeout=120_000)
            head = pg.locator(".terra-7d .terra-grade").first.inner_text()
            small = pg.locator(".terra-7d .terra-real").first.inner_text()
            pg.locator(".terra-7d").first.screenshot(path=os.path.join(OUT, "20-the-lu-thuong-nguon-nguy-hiem.png"))
        finally:
            ctx5.close()
        assert "yên" not in head and "NGUY HIỂM" in head and "lũ từ thượng nguồn" in head, head
        assert "5 hiểm hoạ thời tiết" in small, small
        return f"thẻ: '{head}' · '{small[:60]}'"
    badge_upstream_danger()

    @step("Bước 4 kịch bản demo: tin mẫu → Hồ sơ đất số ký số → 'Bản gốc' → /kiem đạt → sửa 1 chữ số → 'ĐÃ BỊ SỬA'")
    def demo_step4():
        # Kiểm A–Z 21/11/2026, P2-3 (docs/KICH_BAN_DEMO.md 1:45–2:25). CHỈ chạy E2E cục bộ (CSDL mới tinh) — KHÔNG phát hành
        # hồ sơ thử trên production (sổ minh bạch chỉ thêm, không xoá được).
        ctx4 = browser.new_context(viewport={"width": 1366, "height": 860}, accept_downloads=True)
        pg = watch(ctx4.new_page())
        try:
            pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
            pg.get_by_role("button", name=re.compile("Kiểm một tin đăng")).first.click()
            pg.locator(".lc textarea").wait_for(timeout=60_000)
            skip = pg.get_by_role("button", name="Bỏ qua")
            if skip.count():
                skip.first.click()
            pg.get_by_role("button", name=re.compile("Đối chiếu với số đo")).click()
            pg.locator(".lc .wh-sum").wait_for(timeout=180_000)
            pg.get_by_role("button", name=re.compile("Đưa kết quả vào Hồ sơ đất số")).click()
            pg.wait_for_url(re.compile(r"/h/\w+"), timeout=240_000)
            did = re.search(r"/h/(\w+)", pg.url).group(1)
            pg.get_by_text("Bản gốc — đã kiểm chứng").wait_for(timeout=90_000)
            with pg.expect_download() as dl:
                pg.get_by_role("button", name="Tải JSON đã ký").first.click()
            goc = os.path.join(OUT, "ho-so-dat-goc.json")
            dl.value.save_as(goc)
            doc = json.load(open(goc, encoding="utf-8"))

            def sua_mot_so(o):          # đổi đúng MỘT chữ số đầu tiên tìm thấy trong facts
                if isinstance(o, dict):
                    for k, v in o.items():
                        if isinstance(v, bool):
                            continue
                        if isinstance(v, (int, float)):
                            o[k] = v + 1
                            return True
                        if sua_mot_so(v):
                            return True
                elif isinstance(o, list):
                    for x in o:
                        if sua_mot_so(x):
                            return True
                return False
            assert sua_mot_so(doc["facts"]), "facts không có số nào để sửa"
            sua = os.path.join(OUT, "ho-so-dat-da-sua.json")
            json.dump(doc, open(sua, "w", encoding="utf-8"), ensure_ascii=False)

            pg.goto(WEB + "/kiem", wait_until="networkidle", timeout=120_000)
            pg.set_input_files("#verify-file", goc)
            pg.locator(".eu-checks li").first.wait_for(timeout=30_000)
            goc_lines = pg.locator(".eu-checks li").all_inner_texts()
            pg.goto(WEB + "/kiem", wait_until="networkidle", timeout=120_000)
            pg.set_input_files("#verify-file", sua)
            pg.locator(".eu-checks li").first.wait_for(timeout=30_000)
            sua_txt = pg.locator("body").inner_text()
            pg.screenshot(path=os.path.join(OUT, "19-kiem-da-sua.png"), full_page=False)
        finally:
            ctx4.close()
        assert any("khớp mã băm" in x for x in goc_lines) and not any("ĐÃ BỊ SỬA" in x for x in goc_lines), goc_lines
        assert "ĐÃ BỊ SỬA" in sua_txt, "tệp sửa 1 chữ số mà /kiem không báo"
        return f"hồ sơ {did}: bản gốc ✓ · sửa 1 chữ số → ĐÃ BỊ SỬA"
    if not READONLY:
        demo_step4()

    @step("Máy chủ đang thức: 'Đối chiếu với số đo' hỏng 3 lần rồi thông → hiện 'đang đánh thức', ra kết quả demo, không báo lỗi")
    def wake_then_check():
        # Kiểm A–Z 21/11/2026, P0-2: API Render ngủ → lần bấm đầu báo "Không kết nối được máy chủ". Giả lập đúng kiểu
        # Render lúc thức: 503 trang HTML KHÔNG kèm CORS (trình duyệt thấy lỗi mạng) 3 lần, lần 4 cho qua máy chủ thật.
        # /api/listing/check chỉ tính toán, không ghi — chạy được cả production.
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        pg = ctx.new_page()
        hong = {"n": 0}

        def route(r):
            if r.request.method == "POST" and hong["n"] < 3:
                hong["n"] += 1
                return r.fulfill(status=503, content_type="text/html", body="<html>Service waking up</html>")
            return r.continue_()
        pg.route("**/api/listing/check**", route)
        pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        pg.get_by_role("button", name=re.compile("Kiểm một tin đăng")).first.click()
        pg.locator(".lc textarea").wait_for(timeout=60_000)
        skip = pg.get_by_role("button", name="Bỏ qua")
        if skip.count():
            skip.first.click()
        pg.get_by_role("button", name=re.compile("Đối chiếu với số đo")).click()
        pg.locator(".tt-wake").wait_for(timeout=20_000)                 # thông báo chờ, không phải lỗi
        # 5/12/2026: tin mẫu có bản lưu sẵn (app/c/tin-mau) → kết quả có thể hiện NGAY kèm ghi chú "Kết quả lưu sẵn" (lần
        # chạy 257, ccfcc8f: bài cũ đọc kết quả lúc mới hỏng 1 lần → n=1). Chờ máy chủ THẬT trả lời: nút hết "Đang đối
        # chiếu…", ghi chú lưu sẵn biến mất.
        luu_san = pg.locator(".lc-cached").count()
        pg.get_by_role("button", name="Đối chiếu với số đo").wait_for(timeout=120_000)
        pg.locator(".lc .wh-sum").wait_for(timeout=10_000)
        assert pg.locator(".lc-cached").count() == 0, "vẫn hiện bản lưu sẵn dù máy chủ đã trả lời"
        tong = pg.locator(".lc .wh-sum").inner_text()
        # v1.29.0: tin mẫu ghi "1,9 tỷ" cho 250 m² (7,6 triệu/m²) — khối "Giá này so với khu vực" phải so được với huyện
        # Cẩm Giàng (bảng tĩnh data/price_reference.json, không gọi dịch vụ ngoài → chạy cả trên CSDL mới tinh)
        gia = pg.locator(".px .px-msg").inner_text(timeout=10_000)
        assert "thấp hơn khoảng" in gia and "Cẩm Giàng" in gia, gia
        # v1.30.0: câu nên hỏi người bán (có câu về giá rẻ) + nút gửi kết quả dạng ảnh
        so_cau = pg.locator(".sq-list li").count()
        assert so_cau >= 3 and "Vì sao giá thấp" in pg.locator(".sq-list").inner_text(), so_cau
        assert pg.get_by_role("button", name=re.compile("Gửi kết quả")).count() == 1
        # v1.32.0: thẻ thông tin đọc bằng CRF (diện tích 250 m², giá 1,9 tỷ) + độ "nổ" của lời rao (tin mẫu: trung tính)
        the = pg.locator(".lf-grid").inner_text(timeout=10_000)
        assert "250" in the and "1,9" in the, the
        assert pg.locator(".hy .px-msg").count() == 1
        err = pg.locator(".lc .bat-err").count()
        pg.wait_for_timeout(500)
        con_thong_bao = pg.locator(".tt-wake").count()
        ctx.close()
        assert hong["n"] == 3, hong
        assert err == 0, "vẫn báo lỗi dù lần thử sau đã thông"
        assert con_thong_bao == 0, "thông báo 'đang đánh thức' không tắt"
        # Kịch bản demo (docs/KICH_BAN_DEMO.md): trên BẢN CHÍNH THỨC tin mẫu Yagi phải ra đúng câu này. E2E cục bộ chạy
        # CSDL mới tinh, CHƯA có lịch sử nước radar của thửa → "không bao giờ ngập" chỉ là "không đủ dữ liệu" (lần chạy
        # 161, ce5d678: "0 mâu thuẫn · 2 khớp · 3 không đủ dữ liệu") — ở đó chỉ kiểm có kết quả đủ ba loại, không lỗi.
        if READONLY:
            assert "2 mâu thuẫn · 2 khớp · 1 không đủ dữ liệu" in tong, tong
        else:
            assert re.search(r"\d+ mâu thuẫn · \d+ khớp · \d+ không đủ dữ liệu", tong), tong
        return f"hỏng {hong['n']} lần rồi thông · {tong} · giá: {gia[:60]}" + (" · bản lưu sẵn hiện trước" if luu_san else "")
    wake_then_check()

    @step("Trang đầu → 'Xem ngay' (thửa mẫu Tuệ Tĩnh): không lớp phủ nào chặn bấm, lịch sử nước TỰ đọc (không phải bấm nút)")
    def try_hue():   # tên cũ: thửa mẫu trang đầu là Huế tới 29/10/2026
        # Báo cáo kiểm toàn bộ 12/10/2026, mục 3–4: hộp hướng dẫn từng che cả màn sau khi đã chọn thửa; lịch sử
        # nước bắt bấm nút rồi chờ ~150 s. Ngữ cảnh mới = lần đầu vào (chưa có cờ đã xem hướng dẫn).
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        pg = watch(ctx.new_page())
        pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        pg.get_by_role("button", name=re.compile("Xem ngay")).first.click()
        pg.locator(".pw-tabs").wait_for(timeout=60_000)
        pg.wait_for_timeout(2500)
        covered = pg.evaluate("""(() => { const pts = ['.pw-tabs', '.pw-map canvas'].map((s) => document.querySelector(s)).filter(Boolean);
            return pts.filter((el) => { const r = el.getBoundingClientRect(); const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
              return !el.contains(hit) && !(hit && hit.closest('.maplibregl-map')); }).length; })()""")
        assert covered == 0, f"{covered} vùng bị lớp phủ che"
        pg.get_by_role("tab", name=re.compile("Canh đất")).click()     # bấm được ngay → không bị chặn
        pg.locator(".wh-here").wait_for(timeout=30_000)
        pg.get_by_role("tab", name=re.compile("Hồ sơ")).click()
        pg.locator(".wh").first.wait_for(timeout=60_000)
        button = pg.get_by_role("button", name=re.compile("Xem lịch sử nước")).count()
        assert button == 0, "vẫn còn nút bắt bấm 'Xem lịch sử nước'"
        assert pg.get_by_role("button", name=re.compile("Xem đất có đổi khác")).count() == 0, "ô loại đất vẫn bắt bấm"
        pg.locator(".lc2 .wh-sum, .lc2 .doc-note").first.wait_for(timeout=90_000)   # loại đất tự chạy xong
        pg.locator("section.wh .wh-plain, section.wh .wh-sum, .wh-prog").first.wait_for(timeout=60_000)
        pg.wait_for_timeout(1500)
        pg.screenshot(path=os.path.join(OUT, "18-xem-ngay-hue.png"), full_page=False)
        co_kq = pg.locator("section.wh .wh-plain, section.wh .wh-sum").count() > 0
        state_txt = "đã có kết quả" if co_kq else "đang tự đọc (có thanh tiến độ)"
        if pg.locator("section.wh .wh-list li").count():            # có đợt nước → có lời mời xác nhận từng đợt (17/10/2026)
            assert pg.locator("section.wh p.wh-cf-note").count() == 1, "thiếu lời mời 'ruộng có ngập đợt này không'"
            state_txt += " · có lời mời xác nhận từng đợt"
        if co_kq and pg.locator("section.wh .wh-points li").count():
            # P2-1 (kiểm A–Z 21/11/2026): lời thường trước — 3 gạch đầu dòng; số kỹ thuật (dB) ẩn tới khi bấm mở
            assert pg.locator("section.wh .wh-points li").count() == 3
            sec = pg.locator("section.wh").first
            so_do = re.compile(r"VV (phân vị \d+|trung vị) thấp nhất")
            assert not so_do.search(sec.inner_text()), "số đo kỹ thuật (VV … dB) vẫn hiện khi chưa bấm mở"
            sec.get_by_role("button", name=re.compile("Chi tiết kỹ thuật")).click()
            pg.wait_for_timeout(300)
            if sec.locator(".wh-list li").count():
                assert so_do.search(sec.inner_text()), "bấm 'Chi tiết kỹ thuật' mà không hiện số đo"
            state_txt += " · 3 gạch lời thường, kỹ thuật thu gọn"
        ctx.close()
        return f"không lớp phủ che · lịch sử nước {state_txt}"
    try_hue()

    @step("Thửa Quảng Điền: lịch sử nước có đợt + lời mời xác nhận (khách thấy nút, bấm hiện ô tạo tài khoản); ô tìm kiếm đọc link Google Maps")
    def confirm_and_maplink():
        # 17–18/10/2026: xác nhận từng đợt nước (chỉ người đăng nhập bấm được) + đọc link "địa điểm" Google Maps (lỗi cũ ra
        # toạ độ (1, 1)). CHỈ ĐỌC: không bấm xác nhận, không chọn thửa.
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        pg = watch(ctx.new_page())
        pg.goto(WEB + "/plot/16.57510,107.49520", wait_until="domcontentloaded", timeout=120_000)
        pg.locator("section.wh .wh-list li").first.wait_for(timeout=180_000)      # thửa mẫu đã hâm nóng (warm-demo)
        n = pg.locator("section.wh .wh-list li").count()
        assert pg.locator("section.wh p.wh-cf-note").count() == 1, "thiếu lời mời xác nhận từng đợt"
        # 14/11/2026: khách THẤY nút ngay (người được mời hay bỏ cuộc ở bước tìm nút đăng nhập); bấm → hiện ô tạo tài khoản
        # tại chỗ, CHƯA gửi gì. Không điền ô (không tạo tài khoản, không ghi xác nhận).
        assert pg.locator("section.wh .wh-cf").count() == 3 * n, "khách phải thấy 3 nút trả lời ở mỗi đợt"
        assert pg.locator("section.wh form.wh-auth").count() == 0, "ô tạo tài khoản không được hiện trước khi bấm"
        pg.locator("section.wh .wh-cf").first.click()
        pg.locator("section.wh form.wh-auth").first.wait_for(timeout=10_000)
        assert pg.locator("section.wh form.wh-auth input[type=email]").count() == 1, "bấm khi chưa đăng nhập phải hiện ô email"
        assert pg.get_by_role("button", name=re.compile("Mời người ở đó xác nhận")).count() == 1, "thiếu nút mời xác nhận"
        pg.goto(WEB + "/", wait_until="domcontentloaded", timeout=120_000)
        q = pg.locator("input.start-q").first
        q.wait_for(timeout=60_000)
        pg.wait_for_timeout(2500)                                                  # chờ React gắn sự kiện
        q.click()
        q.fill("https://www.google.com/maps/place/Hu%E1%BA%BF/@16.4637,107.5909,15z/data=!3m1!4b1!8m2!3d16.4498!4d107.5623")
        hit = pg.locator(".start-hits button").first
        hit.wait_for(timeout=10_000)
        label = hit.inner_text()
        assert "16.4498" in label and "107.5623" in label, f"đọc sai link Google Maps: {label}"
        ctx.close()
        return f"{n} đợt nước · lời mời có, nút ẩn với khách · link Google Maps → {label}"
    confirm_and_maplink()

    @step("Khu làm việc thửa đất: bản đồ lớn + chương")
    def workspace():
        page.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        page.locator(".start-quick button").first.click()
        page.locator(".pw-tabs").wait_for(timeout=60_000)
        skip = page.get_by_role("button", name="Bỏ qua")          # màn hướng dẫn lần đầu
        if skip.count():
            skip.first.click()
        page.locator(".pw-map canvas").first.wait_for(timeout=60_000)
        page.wait_for_timeout(6000)
        shot(page, "14-workspace", full=False)
        page.get_by_role("tab", name=re.compile("Chuyên sâu")).click()
        page.locator(".pw-mod").first.wait_for(timeout=30_000)
        shot(page, "15-workspace-tools", full=False)
        return f"{page.locator('.pw-mod').count()} công cụ"
    workspace()

    @step("Chuyên sâu → 'Phân tích sâu': 4 tab con đủ 12 cặp chuyển (lũ) + mô-đun không hiểm hoạ + mọi nút chỉ-đọc → không sập")
    def insights_tabs():
        # Quét 23/11/2026 (P0): bấm "📈 Bất thường" / "🎯 Cần gì để an toàn" / "⏳ Xác suất từ lịch sử" → "Có gì đó trục trặc"
        # (TypeError đọc .map của dữ liệu tab CŨ). Lỗi nằm ở từng CẶP chuyển tab → chuỗi 13 lượt bấm phủ đủ 12 cặp có thứ tự
        # của 4 tab (0→1→2→3→0→2→1→3→2→0→3→1→0) thay vì 24 hoán vị × 4 lượt gọi API. CHỈ ĐỌC: không bấm Góp ý / gửi gì.
        ctx6 = browser.new_context(viewport={"width": 1366, "height": 860})
        pg = watch(ctx6.new_page())
        errs: list[str] = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        pg.get_by_role("button", name=re.compile("Xem ngay")).first.click()
        pg.locator(".pw-tabs").wait_for(timeout=120_000)
        skip = pg.get_by_role("button", name="Bỏ qua")
        if skip.count():
            skip.first.click()
        pg.get_by_role("tab", name=re.compile("Chuyên sâu")).click()
        pg.locator(".pw-mod").first.wait_for(timeout=60_000)

        def ok(where):
            assert not pg.get_by_text("Có gì đó trục trặc").count(), f"SẬP ở {where}: {errs[:2]}"
            assert not errs, f"lỗi trang ở {where}: {errs[:2]}"

        def open_mod(rx):
            pg.locator(".pw-mod", has=pg.locator("b", has_text=rx)).first.click()   # 30/11/2026: khớp TÊN, không khớp dòng mô tả
            pg.locator(".insights .in-tabs button").first.wait_for(timeout=180_000)
            ok(f"mở mô-đun {rx.pattern}")

        tabs = pg.locator(".insights .in-tabs button")
        done = ".insights .in-head, .insights .in-empty, .insights .err"
        open_mod(re.compile("lũ/ngập sớm"))
        assert tabs.count() == 4, [b.inner_text() for b in tabs.all()]
        for i in (0, 1, 2, 3, 0, 2, 1, 3, 2, 0, 3, 1, 0):
            tabs.nth(i).click()
            pg.wait_for_timeout(250)              # lỗi cũ nổ ở lần vẽ NGAY sau khi bấm
            ok(f"tab {tabs.nth(i).inner_text()}")
        names = []
        for i in range(4):                         # từng tab tải xong hẳn, chụp ảnh
            tabs.nth(i).click()
            pg.locator(done).first.wait_for(timeout=180_000)
            pg.wait_for_timeout(400)
            ok(f"tab {tabs.nth(i).inner_text()} (đã tải)")
            pg.locator(".insights").screenshot(path=os.path.join(OUT, f"21-phan-tich-sau-{i + 1}.png"))
            names.append(tabs.nth(i).inner_text().strip())
        # Đang ở tab hiểm hoạ → sang mô-đun KHÔNG hiểm hoạ (chỉ còn "Bất thường") rồi quay lại
        tabs.nth(0).click()
        open_mod(re.compile("năng suất"))
        assert tabs.count() == 1, [b.inner_text() for b in tabs.all()]
        pg.locator(done).first.wait_for(timeout=180_000)
        ok("mô-đun năng suất")
        pg.locator(".insights").screenshot(path=os.path.join(OUT, "21-phan-tich-sau-5-nang-suat.png"))
        open_mod(re.compile("lũ/ngập sớm"))
        tabs.nth(3).click()
        pg.wait_for_timeout(250)
        ok("quay lại lũ → Bất thường")
        # Mọi nút chỉ-đọc còn lại của chương: "Xem sâu hơn" (8 nút) + Toàn cảnh / Chi tiết công cụ
        deep = pg.locator(".deep-tabs button")
        n_deep = deep.count()
        for i in range(n_deep):
            deep.nth(i).click()
            pg.wait_for_timeout(1200)
            ok(f"Xem sâu hơn: {deep.nth(i).inner_text()}")
            deep.nth(i).click()                    # bấm lại = đóng
        pg.locator(".tabs button", has_text="Toàn cảnh").first.click()
        pg.wait_for_timeout(2000)
        ok("Toàn cảnh")
        pg.locator(".tabs button", has_text="Chi tiết công cụ").first.click()
        pg.wait_for_timeout(1000)
        ok("Chi tiết công cụ")
        ctx6.close()
        return f"4 tab ({' · '.join(names)}) × 12 cặp chuyển + năng suất (1 tab) + {n_deep} nút 'Xem sâu hơn' + Toàn cảnh: không sập"
    insights_tabs()

    @step("Canh đất → 'Xem độ ẩm tán lá 10 m' (S10 ①): ảnh 20 m đo gốc cạnh ảnh 10 m làm sắc, hoặc nói rõ vì sao chưa có")
    def moisture():
        # 20/10/2026: NDMI 10 m bật sau phép kiểm Wald đăng ký trước (s2_sharpen_result.json). CHỈ ĐỌC (GET).
        ctx = browser.new_context(viewport={"width": 1366, "height": 860})
        pg = watch(ctx.new_page())
        pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)     # /plot/… là Sổ tay thửa, không có khu làm việc
        pg.get_by_role("button", name=re.compile("Xem ngay")).first.click()
        pg.locator(".pw-tabs").wait_for(timeout=120_000)
        skip = pg.get_by_role("button", name="Bỏ qua")
        if skip.count():
            skip.first.click()
        # Ảnh nền độ phân giải cao thật phải nói ngày chụp (21/10/2026). Mềm: dịch vụ Esri hỏng thì dòng này không hiện.
        try:
            pg.locator(".pw-basemap").first.wait_for(timeout=30_000)
            basemap = pg.locator(".pw-basemap").first.inner_text()
            assert "Ảnh nền" in basemap, basemap
        except Exception:  # noqa: BLE001
            basemap = "(không đọc được dòng ảnh nền)"
        pg.get_by_role("tab", name=re.compile("Canh đất")).click()
        pg.get_by_role("button", name=re.compile("Xem độ ẩm tán lá 10 m")).click()
        pg.locator("section.mm .mm-pair, section.mm .doc-note, section.mm .bat-err").first.wait_for(timeout=180_000)
        retried = ""
        err_txt = pg.locator("section.mm .bat-err").first.inner_text() if pg.locator("section.mm .bat-err").count() else ""
        if "request/phút" in err_txt or "Không kết nối được máy chủ" in err_txt:
            # Bộ giới hạn 120 lượt/phút/IP — hoặc (23/10 và 25/10/2026) lớp proxy của Render trả lỗi KHÔNG kèm CORS khi
            # một IP vừa dội ~20 yêu cầu ở bước khu làm việc (cả bộ E2E chạy từ MỘT IP). Làm như người dùng: chờ rồi bấm
            # Thử lại MỘT lần; vẫn hỏng thì trượt thật. Ghi rõ vào kết quả để không che chuyện đã phải thử lại.
            pg.wait_for_timeout(65_000)
            pg.locator("section.mm").get_by_role("button", name="Thử lại").click()
            pg.locator("section.mm .mm-pair, section.mm .doc-note, section.mm .bat-err").first.wait_for(timeout=180_000)
            retried = f" · ĐÃ THỬ LẠI 1 lần sau lỗi: {err_txt[:60]}"
        pg.wait_for_timeout(800)
        pg.screenshot(path=os.path.join(OUT, "19-do-am-10m.png"), full_page=False)
        if pg.locator("section.mm .mm-pair").count():
            sizes = pg.evaluate("Array.from(document.querySelectorAll('section.mm canvas')).map((c) => c.width)")
            assert sizes == [32, 64], f"lưới sai: {sizes}"
            ctx.close()
            return f"ảnh 20 m (32 ô) cạnh ảnh 10 m (64 ô) · {basemap[:90]}{retried}"
        assert not pg.locator("section.mm .bat-err").count(), pg.locator("section.mm .bat-err").inner_text()
        msg = pg.locator("section.mm .doc-note").first.inner_text()
        ctx.close()
        return f"không có ảnh quang mây — nói rõ: {msg[:80]}{retried}"
    moisture()

    @step("Khu làm việc trên điện thoại: tấm trượt 3 nấc, không tràn ngang")
    def phone_workspace():
        m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = watch(m.new_page())
        pg.goto(WEB + "/", wait_until="networkidle", timeout=120_000)
        pg.locator(".start-quick button").first.click()
        pg.locator(".pw-tabs").wait_for(timeout=60_000)
        skip = pg.get_by_role("button", name="Bỏ qua")
        if skip.count():
            skip.first.click()
        pg.wait_for_timeout(1500)
        h = lambda: pg.evaluate("Math.round(document.querySelector('.pw-panel').getBoundingClientRect().height)")  # noqa: E731
        half = h()
        pg.locator(".pw-grip").click()                 # nửa màn → toàn màn
        pg.wait_for_timeout(500)
        full = h()
        pg.locator(".pw-grip").click()                 # toàn màn → thu gọn
        pg.wait_for_timeout(500)
        peek = h()
        pg.get_by_role("tab", name=re.compile("Kiểm chứng")).click()   # bấm tab khi thu gọn → mở nửa màn
        pg.wait_for_timeout(500)
        back = h()
        w = pg.evaluate("document.documentElement.scrollWidth")
        pg.screenshot(path=os.path.join(OUT, "17-phone-workspace.png"), full_page=False)
        m.close()
        assert peek < 220 < half < full, (peek, half, full)
        assert abs(back - half) < 8, (back, half)
        assert w <= 392, w
        return f"thu gọn {peek}px · nửa {half}px · toàn {full}px"
    phone_workspace()

    @step("Phiếu góp ý không chọn sẵn đáp án (chỉ chấm điểm → chưa gửi được)")
    def feedback_no_preselect():
        # Kiểm A–Z 21/11/2026: phiếu cũ chọn sẵn "sẽ dùng" + "không có chỗ khó". KHÔNG bấm gửi — chạy được cả production.
        out = []
        for path in ("/dung-thu", "/thi-diem"):
            page.goto(WEB + path, wait_until="networkidle", timeout=120_000)
            form = page.locator("form.pk-formgrid")
            assert form.locator("input[name=would]:checked").count() == 0, f"{path}: 'có dùng' chọn sẵn"
            assert form.locator("input[name=hardest]:checked").count() == 0, f"{path}: 'chỗ khó' chọn sẵn"
            form.locator("input[name=ease]").nth(3).check()
            form.locator("input[name=trust]").nth(4).check()
            btn = form.get_by_role("button", name="Gửi góp ý")
            assert btn.is_disabled(), f"{path}: nút gửi mở khi còn thiếu câu"
            note = form.locator("p[role=status]").first.inner_text()
            assert "có dùng không" in note and "chỗ khó nhất" in note, note
            out.append(path)
        return " · ".join(out)
    feedback_no_preselect()

    @step("Ảnh điện thoại (390 px) không tràn ngang")
    def phone():
        m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
        pg = watch(m.new_page())
        over = []
        for path, name in (("/", "09-phone-landing"), ("/eudr", "10-phone-eudr"), *( [(f"/h/{state['did']}", "11-phone-dossier")] if state.get("did") else []), ("/kiem", "12-phone-kiem"), ("/hom-nay", "16-phone-today")):
            pg.goto(WEB + path, wait_until="networkidle", timeout=120_000)
            pg.wait_for_timeout(1500)
            w = pg.evaluate("document.documentElement.scrollWidth")
            if w > 392:
                over.append(f"{path}:{w}px")
            pg.screenshot(path=os.path.join(OUT, f"{name}.png"), full_page=False)
        m.close()
        assert not over, over
    phone()

    @step("Điện thoại trong trình duyệt NHÚNG ZALO (Android, không nhận giọng trong trình duyệt): 9 trang không tràn, nút đủ lớn, hỏi được")
    def zalo_phone():
        # v1.69.0 — người dùng Việt mở link TerraTwin ngay trong Zalo: WebView Android, màn cảm ứng, KHÔNG có Web Speech API.
        zalo_ua = ("Mozilla/5.0 (Linux; Android 13; SM-A546E Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Version/4.0 Chrome/120.0.6099.230 Mobile Safari/537.36 Zalo android/12100688 ZaloTheme/light ZaloLanguage/vi")
        m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2.75, is_mobile=True, has_touch=True,
                                user_agent=zalo_ua, locale="vi-VN")
        m.add_init_script("delete window.SpeechRecognition; delete window.webkitSpeechRecognition;")
        pg = watch(m.new_page())
        q = "lat=20.97160&lon=106.28340"
        paths = ["/", "/so-do", f"/giao-dich?{q}", f"/dat-coc?{q}", f"/di-xem?{q}", "/vay-von", f"/thiet-hai?{q}",
                 "/plot/20.97160,106.28340", "/mau"]
        over, small, broken = [], [], []
        # nút / ô CHÍNH phải ≥ 44 px theo chiều cao để bấm bằng ngón tay (Apple HIG) — đúng ngưỡng CSS hứa (rà mã PR #170)
        tap_js = """() => [...document.querySelectorAll('main .bat-btn, main .aa-tool, main .pa-it, .start-q, .start-mic, .start-gps, .tt-tabbar a')]
            .filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; })
            .filter(e => e.getBoundingClientRect().height < 43.5)
            .map(e => (e.className.toString().split(' ')[0] || e.tagName) + ':' + Math.round(e.getBoundingClientRect().height) + 'px:' + (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 24))"""
        for path in paths:
            resp = pg.goto(WEB + path, wait_until="domcontentloaded", timeout=120_000)
            pg.wait_for_timeout(2500)
            # trang lỗi / không tìm thấy của chính TerraTwin cũng là vỡ (rà mã PR #170) — xét mã HTTP, không chỉ chữ lỗi mặc định
            if (resp is None or resp.status >= 400
                    or pg.get_by_text(re.compile("Application error|Unhandled Runtime Error|This page could not be found")).count()):
                broken.append(f"{path}:{resp.status if resp else '?'}")
            w = pg.evaluate("document.documentElement.scrollWidth")
            if w > 392:
                over.append(f"{path}:{w}px")
            small += [f"{path} {x}" for x in pg.evaluate(tap_js)]
        pg.screenshot(path=os.path.join(OUT, "18-zalo-mau.png"), full_page=False)
        # hỏi bằng ô trang đầu trên điện thoại → thẻ trả lời với công cụ bấm được
        pg.goto(WEB + "/", wait_until="domcontentloaded", timeout=120_000)
        box = pg.get_by_role("textbox", name=re.compile("Tìm thửa"))
        box.fill("Đặt cọc mua đất cần ghi gì để không mất cọc?")
        box.press("Enter")
        pg.locator(".aa-box .aa-tool").first.wait_for(timeout=90_000)
        tool_h = pg.evaluate("Math.round(document.querySelector('.aa-box .aa-tool').getBoundingClientRect().height)")
        pg.wait_for_timeout(3000)     # nút micro dự phòng chỉ hiện SAU lượt hỏi máy chủ có chuyển giọng không (rà mã PR #170)
        # không có nhận giọng trong trình duyệt: micro hoặc ẨN, hoặc đi đường dự phòng (ghi âm → máy chủ) KÈM lời báo trước
        mic = pg.locator(".start-mic").count()
        mic_note = pg.locator(".start-mic-note").count()
        pg.screenshot(path=os.path.join(OUT, "19-zalo-hoi.png"), full_page=False)
        m.close()
        assert not broken, broken
        assert not over, over
        assert tool_h >= 44, f"thẻ công cụ cao {tool_h}px"
        assert mic == 0 or mic_note > 0, "micro đường dự phòng hiện mà không báo trước âm thanh đi đâu"
        assert not small, small[:8]
        return f"{len(paths)} trang · thẻ công cụ {tool_h}px · micro {'dự phòng có báo trước' if mic else 'ẩn (không nhận giọng, máy chủ chưa bật chuyển giọng)'}"
    zalo_phone()

    browser.close()

print("\n==== TÓM TẮT ====")
for n, ok, info in results:
    print(("PASS " if ok else "FAIL ") + n + " — " + info)
print(f"\nLỗi console/trang ({len(console_errors)}):")
for e in dict.fromkeys(console_errors):
    print("  ", e)
print(f"Phản hồi HTTP ≥400 + yêu cầu hỏng mạng ({len(bad_responses)}):")
for e in dict.fromkeys(bad_responses):
    print("  ", e)
print("Ảnh chụp:", OUT)
# Bước nào trượt thì CI phải ĐỎ — trước đây script chỉ in FAIL rồi thoát mã 0, CI luôn "xanh" (sửa 10/10/2026).
failed = [n for n, ok, _ in results if not ok]
if failed:
    print(f"\n{len(failed)} bước TRƯỢT: {', '.join(failed)}")
    sys.exit(1)
