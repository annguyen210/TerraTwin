"""v1.49.0 — Canh đất từ xa: đổi khác của thửa so PHÂN VỊ với đất quanh (AlphaEarth), Sentinel-2 cùng kỳ năm trước."""
from __future__ import annotations

from datetime import date

import numpy as np

from app.services import aef, land_change as lc, reqlang

H = W = 41


def _grids(change_year=None, whole_area=False):
    rng = np.random.default_rng(0)
    base = rng.integers(-90, 90, size=(64, H, W)).astype("<i1")
    other = rng.integers(-90, 90, size=(64, H, W)).astype("<i1")

    def grid(lat0, lon0, lat1, lon1, year):
        g = base.copy()
        if change_year and year >= change_year:
            if whole_area:
                g = other.copy()
            else:
                g[:, 17:24, 17:24] = other[:, 17:24, 17:24]     # chỉ ô thửa ở giữa đổi
        g = g + (rng.integers(-2, 3, size=g.shape)).astype("<i1")   # nhiễu nhỏ mỗi năm
        return g, (0, 0, 0, 0)
    return grid


def test_bat_dung_nam_thua_doi_khac(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(aef, "grid", _grids(2023))
    y = lc.yearly(10.0, 106.0)
    assert y["top"]["year"] == 2023 and y["top"]["unusual"] and y["n_unusual"] == 1


def test_ca_vung_cung_doi_thi_khong_bao(monkeypatch):
    monkeypatch.setattr(aef, "grid", _grids(2023, whole_area=True))
    y = lc.yearly(10.0, 106.0)
    assert y["n_unusual"] == 0                    # cả vùng đổi (khác cảm biến / mùa vụ) → thửa không bị gọi bất thường


def _series(v):
    return [{"mean": v, "coverage_pct": 90}, {"mean": v, "coverage_pct": 80}]


def test_gan_day_xay_dung(monkeypatch):
    from app.services import mpc
    reqlang.set_lang("vi")
    today = date(2026, 12, 26)
    vals = {("NDVI", True): 0.25, ("NDVI", False): 0.55, ("NDBI", True): 0.10, ("NDBI", False): -0.05}
    monkeypatch.setattr(mpc, "index_series", lambda lat, lon, idx, days, buffer_m, end, max_scenes: _series(vals[(idx, end == today)]))
    r = lc.recent(10.0, 106.0, today)
    assert r["label"] == "built" and "xây dựng" in r["text"]


def test_gan_day_thieu_anh(monkeypatch):
    from app.services import mpc
    monkeypatch.setattr(mpc, "index_series", lambda *a, **k: [{"mean": 0.3, "coverage_pct": 10}])
    r = lc.recent(10.0, 106.0, date(2026, 12, 26))
    assert r["label"] is None and "Chưa đủ ảnh" in r["text"]


def test_luot_quet_bao_dat_doi_khac_toi_da_mot_lan_moi_30_ngay(monkeypatch):
    """Thửa bật cảnh báo + đổi khác bất thường → một cảnh báo land_change; lượt quét sau trong 30 ngày không kiểm lại."""
    import uuid
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db import Alert, Plot, SessionLocal
    from app.main import app
    from app.services import radar, scan as scan_svc

    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": f"cd-{uuid.uuid4().hex[:8]}@vd.vn", "password": "matkhau-thu-9x", "name": "Canh"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    p = c.post("/api/plots", json={"name": "Đất quê", "location": {"lat": 10.51, "lon": 105.41}}, headers=h).json()
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    monkeypatch.setattr(scan_svc, "scan", lambda loc, include_heavy=False: SimpleNamespace(
        terrascore=SimpleNamespace(score=None, grade=None), alerts=[]))
    monkeypatch.setattr(radar, "_deliver", lambda *a, **k: None)
    calls = []

    def fake(lat, lon, today=None):
        calls.append((lat, lon))
        return {"alert": True, "headline": "Năm 2025: thửa đổi khác nhiều hơn 96% đất trong vòng 0,6 km",
                "recent": {"text": "Bề mặt xây dựng TĂNG"}, "note": ""}
    monkeypatch.setattr(lc, "assess", fake)
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
        radar.sweep_user(uid, db)
        rows = db.execute(select(Alert).where(Alert.user_id == uid, Alert.module_id == "land_change")).scalars().all()
        assert len(calls) == 1 and len(rows) == 1
        assert rows[0].headline.startswith("Đất quê: Năm 2025") and db.get(Plot, p["id"]).change_checked_at is not None
