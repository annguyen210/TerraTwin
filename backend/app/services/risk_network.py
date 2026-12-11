"""RỦI RO TƯƠNG QUAN CỦA DANH MỤC (11/12/2026, trong /danh-muc) — câu hỏi số một của công ty bảo hiểm: thửa nào NGẬP CÙNG
NHAU (một trận lũ đánh nhiều hợp đồng một lúc). Chỉ đọc lịch sử nước radar đã có; thuật toán ở services/ml_lite.py (numpy).

  1. MẠNG NGẬP CÙNG NHAU: nút = thửa; cạnh i–j có trọng số Jaccard của các năm có đợt nước, CHỈ trên những năm cả hai thửa
     đều có ảnh (≥ 3 năm chung; năm không có ảnh không bị coi là năm khô). Louvain tìm NHÓM RỦI RO (tối đa hoá modularity),
     PageRank chỉ THỬA TRUNG TÂM (ngập cùng nhiều thửa khác nhất), phân cụm phổ (trị riêng Laplace, số nhóm theo khoảng trống
     trị riêng) làm cách chia thứ hai để đối chiếu.
  2. NĂM SAU CÓ NGẬP TIẾP KHÔNG: chuỗi Markov 2 trạng thái (năm có nước / năm không) gộp cả danh mục từ các cặp năm liền nhau
     đều có ảnh; xác suất chuyển là trung bình hậu nghiệm Beta(1 + đếm, 1 + đếm), khoảng tin cậy 90 % lấy mẫu từ hậu nghiệm.
  3. CHẾ ĐỘ NƯỚC: mỗi thửa một véc-tơ 12 tháng (tỉ lệ năm tháng đó có nước); PCA + t-SNE chiếu xuống mặt phẳng; 4 thuật toán
     phân cụm (K-Means lô nhỏ, GMM, phân cấp gộp, phổ) × số cụm 2…5 so bằng điểm silhouette, lấy cách tốt nhất; NMF tách các
     "kiểu mùa nước" mà mỗi thửa là một hỗn hợp.
Ít thửa thì nói thẳng (mạng cần ≥ 3 thửa, phân cụm ≥ 6). Thửa radar không nhìn thấy nước (đô thị, tán cây, mặt nước) bị loại.
"""
from __future__ import annotations

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services import ml_lite as ml
from app.services.reqlang import tr

MAX_PLOTS = 100
LANDCOVER_FETCHES = 10
MIN_COMMON_YEARS = 3


def _event_years(events: list[dict]) -> set[int]:
    """Mọi năm một đợt nước chạm tới — ngày bắt đầu, ngày kết thúc và từng ngày cảnh trong đợt (rà mã PR #86: đợt 12/2020 →
    1/2021 trước chỉ tính 2020, năm 2021 bị coi là khô trong mạng và chuỗi Markov)."""
    out: set[int] = set()
    for e in events:
        for d in [e["start"], e.get("end") or e["start"], *(e.get("dates") or [])]:
            out.add(int(str(d)[:4]))
    return out


def _collect(db: Session, user) -> tuple[list[dict], dict, int]:
    from app.db import Plot
    from app.services import cache_store, month_board, water_history
    q = select(Plot).where(Plot.user_id == user.id)
    n_plots = db.execute(select(func.count()).select_from(q.subquery())).scalar_one()
    plots = db.execute(q.order_by(Plot.created_at).limit(MAX_PLOTS)).scalars().all()
    budget, rows = [LANDCOVER_FETCHES], []
    skipped = {"unread": 0, "unavailable": 0, "no_landcover": 0, "blind": 0}
    for p in plots:
        h = cache_store.get(water_history.cache_key(p.lat, p.lon))
        if h is None:
            skipped["unread"] += 1
            continue
        if not h.get("available"):
            skipped["unavailable"] += 1
            continue
        if not water_history.landcover_ready(p.lat, p.lon, budget):
            skipped["no_landcover"] += 1
            continue
        if water_history.urban(p.lat, p.lon) or water_history.canopy(p.lat, p.lon) or water_history.water_surface(h.get("baseline_db")):
            skipped["blind"] += 1
            continue
        series, events = h.get("series") or [], h.get("events") or []
        cells, years = month_board.grid(series, events)
        rows.append({"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon,
                     "obs": set(years), "flood": _event_years(events) & set(years),
                     "profile": [c["wet"] / c["seen"] if c["seen"] else 0.0 for c in cells], "n_events": len(events)})
    return rows, skipped, n_plots


def co_flood_graph(rows: list[dict]) -> tuple[dict[int, dict[int, float]], list[dict]]:
    adj: dict[int, dict[int, float]] = {i: {} for i in range(len(rows))}
    edges = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            common = rows[i]["obs"] & rows[j]["obs"]
            if len(common) < MIN_COMMON_YEARS:
                continue
            a, b = rows[i]["flood"] & common, rows[j]["flood"] & common
            both = a & b
            if not both:
                continue
            w = len(both) / len(a | b)
            adj[i][j] = adj[j][i] = w
            edges.append({"a": rows[i]["id"], "b": rows[j]["id"], "weight": round(w, 3), "years": sorted(both)})
    return adj, edges


def markov(rows: list[dict], seed: int = 0) -> dict | None:
    """Chuỗi Markov 2 trạng thái gộp danh mục: n[a][b] với a, b ∈ {khô 0, có nước 1} của năm y → y+1 (cả hai năm có ảnh)."""
    n = np.zeros((2, 2), int)
    for r in rows:
        for y in sorted(r["obs"]):
            if y + 1 in r["obs"]:
                n[int(y in r["flood"]), int((y + 1) in r["flood"])] += 1
    pairs = int(n.sum())
    if pairs < 6:
        return None
    rng = np.random.default_rng(seed)

    def post(succ: int, fail: int) -> dict:
        s = rng.beta(1 + succ, 1 + fail, 20000)
        return {"mean": round((1 + succ) / (2 + succ + fail), 3), "ci90": [round(float(np.quantile(s, .05)), 3), round(float(np.quantile(s, .95)), 3)],
                "n": succ + fail}

    ff, fd = post(int(n[1, 1]), int(n[1, 0])), post(int(n[0, 1]), int(n[0, 0]))
    p_wet_after_wet, p_wet_after_dry = ff["mean"], fd["mean"]
    stationary = p_wet_after_dry / (p_wet_after_dry + (1 - p_wet_after_wet)) if (p_wet_after_dry + 1 - p_wet_after_wet) > 0 else None
    return {"counts": {"dry_dry": int(n[0, 0]), "dry_wet": int(n[0, 1]), "wet_dry": int(n[1, 0]), "wet_wet": int(n[1, 1])},
            "pairs": pairs, "p_wet_after_wet": ff, "p_wet_after_dry": fd,
            "lift": round(p_wet_after_wet / p_wet_after_dry, 2) if p_wet_after_dry > 0 else None,
            "stationary_wet": round(stationary, 3) if stationary is not None else None}


def regimes(X: np.ndarray, seed: int = 0) -> dict:
    n = len(X)
    out: dict = {}
    if n >= 3:
        Z, ratio, _ = ml.pca(X, 2)
        out["pca"] = {"xy": Z.round(4).tolist(), "explained": [round(float(r), 3) for r in ratio]}
    if n >= 5:
        out["tsne"] = ml.tsne(X, seed=seed).round(3).tolist()
    if n >= 6 and float(np.ptp(X)) > 0:
        table, best = [], None
        W = ml.rbf_affinity(X)
        for k in range(2, min(5, n // 2) + 1):
            for name, fn in (("minibatch_kmeans", lambda k: ml.minibatch_kmeans(X, k, seed)[0]), ("gmm", lambda k: ml.gmm(X, k, seed)[0]),
                             ("agglomerative", lambda k: ml.agglomerative(X, k)), ("spectral", lambda k: ml.spectral(W, k, seed)[0])):
                lab = fn(k)
                s = ml.silhouette(X, lab)
                table.append({"method": name, "k": k, "silhouette": None if s is None else round(s, 3)})
                if s is not None and (best is None or s > best[0] + 1e-9):
                    best = (s, name, k, lab)
        out["clustering"] = table
        if best:
            s, name, k, lab = best
            prof = [X[lab == c].mean(0) for c in range(k)]
            out["best"] = {"method": name, "k": k, "silhouette": round(s, 3), "labels": [int(v) for v in lab],
                           "profiles": [[round(float(v), 3) for v in p] for p in prof]}
        kk = min(3, n - 1)
        Wn, H, err = ml.nmf(X, kk, seed)
        share = Wn / np.maximum(Wn.sum(1, keepdims=True), 1e-12)
        out["nmf"] = {"components": [[round(float(v), 3) for v in h] for h in H], "error": round(err, 3),
                      "shares": share.round(3).tolist()}
    return out


def build(db: Session, user, seed: int = 0) -> dict:
    rows, skipped, n_plots = _collect(db, user)
    n = len(rows)
    out: dict = {"n_plots": n_plots, "evaluated": n, "truncated": n_plots > MAX_PLOTS, "skipped": skipped,
                 "nodes": [], "edges": [], "communities": [], "markov": None, "regimes": {}, "spectral": None}
    for r in rows:
        out["nodes"].append({k: r[k] for k in ("id", "name", "lat", "lon", "n_events")} |
                            {"flood_years": sorted(r["flood"]), "observed_years": sorted(r["obs"])})
    if n >= 3:
        adj, edges = co_flood_graph(rows)
        out["edges"] = edges
        comm, q = ml.louvain(adj)
        pr = ml.pagerank(adj)
        out["modularity"] = round(q, 3)
        for i, node in enumerate(out["nodes"]):
            node["community"], node["pagerank"] = comm[i], round(pr[i], 4)
        for c in sorted(set(comm.values())):
            mem = [i for i in comm if comm[i] == c]
            yrs = sorted(set().union(*(rows[i]["obs"] for i in mem)))
            per_year = [{"year": y, "flooded": sum(1 for i in mem if y in rows[i]["flood"]),
                         "observed": sum(1 for i in mem if y in rows[i]["obs"])} for y in yrs]
            worst = max(per_year, key=lambda x: (x["flooded"], x["year"])) if per_year else None
            out["communities"].append({"community": c, "members": [rows[i]["id"] for i in mem], "size": len(mem),
                                       "shared_years": [x["year"] for x in per_year if x["flooded"] >= 2],
                                       "worst": worst if worst and worst["flooded"] else None})
        if edges:
            Wm = np.zeros((n, n))
            for i in adj:
                for j, w in adj[i].items():
                    Wm[i, j] = w
            vals, _ = ml.laplacian_eig(Wm)
            k = ml.eigengap_k(vals, min(6, n - 1))
            lab = ml.spectral(Wm, k, seed)[0] if k >= 2 else np.zeros(n, int)
            out["spectral"] = {"eigenvalues": [round(float(v), 4) for v in vals[:min(8, n)]], "k": int(k), "labels": [int(v) for v in lab]}
    out["markov"] = markov(rows, seed)
    if out["markov"]:
        mk = out["markov"]
        for i, r in enumerate(rows):
            last = max(r["obs"]) if r["obs"] else None
            if last is not None:
                p = mk["p_wet_after_wet"] if last in r["flood"] else mk["p_wet_after_dry"]
                out["nodes"][i]["next_year_wet"] = p["mean"]
    if n:
        out["regimes"] = regimes(np.array([r["profile"] for r in rows]), seed)
    out["note"] = tr(
        "Chỉ đọc lịch sử nước radar đã có. Cạnh nối hai thửa có đợt nước trong cùng năm, chỉ tính năm cả hai cùng có ảnh. Xác suất "
        "năm sau gộp cả danh mục và dựa trên ít năm (≤ 10) — là chỉ báo, không phải dự báo. Ở ruộng lúa, \"có nước\" có thể là nước "
        "cho vào ruộng đầu vụ, không phải lũ. Thuật toán tự cài bằng numpy, có bài kiểm tính chất.",
        "Reads stored radar water history only. Two plots are linked when both had a water event in the same year, counting only "
        "years both were imaged. Next-year probabilities pool the whole portfolio over few years (≤ 10) — an indicator, not a "
        "forecast. On rice fields \"water\" may be season-start irrigation, not a flood. Algorithms implemented in numpy, with tests.")
    return out
