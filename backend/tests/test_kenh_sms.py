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


class _R:
    def __init__(self, body, status=202): self.body, self.status = body, status
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False


def test_dien_thoai_android_lam_tram_sms(monkeypatch):
    """Cổng "SMS Gateway for Android" chế độ Cloud (docs.sms-gate.app + client-go domain_messages.go, đọc 6/12/2026)."""
    import base64
    import io
    import urllib.error
    for k in ("TERRATWIN_ESMS_API_KEY", "TERRATWIN_ESMS_SECRET_KEY", "TERRATWIN_SMS_TOTAL_DAILY_CAP"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TERRATWIN_SMSGATE_USER", "U")
    assert sms.provider() is None                                            # thiếu mật khẩu → chưa cấu hình
    monkeypatch.setenv("TERRATWIN_SMSGATE_PASSWORD", "P")
    assert sms.provider() == "android" and sms.configured() and sms.total_cap() == 50   # SIM cá nhân: trần tổng mặc định
    quota = {"n": 0}

    def take(bucket, limit):
        quota["n"] += 1
        return quota["n"] <= limit
    monkeypatch.setattr(sms, "take_quota", take)
    sent = {}

    def fake(req, timeout=0):
        sent["url"], sent["body"], sent["auth"] = req.full_url, json.loads(req.data), req.get_header("Authorization")
        return _R(b'{"id":"abc","state":"Pending","recipients":[{"phoneNumber":"+84912345678","state":"Pending"}]}')
    monkeypatch.setattr(sms.urllib.request, "urlopen", fake)
    assert sms.send("84912345678", "Cảnh báo sạt lở — lên chỗ cao") is None
    b = sent["body"]
    assert sent["url"] == sms.SMSGATE_URL == "https://api.sms-gate.app/3rdparty/v1/messages"
    assert sent["auth"] == "Basic " + base64.b64encode(b"U:P").decode()
    assert b["phoneNumbers"] == ["+84912345678"] and b["textMessage"]["text"] == "Canh bao sat lo - len cho cao"
    assert b["ttl"] == sms.ALERT_TTL_S and "message" not in b                 # trường "message" đã bị bỏ (deprecated)
    assert sms.send("84912345678", "Mã", ttl_s=sms.CODE_TTL_S) is None and sent["body"]["ttl"] == 600
    # eSMS có khoá thì được ưu tiên (cổng doanh nghiệp)
    monkeypatch.setenv("TERRATWIN_ESMS_API_KEY", "AK"); monkeypatch.setenv("TERRATWIN_ESMS_SECRET_KEY", "SK")
    assert sms.provider() == "esms" and sms.total_cap() is None
    monkeypatch.delenv("TERRATWIN_ESMS_API_KEY")
    # lỗi đọc ra lời thường, không ném
    def http_err(code, body):
        def f(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(body))
        return f
    monkeypatch.setattr(sms.urllib.request, "urlopen", http_err(401, b'{"message":"Unauthorized"}'))
    assert "401" in sms.send("84912345678", "x") and "mật khẩu" in sms.send("84912345678", "x")
    monkeypatch.setattr(sms.urllib.request, "urlopen", http_err(503, b'{"error":"QueueLimitExceeded","message":"queue limits exceeded"}'))
    assert "queue limits exceeded" in sms.send("84912345678", "x")
    monkeypatch.setattr(sms.urllib.request, "urlopen", lambda req, timeout=0: _R(b'{"id":"a","state":"Failed","reason":"Invalid number"}'))
    assert "Invalid number" in sms.send("84912345678", "x")
    # trần tổng/ngày: hết hạn mức thì KHÔNG gọi trạm nữa
    monkeypatch.setenv("TERRATWIN_SMS_TOTAL_DAILY_CAP", "2")
    quota["n"] = 0
    monkeypatch.setattr(sms.urllib.request, "urlopen", fake)
    sent.clear()
    assert sms.send("84912345678", "1") is None and sms.send("84912345678", "2") is None
    sent.clear()
    assert "toàn máy chủ" in sms.send("84912345678", "3") and not sent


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
    for k in ("TERRATWIN_ESMS_API_KEY", "TERRATWIN_SMSGATE_USER", "TERRATWIN_SMSGATE_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    assert c.post("/api/channels", json={"kind": "sms", "target": "0912345678"}, headers=h).status_code == 503   # chưa cấu hình cổng
    monkeypatch.setenv("TERRATWIN_ESMS_API_KEY", "AK")
    monkeypatch.setenv("TERRATWIN_ESMS_SECRET_KEY", "SK")
    msgs = []
    monkeypatch.setattr(sms, "send", lambda phone, text, request_id=None, ttl_s=0: msgs.append((phone, text, ttl_s)) or None)
    assert c.post("/api/channels", json={"kind": "sms", "target": "12345"}, headers=h).status_code == 422
    ch = c.post("/api/channels", json={"kind": "sms", "target": "0912 345 678"}, headers=h).json()
    assert ch["enabled"] is False and ch["target"] == "84912345678"
    code = msgs[-1][1].split("TerraTwin: ")[1][:6]
    assert msgs[-1][2] == sms.CODE_TTL_S                                     # mã hết hạn 10 phút → trạm không gửi muộn
    assert c.post(f"/api/channels/{ch['id']}/verify", json={"code": "000000" if code != "000000" else "111111"}, headers=h).status_code == 422
    ok = c.post(f"/api/channels/{ch['id']}/verify", json={"code": code}, headers=h).json()
    assert ok["enabled"] is True
    # gửi cảnh báo: có trần tin/ngày
    monkeypatch.setenv("TERRATWIN_SMS_DAILY_CAP", "2")
    for i in range(3):
        r = c.post(f"/api/channels/{ch['id']}/test", headers=h).json()
        assert r["ok"] is (i < 2), (i, r)
    alert_texts = [t for _, t, _ in msgs if t.startswith("TerraTwin NGUY HIEM")]
    assert len(alert_texts) == 2 and all(len(t) <= 160 for t in alert_texts)
    # mã xác nhận: tối đa 3 lần/ngày/tài khoản
    for _ in range(2):
        c.post("/api/channels", json={"kind": "sms", "target": "0987654321"}, headers=h)
    assert c.post("/api/channels", json={"kind": "sms", "target": "0987654322"}, headers=h).status_code == 429
