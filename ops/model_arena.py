"""BẢNG ĐẤU MÔ HÌNH HỌC MÁY cho khả năng ngập (v1) — chạy đúng giao thức đăng ký trước
backend/data/eval/model_arena_v1_protocol.json (commit 178eb2b, trước khi chạy). Chạy NGOÀI máy chủ:

    pip install scikit-learn xgboost lightgbm catboost      # không vào requirements của máy chủ
    python ops/model_arena.py              # lần chạy chính (một lần)
    python ops/model_arena.py --bo-sung    # phân tích bổ sung sau khi chạy (không dùng cho cổng)

Một lần: tái lập dữ liệu + cách chia v3 (dừng nếu lệch), kiểm định chéo nhóm theo tỉnh trên tập huấn luyện để chọn MỘT ứng
viên, chấm mọi mô hình trên tập kiểm tra (công bố), áp cổng cho ứng viên đã chọn, thí nghiệm phụ (mã hoá vùng, chuẩn hoá KNN,
soát dữ liệu LOF + One-Class SVM). Ghi backend/data/eval/model_arena_v1_result.json.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "backend" / "data" / "eval"
PROTO = EV / "model_arena_v1_protocol.json"
OUT = EV / "model_arena_v1_result.json"
SEED = 20261215

REGIONS = {
    "Trung du và miền núi phía Bắc": ["Hà Giang", "Cao Bằng", "Bắc Kạn", "Tuyên Quang", "Lào Cai", "Yên Bái", "Thái Nguyên",
                                      "Lạng Sơn", "Bắc Giang", "Phú Thọ", "Điện Biên", "Lai Châu", "Sơn La", "Hòa Bình"],
    "Đồng bằng sông Hồng": ["Hà Nội", "Vĩnh Phúc", "Bắc Ninh", "Quảng Ninh", "Hải Dương", "Hải Phòng", "Hưng Yên", "Thái Bình",
                            "Hà Nam", "Nam Định", "Ninh Bình"],
    "Bắc Trung Bộ và duyên hải miền Trung": ["Thanh Hóa", "Nghệ An", "Hà Tĩnh", "Quảng Bình", "Quảng Trị", "Thừa Thiên Huế",
                                             "Đà Nẵng", "Quảng Nam", "Quảng Ngãi", "Bình Định", "Phú Yên", "Khánh Hòa",
                                             "Ninh Thuận", "Bình Thuận"],
    "Tây Nguyên": ["Kon Tum", "Gia Lai", "Đắk Lắk", "Đắk Nông", "Lâm Đồng"],
    "Đông Nam Bộ": ["Bình Phước", "Tây Ninh", "Bình Dương", "Đồng Nai", "Bà Rịa – Vũng Tàu", "TP Hồ Chí Minh"],
    "Đồng bằng sông Cửu Long": ["Long An", "Tiền Giang", "Bến Tre", "Trà Vinh", "Vĩnh Long", "Đồng Tháp", "An Giang", "Kiên Giang",
                                "Cần Thơ", "Hậu Giang", "Sóc Trăng", "Bạc Liêu", "Cà Mau"],
}
REGION_OF = {p: r for r, ps in REGIONS.items() for p in ps}
assert len(REGION_OF) == 63


def _rows(name: str) -> list[dict]:
    return [json.loads(l) for l in (EV / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def load() -> tuple[list[dict], list[dict], list[str]]:
    """Đúng cách chia của run_v3 (ops/flood_susceptibility.py)."""
    v3 = [r for r in _rows("flood_susceptibility_v3_rows.jsonl") if r.get("radar_ok") and "elev_m" in r]
    old = [r for f in ("flood_susceptibility_rows.jsonl", "flood_susceptibility_v2_rows.jsonl") for r in _rows(f)
           if r.get("radar_ok") and "elev_m" in r]
    pts = json.loads((EV / "flood_susceptibility_v3_points.json").read_text(encoding="utf-8"))
    provs = sorted({p["province"] for p in pts})
    test_p = {p for i, p in enumerate(provs) if i % 5 == 2}
    tr = [r for r in v3 + old if r["province"] not in test_p]
    te = [r for r in v3 if r["province"] in test_p]
    return tr, te, sorted(test_p)


def num(r: dict) -> list[float]:
    return [math.log1p(max(0.0, r["elev_m"] + 5)), r["slope_deg"], math.log1p(max(0.0, r["relief_m"])),
            math.log1p(r["dist_coast_km"]), math.log1p(r["dist_river_km"])]


def matrix(rows: list[dict]) -> np.ndarray:
    X = np.empty((len(rows), 6), dtype=object)
    for i, r in enumerate(rows):
        X[i, :5] = num(r)
        X[i, 5] = REGION_OF[r["province"]]
    return X


# ---------------------------------------------------------------- baseline: đúng hàm logistic đang chạy (numpy)
class Baseline:
    """Logistic 1 biến log1p(elev+5), chuẩn hoá z, L2 λ=1, 2000 bước — sao y ops/flood_susceptibility._fit."""
    def fit(self, X, y):
        x = np.asarray(X[:, 0], float)[:, None]
        y = np.asarray(y, float)
        self.mu, self.sd = x.mean(0), x.std(0) + 1e-9
        Z = np.hstack([np.ones((len(x), 1)), (x - self.mu) / self.sd])
        w = np.zeros(2)
        for _ in range(2000):
            p = 1 / (1 + np.exp(-Z @ w))
            w -= 0.1 * (Z.T @ (p - y) / len(y) + 1.0 * np.r_[0, w[1:]] / len(y))
        self.w = w
        return self

    def predict_proba(self, X):
        x = np.asarray(X[:, 0], float)[:, None]
        p = 1 / (1 + np.exp(-np.hstack([np.ones((len(x), 1)), (x - self.mu) / self.sd]) @ self.w))
        return np.c_[1 - p, p]


def models(groups_for_stacking):
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import (AdaBoostClassifier, ExtraTreesClassifier, GradientBoostingClassifier, RandomForestClassifier,
                                  StackingClassifier, VotingClassifier)
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    from sklearn.naive_bayes import GaussianNB
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder, PolynomialFeatures, StandardScaler
    from sklearn.svm import SVC
    from sklearn.tree import DecisionTreeClassifier
    from xgboost import XGBClassifier
    from lightgbm import LGBMClassifier
    from catboost import CatBoostClassifier

    N = list(range(5))

    def pre(poly: bool = False, scale=None, onehot: bool = True):
        sc = scale() if scale else StandardScaler()
        numeric = make_pipeline(PolynomialFeatures(2, include_bias=False), StandardScaler()) if poly else sc
        parts = [("num", numeric, N)]
        if onehot:
            parts.append(("reg", OneHotEncoder(handle_unknown="ignore"), [5]))
        return ColumnTransformer(parts)

    def logreg():
        return make_pipeline(pre(), LogisticRegression(C=1.0, max_iter=2000))

    def rf():
        return make_pipeline(pre(), RandomForestClassifier(500, min_samples_leaf=5, random_state=SEED, n_jobs=-1))

    def gbm():
        return make_pipeline(pre(), GradientBoostingClassifier(n_estimators=300, learning_rate=0.05, max_depth=3, random_state=SEED))

    def knn():
        return make_pipeline(pre(), KNeighborsClassifier(25, weights="distance"))

    def svm():
        return make_pipeline(pre(), SVC(C=1.0, gamma="scale", probability=True, random_state=SEED))

    class Cat:
        """CatBoost với vùng là biến phân loại gốc (không one-hot)."""
        def fit(self, X, y):
            self.m = CatBoostClassifier(iterations=500, learning_rate=0.05, depth=4, random_seed=SEED, verbose=0,
                                        allow_writing_files=False, thread_count=2)
            self.m.fit(X, np.asarray(y), cat_features=[5])
            return self

        def predict_proba(self, X):
            return self.m.predict_proba(X)

    def stacking(Xf, yf, gf):
        cv = list(GroupKFold(5).split(Xf, yf, gf))
        return StackingClassifier([("rf", rf()), ("gbm", gbm()), ("knn", knn()), ("svm", svm())],
                                  final_estimator=LogisticRegression(max_iter=2000), cv=cv, stack_method="predict_proba")

    return {
        "logreg_1var": lambda X, y, g: Baseline(),
        "logreg": lambda X, y, g: logreg(),
        "logreg_poly2": lambda X, y, g: make_pipeline(pre(poly=True), LogisticRegression(C=1.0, max_iter=4000)),
        "lasso_logreg": lambda X, y, g: make_pipeline(pre(), LogisticRegression(l1_ratio=1.0, C=0.5, solver="saga", max_iter=8000, random_state=SEED)),
        "elasticnet_logreg": lambda X, y, g: make_pipeline(pre(), LogisticRegression(l1_ratio=0.5, C=0.5, solver="saga", max_iter=8000, random_state=SEED)),
        "naive_bayes": lambda X, y, g: make_pipeline(pre(onehot=False), GaussianNB()),
        "knn": lambda X, y, g: knn(),
        "svm_rbf": lambda X, y, g: svm(),
        "decision_tree": lambda X, y, g: make_pipeline(pre(), DecisionTreeClassifier(max_depth=4, min_samples_leaf=20, random_state=SEED)),
        "random_forest": lambda X, y, g: rf(),
        "extra_trees": lambda X, y, g: make_pipeline(pre(), ExtraTreesClassifier(500, min_samples_leaf=5, random_state=SEED, n_jobs=-1)),
        "adaboost": lambda X, y, g: make_pipeline(pre(), AdaBoostClassifier(n_estimators=200, learning_rate=0.5, random_state=SEED)),
        "gradient_boosting": lambda X, y, g: gbm(),
        "xgboost": lambda X, y, g: make_pipeline(pre(), XGBClassifier(n_estimators=400, learning_rate=0.05, max_depth=3, subsample=0.8,
                                                                      colsample_bytree=0.8, random_state=SEED, n_jobs=2, eval_metric="logloss")),
        "lightgbm": lambda X, y, g: make_pipeline(pre(), LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=15, min_child_samples=20,
                                                                        random_state=SEED, verbose=-1, n_jobs=2)),
        "catboost": lambda X, y, g: Cat(),
        "voting_soft": lambda X, y, g: VotingClassifier([("lr", logreg()), ("rf", rf()), ("gbm", gbm())], voting="soft"),
        "stacking": lambda X, y, g: stacking(X, y, g),
    }


def auc(y, s) -> float:
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


def cv_auc(make, X, y, g) -> tuple[float, float]:
    from sklearn.model_selection import GroupKFold
    out = []
    for a, b in GroupKFold(5).split(X, y, g):
        m = make(X[a], y[a], g[a]).fit(X[a], y[a])
        out.append(auc(y[b], m.predict_proba(X[b])[:, 1]))
    return float(np.mean(out)), float(np.std(out))


def paired_bootstrap(y, s_new, s_base, n=2000, seed=SEED) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    d = []
    idx = np.arange(len(y))
    while len(d) < n:
        k = rng.choice(idx, len(idx), replace=True)
        if y[k].min() == y[k].max():
            continue
        d.append(auc(y[k], s_new[k]) - auc(y[k], s_base[k]))
    return float(np.mean(d)), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def side_encodings(Xtr, ytr, gtr, Xte, yte) -> list[dict]:
    from sklearn.base import BaseEstimator, TransformerMixin
    from sklearn.compose import ColumnTransformer
    from sklearn.feature_extraction import FeatureHasher
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler, TargetEncoder

    class Freq(BaseEstimator, TransformerMixin):
        """Mã hoá tần suất: mỗi vùng → tỉ lệ điểm huấn luyện thuộc vùng đó."""
        def fit(self, X, y=None):
            v, c = np.unique(np.asarray(X).ravel(), return_counts=True)
            self.f = dict(zip(v, c / c.sum()))
            return self

        def transform(self, X):
            return np.array([[self.f.get(x, 0.0)] for x in np.asarray(X).ravel()])

    hasher = make_pipeline(FunctionTransformer(lambda X: [[str(x)] for x in np.asarray(X).ravel()]),
                           FeatureHasher(n_features=8, input_type="string"))
    encs = {"one_hot": OneHotEncoder(handle_unknown="ignore"), "target": TargetEncoder(smooth=10.0, target_type="binary", random_state=SEED),
            "frequency": make_pipeline(Freq(), StandardScaler()), "feature_hashing": hasher}
    out = []
    for name, enc in encs.items():
        make = lambda X, y, g, enc=enc: make_pipeline(ColumnTransformer([("num", StandardScaler(), list(range(5))), ("reg", enc, [5])]),
                                                       LogisticRegression(C=1.0, max_iter=2000))
        m, s = cv_auc(make, Xtr, ytr, gtr)
        p = make(Xtr, ytr, gtr).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
        out.append({"encoding": name, "cv_auc": round(m, 3), "cv_sd": round(s, 3), "test_auc": round(auc(yte, p), 3)})
    return out


def side_scaling(Xtr, ytr, gtr, Xte, yte) -> list[dict]:
    from sklearn.compose import ColumnTransformer
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import MinMaxScaler, OneHotEncoder, RobustScaler, StandardScaler
    out = []
    for name, sc in (("standard_z", StandardScaler), ("min_max", MinMaxScaler), ("robust", RobustScaler)):
        make = lambda X, y, g, sc=sc: make_pipeline(ColumnTransformer([("num", sc(), list(range(5))), ("reg", OneHotEncoder(handle_unknown="ignore"), [5])]),
                                                     KNeighborsClassifier(25, weights="distance"))
        m, s = cv_auc(make, Xtr, ytr, gtr)
        p = make(Xtr, ytr, gtr).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
        out.append({"scaling": name, "cv_auc": round(m, 3), "cv_sd": round(s, 3), "test_auc": round(auc(yte, p), 3)})
    return out


def side_quality(tr: list[dict], Xtr) -> dict:
    from sklearn.neighbors import LocalOutlierFactor
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import OneClassSVM
    Z = StandardScaler().fit_transform(np.asarray(Xtr[:, :5], float))
    lof = LocalOutlierFactor(n_neighbors=20).fit_predict(Z)
    oc = OneClassSVM(nu=0.05, gamma="scale").fit_predict(Z)
    both = [tr[i]["id"] for i in range(len(tr)) if lof[i] == -1 and oc[i] == -1]
    return {"lof_flagged": int((lof == -1).sum()), "ocsvm_flagged": int((oc == -1).sum()), "both": len(both), "both_ids": both,
            "note": "Chỉ soát dữ liệu: không loại điểm, không ảnh hưởng cổng."}


def _committed_protocol() -> str:
    """Commit gần nhất của giao thức — DỪNG nếu tệp có sửa chưa commit hoặc nội dung khác bản đã commit (rà mã PR #87: trước
    đây git log vẫn trả commit cũ trong khi mã băm tính trên nội dung đã sửa → gắn nhầm luật mới vào bản đã đăng ký)."""
    rel = PROTO.relative_to(ROOT).as_posix()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    commit = subprocess.run(["git", "log", "-1", "--format=%H", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    committed = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True).stdout if commit else b""
    if dirty or not commit or hashlib.sha256(committed).digest() != hashlib.sha256(PROTO.read_bytes()).digest():
        sys.exit("DỪNG — giao thức có sửa chưa commit hoặc khác bản đã commit; commit giao thức trước khi chạy.")
    return commit


def supplementary() -> None:
    """Phân tích BỔ SUNG sau khi chạy (rà mã PR #87) — KHÔNG dùng cho cổng: khoảng tin cậy ΔAUC bằng bootstrap theo CỤM TỈNH
    (lấy lại 13 tỉnh kiểm tra có hoàn lại), vì khẳng định là khái quát sang tỉnh chưa thấy; bootstrap theo điểm của giao thức
    bỏ qua tương quan trong cùng tỉnh. Dựng lại baseline + ứng viên đã chọn (tất định theo seed) để có điểm số."""
    out = json.loads(OUT.read_text(encoding="utf-8"))
    tr, te, test_p = load()
    Xtr, Xte = matrix(tr), matrix(te)
    ytr, yte = np.array([r["label"] for r in tr]), np.array([r["label"] for r in te])
    gtr, gte = np.array([r["province"] for r in tr]), np.array([r["province"] for r in te])
    name = out["selected"]["model"]
    s_new = models(None)[name](Xtr, ytr, gtr).fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    s_base = Baseline().fit(Xtr, ytr).predict_proba(Xte)[:, 1]
    assert round(auc(yte, s_new), 4) == out["selected"]["test_auc"], "dựng lại không khớp điểm kiểm tra đã công bố"
    rng = np.random.default_rng(SEED)
    provs = sorted(set(gte))
    idx = {p: np.where(gte == p)[0] for p in provs}
    d = []
    while len(d) < 2000:
        k = np.concatenate([idx[p] for p in rng.choice(provs, len(provs), replace=True)])
        if yte[k].min() == yte[k].max():
            continue
        d.append(auc(yte[k], s_new[k]) - auc(yte[k], s_base[k]))
    out["supplementary"] = {
        "province_cluster_bootstrap": {"model": name, "mean": round(float(np.mean(d)), 4),
                                       "ci95": [round(float(np.percentile(d, 2.5)), 4), round(float(np.percentile(d, 97.5)), 4)],
                                       "n": 2000, "clusters": len(provs)},
        "note": "Bổ sung sau khi chạy theo rà mã PR #87 — không dùng cho cổng (cổng giữ đúng giao thức: bootstrap theo điểm).",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out["supplementary"], ensure_ascii=False, indent=1))


def main() -> None:
    import catboost
    import lightgbm
    import sklearn
    import xgboost
    proto = json.loads(PROTO.read_text(encoding="utf-8"))
    _committed_protocol()                         # dừng trước khi chạy nếu giao thức chưa commit đúng
    tr, te, test_p = load()
    if (len(tr), len(te)) != (872, 122):
        sys.exit(f"DỪNG — không tái lập được cách chia v3: {len(tr)} / {len(te)} (phải 872 / 122)")
    Xtr, Xte = matrix(tr), matrix(te)
    ytr, yte = np.array([r["label"] for r in tr]), np.array([r["label"] for r in te])
    gtr = np.array([r["province"] for r in tr])
    base = Baseline().fit(Xtr, ytr)
    s_base = base.predict_proba(Xte)[:, 1]
    if round(auc(yte, s_base), 2) != 0.82:
        sys.exit(f"DỪNG — AUC baseline {auc(yte, s_base):.3f} không tái lập 0,82")
    brier = lambda y, s: float(np.mean((np.asarray(s) - y) ** 2))      # noqa: E731
    rows, scores = [], {}
    for name, make in models(None).items():
        t0 = time.perf_counter()
        m_cv, sd_cv = cv_auc(make, Xtr, ytr, gtr)
        m = make(Xtr, ytr, gtr).fit(Xtr, ytr)
        s = m.predict_proba(Xte)[:, 1]
        scores[name] = s
        rows.append({"model": name, "cv_auc": round(m_cv, 4), "cv_sd": round(sd_cv, 4), "test_auc": round(auc(yte, s), 4),
                     "test_brier": round(brier(yte, s), 4), "seconds": round(time.perf_counter() - t0, 1)})
        print(f"{name:20s} cv {m_cv:.3f}±{sd_cv:.3f}  test {auc(yte, s):.3f}  brier {brier(yte, s):.4f}", flush=True)
    challengers = [r for r in rows if r["model"] != "logreg_1var"]
    chosen = max(challengers, key=lambda r: (r["cv_auc"], -r["cv_sd"]))
    b = next(r for r in rows if r["model"] == "logreg_1var")
    d_mean, d_lo, d_hi = paired_bootstrap(yte, scores[chosen["model"]], s_base)
    checks = {"auc_plus_0_02": chosen["test_auc"] >= b["test_auc"] + 0.02, "delta_ci_lower_gt_0": d_lo > 0,
              "brier_not_worse": chosen["test_brier"] <= b["test_brier"]}
    commit = _committed_protocol()
    out = {
        "protocol": PROTO.name, "protocol_sha256": hashlib.sha256(PROTO.read_bytes()).hexdigest(), "protocol_commit": commit,
        "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "software": {"scikit-learn": sklearn.__version__, "xgboost": xgboost.__version__, "lightgbm": lightgbm.__version__,
                     "catboost": catboost.__version__, "numpy": np.__version__},
        "n_train": len(tr), "n_test": len(te), "pos_train": int(ytr.sum()), "pos_test": int(yte.sum()), "test_provinces": test_p,
        "baseline": {"model": "logreg_1var", "test_auc": b["test_auc"], "test_brier": b["test_brier"], "reproduced_v3_auc": 0.82},
        "leaderboard": sorted(rows, key=lambda r: -r["test_auc"]),
        "selected": {"model": chosen["model"], "by": "cv_auc (GroupKFold 5 theo tỉnh, chỉ tập huấn luyện)", "cv_auc": chosen["cv_auc"],
                     "test_auc": chosen["test_auc"], "test_brier": chosen["test_brier"],
                     "delta_auc_bootstrap": {"mean": round(d_mean, 4), "ci95": [round(d_lo, 4), round(d_hi, 4)], "n": 2000}},
        "checks": checks, "passed": all(checks.values()),
        "side_experiments": {"encodings": side_encodings(Xtr, ytr, gtr, Xte, yte), "scaling": side_scaling(Xtr, ytr, gtr, Xte, yte),
                             "data_quality": side_quality(tr, Xtr)},
        "decision": proto["gate"]["if_pass"] if all(checks.values()) else proto["gate"]["if_fail"],
        "run_log": "Lần chạy đầu dừng sau 3 mô hình (logreg_1var, logreg, logreg_poly2) vì scikit-learn 1.10 bỏ tham số `penalty` của "
                   "LogisticRegression; sửa cú pháp tương đương (l1_ratio = 1 cho L1, 0,5 cho ElasticNet; C giữ nguyên) và chạy lại TOÀN "
                   "BỘ một lần. Không đổi mô hình, siêu tham số, đặc trưng, luật chọn hay cổng.",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: out[k] for k in ("selected", "checks", "passed", "decision")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    supplementary() if "--bo-sung" in sys.argv else main()
