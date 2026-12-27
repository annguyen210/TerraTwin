"""Cấu hình chung cho toàn bộ test.

Phải đặt biến môi trường TRƯỚC khi bất kỳ test nào import app.main, vì
main.py đọc chúng ở thời điểm nạp module.
"""
import os

# Rate limiter dùng bộ đếm trong bộ nhớ theo IP, và cả bộ test chạy từ cùng một
# "IP". Không tắt thì các test sau sẽ nhận 429 chỉ vì các test trước đã chạy —
# lỗi giả, không liên quan gì tới thứ đang được kiểm tra.
os.environ["TERRATWIN_RATE_LIMIT"] = "0"
# Hạn mức thao tác nặng (services/quota.py) cũng tắt — test phát hành nhiều hồ sơ ẩn danh.
os.environ["TERRATWIN_ANON_DOSSIERS_PER_DAY"] = "0"
os.environ["TERRATWIN_ANON_SCREENS_PER_HOUR"] = "0"

# Secret cố định để token tạo trong một test dùng được suốt phiên.
os.environ.setdefault("TERRATWIN_SECRET", "test-secret-khong-dung-cho-production")

# Bộ hẹn giờ rà soát nền không được chạy trong test: nó sẽ tự gọi Open-Meteo và
# ghi cảnh báo giữa chừng, làm test khác thấy dữ liệu lạ xuất hiện từ hư không.
os.environ["TERRATWIN_RADAR_INTERVAL_H"] = "0"
os.environ["TERRATWIN_RADAR_RETRY_INTERVAL_MIN"] = "0"

# Hâm nóng khởi động (8 điểm mẫu) cũng KHÔNG được chạy trong test — cùng lý do:
# 8 lượt quét thật ra Open-Meteo/MET Norway mỗi lần TestClient(app) mở lifespan.
os.environ["TERRATWIN_STARTUP_WARMUP"] = "0"

# Đ10 — vòng lặp thăm dò hàng đợi việc dài BỀN cũng tắt trong test: test thao
# túng bảng jobs trực tiếp (claim_next/submit) trên một session riêng, một
# luồng nền tự chạy song song sẽ giành việc trước khi test kịp kiểm tra.
os.environ["TERRATWIN_JOBS_POLL_INTERVAL_S"] = "0"

# GĐ4 — trạng thái neo OpenTimestamps đọc từ nhánh transparency-log trên GitHub: test không gọi
# mạng thật (test riêng giả lập mục lục neo).
os.environ["TERRATWIN_ANCHORS_URL"] = "off"
# GĐ6 — bản tin sáng lấy từ nhật ký thửa: trong test chỉ dùng phần CSDL (không gọi mưa/radar thật).
os.environ["TERRATWIN_BRIEF_JOURNAL_EXT"] = "0"


# CSDL RIÊNG CHO MỖI LẦN CHẠY TEST.
#
# Trước đây test ghi thẳng vào backend/terratwin.db — cùng file với bản chạy
# tay. Sau hàng trăm lượt chạy nó phình lên 38,7 MB, và hậu quả có hai mặt:
#
#   · Chậm: mọi truy vấn quét qua đống rác tích luỹ, bộ test từ 144 giây kéo
#     dài thành hơn hai mươi phút.
#   · Nguy hiểm hơn: test bắt đầu phụ thuộc vào TRẠNG THÁI SÓT LẠI. Chính vì
#     bảng api_keys đã tồn tại sẵn nên bước _ensure_columns() không bao giờ
#     được chạm tới, và một cột thêm thiếu sẽ chỉ vỡ ở production chứ không
#     bao giờ đỏ ở đây.
#
# Đặt TRƯỚC khi bất kỳ chỗ nào import app.db, vì DATABASE_URL đọc lúc nạp module.
import socket
import tempfile

# LƯỚI AN TOÀN: không lượt gọi mạng nào được treo vô hạn trong test.
#
# Vài test cố tình gọi mạng thật (đo số lượt gọi, kiểm chứng nguồn), nên không
# chặn hẳn được. Nhưng một lượt gọi LỌT LƯỚI — như test_cache từng gọi
# api.open-meteo.com/elevation mà không ai để ý — sẽ không đỏ, nó TREO, và cả
# bộ test đứng im cho tới khi ai đó bấm huỷ. Đặt trần ở đây để hỏng thì hỏng
# nhanh và nhìn thấy được.
#
# Lưu ý: trần này không cứu được lúc phân giải DNS treo, vì getaddrinfo() của
# Python không nhận timeout. Xem chú thích ở realdata._fetch.
socket.setdefaulttimeout(20.0)

# Nếu môi trường ĐÃ chỉ định CSDL (CI đặt để chạy trên PostgreSQL — bắt đúng loại
# lỗi chỉ lộ trên Postgres, như DATETIME từng ẩn), TÔN TRỌNG nó. Không thì dùng
# SQLite tạm để chạy offline nhanh ở máy dev.
if not os.environ.get("TERRATWIN_DATABASE_URL"):
    _DB = os.path.join(tempfile.mkdtemp(prefix="terratwin-test-"), "test.db")
    os.environ["TERRATWIN_DATABASE_URL"] = f"sqlite:///{_DB}"


import pytest

# Dựng/di trú schema NGAY khi nạp conftest.
#
# TestClient(app) không kích hoạt lifespan, nên init_db() trong main.py không
# chạy trong test. Trước đây bộ test vẫn xanh chỉ vì file terratwin.db còn sót
# lại từ một lần chạy thật — nghĩa là mọi test dùng CSDL đang dựa vào tình cờ.
# Tệ hơn: đúng bước _ensure_columns() (thứ vá schema cho bản deploy CŨ) không
# bao giờ được test chạm tới, nên một cột thêm thiếu sẽ chỉ vỡ ở production.
from app.db import init_db

init_db()


@pytest.fixture(autouse=True)
def _khong_goi_jrc_that(monkeypatch, request):
    """Bản đồ rừng 2020 của EU (JRC GFC2020, WMS công khai) — trong test mặc định là "không đọc được" (None), như khi
    dịch vụ JRC không phản hồi. Test nào cần thì tự monkeypatch `jrc_gfc.forest_share` hoặc đánh dấu `goi_jrc_that`."""
    if "goi_jrc_that" in request.keywords:
        return
    from app.services import hansen_gfc, jrc_gfc, jrc_tmf
    monkeypatch.setattr(jrc_gfc, "forest_share", lambda geom: None)
    # 25/11/2026: hai bản đồ mất rừng theo năm (WMS JRC TMF, GeoTIFF Hansen trên Google Storage) — cùng quy ước.
    monkeypatch.setattr(jrc_tmf, "change", lambda geom: None)
    monkeypatch.setattr(hansen_gfc, "loss", lambda geom: None)
    # 26/11/2026: mô hình khả năng ngập theo độ cao (v3 qua cổng) cần độ cao thật — trong test mặc định tắt, test riêng
    # (test_kha_nang_ngap_dia_hinh.py) tự đặt mô hình giả.
    from app.services import flood_susceptibility
    monkeypatch.setattr(flood_susceptibility, "_model", lambda: None)


@pytest.fixture(autouse=True)
def _khong_doc_worldcover_khu_nha_cua(monkeypatch, request):
    """Sâu bệnh / năng suất / carbon hỏi WorldCover "có phải khu nhà cửa không" (kiểm 24/11/2026) — trong test mặc định
    là KHÔNG (như khi không đọc được WorldCover), để test các mô-đun đó không gọi Planetary Computer thật. Test nào cần
    nhánh khu nhà cửa thì tự monkeypatch `group_a._built_up` hoặc đánh dấu `doc_worldcover_that`."""
    if "doc_worldcover_that" in request.keywords:
        return
    from app.modules import group_a
    monkeypatch.setattr(group_a, "_built_up", lambda loc: None)
    monkeypatch.setattr(group_a, "_fire_fuel", lambda loc: None)   # 26/12/2026: cháy rừng lọc theo loại đất — mặc định "không đọc được"
    # v1.51.0: bản tin sáng theo thửa — test không gọi dự báo thời tiết thật (kết quả không được phụ thuộc trời hôm chạy)
    from app.services import brief_plan
    monkeypatch.setattr(brief_plan, "_weather", lambda lat, lon: None)
    # v1.49.0: canh đất từ xa trong lượt quét — test không gọi AlphaEarth / Sentinel-2 thật
    from app.services import land_change
    monkeypatch.setattr(land_change, "assess", lambda lat, lon, today=None: {"alert": False, "headline": "", "recent": None, "yearly": None})


@pytest.fixture(autouse=True)
def _khong_goi_overpass_that(monkeypatch, request):
    """Chặn mọi lời gọi Overpass THẬT trong test.

    Overpass là dịch vụ công cộng: chậm 10–60 giây, giới hạn 2 slot mỗi IP, và
    có lúc trả 429. Để test thật sự gọi ra đó nghĩa là bộ test vừa chậm vừa đỏ
    ngẫu nhiên theo tâm trạng của một máy chủ ở nước khác — và khi nó đỏ thì
    không ai biết là lỗi code hay lỗi mạng.

    Mặc định trả None (đúng như khi Overpass không phản hồi), nên các mô-đun
    nhóm D rơi vào nhánh "chưa đủ dữ liệu" — nhánh đó cũng cần được test.
    Test nào muốn có dữ liệu OSM thì tự monkeypatch `osm._query` của mình; đặt
    sau fixture này nên sẽ ghi đè được.
    """
    if "goi_overpass_that" in request.keywords:
        return
    from app.services import osm
    monkeypatch.setattr(osm, "_query", lambda q: None)


@pytest.fixture(autouse=True)
def _khong_tra_mat_nuoc_that(monkeypatch, request):
    """region.inland_water() gọi WorldCover (Planetary Computer) cho MỌI toạ độ đất liền — trong test, mặc định coi
    như không phải mặt nước để các test chấm điểm / quét không chạm mạng. Test về mặt nước tự bật lại bằng
    @pytest.mark.mat_nuoc_that hoặc monkeypatch landuse.fetch_raw của riêng nó."""
    if "mat_nuoc_that" in request.keywords:
        return
    from app.services import region
    monkeypatch.setattr(region, "inland_water", lambda lat, lon: None)


@pytest.fixture(autouse=True)
def _khong_tra_do_thi_that(monkeypatch, request):
    """water_history.urban() gọi WorldCover cho mọi điểm — trong test mặc định coi là KHÔNG phải đô thị (không chạm
    mạng). Test về đô thị dùng @pytest.mark.do_thi_that và tự giả lập landuse.fetch_raw."""
    if "do_thi_that" in request.keywords:
        return
    from app.services import water_history
    for fn in ("urban", "canopy", "cropland", "pond"):
        monkeypatch.setattr(water_history, fn, lambda lat, lon: None)



@pytest.fixture(autouse=True)
def _khong_tra_mua_lu_that(monkeypatch, request):
    """flood_season.season() tải 10 năm ERA5 cho mỗi điểm — trong test mặc định không gắn nhãn mùa lũ. Test về mùa lũ
    dùng @pytest.mark.mua_lu_that và tự giả lập realdata.historical_weather / flood_season.season."""
    if "mua_lu_that" in request.keywords:
        return
    from app.services import flood_season
    monkeypatch.setattr(flood_season, "season", lambda lat, lon: None)


@pytest.fixture(autouse=True)
def _khong_tai_khi_hau_mua7(monkeypatch, request):
    """catchment.rain7_thresholds() tải 10 năm ERA5 — trong test mặc định coi như KHÔNG có khí hậu nền (ngưỡng tuyệt đối
    100/200 mm như trước). Test về ngưỡng hiệu chuẩn dùng @pytest.mark.khi_hau_mua7 và tự giả lập."""
    if "khi_hau_mua7" in request.keywords:
        return
    from app.services import catchment
    monkeypatch.setattr(catchment, "rain7_thresholds", lambda lat, lon: None)


@pytest.fixture
def doc_schema():
    """Kiểm một tệp hồ sơ theo lược đồ CÔNG KHAI data/schema/terratwin-document-1.schema.json (17/10/2026).
    Trả hàm check(doc) — ném AssertionError kèm danh sách lỗi định dạng."""
    import json as _json
    import os as _os

    import jsonschema
    path = _os.path.join(_os.path.dirname(__file__), "..", "data", "schema", "terratwin-document-1.schema.json")
    schema = _json.load(open(path, encoding="utf-8"))
    v = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())

    def check(doc: dict) -> None:
        errs = [f"{list(e.absolute_path)}: {e.message[:200]}" for e in v.iter_errors(doc)]
        assert not errs, errs
    check.validator = v
    return check


@pytest.fixture(autouse=True)
def _xoa_bo_dem_dang_nhap_sai():
    """Bộ đếm lượt đăng nhập SAI theo email (services/quota.py "login", 25/10/2026) nằm trong bộ nhớ tiến trình — xoá
    trước mỗi test để lượt sai của test này không khoá email của test khác."""
    from app.services import quota
    quota.reset("login")
