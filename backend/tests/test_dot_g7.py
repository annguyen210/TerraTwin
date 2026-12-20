"""v1.32.0 (đợt G7) — CRF đọc tin rao (phần tách từ / đọc số / tự mâu thuẫn), khu vực thay thế (gợi ý theo nội dung),
độ "nổ" lời rao (phân tích cảm xúc theo từ điển)."""
import pytest

from app.services import alternatives, demo_plots, listing_fields as LF, listing_hype, reqlang

TUE_TINH = (20.9716, 106.2834)


@pytest.fixture(autouse=True)
def _vi():
    reqlang.set_lang("vi")
    yield
    reqlang.set_lang("vi")


def test_tach_tu_giu_m2_va_tach_ty():
    assert LF.tokenize("Lô 63,3m2 giá 2tỷ950tr") == ["Lô", "63,3", "m²", "giá", "2", "tỷ", "950", "tr"]
    assert LF.tokenize("5x20") == ["5", "x", "20"]


@pytest.mark.parametrize("toks,want", [
    (["2", "tỷ", "950", "tr"], 2.95e9), (["2", "tỷ", "5"], 2.5e9), (["2", "tỷ", "5", "triệu"], 2.005e9),
    (["850", "triệu"], 8.5e8), (["2", "tỷ", "1,5", "km"], 2e9),
])
def test_doc_cum_tien(toks, want):
    assert LF.price_of(toks) == pytest.approx(want)


def test_so_kieu_viet():
    assert LF.num_values("63,3") == (63.3,)
    assert LF.num_values("1.200") == (1.2, 1200.0)
    assert LF.num_values("2.500.000") == (2500000.0,)


def test_gia_tri_dien_tich_ha_va_hang_nghin():
    # rà mã PR #114: "2 ha" → 20 000 m²; "1.200 m²" → 1 200
    assert LF._span_value(["vườn", "2", "ha"], [1], "AREA") == 20_000
    assert LF._span_value(["lô", "1.200", "m²"], [1], "AREA") == 1200
    assert LF._span_value(["lô", "63,3", "m²"], [1], "AREA") == 63.3
    assert LF._span_value(["ngang", "1.5", "m"], [1], "FRONT") == 1.5


def test_tin_tu_mau_thuan_ngang_nhan_sau():
    c = LF.consistency({"AREA": {"value": 120.0}, "FRONT": {"value": 5.0}, "DEPTH": {"value": 20.0}})
    assert c and "lệch 20 m²" in c[0]["text"]
    assert LF.consistency({"AREA": {"value": 100.0}, "FRONT": {"value": 5.0}, "DEPTH": {"value": 20.0}}) == []


def test_crf_doc_gia_dung_ngu_canh_va_bat_tu_mau_thuan():
    pytest.importorskip("pycrfsuite")
    f = LF.read("Hạ giá 500tr bán gấp. Lô đất mặt tiền đường Nguyễn Thị Tươi. Diện tích 63,3m2 ngang 6,3m thổ cư 60m2. "
                "Giá ngộp 2tỷ950tr.")
    assert f["fields"]["PRICE"]["value"] == pytest.approx(2.95e9)        # luật cũ đọc nhầm "hạ giá 500tr"
    assert f["fields"]["AREA"]["value"] == pytest.approx(63.3)
    g = LF.read("Bán đất ngang 5m dài 20m, diện tích 120m2, đường 6m, giá 2,5 tỷ")
    assert g["checks"] and "lệch 20 m²" in g["checks"][0]["text"]
    assert LF.read("Lô 5x20 diện tích 100m2 giá 2 tỷ")["checks"] == []
    assert "DIR" not in LF.passed_fields()                                 # hướng trượt ngưỡng → không hiện


def test_chua_co_mo_hinh_thi_khong_doc(monkeypatch):
    monkeypatch.setattr(LF, "ML", "/khong/co/tep")
    LF._tagger.cache_clear()
    try:
        assert LF.read("Lô 5x20 giá 2 tỷ") is None
    finally:
        LF._tagger.cache_clear()


def test_khu_vuc_thay_the_cung_tam_gia_it_nuoc_hon():
    r = alternatives.suggest(*TUE_TINH, ppm2=7.6e6, plot_wet=True)
    assert r["available"] and 1 <= len(r["items"]) <= 3 and "thửa" in r["here"]
    for it in r["items"]:
        assert it["km"] <= alternatives.RADIUS_KM and abs(it["median_m"] - 18.5) / 18.5 <= alternatives.PRICE_BAND
        assert it["radar_wet"] < it["radar_points"] and "triệu/m²" in it["text"]
    assert "không phải cả huyện không bao giờ ngập" in r["note"]


def test_khu_vuc_thay_the_ngoai_khoi_khong_co():
    r = alternatives.suggest(10.0, 109.6)
    assert r["available"] is False and r["items"] == []


def test_do_no_loi_rao():
    calm = listing_hype.assess("Bán lô đất 120m2 tại xã Tân Phú, sổ đỏ chính chủ, đường bê tông 4m, cách chợ 500m, giá 1,2 tỷ, "
                               "có thương lượng cho khách thiện chí.")
    loud = listing_hype.assess("SIÊU PHẨM ĐẤT VÀNG!!! Cơ hội vàng đầu tư sinh lời x2, giá sốc chỉ còn 1 lô, chốt nhanh kẻo lỡ!!! "
                               "Cam kết sổ đỏ chính chủ 🔥🔥")
    assert calm["level"] == "low" and loud["level"] == "high"
    assert "99%" in loud["message"] and "100%" not in loud["message"]
    assert "gia soc" in loud["phrases"] and "không phải bằng chứng" in loud["note"]
    assert listing_hype.assess("đất đẹp") is None                       # quá ngắn để so


def test_tho_cu_100_khong_phai_cuong_dieu():
    assert listing_hype.measure("Đất thổ cư 100% sổ riêng")["hype"] == []
    assert listing_hype.assess(demo_plots.DEMO_LISTING)["level"] == "low"


def test_kiem_tin_tra_khoi_moi():
    from app.services import listing_check
    r = listing_check.check(demo_plots.DEMO_LISTING, *TUE_TINH)
    assert r["hype"]["level"] == "low"
    # máy kiểm chưa có lịch sử radar của thửa → chưa biết thửa từng ngập; huyện có 0/2 điểm đo thấy nước → không có nơi "ít nước
    # hơn" để gợi ý (đúng). Trên production radar thấy 5 đợt → plot_wet → có gợi ý (bài trên).
    assert r["alternatives"] is not None and r["alternatives"]["items"] == []
    assert "fields" in r
