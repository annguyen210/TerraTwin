"""Đợt thí điểm — đo hiệu quả bằng số đếm thật (routes_pilot.py, services/pilot_report.py) — 7/12/2026."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

PW = "RuongLua#2026x"
FB = {"role": "farmer", "ease": 4, "trust": 5, "would_use": "yes", "hardest": "boundary", "minutes": 12}


@pytest.fixture
def c(tmp_path, monkeypatch):
    from app import db as dbmod
    from app.services import quota
    engine = create_engine(f"sqlite:///{tmp_path/'dot.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    dbmod.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmod, "engine", engine)
    monkeypatch.setattr(dbmod, "SessionLocal", Session)
    quota.reset()
    from app.main import app

    def _session():
        s = Session()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[dbmod.get_session] = _session
    with TestClient(app) as cl:
        cl.Session = Session
        yield cl
    app.dependency_overrides.clear()
    quota.reset()


def _user(c, email, admin=False):
    r = c.post("/api/auth/register", json={"email": email, "password": PW, "name": "N"}).json()
    if admin:
        from app.db import User
        with c.Session() as s:
            s.get(User, r["user"]["id"]).role = "admin"
            s.commit()
    return r["user"]["id"], {"Authorization": f"Bearer {r['access_token']}"}


def test_tao_dot_moi_va_gan_tai_khoan_phieu(c):
    _, adm = _user(c, "qt@vd.vn", admin=True)
    _, u = _user(c, "nong@vd.vn")
    assert c.post("/api/admin/pilot/cohorts", json={"code": "htx-ea-tieu", "name": "HTX Ea Tiêu"}, headers=u).status_code == 403
    r = c.post("/api/admin/pilot/cohorts", json={"code": "htx-ea-tieu", "name": "HTX Ea Tiêu", "region": "Đắk Lắk"}, headers=adm)
    assert r.status_code == 201 and r.json()["code"] == "HTX-EA-TIEU"                      # mã chuẩn hoá chữ hoa
    assert c.post("/api/admin/pilot/cohorts", json={"code": "HTX-EA-TIEU", "name": "Trùng"}, headers=adm).status_code == 409
    assert c.get("/api/pilot/cohorts/htx-ea-tieu").json()["name"] == "HTX Ea Tiêu"           # tên cho dòng chào, không số liệu
    assert c.get("/api/pilot/cohorts/KHONG-CO").status_code == 404
    # tài khoản vào từ link mời; đã thuộc đợt thì không bị đếm sang đợt khác
    assert c.post("/api/pilot/join", json={"code": "HTX-EA-TIEU"}, headers=u).json() == {"joined": True, "code": "HTX-EA-TIEU"}
    c.post("/api/admin/pilot/cohorts", json={"code": "XA-SI-THAU", "name": "Xã Sì Thâu"}, headers=adm)
    assert c.post("/api/pilot/join", json={"code": "XA-SI-THAU"}, headers=u).json() == {"joined": False, "code": "HTX-EA-TIEU"}
    # phiếu góp ý: mã đúng → gắn; mã lạ → vẫn nhận phiếu, không gắn
    assert c.post("/api/pilot/feedback", json={**FB, "cohort": "htx-ea-tieu", "minutes_before": 45}).status_code == 200
    assert c.post("/api/pilot/feedback", json={**FB, "cohort": "GO-SAI"}).status_code == 200
    assert c.post("/api/pilot/feedback", json={**FB, "cohort": "a b<script>"}).status_code == 422
    from app.db import PilotFeedback
    with c.Session() as s:
        got = [(r.cohort, r.minutes_before) for r in s.execute(select(PilotFeedback).order_by(PilotFeedback.id)).scalars()]
    assert got == [("HTX-EA-TIEU", 45), ("", None)]
    lst = c.get("/api/admin/pilot/cohorts", headers=adm).json()["cohorts"]
    ea = next(x for x in lst if x["code"] == "HTX-EA-TIEU")
    assert ea["accounts"] == 1 and ea["feedback"] == 1 and ea["public"] is False


def test_bao_cao_dem_that_va_tiet_kiem_thoi_gian(c):
    _, adm = _user(c, "qt@vd.vn", admin=True)
    c.post("/api/admin/pilot/cohorts", json={"code": "HTX-A", "name": "HTX A"}, headers=adm)
    uids = []
    for i in range(3):
        uid, h = _user(c, f"ho{i}@vd.vn")
        c.post("/api/pilot/join", json={"code": "HTX-A"}, headers=h)
        uids.append(uid)
    _user(c, "ngoai@vd.vn")                                                                    # không thuộc đợt
    from app.db import AuditLog, BatchRun, Dossier, NotifyChannel, PilotFeedback, Plot
    now = datetime.utcnow()
    with c.Session() as s:
        for d in (0, 2):                                                                       # ho0 mở app ở 2 ngày → quay lại
            s.add(AuditLog(user_id=uids[0], action="active", at=now - timedelta(days=d)))
        s.add(AuditLog(user_id=uids[1], action="active", at=now))                              # ho1 chỉ 1 ngày
        s.add(Plot(user_id=uids[0], name="Vườn", lat=12.7, lon=108.1))
        s.add(BatchRun(id="lo-thu-1", user_id=uids[1], n_rows=7))
        s.add(NotifyChannel(user_id=uids[2], kind="sms", target="84912345678", enabled=1))
        s.add(NotifyChannel(user_id=uids[2], kind="sms", target="84912345679", enabled=0))     # chưa xác minh → không đếm
        s.commit()
        n_doss_cols = {c.name for c in Dossier.__table__.columns}
    # 6 phiếu của đợt (1 bị loại) + 1 phiếu ngoài đợt
    pairs = [(60, 15), (30, 10), (None, 20), (45, 15), (20, None)]
    for before, after in pairs:
        c.post("/api/pilot/feedback", json={**FB, "cohort": "HTX-A", "minutes": after, "minutes_before": before})
    c.post("/api/pilot/feedback", json={**FB, "cohort": "HTX-A", "minutes": 1, "minutes_before": 500})
    c.post("/api/pilot/feedback", json={**FB, "minutes": 1, "minutes_before": 900})
    with c.Session() as s:
        bad = s.execute(select(PilotFeedback).where(PilotFeedback.minutes_before == 500)).scalar_one()
        bad.excluded_at = now
        bad.exclude_reason = "phiếu thử nội bộ"
        s.commit()
    r = c.get("/api/pilot/cohorts/HTX-A/report", headers=adm).json()
    u = r["usage"]
    assert (u["accounts"], u["returned"], u["plots_saved"], u["plots_batch"]) == (3, 1, 1, 7)
    assert u["alert_channels"] == {"sms": 1} and u["dossiers"] == 0 and "user_id" in n_doss_cols
    f = r["feedback"]
    assert f["n"] == 5 and f["ease_mean"] == 4.0 and f["would_use"]["yes"] == 5
    # tiết kiệm: chỉ phiếu có CẢ HAI số — 45, 20, 30 → trung vị 30 (phiếu bị loại 499 phút không tính)
    assert f["minutes_saved_n"] == 3 and f["minutes_saved_median"] == 30
    assert any("chưa phải kết luận" in n for n in r["notes"])
    assert "email" not in str(r) and "@vd.vn" not in str(r)                                    # không lộ danh tính


def test_cong_khai_chi_khi_quan_tri_bat_va_it_phieu_khong_hien_diem(c):
    _, adm = _user(c, "qt@vd.vn", admin=True)
    _, u = _user(c, "nguoi@vd.vn")
    c.post("/api/admin/pilot/cohorts", json={"code": "XA-B", "name": "Xã B"}, headers=adm)
    c.post("/api/pilot/feedback", json={**FB, "cohort": "XA-B"})
    assert c.get("/api/pilot/cohorts/XA-B/report").status_code == 403
    assert c.get("/api/pilot/cohorts/XA-B/report", headers=u).status_code == 403
    assert c.post("/api/admin/pilot/cohorts/XA-B/public", json={"public": True}, headers=u).status_code == 403
    assert c.post("/api/admin/pilot/cohorts/XA-B/public", json={"public": True}, headers=adm).json()["public"] is True
    r = c.get("/api/pilot/cohorts/XA-B/report")
    assert r.status_code == 200
    f = r.json()["feedback"]
    assert f["n"] == 1 and f["ease_mean"] is None and f["trust_mean"] is None                  # < 5 phiếu: không hiện điểm
    assert any("Dưới 5 phiếu" in n for n in r.json()["notes"])
