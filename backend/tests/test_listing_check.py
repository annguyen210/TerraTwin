"""Kiểm chứng tin đăng: tách câu khẳng định (có dấu/không dấu), đối chiếu số đo, lời văn trung lập, không lưu."""
from __future__ import annotations

import pytest

TIN = """Bán gấp lô đất 500m2 thổ cư 100%, sổ hồng riêng.
Đất cao ráo, không bao giờ ngập nước, view sông thoáng mát.
Mặt bằng vuông vức, bằng phẳng; nuoc ngot quanh nam."""


def test_tach_dung_cac_cau_khang_dinh_ca_khong_dau():
    from app.services import listing_check as lc
    types = sorted({c["type"] for c in lc.extract(TIN)})
    assert types == ["flat", "fresh_water", "high_ground", "near_river", "no_flood", "residential"]


@pytest.mark.parametrize("text,typ", [
    ("Đất chưa từng bị ngập", "no_flood"), ("khong lo ngap", "no_flood"), ("nền cao hơn mặt đường", "high_ground"),
    ("cách biển 2km", "near_sea"), ("không sạt lở", "no_landslide"), ("giáp kênh thủy lợi", "near_river"),
])
def test_nhan_dien_tung_loai(text, typ):
    from app.services import listing_check as lc
    assert typ in {c["type"] for c in lc.extract(text)}


def test_doan_trich_khong_dinh_cum_gia_phia_sau():
    """Tin thật Sịa (2/11/2026): "…không bao giờ ngập lụt chỉ 5tr/m2" — trích bỏ cụm giá; loại câu vẫn dò như cũ."""
    from app.services import listing_check as lc
    got = {c["type"]: c["sentence"] for c in lc.extract("Đất Thị Trấn Sịa, cao ráo, không bao giờ ngập lụt chỉ 5tr/m2")}
    assert got == {"high_ground": "cao ráo", "no_flood": "không bao giờ ngập lụt"}
    got = {c["type"]: c["sentence"] for c in lc.extract("Lô đất không ngập giá 1,2 tỷ")}
    assert got["no_flood"] == "Lô đất không ngập"


def test_moi_khang_dinh_trich_dung_ve_cua_no():
    """Mục 7 báo cáo 12/10/2026: mỗi loại trích ĐÚNG vế của nó, không phải cụm đầu của tin."""
    from app.services import listing_check as lc
    got = {c["type"]: c["sentence"] for c in lc.extract(TIN)}
    assert got["high_ground"] == "Đất cao ráo"
    assert got["no_flood"] == "không bao giờ ngập nước"
    assert got["near_river"] == "view sông thoáng mát"
    assert got["flat"] == "bằng phẳng" and got["fresh_water"] == "nuoc ngot quanh nam"   # "vuông vức" là hình dáng (cổng GĐ3 lần 1)
    got = {c["type"]: c["sentence"] for c in lc.extract("Bán đất thổ cư, gần sông mát mẻ, không lo ngập")}
    assert got == {"residential": "Bán đất thổ cư", "near_river": "gần sông mát mẻ", "no_flood": "không lo ngập"}


@pytest.mark.parametrize("text,typ,want", [
    # Lần 5 (26/10/2026): hai KIỂU nói vòng mà lần 4 (tin Facebook) bỏ sót — và các câu gần giống KHÔNG được tính.
    ("Đất đẹp, cao ngang mặt đường, thoáng mát", "high_ground", True),
    ("nền đất bằng mặt đường nhựa", "high_ground", True),
    ("đất ngang với mặt đường, không phải đổ thêm", "high_ground", True),
    ("Lô đất ngang 5m mặt đường 12m", "high_ground", False),
    ("Ra biển và Đồi Rồng chỉ 3 phút", "near_sea", True),
    ("chỉ 5 phút ra biển", "near_sea", True),
    ("10 phút chạy xe ra bãi tắm", "near_sea", False),       # cụm giữa số và "ra" dài hơn mẫu cho phép — chấp nhận sót
    ("đường ra biển đang mở rộng, hai làn xe", "near_sea", False),       # không có số phút → mẫu mới không bắt
    ("Hướng Đông Nam, mặt tiền 6m", "near_sea", False),
])
def test_cach_noi_vong_lan_5(text, typ, want):
    from app.services import listing_check as lc
    assert (typ in {c["type"] for c in lc.extract(text)}) is want


@pytest.mark.parametrize("text,want", [
    # Lần 7 (27/10/2026): lỗi lần 6 trên nhãn Claude (ghi nhầm là nhãn người tới 8/11/2026) — quy hoạch / phủ định / chuyển đổi tương lai KHÔNG phải đã có đất ở.
    ("Quy hoạch đất ở toàn bộ, giá 1 tỷ 9", False),
    ("Diện tích 117m ( chưa thổ cư ), quy hoạch đất ở", False),
    ("đất CLN, quy hoạch đất ở đô thị", False),
    ("Quy hoạch ĐẤT Ở. Tổng DT 4.078m2", False),
    ("QH đất ở, sổ sẵn", False),
    ("đất vườn, chưa có thổ cư, hỗ trợ chuyển đất ở", False),
    ("không có thổ cư", False),
    # còn lại vẫn phải bắt
    ("Có 74m thổ cư, đường hẻm", True),
    ("Pháp lý sổ đỏ, đất thổ cư 100%", True),
    ("100m2 ONT + 581,5m2 SKC", True),
    ("có 50m thổ cư, phần còn lại quy hoạch đất ở", True),
    ("Đất ở đô thị lâu dài, sổ hồng riêng", True),
])
def test_tho_cu_lan_7(text, want):
    from app.services import listing_check as lc
    assert ("residential" in {c["type"] for c in lc.extract(text)}) is want


@pytest.mark.parametrize("text,typ,want", [
    # Lần 9 (29/10/2026): lỗi lần 8 trên nhãn Claude (ghi nhầm là nhãn người tới 8/11/2026; 30 tin Facebook — nay là tập phát triển) — và câu gần giống.
    ("Sổ hồng, hiện trạng đất CLN, quy hoạch đất ở ONT", "residential", False),
    ("Sổ có sẵn QH full ONT", "residential", False),
    ("Sổ hồng đất ở ODT + CLN, quy hoạch thổ cư", "residential", True),
    ("100m2 ONT + 581,5m2 SKC", "residential", True),
    ("Tho 150+ cay lau nam", "residential", True),
    ("DT: 5m x 22.7m thổ 100%", "residential", True),
    ("Cách ngã 4 Phước Lộc Thọ 300m", "residential", False),
    ("Đất có địa thế đẹp, bằng phẳng, cao thoáng, vuông vắn", "high_ground", True),
    ("Đất mặt tiền nhựa, mặt bằng cao xây nhà ngay", "high_ground", True),
    ("Mặt bằng đất thấp hơn đường chính", "high_ground", False),
    ("Không gian thoáng mát, view đẹp", "high_ground", False),
    ("Nền kế bên bến đò chợ Tắc Ráng", "near_river", True),
    ("gần trường học, qua sông là tới chợ", "near_river", True),
    ("Đường đi qua sông Hồng rất đẹp", "near_river", False),
    ("Đất 2 mặt tiền, ra biển và các dự án Novaworld, Safari chỉ 7km", "near_sea", True),
    ("Gần Đường Liên Huyện Ra Biển Hòa Thắng, Liền kề KDL Bàu Trắng, đường đi Safari", "near_sea", False),
])
def test_loi_lan_8(text, typ, want):
    from app.services import listing_check as lc
    assert (typ in {c["type"] for c in lc.extract(text)}) is want


@pytest.mark.parametrize("text,typ,want", [
    # Lần 11 (9/11/2026): lỗi lần 10 (nhãn người không độc lập — nay là tập phát triển) + hai lỗi đã biết từ lần 9.
    ("Khu vực cao ráo ko bao giờ ngập lụt", "no_flood", True),
    ("Khu này cao ráo, không lụt", "no_flood", True),
    ("Đất k ngập, xây ở ngay", "no_flood", True),
    ("Hông bao giờ ngập nha", "no_flood", True),
    ("Chưa từng lụt dù mưa lớn", "no_flood", True),
    ("Không ưng ý thì thôi", "no_flood", False),
    ("Mùa mưa ngập nhẹ", "no_flood", False),
    ("Diện tích 5x20 Full thổ", "residential", True),
    ("Nở hậu, tc 60m, sổ sẵn", "residential", True),
    ("Bán miếng đất ở Vĩnh Châu giá rẻ", "residential", False),
    ("Cách KDL Biển Cửa Việt 4Km", "near_sea", True),
    ("Biển số xe 75A, cách chợ 4km", "near_sea", False),
])
def test_loi_lan_10(text, typ, want):
    from app.services import listing_check as lc
    assert (typ in {c["type"] for c in lc.extract(text)}) is want


@pytest.mark.parametrize("text,typ,want", [
    # Sau lần 11 (10/11/2026) theo review PR #9 — sửa cho LẦN SAU, không chấm lại lần 11.
    ("Không cam kết ko ngập", "no_flood", False),
    ("Không đảm bảo không lụt, khách tự xem", "no_flood", False),
    ("Không cam kết thổ cư", "residential", False),
    ("Khu vực cao ráo ko bao giờ ngập lụt", "no_flood", True),
    ("Cách KDL Biển Cửa Việt, đường vào rộng 4m", "near_sea", False),
    ("Cách KDL Biển Cửa Việt 4Km", "near_sea", True),
    ("Cách bãi tắm 4ph", "near_sea", True),
    ("Mảnh đất ở 60m², còn lại đất trồng cây lâu năm", "residential", True),
    ("Bán mảnh đất ở đô thị sổ riêng", "residential", True),
    ("Bán miếng đất ở Vĩnh Châu giá rẻ", "residential", False),
])
def test_loi_review_pr9(text, typ, want):
    from app.services import listing_check as lc
    assert (typ in {c["type"] for c in lc.extract(text)}) is want


def test_tin_mau_trang_dau_tach_du_5_loai_va_thua_mau_duoc_ham_nong():
    """Luồng chính trang đầu (29/10/2026): tin mẫu frontend/lib/demo.ts phải ra đủ 5 câu để minh hoạ Khớp/Mâu thuẫn/
    Không đủ dữ liệu; thửa mẫu phải là DEMO_PLOTS[0] (radar + U-Net hâm mỗi 6 giờ) và nằm trong ô mặc định Keep warm."""
    import os
    import re
    from app.services import demo_plots, listing_check as lc
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    src = open(os.path.join(root, "frontend", "lib", "demo.ts"), encoding="utf-8").read()
    text = re.search(r'DEMO_LISTING =\s*"([^"]+)"', src).group(1)
    assert text == demo_plots.DEMO_LISTING        # backend nhận ra tin mẫu để không lưu dấu vân tay (listing_print)
    assert sorted({c["type"] for c in lc.extract(text)}) == ["flat", "high_ground", "near_river", "no_flood", "residential"]
    lat, lon = (float(x) for x in re.search(r"DEMO_PLOT = \{ lat: ([\d.]+), lon: ([\d.]+)", src).groups())
    assert (lat, lon) == demo_plots.DEMO_PLOTS[0][:2]
    warm = open(os.path.join(root, ".github", "workflows", "keepwarm.yml"), encoding="utf-8").read()
    assert f"{lat},{lon}" in warm


def test_cau_khong_khang_dinh_gi_thi_khong_bat_bua():
    from app.services import listing_check as lc
    assert lc.extract("Liên hệ chính chủ, giá thương lượng, xem đất thứ Bảy.") == []


def test_doi_chieu_khong_ngap_voi_lich_su_nuoc_radar():
    from app.services import listing_check as lc
    wet = {"water": {"n_events": 3, "first": "2017-01-11", "n_scenes": 300,
                     "events": [{"start": "2019-11-02"}, {"start": "2020-10-10"}, {"start": "2025-11-01"}]}}
    v, msg, src = lc.judge("no_flood", wet)
    assert v == "contradicted" and "3 đợt" in msg and "2025-11-01" in msg and "Sentinel-1" in src
    dry = {"water": {"n_events": 0, "first": "2017-01-11", "n_scenes": 300, "events": []}}
    v, msg, _ = lc.judge("no_flood", dry)                       # 15/11/2026: radar 0 đợt KHÔNG còn là "khớp"
    assert v == "insufficient" and "CHƯA ĐỦ" in msg and "hàng xóm" in msg
    urb = {**dry, "urban": {"built_pct": 80.0, "note": "Khu đô thị — radar không thấy ngập giữa nhà cửa."}}
    v, msg, _ = lc.judge("no_flood", urb)                       # đô thị: lời giải thích đô thị vẫn đứng trước
    assert v == "insufficient" and msg.startswith("Khu đô thị")
    assert lc.judge("no_flood", {"water": None})[0] == "insufficient"       # chưa đọc radar → không đoán


def test_cao_rao_dua_tren_dia_hinh_va_nuoc():
    from app.services import listing_check as lc
    low = {"terrain": {"lower_than_pct": 80, "elevation_m": 3, "slope_deg": 0.5}, "water": None}
    assert lc.judge("high_ground", low)[0] == "contradicted"
    high = {"terrain": {"lower_than_pct": 10, "elevation_m": 40, "slope_deg": 2}, "water": {"n_events": 0}}
    assert lc.judge("high_ground", high)[0] == "consistent"
    mid = {"terrain": {"lower_than_pct": 50, "elevation_m": 10, "slope_deg": 1}, "water": None}
    assert lc.judge("high_ground", mid)[0] == "insufficient"


def test_loai_dat_phap_ly_va_nuoc_ngot_luon_noi_thang_la_khong_kiem_duoc():
    from app.services import listing_check as lc
    assert lc.judge("residential", {})[0] == "insufficient"
    assert lc.judge("fresh_water", {})[0] == "insufficient"


def test_api_kiem_tin_dang_khong_luu_noi_dung(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services import listing_check as lc, quota
    quota.reset()
    monkeypatch.setattr(lc, "evidence", lambda lat, lon, types: {"water": None, "terrain": {"lower_than_pct": 85,
                                                                  "elevation_m": 2, "slope_deg": 0.3}})
    with TestClient(app) as c:
        r = c.post("/api/listing/check", json={"text": TIN, "lat": 16.575, "lon": 107.495}).json()
        assert c.post("/api/listing/check", json={"text": "x" * 5001, "lat": 16.5, "lon": 107.5}).status_code == 422
    v = {x["type"]: x["verdict"] for x in r["claims"]}
    assert v["high_ground"] == "contradicted" and v["flat"] == "consistent" and v["residential"] == "insufficient"
    assert "không được lưu" in r["note"]


def test_luoi_song_kenh_tinh_tra_khoang_cach_khong_can_overpass(monkeypatch, tmp_path):
    """Mục 8 báo cáo 12/10/2026: Overpass không gọi được (Render) thì vẫn có khoảng cách tới sông từ lưới đóng gói."""
    import json as _json
    import numpy as np
    from app.services import listing_check as lc, osm, river_grid
    rows, cols, cell = 200, 200, 0.001
    grid = np.zeros((rows, cols), dtype=bool)
    grid[:, 120] = True                                   # một con kênh chạy bắc–nam ở kinh độ 105.1205
    p = tmp_path / "g.npz"
    meta = {"lat0": 10.0, "lon0": 105.0, "cell_deg": cell, "rows": rows, "cols": cols, "built": "2026-10-12"}
    np.savez_compressed(p, bits=np.packbits(grid, axis=None), meta=np.array(_json.dumps(meta)))
    monkeypatch.setattr(river_grid, "_PATH", str(p))
    monkeypatch.setattr(river_grid, "_g", None)
    monkeypatch.setattr(river_grid, "_missing", False)
    monkeypatch.setattr(osm, "_query", lambda q: (_ for _ in ()).throw(AssertionError("không được gọi Overpass")))
    km = lc._nearest_river_km(10.1, 105.1105)               # cách kênh 0,01° kinh độ ≈ 1,09 km
    assert 1.0 <= km <= 1.2
    assert lc._nearest_river_km(10.1, 105.02, radius_m=3000.0) == float("inf")   # ~11 km → ngoài 3 km
    assert river_grid.nearest_km(20.0, 105.1) is None       # ngoài lưới → để Overpass lo


# Kiểm A–Z 24/11/2026: khoảng cách GHI trong tin phải được so với số đo — "cách sông 50m" đo 430 m từng chấm KHỚP,
# "cách biển 2km" đo 12 km từng chỉ "không đủ dữ liệu".
@pytest.mark.parametrize("text,typ,km", [
    ("Đất cách biển 2km, cao ráo", "near_sea", 2.0), ("Cách sông 50m, mát mẻ", "near_river", 0.05),
    ("cách sông 1,2km", "near_river", 1.2), ("cách bãi tắm 1.200m", "near_sea", 1.2),
    ("Lô 500m2 cách kênh 300 mét", "near_river", 0.3), ("Cách KDL Biển Cửa Việt 4Km", "near_sea", 4.0),
    ("gần sông mát mẻ", "near_river", None), ("chỉ 5 phút ra biển", "near_sea", None),
])
def test_doc_khoang_cach_ghi_trong_tin(text, typ, km):
    from app.services import listing_check as lc
    quote = next(c["sentence"] for c in lc.extract(text) if c["type"] == typ)
    assert lc.stated_km(typ, quote) == km


@pytest.mark.parametrize("typ,quote,ev,verdict", [
    ("near_sea", "Đất cách biển 2km", {"coast_km": 12.0}, "contradicted"),
    ("near_sea", "Đất cách biển 2km", {"coast_km": 2.8}, "consistent"),
    ("near_sea", "Đất cách biển 2km", {"coast_km": 5.0}, "insufficient"),
    ("near_river", "Cách sông 50m", {"river_km": 0.43}, "insufficient"),     # OSM có thể thiếu kênh nhỏ → không chấm KHỚP
    ("near_river", "Cách sông 100m", {"river_km": 2.0}, "contradicted"),
    ("near_river", "Cách sông 300m", {"river_km": 0.43}, "consistent"),
    ("near_river", "gần sông", {"river_km": 0.43}, "consistent"),            # không ghi số → luật cũ giữ nguyên
])
def test_doi_chieu_khoang_cach_ghi_voi_so_do(typ, quote, ev, verdict):
    from app.services import listing_check as lc
    v, msg, _src = lc.judge(typ, ev, quote)
    assert v == verdict
    if lc.stated_km(typ, quote) is not None:
        assert msg.startswith("Tin ghi")


# Nâng cấp 24/11/2026: "nước ngọt / không nhiễm mặn" trước đây LUÔN "không đủ dữ liệu".
@pytest.mark.parametrize("ev,quote,verdict,co", [
    # 26/12/2026: trong vùng mặn và ≤ 25 km từ biển → "không nhiễm mặn" mâu thuẫn với bản đồ vùng mặn (Ba Tri 12 km)
    ({"coast_km": 12.4, "salinity_zone": "Đồng bằng sông Cửu Long"}, "đất không nhiễm mặn", "contradicted", "TRONG vùng xâm nhập mặn"),
    # rà mã PR #137: "nước ngọt" / "giếng khoan nước ngọt" có thể là nước ngầm thật → chỉ cần kiểm, không mâu thuẫn
    ({"coast_km": 12.4, "salinity_zone": "Đồng bằng sông Cửu Long"}, "có giếng khoan nước ngọt", "insufficient", "vùng xâm nhập mặn"),
    ({"coast_km": 40.0, "salinity_zone": "Đồng bằng sông Cửu Long"}, "không nhiễm mặn", "insufficient", "vùng xâm nhập mặn"),
    ({"coast_km": 54.4, "salinity_zone": None}, "nước ngọt quanh năm", "consistent", "Ngoài vùng xâm nhập mặn"),
    ({"coast_km": 8.0, "salinity_zone": None}, "nước ngọt quanh năm", "insufficient", "có thể lợ"),
    ({}, "nước ngọt quanh năm", "insufficient", "Chưa có số đo độ mặn"),
])
def test_nuoc_ngot_theo_vung_man_va_khoang_cach_bien(ev, quote, verdict, co):
    from app.services import listing_check as lc, reqlang
    reqlang.set_lang("vi")
    v, msg, _ = lc.judge("fresh_water", ev, quote)
    assert v == verdict and co in msg



def test_tin_ghi_xa_nhung_thuc_te_sat_song_khong_phai_khop():
    """Kiểm trên production 29/11/2026: 'cách sông 1km', sông/kênh gần nhất 130 m → từng chấm Khớp."""
    from app.services import listing_check as lc, reqlang
    reqlang.set_lang("vi")
    v, msg, _ = lc._judge_stated("near_river", 1.0, {"river_km": 0.13})
    assert v == "insufficient" and "GẦN HƠN NHIỀU" in msg
    assert lc._judge_stated("near_river", 1.0, {"river_km": 0.9})[0] == "consistent"
    assert lc._judge_stated("near_river", 0.05, {"river_km": 1.0})[0] == "contradicted"
    assert lc._judge_stated("near_sea", 10.0, {"coast_km": 1.5})[0] == "insufficient"
    assert lc._judge_stated("near_sea", 2.0, {"coast_km": 1.2})[0] == "consistent"
