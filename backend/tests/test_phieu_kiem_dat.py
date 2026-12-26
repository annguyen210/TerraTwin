"""v1.47.0: phiếu kiểm đất 30 giây — kết luận trước, cờ có nguồn, khoảng giá để trả giá. Không phải lời khuyên mua."""
from __future__ import annotations

from app.services import land_card, reqlang

Q = [8e6, 9e6, 10e6, 12e6, 15e6, 18e6, 20e6]          # P5…P95 đồng/m²


def _price(ppm2, pct, verdict, area=100.0, **kw):
    return {"available": True, "ppm2": ppm2, "percentile": pct, "verdict": verdict, "q": Q, "place": "Ba Tri", "n": 120,
            "read": {"area_m2": area}, "message": "giá", "source": "tin rao", **kw}


def test_co_do_khi_dia_danh_lech_va_ngap_bi_bac():
    reqlang.set_lang("vi")
    r = {"claims": [{"type": "location", "verdict": "contradicted", "evidence": "Tin ghi huyện X, thửa ở huyện Y", "source": "geo"},
                    {"type": "no_flood", "sentence": "không bao giờ ngập", "verdict": "contradicted", "evidence": "4 đợt", "source": "S1"}],
         "counts": {"consistent": 0, "contradicted": 2, "insufficient": 0}, "price": _price(25e6, 96, "very_high")}
    c = land_card.build(r)
    assert c["signal"] == "stop" and c["title"].startswith("Dừng lại")
    assert [f["level"] for f in c["flags"]][:2] == ["red", "red"]            # đỏ xếp trước
    assert c["coverage"] == {"checked": 2, "total": 2, "pct": 100}


def test_tra_gia_khi_gia_rao_cao_hon_p75():
    reqlang.set_lang("vi")
    flags = [land_card._flag("paper", "amber", "Giấy tay", "")]
    n = land_card.negotiate(_price(20e6, 90, "high"), flags)
    assert n["stance"] == "negotiate" and n["anchor_total"] == 12e6 * 100
    assert n["range_total"] == [10e6 * 100, 15e6 * 100] and n["reasons"] == ["Giấy tay"]
    assert "trung vị 12 triệu/m²" in n["message"] and "~40%" in n["message"]


def test_re_bat_thuong_khong_goi_y_tra_gia():
    n = land_card.negotiate(_price(7e6, 3, "very_low"), [])
    assert n["stance"] == "too_cheap" and "tìm lý do" in n["message"]


def test_khong_co_co_van_noi_do_phu():
    reqlang.set_lang("vi")
    r = {"claims": [{"type": "residential", "verdict": "insufficient", "evidence": "", "source": ""}],
         "counts": {"consistent": 0, "contradicted": 0, "insufficient": 1}, "price": {"available": False}}
    c = land_card.build(r)
    assert c["signal"] == "check"                        # thổ cư không kiểm được → cờ vàng quy hoạch
    assert c["coverage"]["checked"] == 0 and "0/1" in c["subtitle"]


def test_khong_so_duoc_gia_thi_khong_tra_gia():
    assert land_card.negotiate({"available": False}, []) is None
