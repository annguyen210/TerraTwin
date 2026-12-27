"""v1.50.0 — Hồ sơ thiệt hại thiên tai: đợt nước radar + mưa ERA5 + cây trồng trước–sau + báo chí, ký Ed25519, sửa là lộ."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi.testclient import TestClient

from app.services import cache_store, damage_report as dr, flood_reports, mpc, realdata, reqlang, water_history as wh

LAT, LON = 10.31, 105.21
HIST = {"available": True, "first": "2017-01-03", "events": [
    {"start": "2024-09-10", "end": "2024-09-22", "n_scenes": 3, "peak_cover": "most", "flag_pct": 64.0, "flag_date": "2024-09-16"}]}


def _stub(monkeypatch):
    key = wh.cache_key(LAT, LON)
    real = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: HIST if k == key else real(k))
    monkeypatch.setattr(realdata, "_get", lambda url, timeout=25.0: {"daily": {"time": ["2024-09-08", "2024-09-09", "2024-09-10"],
                                                                                "precipitation_sum": [12.0, 148.5, 60.2]}})
    seq = iter([[{"mean": 0.62, "coverage_pct": 90}], [{"mean": 0.31, "coverage_pct": 85}]])
    monkeypatch.setattr(mpc, "index_series", lambda *a, **k: next(seq))
    monkeypatch.setattr(flood_reports, "locate", lambda la, lo: {"district_key": "x", "province": "An Giang"})
    monkeypatch.setattr(flood_reports, "match_event", lambda s, loc: {"level": "district", "n_reports": 1,
                                                                       "reports": [{"title": "Lũ lớn", "source": "VnExpress", "date": "2024-09-12", "url": "u"}]})


def test_ho_so_gom_du_bang_chung(monkeypatch):
    reqlang.set_lang("vi")
    _stub(monkeypatch)
    r = dr.build(LAT, LON, area_ha=2.0, today=date(2026, 12, 27))
    assert r["available"] and r["event"]["start"] == "2024-09-10" and r["event"]["affected_ha"] == 1.28
    assert r["rain"]["total_mm"] == 220.7 and r["rain"]["max_mm"] == 148.5
    assert r["crop"]["drop_pct"] == 50 and "thu hoạch" in r["crop"]["text"]          # nói cả khả năng thu hoạch, không đổ hết cho lũ
    assert r["press"]["n"] == 1 and "TÀI LIỆU KÈM THEO" in r["limits"]


def test_dot_qua_moi_noi_thang_chua_du(monkeypatch):
    reqlang.set_lang("vi")
    _stub(monkeypatch)
    r = dr.build(LAT, LON, today=date(2024, 9, 25))
    assert r["rain"]["available"] is True or "chưa có" in r["rain"]["text"]
    assert r["crop"]["available"] is False and "Cần chờ" in r["crop"]["text"]


def test_chua_doc_radar_thi_khong_lap(monkeypatch):
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    assert dr.build(LAT, LON)["available"] is False


def test_ky_va_sua_la_lo(monkeypatch):
    _stub(monkeypatch)
    from app.main import app
    c = TestClient(app)
    tok = c.post("/api/auth/register", json={"email": f"th-{uuid.uuid4().hex[:8]}@vd.vn", "password": "matkhau-thu-9x", "name": "TH"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    rep = c.post("/api/damage-report", json={"lat": LAT, "lon": LON, "area_ha": 2}, headers=h).json()
    assert rep.get("signature") and rep.get("key_id")
    assert c.post("/api/damage-report/verify", json={"report": rep}).json()["valid"] is True
    rep["event"]["flag_pct"] = 99.0                                 # sửa số → chữ ký hỏng
    assert c.post("/api/damage-report/verify", json={"report": rep}).json()["valid"] is False
    assert c.post("/api/damage-report", json={"lat": LAT, "lon": LON}).status_code in (401, 403)   # phải đăng nhập


def test_liet_ke_dot_moi_nhat_truoc(monkeypatch):
    _stub(monkeypatch)
    from app.main import app
    r = TestClient(app).get(f"/api/damage-report/events?lat={LAT}&lon={LON}").json()
    assert r["read"] and r["events"][0]["start"] == "2024-09-10"
