"""A–Z 26/12/2026: cảnh báo do radar quét NỀN luôn tiếng Việt → nay lưu thêm bản tiếng Anh (tra từ sổ cặp tr) và trả khi ?lang=en."""
from __future__ import annotations

from types import SimpleNamespace

from app.services import reqlang
from app.services.textfix import alert_head, alert_rec


def test_so_cap_ghi_cau_tieng_anh_trong_luot_quet():
    reqlang.set_lang("vi")
    pairs = reqlang.collect_pairs()
    h = reqlang.tr("Nguy cơ ngập — mưa 120 mm", "Flood risk — 120 mm rain")
    assert h == "Nguy cơ ngập — mưa 120 mm"                 # lượt quét vẫn tiếng Việt như cũ
    assert pairs[h] == "Flood risk — 120 mm rain"


def test_ngoai_luot_quet_khong_ghi():
    import contextvars
    ctx = contextvars.Context()                              # ngữ cảnh mới: chưa bật sổ cặp
    assert ctx.run(lambda: reqlang._PAIRS.get()) is None


def test_api_tra_ban_tieng_anh_khi_co():
    a = SimpleNamespace(headline="Thửa A: Nguy cơ ngập", headline_en="Thửa A: Flood risk",
                        recommendation="Khơi rãnh", recommendation_en="Clear the drains")
    reqlang.set_lang("en")
    assert alert_head(a) == "Thửa A: Flood risk" and alert_rec(a) == "Clear the drains"
    reqlang.set_lang("vi")
    assert alert_head(a) == "Thửa A: Nguy cơ ngập" and alert_rec(a) == "Khơi rãnh"


def test_canh_bao_cu_chua_co_ban_tieng_anh_thi_giu_tieng_viet():
    a = SimpleNamespace(headline="Thửa A: Nguy cơ ngập", headline_en=None, recommendation="Khơi rãnh", recommendation_en=None)
    reqlang.set_lang("en")
    assert alert_head(a) == "Thửa A: Nguy cơ ngập" and alert_rec(a) == "Khơi rãnh"
    reqlang.set_lang("vi")
