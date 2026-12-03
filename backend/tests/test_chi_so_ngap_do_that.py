"""Chỉ số ngập đo thật (water_history.annual_index): đếm năm từ ảnh radar, trung thực về giới hạn."""
from __future__ import annotations

from app.services.water_history import _wilson, annual_index

SEASON = {"months": [9, 10, 11]}


def _r(events, first="2017-01-05", last="2025-12-20", **kw):
    return {"available": True, "first": first, "last": last, "events": events, "flood_season": SEASON, **kw}


def test_dem_nam_co_nuoc_trong_mua_lu():
    ev = [{"start": "2017-10-02", "season": "in"}, {"start": "2017-11-20", "season": "in"},   # 2 đợt cùng năm = 1 năm
          {"start": "2020-09-15", "season": "in"}, {"start": "2024-10-01", "season": "in"},
          {"start": "2021-03-10", "season": "out"}]                                            # nước tưới: không đếm
    a = annual_index(_r(ev))
    assert (a["years_observed"], a["years_with_water"], a["wet_years"]) == (9, 3, [2017, 2020, 2024])
    assert a["p_year"] == round(3 / 9, 3) and a["basis"] == "season" and (a["first_year"], a["last_year"]) == (2017, 2025)
    lo, hi = a["p_year_ci95"]
    assert lo < a["p_year"] < hi and lo > 0.05 and hi < 0.75                                  # 9 năm: khoảng rộng, phải nói ra
    assert a["p_10y"] == round(1 - (2 / 3) ** 10, 3) and a["p_30y"] > a["p_10y"]
    assert a["p_10y_ci95"][0] <= a["p_10y"] <= a["p_10y_ci95"][1]
    assert "Cận dưới" in a["note"] or "lower bound" in a["note"]


def test_nam_do_mua_khong_dem():
    # quan sát tới 15/10/2026: mùa 9–11 năm 2026 chưa hết → không đếm 2026 (kể cả có nước)
    a = annual_index(_r([{"start": "2026-09-20", "season": "in"}], last="2026-10-15"))
    assert a["years_observed"] == 9 and a["years_with_water"] == 0 and a["last_year"] == 2025
    # bắt đầu giữa mùa 2017 → 2017 không đủ
    assert annual_index(_r([], first="2017-10-01"))["first_year"] == 2018


def test_khong_tinh_khi_khong_trung_thuc_duoc():
    ev = [{"start": "2019-10-02"}]
    assert annual_index({"available": True, "first": "2017-01-05", "last": "2025-12-20", "events": ev}) is None   # chưa tách mùa
    assert annual_index(_r([], urban={"built_pct": 70})) is None                                                   # radar mù giữa nhà
    assert annual_index(_r([], canopy={"tree_pct": 80})) is None                                                   # dưới tán cây
    assert annual_index(_r([], first="2024-01-01")) is None                                                        # < 3 mùa
    assert annual_index({"available": False}) is None


def test_khong_co_dot_nao_van_noi_khoang_tin_cay():
    a = annual_index({"available": True, "first": "2017-01-05", "last": "2025-12-20", "events": []})
    assert a["basis"] == "any" and a["years_with_water"] == 0 and a["p_year"] == 0
    assert a["p_year_ci95"][1] > 0.2                       # 0/9 năm KHÔNG có nghĩa "không bao giờ ngập"


def test_wilson():
    assert _wilson(0, 0) == (0.0, 1.0)
    lo, hi = _wilson(5, 10)
    assert abs(lo - 0.237) < 0.01 and abs(hi - 0.763) < 0.01


def test_tinh_lai_dung_tu_phan_da_ky_cua_ho_so():
    """Phần nước ĐÃ KÝ trong hồ sơ có đủ đợt + nhãn mùa + tháng mùa lũ → chỉ số tính lại cho cùng kết quả."""
    signed = {"n_scenes": 285, "first": "2017-01-05", "last": "2025-12-20", "n_events": 2,
              "events": [{"start": "2019-10-02", "end": "2019-10-14", "season": "in"},
                         {"start": "2022-02-10", "end": "2022-02-20", "season": "out"}],
              "n_in": 1, "n_out": 1, "flood_season": {"months": [9, 10, 11], "text": "9–11"}}
    a = annual_index({"available": True, **signed})
    assert (a["years_with_water"], a["years_observed"], a["wet_years"]) == (1, 9, [2019])
