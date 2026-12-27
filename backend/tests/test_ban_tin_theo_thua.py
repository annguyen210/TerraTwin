"""v1.51.0 — bản tin sáng theo từng thửa: việc cần làm hôm nay, xếp theo ưu tiên công khai; email chỉ khi đã xác thực."""
from __future__ import annotations

from types import SimpleNamespace as NS

from app.services import brief_plan as bp, reqlang


def _rows(p0, p1=0.0):
    from datetime import date, timedelta
    return [{"date": (date(2026, 12, 27) + timedelta(days=i)).isoformat(), "precip": (p0 if i == 0 else p1 if i == 1 else 0.0),
             "et0": 3.0, "tmax": 30.0} for i in range(7)]


def test_muc_xep_theo_uu_tien_va_mua_lon(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(bp, "_weather", lambda lat, lon: _rows(40.0, 30.0))
    p = NS(id=1, name="Ruộng A", lat=10.0, lon=106.0)
    items = bp.plot_items(None, 1, p, {1: [{"level": "danger", "headline": "Ruộng A: lũ thượng nguồn 225 mm"}]})
    assert [i["kind"] for i in items][:2] == ["danger", "heavy_rain"]
    assert items[0]["text"] == "lũ thượng nguồn 225 mm"            # bỏ tên thửa lặp lại
    assert "70 mm" in items[1]["text"]


def test_thieu_du_bao_khong_phai_yen(monkeypatch):
    """Rà mã PR #146: không lấy được dự báo → nói 'chưa rõ', KHÔNG nói 'không có gì bất thường'."""
    reqlang.set_lang("vi")
    monkeypatch.setattr(bp, "_weather", lambda lat, lon: None)
    items = bp.plot_items(None, 1, NS(id=2, name="B", lat=10.0, lon=106.0), {})
    assert [i["kind"] for i in items] == ["no_forecast"] and "Chưa lấy được dự báo" in items[0]["text"]


def test_yen_thi_noi_thang(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(bp, "_weather", lambda lat, lon: [{"date": "2026-12-27", "precip": None, "et0": None, "tmax": None}])
    items = bp.plot_items(None, 1, NS(id=2, name="B", lat=10.0, lon=106.0), {})
    assert items[-1]["kind"] in ("calm", "no_spray", "spray_ok") and all(i["kind"] != "heavy_rain" for i in items)   # mưa thiếu số ≠ 0 mm


def test_email_chi_khi_da_xac_thuc(monkeypatch):
    from app.services import brief
    u = NS(id=1, email_verified=0, consent_alerts=1)
    assert brief._email(None, u, "x") == 0



def test_thua_nguy_hiem_thu_sau_van_len_dau(monkeypatch):
    """Rà mã PR #146: chấm MỌI thửa rồi mới cắt 5 — nguy hiểm ở thửa thứ 6 không được rơi mất."""
    import uuid

    from fastapi.testclient import TestClient

    from app.db import SessionLocal, User
    from app.main import app
    reqlang.set_lang("vi")
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": f"bt-{uuid.uuid4().hex[:8]}@vd.vn", "password": "matkhau-thu-9x", "name": "BT"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    ids = [c.post("/api/plots", json={"name": f"T{i}", "location": {"lat": 10.0 + i * 0.01, "lon": 106.0}}, headers=h).json()["id"] for i in range(6)]
    real = bp.plot_items

    def fake(db, uid, p, cur=None):
        if p.id == ids[5]:
            return [{"kind": "danger", "score": 100, "text": "lũ"}]
        return [{"kind": "calm", "score": 0, "text": "yên"}]
    monkeypatch.setattr(bp, "plot_items", fake)
    with SessionLocal() as db:
        u = db.query(User).filter(User.id == c.get("/api/auth/me", headers=h).json()["id"]).one()
        b = bp.build(db, u)
    assert b["lines"][0]["plot"] == "T5" and len(b["lines"]) == 5
    monkeypatch.setattr(bp, "plot_items", real)


def test_email_chi_toi_dung_dia_chi_tai_khoan(monkeypatch):
    from app.services import brief, notify
    sent = []
    monkeypatch.setattr(notify, "send_email", lambda to, subj, body: sent.append(to) or None)
    monkeypatch.setattr(bp, "build", lambda db, user, full=False: {"text": "x", "note": "n"})

    class _DB:
        def execute(self, q):
            return NS(scalars=lambda: NS(all=lambda: [NS(target="nguoi.la@vd.vn"), NS(target="Chu@VD.vn")]))
    u = NS(id=1, email="chu@vd.vn", email_verified=1, consent_alerts=1)
    assert brief._email(_DB(), u, "t") == 1 and sent == ["Chu@VD.vn"]
