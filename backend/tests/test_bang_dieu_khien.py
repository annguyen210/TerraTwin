"""Bảng điều khiển danh mục (/api/plots/dashboard) + kiểm kê hệ thống (/api/system/inventory) — 9/12/2026."""
from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient


def _login(c: TestClient) -> dict:
    r = c.post("/api/auth/register", json={"email": f"bd-{uuid.uuid4().hex[:8]}@vd.vn", "password": "matkhau-thu-9x", "name": "BĐK"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_bang_dieu_khien_tu_du_lieu_da_co_khong_quet_lai(monkeypatch):
    from app.db import Plot, SessionLocal
    from app.main import app
    from app.services import scan as scan_svc
    from app.services import water_history as wh
    monkeypatch.setattr(scan_svc, "scan", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được quét lại")))
    wet = {"cached": True, "available": True, "n_events": 2, "n_in": 2, "last_event": "2024-09-12",
           "events": [{"start": "2020-10-10"}, {"start": "2024-09-12"}], "annual": {"p_year": 0.3}}
    dry = {"cached": True, "available": True, "n_events": 0, "events": []}
    monkeypatch.setattr(wh, "summary", lambda la, lo: wet if la < 11 else (dry if la < 12 else {"cached": False}))
    c = TestClient(app)
    h = _login(c)
    assert c.get("/api/plots/dashboard", headers=h).json()["available"] is False
    pts = [(10.30, 105.23), (10.31, 105.24), (10.32, 105.23), (11.5, 107.8), (21.0, 105.8)]
    for i, (la, lo) in enumerate(pts):
        c.post("/api/plots", json={"name": f"Thửa {i}", "location": {"lat": la, "lon": lo, "area_ha": 1.0}, "score": 60 + i,
                                    "grade": "B"}, headers=h)
    me = c.get("/api/auth/me", headers=h).json()
    with SessionLocal() as db:                                     # lượt rà soát nền ghi trạng thái cảnh báo
        p = db.query(Plot).filter(Plot.user_id == me["id"], Plot.lat == 10.30).one()
        p.alert_state = json.dumps({"at": "2026-12-09", "modules": {"flood": {"level": "danger", "headline": "Mưa lớn"}}})
        db.commit()
    d = c.get("/api/plots/dashboard", headers=h).json()
    k = d["kpis"]
    assert d["available"] and k["plots"] == 5 and k["at_risk"] == 1 and k["radar_read"] == 4 and k["radar_wet"] == 3
    assert d["levels"]["danger"] == 1 and d["plots"][0]["level"] == "danger" and d["plots"][0]["headline"] == "Mưa lớn"
    assert {"year": 2020, "plots": 3, "share_pct": 75.0} in d["flood_years"] and d["worst_year"]["plots"] == 3
    assert d["clusters"] and d["clusters"][0]["n"] == 3 and d["clusters"][0]["with_water"] == 3      # 3 thửa An Giang gần nhau
    assert "3/4 thửa cùng có nước radar" in d["headline"]
    assert c.get("/api/plots/dashboard").status_code == 401


def test_kiem_ke_he_thong_dem_tu_ung_dung_that():
    from app.main import app
    j = TestClient(app).get("/api/system/inventory").json()
    assert j["api"]["endpoints"] >= 250 and j["api"]["groups"] >= 50              # đếm từ OpenAPI, không sót router con
    assert j["mcp_tools"] == 6 and j["tests_backend"] and j["tests_backend"] > 1000
    assert set(j["records"]) >= {"dossiers", "plots", "lots", "flood_reports"} and "users" not in j["records"]
