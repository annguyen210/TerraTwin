"""Kênh cảnh báo SMS (services/sms.py, /api/channels kind=sms) — 6/12/2026."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.services import sms

PW = "VungCao#2026x"


def test_khong_dau_va_dung_mot_tin():
    assert sms.to_ascii("Cảnh báo sạt lở ở Đắk Nông — đường đèo") == "Canh bao sat lo o Dak Nong - duong deo"
    t = sms.compose_alert([{"risk_level": "danger", "headline": "Sạt lở " * 40}, {"risk_level": "warning", "headline": "Lũ"}])
    assert len(t) <= 160 and t.startswith("TerraTwin NGUY HIEM") and all(ord(c) < 127 for c in t)
    assert sms.local_phone("84912345678") == "0912345678"


def test_gui_dung_dinh_dang_esms_va_doc_codresult(monkeypatch):
    monkeypatch.setenv("TERRATWIN_ESMS_API_KEY", "AK")
    monkeypatch.setenv("TERRATWIN_ESMS_SECRET_KEY", "SK")
    monkeypatch.delenv("TERRATWIN_ESMS_BRANDNAME", raising=False)
    sent = {}

    class R:
        def __init__(self, body): self.body = body
        def read(self): return self.body
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake(req, timeout=0):
        sent["url"], sent["body"] = req.full_url, json.loads(req.data)
        return R(b'{"CodeResult":"100","SMSID":"x"}')
    monkeypatch.setattr(sms.urllib.request, "urlopen", fake)
    assert sms.send("84912345678", "Thử", request_id="r1") is None
    b = sent["body"]
    assert sent["url"] == sms.URL and b["Phone"] == "0912345678" and b["SmsType"] == "8" and "Brandname" not in b
    assert all(isinstance(v, str) for v in b.values()) and b["IsUnicode"] == "0" and b["Sandbox"] == "0"
    monkeypatch.setenv("TERRATWIN_ESMS_BRANDNAME", "TERRATWIN")
    monkeypatch.setattr(sms.urllib.request, "urlopen", lambda req, timeout=0: (sent.update(body=json.loads(req.data)) or R(b'{"CodeResult":"104","ErrorMessage":"Brand name code is not exist"}')))
    err = sms.send("84912345678", "Thử")
    assert sent["body"]["SmsType"] == "2" and sent["body"]["Brandname"] == "TERRATWIN" and "104" in err
    monkeypatch.setattr(sms.urllib.request, "urlopen", lambda req, timeout=0: R(b'{"error":"Invalid request"}'))
    assert "Invalid request" in sms.send("84912345678", "Thử")             # mã 99: không có CodeResult


@pytest.fixture
def env(tmp_path, monkeypatch):
    from app import db as dbmod
    engine = create_engine(f"sqlite:///{tmp_path/'s.db'}", connect_args={"check_same_thread": False})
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
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_tao_kenh_phai_xac_minh_ma_moi_nhan_canh_bao(env, monkeypatch):
    c = env
    tok = c.post("/api/auth/register", json={"email": "vungcao@vd.vn", "password": PW, "name": "VC"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    monkeypatch.delenv("TERRATWIN_ESMS_API_KEY", raising=False)
    assert c.post("/api/channels", json={"kind": "sms", "target": "0912345678"}, headers=h).status_code == 503   # chưa cấu hình cổng
    monkeypatch.setenv("TERRATWIN_ESMS_API_KEY", "AK")
    monkeypatch.setenv("TERRATWIN_ESMS_SECRET_KEY", "SK")
    msgs = []
    monkeypatch.setattr(sms, "send", lambda phone, text, request_id=None: msgs.append((phone, text)) or None)
    assert c.post("/api/channels", json={"kind": "sms", "target": "12345"}, headers=h).status_code == 422
    ch = c.post("/api/channels", json={"kind": "sms", "target": "0912 345 678"}, headers=h).json()
    assert ch["enabled"] is False and ch["target"] == "84912345678"
    code = msgs[-1][1].split("TerraTwin: ")[1][:6]
    assert c.post(f"/api/channels/{ch['id']}/verify", json={"code": "000000" if code != "000000" else "111111"}, headers=h).status_code == 422
    ok = c.post(f"/api/channels/{ch['id']}/verify", json={"code": code}, headers=h).json()
    assert ok["enabled"] is True
    # gửi cảnh báo: có trần tin/ngày
    monkeypatch.setenv("TERRATWIN_SMS_DAILY_CAP", "2")
    for i in range(3):
        r = c.post(f"/api/channels/{ch['id']}/test", headers=h).json()
        assert r["ok"] is (i < 2), (i, r)
    alert_texts = [t for _, t in msgs if t.startswith("TerraTwin NGUY HIEM")]
    assert len(alert_texts) == 2 and all(len(t) <= 160 for t in alert_texts)
    # mã xác nhận: tối đa 3 lần/ngày/tài khoản
    for _ in range(2):
        c.post("/api/channels", json={"kind": "sms", "target": "0987654321"}, headers=h)
    assert c.post("/api/channels", json={"kind": "sms", "target": "0987654322"}, headers=h).status_code == 429
