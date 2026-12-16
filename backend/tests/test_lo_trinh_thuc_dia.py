"""Tối ưu lộ trình đi thực địa (services/route_opt.py, 10/12/2026): mọi bộ giải thăm đủ điểm, branch & bound khớp vét cạn,
cận dưới đúng, Kruskal chia đội, Weiszfeld khớp PSO, chạy lại cùng seed ra cùng kết quả."""
import itertools
import random

import pytest

from app.services import route_opt as ro


def _pts(n, seed=1):
    rng = random.Random(seed)
    return [(10.2 + rng.random() * 0.3, 105.1 + rng.random() * 0.3) for _ in range(n)]


def _brute(D, start=0):
    n = len(D)
    rest = [i for i in range(n) if i != start]
    return min(ro.tour_len(D, [start, *p]) for p in itertools.permutations(rest))


def test_haversine_mot_do_vi_do_khoang_111_km():
    assert 110.5 < ro.haversine((10.0, 105.0), (11.0, 105.0)) < 111.5
    assert ro.haversine((10.0, 105.0), (10.0, 105.0)) == 0


@pytest.mark.parametrize("n", [5, 7, 8])
def test_branch_and_bound_khop_vet_can(n):
    D = ro.dist_matrix(_pts(n, seed=n))
    tour, proven, explored = ro.branch_and_bound(D, 0)
    assert proven and sorted(tour) == list(range(n)) and tour[0] == 0
    assert abs(ro.tour_len(D, tour) - _brute(D)) < 1e-9


def test_moi_bo_giai_tham_du_diem_va_khong_ngan_hon_can_duoi():
    pts = _pts(25, seed=3)
    out = ro.solve_all(pts, start=4, seed=7)
    assert out["tour"][0] == 4 and sorted(out["tour"]) == list(range(25))
    names = {s["solver"] for s in out["solvers"]}
    assert names == {"mst_2approx", "nn_2opt", "annealing", "genetic", "ant_colony"}      # 25 > BNB_MAX: không B&B
    for s in out["solvers"]:
        assert s["length_km"] >= out["lower_bound_km"] - 1e-9
    mst2 = next(s for s in out["solvers"] if s["solver"] == "mst_2approx")["length_km"]
    assert mst2 <= 2 * out["lower_bound_km"] + 1e-6                  # bảo đảm 2-xấp xỉ (MST ≤ tối ưu)
    assert out["length_km"] == min(s["length_km"] for s in out["solvers"])
    assert out["optimal"] is False and out["gap_pct"] is not None


def test_it_diem_co_bnb_va_chung_minh_toi_uu():
    out = ro.solve_all(_pts(8, seed=5), seed=1)
    assert out["optimal"] is True and out["gap_pct"] is None
    assert any(s["solver"] == "branch_and_bound" and s["optimal"] for s in out["solvers"])


def test_cung_seed_cung_ket_qua():
    pts = _pts(20, seed=9)
    a, b = ro.solve_all(pts, seed=42), ro.solve_all(pts, seed=42)
    assert a["tour"] == b["tour"] and [s["length_km"] for s in a["solvers"]] == [s["length_km"] for s in b["solvers"]]


def test_kruskal_la_cay_khung_nho_nhat_va_chia_doi():
    pts = [(10.0, 105.0), (10.001, 105.0), (10.002, 105.0), (10.5, 105.5), (10.501, 105.5)]
    D = ro.dist_matrix(pts)
    k = ro.kruskal(D)
    assert len(k) == 4 and abs(sum(w for *_, w in k) - ro.mst_weight(D, list(range(5)))) < 1e-9   # Kruskal = Prim
    assert ro.split_teams(D, 2) == [[0, 1, 2], [3, 4]]
    assert ro.split_teams(D, 1) == [[0, 1, 2, 3, 4]] and len(ro.split_teams(D, 9)) == 5


def test_diem_tap_ket_weiszfeld_khop_pso():
    pts = _pts(12, seed=11)
    d = ro.depot(pts, seed=3)
    assert d["agree_m"] < 50                                          # hai cách giải gặp nhau trong vòng 50 m
    cen = (sum(p[0] for p in pts) / 12, sum(p[1] for p in pts) / 12)
    assert d["sum_km"] <= sum(ro.haversine(cen, q) for q in pts) + 1e-6   # không tệ hơn trọng tâm
    assert ro.depot([(10.0, 105.0)])["method"] == "single"


def test_hai_thua_lay_diem_giua_khong_bao_lech():
    """Kiểm production 16/12/2026: 2 thửa cách 636 km → trang in "Weiszfeld và PSO lệch nhau 63.034,9 m". Với 2 điểm mọi chỗ trên
    đoạn nối đều tối ưu — lấy điểm giữa, không báo lệch."""
    a, b = (10.70, 105.12), (15.88, 108.33)
    d = ro.depot([a, b])
    assert d["method"] == "pair" and d["agree_m"] == 0.0
    m = (d["lat"], d["lon"])
    # điểm giữa cung tròn lớn: cách đều hai thửa và nằm trên đoạn (tổng = khoảng cách hai thửa) — rà mã PR #108
    assert ro.haversine(m, a) == pytest.approx(ro.haversine(m, b), abs=0.01)
    assert d["sum_km"] == pytest.approx(ro.haversine(a, b), abs=0.01)


def test_qua_nhieu_diem_bi_tu_choi():
    with pytest.raises(ValueError):
        ro.solve_all(_pts(ro.MAX_POINTS + 1))


# ---------------------------------------------------------------- chọn điểm thực địa (services/field_campaign.py)
from app.services import field_campaign as fc


def test_tang_theo_muc_phu_va_mua():
    s = {"months": [9, 10, 11]}
    assert fc.stratum({"start": "2023-10-02", "peak_cover": "≥50%"}, s) == "hi_in"
    assert fc.stratum({"start": "2023-05-02", "peak_cover": "25–50%"}, s) == "lo_out"
    assert fc.stratum({"start": "2023-05-02", "peak_cover": "≥50%"}, None) == "hi_unk"


def test_may_trang_thai_diem_dung():
    assert fc.can_move("planned", "visited") and fc.can_move("visited", "answered")
    assert not fc.can_move("planned", "answered")          # chưa tới nơi thì chưa trả lời
    assert not fc.can_move("answered", "planned") and fc.can_move("skipped", "planned")


def _cands():
    out = []
    for i in range(30):
        out.append({"plot_id": i, "name": f"T{i}", "lat": 10 + i / 100, "lon": 105, "kind": "event", "stratum": "hi_in",
                    "event_start": "2024-10-01"})
    for i in range(30, 40):
        out.append({"plot_id": i, "name": f"T{i}", "lat": 10 + i / 100, "lon": 105, "kind": "control", "stratum": "control"})
    return out


def test_neyman_tien_nghiem_deu_la_phan_bo_ty_le():
    priors = {s: [0, 0] for s in fc.STRATA}
    stops, log = fc.select_stops(_cands(), priors, "estimate", 8, seed=1)
    alloc = {x["stratum"]: x["allocated"] for x in log}
    assert alloc == {"hi_in": 6, "control": 2} and len(stops) == 8         # 30:10 → 6:2


def test_thompson_don_vao_tang_de_sai_va_lap_lai_duoc():
    priors = {s: [0, 0] for s in fc.STRATA}
    priors["control"] = [30, 1]                                               # radar hay bỏ sót ở ca đối chứng
    priors["hi_in"] = [1, 30]                                                 # đợt phủ lớn trong mùa: radar hay đúng
    a, log = fc.select_stops(_cands(), priors, "hunt", 8, seed=5)
    b, _ = fc.select_stops(_cands(), priors, "hunt", 8, seed=5)
    assert [x["plot_id"] for x in a] == [x["plot_id"] for x in b]
    assert sum(1 for x in a if x["questions"][0]["kind"] == "control") >= 7
    assert log[0]["picked"] == "control" and set(log[0]["draws"]) == {"hi_in", "control"}


def test_api_lap_ke_hoach_thuc_dia(monkeypatch):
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
    pts = [(10.30, 105.23), (10.31, 105.24), (10.35, 105.30), (10.36, 105.31), (21.0, 105.8)]
    for i, (la, lo) in enumerate(pts):
        c.post("/api/plots", json={"name": f"Thửa {i}", "location": {"lat": la, "lon": lo}}, headers=h)
    from datetime import date
    y = date.today().year - 1
    wet = {"available": True, "baseline_db": {"p25": -11}, "events": [{"start": f"{y}-10-05", "end": f"{y}-10-17", "peak_cover": "≥50%"},
                                                                     {"start": f"{y}-05-02", "peak_cover": "10–25%"}]}
    dry = {"available": True, "baseline_db": {"p25": -11}, "events": [{"start": "2017-10-01", "peak_cover": "≥50%"}]}
    store = {wh.cache_key(*pts[0]): wet, wh.cache_key(*pts[1]): wet, wh.cache_key(*pts[2]): dry, wh.cache_key(*pts[3]): dry}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    d = c.post("/api/field/plan", json={"mode": "estimate", "stops": 4, "teams": 2, "seed": 3}, headers=h).json()
    assert d["n_candidates"] == 6 and d["skipped"]["unread"] == 1                 # 2 thửa × 2 đợt + 2 đối chứng
    assert {s["key"] for s in d["strata"]} == {"hi_in", "lo_out", "control"}
    assert len(d["stops"]) == 4 and len(d["teams"]) == 2
    assert sorted(pid for t in d["teams"] for pid in t["order"]) == sorted(s["plot_id"] for s in d["stops"])
    for t in d["teams"]:
        assert t["length_km"] >= t["lower_bound_km"] - 1e-9 and t["depot"]["method"] in ("single", "pair", "weiszfeld", "pso")
    q = next(s for s in d["stops"] if s["lat"] == 10.30)["questions"]
    assert [x["event_start"] for x in q] == [f"{y}-05-02", f"{y}-10-05"]           # một thửa, hỏi hết các đợt
    # đã xác nhận đợt thì không hỏi lại
    c.post("/api/water/confirm", json={"lat": 10.30, "lon": 105.23, "event_start": f"{y}-10-05", "answer": "yes"}, headers=h)
    d2 = c.post("/api/field/plan", json={"stops": 4}, headers=h).json()
    assert d2["n_candidates"] == 5 and d2["skipped"]["answered"] == 1
    hi = next(s for s in d2["strata"] if s["key"] == "hi_in")
    assert hi["radar_right"] == 1 and hi["posterior_error_mean"] == round(1 / 3, 3)   # Beta(1, 2): Bayes cập nhật
    assert c.post("/api/field/plan", json={"stops": 0}, headers=h).status_code == 422
    assert c.post("/api/field/plan", json={"base_lat": 10.3}, headers=h).status_code == 422
    assert c.post("/api/field/plan", json={}).status_code == 401
