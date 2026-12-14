"""Kiểm 20/11/2026 (ann953201, tab Canh đất): cảnh báo CŨ lưu "cách 1.99 km ((không tên))" — sửa lúc đọc ra.
v1.20 (14/12/2026): cả câu tiếng Việt dùng số kiểu Việt (textfix.vi_text) — không chỉ đoạn "cách … km"."""
from app.services import reqlang
from app.services.textfix import alert_text


def test_canh_bao_cu_hien_dung():
    reqlang.set_lang("vi")
    s = ("Hội An, Đà Nẵng — ven sông Thu Bồn: Có khu khai thác/công nghiệp cách 1.99 km ((không tên)) — "
         "độ dốc 0.4°, mưa dự báo 7 ngày tới 146.8 mm")
    out = alert_text(s)
    assert "cách 1,99 km (chưa có tên)" in out and "((" not in out
    assert "độ dốc 0,4°" in out and "146,8 mm" in out                 # v1.20: cả câu dấu phẩy thập phân


def test_khong_dung_cau_khong_co_so_thap_phan():
    reqlang.set_lang("vi")
    for s in (None, "", "Gần nhất khu công nghiệp cách 3,2 km (KCN Đình Vũ)", "Toạ độ 20.9716, 106.2834"):
        assert alert_text(s) == s
    assert alert_text("Cảnh báo hạn: chỉ số 72.5") == "Cảnh báo hạn: chỉ số 72,5"


def test_tieng_anh_giu_dau_cham():
    reqlang.set_lang("en")
    try:
        assert alert_text("Drought warning: index 72.5, rain 146.8 mm") == "Drought warning: index 72.5, rain 146.8 mm"
    finally:
        reqlang.set_lang("vi")
