"""Nâng cấp 25/11/2026 — chỗ cao gần nhất: Dijkstra trên lưới độ cao, tránh vùng thấp hơn thửa."""
from __future__ import annotations

from app.services import high_ground as h, reqlang

N, C = h.N, h.N // 2


def _flat(v=2.0):
    return [v] * (N * N)


def test_tim_o_cao_gan_nhat():
    e = _flat()
    e[(C - 4) * N + C] = 6.0                 # ô cao cách 4 ô về phía BẮC
    e[(C + 2) * N + C] = 4.0                 # ô gần hơn nhưng chỉ cao hơn 2 m (< 3 m) → không tính
    r = h.route(e, 3.0)
    assert r["path"][-1] == (C - 4, C) and r["dist_m"] == 500 and r["low_steps"] == 0
    assert h._bearing_idx(C - 4, C) == 0      # Bắc


def test_tranh_vung_trung():
    e = _flat(2.0)
    e[C * N + C + 3] = 6.0                   # đích phía ĐÔNG, 3 ô
    for c in range(C + 1, C + 3):            # hai ô trũng ngay trên đường thẳng
        e[C * N + c] = 0.5
    r = h.route(e, 3.0)
    assert r["path"][-1] == (C, C + 3)
    assert r["low_steps"] == 0 and r["dist_m"] > 375   # vòng qua hàng bên cạnh, không lội ô trũng


def test_khong_co_cho_cao_va_thieu_du_lieu():
    assert h.route(_flat(), 3.0) is None
    e = _flat()
    e[C * N + C] = None
    assert h.route(e, 3.0) is None


def test_cau_chu_va_thieu_do_cao(monkeypatch):
    from app.services import cache_store, realdata
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda *a, **k: None)
    reqlang.set_lang("vi")
    e = _flat()
    e[(C + 4) * N + C - 4] = 7.0             # Tây Nam
    monkeypatch.setattr(h, "terrarium_elev", lambda pts: list(e))
    r = h.find(16.5, 107.5)
    assert r["found"] and "Tây Nam" in r["text"] and "sơ tán" in r["caveat"] and len(r["path"]) >= 2
    monkeypatch.setattr(h, "terrarium_elev", lambda pts: [None] * len(pts))
    monkeypatch.setattr(realdata, "elevation_multi", lambda pts: [None] * len(pts))
    assert h.find(16.5, 107.5)["available"] is False
    monkeypatch.setattr(realdata, "elevation_multi", lambda pts: list(e))     # ô địa hình hỏng → Open-Meteo dự phòng
    assert h.find(16.5, 107.5)["found"]


def test_astar_cung_ket_qua_dijkstra_nhung_duyet_it_hon():
    import random
    rnd = random.Random(5)
    for _ in range(30):
        e = [rnd.uniform(0, 6) for _ in range(N * N)]
        e[C * N + C] = 2.0
        a, d = h.route(e, 3.0, astar=True), h.route(e, 3.0, astar=False)
        assert (a is None) == (d is None)
        if a:
            assert a["cost_m"] == d["cost_m"] and a["expanded"] <= d["expanded"]


def test_do_chac_chan_monte_carlo():
    """8/12/2026 — Monte Carlo: sai số độ cao ±2 m mỗi ô, 1.000 lần, hạt giống cố định (lặp lại được)."""
    e = _flat(2.0)
    e[(C - 4) * N + C] = 22.0                # đích cao hơn 20 m → sai số 2 m không đổi được kết luận
    r = h.route(e, 3.0)
    mc = h.confidence(e, r["path"], 3.0)
    assert mc["sims"] == 1000 and mc["sigma_m"] == 2.0 and mc["p_target"] == 1.0 and mc["p_any"] == 1.0
    assert mc == h.confidence(e, r["path"], 3.0)                       # cùng hạt giống → cùng số
    # vùng PHẲNG: 3 ô dọc đường bằng đúng độ cao nhà → sai số độc lập làm "không qua chỗ trũng" không còn chắc
    assert 0.0 < mc["p_dry_path"] < 0.5
    # đích chỉ cao hơn vừa đủ 3,2 m (ngưỡng 3 m) → chỉ chắc khoảng một nửa số lần
    e2 = _flat(2.0)
    e2[(C - 1) * N + C] = 5.2
    m2 = h.confidence(e2, h.route(e2, 3.0)["path"], 3.0)
    assert 0.4 < m2["p_target"] < 0.65
    # dốc đều đi lên (mỗi bước cao hơn 4 m), đích cao hơn hẳn ngưỡng → cả hai tiêu chí gần như chắc chắn
    e3 = _flat(2.0)
    for k, v in ((1, 6.0), (2, 10.0), (3, 14.0), (4, 42.0)):
        e3[(C - k) * N + C] = v
    m3 = h.confidence(e3, h.route(e3, 15.0)["path"], 15.0)
    assert m3["p_dry_path"] > 0.9 and m3["p_target"] > 0.99
    # đích CHỈ vừa vượt ngưỡng 1 m (16 m so với ngưỡng 15 m) → không chắc, và con số nói đúng như vậy
    e3[(C - 4) * N + C] = 18.0
    assert 0.55 < h.confidence(e3, h.route(e3, 15.0)["path"], 15.0)["p_target"] < 0.75


def test_cau_chu_co_do_chac_chan():
    reqlang.set_lang("vi")
    o = {"available": True, "found": True, "rise_m": 3.0, "radius_m": 1500, "plot_elev": 2.0, "target_elev": 22.0, "dist_m": 500,
         "low_steps": 0, "dir_idx": 0, "mc": {"sims": 1000, "sigma_m": 2.0, "p_target": 1.0, "p_dry_path": 0.74, "p_any": 1.0}}
    c = h._texts(o)["caveat"]
    assert "1.000 lần mô phỏng sai số độ cao ±2 m" in c and "trong 100% số lần" in c and "trong 74% số lần" in c
    assert "đường đi" not in h._texts({**o, "low_steps": 2})["caveat"]          # đã đi qua chỗ trũng thì không nói "không qua"
    assert "mô phỏng" not in h._texts({k: v for k, v in o.items() if k != "mc"})["caveat"]   # kết quả cũ (chưa có mc) vẫn đúng

    low = h._texts({**o, "mc": {**o["mc"], "p_target": 0.5}})["caveat"]
    assert "Mức chắc chắn THẤP" in low and "hỏi trưởng thôn" in low and "THẤP" not in c
