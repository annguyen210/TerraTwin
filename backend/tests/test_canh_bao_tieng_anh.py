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


def test_xong_luot_quet_thi_ngung_ghi():
    """Rà mã PR #138: sau stop_pairs(), tr() trong CÙNG ngữ cảnh không được ghi tiếp vào sổ cũ."""
    reqlang.set_lang("vi")
    pairs = reqlang.collect_pairs()
    reqlang.tr("Trong lượt", "In sweep")
    reqlang.stop_pairs()
    reqlang.tr("Ngoài lượt", "Outside sweep")
    assert "Trong lượt" in pairs and "Ngoài lượt" not in pairs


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


def test_gather_chep_so_cap_sang_luong_con():
    """Rà mã PR #138: mô-đun chạy trong luồng con của jobs.gather — sổ cặp phải theo sang, không chỉ ngôn ngữ."""
    from app.services import jobs
    reqlang.set_lang("vi")
    pairs = reqlang.collect_pairs()
    try:
        jobs.gather([lambda: reqlang.tr("Khô hạn nặng", "Severe drought")])
        assert pairs.get("Khô hạn nặng") == "Severe drought"
    finally:
        reqlang.stop_pairs()
    assert reqlang.cur_pairs() is None


def test_tieu_de_con_hieu_luc_co_ban_tieng_anh():
    from app.services import alert_current
    p = SimpleNamespace(name="Thửa A", alert_state="")
    m = SimpleNamespace(id="drought", risk_level="warning", headline="Khô hạn nặng")
    alert_current.record_sweep(p, [m], pairs={"Khô hạn nặng": "Severe drought"})
    a = SimpleNamespace(module_id="drought", created_at=alert_current._now(), risk_level="warning",
                        headline="Thửa A: Khô hạn nặng", headline_en="Thửa A: Severe drought")
    reqlang.set_lang("en")
    assert alert_current.evaluate(a, p)["headline"] == "Thửa A: Severe drought"
    reqlang.set_lang("vi")
    assert alert_current.evaluate(a, p)["headline"] == "Thửa A: Khô hạn nặng"


def test_ban_tieng_anh_cung_qua_alert_text():
    a = SimpleNamespace(headline="((không tên)): Ngập", headline_en="((unnamed)): Flood", recommendation="", recommendation_en=None)
    reqlang.set_lang("en")
    assert alert_head(a) == "(unnamed): Flood"
    reqlang.set_lang("vi")
