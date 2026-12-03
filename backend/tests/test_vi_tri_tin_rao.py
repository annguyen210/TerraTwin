"""Câu "vị trí" trong tin rao (services/listing_place.py): địa danh tin ghi có chứa thửa đang kiểm không — thận trọng."""
from __future__ import annotations

import pytest

from app.services import listing_place as lp

TUE_TINH = (20.9716, 106.2834)        # Cẩm Giàng, Hải Dương cũ → Hải Phòng (sáp nhập 1/7/2025)
QUANG_DIEN = (16.58, 107.50)          # Quảng Điền, Thừa Thiên Huế → Huế


@pytest.mark.parametrize("text,want", [
    ("Bán đất huyện Quảng Điền, tỉnh Thừa Thiên Huế", [("district", "Quảng Điền"), ("province", "Thừa Thiên Huế")]),
    ("Đất đẹp tại TP Hồ Chí Minh", [("province", "TP Hồ Chí Minh")]),
    ("Lô đất Huyện Cẩm Giàng Sổ đỏ chính chủ", [("district", "Cẩm Giàng")]),     # dừng đúng ở tên huyện
    ("Đất gần chợ Châu Thành, cao ráo", []),                                      # không tiền tố → không nhận (dễ trùng)
    ("đất gần chợ, không ngập", []),
])
def test_nhan_dia_danh_co_tien_to(text, want):
    assert [(m["level"], m["name"]) for m in lp.mentions(text)] == want


def test_khop_va_mau_thuan():
    assert lp.judge("Bán đất huyện Quảng Điền, tỉnh Thừa Thiên Huế", *QUANG_DIEN)["verdict"] == "consistent"
    bad = lp.judge("Bán đất huyện Quảng Điền, tỉnh Thừa Thiên Huế", *TUE_TINH)
    assert bad["verdict"] == "contradicted" and "Hải Dương" in bad["evidence"] and "Hải Phòng" in bad["evidence"]
    assert lp.judge("đất không ngập", *TUE_TINH) is None


def test_sap_nhap_2025_ca_ten_cu_lan_ten_moi_deu_dung():
    for text in ("Đất tỉnh Hải Dương", "Đất tỉnh Hải Phòng", "Lô đất huyện Cẩm Giàng"):
        assert lp.judge(text, *TUE_TINH)["verdict"] == "consistent", text
    assert lp.judge("Đất tỉnh Huế", *QUANG_DIEN)["verdict"] == "consistent"
    assert len(set(lp.MERGE_2025)) == 63 and len(set(lp.MERGE_2025.values())) == 34


def test_huyen_trung_ten_khop_neu_bat_ky_huyen_cung_ten_chua_thua():
    # 10 huyện "Châu Thành" — thửa ở Hải Dương không nằm trong huyện nào → mâu thuẫn; còn tên trùng không làm nhầm "khớp"
    assert lp.judge("Bán đất huyện Châu Thành", *TUE_TINH)["verdict"] == "contradicted"


def test_sat_ranh_thi_khong_ket_luan(monkeypatch):
    monkeypatch.setattr(lp, "BORDER_KM", 500.0)          # mọi huyện đều "sát ranh" → không được nói mâu thuẫn
    assert lp.judge("Bán đất huyện Quảng Điền", *TUE_TINH)["verdict"] == "insufficient"


def test_vao_bo_kiem_tin_rao_va_dung_dau_tieu_de(monkeypatch):
    from app.services import listing_check as lc
    monkeypatch.setattr(lc, "evidence", lambda lat, lon, types: {})
    r = lc.check("Bán đất huyện Quảng Điền, Thừa Thiên Huế. Đất cao ráo không bao giờ ngập.", *TUE_TINH)
    assert r["claims"][0]["type"] == "location" and r["claims"][0]["verdict"] == "contradicted"
    assert r["headline"]["level"] == "bad" and r["headline"]["text"].startswith("Tin ghi")
    assert r["counts"]["contradicted"] >= 1
