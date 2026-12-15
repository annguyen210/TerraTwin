"""BẢN ĐỒ TƯƠNG ĐỒNG ĐẤT VIỆT NAM (v1.24.0, 15/12/2026 — đợt G1: áp các mục còn "không dùng" của file full upgrade theo hướng
mới, bằng mã chạy thật trên dữ liệu thật).

Nguồn: backend/data/analog_corpus.npz — 1 098 điểm ngẫu nhiên toàn quốc, mỗi điểm có vectơ AlphaEarth 2025 (64 chiều), địa hình
(độ cao, độ dốc, chênh cao, cách biển, cách sông) và số đợt nước radar Sentinel-1 2017→2025 (kho đóng băng của giao thức analog_v1).

Phân tích MÔ TẢ (khám phá dữ liệu), không phải mô hình dự báo — không qua cổng đăng ký trước, không bật vào điểm rủi ro:
  · UMAP      — trải 1 098 vectơ 64 chiều lên mặt phẳng: hai điểm gần nhau = mặt đất giống nhau (2 chiều để vẽ, 10 chiều để phân cụm)
  · HDBSCAN   — chia cụm theo mật độ trên UMAP 10 chiều (điểm lẻ loi = "nhiễu", không ép vào cụm)
  · OPTICS    — phân cụm mật độ thứ hai, KIỂM CHÉO HDBSCAN (chỉ số Rand điều chỉnh trên các điểm cả hai đều xếp cụm)
  · LDA       — Phân tích phân biệt tuyến tính trên 5 đặc trưng địa hình: trục tách "từng có nước" / "chưa thấy nước";
                độ chính xác cân bằng kiểm chéo 5 phần — chỉ để hiểu yếu tố nào kéo về phía ngập
  · FP-Growth — khai phá luật kết hợp ("đất thấp + gần sông ⇒ có nước"); Apriori chạy lại để ĐỐI CHIẾU: hai thuật toán phải ra
                cùng tập mục phổ biến, lệch là dừng
Ghi: frontend/public/data/ban-do-tuong-dong.json (kèm SHA-256 kho nguồn).

Chạy (máy dev; umap-learn, mlxtend, scikit-learn chỉ có trong backend/.venv — KHÔNG vào requirements.txt của máy chủ):
  backend/.venv/Scripts/python.exe ops/similarity_map.py
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "data" / "analog_corpus.npz"
OUT = ROOT / "frontend" / "public" / "data" / "ban-do-tuong-dong.json"
SEED = 42
TERRAIN = ("elev_m", "slope_deg", "relief_m", "dist_coast_km", "dist_river_km")
TERRAIN_VI = {"elev_m": "độ cao", "slope_deg": "độ dốc", "relief_m": "chênh cao quanh điểm", "dist_coast_km": "khoảng cách tới biển",
              "dist_river_km": "khoảng cách tới sông"}
WET, DRY = "từng có nước", "chưa thấy nước"


def _bins(t: np.ndarray, lat: float, cluster: int) -> list[str]:
    elev, slope, _relief, coast, river = (float(x) for x in t)
    items = [
        "độ cao dưới 2 m" if elev < 2 else "độ cao 2–5 m" if elev < 5 else "độ cao 5–20 m" if elev < 20
        else "độ cao 20–100 m" if elev < 100 else "độ cao trên 100 m",
        "dốc dưới 1°" if slope < 1 else "dốc 1–5°" if slope < 5 else "dốc trên 5°",
        "cách sông dưới 1 km" if river < 1 else "cách sông 1–3 km" if river < 3 else "cách sông từ 3 km",
        "cách biển dưới 20 km" if coast < 20 else "cách biển 20–100 km" if coast < 100 else "cách biển trên 100 km",
        "vĩ độ từ 19° (phía Bắc)" if lat >= 19 else "vĩ độ 11–19° (miền Trung)" if lat >= 11 else "vĩ độ dưới 11° (phía Nam)",
    ]
    if cluster >= 0:
        items.append(f"cụm {cluster + 1}")
    return items


def main() -> None:
    import umap
    from mlxtend.frequent_patterns import apriori, association_rules, fpgrowth
    from mlxtend.preprocessing import TransactionEncoder
    import pandas as pd
    from sklearn.cluster import HDBSCAN, OPTICS
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.metrics import adjusted_rand_score
    from sklearn.model_selection import StratifiedKFold, cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    z = np.load(SRC, allow_pickle=False)
    emb, terr, label = z["emb"].astype(np.float64), z["terrain"].astype(np.float64), z["label"].astype(int)
    n = len(label)
    assert n == 1098

    # 1 · UMAP: 2 chiều để vẽ, 10 chiều để phân cụm (cách làm chuẩn UMAP → HDBSCAN; random_state cố định = một luồng, tái lập được)
    xy = umap.UMAP(n_components=2, n_neighbors=15, min_dist=0.1, metric="cosine", random_state=SEED).fit_transform(emb)
    u10 = umap.UMAP(n_components=10, n_neighbors=15, min_dist=0.0, metric="cosine", random_state=SEED).fit_transform(emb)

    # 2 · HDBSCAN trên UMAP 10 chiều
    hdb = HDBSCAN(min_cluster_size=25, min_samples=10).fit_predict(u10)
    # 3 · OPTICS kiểm chéo
    opt = OPTICS(min_samples=10, xi=0.05, min_cluster_size=25).fit_predict(u10)
    both = (hdb >= 0) & (opt >= 0)
    ari = float(adjusted_rand_score(hdb[both], opt[both])) if both.sum() > 10 else None

    # đánh số cụm lại theo kích thước giảm dần (cụm 1 = lớn nhất) cho dễ đọc
    sizes = Counter(int(c) for c in hdb if c >= 0)
    order = {c: i for i, (c, _) in enumerate(sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0])))}
    cl = np.array([order.get(int(c), -1) for c in hdb])

    # 4 · LDA trên địa hình (thang log cho khoảng cách / độ cao — phân bố lệch mạnh)
    X = np.column_stack([np.log1p(np.maximum(terr[:, 0] + 5, 0)), terr[:, 1], np.log1p(terr[:, 2]),
                         np.log1p(terr[:, 3]), np.log1p(terr[:, 4])])
    pipe = make_pipeline(StandardScaler(), LinearDiscriminantAnalysis())
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    bal = cross_val_score(pipe, X, label, cv=cv, scoring="balanced_accuracy")
    pipe.fit(X, label)
    coef = pipe.named_steps["lineardiscriminantanalysis"].coef_[0]
    lda_axis = pipe.transform(X)[:, 0]

    # 5 · Luật kết hợp: FP-Growth khai phá, Apriori đối chiếu
    tx = [_bins(terr[i], float(z["lat"][i]), int(cl[i])) + [WET if label[i] else DRY] for i in range(n)]
    te = TransactionEncoder()
    df = pd.DataFrame(te.fit(tx).transform(tx), columns=te.columns_)
    fp = fpgrowth(df, min_support=0.02, use_colnames=True)
    ap = apriori(df, min_support=0.02, use_colnames=True)
    fp_sets = {frozenset(s): round(float(v), 9) for s, v in zip(fp["itemsets"], fp["support"])}
    ap_sets = {frozenset(s): round(float(v), 9) for s, v in zip(ap["itemsets"], ap["support"])}
    assert fp_sets == ap_sets, "FP-Growth và Apriori ra tập mục phổ biến khác nhau — dừng"
    rules = association_rules(fp, metric="confidence", min_threshold=0.5)
    base_wet = float(label.mean())

    def pick(target: str, min_conf: float, min_lift: float, k: int) -> list[dict]:
        r = rules[rules["consequents"].apply(lambda s: s == frozenset([target]))]
        # chỉ điều kiện ĐỊA HÌNH / VĨ ĐỘ người dùng tự đối chiếu được với thửa mình — bỏ "cụm k" (luật kiểu "cụm 5 ⇒ có nước" chỉ
        # nhắc lại cách chia cụm, không giúp ai); tối đa 3 điều kiện
        r = r[r["antecedents"].apply(lambda s: len(s) <= 3 and not ({WET, DRY} & set(s)) and not any(x.startswith("cụm ") for x in s))]
        r = r[(r["confidence"] >= min_conf) & (r["lift"] >= min_lift) & (r["support"] * n >= 20)]
        r = r.assign(score=r["confidence"] * r["lift"]).sort_values(["score", "support"], ascending=False)
        out, seen = [], []
        for _, row in r.iterrows():
            a = set(row["antecedents"])
            if any(s <= a for s in seen):          # bỏ luật chỉ thêm điều kiện thừa vào một luật mạnh hơn đã chọn
                continue
            seen.append(a)
            # n = số điểm khớp CẢ điều kiện lẫn kết quả; n_if = số điểm khớp điều kiện (mẫu số của độ tin cậy)
            out.append({"if": sorted(a), "then": target, "n": int(round(row["support"] * n)),
                        "n_if": int(round(row["antecedent support"] * n)),
                        "conf": round(float(row["confidence"]), 3), "lift": round(float(row["lift"]), 2)})
            if len(out) == k:
                break
        return out

    wet_rules = pick(WET, 0.55, 1.6, 10)
    dry_rules = pick(DRY, 0.95, 1.15, 6)

    clusters = []
    for c in range(len(order)):
        m = cl == c
        provs = Counter(str(p) for p in z["province"][m]).most_common(3)
        clusters.append({"id": c + 1, "size": int(m.sum()), "flood_pct": round(100 * float(label[m].mean()), 1),
                         "elev_med": round(float(np.median(terr[m, 0])), 1), "slope_med": round(float(np.median(terr[m, 1])), 2),
                         "river_med_km": round(float(np.median(terr[m, 4])), 2), "coast_med_km": round(float(np.median(terr[m, 3])), 1),
                         "top_provinces": [p for p, _ in provs]})

    pts = [{"k": str(z["key"][i]), "x": round(float(xy[i, 0]), 3), "y": round(float(xy[i, 1]), 3), "c": int(cl[i]) + 1 if cl[i] >= 0 else 0,
            "w": int(label[i]), "n": int(z["n_events"][i]), "p": str(z["province"][i]), "d": str(z["district"][i]),
            "la": round(float(z["lat"][i]), 5), "lo": round(float(z["lon"][i]), 5), "lda": round(float(lda_axis[i]), 3)}
           for i in range(n)]
    out = {
        "title": "Bản đồ tương đồng đất Việt Nam — 1 098 điểm đã đo nước phủ bằng radar",
        "built": "2026-12-15",
        "builder": "ops/similarity_map.py",
        "source": "backend/data/analog_corpus.npz (kho đóng băng analog_v1: AlphaEarth 2025 64 chiều + địa hình + radar Sentinel-1 2017→2025)",
        "source_sha256": hashlib.sha256(SRC.read_bytes()).hexdigest(),
        "kind": "Phân tích mô tả (khám phá dữ liệu) — không phải mô hình dự báo, không vào điểm rủi ro.",
        "base_wet_pct": round(100 * base_wet, 1),
        "river_cap_km": float(terr[:, 4].max()),   # khoảng cách tới sông chỉ dò trong bán kính 3 km — xa hơn ghi 3
        "metrics": {
            "n": n,
            "umap": {"n_neighbors": 15, "min_dist": 0.1, "metric": "cosine", "seed": SEED},
            "hdbscan": {"on": "UMAP 10 chiều", "min_cluster_size": 25, "min_samples": 10, "clusters": len(order),
                        "noise_pct": round(100 * float((hdb < 0).mean()), 1)},
            "optics": {"on": "UMAP 10 chiều", "min_samples": 10, "xi": 0.05, "clusters": int(len(set(opt[opt >= 0]))),
                       "noise_pct": round(100 * float((opt < 0).mean()), 1), "ari_vs_hdbscan": round(ari, 3) if ari is not None else None,
                       "both_clustered": int(both.sum())},
            "lda": {"features": [TERRAIN_VI[f] for f in TERRAIN], "cv_balanced_accuracy": round(float(bal.mean()), 3),
                    "cv_sd": round(float(bal.std()), 3), "baseline_balanced_accuracy": 0.5,
                    "weights": [{"feature": TERRAIN_VI[f], "w": round(float(w), 3)} for f, w in zip(TERRAIN, coef)]},
            "rules": {"algorithm": "FP-Growth (Apriori đối chiếu)", "min_support": 0.02, "itemsets": len(fp_sets),
                      "apriori_equals_fpgrowth": True},
        },
        "clusters": clusters,
        "rules_wet": wet_rules,
        "rules_dry": dry_rules,
        "points": pts,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size} byte · {len(order)} cụm HDBSCAN (nhiễu {out['metrics']['hdbscan']['noise_pct']}%) · "
          f"OPTICS {out['metrics']['optics']['clusters']} cụm, ARI {out['metrics']['optics']['ari_vs_hdbscan']} · "
          f"LDA {out['metrics']['lda']['cv_balanced_accuracy']} · {len(fp_sets)} tập mục · {len(wet_rules)}+{len(dry_rules)} luật")
    for r in wet_rules[:6]:
        print("  ", " + ".join(r["if"]), "⇒", r["then"], f"{r['conf']:.0%} (n={r['n']}, lift {r['lift']})")
    for c in clusters:
        print("   cụm", c["id"], c["size"], f"{c['flood_pct']}% nước", "cao", c["elev_med"], c["top_provinces"])


if __name__ == "__main__":
    main()
