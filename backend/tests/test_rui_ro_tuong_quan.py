"""Học máy nhẹ tự cài bằng numpy (services/ml_lite.py, 15/12/2026) — kiểm tính chất toán học của từng thuật toán."""
import numpy as np
import pytest

from app.services import ml_lite as ml


def _blobs(seed=0, n=12, d=12):
    rng = np.random.default_rng(seed)
    a = rng.normal(0.0, 0.05, (n, d))
    b = rng.normal(1.0, 0.05, (n, d))
    c = rng.normal([1.0] * (d // 2) + [0.0] * (d - d // 2), 0.05, (n, d))
    return np.vstack([a, b, c]), np.repeat([0, 1, 2], n)


def _same_partition(a, b):
    """Hai cách gán nhãn có cùng phân hoạch (bất kể tên nhãn)."""
    m = {}
    for x, y in zip(a, b):
        if m.setdefault(x, y) != y:
            return False
    return len(set(m.values())) == len(m)


def test_pca_phuong_sai_va_dau_co_dinh():
    rng = np.random.default_rng(1)
    t = rng.normal(0, 3, 200)
    X = np.c_[t, 0.5 * t + rng.normal(0, 0.1, 200), rng.normal(0, 0.1, 200)]
    Z, ratio, comps = ml.pca(X, 2)
    assert Z.shape == (200, 2) and ratio[0] > 0.95 and ratio.sum() <= 1 + 1e-9
    assert abs(np.linalg.norm(comps[0]) - 1) < 1e-9 and comps[0][np.argmax(np.abs(comps[0]))] > 0
    assert np.allclose(ml.pca(X, 2)[0], Z)                       # tất định


def test_tsne_tach_ba_cum():
    X, y = _blobs()
    Y = ml.tsne(X, seed=0)
    assert Y.shape == (36, 2) and np.all(np.isfinite(Y))
    assert ml.silhouette(Y, y) > 0.5                             # ba cụm vẫn tách rõ trên mặt phẳng
    assert np.allclose(ml.tsne(X, seed=0), Y)


@pytest.mark.parametrize("fn", ["mb", "gmm", "agg", "spec"])
def test_phan_cum_khoi_phuc_ba_cum(fn):
    X, y = _blobs(seed=2)
    lab = {"mb": lambda: ml.minibatch_kmeans(X, 3, seed=1)[0], "gmm": lambda: ml.gmm(X, 3, seed=1)[0],
           "agg": lambda: ml.agglomerative(X, 3), "spec": lambda: ml.spectral(ml.rbf_affinity(X), 3, seed=1)[0]}[fn]()
    assert _same_partition(lab, y)
    assert ml.silhouette(X, lab) > 0.8


def test_trị_rieng_laplace_va_khoang_trong():
    X, _ = _blobs(seed=3)
    vals, _ = ml.laplacian_eig(ml.rbf_affinity(X))
    assert vals[0] < 1e-6 and np.all(np.diff(vals) >= -1e-9)      # λ₁ = 0, tăng dần
    assert ml.eigengap_k(vals, 6) == 3


def test_dot_vat_qua_nam_moi_tinh_ca_hai_nam():
    from app.services import risk_network as rn
    assert rn._event_years([{"start": "2020-12-20", "end": "2021-01-08", "dates": ["2020-12-20", "2021-01-08"]}]) == {2020, 2021}
    assert rn._event_years([{"start": "2019-10-01"}]) == {2019}


def test_dinh_co_lap_cho_tri_rieng_0():
    """Rà mã PR #86: hai khối + một thửa lẻ = 3 thành phần liên thông → đúng 3 trị riêng 0, khoảng trống chọn 3."""
    W = np.zeros((7, 7))
    for g in ([0, 1, 2], [3, 4, 5]):
        for i in g:
            for j in g:
                if i != j:
                    W[i, j] = 1.0
    vals, _ = ml.laplacian_eig(W)
    assert np.sum(vals < 1e-9) == 3 and ml.eigengap_k(vals, 6) == 3


def test_silhouette_mot_cum_khong_dinh_nghia():
    X, _ = _blobs()
    assert ml.silhouette(X, np.zeros(len(X), int)) is None


def test_nmf_khong_am_va_khoi_phuc():
    rng = np.random.default_rng(4)
    W0, H0 = rng.random((30, 2)), rng.random((2, 12))
    W, H, err = ml.nmf(W0 @ H0, 2, seed=0)
    assert W.min() >= 0 and H.min() >= 0 and err < 0.05


def _two_cliques():
    adj = {i: {} for i in range(8)}
    def e(a, b, w=1.0):
        adj[a][b] = adj[b][a] = w
    for g in ([0, 1, 2, 3], [4, 5, 6, 7]):
        for i in g:
            for j in g:
                if i < j:
                    e(i, j)
    e(3, 4, 0.1)                                                  # một cầu yếu
    return adj


def test_louvain_tim_hai_cum_va_modularity_cao_nhat():
    adj = _two_cliques()
    comm, q = ml.louvain(adj)
    assert _same_partition([comm[i] for i in range(8)], [0] * 4 + [1] * 4)
    assert q > 0.4 and abs(q - ml.modularity(adj, comm)) < 1e-12
    assert q >= ml.modularity(adj, {i: 0 for i in range(8)})       # tốt hơn gộp hết một cụm


def test_pagerank_tong_bang_mot_va_nut_trung_tam():
    adj = {0: {1: 1, 2: 1, 3: 1}, 1: {0: 1}, 2: {0: 1}, 3: {0: 1}, 4: {}}     # sao + một nút lẻ
    pr = ml.pagerank(adj)
    assert abs(sum(pr.values()) - 1) < 1e-9 and max(pr, key=pr.get) == 0
    assert pr[1] == pytest.approx(pr[2]) and pr[4] < pr[1]


def test_api_rui_ro_tuong_quan_hai_nhom(monkeypatch):
    """8 thửa: nhóm A ngập tháng 10 các năm chẵn, nhóm B ngập tháng 5 các năm lẻ → Louvain tách 2 nhóm, phân cụm chế độ nước
    tách 2 kiểu mùa, Markov thấy năm ngập hay nối năm khô (xen kẽ), thửa đô thị bị loại, không đọc radar."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services import cache_store, landuse
    from app.services import water_history as wh
    from tests.test_bang_dieu_khien import _login
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    monkeypatch.setattr(wh, "urban", lambda la, lo: {"built_pct": 80} if la > 20 else None)
    monkeypatch.setattr(wh, "canopy", lambda la, lo: None)
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: {"hist": {}})
    c = TestClient(app)
    h = _login(c)
    pts = [(10.30 + i / 100, 105.20) for i in range(4)] + [(10.60 + i / 100, 105.50) for i in range(4)] + [(21.0, 105.8)]
    for i, (la, lo) in enumerate(pts):
        c.post("/api/plots", json={"name": f"Thửa {i}", "location": {"lat": la, "lon": lo}}, headers=h)

    def hist(month, years):
        series = [[f"{y}-{m:02d}-05", -9, -11] for y in range(2016, 2026) for m in (2, 5, 8, 10)]
        ev = [{"start": f"{y}-{month:02d}-05", "dates": [f"{y}-{month:02d}-05"], "peak_cover": "≥50%"} for y in years]
        return {"available": True, "baseline_db": {"p25": -11}, "series": series, "events": ev}
    store = {}
    for i, p in enumerate(pts[:8]):
        store[wh.cache_key(*p)] = hist(10, range(2016, 2026, 2)) if i < 4 else hist(5, range(2017, 2026, 2))
    store[wh.cache_key(*pts[8])] = hist(10, [2020])
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    d = c.get("/api/plots/risk-network?seed=1", headers=h).json()
    assert d["evaluated"] == 8 and d["skipped"]["blind"] == 1
    comm = {n["name"]: n["community"] for n in d["nodes"]}
    assert len({comm[f"Thửa {i}"] for i in range(4)}) == 1 and len({comm[f"Thửa {i}"] for i in range(4, 8)}) == 1
    assert comm["Thửa 0"] != comm["Thửa 4"] and d["modularity"] > 0.3
    assert all(e["weight"] == 1.0 for e in d["edges"]) and len(d["edges"]) == 12       # 2 nhóm × C(4,2) cạnh, không cạnh chéo
    a = next(x for x in d["communities"] if x["size"] == 4)
    assert a["worst"]["flooded"] == 4
    assert abs(sum(n["pagerank"] for n in d["nodes"]) - 1) < 1e-6
    assert d["spectral"]["k"] == 2 and d["spectral"]["eigenvalues"][0] < 1e-6
    mk = d["markov"]
    assert mk["pairs"] == 72 and mk["counts"]["wet_wet"] == 0 and mk["counts"]["dry_dry"] == 0   # xen kẽ hoàn toàn
    assert mk["p_wet_after_dry"]["mean"] > 0.9 and mk["p_wet_after_wet"]["mean"] < 0.1
    rg = d["regimes"]
    assert len(rg["pca"]["xy"]) == 8 and len(rg["tsne"]) == 8 and rg["best"]["k"] == 2 and rg["best"]["silhouette"] > 0.9
    lab = rg["best"]["labels"]
    assert len(set(lab[:4])) == 1 and len(set(lab[4:])) == 1 and lab[0] != lab[4]
    assert {x["method"] for x in rg["clustering"]} == {"minibatch_kmeans", "gmm", "agglomerative", "spectral"}
    assert len(rg["nmf"]["components"]) == 3 and rg["nmf"]["error"] < 0.1
    assert c.get("/api/plots/risk-network").status_code == 401
