"""Đăng nhập bằng Google (OIDC) — services/google_auth.py + /api/auth/google — 6/12/2026.

Token giả ký bằng khoá RSA sinh trong bài kiểm (thay cho JWKS của Google): kiểm chữ ký, aud, iss, hạn, email_verified,
tạo tài khoản mới, vào đúng tài khoản có sẵn, tài khoản bật hai lớp vẫn phải nhập mã, chưa cấu hình → 503.
"""
from __future__ import annotations

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.services import google_auth

CID = "1234-abc.apps.googleusercontent.com"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def tok(key=KEY, **over) -> str:
    now = int(time.time())
    claims = {"iss": "https://accounts.google.com", "aud": CID, "sub": "1098765", "email": "Nong.Ho@gmail.com",
              "email_verified": True, "name": "Nông Hộ", "iat": now, "exp": now + 3600}
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


@pytest.fixture(autouse=True)
def _google(monkeypatch):
    monkeypatch.setenv("TERRATWIN_GOOGLE_CLIENT_ID", CID)
    monkeypatch.setattr(google_auth, "_signing_key", lambda token: KEY.public_key())


def test_kiem_token_dung_tai_lieu_google():
    g = google_auth.verify(tok())
    assert g == {"sub": "1098765", "email": "nong.ho@gmail.com", "name": "Nông Hộ"}
    assert google_auth.verify(tok(iss="accounts.google.com"))["sub"] == "1098765"     # cả hai dạng iss Google dùng
    bad = [tok(key=OTHER),                                  # ký bằng khoá không phải của Google
           tok(aud="trang-khac.apps.googleusercontent.com"),  # token cấp cho ứng dụng khác
           tok(iss="https://evil.example"),
           tok(exp=int(time.time()) - 3600),                 # hết hạn
           tok(email_verified=False), tok(email=None)]
    for t in bad:
        with pytest.raises(google_auth.GoogleAuthError):
            google_auth.verify(t)
    alg_none = jwt.encode({"iss": "https://accounts.google.com", "aud": CID, "sub": "1", "email": "a@gmail.com",
                           "email_verified": True, "iat": int(time.time()), "exp": int(time.time()) + 60}, None, algorithm="none")
    with pytest.raises(google_auth.GoogleAuthError):
        google_auth.verify(alg_none)                         # "alg: none" không được chấp nhận


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app import db as dbmod
    engine = create_engine(f"sqlite:///{tmp_path/'g.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    dbmod.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmod, "engine", engine)
    monkeypatch.setattr(dbmod, "SessionLocal", Session)
    from app.main import app
    from app.services import quota

    def _session():
        s = Session()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[dbmod.get_session] = _session
    quota.reset()
    with TestClient(app) as c:
        c.Session = Session
        yield c
    app.dependency_overrides.clear()
    quota.reset()


def test_tao_tai_khoan_moi_va_vao_lai_dung_tai_khoan(client):
    assert client.get("/api/auth/google/config").json() == {"enabled": True, "client_id": CID}
    r = client.post("/api/auth/google", json={"credential": tok()})
    assert r.status_code == 200, r.text
    u = r.json()["user"]
    assert u["email"] == "nong.ho@gmail.com" and u["name"] == "Nông Hộ" and u["role"] == "user"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["email"] == "nong.ho@gmail.com"
    again = client.post("/api/auth/google", json={"credential": tok()}).json()
    assert again["user"]["id"] == u["id"]                                          # không tạo trùng
    # mật khẩu ngẫu nhiên: không đăng nhập được bằng mật khẩu đoán
    assert client.post("/api/auth/login", json={"email": "nong.ho@gmail.com", "password": "RuongLua#2026x"}).status_code == 401
    from app.db import AuditLog
    with client.Session() as s:
        acts = [a for (a,) in s.execute(select(AuditLog.action).where(AuditLog.user_id == u["id"]))]
    assert acts.count("register_google") == 1 and acts.count("login_google") == 1


def test_email_trung_tai_khoan_co_san_va_hai_lop(client, monkeypatch):
    reg = client.post("/api/auth/register", json={"email": "nong.ho@gmail.com", "password": "RuongLua#2026x", "name": "Cũ"}).json()
    r = client.post("/api/auth/google", json={"credential": tok()}).json()
    assert r["user"]["id"] == reg["user"]["id"] and r["user"]["name"] == "Cũ"          # vào đúng tài khoản cũ
    from app.db import User
    with client.Session() as s:
        u = s.get(User, reg["user"]["id"])
        assert u.email_verified == 1                                                   # Google đã xác minh email
        u.totp_enabled = 1
        s.commit()
    r2 = client.post("/api/auth/google", json={"credential": tok()})
    assert r2.status_code == 401 and r2.headers.get("x-otp-required") == "1"            # Google không thay lớp thứ hai


def test_sai_va_chua_cau_hinh(client, monkeypatch):
    assert client.post("/api/auth/google", json={"credential": tok(key=OTHER)}).status_code == 401
    for _ in range(9):
        client.post("/api/auth/google", json={"credential": tok(key=OTHER)})
    assert client.post("/api/auth/google", json={"credential": tok()}).status_code == 429   # 10 lần sai / IP → chặn
    monkeypatch.delenv("TERRATWIN_GOOGLE_CLIENT_ID")
    assert client.get("/api/auth/google/config").json() == {"enabled": False, "client_id": None}
    assert client.post("/api/auth/google", json={"credential": tok()}).status_code == 503
