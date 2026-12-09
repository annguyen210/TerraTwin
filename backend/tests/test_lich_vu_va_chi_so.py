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
    assert b["ok"] and b["years_observed"] == 10            # 2017–2026: 2026 có đủ tháng 9–11 (đến 21/11)
    assert b["years_triggered"] == 2 and b["return_period_years"] == 5.0   # 2017 + 2020 (2018 chỉ 25–50%, 2021 ngoài mùa)
    assert 0 < b["freq_ci95"][0] < b["freq"] < b["freq_ci95"][1] < 1
    assert fi.backtest(r, cover="25")["years_triggered"] == 3
    assert fi.backtest(r, cover="50", min_scenes=3)["years_triggered"] == 1
    p = fi.backtest(r, cover="50", sum_insured=10_000_000)
    assert p["expected_payout_per_year"] == 2_000_000 and p["expected_payout_ci95"][0] < 2_000_000 < p["expected_payout_ci95"][1]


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
    assert r.text.count("\n") == 3 + len(hist["rice_calendar"]["seasons"])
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
    assert ri["years_triggered"] == 2 and ri["agreement"] == {"both": 1, "radar_only": 1, "rain_only": 1, "neither": 7}
    assert "trượt kiểm định" in ri["note"]
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="rain")["years_triggered"] == 2
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="both")["years_triggered"] == 1     # chỉ 2018
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="either")["years_triggered"] == 3
    assert fi.backtest(r, cover="50", rain_rows=rain, mode="rain", rain_mm=200)["years_triggered"] == 0
    assert not fi.backtest(r, cover="50", mode="rain")["ok"]                # chế độ cần mưa mà không có số liệu → nói rõ
    assert not fi.backtest(r, cover="50", rain_rows=rain, mode="hon")["ok"]
    assert fi.rain_index(_rain_rows([2024, 2025], {}), [2024], [10]) is None   # < 5 năm nền → không đặt ngưỡng
