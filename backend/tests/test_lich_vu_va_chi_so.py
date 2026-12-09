"""Lịch vụ lúa đo bằng radar (services/rice_calendar.py) + chỉ số ngập viễn thám cho bảo hiểm (services/flood_index.py)."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient


def _series(start: str, days: int, wet: set[str], step: int = 6, dry_p25: float = -11.0, wet_p25: float = -20.0):
    """Chuỗi [[ngày, p50, p25]] mỗi `step` ngày; ngày trong `wet` có mặt nước (p25 < −18 dB)."""
    d0, out = date.fromisoformat(start), []
    for i in range(0, days, step):
        d = (d0 + timedelta(days=i)).isoformat()
        out.append([d, -9.0 if d not in wet else -19.0, wet_p25 if d in wet else dry_p25])
    return out


def _wet_days(start: str, *offsets: int) -> set[str]:
    d0 = date.fromisoformat(start)
    return {(d0 + timedelta(days=o)).isoformat() for o in offsets}


def test_dau_vu_ghep_dot_sat_nhau_va_tach_vu_cach_xa():
    from app.services import rice_calendar as rc
    # Ba đợt nước: ngày 0 + 6 (cùng một đợt), ngày 30 (cách 24 ngày → vẫn ghép đợt nhưng cùng vụ), ngày 120 (vụ mới).
    wet = _wet_days("2020-01-01", 0, 6, 30, 120)
    s = _series("2020-01-01", 200, wet)
    eps = rc.water_episodes(s)
    assert [e["n_scenes"] for e in eps] == [3, 1]          # 0,6,30 ghép (khoảng ≤ 24 ngày); 120 riêng
    starts = rc.season_starts(s)
    assert [x["start"] for x in starts] == ["2020-01-01", "2020-04-30"]
    assert starts[0]["end"] == "2020-01-31" and starts[0]["n_scenes"] == 3


def test_dot_nuoc_cach_duoi_45_ngay_khong_thanh_vu_moi():
    from app.services import rice_calendar as rc
    wet = _wet_days("2020-01-01", 0, 36)                    # hai đợt (cách 36 > 24 ngày) nhưng < 45 ngày → một vụ
    starts = rc.season_starts(_series("2020-01-01", 90, wet))
    assert len(starts) == 1 and starts[0]["n_scenes"] == 2


def test_lich_vu_chi_o_ruong_va_khong_o_do_thi_tan_cay():
    from app.services import rice_calendar as rc
    s = _series("2018-01-01", 3 * 365 - 60, _wet_days("2018-01-01", 102, 222, 468, 588, 834, 954))
    base = {"available": True, "series": s}
    assert rc.build(base, None) is None                     # không đọc được WorldCover → không suy diễn
    assert rc.build(base, 30.0) is None                     # khung đo không phải ruộng
    assert rc.build({**base, "urban": {"built_pct": 60}}, 90.0) is None
    assert rc.build({**base, "canopy": {"tree_pct": 80}}, 90.0) is None
    out = rc.build(base, 92.0)
    assert out and len(out["seasons"]) == 6 and out["max_per_year"] == 2
    assert "CẬN DƯỚI" in out["text"] and "băng L" in out["awd_note"] and "đê bao" in out["limits"]
    yrs = {y["year"]: y for y in out["years"]}
    assert yrs[2018]["n_starts"] == 2 and not yrs[2018]["partial"] and not yrs[2018]["sparse"]
    assert yrs[2020]["partial"]                             # năm cuối dở dang không tính vào "thường mấy vụ"


def test_nam_anh_thua_duoc_danh_dau():
    from app.services import rice_calendar as rc
    s = _series("2022-01-01", 365, set(), step=12)
    out = rc.build({"available": True, "series": s}, 80.0)
    assert out["years"][0]["sparse"] and out["years"][0]["median_gap_days"] == 12
    assert out["typical_per_year"] is None                  # không có năm ảnh dày → không đưa con số "thường"


def _hist(events, first="2017-01-05", last="2026-11-21", **kw):
    return {"available": True, "first": first, "last": last, "events": events,
            "flood_season": {"months": [9, 10, 11]}, **kw}


def _ev(start, cover="≥50%", n=1):
    return {"start": start, "end": start, "peak_cover": cover, "n_scenes": n}


def test_chi_so_dem_nam_cham_nguong_theo_muc_phu_va_so_canh():
    from app.services import flood_index as fi
    r = _hist([_ev("2017-10-01"), _ev("2018-09-20", "25–50%"), _ev("2020-10-10", "≥50%", 3), _ev("2021-03-01")])
    b = fi.backtest(r, cover="50")
    assert b["ok"] and b["years_observed"] == 9             # 2017–2025: 2026 KHÔNG tính — tháng 11 mới tới ngày 21 (còn dở)
    assert b["years_triggered"] == 2 and b["return_period_years"] == 4.5   # 2017 + 2020 (2018 chỉ 25–50%, 2021 ngoài mùa)
    assert 0 < b["freq_ci95"][0] < b["freq"] < b["freq_ci95"][1] < 1
    assert fi.backtest(r, cover="25")["years_triggered"] == 3
    assert fi.backtest(r, cover="50", min_scenes=3)["years_triggered"] == 1
    p = fi.backtest(r, cover="50", sum_insured=10_000_000)
    assert p["expected_payout_per_year"] == 2_222_222 and p["expected_payout_ci95"][0] < 2_222_222 < p["expected_payout_ci95"][1]


def test_nam_rada_chua_phu_du_thang_bao_hiem_khong_tinh():
    from app.services import flood_index as fi
    b = fi.backtest(_hist([], first="2017-10-15", last="2026-10-20"))
    assert b["years_observed"] == 8                         # 2017 thiếu tháng 9, 2026 thiếu tháng 11


def test_nam_cham_nguong_trung_dau_vu_bi_danh_dau_va_bo_duoc():
    from app.services import flood_index as fi
    crop = {"seasons": [{"start": "2018-09-01", "end": "2018-09-20"}, {"start": "2019-10-01", "end": "2019-10-15"}]}
    r = _hist([_ev("2018-09-10"), _ev("2019-10-01"), _ev("2020-10-10")], rice_calendar=crop)
    b = fi.backtest(r, cover="50")
    assert b["years_triggered"] == 3 and b["years_triggered_on_crop_start"] == 2 and "crop_warning" in b
    assert "không tách được" in b["crop_warning"]
    rows = {x["year"]: x for x in b["rows"]}
    assert rows[2018]["event"]["crop_start"] and not rows[2020]["event"]["crop_start"]
    x = fi.backtest(r, cover="50", exclude_crop_starts=True)
    assert x["years_triggered"] == 1 and x["events_excluded_crop_start"] == 2 and "crop_warning" not in x
    assert "KHÔNG có nghĩa là thửa ít ngập" in x["exclusion_note"]          # bỏ nhiều hơn số còn lại → phải nói ra
    # đợt bắt đầu TRƯỚC lần cho nước đầu vụ nhưng kéo dài phủ lên nó vẫn bị đánh dấu (so khoảng, không chỉ ngày đầu)
    r2 = _hist([{**_ev("2018-08-25"), "end": "2018-09-05"}], rice_calendar=crop)
    assert fi.backtest(r2, cover="50", months=[8, 9])["rows"][1]["event"]["crop_start"]


def test_thang_ngoai_mua_lu_tren_ruong_co_canh_bao_nuoc_tuoi():
    from app.services import flood_index as fi
    r = _hist([_ev("2018-04-10")], rice_calendar={"seasons": []})
    b = fi.backtest(r, cover="50", months=[4, 5])
    assert b["outside_season"] and "irrigation_warning" in b


def test_chi_so_tu_choi_noi_radar_khong_thay_nuoc_va_tham_so_sai():
    from app.services import flood_index as fi
    assert fi.backtest(_hist([], urban={"built_pct": 70}))["blind"]
    assert fi.backtest(_hist([], canopy={"tree_pct": 80}))["blind"]
    assert not fi.backtest(_hist([]), cover="70")["ok"]
    assert not fi.backtest({**_hist([]), "flood_season": None})["ok"]      # không có mùa lũ và không chọn tháng
    assert not fi.backtest(_hist([], first="2025-01-01"))["ok"]            # < 3 năm


def test_api_chi_so_va_csv_lich_vu_chi_doc_bo_nho_dem(monkeypatch):
    from app import routes_water
    from app.main import app
    from app.services import cache_store, rice_calendar
    from app.services import water_history as wh
    s = _series("2018-01-01", 3 * 365, _wet_days("2018-01-01", 102, 222, 468))
    hist = {**_hist([_ev("2018-10-01")], first="2018-01-01", last=s[-1][0]), "series": s}
    hist["rice_calendar"] = rice_calendar.build({"available": True, "series": s}, 90.0)
    store = {}
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k))
    monkeypatch.setattr(wh, "_annotate", lambda r, la=None, lo=None: r)
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    from app.services import flood_season
    rain = {"rows": None}
    monkeypatch.setattr(flood_season, "_rain_rows", lambda la, lo: rain["rows"])     # không gọi Open-Meteo thật
    c = TestClient(app)
    q = "lat=10.295&lon=105.23"
    assert c.get(f"/api/water/index-backtest?{q}").json() == {"cached": False}
    assert c.get(f"/api/water/rice-calendar.csv?{q}").status_code == 404
    store[wh.cache_key(10.295, 105.23)] = hist
    j = c.get(f"/api/water/index-backtest?{q}&cover=50&sum_insured=5000000").json()
    assert j["cached"] and j["ok"] and j["years_triggered"] == 1 and j["expected_payout_per_year"] > 0
    assert c.get(f"/api/water/index-backtest?{q}&mode=rain").json()["ok"] is False         # chưa có mưa → nói rõ
    rain["rows"] = _rain_rows(list(range(2016, 2027)), {2018: 150})
    jr = c.get(f"/api/water/index-backtest?{q}&cover=50&mode=both").json()
    assert jr["ok"] and jr["mode"] == "both" and "agreement" in jr["rain"]
    assert c.get(f"/api/water/index-backtest?{q}&mode=xyz").status_code == 422
    assert c.get(f"/api/water/index-backtest?{q}&mode=rain&rain_mm=0").status_code == 422
    assert c.get(f"/api/water/index-backtest?{q}&months=9;10").status_code == 422
    assert c.get(f"/api/water/index-backtest?{q}&min_scenes=0").status_code == 422
    assert c.get("/api/water/index-backtest?lat=40&lon=105").status_code == 422
    r = c.get(f"/api/water/rice-calendar.csv?{q}")
    assert r.status_code == 200 and r.text.startswith("﻿") and "vu_bat_dau" in r.text
    assert r.text.count("\n") == 5 + len(hist["rice_calendar"]["seasons"])       # 4 dòng ghi chú + dòng tiêu đề
    assert "DAU VU GIA" in r.text and "AWD" in r.text                                 # cảnh báo HAI chiều (rà mã 9/12/2026)
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": False})
    assert c.get(f"/api/water/index-backtest?{q}").status_code == 409


def test_loi_thuong_ruong_lua_khong_noi_chac_la_lu():
    """Đợt nước trùng lần cho nước đầu vụ (radar không tách được) → không nói 'đất này có lịch sử ngập'."""
    from app.services import water_history as wh
    ev = [{"start": "2020-08-17", "end": "2020-08-29", "peak_cover": "≥50%", "n_scenes": 3, "season": "in"},
          {"start": "2021-10-01", "end": "2021-10-01", "peak_cover": "25–50%", "n_scenes": 1, "season": "in"}]
    base = {"available": True, "first": "2017-01-05", "events": ev, "n_in": 2}
    assert "có lịch sử ngập" in wh.plain_points(base)[2]
    rice = {**base, "rice_calendar": {"seasons": [{"start": "2020-08-23", "end": "2020-08-29"}]}}
    p = wh.plain_points(rice)[2]
    assert p.startswith("Ruộng lúa: 1/2") and "có lịch sử ngập" not in p


def test_ruong_mau_cua_trang_bao_hiem_duoc_ham_san_radar():
    """Nút 'Dùng ruộng lúa mẫu' (/chi-so-bao-hiem) phải trỏ đúng một thửa trong DEMO_PLOTS — cron hâm sẵn, demo không phải chờ."""
    import re
    from pathlib import Path

    from app.services import demo_plots
    src = (Path(__file__).resolve().parents[2] / "frontend" / "app" / "chi-so-bao-hiem" / "page.tsx").read_text(encoding="utf-8")
    m = re.search(r'const SAMPLE = \{ lat: "([\d.]+)", lon: "([\d.]+)" \}', src)
    assert m, "không thấy SAMPLE trong trang"
    assert (round(float(m[1]), 4), round(float(m[2]), 4)) in {(round(a, 4), round(b, 4)) for a, b, _ in demo_plots.DEMO_PLOTS}


def _rain_rows(years, peaks):
    """Mưa ngày 0 mm, trừ 3 ngày liên tiếp quanh 15/10 mỗi năm có tổng `peaks[y]`."""
    from datetime import date, timedelta
    rows, d = [], date(years[0], 1, 1)
    while d <= date(years[-1], 12, 31):
        p = peaks.get(d.year, 0) / 3 if date(d.year, 10, 14) <= d <= date(d.year, 10, 16) else 0.0
        rows.append({"date": d.isoformat(), "precip": p})
        d += timedelta(days=1)
    return rows


def test_chi_so_mua_doc_lap_va_cach_ket_hop():
    from app.services import flood_index as fi
    peaks = {y: 60 for y in range(2016, 2027)} | {2018: 150, 2020: 160}
    rain = _rain_rows(list(range(2016, 2027)), peaks)
    r = _hist([_ev("2018-10-10"), _ev("2019-10-10")])
    radar = fi.backtest(r, cover="50", rain_rows=rain)
    assert radar["mode"] == "radar" and radar["years_triggered"] == 2 and radar["radar_years_triggered"] == 2
    ri = radar["rain"]
    assert ri["auto"] and 60 <= ri["threshold_mm"] < 150                  # phân vị 80 của 10 năm 2016–2025
    assert ri["years_triggered"] == 2 and ri["agreement"] == {"both": 1, "radar_only": 1, "rain_only": 1, "neither": 6}
    assert "trượt kiểm định" in ri["note"]
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="rain")["years_triggered"] == 2
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="both")["years_triggered"] == 1     # chỉ 2018
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="either")["years_triggered"] == 3
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="rain", rain_mm=200)["years_triggered"] == 0
    assert not fi.backtest(r, cover="50", mode="rain")["ok"]                # chế độ cần mưa mà không có số liệu → nói rõ
    assert not fi.backtest(r, cover="50", rain_rows=rain, mode="hon")["ok"]
    assert fi.rain_index(_rain_rows([2024, 2025], {}), [2024], [10]) is None   # < 5 năm nền → không đặt ngưỡng


def test_mua_vat_qua_nam_moi_la_mot_mua_va_thang_thieu_anh_khong_tinh():
    """Rà mã 9/12/2026: mùa 10–1 (miền Trung) đếm là MỘT mùa; tháng không có cảnh radar nào → mùa đó không vào mẫu số."""
    from app.services import flood_index as fi
    assert fi.season_start([10, 11, 12, 1]) == 10 and fi.season_start([9, 10, 11]) == 1 and fi.season_start([12, 1, 2]) == 12
    ev = [_ev("2018-12-20"), _ev("2019-01-05"), _ev("2020-01-10")]         # 2 đợt cùng mùa 2018–19 + 1 đợt mùa 2019–20
    r = _hist(ev, first="2017-01-05", last="2023-03-10")
    b = fi.backtest(r, cover="50", months=[10, 11, 12, 1])
    assert b["season_wraps"] and [x["label"] for x in b["rows"]][:2] == ["2017–18", "2018–19"]
    trig = [x["label"] for x in b["rows"] if x["triggered"]]
    assert trig == ["2018–19", "2019–20"] and b["years_observed"] == 6        # 2017–18 … 2022–23
    # chuỗi có tháng 11/2020 không ảnh nào → mùa 2020–21 bị loại khỏi mẫu số
    series = [[f"{y}-{m:02d}-05", -9.0, -11.0] for y in range(2017, 2024) for m in range(1, 13)
              if not (y == 2020 and m == 11) and (y, m) <= (2023, 3)]
    b2 = fi.backtest({**r, "series": series}, cover="50", months=[10, 11, 12, 1])
    assert "2020–21" not in [x["label"] for x in b2["rows"]] and b2["years_observed"] == 5


def test_mat_nuoc_thuong_xuyen_khong_dua_ra_chi_so_0():
    from app.services import flood_index as fi
    b = fi.backtest(_hist([], water_surface={"pct": 40}), cover="50")
    assert b["blind"] and not b["ok"]


def test_mua_co_ca_dot_trung_va_khong_trung_dau_vu_khong_tinh_la_trung():
    """Rà mã 9/12/2026: mùa có đợt KHÔNG trùng đầu vụ cũng đạt ngưỡng → không đếm vào 'chỉ nhờ đợt trùng đầu vụ'."""
    from app.services import flood_index as fi
    crop = {"seasons": [{"start": "2018-09-01", "end": "2018-09-10"}]}
    r = _hist([_ev("2018-09-05", "≥50%"), _ev("2018-10-20", "25–50%")], rice_calendar=crop)
    b = fi.backtest(r, cover="25")
    assert b["years_triggered"] == 1 and b["years_triggered_on_crop_start"] == 0 and "crop_warning" not in b


def test_lich_vu_doi_tut_so_voi_nen_va_bo_qua_mat_nuoc_thuong_xuyen():
    from app.services import rice_calendar as rc
    s = _series("2018-01-01", 3 * 365 - 60, _wet_days("2018-01-01", 102, 222, 468), wet_p25=-19.0)
    assert len(rc.season_starts(s)) == 3
    assert rc.season_starts(s, base_p25=-17.0) == []                   # −19 chỉ thấp hơn nền −17 có 2 dB < 3 dB → không tính
    assert rc.build({"available": True, "series": s, "water_surface": {"pct": 30}}, 90.0) is None
    assert rc.build({"available": True, "series": s, "baseline_db": {"p25": -19.5}}, 90.0) is None
    holey = [x for x in s if not ("2018-05-01" <= x[0] <= "2018-06-15")]  # trống > 30 ngày giữa năm 2018
    y18 = next(y for y in rc.build({"available": True, "series": holey}, 90.0)["years"] if y["year"] == 2018)
    assert y18["sparse"] and y18["max_gap_days"] > 30


def test_ma_dinh_danh_chi_nhan_chu_so_ascii():
    import pytest

    from app.services import location_code as lc
    with pytest.raises(ValueError):
        lc.normalize("٠١٢٣٤٥٦٧٨٩٠١")                                    # chữ số Ả Rập — \d nhận nhưng không khớp mã ASCII
    assert lc.grouped("012345678901") == "0123 4567 8901" and lc.normalize(lc.grouped("012345678901")) == "012345678901"


def test_tong_mua_3_ngay_phai_nam_tron_trong_thang_bao_hiem_va_bao_trong_mau():
    """Rà mã 9/12/2026 (PR #77): mưa 30–31/12 không được tính cho mùa chỉ có tháng 1; ngưỡng tự đặt phải nói là trong mẫu."""
    from datetime import date, timedelta

    from app.services import flood_index as fi
    rows, d = [], date(2016, 1, 1)
    while d <= date(2025, 12, 31):
        big = (d.month == 12 and d.day >= 30) or (d.month == 1 and d.day == 1)   # 3 ngày vắt qua năm mới
        rows.append({"date": d.isoformat(), "precip": 100.0 if big else 1.0})
        d += timedelta(days=1)
    ri = fi.rain_index(rows, list(range(2017, 2026)), [1], None, 1)
    assert ri and max(v["max3_mm"] for v in ri["per_year"].values()) < 150        # tổng 300 mm vắt năm KHÔNG được tính
    assert "TRONG MẪU" in ri["in_sample_note"]
    assert "in_sample_note" not in fi.rain_index(rows, [2020], [1], 50.0, 1)       # tự nhập ngưỡng → không cần ghi chú


def test_che_do_chi_radar_khong_tai_mua_va_mcp_tu_choi_kieu_sai(monkeypatch):
    from fastapi.testclient import TestClient

    from app import routes_water
    from app.main import app
    from app.services import cache_store, flood_season
    from app.services import water_history as wh
    s = _series("2018-01-01", 3 * 365, set())
    store = {wh.cache_key(10.3, 105.2): {**_hist([_ev("2018-10-01")], first="2018-01-01", last=s[-1][0]), "series": s}}
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k))
    monkeypatch.setattr(wh, "_annotate", lambda r, la=None, lo=None: r)
    monkeypatch.setattr(flood_season, "_rain_rows", lambda la, lo: (_ for _ in ()).throw(AssertionError("không được tải mưa")))
    j = TestClient(app).get("/api/water/index-backtest?lat=10.3&lon=105.2&cover=50").json()
    assert j["ok"] and "rain" not in j                                           # chỉ radar: không chờ nguồn mưa


def test_lam_moi_demo_gap_loi_mang_giu_ban_luu_day_du(monkeypatch):
    """Rà mã 9/12/2026 (PR #77): refresh còn cảnh lỗi → giữ bản lưu đầy đủ, không ghi đè bằng bản thiếu ảnh hạn 6 giờ."""
    from app.services import cache_store, mpc
    from app.services import water_history as wh
    good = {"available": True, "n_scenes": 300, "first": "2017-01-01", "last": "2026-11-01", "events": [], "series": []}
    store = {wh.cache_key(10.3, 105.2): good}
    puts = []
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k))
    monkeypatch.setattr(cache_store, "put", lambda k, v, ttl_seconds: puts.append(k))
    feats = [{"id": f"s{i}", "properties": {"datetime": f"2020-{1 + i // 28:02d}-{1 + i % 28:02d}T00:00:00Z",
                                             "sat:orbit_state": "descending", "sat:relative_orbit": 18}} for i in range(40)]
    monkeypatch.setattr(wh, "_items", lambda box, until: feats)
    monkeypatch.setattr(wh, "_scene_status", lambda item_id, box: ("error", None) if item_id == "s3" else
                        ("ok", {"p10": -12.0, "p25": -11.0, "p50": -9.0, "p75": -7.0, "mean": -9.0}))
    monkeypatch.setattr(wh.time, "sleep", lambda s: None)
    monkeypatch.setattr(wh, "_annotate", lambda r, la=None, lo=None: r)
    out = wh.history(10.3, 105.2, use_cache=False)
    assert out is good and puts == []                                            # bản đầy đủ còn nguyên, không ghi gì


def test_chi_so_mua_dung_mot_minh_khong_can_radar(monkeypatch):
    """v1.3: chế độ 'chỉ mưa' trả kết quả ngay khi thửa CHƯA có lịch sử radar — không xếp việc đọc ảnh."""
    from fastapi.testclient import TestClient

    from app import routes_water
    from app.main import app
    from app.services import cache_store, flood_index as fi, flood_season
    from app.services import water_history as wh
    rain = _rain_rows(list(range(2016, 2027)), {2018: 150, 2021: 160})
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": True})
    monkeypatch.setattr(cache_store, "get", lambda k: None)                       # không có radar, không có mùa lũ lưu sẵn
    monkeypatch.setattr(wh, "history", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được đọc radar")))
    monkeypatch.setattr(flood_season, "_rain_rows", lambda la, lo: rain)
    monkeypatch.setattr(flood_season, "season", lambda la, lo: None)              # chưa tính được mùa lũ của điểm
    c = TestClient(app)
    q = "/api/water/index-backtest?lat=10.3&lon=105.2&mode=rain"
    assert c.get(q).json()["ok"] is False                                        # chưa biết mùa lũ → bảo chọn tháng
    j = c.get(q + "&months=10&sum_insured=10000000").json()
    assert j["cached"] and j["ok"] and j["radar_available"] is False and j["years_triggered"] == 2
    assert j["years_observed"] >= 10 and j["expected_payout_per_year"] > 0 and "TRONG MẪU" in j["rain"]["in_sample_note"]
    assert c.get("/api/water/index-backtest?lat=10.3&lon=105.2&mode=both&months=10").json() == {"cached": False}  # cần radar
    assert not fi.rain_backtest([], [10])["ok"] and not fi.rain_backtest(rain, [])["ok"]


def test_chi_so_mua_doc_lap_voi_radar_va_nguong_tay(monkeypatch):
    """Rà mã PR #78: chế độ chỉ mưa không bị cắt theo mùa radar, không bị chặn khi radar tắt; mùa trống → mùa lũ của điểm;
    ngưỡng tay không cần 5 mùa nền; hợp đồng cả năm không lấy mưa tháng 12 năm trước cho tháng 1."""
    from datetime import date, timedelta

    from fastapi.testclient import TestClient

    from app import routes_water
    from app.main import app
    from app.services import cache_store, flood_index as fi, flood_season
    rain = _rain_rows(list(range(2016, 2027)), {2018: 150, 2021: 160})
    monkeypatch.setattr(routes_water, "gate", lambda: {"passed": False})          # radar TẮT
    hist = {**_hist([], first="2020-01-01", last="2022-12-01")}                    # radar chỉ phủ 2020–2022
    monkeypatch.setattr(cache_store, "get", lambda k: hist if k.startswith("water:") else None)
    monkeypatch.setattr(flood_season, "_rain_rows", lambda la, lo: rain)
    monkeypatch.setattr(flood_season, "season", lambda la, lo: {"months": [10]})
    j = TestClient(app).get("/api/water/index-backtest?lat=10.3&lon=105.2&mode=rain").json()
    assert j["ok"] and j["radar_available"] is False and j["trigger"]["months"] == [10] and j["years_observed"] >= 10
    few = [x for x in rain if x["date"] >= "2023-01-01"]
    assert fi.rain_backtest(few, [10])["ok"] is False                              # tự đặt ngưỡng cần ≥ 5 mùa nền
    assert fi.rain_backtest(few, [10], rain_mm=100)["ok"] is True                   # ngưỡng tay: được
    rows, d = [], date(2016, 1, 1)
    while d <= date(2025, 12, 31):
        big = (d.month == 12 and d.day >= 30) or (d.month == 1 and d.day == 1)
        rows.append({"date": d.isoformat(), "precip": 100.0 if big else 1.0})
        d += timedelta(days=1)
    yr = fi.rain_index(rows, list(range(2016, 2026)), list(range(1, 13)), 250.0, 1)
    assert not any(v["triggered"] and v["date"][5:7] == "01" for v in yr["per_year"].values())   # 31/12+1/1 không cộng sang năm sau
