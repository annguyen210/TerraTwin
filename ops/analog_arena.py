"""NƠI GIỐNG THỬA NÀY v1 — giao thức đăng ký trước backend/data/eval/analog_v1_protocol.json (commit 499ce2c, 14/12/2026).

Chạy NGOÀI máy chủ, theo thứ tự (mỗi bước chạy tiếp được nếu bị cắt):
  python ops/analog_arena.py fetch     # vectơ AlphaEarth 2025 cho 1 098 điểm radar + điểm ảnh cho bảng đo chỉ mục → D:/tt-scratch/analog
  python ops/analog_arena.py freeze    # ghi backend/data/analog_corpus.npz (commit TRƯỚC khi chấm)
  python ops/analog_arena.py run       # chấm cổng + phần bổ sung + bảng đo chỉ mục → backend/data/eval/analog_v1_result.json
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services import aef  # noqa: E402

EV = ROOT / "backend" / "data" / "eval"
PROTO = EV / "analog_v1_protocol.json"
OUT = EV / "analog_v1_result.json"
CORPUS = ROOT / "backend" / "data" / "analog_corpus.npz"
# Tập kiểm tra (13 tỉnh) và mô hình độ cao đối chiếu lấy từ kết quả v3 đã công bố — ghim mã băm (rà mã PR #91: sửa tệp v3 là
# âm thầm đổi tập kiểm tra so với giao thức đã đăng ký).
V3_RESULT = EV / "flood_susceptibility_v3_result.json"
V3_RESULT_SHA256 = "9fa9aa9b1ea0f7697e62f30405b83cdb96cbbed42c0b332ccfa1c8f3d9268d21"   # băm sau khi đổi CRLF → LF (bản trong git; máy Windows autocrlf)
WORK = Path(os.environ.get("ANALOG_WORK", "D:/tt-scratch/analog"))
SEED = 20261214
YEAR = 2025
HALF_PX = 5
BENCH_PER_CHUNK = 32
BENCH_QUERIES = 400
SOURCES = (("v1", "flood_susceptibility_rows.jsonl"), ("v2", "flood_susceptibility_v2_rows.jsonl"),
           ("v3", "flood_susceptibility_v3_rows.jsonl"))
TERRAIN = ("elev_m", "slope_deg", "relief_m", "dist_coast_km", "dist_river_km")


def points() -> list[dict]:
    out = []
    for src, f in SOURCES:
        for line in (EV / f).read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("radar_ok") and "elev_m" in r:
                    out.append({**r, "src": src, "key": f"{src}:{r['id']}"})
    return out


# ───────────────────────────── fetch ─────────────────────────────
def _bench_pixels(lat: float, lon: float, i: int) -> tuple[list, list]:
    """32 điểm ảnh kho + (400 điểm đầu) 1 điểm ảnh truy vấn từ khối 256 × 256 chứa điểm, bỏ cửa sổ 11 × 11 của điểm."""
    r, c = aef.pixel(lat, lon)
    t = aef.YEARS.index(YEAR)
    ch = aef._chunk(t, r // aef.SHARD, c // aef.SHARD, (r % aef.SHARD) // aef.INNER, (c % aef.SHARD) // aef.INNER)
    if ch is None:
        return [], []
    pr, pc = r % aef.INNER, c % aef.INNER
    valid = ~(ch == aef.NODATA).any(axis=0)
    valid[max(0, pr - HALF_PX):pr + HALF_PX + 1, max(0, pc - HALF_PX):pc + HALF_PX + 1] = False
    ys, xs = np.nonzero(valid)
    if len(ys) == 0:
        return [], []
    rng = np.random.default_rng(SEED + i)
    pick = rng.choice(len(ys), size=min(len(ys), BENCH_PER_CHUNK + 1), replace=False)
    vec = [ch[:, ys[j], xs[j]].astype(int).tolist() for j in pick]
    return vec[:BENCH_PER_CHUNK], (vec[BENCH_PER_CHUNK:] if i < BENCH_QUERIES else [])


def fetch() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    part = WORK / "fetch.jsonl"
    # đã xong = có vectơ, hoặc ô trống thật; lỗi mạng thì lần gọi sau thử lại
    done = {r["key"] for r in (json.loads(l) for l in part.read_text(encoding="utf-8").splitlines() if l.strip())
            if r["ok"] or r.get("why") == "ô trống"} if part.exists() else set()
    pts = points()
    todo = [(i, p) for i, p in enumerate(pts) if p["key"] not in done]
    print(f"{len(pts)} điểm, đã có {len(done)}, còn {len(todo)}", flush=True)
    lock = threading.Lock()
    t0 = time.perf_counter()

    def one(i: int, p: dict) -> dict:
        try:
            v, n = aef.around(p["lat"], p["lon"], YEAR, half_px=HALF_PX)
            corpus, query = _bench_pixels(p["lat"], p["lon"], i)
        except Exception as e:                                     # mạng hỏng sau 5 lần thử → ghi lý do, điểm bị loại
            return {"key": p["key"], "i": i, "ok": False, "why": f"{type(e).__name__}: {e}"[:200]}
        if v is None:
            return {"key": p["key"], "i": i, "ok": False, "why": "ô trống"}
        return {"key": p["key"], "i": i, "ok": True, "n_px": n, "emb": [round(float(x), 6) for x in v],
                "bench": corpus, "query": query}

    with ThreadPoolExecutor(max_workers=int(os.environ.get("ANALOG_THREADS", "3"))) as ex, part.open("a", encoding="utf-8") as f:
        futs = [ex.submit(one, i, p) for i, p in todo]
        for k, fu in enumerate(as_completed(futs), 1):
            r = fu.result()
            with lock:
                f.write(json.dumps(r) + "\n")
                f.flush()
            if k % 25 == 0 or k == len(futs):
                el = time.perf_counter() - t0
                print(f"[{k}/{len(futs)}] {el:.0f} s, còn ~{el / k * (len(futs) - k) / 60:.0f} phút", flush=True)


# ───────────────────────────── freeze ─────────────────────────────
def _fetched() -> dict[str, dict]:
    rows = {}
    for line in (WORK / "fetch.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r["ok"] or r["key"] not in rows:       # một điểm có thể được thử lại sau lần lỗi mạng — lấy lần thành công
                rows[r["key"]] = r
    return rows


def freeze() -> None:
    pts, got = points(), _fetched()
    miss = [p["key"] for p in pts if p["key"] not in got]
    if miss:
        sys.exit(f"DỪNG — còn {len(miss)} điểm chưa tải; chạy fetch trước.")
    keep = [p for p in pts if got[p["key"]]["ok"]]
    arr = {
        "key": np.array([p["key"] for p in keep]), "src": np.array([p["src"] for p in keep]),
        "province": np.array([p["province"] for p in keep]), "district": np.array([p["district"] for p in keep]),
        "lat": np.array([p["lat"] for p in keep]), "lon": np.array([p["lon"] for p in keep]),
        "label": np.array([p["label"] for p in keep], dtype=np.int8),
        "n_events": np.array([p["n_events"] for p in keep], dtype=np.int16),
        "n_scenes": np.array([p["n_scenes"] for p in keep], dtype=np.int16),
        "terrain": np.array([[p[k] for k in TERRAIN] for p in keep], dtype=np.float32),
        "emb": np.array([got[p["key"]]["emb"] for p in keep], dtype=np.float32),
    }
    CORPUS.parent.mkdir(parents=True, exist_ok=True)
    with CORPUS.open("wb") as f:
        np.savez_compressed(f, **arr)
    bench = [v for p in keep for v in got[p["key"]]["bench"]]
    query = [v for p in keep for v in got[p["key"]]["query"]]
    np.savez_compressed(WORK / "bench.npz", corpus=np.array(bench, dtype=np.int8), query=np.array(query, dtype=np.int8))
    bad = [{"key": k, "why": got[k]["why"]} for k in (p["key"] for p in pts) if not got[k]["ok"]]
    (WORK / "excluded.json").write_text(json.dumps(bad, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"kho {len(keep)} điểm (loại {len(bad)}), sha256 {hashlib.sha256(CORPUS.read_bytes()).hexdigest()}; "
          f"bảng đo {len(bench)} vectơ kho / {len(query)} truy vấn")


# ───────────────────────────── run ─────────────────────────────
def _committed(path: Path) -> str:
    """Commit gần nhất của tệp — DỪNG nếu có sửa chưa commit hoặc nội dung khác bản đã commit."""
    rel = path.relative_to(ROOT).as_posix()
    dirty = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    commit = subprocess.run(["git", "log", "-1", "--format=%H", "--", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    body = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True).stdout if commit else b""
    if dirty or not commit or body != path.read_bytes():
        sys.exit(f"DỪNG — {rel} có sửa chưa commit hoặc khác bản đã commit.")
    return commit


def _auc(y: np.ndarray, s: np.ndarray) -> float:
    """AUC = xác suất một điểm dương có điểm số cao hơn một điểm âm (hoà tính nửa) — thứ hạng trung bình."""
    y, s = np.asarray(y), np.asarray(s, float)
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s))
    ss = s[order]
    i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j + 1] == ss[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    npos, nneg = int(y.sum()), int(len(y) - y.sum())
    return float((ranks[y == 1].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def _knn_scores(tree, Xq: np.ndarray, ytr: np.ndarray, base: float, ks: list[int]) -> dict[int, np.ndarray]:
    """Một lượt tìm kmax láng giềng / điểm, rồi tính điểm cho mọi k: (số láng giềng dương + 2·b) / (k + 2)."""
    kmax = max(ks)
    lab = np.array([ytr[tree.query(q, kmax)[0]] for q in Xq], dtype=float).reshape(len(Xq), kmax)
    return {k: (lab[:, :k].sum(axis=1) + 2 * base) / (k + 2) for k in ks}


def _terrain_x(T: np.ndarray) -> np.ndarray:
    """Cùng biến đổi với ops/flood_susceptibility._x (5 đặc trưng địa hình)."""
    return np.column_stack([np.log1p(np.maximum(0.0, T[:, 0] + 5)), T[:, 1], np.log1p(T[:, 2]), np.log1p(T[:, 3]), np.log1p(T[:, 4])])


def evaluate(c: dict, proto: dict) -> dict:
    from app.services import vindex
    from app.services.analogs import _xyz
    if hashlib.sha256(V3_RESULT.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != V3_RESULT_SHA256:
        sys.exit("DỪNG — data/eval/flood_susceptibility_v3_result.json khác bản đã ghim (tập kiểm tra 13 tỉnh / mô hình độ cao đổi).")
    v3 = json.loads(V3_RESULT.read_text(encoding="utf-8"))
    test_p = set(v3["test_provinces"])
    prov, src, y = c["province"], c["src"], c["label"].astype(int)
    tr = np.array([p not in test_p for p in prov])
    te = np.array([s == "v3" and p in test_p for s, p in zip(src, prov)])
    Xtr, ytr, Xte, yte = c["emb"][tr], y[tr], c["emb"][te], y[te]
    base = float(ytr.mean())
    ks = [5, 10, 15, 25, 40]
    # k chọn bằng kiểm định chéo 5 phần theo tỉnh, CHỈ trên tập huấn luyện
    provs = sorted(set(prov[tr]))
    fold_of = {p: i % 5 for i, p in enumerate(provs)}
    folds = np.array([fold_of[p] for p in prov[tr]])
    pooled = {k: np.zeros(tr.sum()) for k in ks}
    for f in range(5):
        a, b = folds != f, folds == f
        bf = float(ytr[a].mean())
        sc = _knn_scores(vindex.BallTree(Xtr[a]), Xtr[b], ytr[a], bf, ks)
        for k in ks:
            pooled[k][b] = sc[k]
    cv = {k: round(_auc(ytr, pooled[k]), 4) for k in ks}
    k = max(ks, key=lambda kk: (cv[kk], kk))
    s_te = _knn_scores(vindex.BallTree(Xtr), Xte, ytr, base, [k])[k]
    auc = _auc(yte, s_te)
    brier = float(((s_te - yte) ** 2).mean())
    brier0 = float(((base - yte) ** 2).mean())
    bss = 1 - brier / brier0
    g = proto["evaluation"]["gate"]
    checks = {"min_test_points": int(te.sum()) >= g["min_test_points"], "min_test_positives": int(yte.sum()) >= g["min_test_positives"],
              "auc": auc >= g["auc_min"], "brier_skill": bss > g["brier_skill_vs_base_rate_min"]}
    # phần bổ sung — không thuộc cổng
    w = v3["weights"]
    elev = np.log1p(np.maximum(0.0, c["terrain"][te][:, 0] + 5))
    s_el = 1 / (1 + np.exp(-(w["w"][0] + w["w"][1] * (elev - w["mu"][0]) / w["sd"][0])))
    auc_el = _auc(yte, s_el)
    rng = np.random.default_rng(SEED)
    deltas = []
    for _ in range(2000):
        i = rng.integers(0, len(yte), len(yte))
        if 0 < yte[i].sum() < len(i):
            deltas.append(_auc(yte[i], s_te[i]) - _auc(yte[i], s_el[i]))
    Ttr, Tte = _terrain_x(c["terrain"][tr]), _terrain_x(c["terrain"][te])
    mu, sd = Ttr.mean(axis=0), Ttr.std(axis=0) + 1e-9
    s_ter = _knn_scores(vindex.KDTree((Ttr - mu) / sd), (Tte - mu) / sd, ytr, base, [k])[k]
    s_loc = _knn_scores(vindex.KDTree(_xyz(c["lat"][tr], c["lon"][tr])), _xyz(c["lat"][te], c["lon"][te]), ytr, base, [k])[k]
    return {
        "n_train": int(tr.sum()), "n_test": int(te.sum()), "pos_test": int(yte.sum()), "pos_rate_train": round(base, 3),
        "test_provinces": sorted(test_p), "cv_auc_by_k": {str(kk): v for kk, v in cv.items()}, "k": k,
        "auc": round(auc, 3), "brier": round(brier, 4), "brier_base_rate": round(brier0, 4), "brier_skill": round(bss, 3),
        "checks": checks, "passed": all(checks.values()),
        "supplementary": {
            "auc_elevation_model": round(auc_el, 3),
            "delta_auc_vs_elevation": {"mean": round(float(np.mean(deltas)), 3),
                                       "ci95": [round(float(np.quantile(deltas, 0.025)), 3), round(float(np.quantile(deltas, 0.975)), 3)],
                                       "n_boot": len(deltas)},
            "auc_terrain_knn": round(_auc(yte, s_ter), 3), "auc_location_knn": round(_auc(yte, s_loc), 3)},
    }


def bench() -> dict:
    from app.services import vindex
    z = np.load(WORK / "bench.npz")
    X, Q = aef.dequantize(z["corpus"]), aef.dequantize(z["query"])
    K = 10
    exact = [vindex.brute_knn(X, q, K)[0] for q in Q]
    makers = [
        ("brute", True, lambda: None, lambda ix, q: vindex.brute_knn(X, q, K), lambda ix: X.nbytes),
        ("kd_tree", True, lambda: vindex.KDTree(X, leaf=32), lambda ix, q: ix.query(q, K), lambda ix: ix.nbytes()),
        ("ball_tree", True, lambda: vindex.BallTree(X, leaf=32), lambda ix, q: ix.query(q, K), lambda ix: ix.nbytes()),
        ("vp_tree", True, lambda: vindex.VPTree(X, leaf=32, seed=SEED), lambda ix, q: ix.query(q, K), lambda ix: ix.nbytes()),
        ("hnsw", False, lambda: vindex.HNSW(X, M=16, ef_construction=100, seed=SEED), lambda ix, q: ix.query(q, K, ef=64), lambda ix: ix.nbytes()),
        ("ivf_flat", False, lambda: vindex.IVFFlat(X, nlist=256, train_n=20000, iters=20, seed=SEED), lambda ix, q: ix.query(q, K, nprobe=8), lambda ix: ix.nbytes()),
        ("ivf_pq", False, lambda: vindex.IVFPQ(X, nlist=256, m=8, train_n=20000, iters=20, seed=SEED), lambda ix, q: ix.query(q, K, nprobe=8), lambda ix: ix.nbytes()),
    ]
    rows = []
    for name, is_exact, make, query, nbytes in makers:
        t0 = time.perf_counter()
        ix = make()
        build = time.perf_counter() - t0
        t0 = time.perf_counter()
        got = [query(ix, q)[0] for q in Q]
        qms = (time.perf_counter() - t0) / len(Q) * 1000
        rec = float(np.mean([len(set(a.tolist()) & set(e.tolist())) / K for a, e in zip(got, exact)]))
        rows.append({"method": name, "exact": is_exact, "recall_at_10": round(rec, 4), "query_ms": round(qms, 2),
                     "build_s": round(build, 1), "bytes_per_vector": round(nbytes(ix) / len(X), 1)})
        print(rows[-1], flush=True)
    return {"n_corpus": int(len(X)), "n_query": int(len(Q)), "dim": int(X.shape[1]), "k": K,
            "bench_sha256": hashlib.sha256((WORK / "bench.npz").read_bytes()).hexdigest(), "rows": rows}


def run() -> None:
    # Giao thức cho chạy MỘT lần — đã có kết quả thì dừng, không ghi đè cổng / số đo đã công bố (rà mã PR #91).
    if OUT.exists():
        sys.exit(f"DỪNG — {OUT.name} đã có (giao thức chỉ cho chạy một lần); muốn chạy lại phải đăng ký giao thức mới.")
    pc, cc = _committed(PROTO), _committed(CORPUS)
    _committed(V3_RESULT)
    proto = json.loads(PROTO.read_text(encoding="utf-8"))
    z = np.load(CORPUS, allow_pickle=False)
    c = {k: z[k] for k in z.files}
    ex = json.loads((WORK / "excluded.json").read_text(encoding="utf-8"))
    res = {"protocol": PROTO.name, "protocol_sha256": hashlib.sha256(PROTO.read_bytes()).hexdigest(), "protocol_commit": pc,
           "corpus_sha256": hashlib.sha256(CORPUS.read_bytes()).hexdigest(), "corpus_commit": cc,
           "ran_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
           "year": YEAR, "n_corpus": int(len(c["key"])), "n_excluded": len(ex), "excluded": ex}
    res.update(evaluate(c, proto))
    print({k: res[k] for k in ("k", "auc", "brier_skill", "checks", "passed")}, res["supplementary"], flush=True)
    res["index_bench"] = bench()
    res["run_log"] = ("Chạy một lần theo giao thức; vectơ tải qua services/aef.py (3 luồng), điểm lỗi mạng được thử lại trong "
                      "cùng lượt tải trước khi đóng băng kho.")
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, OUT)
    print("→", OUT.name, "ĐẠT" if res["passed"] else "TRƯỢT")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"fetch": fetch, "freeze": freeze, "run": run}.get(cmd, lambda: sys.exit(__doc__))()
