"""v1.17 — tên nơi theo toạ độ cho đầu sổ tay thửa (GET /api/place/at). Kiểm Chrome 14/12/2026: trang thửa chỉ có toạ độ."""
from fastapi.testclient import TestClient

from app.services import cache_store, place


def _no_cache(monkeypatch):
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda k, v, ttl_seconds: None)


def test_photon_tra_xa_va_tinh_sau_sap_nhap(monkeypatch):
    _no_cache(monkeypatch)
    monkeypatch.setattr(place, "_get", lambda url, timeout=0: {"features": [{"properties": {
        "countrycode": "VN", "name": "Cầu Trường Sanh", "county": "Xã Ninh Phước", "state": "Khánh Hòa"}}]})
    r = place.reverse(11.56, 108.93)
    assert r == {"available": True, "commune": "Xã Ninh Phước", "province": "Khánh Hòa", "label": "Xã Ninh Phước, Khánh Hòa",
                 "source": "OpenStreetMap (Photon)"}


def test_xa_trung_ten_tinh_thi_chi_ghi_tinh(monkeypatch):
    _no_cache(monkeypatch)
    monkeypatch.setattr(place, "_get", lambda url, timeout=0: {"features": [{"properties": {
        "countrycode": "VN", "district": "Hải Phòng", "city": "Hải Phòng"}}]})
    assert place.reverse(20.85, 106.68)["label"] == "Hải Phòng"


def test_photon_hong_thi_lui_ve_ranh_huyen_2020(monkeypatch):
    _no_cache(monkeypatch)
    from app.services import flood_reports
    monkeypatch.setattr(place, "_get", lambda url, timeout=0: None)
    monkeypatch.setattr(flood_reports, "locate", lambda lat, lon: {"district_key": "cam giang", "province": "Hải Dương",
                                                                    "province_key": "hai duong"})
    r = place.reverse(20.97, 106.28)
    assert r["available"] and r["label"] == "Hải Dương (ranh 2020)" and r["source"].startswith("geoBoundaries")
    monkeypatch.setattr(flood_reports, "locate", lambda lat, lon: None)
    assert place.reverse(20.97, 106.28) == {"available": False}


def test_tuyen_tu_choi_ngoai_viet_nam():
    from app.main import app
    with TestClient(app) as c:
        assert c.get("/api/place/at?lat=40&lon=107").status_code == 422
