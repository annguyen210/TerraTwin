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
    assert r["available"] and r["label"] == "Hải Dương cũ (ranh 2020)" and r["source"].startswith("geoBoundaries")   # đã nhập Hải Phòng
    monkeypatch.setattr(flood_reports, "locate", lambda lat, lon: None)
    assert place.reverse(20.97, 106.28) == {"available": False}


def test_nominatim_la_nguon_chinh_ten_tinh_bo_tien_to(monkeypatch):
    """v1.18 — kiểm production: Photon không trả lời từ Render; Nominatim tra theo ranh chứa điểm, tiếng Việt."""
    _no_cache(monkeypatch)
    seen = []

    def fake(url, timeout=0):
        seen.append(url)
        if "nominatim" in url:
            assert "accept-language=vi" in url
            return {"address": {"town": "Xã Tuệ Tĩnh", "city": "Thành phố Hải Phòng", "country_code": "vn"}}
        raise AssertionError("không được gọi Photon khi Nominatim đã trả lời")
    monkeypatch.setattr(place, "_get", fake)
    r = place.reverse(20.9716, 106.2834)
    assert r["label"] == "Xã Tuệ Tĩnh, Hải Phòng" and r["source"] == "OpenStreetMap (Nominatim)" and len(seen) == 1


def test_photon_du_phong_goi_ten_goc_co_dau(monkeypatch):
    _no_cache(monkeypatch)
    urls = []

    def fake(url, timeout=0):
        urls.append(url)
        if "nominatim" in url:
            return None
        return {"features": [{"properties": {"countrycode": "VN", "county": "Xã Ninh Phước", "state": "Khánh Hòa"}}]}
    monkeypatch.setattr(place, "_get", fake)
    assert place.reverse(11.56, 108.93)["label"] == "Xã Ninh Phước, Khánh Hòa"
    assert "lang=default" in urls[-1]                      # không để Accept-Language vi,en đẩy sang tên tiếng Anh


def test_tuyen_tu_choi_ngoai_viet_nam():
    from app.main import app
    with TestClient(app) as c:
        assert c.get("/api/place/at?lat=40&lon=107").status_code == 422
