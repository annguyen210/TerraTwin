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
        from datetime import datetime, timezone
        p.alert_state = json.dumps({"at": datetime.now(timezone.utc).isoformat(),
                                    "modules": {"flood": {"level": "danger", "headline": "Mưa lớn"}}})
        db.commit()
    d = c.get("/api/plots/dashboard", headers=h).json()
    k = d["kpis"]
    assert d["available"] and k["plots"] == 5 and k["at_risk"] == 1 and k["radar_read"] == 4 and k["radar_wet"] == 3
    assert d["levels"]["danger"] == 1 and d["plots"][0]["level"] == "danger" and d["plots"][0]["headline"] == "Mưa lớn"
    assert {"year": 2020, "plots": 3, "share_pct": 75.0} in d["flood_years"] and d["worst_year"]["plots"] == 3
    assert d["clusters"] and d["clusters"][0]["n"] == 3 and d["clusters"][0]["with_water"] == 3      # 3 thửa An Giang gần nhau
    assert "trong năm 2020 có 3/4 thửa có nước radar" in d["headline"]
    others = [p for p in d["plots"] if p["level"] != "danger"]
    assert all(p["level"] == "unknown" for p in others)                  # chưa có lượt rà soát nào → chưa biết
    assert c.get("/api/plots/dashboard").status_code == 401


def test_kiem_ke_he_thong_dem_tu_ung_dung_that():
    from app.main import app
    j = TestClient(app).get("/api/system/inventory").json()
    assert j["api"]["endpoints"] >= 250 and j["api"]["groups"] >= 50              # đếm từ OpenAPI, không sót router con
    assert j["mcp_tools"] == 6 and j["tests_backend"] and j["tests_backend"] > 1000
    assert set(j["records"]) == {"dossiers", "flood_reports"}            # chỉ số trang hiển thị — không số đếm nội bộ
    from app.version import APP_VERSION
    assert j["version"] == APP_VERSION                                    # phiên bản lúc chạy, không phải bản lưu cũ (v1.21)


def test_kiem_ke_khoa_dem_doi_theo_phien_ban(monkeypatch):
    """Kiểm Chrome 14/12/2026: /he-thong ghi 1.19.0 khi máy chủ đã 1.20.0 — bản lưu CSDL sống qua lần triển khai."""
    from app import main
    from app.services import cache_store
    keys = []
    monkeypatch.setattr(cache_store, "swr", lambda key, fn, fresh_s, stale_s: (keys.append(key) or ({"version": "0.0.1"}, "fresh")))
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abcdef1234")
    j = main.system_inventory()
    from app.version import APP_VERSION
    assert keys == [f"system-inventory:v3:{APP_VERSION}:abcdef1"] and j["version"] == APP_VERSION and j["commit"] == "abcdef1"


def test_muc_canh_bao_het_han_48_gio_va_ra_soat_khong_canh_bao_la_an_toan():
    """Rà mã PR #80: lượt rà soát > 48 giờ → chưa biết; lượt rà soát không có cảnh báo → an toàn."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from app.services import portfolio_dashboard as pd
    now = datetime.now(timezone.utc)
    st = lambda at, mods: SimpleNamespace(alert_state=json.dumps({"at": at.isoformat(), "modules": mods}))
    danger = {"flood": {"level": "danger", "headline": "x"}}
    assert pd._level(st(now - timedelta(hours=2), danger), now)[0] == "danger"
    assert pd._level(st(now - timedelta(hours=50), danger), now)[0] == "unknown"
    assert pd._level(st(now - timedelta(hours=2), {}), now)[0] == "safe"
    assert pd._level(SimpleNamespace(alert_state=""), now)[0] == "unknown"
    assert pd._level(st((now - timedelta(hours=1)).replace(tzinfo=None), danger), now)[0] == "danger"   # giờ không múi giờ


def test_bang_lich_vu_lua_ca_danh_muc_chi_doc_bo_nho_dem(monkeypatch):
    """10/12/2026: thửa chưa đọc radar → 'unread' (không chạy radar); ruộng → số đầu vụ theo năm; không phải ruộng → nói lý do."""
    from app.main import app
    from app.services import cache_store
    from app.services import water_history as wh
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    c = TestClient(app)
    h = _login(c)
    for i, (la, lo) in enumerate([(10.30, 105.23), (10.40, 105.30), (21.00, 105.80)]):
        c.post("/api/plots", json={"name": f"Ruộng {i}", "location": {"lat": la, "lon": lo}}, headers=h)
    from app.services import rice_calendar
    cal = {"years": [{"year": 2024, "n_starts": 3, "starts": ["2024-04-04", "2024-07-21", "2024-11-18"], "sparse": True, "partial": False}],
           "typical_per_year": None, "max_per_year": 3, "seasons": [{}, {}, {}]}
    store = {wh.cache_key(10.30, 105.23): {"available": True, "baseline_db": {"p25": -11}},
             wh.cache_key(10.40, 105.30): {"available": True, "baseline_db": {"p25": -11}}}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    monkeypatch.setattr(wh, "_annotate", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không chạy cả _annotate")))
    monkeypatch.setattr(wh, "urban", lambda la, lo: {"built_pct": 70} if la == 10.40 else None)
    monkeypatch.setattr(wh, "canopy", lambda la, lo: None)
    monkeypatch.setattr(wh, "cropland", lambda la, lo: {"crop_pct": 90.0})
    from app.services import landuse
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: {"hist": {}})
    monkeypatch.setattr(rice_calendar, "build", lambda r, crop: None if r.get("urban") else cal)
    d = c.get("/api/plots/rice-calendar", headers=h).json()
    by = {r["name"]: r for r in d["rows"]}
    assert by["Ruộng 0"]["state"] == "rice" and by["Ruộng 0"]["years"]["2024"]["n"] == 3 and by["Ruộng 0"]["years"]["2024"]["sparse"]
    assert by["Ruộng 1"]["state"] == "urban" and by["Ruộng 2"]["state"] == "unread"
    assert d["years"] == ["2024"] and d["counts"] == {"rice": 1, "unread": 1, "other": 1} and "CẬN DƯỚI" in d["note"]
    assert c.get("/api/plots/rice-calendar").status_code == 401


def test_thu_nguoc_chi_so_ca_danh_muc_nam_te_nhat(monkeypatch):
    """10/12/2026: cùng một ngưỡng cho mọi thửa đã đọc radar; gộp theo mùa; năm tệ nhất; chi trả kỳ vọng; không chạy radar."""
    from app.main import app
    from app.services import cache_store, flood_season
    from app.services import water_history as wh
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    for f in ("urban", "canopy", "cropland"):
        monkeypatch.setattr(wh, f, lambda la, lo: None)
    from app.services import landuse
    monkeypatch.setattr(flood_season, "gate_passed", lambda: True)
    monkeypatch.setattr(flood_season, "season_cached", lambda la, lo: {"months": [9, 10, 11]})
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: {"hist": {}})
    c = TestClient(app)
    h = _login(c)
    pts = [(10.30, 105.23), (10.31, 105.24), (10.32, 105.25), (21.0, 105.8)]
    for i, (la, lo) in enumerate(pts):
        c.post("/api/plots", json={"name": f"Thửa {i}", "location": {"lat": la, "lon": lo}}, headers=h)
    ev = lambda d: {"start": d, "end": d, "peak_cover": "≥50%", "n_scenes": 2}
    hist = lambda events: {"available": True, "first": "2017-01-05", "last": "2023-12-20", "events": events,
                           "baseline_db": {"p25": -11}}
    store = {wh.cache_key(10.30, 105.23): hist([ev("2020-10-10"), ev("2018-10-01")]),
             wh.cache_key(10.31, 105.24): hist([ev("2020-10-12")]),
             wh.cache_key(10.32, 105.25): hist([ev("2020-10-15")])}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else (None if k.startswith("water") else real_get(k)))
    d = c.get("/api/plots/index-portfolio?cover=50&sum_insured=10000000", headers=h).json()
    assert d["evaluated"] == 3 and d["unread"] == 1
    w = d["worst"]
    assert w["year"] == 2020 and w["triggered"] == 3 and w["observed"] == 3 and w["payout"] == 30_000_000
    s2018 = next(s for s in d["seasons"] if s["year"] == 2018)
    assert s2018["triggered"] == 1 and s2018["payout"] == 10_000_000
    assert d["expected_payout_per_year"] > 0 and d["total_insured"] == 30_000_000
    none = c.get("/api/plots/index-portfolio?cover=50&months=3", headers=h).json()       # tháng 3: không thửa nào chạm
    assert none["evaluated"] == 3 and none["worst"] is None and all(s["triggered"] == 0 for s in none["seasons"])
    # chi trả kỳ vọng từ tỉ lệ chưa làm tròn: thửa 1 chạm 2 mùa, thửa 2–3 chạm 1 mùa (mỗi thửa 7 mùa 2017–2023)
    assert d["expected_payout_per_year"] == round((2 / 7 + 1 / 7 + 1 / 7) * 10_000_000)
    # mùa lũ chưa lưu + tháng để trống → "no_season" có lý do, không bị bỏ qua lặng lẽ; chọn tháng thì tính được
    monkeypatch.setattr(flood_season, "season_cached", lambda la, lo: None)
    ns = c.get("/api/plots/index-portfolio", headers=h).json()
    assert ns["no_season"] == 3 and ns["evaluated"] == 0
    assert c.get("/api/plots/index-portfolio?months=9,10,11", headers=h).json()["evaluated"] == 3
    # lớp phủ đất chưa lưu: chỉ đọc mới tối đa LANDCOVER_FETCHES thửa mỗi lượt
    from app.services import index_portfolio
    monkeypatch.setattr(index_portfolio, "LANDCOVER_FETCHES", 1)
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: None)
    monkeypatch.setattr(landuse, "fetch_raw", lambda la, lo, r=100: {"hist": {}})
    lc = c.get("/api/plots/index-portfolio?months=9,10,11", headers=h).json()
    assert lc["evaluated"] == 1 and lc["no_landcover"] == 2
    # đọc WorldCover lỗi → "chưa có lớp phủ đất", không đếm như thửa thường (rà mã PR #84)
    monkeypatch.setattr(index_portfolio, "LANDCOVER_FETCHES", 10)
    monkeypatch.setattr(landuse, "fetch_raw", lambda la, lo, r=100: None)
    fl = c.get("/api/plots/index-portfolio?months=9,10,11", headers=h).json()
    assert fl["evaluated"] == 0 and fl["no_landcover"] == 3
    assert c.get("/api/plots/index-portfolio?cover=70", headers=h).status_code == 422
    assert c.get("/api/plots/index-portfolio?months=9,13", headers=h).status_code == 422
    assert c.get("/api/plots/index-portfolio").status_code == 401


def test_lich_nuoc_theo_thang_ca_danh_muc(monkeypatch):
    """10/12/2026: thửa × 12 tháng (năm có nước / năm có ảnh); thửa đô thị ghi rõ, không vẽ thành khô; không đọc radar."""
    from app.main import app
    from app.services import cache_store, landuse, month_board
    from app.services import water_history as wh
    cells, years = month_board.grid([["2020-10-05", -19, -21], ["2020-10-17", -9, -11], ["2021-10-02", -9, -11],
                                     ["2021-03-01", -9, -11]], [{"start": "2020-10-05", "dates": ["2020-10-05"]}])
    assert cells[9] == {"wet": 1, "seen": 2} and cells[2] == {"wet": 0, "seen": 1} and cells[0] == {"wet": 0, "seen": 0}
    assert years == [2020, 2021]
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    monkeypatch.setattr(wh, "urban", lambda la, lo: {"built_pct": 80} if la == 21.0 else None)
    monkeypatch.setattr(wh, "canopy", lambda la, lo: None)
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: {"hist": {}})
    c = TestClient(app)
    h = _login(c)
    for i, (la, lo) in enumerate([(10.30, 105.23), (21.0, 105.8), (11.0, 106.0)]):
        c.post("/api/plots", json={"name": f"Thửa {i}", "location": {"lat": la, "lon": lo}}, headers=h)
    hist = {"available": True, "first": "2020-01-05", "last": "2021-12-20", "baseline_db": {"p25": -11},
            "series": [["2020-10-05", -19, -21], ["2021-10-02", -19.5, -21], ["2021-04-02", -9, -11]],
            "events": [{"start": "2020-10-05", "dates": ["2020-10-05"]}, {"start": "2021-10-02", "dates": ["2021-10-02"]}]}
    store = {wh.cache_key(10.30, 105.23): hist, wh.cache_key(21.0, 105.8): hist}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    d = c.get("/api/plots/month-board", headers=h).json()
    st = {r["name"]: r["state"] for r in d["rows"]}
    assert st == {"Thửa 0": "ok", "Thửa 1": "urban", "Thửa 2": "unread"}
    oct_ = d["months"][9]
    assert oct_["plot_years_wet"] == 2 and oct_["plot_years_seen"] == 2 and oct_["share_pct"] == 100.0
    assert d["months"][3]["share_pct"] == 0.0 and d["months"][0]["share_pct"] is None   # tháng 1 không có ảnh ≠ khô
    assert d["peak_months"][0] == 10 and d["counts"]["urban"] == 1 and d["evaluated"] == 1
    # WorldCover đọc lỗi → thửa không bị vẽ thành khô (rà mã PR #84)
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=100: None)
    monkeypatch.setattr(landuse, "fetch_raw", lambda la, lo, r=100: None)
    d2 = c.get("/api/plots/month-board", headers=h).json()
    assert d2["evaluated"] == 0 and d2["counts"]["no_landcover"] == 2 and all(m["share_pct"] is None for m in d2["months"])
    assert c.get("/api/plots/month-board").status_code == 401


def test_mua_theo_thang_di_kem_mua_lu(monkeypatch):
    """10/12/2026: lớp mùa lũ đưa kèm mưa trung bình 12 tháng đã tính sẵn (không gọi thêm ERA5)."""
    from app.services import flood_season
    from app.services import water_history as wh
    mm = [10, 5, 20, 60, 150, 200, 210, 250, 300, 400, 250, 80]
    monkeypatch.setattr(flood_season, "gate_passed", lambda: True)
    monkeypatch.setattr(flood_season, "season", lambda la, lo: {"months": [9, 10, 11], "core": [10], "monthly_mm": mm})
    monkeypatch.setattr(wh, "_frame_pct", lambda la, lo: {})
    out = wh.seasons(16.5, 107.5, {"events": [{"start": "2020-10-05"}]})
    assert out["flood_season"]["monthly_mm"] == mm


def test_thua_kho_van_co_mua_theo_thang_da_luu(monkeypatch):
    """Rà mã PR #84: thửa chưa có đợt nước vẫn nhận mưa theo tháng đã lưu (chỉ bộ nhớ đệm, không gọi ERA5)."""
    from app.services import flood_reports, flood_season
    from app.services import water_history as wh
    mm = [10.0] * 11 + [99.0]
    monkeypatch.setattr(wh, "_frame_pct", lambda la, lo: {})
    monkeypatch.setattr(flood_season, "season", lambda la, lo: (_ for _ in ()).throw(AssertionError("không gọi ERA5")))
    monkeypatch.setattr(flood_season, "season_cached", lambda la, lo: {"months": [9], "monthly_mm": mm, "window": "2016–2025"})
    monkeypatch.setattr(flood_reports, "annotate", lambda r, la, lo: {})
    r = {"available": True, "events": [], "n_events": 0, "baseline_db": {"p25": -11}, "series": [["2020-05-01", -9, -11]],
         "first": "2020-05-01", "last": "2021-05-01", "n_scenes": 1}
    out = wh._annotate(r, 16.5, 107.5)
    assert out["rain_monthly"] == {"monthly_mm": mm, "window": "2016–2025"} and not out.get("flood_season")
