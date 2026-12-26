"""Điểm chặn 5 (26/12/2026): trong lúc đợi radar, /api/water/quick trả ngay radar mù + ngữ cảnh có nguồn; không phải kết luận."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services import listing_check, water_history


def test_xem_nhanh_tra_ngu_canh_va_radar_mu(monkeypatch):
    monkeypatch.setattr(water_history, "urban", lambda lat, lon: {"note": "Khu đô thị 97,9%."})
    monkeypatch.setattr(listing_check, "urban_context_src", lambda lat, lon: ("Nhóm 12% dễ ngập.", " · độ cao (mô hình)"))
    r = TestClient(app).get("/api/water/quick?lat=10.04&lon=106.59").json()
    assert r["blind"] == {"kind": "urban", "note": "Khu đô thị 97,9%."}
    assert r["context"] == "Nhóm 12% dễ ngập." and r["sources"] == "độ cao (mô hình)"
    assert "chưa phải kết luận" in r["note"]


def test_nguon_hong_van_tra_rong(monkeypatch):
    def _hong(*a, **k):
        raise RuntimeError("mất mạng")
    monkeypatch.setattr(water_history, "urban", _hong)
    monkeypatch.setattr(listing_check, "urban_context_src", _hong)
    r = TestClient(app).get("/api/water/quick?lat=10.04&lon=106.59").json()
    assert r["blind"] is None and r["context"] == ""


def test_ngoai_viet_nam_bi_tu_choi():
    assert TestClient(app).get("/api/water/quick?lat=40&lon=100").status_code == 422
