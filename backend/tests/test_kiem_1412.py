"""Kiểm toàn bộ production 14/12/2026 (đăng nhập tài khoản người dùng, chỉ đọc) — các chỗ sai / lệch đã sửa:
  1. Phan Rang: dòng đầu sổ tay thửa "radar thấy nước phủ thửa 5 lần" ngay trên khối Lịch sử nước "2 lần trong mùa mưa lũ, không
     tính 3 lần ngoài mùa" → dòng đầu đếm theo mùa như khối đó, ngày viết kiểu Việt Nam.
  2. /hom-nay còn "Bảo Lộc… (Claude chọn): Thảm thực vật…" dù thửa đã bỏ nhãn → hiện tên thửa hiện tại (không sửa CSDL).
  3. Tin báo cấp tỉnh ghi "chưa nêu huyện" trong khi bài có nêu huyện (khác huyện của thửa)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.db import Alert, Plot, SessionLocal, User
from app.main import app


@pytest.fixture()
def dong_dau(monkeypatch):
    from app.services import cache_store, passport, reqlang, water_history
    reqlang.set_lang("vi")
    monkeypatch.setattr(passport, "history", lambda lat, lon, years=10: {})
    monkeypatch.setattr(passport, "terrain", lambda lat, lon: None)
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda k, v, ttl_seconds: None)

    def build(ws):
        monkeypatch.setattr(water_history, "summary", lambda lat, lon: dict(ws))
        return passport.build(11.56, 108.93)["headline"]
    return build


BASE = {"cached": True, "available": True, "first": "2017-01-03", "last": "2026-12-01"}


def test_dong_dau_dem_theo_mua_nhu_khoi_lich_su_nuoc(dong_dau):
    head = dong_dau({**BASE, "n_events": 5, "n_in": 2, "n_out": 3, "last_event": "2026-11-02", "last_in_event": "2026-09-23"})
    assert "thấy nước phủ thửa 2 lần trong mùa mưa lũ từ 2017, gần nhất 23/9/2026 (không tính 3 lần ngoài mùa mưa)" in head
    assert "5 lần" not in head and "2026-09-23" not in head


def test_chi_co_dot_ngoai_mua_thi_noi_chua_thay_trong_mua(dong_dau):
    head = dong_dau({**BASE, "n_events": 2, "n_in": 0, "n_out": 2, "last_event": "2025-03-01", "last_in_event": None})
    assert "chưa thấy nước phủ thửa trong mùa mưa lũ từ 2017 (không tính 2 lần ngoài mùa mưa)" in head


def test_chua_tach_mua_thi_giu_tong_so_dot_ngay_kieu_viet(dong_dau):
    head = dong_dau({**BASE, "n_events": 5, "last_event": "2025-10-01"})
    assert "thấy nước phủ thửa 5 lần từ 2017, gần nhất 1/10/2025" in head


def test_khoa_dem_ho_so_da_tang_de_dong_dau_moi_hien_ngay():
    """v1.16.0 lên production vẫn ghi "5 lần … 2025-10-01" — hồ sơ thửa lưu đệm 30 ngày theo _CACHE_V; đổi câu thì phải tăng khoá."""
    from app.services import passport
    assert passport._CACHE_V >= 5


def test_nhat_ky_hien_ten_thua_hien_tai_khong_con_nhan_claude():
    from app.services import plot_journal
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": "kiem1412@example.com", "password": "RuongLua#2026x", "name": "A"})
    assert r.status_code == 201, r.text
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with SessionLocal() as s:
        uid = s.query(User).filter(User.email == "kiem1412@example.com").one().id
        p = Plot(user_id=uid, name="Bảo Lộc, Lâm Đồng — cao nguyên, đồi dốc", lat=11.548, lon=107.8077, grade="A", score=100)
        s.add(p)
        s.commit()
        for head in ("Bảo Lộc, Lâm Đồng — cao nguyên, đồi dốc (Claude chọn): Thảm thực vật suy giảm rõ rệt",
                     "Tên khác hẳn: Bê tông hoá tăng"):
            s.add(Alert(user_id=uid, plot_id=p.id, module_id="vegetation", risk_level="warning", headline=head,
                        recommendation="r", created_at=now - timedelta(hours=1)))
        s.commit()
        ev = plot_journal._db_events(s, uid, p, now - timedelta(days=2))
    texts = [e["text"] for e in ev if e["kind"] == "alert"]
    assert "Bảo Lộc, Lâm Đồng — cao nguyên, đồi dốc: Thảm thực vật suy giảm rõ rệt" in texts
    assert "Tên khác hẳn: Bê tông hoá tăng" in texts                     # tên cũ khác hẳn — không đoán, giữ nguyên
    assert not any("Claude chọn" in t for t in texts)
