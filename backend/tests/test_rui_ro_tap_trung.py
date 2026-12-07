"""Rủi ro tập trung theo vị trí — DBSCAN + Union-Find (services/concentration.py) — 7/12/2026."""
from __future__ import annotations

from app.services import batch, concentration as cc


def test_haversine_va_union_find():
    hn, hcm = (21.0278, 105.8342), (10.8231, 106.6297)
    assert 1130 < cc.haversine_km(hn, hcm) < 1145                       # Hà Nội – TP HCM ≈ 1.137 km đường chim bay
    assert cc.haversine_km(hn, hn) == 0
    uf = cc.UnionFind(6)
    uf.union(0, 1); uf.union(1, 2); uf.union(4, 5)
    assert uf.find(2) == uf.find(0) and uf.find(3) == 3 and uf.find(5) == uf.find(4) and uf.find(0) != uf.find(4)


def test_dbscan_loi_bien_le():
    # cụm A: 4 thửa trong ~1 km; thửa thứ 5 cách cụm 2,2–2,9 km (vẫn trong bán kính 3 km) → cùng cụm A
    a = [(20.9716, 106.2834), (20.9750, 106.2850), (20.9690, 106.2800), (20.9730, 106.2870)]
    near = (20.9950, 106.2834)
    far = [(16.5751, 107.4952), (10.40, 105.60)]                           # hai thửa lẻ cách xa
    labels = cc.dbscan(a + [near] + far)
    assert labels[:4] == [0, 0, 0, 0] and labels[4] == 0 and labels[5:] == [-1, -1]
    assert cc.dbscan(a + [near] + far, min_pts=6) == [-1] * 7            # không thửa nào đủ 6 hàng xóm
    # ĐIỂM BIÊN thật: (21.0000, 106.2850) chỉ có 1 thửa trong 3 km (2,78 km) → không phải lõi, nhưng nằm trong bán kính của
    # một lõi → theo cụm của lõi đó; dời thêm 0,4 km ra ngoài bán kính mọi lõi → thành thửa lẻ.
    edge = (21.0000, 106.2850)
    assert sum(cc.haversine_km(edge, x) <= cc.EPS_KM for x in a) == 1
    assert cc.dbscan(a + [edge]) == [0, 0, 0, 0, 0]
    assert cc.dbscan(a + [(21.0040, 106.2850)])[-1] == -1


def row(ref, lat, lon, risk="safe", flood=0, **kw):
    return {"ref": ref, "lat": lat, "lon": lon, "risk_level": risk, "history_10y": {"flood": flood}, "error": None, **kw}


def test_canh_bao_tap_trung_khi_cum_co_rui_ro():
    rows = [row("KV-1", 20.9716, 106.2834, "danger", 3, area_ha=0.5), row("KV-2", 20.9750, 106.2850, "warning", 2, area_ha=0.3),
            row("KV-3", 20.9690, 106.2800, "safe", 1), row("KV-4", 16.5751, 107.4952), row("KV-5", 10.40, 105.60),
            row("KV-6", 12.70, 108.10), row("KV-7", 21.30, 105.40), row("KV-8", 11.90, 108.40), row("KV-9", 9.20, 105.10),
            row("KV-10", 22.36, 103.59)]
    out = cc.analyze(rows)
    assert out["available"] and out["flagged"] and out["n_isolated"] == 7
    c = out["clusters"][0]
    assert c["n"] == 3 and c["share_pct"] == 30.0 and c["at_risk"] == 2 and c["flood_history"] == 3 and c["area_ha"] == 0.8
    assert set(c["refs"]) == {"KV-1", "KV-2", "KV-3"} and 0 < c["radius_km"] < 1
    assert "Rủi ro tập trung: 3 thửa (30% danh mục)" in out["headline"]
    # danh mục trải rộng → không cụm
    spread = cc.analyze([row("A", 21.0, 105.8), row("B", 16.5, 107.5), row("C", 10.8, 106.6)])
    assert spread["available"] and not spread["clusters"] and not spread["flagged"]
    # quá ít thửa, thửa lỗi không tính
    assert cc.analyze([row("A", 21.0, 105.8), {**row("B", 21.0, 105.8), "error": "x"}])["available"] is False


def test_tong_hop_danh_muc_co_muc_tap_trung():
    rows = [row(f"T{i}", 20.97 + i * 0.002, 106.28, "warning", 1) for i in range(4)]
    s = batch.summarize(rows)
    assert s["concentration"]["flagged"] and s["concentration"]["clusters"][0]["n"] == 4
