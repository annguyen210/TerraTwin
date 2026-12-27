"""v1.48.0 — Đi xem đất: thuật toán mặt trời NOAA khớp giờ mọc/lặn công bố; tiện ích OSM gộp một truy vấn; nước chỉ từ bộ đệm."""
from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.services import reqlang, site_visit as sv


def _min(hm: str) -> int:
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def test_mat_troi_ha_noi_khop_gio_cong_bo():
    # timeanddate.com, Hà Nội: 21/6/2026 mọc 05:13 lặn 18:41; 21/12/2026 mọc 06:29 lặn 17:19 (giờ VN)
    j, d = sv._rise_set(21.03, 105.85, date(2026, 6, 21)), sv._rise_set(21.03, 105.85, date(2026, 12, 21))
    assert abs(_min(j["rise"]) - _min("05:13")) <= 3 and abs(_min(j["set"]) - _min("18:41")) <= 3
    assert abs(_min(d["rise"]) - _min("06:29")) <= 3 and abs(_min(d["set"]) - _min("17:19")) <= 3
    assert 60 <= j["rise_az"] <= 68 and 112 <= d["rise_az"] <= 118        # mùa hè mọc Đông Bắc, mùa đông Đông Nam
    assert 225 <= d["pm_az"] <= 235 and j["noon_alt"] >= 85


def test_cau_nang_chieu():
    reqlang.set_lang("vi")
    s = sv.sun(10.78, 106.70, date(2026, 12, 26))
    assert "Nắng gắt buổi chiều" in s["afternoon"] and "Tây" in s["afternoon"]


def test_tien_ich_gop_mot_truy_van(monkeypatch):
    from app.services import osm
    calls = []

    def fake(q):
        calls.append(q)
        return {"elements": [
            {"type": "node", "lat": 10.781, "lon": 106.70, "tags": {"amenity": "school", "name": "Trường A"}},
            {"type": "node", "lat": 10.79, "lon": 106.70, "tags": {"amenity": "school", "name": "Trường xa"}},
            {"type": "way", "geometry": [{"lat": 10.782, "lon": 106.701}, {"lat": 10.783, "lon": 106.702}], "tags": {"highway": "primary", "name": "QL1"}},
            {"type": "node", "lat": 10.80, "lon": 106.725, "tags": {"amenity": "clinic", "name": "Ngoài 3 km"}},
            {"type": "node", "lat": 10.785, "lon": 106.70, "tags": {"shop": "supermarket"}}]}
    monkeypatch.setattr(osm, "_query", fake)
    reqlang.set_lang("vi")
    a = sv.amenities(10.78, 106.70)
    by = {i["kind"]: i for i in a["items"]}
    assert len(calls) == 1
    assert by["school"]["name"] == "Trường A" and by["road"]["name"] == "QL1" and by["market"]["km"] is not None
    assert by["health"]["km"] is None and "không thấy" in by["health"]["name"]


def test_api_tung_phan_hong_khong_sap(monkeypatch):
    def hong(*a, **k):
        raise RuntimeError("mất mạng")
    monkeypatch.setattr(sv, "amenities", hong)
    monkeypatch.setattr(sv, "water", hong)
    r = TestClient(app).get("/api/site-brief?lat=10.78&lon=106.70").json()
    assert r["amenities"] is None and r["water"] is None and r["sun"]["today"]["rise"]
    assert TestClient(app).get("/api/site-brief?lat=40&lon=100").status_code == 422



def test_duong_dai_do_toi_diem_gan_nhat_khong_phai_tam(monkeypatch):
    """Rà mã PR #143: con đường dài 4 km chạy cách thửa ~110 m — tâm đường ở xa, nhưng khoảng cách phải ~0,1 km."""
    from app.services import osm
    road = [{"lat": 10.781, "lon": 106.68 + i * 0.004} for i in range(11)]          # đường đông–tây, cách điểm 0,001° ≈ 110 m
    monkeypatch.setattr(osm, "_query", lambda q: {"elements": [{"type": "way", "geometry": road, "tags": {"highway": "trunk", "name": "QL"}}]})
    a = sv.amenities(10.78, 106.70)
    road_km = {i["kind"]: i for i in a["items"]}["road"]["km"]
    assert 0.09 <= road_km <= 0.13


def test_gio_lam_tron_mang_sang_gio_sau():
    r = sv._rise_set(21.03, 105.85, date(2026, 6, 21))
    assert all(len(r[k]) == 5 and r[k][2] == ":" and int(r[k][3:]) < 60 for k in ("rise", "set", "noon"))
