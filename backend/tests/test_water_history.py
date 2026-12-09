"""Lịch sử nước radar: quy tắc cảnh có nước, nền của chính thửa, ghép đợt, chọn quỹ đạo, cổng chặn bật."""
from __future__ import annotations

import json


def _rows(seq):
    """seq: [(ngày, p50, p25, p10)] — p75 không dùng."""
    return [{"date": d, "p10": p10, "p25": p25, "p50": p50, "p75": p50 + 2, "mean": p50} for d, p50, p25, p10 in seq]


def test_canh_co_nuoc_phai_vuot_nguong_tuyet_doi_va_tut_so_voi_nen():
    from app.services import water_history as wh
    base = {"p10": -11.0, "p25": -10.0, "p50": -8.0, "p75": -6.0}
    assert wh.flag({"p10": -21, "p25": -20, "p50": -18.5}, base) == "≥50%"
    assert wh.flag({"p10": -21, "p25": -19, "p50": -16}, base) == "25–50%"
    assert wh.flag({"p10": -19, "p25": -14, "p50": -9}, base) == "10–25%"
    assert wh.flag({"p10": -13, "p25": -11, "p50": -9}, base) is None
    # mặt nước THƯỜNG TRỰC (hồ): nền đã tối → không phải "đợt lũ" mỗi lần chụp
    lake = {"p10": -24.0, "p25": -23.0, "p50": -22.0, "p75": -20.0}
    assert wh.flag({"p10": -24, "p25": -23, "p50": -22.5}, lake) is None


def test_ghep_dot_va_muc_phu_cao_nhat():
    from app.services import water_history as wh
    rows = _rows([("2020-09-28", -8, -10, -11), ("2020-10-10", -16.7, -18.5, -20), ("2020-10-13", -18.3, -19.8, -21),
                  ("2020-10-25", -9, -12, -13), ("2020-11-15", -14.4, -16.9, -19), ("2021-03-01", -8, -10, -11)])
    base = {"p10": -11.0, "p25": -10.0, "p50": -8.0, "p75": -6.0}
    ev = wh.events(rows, base)
    assert len(ev) == 2
    assert ev[0]["start"] == "2020-10-10" and ev[0]["end"] == "2020-10-13" and ev[0]["peak_cover"] == "≥50%"
    assert ev[0]["n_scenes"] == 2 and ev[0]["min_p50_db"] == -18.3
    assert ev[1]["start"] == "2020-11-15" and ev[1]["peak_cover"] == "10–25%"   # cách >24 ngày → đợt riêng
    # Mục 6 báo cáo 12/10/2026: in ĐÚNG đại lượng đã quyết định, không phải trung vị (−14,4 dB "mà gọi là nước?")
    assert (ev[0]["flag_pct"], ev[0]["min_flag_db"], ev[0]["flag_date"]) == (50, -18.3, "2020-10-13")
    assert (ev[1]["flag_pct"], ev[1]["min_flag_db"]) == (10, -19) and ev[1]["min_p50_db"] == -14.4


def test_khoa_cache_lich_su_nuoc_mot_cho_va_co_phien_ban():
    from app.services import water_history as wh
    assert wh.cache_key(16.57512, 107.49518) == wh.cache_key(16.5751, 107.4952)
    assert wh.cache_key(16.5751, 107.4952).startswith("water:")


def test_nen_la_trung_vi_theo_thoi_gian():
    from app.services import water_history as wh
    rows = _rows([("2020-01-01", -8, -10, -11), ("2020-02-01", -9, -11, -12), ("2020-10-10", -19, -21, -22)])
    assert wh.baseline(rows)["p50"] == -9.0


def test_chon_mot_quy_dao_va_mot_canh_moi_ngay():
    from app.services import water_history as wh
    def it(d, orbit, rel, i):
        return {"id": f"x{i}", "properties": {"datetime": d + "T10:00:00Z", "sat:orbit_state": orbit, "sat:relative_orbit": rel}}
    items = [it("2020-10-10", "descending", 18, 1), it("2020-10-10", "descending", 18, 2), it("2020-10-22", "descending", 18, 3),
             it("2020-10-13", "ascending", 55, 4)]
    orbit, rel, sel = wh.pick_track(items)
    assert (orbit, rel) == ("descending", 18) and [f["properties"]["datetime"][:10] for f in sel] == ["2020-10-10", "2020-10-22"]


def test_cong_chua_dat_thi_api_tu_choi_bat(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import routes_water
    from app.main import app
    g = tmp_path / "gate.json"
    g.write_text(json.dumps({"passed": False, "run_at": "2026-10-09", "cases": []}), encoding="utf-8")
    monkeypatch.setattr(routes_water, "GATE", str(g))
    with TestClient(app) as c:
        assert c.get("/api/water/status").json()["enabled"] is False
        r = c.post("/api/water/history", json={"lat": 16.575, "lon": 107.495})
    assert r.status_code == 409


def test_ho_so_chi_dua_lich_su_nuoc_da_doc_va_khi_cong_dat(monkeypatch):
    from app import routes_water
    from app.services import cache_store, dossier
    fake = {"available": True, "n_scenes": 300, "first": "2017-01-11", "last": "2026-09-28",
            "track": {"orbit": "descending", "relative_orbit": 18, "collection": "sentinel-1-rtc"}, "n_events": 1,
            "events": [{"start": "2020-10-10", "end": "2020-10-13", "peak_cover": "≥50%", "n_scenes": 2,
                        "min_p50_db": -18.3, "dates": ["2020-10-10", "2020-10-13"]}],
            "method": "m", "limits": "l", "series": [["2020-10-10", -18.3, -19.8]]}
    monkeypatch.setattr(cache_store, "get", lambda key: fake if key.startswith("water:") else None)
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    w = dossier._water_section(16.575, 107.495)
    assert w["n_events"] == 1 and w["events"][0]["peak_cover"] == "≥50%" and "series" not in w and "dates" not in w["events"][0]
    assert dossier.EVIDENCE_CLASSES["water_history_radar"] == "measured"
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": False})
    assert dossier._water_section(16.575, 107.495) is None          # cổng chưa đạt → không vào hồ sơ ký


def test_canh_radar_mot_ngay_cho_thanh_thoi_gian(monkeypatch):
    """GĐ2 — thanh kéo theo năm: chọn đúng quỹ đạo của lịch sử đã đọc, URL ô ảnh có mặt nạ bỏ vùng ngoài dải quét."""
    from fastapi.testclient import TestClient
    from app import routes_water
    from app.main import app
    from app.services import cache_store, mpc, water_history as wh
    feats = [{"id": "S1B_khac_rtc", "properties": {"datetime": "2020-10-13T22:44:00Z", "sat:orbit_state": "descending", "sat:relative_orbit": 18}},
             {"id": "S1A_dung_rtc", "properties": {"datetime": "2020-10-13T10:56:54Z", "sat:orbit_state": "ascending", "sat:relative_orbit": 55}}]
    store: dict = {"water:x": None}
    hist = {"available": True, "track": {"orbit": "ascending", "relative_orbit": 55, "collection": wh.COLLECTION}}
    monkeypatch.setattr(cache_store, "get", lambda key: hist if key.startswith("water:") else store.get(key))
    monkeypatch.setattr(cache_store, "put", lambda key, v, ttl: store.__setitem__(key, v))
    monkeypatch.setattr(mpc, "_call", lambda url, payload=None, timeout=None: {"features": feats})
    s = wh.scene(16.5751, 107.4952, "2020-10-13")
    assert s["item"] == "S1A_dung_rtc" and s["relative_orbit"] == 55
    assert "where%28%28vv%3E0%29%26%28vv%3C0.0158%29%2C1%2C0%29" in s["water_tiles"] and "{z}/{x}/{y}" in s["water_tiles"]
    assert "GỒM CẢ sông" in s["legend"]
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    with TestClient(app) as c:
        assert c.get("/api/water/scene?lat=16.5751&lon=107.4952&date=2020-10-13").json()["item"] == "S1A_dung_rtc"
        assert c.get("/api/water/scene?lat=16.5751&lon=107.4952&date=13-10-2020").status_code == 422
        monkeypatch.setattr(wh, "scene", lambda *a: None)
        assert c.get("/api/water/scene?lat=16.5751&lon=107.4952&date=2020-10-12").status_code == 404


def test_ham_nong_thua_demo_can_khoa_cron_bo_qua_thua_da_co(monkeypatch):
    """Việc 3 kiểm toàn bộ 16/10/2026: hâm trước lịch sử nước các thửa demo; không trừ hạn mức khách, không xếp đôi."""
    from fastapi.testclient import TestClient
    from app import routes_water
    from app.main import app
    from app.services import aef_landuse, cache_store, demo_plots, water_history as wh
    monkeypatch.setenv("TERRATWIN_CRON_KEY", "khoa-thu")
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(aef_landuse, "change", lambda la, lo: {"available": True})
    first = demo_plots.DEMO_PLOTS[0]
    have = {wh.cache_key(first[0], first[1])}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: {"available": True} if k in have else (None if k.startswith("water:") else real_get(k)))
    with TestClient(app) as c:
        assert c.post("/api/water/warm-demo").status_code == 401
        assert c.post("/api/water/warm-demo", headers={"X-Cron-Key": "sai"}).status_code == 401
        r = c.post("/api/water/warm-demo", headers={"X-Cron-Key": "khoa-thu"}).json()
        assert r["n_total"] == len(demo_plots.DEMO_PLOTS) == 17 and r["n_cached"] == 1
        assert r["plots"][0]["water"] == "cached" and all(p["water"] == "queued" for p in r["plots"][1:])
        again = c.post("/api/water/warm-demo", headers={"X-Cron-Key": "khoa-thu"}).json()
        assert all(p["water"] == "running" for p in again["plots"][1:])          # gọi lại không xếp đôi
        assert [p["job_id"] for p in again["plots"][1:]] == [p["job_id"] for p in r["plots"][1:]]


def test_danh_sach_chon_nhanh_khop_giua_giao_dien_va_may_chu():
    """Ba nơi giữ cùng 8 điểm chọn nhanh: Start.tsx (giao diện), demo_plots (hâm nóng radar), warm (hâm hiệu chuẩn)."""
    import os
    import re
    from app import warm
    from app.services import demo_plots
    src = open(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "components", "Start.tsx"), encoding="utf-8").read()
    ui = [(float(a), float(b)) for a, b in re.findall(r"lat: ([\d.]+), lon: ([\d.]+), note:", src)]
    assert len(ui) == 8
    assert ui == [(la, lo) for la, lo, _ in warm.DEMO]
    assert ui == [(la, lo) for la, lo, _ in demo_plots.DEMO_PLOTS[1:9]]


def test_ham_nong_y_kien_unet_cho_dot_cua_thua_mau(monkeypatch):
    """U-Net bản 3: warm-demo xếp sẵn ý kiến cho từng đợt của thửa mẫu, đúng ngày ướt nhất của đợt (như wettestOfEvent)."""
    from fastapi.testclient import TestClient
    from app import routes_water
    from app.main import app
    from app.services import aef_landuse, cache_store, demo_plots, s1_unet, water_history as wh
    monkeypatch.setenv("TERRATWIN_CRON_KEY", "khoa-thu")
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": False})
    monkeypatch.setattr(aef_landuse, "change", lambda la, lo: {"available": True})
    monkeypatch.setattr(s1_unet, "v3_available", lambda: True)
    lat, lon, _ = demo_plots.DEMO_PLOTS[0]
    hist = {"available": True, "series": [["2020-10-10", -18.0], ["2020-10-22", -21.0], ["2025-11-01", -19.0]],
            "events": [{"start": "2020-10-10", "dates": ["2020-10-10", "2020-10-22"]}, {"start": "2025-11-01"}]}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: hist if k == wh.cache_key(lat, lon) else (None if k.startswith("water:") else real_get(k)))
    asked = []
    monkeypatch.setattr(s1_unet, "water_share_bg", lambda la, lo, d: (asked.append(d), "pending")[1])
    with TestClient(app) as c:
        r = c.post("/api/water/warm-demo", headers={"X-Cron-Key": "khoa-thu"}).json()
    assert asked == ["2020-10-22", "2025-11-01"] and r["unet_demo"] == {"pending": 2}


def test_tom_tat_chi_doc_bo_nho_dem_khong_chay_radar(monkeypatch):
    """Kiểm 24/10/2026 việc 2: số đợt nước cạnh điểm hiểm hoạ — chỉ từ cache, chưa có thì nói 'chưa đọc', không chạy radar."""
    from fastapi.testclient import TestClient
    from app import routes_water
    from app.main import app
    from app.services import cache_store, flood_season as fs, water_history as wh
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(fs, "gate_passed", lambda: True)
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    monkeypatch.setattr(fs, "season", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được gọi ERA5")))
    lat, lon = 16.5751, 107.4952
    hist = {"available": True, "first": "2017-01-05", "last": "2026-10-20",
            "events": [{"start": "2020-10-10"}, {"start": "2025-11-01"}, {"start": "2023-03-02"}]}
    store = {wh.cache_key(lat, lon): hist,
             cache_store.make_key("flood-season", fs.RULE_V, round(lat, 2), round(lon, 2)): {"months": [9, 10, 11, 12]}}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k in store else (None if k.startswith(("water:", "flood-season:")) else real_get(k)))
    with TestClient(app) as c:
        j = c.get("/api/water/summary", params={"points": f"{lat},{lon};10.07,106.57"}).json()
        assert j["enabled"] is True
        a, b = j["items"]
        assert a["cached"] is True and a["n_events"] == 3 and a["n_in"] == 2 and a["n_out"] == 1
        assert a["first"] == "2017-01-05" and a["last_event"] == "2025-11-01"
        assert b == {"lat": 10.07, "lon": 106.57, "cached": False}
        assert c.get("/api/water/summary", params={"points": "1,2"}).status_code == 422
        assert c.get("/api/water/summary", params={"points": ";".join(["16.5,107.5"] * 51)}).status_code == 422


def test_ham_nong_lam_moi_thua_demo_truoc_khi_ban_luu_het_han(monkeypatch):
    """9/12/2026: bản lưu cũ quá 3 ngày → xếp việc ĐỌC LẠI (refresh) thay vì đợi hết hạn 6 ngày mới đọc."""
    from datetime import datetime, timedelta, timezone

    from fastapi.testclient import TestClient

    from app import routes_water
    from app.main import app
    from app.services import aef_landuse, cache_store, demo_plots, jobs_db, water_history as wh
    monkeypatch.setenv("TERRATWIN_CRON_KEY", "khoa-thu")
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": False})
    monkeypatch.setattr(aef_landuse, "change", lambda la, lo: {"available": True})
    iso = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old, fresh = demo_plots.DEMO_PLOTS[0], demo_plots.DEMO_PLOTS[1]
    store = {wh.cache_key(old[0], old[1]): {"available": True, "computed": iso(4)},
             wh.cache_key(fresh[0], fresh[1]): {"available": True, "computed": iso(1)}}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k in store else (None if k.startswith("water:") else real_get(k)))
    sent = []
    real_submit = jobs_db.submit
    monkeypatch.setattr(jobs_db, "submit", lambda db, kind, args, label="": (sent.append(args), real_submit(db, kind, args, label=label))[1])
    with TestClient(app) as c:
        r = c.post("/api/water/warm-demo", headers={"X-Cron-Key": "khoa-thu"}).json()
    by = {p["name"]: p["water"] for p in r["plots"]}
    assert by[old[2]] == "refreshing" and by[fresh[2]] == "cached" and r["n_refreshing"] == 1
    assert {"lat": old[0], "lon": old[1], "refresh": True} in sent
    assert routes_water._demo_stale({"computed": iso(3.5)}) and not routes_water._demo_stale({"computed": iso(2)})
    assert not routes_water._demo_stale({}) and not routes_water._demo_stale({"computed": "hong"})
