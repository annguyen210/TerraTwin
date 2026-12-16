"""Chia đội thực địa đều tải (v1.26.0, 15/12/2026 — đợt G3): Dinic + luồng chi phí nhỏ nhất (Bellman-Ford).

Ghim: Dinic đúng trên đồ thị kinh điển; cách giao thửa = vét cạn (giao nhiều nhất, rồi rẻ nhất) trên ca ngẫu nhiên nhỏ; chia đều
tải sửa được ca cắt cây khung dồn 10/1/1 và ghi thẳng cái giá quãng đường; bán kính tối đa tách thửa ngoài tầm / quá tải; API
nhận split + max_km, mặc định giữ cách cũ.
"""
import itertools
import json
import random
from pathlib import Path

import pytest

from app.services import flow, route_opt

ROOT = Path(__file__).resolve().parents[2]


def test_dinic_do_thi_kinh_dien():
    # CLRS hình 26.1: luồng cực đại 23
    g = flow.Graph(6)
    for u, v, c in [(0, 1, 16), (0, 2, 13), (1, 3, 12), (2, 1, 4), (2, 4, 14), (3, 2, 9), (3, 5, 20), (4, 3, 7), (4, 5, 4)]:
        g.add(u, v, c)
    assert flow.dinic(g, 0, 5) == 23


def test_giao_thua_khop_vet_can():
    rng = random.Random(20261215)
    for _ in range(150):
        n, k = rng.randint(1, 6), rng.randint(1, 3)
        C = [[rng.randint(0, 40) for _ in range(k)] for _ in range(n)]
        cap = [rng.randint(0, 3) for _ in range(k)]
        mx = rng.choice([None, 20, 30])
        r = flow.assign(C, cap, mx)
        best = None
        for ch in itertools.product([None, *range(k)], repeat=n):
            if any(ch.count(j) > cap[j] for j in range(k)):
                continue
            if any(c is not None and mx is not None and C[i][c] > mx for i, c in enumerate(ch)):
                continue
            key = (-sum(c is not None for c in ch), sum(C[i][c] for i, c in enumerate(ch) if c is not None))
            best = key if best is None or key < best else best
        assert (-r["assigned"], r["cost_m"]) == best
        assert all(r["team"].count(j) <= cap[j] for j in range(k))
        assert set(r["out_of_reach"]).isdisjoint(r["over_capacity"])
        assert all(r["team"][i] is None for i in r["out_of_reach"] + r["over_capacity"])


def _lech():
    rng = random.Random(3)
    return [(10.70 + rng.uniform(0, 0.03), 105.10 + rng.uniform(0, 0.03)) for _ in range(9)] + \
           [(10.9, 105.4), (10.5, 105.5), (10.95, 105.0)]


def test_deu_tai_sua_ca_cay_khung_don_viec_va_ghi_gia_quang_duong():
    b = route_opt.balance_teams(_lech(), 3, seed=0)
    assert b["sizes_nearest"] == [10, 1, 1]                       # cắt cây khung: một đội ôm 10 thửa
    assert b["sizes"] == [4, 4, 4] and b["cap"] == 4
    assert sorted(i for g in b["groups"] for i in g) == list(range(12))
    assert b["sum_km"] > b["sum_km_nearest"]                       # cái giá: tổng quãng dài hơn — trang ghi thẳng
    assert b["out_of_reach"] == [] and b["over_capacity"] == []
    assert b == route_opt.balance_teams(_lech(), 3, seed=0)        # tất định


def test_ban_kinh_tach_thua_ngoai_tam_va_qua_tai():
    b = route_opt.balance_teams(_lech(), 3, seed=0, max_km=10)
    pts = _lech()
    for j, g in enumerate(b["groups"]):
        d = b["depots"][j]
        assert all(route_opt.haversine(pts[i], (d["lat"], d["lon"])) <= 10 + 1e-6 for i in g)
    assert b["out_of_reach"] and b["over_capacity"]
    assigned = sum(b["sizes"])
    assert assigned + len(b["out_of_reach"]) + len(b["over_capacity"]) == 12
    # rà mã PR #105: điểm tập kết trả về là cái đã dùng để giao thửa — kể cả khi dừng vì hết số lượt lặp
    for iters in (1, 2, 3):
        b3 = route_opt.balance_teams(_lech(), 3, seed=0, max_km=25, iters=iters)
        for j, g in enumerate(b3["groups"]):
            d = b3["depots"][j]
            assert all(route_opt.haversine(pts[i], (d["lat"], d["lon"])) <= 25 + 1e-6 for i in g)
    # "theo cụm gần" + bán kính: không giới hạn số thửa mỗi đội, điểm tập kết của cách Kruskal, không đổi sang chia đều
    nb = route_opt.balance_teams(_lech(), 3, seed=0, max_km=10, balanced=False)
    assert nb["cap"] == 12 and nb["over_capacity"] == [] and nb["iterations"] == 1 and max(nb["sizes"]) > 4
    one = route_opt.balance_teams(_lech(), 2, seed=0, base=(10.71, 105.11))
    assert all(d["method"] == "base" for d in one["depots"]) and one["iterations"] == 1


def test_api_nhan_split_va_mac_dinh_giu_cach_cu(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services import cache_store, flood_season, landuse
    from app.services import water_history as wh
    from tests.test_bang_dieu_khien import _login
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    for f in ("urban", "canopy"):
        monkeypatch.setattr(wh, f, lambda la, lo: None)
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: {"hist": {}})
    monkeypatch.setattr(flood_season, "gate_passed", lambda: True)
    monkeypatch.setattr(flood_season, "season_cached", lambda la, lo: {"months": [9, 10, 11]})
    c = TestClient(app)
    h = _login(c)
    pts = [(10.30, 105.23), (10.301, 105.231), (10.302, 105.232), (10.303, 105.233), (10.60, 105.60)]
    for i, (la, lo) in enumerate(pts):
        c.post("/api/plots", json={"name": f"Thửa {i}", "location": {"lat": la, "lon": lo}}, headers=h)
    from datetime import date
    y = date.today().year - 1
    wet = {"available": True, "baseline_db": {"p25": -11}, "events": [{"start": f"{y}-10-05", "peak_cover": "≥50%"}]}
    store = {wh.cache_key(*p): wet for p in pts}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    old = c.post("/api/field/plan", json={"stops": 5, "teams": 2}, headers=h).json()
    assert old["split"]["method"] == "nearest" and sorted(old["split"]["sizes"]) == [1, 4]
    new = c.post("/api/field/plan", json={"stops": 5, "teams": 2, "split": "balanced"}, headers=h).json()
    assert new["split"]["method"] == "balanced" and sorted(new["split"]["sizes"]) == [2, 3]
    assert sorted(pid for t in new["teams"] for pid in t["order"]) == sorted(s["plot_id"] for s in new["stops"])
    nr = c.post("/api/field/plan", json={"stops": 5, "teams": 2, "split": "nearest", "max_km": 50}, headers=h).json()
    assert nr["split"]["method"] == "nearest" and nr["split"]["over_capacity"] == []      # giữ đúng cách chia đã chọn
    far = c.post("/api/field/plan", json={"stops": 5, "teams": 2, "split": "balanced", "max_km": 5}, headers=h).json()
    lost = far["split"]["out_of_reach"] + far["split"]["over_capacity"]
    assert sum(len(t["order"]) for t in far["teams"]) + len(lost) == 5
    assert c.post("/api/field/plan", json={"split": "random"}, headers=h).status_code == 422
    assert c.post("/api/field/plan", json={"max_km": 0}, headers=h).status_code == 422


def test_ban_do_cong_nghe_ghi_dinic_va_bellman_ford():
    d = json.loads((ROOT / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
    by = {x["item"]: x for x in d["items"]}
    for name in ("Ford-Fulkerson / Dinic (Max Flow)", "Bellman-Ford"):
        assert by[name]["status"] == "used" and "services/flow.py" in by[name]["note"] and "roadmap" not in by[name]
