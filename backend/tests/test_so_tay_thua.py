"""Sổ tay thửa (23/12/2026): bật/tắt gửi cảnh báo THEO TỪNG THỬA.

Thửa tắt: vẫn được rà soát, cảnh báo vẫn LƯU (hiện trong app) — chỉ không gửi ra kênh ngoài. Thửa bật: gửi như cũ.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient


def _login(c: TestClient) -> dict:
    email = f"st-{uuid.uuid4().hex[:8]}@vd.vn"
    r = c.post("/api/auth/register", json={"email": email, "password": "matkhau-thu-9x", "name": "Sổ tay"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_bat_tat_canh_bao_tung_thua_qua_api():
    from app.main import app
    c = TestClient(app)
    h = _login(c)
    p = c.post("/api/plots", json={"name": "Ruộng A", "location": {"lat": 10.31, "lon": 105.21}}, headers=h).json()
    assert p["alerts_on"] is True                                 # mặc định bật — giữ hành vi cũ
    r = c.patch(f"/api/plots/{p['id']}/alerts", json={"on": False}, headers=h)
    assert r.status_code == 200 and r.json()["alerts_on"] is False
    assert [x["alerts_on"] for x in c.get("/api/plots", headers=h).json() if x["id"] == p["id"]] == [False]
    dash = c.get("/api/plots/dashboard", headers=h).json()
    assert [x["alerts_on"] for x in dash["plots"] if x["id"] == p["id"]] == [False]
    assert c.patch(f"/api/plots/{p['id']}/alerts", json={"on": True}, headers=h).json()["alerts_on"] is True
    # thửa của người khác: 404 (không phân biệt "không có" với "của người khác")
    assert c.patch(f"/api/plots/{p['id']}/alerts", json={"on": False}, headers=_login(c)).status_code == 404


def test_ra_soat_khong_gui_thua_da_tat_nhung_van_luu_canh_bao(monkeypatch):
    from app.db import Alert, Plot, SessionLocal, User
    from app.main import app
    from app.services import radar, scan as scan_svc
    from sqlalchemy import select

    c = TestClient(app)
    h = _login(c)
    on = c.post("/api/plots", json={"name": "Bật", "location": {"lat": 10.41, "lon": 105.31}}, headers=h).json()
    off = c.post("/api/plots", json={"name": "Tắt", "location": {"lat": 10.42, "lon": 105.32}}, headers=h).json()
    c.patch(f"/api/plots/{off['id']}/alerts", json={"on": False}, headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]

    alert = SimpleNamespace(id="flood", risk_level="danger", headline="mưa lớn 3 ngày tới", recommendation="kê cao đồ đạc")
    monkeypatch.setattr(scan_svc, "scan", lambda loc, include_heavy=False: SimpleNamespace(
        terrascore=SimpleNamespace(score=None, grade=None), alerts=[alert]))
    sent: list[int] = []
    monkeypatch.setattr(radar, "_deliver", lambda db, user_id, channels, alerts, acc: sent.extend(a.plot_id for a in alerts))
    monkeypatch.setattr(radar, "_forecast_source", lambda la, lo: None)

    with SessionLocal() as db:
        radar.sweep_user(uid, db)
        stored = db.execute(select(Alert.plot_id).where(Alert.user_id == uid)).scalars().all()
        assert db.get(User, uid) is not None and db.get(Plot, off["id"]).alerts_on == 0
    assert sorted(stored) == sorted([on["id"], off["id"]])        # cả hai thửa đều có cảnh báo lưu trong app
    assert sent == [on["id"]]                                     # chỉ thửa bật được gửi ra ngoài


def test_bat_lai_giua_luc_nguy_hiem_thi_gui_ngay(monkeypatch):
    """Rà mã PR #119: cảnh báo lưu lúc thửa còn TẮT không được chặn chống trùng khi thửa BẬT lại — gửi ngay ở lượt sau."""
    from app.db import SessionLocal
    from app.main import app
    from app.services import radar, scan as scan_svc

    c = TestClient(app)
    h = _login(c)
    p = c.post("/api/plots", json={"name": "Lúc tắt", "location": {"lat": 10.51, "lon": 105.41}}, headers=h).json()
    c.patch(f"/api/plots/{p['id']}/alerts", json={"on": False}, headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    alert = SimpleNamespace(id="flood", risk_level="danger", headline="mưa lớn 3 ngày tới", recommendation="kê cao đồ đạc")
    monkeypatch.setattr(scan_svc, "scan", lambda loc, include_heavy=False: SimpleNamespace(
        terrascore=SimpleNamespace(score=None, grade=None), alerts=[alert]))
    sent: list[int] = []
    monkeypatch.setattr(radar, "_deliver", lambda db, user_id, channels, alerts, acc: sent.extend(a.plot_id for a in alerts))
    monkeypatch.setattr(radar, "_forecast_source", lambda la, lo: None)
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
    assert sent == []                                             # đang tắt: không gửi
    c.patch(f"/api/plots/{p['id']}/alerts", json={"on": True}, headers=h)
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
    assert sent == [p["id"]]                                      # bật lại: gửi ngay, không chờ hết cửa sổ chống trùng
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
    assert sent == [p["id"]]                                      # lượt sau cùng mức: chống trùng như cũ


def test_duong_neo_khong_dem_luot_xem():
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/dossier/khongcoma0000/anchor").status_code == 404
