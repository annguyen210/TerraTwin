"""v1.69.0 — canh máy chủ dữ liệu (ops/watch_api.py): phân loại đúng hai chuyện từng xảy ra mà không ai biết."""
import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("watch_api", REPO_ROOT / "ops" / "watch_api.py")
watch_api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch_api)
classify = watch_api.classify


def test_dinh_chi_27_12():
    # Render trả 503 + x-render-routing: suspend
    assert classify(503, "suspend", None, "b" * 40, False, 10) == "suspended"


def test_ket_ban_cu_1_1():
    # 1/1/2027: đang chạy 1.46 (commit cũ), main đã đổi backend nhiều ngày
    assert classify(200, None, "a" * 40, "b" * 40, True, 120.0) == "stale"


def test_vua_gop_chua_kip_trien_khai_khong_bao_dong():
    # commit mới gộp 1 giờ trước — CI + E2E + Render còn đang chạy, chưa phải kẹt
    assert classify(200, None, "a" * 40, "b" * 40, True, 1.0) == "ok"


def test_khac_commit_nhung_khong_doi_backend_khong_bao_dong():
    assert classify(200, None, "a" * 40, "b" * 40, False, 50.0) == "ok"


def test_khong_tra_loi_va_loi_may_chu():
    assert classify(None, None, None, "b" * 40, False, 1) == "down"
    assert classify(502, None, None, None, False, None) == "down"
    assert classify(503, None, None, None, False, None) == "down"   # 503 không kèm cờ suspend = lỗi, không phải đình chỉ


def test_dung_ban():
    assert classify(200, None, "b" * 40, "b" * 40, False, 80) == "ok"
