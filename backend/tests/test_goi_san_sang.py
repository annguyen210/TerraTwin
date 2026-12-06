"""Gói sẵn sàng thiên tai dùng khi mất sóng (services/ready_pack.py, GET /api/ready-pack) — 6/12/2026."""
from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient


def _fake(monkeypatch, hg=True):
    from app.services import high_ground, passport, scan
    mods = [SimpleNamespace(id="landslide", name="Sạt lở", risk_level="warning", headline="Mưa dồn 3 ngày cao", recommendation="Tránh chân dốc", is_real=True, status="ok"),
            SimpleNamespace(id="flood", name="Lũ", risk_level="safe", headline="Yên", recommendation="", is_real=True, status="ok"),
            SimpleNamespace(id="salinity", name="Mặn", risk_level="safe", headline="", recommendation="", is_real=True, status="ok"),
            SimpleNamespace(id="drought", name="Hạn", risk_level="unknown", headline="", recommendation="", is_real=False, status="need_data")]
    monkeypatch.setattr(scan, "scan", lambda loc, **kw: SimpleNamespace(modules=mods))
    monkeypatch.setattr(high_ground, "find", lambda lat, lon, rise=3.0: {"available": True, "found": True, "dist_m": 420, "rise_m": 3.0,
                        "radius_m": 1500, "target": {"lat": 22.36, "lon": 103.6}, "text": "Chỗ cao gần nhất: khoảng 420 m về hướng Bắc",
                        "caveat": "Không biết đường sá"} if hg else {"available": False})
    monkeypatch.setattr(passport, "build", lambda lat, lon: {"available": True, "terrain": {"elevation_m": 912, "slope_deg": 24.5,
                        "lower_than_pct": 30, "meaning": "Sườn dốc"}, "history": {"landslide": {"events": 7}, "flood": {"events": 2}}})


def test_goi_du_cho_cao_nguy_co_dau_hieu_so_khan_cap(monkeypatch):
    _fake(monkeypatch)
    from app.main import app
    r = TestClient(app).get("/api/ready-pack", params={"lat": 22.36, "lon": 103.59}).json()
    # phiếu in dán tường: QR trỏ về trang tải lại gói đúng chỗ này
    assert r["refresh_url"].endswith("/san-sang?lat=22.36000&lon=103.59000") and r["qr"].startswith("data:image/svg+xml")
    assert r["available"] and r["high_ground"]["found"] and r["high_ground"]["dist_m"] == 420 and r["high_ground"]["target"]["lat"] == 22.36
    ids = [h["id"] for h in r["hazards"]]
    assert "landslide" in ids and "flood" in ids
    assert "salinity" not in ids and "drought" not in ids          # không phải hiểm hoạ thời tiết / thiếu dữ liệu → không đưa
    assert r["terrain"]["slope_deg"] == 24.5 and r["history_10y"]["landslide"] == 7
    assert r["forecast_valid_until"] > r["generated_at"]
    assert len(r["signs"]["landslide"]) >= 4 and len(r["signs"]["flash_flood"]) >= 3 and len(r["signs"]["do"]) >= 3
    assert [e["number"] for e in r["emergency"]] == ["112", "114", "115"]
    import json
    assert len(json.dumps(r, ensure_ascii=False).encode()) < 12_000          # nhỏ — 2G vẫn tải được


def test_goi_khi_khong_tim_duoc_cho_cao_va_ngoai_pham_vi(monkeypatch):
    _fake(monkeypatch, hg=False)
    from app.main import app
    from app.services import region
    c = TestClient(app)
    r = c.get("/api/ready-pack", params={"lat": 22.36, "lon": 103.59}).json()
    assert r["available"] and r["high_ground"] is None
    monkeypatch.setattr(region, "classify", lambda lat, lon: {"serviceable": False, "note": "Ngoài biển."})
    assert c.get("/api/ready-pack", params={"lat": 15, "lon": 112}).json() == {"available": False, "message": "Ngoài biển."}
