"""ĐỘ CHẮC CHẮN của mô hình "khả năng ngập theo độ cao" v3 (v1.61.0) — Hessian + Jacobian, đối chiếu bootstrap.

    python ops/flood_susceptibility_uncertainty.py      # ghi cov vào backend/data/ml/flood_susceptibility.json
                                                         # + backend/data/eval/flood_susceptibility_uncertainty.json

KHÔNG huấn luyện lại: trọng số w đã qua cổng v3 giữ nguyên. Tại đúng w đó, trên đúng tập huấn luyện của run_v3 (điểm v3 + v1 + v2
radar đọc được, ngoài các tỉnh kiểm tra i % 5 == 2):
  · HESSIAN của hàm mục tiêu _fit (log-likelihood âm + phạt L2 λ = 1 trên hệ số, không phạt hệ số chặn):
        H = Zᵀ · diag(p(1 − p)) · Z + λ · diag(0, 1, …)
    → ma trận hiệp phương sai xấp xỉ Laplace Σ = H⁻¹ (độ bất định do SỐ ĐIỂM MẪU có hạn).
  · JACOBIAN của z = w₀ + Σ wⱼ (xⱼ − μⱼ)/σⱼ theo w tại một thửa: J = [1, (x − μ)/σ] → Var(z) = J Σ Jᵀ; khoảng 95 % của z
    (± 1,96 độ lệch) qua hàm sigmoid ra khoảng của điểm số, rồi tra bảng điểm tham chiếu ra khoảng "nhóm X % dễ ngập nhất".
  · KIỂM: bootstrap 300 lần (lấy mẫu lại tập huấn luyện, chạy lại đúng _fit) — độ lệch chuẩn của z ở 5 mức độ cao phải khớp
    Laplace trong ± 25 %; không khớp thì KHÔNG ghi cov (giao diện không hiện khoảng).
Giới hạn: khoảng chỉ phản ánh số điểm mẫu — không tính sai số do đê, kênh, san lấp (mô hình không biết những thứ đó).
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ops"))
from flood_susceptibility import _fit, _x  # noqa: E402

EV = ROOT / "backend" / "data" / "eval"
MODEL = ROOT / "backend" / "data" / "ml" / "flood_susceptibility.json"
OUT = EV / "flood_susceptibility_uncertainty.json"
LAM = 1.0
B = 300
ELEVS = (0.0, 2.0, 5.0, 20.0, 100.0)
TOL = 0.25


def rows(name: str) -> list[dict]:
    return [json.loads(l) for l in (EV / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def training_set() -> tuple[np.ndarray, np.ndarray]:
    """Đúng tập huấn luyện của run_v3 (ops/flood_susceptibility.py)."""
    pts = json.loads((EV / "flood_susceptibility_v3_points.json").read_text(encoding="utf-8"))
    pts = pts["points"] if isinstance(pts, dict) else pts
    provs = sorted({p["province"] for p in pts})
    test_p = {p for i, p in enumerate(provs) if i % 5 == 2}
    ok = [r for r in rows("flood_susceptibility_v3_rows.jsonl") if r.get("radar_ok") and "elev_m" in r]
    old = [r for f in ("flood_susceptibility_rows.jsonl", "flood_susceptibility_v2_rows.jsonl") for r in rows(f)
           if r.get("radar_ok") and "elev_m" in r]
    tr = [r for r in ok + old if r["province"] not in test_p]
    return np.asarray([_x(r, True) for r in tr], float), np.asarray([r["label"] for r in tr], float)


def design(X: np.ndarray, mu, sd) -> np.ndarray:
    return np.hstack([np.ones((len(X), 1)), (X - np.asarray(mu)) / np.asarray(sd)])


def hessian(Z: np.ndarray, w: np.ndarray) -> np.ndarray:
    p = 1 / (1 + np.exp(-Z @ w))
    H = Z.T @ (Z * (p * (1 - p))[:, None])
    H[1:, 1:] += LAM * np.eye(len(w) - 1)
    return H


def z_sd(cov: np.ndarray, x: list[float], mu, sd) -> float:
    J = np.r_[1.0, (np.asarray(x) - np.asarray(mu)) / np.asarray(sd)]       # Jacobian của z theo w
    return float(math.sqrt(J @ cov @ J))


def main() -> None:
    m = json.loads(MODEL.read_text(encoding="utf-8"))
    X, y = training_set()
    w = np.asarray(m["w"], float)
    refit = _fit(X.tolist(), y.tolist())
    same = np.allclose(refit["w"], w, atol=1e-6) and np.allclose(refit["mu"], m["mu"]) and np.allclose(refit["sd"], m["sd"])
    if not same:
        sys.exit(f"DỪNG — tập huấn luyện dựng lại không cho đúng trọng số đã qua cổng: {refit['w']} vs {w.tolist()}")
    Z = design(X, m["mu"], m["sd"])
    cov = np.linalg.inv(hessian(Z, w))
    xs = [[math.log1p(max(0.0, e + 5))] for e in ELEVS]
    lap = [z_sd(cov, x, m["mu"], m["sd"]) for x in xs]
    rng = np.random.default_rng(20261229)
    zs = []
    for _ in range(B):
        i = rng.integers(0, len(y), len(y))
        r = _fit(X[i].tolist(), y[i].tolist())
        # z của bản bootstrap tính trên CÙNG thang chuẩn hoá của mô hình gốc để so được với Laplace
        wb, mub, sdb = np.asarray(r["w"]), np.asarray(r["mu"]), np.asarray(r["sd"])
        zs.append([float(wb[0] + wb[1:] @ ((np.asarray(x) - mub) / sdb)) for x in xs])
    boot = np.asarray(zs).std(axis=0, ddof=1).tolist()
    ratio = [round(a / b, 3) for a, b in zip(lap, boot)]
    ok = all(abs(r - 1) <= TOL for r in ratio)
    res = {"ran_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "n_train": int(len(y)), "pos_train": int(y.sum()),
           "lambda": LAM, "cov": cov.round(6).tolist(), "check_elev_m": list(ELEVS),
           "z_sd_laplace": [round(v, 4) for v in lap], "z_sd_bootstrap": [round(v, 4) for v in boot], "ratio": ratio,
           "tolerance": TOL, "bootstrap_B": B, "passed": ok,
           "note": "Khoảng chỉ phản ánh số điểm mẫu có hạn — không tính đê, kênh, san lấp."}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if ok:
        m["cov"] = res["cov"]
        m["n_train"] = res["n_train"]
    else:
        m.pop("cov", None)
    MODEL.write_text(json.dumps(m, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("n_train", "z_sd_laplace", "z_sd_bootstrap", "ratio", "passed")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
