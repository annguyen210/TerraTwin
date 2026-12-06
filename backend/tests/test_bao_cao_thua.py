"""Báo cáo thẩm định thửa (services/plot_report.py, GET /api/report/plot) — 6/12/2026."""
from __future__ import annotations

from fastapi.testclient import TestClient


def _fake(monkeypatch, water=True):
    from app.services import batch, listing_check, plot_compare
    monkeypatch.setattr(batch, "appraise", lambda row: {**row, "land_group": "crop", "land_label": "Đất trồng trọt 99%",
                                                        "risk_level": "safe", "score": 100, "grade": "A", "drivers": [],
                                                        "history_10y": {"flood": 3, "drought": 13}, "real_data_ratio": 0.8, "error": None})
    monkeypatch.setattr(plot_compare, "one", lambda lat, lon: {"lat": lat, "lon": lon, "water_events": 5, "water_years_pct": 40,
                                                               "elevation_m": 3, "slope_deg": 0.1, "river_km": 0.5, "land": "Đất trồng trọt 99%"})
    w = {"n_scenes": 285, "first": "2017-01-03", "last": "2026-11-28",
         "events": [{"start": "2024-09-12", "end": "2024-09-12", "season": "in"}],
         "annual": {"years_with_water": 4, "years_observed": 10, "p_year": 0.4}} if water else None
    monkeypatch.setattr(listing_check, "_water", lambda lat, lon: w)


def test_bao_cao_du_muc_nguon_va_van_tay(monkeypatch):
    _fake(monkeypatch)
    from app.main import app
    c = TestClient(app)
    r = c.get("/api/report/plot", params={"lat": 20.9716, "lon": 106.2834}).json()
    assert r["available"] and r["appraisal"]["risk_level"] == "safe" and r["appraisal"]["history_10y"]["flood"] == 3
    m = {x["key"]: x for x in r["measurements"]}
    assert m["water_events"]["value"] == 5 and m["elevation_m"]["source"] == "Copernicus DEM" and len(r["measurements"]) == 13
    assert m["coast_km"]["value"] is None                    # mục không lấy được → None, không đoán
    assert r["water"]["scenes"] == 285 and r["water"]["annual"]["years_with_water"] == 4 and r["water"]["events"][0]["season"] == "in"
    assert len(r["fingerprint"]) == 64 and r["url"].endswith("/bao-cao?lat=20.971600&lon=106.283400") and r["qr"].startswith("data:image")
    assert len(r["caveats"]) == 4 and any("KHÔNG phải định giá" in x for x in r["caveats"])
    r2 = c.get("/api/report/plot", params={"lat": 20.9716, "lon": 106.2834}).json()
    assert r2["fingerprint"] == r["fingerprint"]             # cùng nội dung → cùng vân tay (giờ tạo không nằm trong vân tay)


def test_bao_cao_chua_doc_nuoc_va_ngoai_pham_vi(monkeypatch):
    _fake(monkeypatch, water=False)
    from app.main import app
    from app.services import region
    c = TestClient(app)
    r = c.get("/api/report/plot", params={"lat": 20.9716, "lon": 106.2834}).json()
    assert r["available"] and r["water"] is None
    monkeypatch.setattr(region, "classify", lambda lat, lon: {"serviceable": False, "note": "Ngoài biển."})
    r = c.get("/api/report/plot", params={"lat": 15.0, "lon": 112.0}).json()
    assert r == {"available": False, "message": "Ngoài biển."}
    assert c.get("/api/report/plot", params={"lat": 95, "lon": 106}).status_code == 422
