"""Tiến độ thẩm định hàng loạt đẩy về bằng Server-Sent Events (routes_batch.batch_events) — 8/12/2026."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PW = "RuongLua#2026x"


@pytest.fixture
def c(tmp_path, monkeypatch):
    from app import db as dbmod
    engine = create_engine(f"sqlite:///{tmp_path/'sse.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    dbmod.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmod, "engine", engine)
    monkeypatch.setattr(dbmod, "SessionLocal", Session)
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


def _user(c, email):
    r = c.post("/api/auth/register", json={"email": email, "password": PW, "name": "N"}).json()
    return r["user"]["id"], {"Authorization": f"Bearer {r['access_token']}"}


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        lines = [ln for ln in block.split("\n") if ln and not ln.startswith(":")]
        ev = next((ln[7:] for ln in lines if ln.startswith("event: ")), None)
        data = next((ln[6:] for ln in lines if ln.startswith("data: ")), None)
        if ev:
            out.append((ev, json.loads(data or "{}")))
    return out


def test_lo_da_xong_gui_ket_qua_roi_dong(c):
    uid, h = _user(c, "sse@vd.vn")
    from app.db import BatchRun
    with c.Session() as s:
        s.add(BatchRun(id="lo-xong", user_id=uid, n_rows=1, state="done", title="Thử",
                       summary_json=json.dumps({"n": 1}), rows_json=json.dumps([{"ref": "A"}])))
        s.commit()
    r = c.get("/api/batch/lo-xong/events", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r.text)
    assert ev == [("progress", {"id": "lo-xong", "state": "done", "title": "Thử", "created_at": ev[0][1]["created_at"],
                                 "summary": {"n": 1}, "rows": [{"ref": "A"}]})]
    # giống hệt GET thường — một nguồn sự thật cho cả hai đường
    assert c.get("/api/batch/lo-xong", headers=h).json() == ev[0][1]


def test_dang_chay_gui_tien_do_roi_bao_mo_lai(c, monkeypatch):
    from app import routes_batch
    monkeypatch.setattr(routes_batch, "STREAM_MAX_S", 0.25)
    monkeypatch.setattr(routes_batch, "STREAM_TICK_S", 0.05)
    uid, h = _user(c, "sse2@vd.vn")
    from app.db import BatchRun
    with c.Session() as s:
        s.add(BatchRun(id="lo-chay", user_id=uid, n_rows=5, state="running", rows_json=json.dumps([{"ref": "A"}, {"ref": "B"}])))
        s.commit()
    ev = _events(c.get("/api/batch/lo-chay/events", headers=h).text)
    names = [e for e, _ in ev]
    assert names[0] == "progress" and names[-1] == "reconnect"
    assert names.count("progress") == 1                      # tiến độ không đổi → không gửi lặp
    assert ev[0][1]["progress"]["done"] == 2 and ev[0][1]["progress"]["total"] == 5


def test_lo_cua_nguoi_khac_hoac_chua_dang_nhap(c):
    uid, h = _user(c, "chu@vd.vn")
    _, h2 = _user(c, "nguoi-khac@vd.vn")
    from app.db import BatchRun
    with c.Session() as s:
        s.add(BatchRun(id="lo-rieng", user_id=uid, n_rows=1, state="running"))
        s.commit()
    assert c.get("/api/batch/lo-rieng/events", headers=h2).status_code == 404
    assert c.get("/api/batch/lo-rieng/events").status_code == 401
