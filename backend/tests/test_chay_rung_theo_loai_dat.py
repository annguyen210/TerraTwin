"""Kiểm như người dùng 26/12/2026: "7 ngày tới: cần để ý — cảnh báo nguy cơ cháy rừng" ở giữa thị trấn Ba Tri và ruộng lúa.
Chỉ số cháy chỉ đọc thời tiết → phải lọc theo loại đất quanh điểm (WorldCover) trước khi chấm."""
from __future__ import annotations

import pytest

from app.modules import group_a
from app.modules.registry import get_module
from app.schemas import Location
from app.services import hazard, reqlang, water_history

BA_TRI = Location(lat=10.04427, lon=106.5902)
TUE_TINH = Location(lat=20.9716, lon=106.2834)
LAM_HA = Location(lat=11.7536, lon=108.2190)


def _khong_doc_thoi_tiet(*a, **k):
    raise AssertionError("không áp dụng thì không được đọc chuỗi thời tiết")


def test_khu_nha_cua_khong_cham_chay_rung(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(group_a, "_built_up", lambda loc: 97.9)          # conftest tắt _built_up cho mọi bài — bật lại ở đây
    monkeypatch.setattr(hazard, "module_series", _khong_doc_thoi_tiet)
    a = get_module("wildfire").assess(BA_TRI)
    assert a.status == "out_of_scope" and a.risk_level == "unknown" and not a.is_real
    assert a.headline.startswith("Không áp dụng — khu nhà cửa")


def test_ruong_lua_khong_cham_chay_rung(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(group_a, "_fire_fuel", lambda loc: (5.0, 40))
    monkeypatch.setattr(hazard, "module_series", _khong_doc_thoi_tiet)
    a = get_module("wildfire").assess(TUE_TINH)
    assert a.status == "out_of_scope" and not a.is_real
    assert "ruộng" in a.headline and "5%" in a.headline


def test_vuon_cay_van_cham_chay_rung(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(group_a, "_fire_fuel", lambda loc: (76.0, 10))
    called = {}
    def _series(mid, lat, lon):
        called["ok"] = True
        raise RuntimeError("dừng sau khi qua bộ lọc")
    monkeypatch.setattr(hazard, "module_series", _series)
    try:
        get_module("wildfire").assess(LAM_HA)
    except RuntimeError:
        pass
    assert called.get("ok"), "có rừng/vườn cây thì phải chấm chỉ số cháy"


@pytest.mark.doc_worldcover_that
def test_vat_lieu_chay_doc_tu_khung_worldcover(monkeypatch):
    """Đọc đúng % rừng + cây bụi + cỏ + rừng ngập mặn; FAIL-OPEN khi không đọc được WorldCover."""
    monkeypatch.setattr(water_history, "_frame_pct", lambda lat, lon: {40: 86.0, 50: 9.0, 10: 3.0, 30: 2.0})
    assert group_a._fire_fuel(TUE_TINH) == (5.0, 40)
    monkeypatch.setattr(water_history, "_frame_pct", lambda lat, lon: None)
    assert group_a._fire_fuel(LAM_HA) is None
