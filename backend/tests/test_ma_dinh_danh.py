"""Mã định danh địa điểm 12 chữ số (Nghị định 326/2026/NĐ-CP) — chuẩn hoá, thửa đã lưu, OGC API."""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient


def test_chuan_hoa_chi_nhan_dung_12_chu_so():
    from app.services import location_code as lc
    assert lc.normalize(None) == "" and lc.normalize("  ") == ""
    assert lc.normalize("0123.4567-8901") == "012345678901"
    for bad in ("12345678901", "1234567890123", "w3gvk1td0n8y", "01234567890a"):    # 11, 13 số; GeoHash; có chữ
        with pytest.raises(ValueError):
            lc.normalize(bad)
    assert "chưa đối chiếu" in lc.note()


def _login(c: TestClient) -> dict:
    email = f"md-{uuid.uuid4().hex[:8]}@vd.vn"
    r = c.post("/api/auth/register", json={"email": email, "password": "matkhau-thu-9x", "name": "Thử mã"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_luu_sua_xoa_ma_tren_thua_va_ogc():
    from app.main import app
    c = TestClient(app)
    h = _login(c)
    body = {"name": "Ruộng thử", "location": {"lat": 10.2951, "lon": 105.2301}, "location_code": "0123 4567 8901"}
    p = c.post("/api/plots", json=body, headers=h)
    assert p.status_code == 201 and p.json()["location_code"] == "012345678901"
    pid = p.json()["id"]
    assert c.post("/api/plots", json={**body, "location_code": "12"}, headers=h).status_code == 422
    # lưu lại cùng toạ độ không gửi mã → giữ nguyên mã cũ
    again = c.post("/api/plots", json={"name": "Ruộng thử 2", "location": body["location"]}, headers=h).json()
    assert again["id"] == pid and again["location_code"] == "012345678901"
    r = c.patch(f"/api/plots/{pid}/location-code", json={"location_code": "999988887777"}, headers=h)
    assert r.status_code == 200 and r.json()["location_code"] == "999988887777"
    assert c.patch(f"/api/plots/{pid}/location-code", json={"location_code": "abc"}, headers=h).status_code == 422
    feats = c.get("/api/ogc/collections/plots/items", headers=h).json()["features"]
    assert [f["properties"]["location_code"] for f in feats if f["id"] == str(pid)] == ["999988887777"]
    assert c.patch(f"/api/plots/{pid}/location-code", json={"location_code": ""}, headers=h).json()["location_code"] == ""
    other = _login(c)
    assert c.patch(f"/api/plots/{pid}/location-code", json={"location_code": "111122223333"}, headers=other).status_code == 404
