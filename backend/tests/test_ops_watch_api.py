"""v1.69.0 — canh máy chủ dữ liệu (ops/watch_api.py): phân loại đúng hai chuyện từng xảy ra mà không ai biết, và KHÔNG đóng sự cố
khi chưa xác minh được (rà mã PR #170)."""
import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("watch_api", REPO_ROOT / "ops" / "watch_api.py")
watch_api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch_api)
classify = watch_api.classify
A, B = "a" * 40, "b" * 40


def test_dinh_chi_27_12():
    assert classify(503, "suspend", None, B, None, None) == "suspended"


def test_ket_ban_cu_1_1():
    # 1/1/2027: đang chạy 1.46 (commit cũ), main đổi backend và đã đủ điều kiện triển khai từ lâu
    assert classify(200, None, A, B, True, 120.0) == "stale"


def test_ban_rat_cu_chua_co_api_version_la_ket_ban():
    assert classify(404, None, None, B, None, None) == "stale"


def test_ban_moi_chua_du_dieu_kien_hoac_chua_het_gio_cho_la_pending():
    assert classify(200, None, A, B, True, None) == "pending"     # CI / E2E của main chưa đạt
    assert classify(200, None, A, B, True, 0.5) == "pending"      # vừa đủ điều kiện 30 phút — Render đang triển khai


def test_khac_commit_nhung_khong_doi_backend_la_ok():
    assert classify(200, None, A, B, False, None) == "ok"


def test_khong_xac_minh_duoc_thi_unknown_khong_dong_su_co():
    assert classify(200, None, None, B, None, None) == "unknown"  # /api/version trả commit null
    assert classify(200, None, A, None, None, None) == "unknown"  # không đọc được main
    assert classify(200, None, A, B, None, None) == "unknown"     # commit đang chạy không có trong lịch sử


def test_khong_tra_loi_va_loi_may_chu():
    assert classify(None, None, None, B, None, None) == "down"
    assert classify(502, None, None, None, None, None) == "down"
    assert classify(503, None, None, None, None, None) == "down"   # 503 không kèm cờ suspend = lỗi, không phải đình chỉ


def test_dung_ban():
    assert classify(200, None, B, B, False, None) == "ok"
