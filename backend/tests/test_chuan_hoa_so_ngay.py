"""v1.20 (14/12/2026) — số, ngày, giờ kiểu Việt trong câu hiển thị. Kiểm Chrome 14/12: cùng một trang có "mưa tổng 24.1 mm",
"NDVI 0.3236 → 0.199", "cao 3.0 m", "ảnh radar mới ngày 2026-12-10" lẫn "1/10/2025", và nhật ký ghi giờ UTC ("Từ 07/12 13:13"
lúc 20:13 ở Việt Nam)."""
from datetime import datetime

import pytest

from app.services import reqlang
from app.services.textfix import vi_if, vi_text


@pytest.mark.parametrize("src,want", [
    ("mưa tổng 24.1 mm; ảnh radar mới ngày 2026-12-10 chưa so nền", "mưa tổng 24,1 mm; ảnh radar mới ngày 10/12/2026 chưa so nền"),
    ("Thảm thực vật suy giảm rõ rệt — NDVI 0.3236 → 0.199 (-0.125)", "Thảm thực vật suy giảm rõ rệt — NDVI 0,3236 → 0,199 (-0,125)"),
    ("Nguy cơ cháy trung bình (chỉ số 45.6)", "Nguy cơ cháy trung bình (chỉ số 45,6)"),
    ("cao 3.0 m, thấp hơn 38% đất trong bán kính 3 km", "cao 3,0 m, thấp hơn 38% đất trong bán kính 3 km"),
    ("+12.3% (3 mô hình: +5.1% đến +18.2%, tức 1580.2–1700.4 mm)", "+12,3% (3 mô hình: +5,1% đến +18,2%, tức 1580,2–1700,4 mm)"),
    ("+3.5 ngày (3 mô hình: +1.2 đến +6)", "+3,5 ngày (3 mô hình: +1,2 đến +6)"),
    ("Bê tông hoá 69.5% trong 500 m; nhiệt độ 35.2°C; độ dốc 0.6°", "Bê tông hoá 69,5% trong 500 m; nhiệt độ 35,2°C; độ dốc 0,6°"),
    ("2024-07-26 → 2024-08-07 phủ 10–25% thửa", "26/7/2024 → 7/8/2024 phủ 10–25% thửa"),
    # kiểm Chrome 16/12/2026 (/hom-nay): câu cảnh báo bê tông hoá có "mưa 71.4 mm" và "gấp 2.1 lần"
    ("Bê tông hoá 55.3% trong bán kính 1 km — cùng trận mưa 71.4 mm, nước chảy tràn 41 mm (gấp 2.1 lần)",
     "Bê tông hoá 55,3% trong bán kính 1 km — cùng trận mưa 71,4 mm, nước chảy tràn 41 mm (gấp 2,1 lần)"),
    # kiểm Chrome 17/12/2026 (/mo-hinh): cặp số dùng chung một đơn vị
    ("19/9/2024=extreme (125.7/125.2 mm)", "19/9/2024=extreme (125,7/125,2 mm)"),
    ("23/3/2024 out (2/69.6 mm); 26/5/2021 out (47.5/69.6 mm)", "23/3/2024 out (2/69,6 mm); 26/5/2021 out (47,5/69,6 mm)"),
])
def test_doi_so_va_ngay_kieu_viet(src, want):
    assert vi_text(src) == want
    assert vi_text(want) == want                                   # gọi lại không đổi thêm


@pytest.mark.parametrize("keep", [
    "Toạ độ 20.9716, 106.2834", "phiên bản 1.18.0", "lúc 2026-12-10T03:00:00Z", "https://x.vn/a/1.5/b", "mùa lũ 2017–2025",
    "cách 3,2 km", "",
])
def test_khong_dung_toa_do_phien_ban_duong_dan(keep):
    assert vi_text(keep) == keep


def test_tieng_anh_giu_nguyen():
    reqlang.set_lang("en")
    try:
        assert vi_if("total rain 24.1 mm on 2026-12-10") == "total rain 24.1 mm on 2026-12-10"
    finally:
        reqlang.set_lang("vi")
    assert vi_if("mưa tổng 24.1 mm") == "mưa tổng 24,1 mm"


def test_nhat_ky_in_gio_viet_nam_khong_phai_utc():
    from app.services import plot_journal
    reqlang.set_lang("vi")
    since = datetime(2026, 12, 7, 6, 13)                           # UTC — 13:13 giờ Việt Nam
    out = plot_journal.summary(since, [], {"rain_total_mm": 24.1})
    assert out.startswith("Từ 07/12 13:13:") and "24,1 mm" in out


def test_dong_dau_ho_so_so_kieu_viet(monkeypatch):
    from app.services import cache_store, passport, water_history
    reqlang.set_lang("vi")
    monkeypatch.setattr(passport, "history", lambda lat, lon, years=10: {})
    monkeypatch.setattr(passport, "terrain", lambda lat, lon: {"elevation_m": 3.0, "lower_than_pct": 38, "radius_km": 3.0,
                                                               "neighbours_sampled": 8, "around_min_m": 1, "around_max_m": 9,
                                                               "slope_deg": 0.1, "meaning": "x"})
    monkeypatch.setattr(water_history, "summary", lambda lat, lon: {"available": True, "n_events": 5, "first": "2017-01-03",
                                                                    "last_event": "2025-10-01"})
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda k, v, ttl_seconds: None)
    head = passport.build(20.9716, 106.2834)["headline"]
    assert "cao 3,0 m" in head and "gần nhất 1/10/2025" in head and "3.0 m" not in head
    assert passport._CACHE_V >= 6                                  # đổi câu dòng đầu thì phải tăng khoá đệm (bài học v1.16.1)
