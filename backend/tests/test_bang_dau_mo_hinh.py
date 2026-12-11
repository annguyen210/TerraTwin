"""Bảng đấu mô hình (ops/model_arena.py, giao thức đăng ký trước 178eb2b) — CI không cài scikit-learn nên chỉ soát tệp kết quả:
giao thức không bị sửa sau khi chạy, cổng tính đúng từ số, ứng viên là mô hình có AUC kiểm định chéo cao nhất (không theo điểm
kiểm tra), thẻ mô hình khớp kết quả."""
import hashlib
import json
from pathlib import Path

EV = Path(__file__).resolve().parents[1] / "data" / "eval"
R = json.loads((EV / "model_arena_v1_result.json").read_text(encoding="utf-8"))


def test_giao_thuc_khong_bi_sua_sau_khi_chay():
    assert R["protocol_sha256"] == hashlib.sha256((EV / "model_arena_v1_protocol.json").read_bytes()).hexdigest()
    assert len(R["protocol_commit"]) == 40


def test_tai_lap_cach_chia_v3_va_baseline():
    assert (R["n_train"], R["n_test"]) == (872, 122) and len(R["test_provinces"]) == 13
    assert round(R["baseline"]["test_auc"], 2) == 0.82


def test_ung_vien_chon_theo_kiem_dinh_cheo_khong_theo_diem_kiem_tra():
    lb = R["leaderboard"]
    assert len(lb) == 18 and {r["model"] for r in lb} >= {"xgboost", "lightgbm", "catboost", "random_forest", "stacking", "svm_rbf"}
    ch = [r for r in lb if r["model"] != "logreg_1var"]
    best_cv = max(ch, key=lambda r: (r["cv_auc"], -r["cv_sd"]))
    assert R["selected"]["model"] == best_cv["model"]


def test_cong_tinh_dung_tu_so():
    s, b, c = R["selected"], R["baseline"], R["checks"]
    assert c["auc_plus_0_02"] == (s["test_auc"] >= b["test_auc"] + 0.02)
    assert c["delta_ci_lower_gt_0"] == (s["delta_auc_bootstrap"]["ci95"][0] > 0)
    assert c["brier_not_worse"] == (s["test_brier"] <= b["test_brier"])
    assert R["passed"] == all(c.values())


def test_the_mo_hinh_khop_ket_qua():
    from app.services import model_cards as mc
    card = next(x for x in mc.cards() if x["id"] == "model_arena_v1")
    assert card["status"] == ("accepted" if R["passed"] else "rejected")
    assert len(card["leaderboard"]) == 18 and all(r["name"] for r in card["leaderboard"])
    assert [m["passed"] for m in card["metrics"]] == [R["checks"][k] for k in ("auc_plus_0_02", "delta_ci_lower_gt_0", "brier_not_worse")]
