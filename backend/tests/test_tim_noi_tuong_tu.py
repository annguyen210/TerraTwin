"""Đợt E — Nơi giống thửa này (14/12/2026): chỉ mục láng giềng tự cài (services/vindex.py), lưới AlphaEarth giữ vị trí
(aef.grid), dịch vụ so sánh (services/analogs.py) và giao thức đăng ký trước analog_v1 (commit 499ce2c)."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.services import aef, analogs, cache_store, vindex

EV = Path(__file__).resolve().parents[1] / "data" / "eval"
PROTOCOL_SHA256 = "9532101e96776be1941dbfe0b35f6178c101bf26cd44cc8fca59fc8c675267e2"
PROTOCOL_COMMIT = "499ce2c"


def _clustered(n: int, d: int, seed: int, unit: bool = True) -> np.ndarray:
    rng = np.random.default_rng(seed)
    C = rng.normal(size=(12, d))
    X = C[rng.integers(12, size=n)] + 0.35 * rng.normal(size=(n, d))
    if unit:
        X /= np.linalg.norm(X, axis=1, keepdims=True)
    return X.astype(np.float32)


@pytest.mark.parametrize("make,d", [(lambda X: vindex.KDTree(X, leaf=8), 2), (lambda X: vindex.KDTree(X, leaf=16), 16),
                                    (lambda X: vindex.BallTree(X, leaf=16), 64), (lambda X: vindex.VPTree(X, leaf=16, seed=3), 64)])
def test_cay_chinh_xac_trung_vet_can(make, d):
    X = _clustered(1500, d, seed=d, unit=d > 2)
    ix = make(X)
    rng = np.random.default_rng(7)
    for q in X[rng.choice(len(X), 25, replace=False)] + 0.01 * rng.normal(size=(25, d)).astype(np.float32):
        e, de = vindex.brute_knn(X, q, 10)
        a, da = ix.query(q, 10)
        assert a.tolist() == e.tolist() and np.allclose(da, de, atol=1e-4)


def test_hnsw_va_ivf_xap_xi_tot_ivfpq_nen_vecto():
    X = _clustered(800, 32, seed=1)
    Q = X[:40] + 0.02 * np.random.default_rng(2).normal(size=(40, 32)).astype(np.float32)
    exact = [set(vindex.brute_knn(X, q, 10)[0].tolist()) for q in Q]

    def recall(f):
        return np.mean([len(set(f(q).tolist()) & e) / 10 for q, e in zip(Q, exact)])
    h = vindex.HNSW(X, M=8, ef_construction=40, seed=0)
    assert recall(lambda q: h.query(q, 10, ef=40)[0]) >= 0.95
    ivf = vindex.IVFFlat(X, nlist=16, train_n=800, iters=10, seed=0)
    assert recall(lambda q: ivf.query(q, 10, nprobe=16)[0]) == 1.0            # quét mọi cụm = vét cạn
    pq = vindex.IVFPQ(X, nlist=16, m=8, train_n=800, iters=10, seed=0)
    assert pq.codes.shape == (800, 8) and pq.codes.dtype == np.uint8 and pq.X is None   # 8 byte / vectơ, bỏ vectơ gốc
    assert recall(lambda q: pq.query(q, 10, nprobe=16)[0]) >= 0.5


def test_luoi_alphaearth_ghep_khoi_dung_vi_tri(monkeypatch):
    """aef.grid ghép ≤ 4 khối con 256 × 256: mỗi ô mang (hàng, cột) toàn cầu của nó → kiểm đúng chỗ ở cả mép khối."""
    def fake_chunk(t, sy, sx, iy, ix):
        r0, c0 = sy * aef.SHARD + iy * aef.INNER, sx * aef.SHARD + ix * aef.INNER
        rr, cc = np.meshgrid(np.arange(r0, r0 + aef.INNER), np.arange(c0, c0 + aef.INNER), indexing="ij")
        ch = np.zeros((64, aef.INNER, aef.INNER), dtype="<i1")
        ch[0], ch[1] = (rr % 100).astype("<i1"), (cc % 100).astype("<i1")
        return ch
    monkeypatch.setattr(aef, "_chunk", fake_chunk)
    lat, lon = 20.45, 105.96
    r, c = aef.pixel(lat, lon)
    lat_edge = aef.Y0 - ((r // aef.INNER + 1) * aef.INNER - 0.5) * aef.GSD     # đặt hộp vắt qua mép khối
    g, (w, s, e, n) = aef.grid(lat_edge - 0.005, lon - 0.005, lat_edge + 0.005, lon + 0.005, 2025)
    R0, C0 = aef.pixel(lat_edge + 0.005, lon - 0.005)
    assert g.shape[0] == 64 and g.shape[1] > 100 and g.shape[2] > 100
    assert g[0, :, 0].tolist() == [(R0 + i) % 100 for i in range(g.shape[1])]
    assert g[1, 0, :].tolist() == [(C0 + j) % 100 for j in range(g.shape[2])]
    assert abs(w - (aef.X0 + C0 * aef.GSD)) < 1e-9 and abs(n - (aef.Y0 - R0 * aef.GSD)) < 1e-9 and s < n and w < e


@pytest.fixture
def kho_gia(tmp_path, monkeypatch):
    """Kho 60 điểm giả: vectơ đơn vị ngẫu nhiên, điểm 0 trùng chỗ thửa (phải bị loại khỏi 'nơi giống')."""
    rng = np.random.default_rng(5)
    E = rng.normal(size=(60, 64)).astype(np.float32)
    E /= np.linalg.norm(E, axis=1, keepdims=True)
    lat = np.r_[20.45, 20.0 + rng.random(59) * 2].astype(float)
    lon = np.r_[105.96, 105.0 + rng.random(59) * 2].astype(float)
    p = tmp_path / "kho.npz"
    np.savez_compressed(p, key=np.array([f"v3:q{i:03d}" for i in range(60)]), src=np.array(["v3"] * 60),
                        province=np.array(["Hà Nam"] * 60), district=np.array(["Thanh Liem"] * 60), lat=lat, lon=lon,
                        label=(np.arange(60) % 3 == 0).astype(np.int8), n_events=(np.arange(60) % 3 == 0).astype(np.int16) * 4,
                        n_scenes=np.full(60, 300, np.int16), terrain=np.zeros((60, 5), np.float32), emb=E)
    q = E[0] * 0.6 + E[1] * 0.8
    q /= np.linalg.norm(q)
    monkeypatch.setattr(analogs, "CORPUS", p)
    analogs.corpus.cache_clear()
    analogs.evaluation.cache_clear()
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda k, v, ttl: None)
    monkeypatch.setattr(aef, "around", lambda la, lo, y, half_px=1: (q.astype(np.float32), 121))
    qi = np.round(np.sign(q) * np.sqrt(np.abs(q)) * 127.5).astype("<i1")        # ngược của aef.dequantize ((x/127.5)²·dấu)
    grid = np.tile(qi[:, None, None], (1, 30, 40))
    grid[:, 0, 0] = aef.NODATA
    monkeypatch.setattr(aef, "grid", lambda *a: (grid, (105.95, 20.44, 105.97, 20.46)))
    yield E, q
    analogs.corpus.cache_clear()
    analogs.evaluation.cache_clear()


def test_noi_giong_xep_theo_do_giong_bo_cho_trung_va_gan_nhat_theo_km(kho_gia, monkeypatch, tmp_path):
    E, q = kho_gia
    monkeypatch.setattr(analogs, "RESULT", tmp_path / "khong_co.json")
    r = analogs.similar(20.45, 105.96)
    assert r["available"] and r["n_corpus"] == 60 and len(r["national"]) == 8 and len(r["nearest"]) == 8
    sims = [x["similarity"] for x in r["national"]]
    assert sims == sorted(sims, reverse=True)
    assert all(x["key"] != "v3:q000" for x in r["national"])                     # chính chỗ thửa (< 0,5 km) không tính
    assert r["national"][0]["key"] == "v3:q001"                                    # q gần E[1] nhất sau khi bỏ E[0]
    kms = [x["km"] for x in r["nearest"]]
    assert kms == sorted(kms) and r["nearest"][0]["key"] == "v3:q000" and kms[0] < 0.01
    assert r["local"]["png"].startswith("data:image/png;base64,") and r["local"]["size"] == [40, 30]
    assert r["local"]["share_ge_0_9"] == 1.0 and r["indicator"] is None              # chưa có bảng chấm → không con số tổng hợp
    assert "AlphaEarth" in r["attribution"]


def test_chi_bao_chi_hien_khi_bang_cham_dat(kho_gia, monkeypatch, tmp_path):
    for passed in (False, True):
        f = tmp_path / f"kq_{passed}.json"
        f.write_text(json.dumps({"passed": passed, "k": 10, "auc": 0.8, "brier_skill": 0.2,
                                 "supplementary": {"auc_elevation_model": 0.82}}), encoding="utf-8")
        monkeypatch.setattr(analogs, "RESULT", f)
        analogs.evaluation.cache_clear()
        r = analogs.similar(20.45, 105.96)
        if passed:
            assert r["indicator"]["k"] == 10 and "trong 10 nơi giống" in r["indicator"]["sentence"]
            assert "AUC 0,8 " in r["indicator"]["sentence"]                    # dấu phẩy thập phân kiểu Việt
        else:
            assert r["indicator"] is None and "không có con số tổng hợp" in r["note"]


def test_tuyen_tu_choi_ngoai_viet_nam():
    from app.main import app
    with TestClient(app) as c:
        assert c.get("/api/analogs?lat=40&lon=107").status_code == 422


def test_giao_thuc_dang_ky_truoc_khong_bi_sua():
    assert hashlib.sha256((EV / "analog_v1_protocol.json").read_bytes()).hexdigest() == PROTOCOL_SHA256
    p = json.loads((EV / "analog_v1_protocol.json").read_text(encoding="utf-8"))
    assert p["evaluation"]["gate"]["auc_min"] == 0.75 and p["corpus"]["embedding"].startswith("services/aef.around(lat, lon, 2025, half_px=5)")
    assert analogs.YEAR == 2025 and analogs.HALF_PX == 5                          # sản phẩm dùng đúng năm / cửa sổ đã đăng ký


CORPUS_SHA256 = "ea6cd413bae57524f39c133d40f747241c32c83a8bdd7186757879724b22327f"
CORPUS_COMMIT = "0e85ee7214409f737f55a4b1f340c8942137246c"


def test_kho_dong_bang_va_ket_qua_cham_khop():
    """Kho đóng băng (0e85ee7) TRƯỚC khi chấm; kết quả gắn đúng mã băm giao thức + kho; cổng tính đúng từ số; k chọn theo
    kiểm định chéo (không theo tập kiểm tra); thẻ mô hình khớp."""
    from app.services import model_cards
    assert hashlib.sha256((Path(analogs.DATA) / "analog_corpus.npz").read_bytes()).hexdigest() == CORPUS_SHA256
    r = json.loads((EV / "analog_v1_result.json").read_text(encoding="utf-8"))
    assert (r["protocol_sha256"], r["protocol_commit"][:7]) == (PROTOCOL_SHA256, PROTOCOL_COMMIT)
    assert (r["corpus_sha256"], r["corpus_commit"]) == (CORPUS_SHA256, CORPUS_COMMIT)
    # tập kiểm tra = đúng 13 tỉnh của kết quả v3 đã ghim (rà mã PR #91)
    v3 = EV / "flood_susceptibility_v3_result.json"
    # băm sau khi đổi CRLF → LF: máy Windows (autocrlf) lấy tệp ra dạng CRLF, CI Linux dạng LF — cùng một bản trong git
    assert hashlib.sha256(v3.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == "9fa9aa9b1ea0f7697e62f30405b83cdb96cbbed42c0b332ccfa1c8f3d9268d21"
    assert r["test_provinces"] == sorted(json.loads(v3.read_text(encoding="utf-8"))["test_provinces"]) and len(r["test_provinces"]) == 13
    g = json.loads((EV / "analog_v1_protocol.json").read_text(encoding="utf-8"))["evaluation"]["gate"]
    assert r["checks"] == {"min_test_points": r["n_test"] >= g["min_test_points"], "min_test_positives": r["pos_test"] >= g["min_test_positives"],
                           "auc": r["auc"] >= g["auc_min"], "brier_skill": r["brier_skill"] > g["brier_skill_vs_base_rate_min"]}
    assert r["passed"] == all(r["checks"].values())
    cv = {int(k): v for k, v in r["cv_auc_by_k"].items()}
    assert r["k"] == max(cv, key=lambda k: (cv[k], k))
    assert {x["method"] for x in r["index_bench"]["rows"]} == {"brute", "kd_tree", "ball_tree", "vp_tree", "hnsw", "ivf_flat", "ivf_pq"}
    assert all(x["recall_at_10"] == 1.0 for x in r["index_bench"]["rows"] if x["exact"])      # cây chính xác = vét cạn
    card = next(x for x in model_cards.cards() if x["id"] == "analog_v1")
    assert card["status"] == ("accepted" if r["passed"] else "rejected") and len(card["index_bench"]["rows"]) == 7
