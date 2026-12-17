"""v1.29.0 (đợt G6) — "Giá này có hợp lý không?": đọc giá + diện tích trong chữ tin rao, so với giá rao đất cùng cỡ cùng huyện
(data/price_reference.json, ops/price_reference.py từ 153 291 tin đất thật 6–9/2025)."""
import pytest

from app.services import buy_steps, demo_plots, price_ref, reqlang

TUE_TINH = (20.9716, 106.2834)        # thửa mẫu trang đầu — huyện Cẩm Giàng (cũ), Hải Dương
SIA = (16.5918, 107.5048)             # ca thật Sịa — huyện Quảng Điền (cũ), Thừa Thiên Huế


@pytest.fixture(autouse=True)
def _vi():
    reqlang.set_lang("vi")
    yield
    reqlang.set_lang("vi")


@pytest.mark.parametrize("text,price,area,ppm2", [
    ("Bán đất 120m2 giá 2,5 tỷ thổ cư 60m2", 2.5e9, 120, 2.5e9 / 120),          # "thổ cư 60m2" là phần, không phải tổng
    ("Đất 5x20 giá chỉ 850 triệu", 8.5e8, 100, 8.5e6),
    ("Lô 100 m², 18tr/m2", None, 100, 1.8e7),
    ("giá 2 tỷ 5, DT 125m2", 2.5e9, 125, 2e7),                                   # "2 tỷ 5" = 2,5 tỷ
    ("giá 2 tỷ 500 triệu 120m2", 2.5e9, 120, 2.5e9 / 120),
    ("đất vườn 2,2ha giá 2,2 tỷ", 2.2e9, 22000, 1e5),
    ("Giá: 1.250.000.000đ, diện tích 100 m2", 1.25e9, 100, 1.25e7),
    ("đất 1,250 tỷ 90m2", 1.25e9, 90, 1.25e9 / 90),                             # trước "tỷ" dấu phẩy là thập phân
    ("3 tỷ 120m2 đường 5m", 3e9, 120, 2.5e7),                                    # "120" là diện tích, không phải "3 tỷ 120 triệu"
    ("không bao giờ ngập lụt chỉ 5tr/m2", None, None, 5e6),
    # rà mã PR #112: có chữ "triệu" thì số đuôi là triệu — 2 tỷ 5 triệu = 2,005 tỷ, không phải 2,5 tỷ
    ("giá 2 tỷ 5 triệu, 100m2", 2.005e9, 100, 2.005e7),
    # rà mã PR #112: giá thuê theo m² không phải giá bán — bỏ qua, lấy cụm bán phía sau
    ("cho thuê 5tr/m2/tháng hoặc bán 30tr/m2, lô 100m2", None, 100, 3e7),
])
def test_doc_gia_va_dien_tich(text, price, area, ppm2):
    r = price_ref.parse(text)
    assert r["price_vnd"] == price
    assert r["area_m2"] == area
    assert r["ppm2"] == pytest.approx(ppm2)


@pytest.mark.parametrize("text", ["cho thuê 5tr/tháng 100m2", "nhà 4 tầng", "Giá thương lượng, liên hệ chính chủ", ""])
def test_khong_doc_duoc_thi_khong_so(text):
    r = price_ref.compare(text, *TUE_TINH)
    assert r["available"] is False and r["verdict"] == "unread"


def test_tin_mau_re_bat_thuong_o_cam_giang():
    r = price_ref.compare(demo_plots.DEMO_LISTING, *TUE_TINH)         # 1,9 tỷ / 250 m² = 7,6 triệu/m²
    assert r["available"] and r["verdict"] == "very_low" and r["level"] == "district" and r["place"] == "Cẩm Giàng"
    assert r["percentile"] < 10 and r["n"] >= 20
    assert "7,6 triệu/m²" in r["message"] and "thấp hơn khoảng 95%" in r["message"] and "trung vị 18,5 triệu/m²" in r["message"]
    assert "CC BY-NC" in r["note"] and "không phải giá mua bán thật" in r["note"]


def test_ca_sia_gia_binh_thuong():
    r = price_ref.compare("không bao giờ ngập lụt chỉ 5tr/m2", *SIA)
    assert r["verdict"] == "typical" and r["place"] == "Quảng Điền" and r["assumed_note"]   # tin không ghi diện tích


def test_the_gia_quanh_day():
    d = price_ref.at(*TUE_TINH)
    assert d["available"] and d["bands"][0]["band"] == "nho" and d["bands"][0]["median"] == "18,5 triệu/m²"
    assert price_ref.at(10.0, 109.6)["available"] is False             # ngoài khơi — không thuộc huyện nào


def test_tieng_anh():
    reqlang.set_lang("en")
    r = price_ref.compare(demo_plots.DEMO_LISTING, *TUE_TINH)
    assert "7.6 million VND/m²" in r["message"] and "lower than about 95%" in r["message"]


def test_bang_gia_dung_quy_tac():
    tb = price_ref.table()
    m = tb["meta"]
    assert m["n_listings"] == 153291 and m["min_n"] == 20 and m["quantiles"] == [5, 10, 25, 50, 75, 90, 95]
    for grp in list(tb["districts"].values()) + list(tb["provinces"].values()):
        for s in grp["bands"].values():
            assert s["n"] >= 20 and s["q"] == sorted(s["q"])


def test_gia_re_them_buoc_hoi_vi_sao_re_truoc_khi_dat_coc():
    ids = [s["id"] for s in buy_steps.plan(set(), price_low=True)["steps"]]
    assert "hoi_vi_sao_re" in ids and ids.index("hoi_vi_sao_re") < ids.index("dat_coc")
    assert "hoi_vi_sao_re" not in [s["id"] for s in buy_steps.plan(set())["steps"]]


def test_kiem_tin_tra_khoi_gia():
    from app.services import listing_check
    r = listing_check.check(demo_plots.DEMO_LISTING, *TUE_TINH)
    assert r["price"]["verdict"] == "very_low"
    assert "hoi_vi_sao_re" in [s["id"] for s in r["buy_steps"]["steps"]]
