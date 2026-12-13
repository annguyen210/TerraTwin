"""Bảng đấu dự báo mưa tháng (ops/rain_forecast_arena.py, giao thức đăng ký trước 375f78f, dữ liệu đóng băng 18f3f99) — CI không
cài statsmodels / prophet / torch nên chỉ soát tệp kết quả: giao thức và dữ liệu không bị sửa sau khi chạy, cổng tính đúng từ số,
ứng viên là mô hình có kỹ năng kiểm định cao nhất (không theo điểm kiểm tra), thẻ mô hình khớp."""
import hashlib
import json
from pathlib import Path

EV = Path(__file__).resolve().parents[1] / "data" / "eval"
R = json.loads((EV / "rain_forecast_v1_result.json").read_text(encoding="utf-8"))
# Ghim bản đã đăng ký / đóng băng — sửa giao thức hay dữ liệu mà không sửa bài kiểm thì CI đỏ (hiện trong diff).
PROTOCOL_SHA256 = "f495d6dc549bec838b8dc66f76aafa9506fcdc29f7f9e9f798991a9a0d6fdaa0"
PROTOCOL_COMMIT = "375f78fadf2bedeb978b0ff9f6c0a0eb5c298d95"
SERIES_SHA256 = "20586b8d34b16610e81d13cff1c4a3782c4d47aa51c982a1537465c7f8b38089"
SERIES_COMMIT = "18f3f99bbf727182f550d9e39a22c34e06d8dcd7"
MODELS = {"climatology", "seasonal_naive", "arima", "sarima", "sarimax_enso", "holt_winters", "prophet", "rnn", "lstm", "bilstm", "gru"}


def test_giao_thuc_va_du_lieu_khong_bi_sua_sau_khi_chay():
    assert hashlib.sha256((EV / "rain_forecast_v1_protocol.json").read_bytes()).hexdigest() == PROTOCOL_SHA256
    assert hashlib.sha256((EV / "rain_forecast_v1_series.json").read_bytes()).hexdigest() == SERIES_SHA256
    assert (R["protocol_sha256"], R["protocol_commit"]) == (PROTOCOL_SHA256, PROTOCOL_COMMIT)
    assert (R["series_sha256"], R["series_commit"]) == (SERIES_SHA256, SERIES_COMMIT)


def test_du_lieu_du_va_du_mo_hinh():
    d = json.loads((EV / "rain_forecast_v1_series.json").read_text(encoding="utf-8"))
    assert len(d["sites"]) == R["n_sites"] == 17 and all(len(s["monthly"]) == 420 for s in d["sites"])
    assert {r["model"] for r in R["leaderboard"]} == MODELS
    assert next(r for r in R["leaderboard"] if r["model"] == "climatology")["test_h1_skill"] == 0.0


def test_ung_vien_chon_theo_kiem_dinh_va_cong_tinh_dung():
    cands = [r for r in R["leaderboard"] if not r["baseline"]]
    best = max(cands, key=lambda r: r["validation_h1_skill"])
    s = R["selected"]
    assert s["model"] == best["model"]
    assert R["checks"]["skill_ge_0_05"] == (s["test_h1_skill"] >= 0.05)
    assert R["checks"]["delta_mae_ci_lower_gt_0"] == (s["delta_mae_bootstrap"]["ci95"][0] > 0)
    assert R["passed"] == all(R["checks"].values())


def test_the_mo_hinh_khop_ket_qua():
    from app.services import model_cards as mc
    card = next(x for x in mc.cards() if x["id"] == "rain_forecast_v1")
    assert card["status"] == ("accepted" if R["passed"] else "rejected")
    assert len(card["rain_board"]) == 11 and all(r["name"] for r in card["rain_board"])
