"""29/11/2026 — Passkeys (WebAuthn): bộ xác thực GIẢ LẬP bằng phần mềm (khoá P-256 thật, định dạng CBOR/COSE đúng chuẩn,
attestation "none") đi trọn luồng đăng ký → đăng nhập qua API thật + py_webauthn. Kiểm: sai origin, dùng lại thử thách,
chữ ký giả, clientData từ trang lừa đảo, xoá passkey, người khác không xoá được, xuất/xoá dữ liệu cá nhân."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PW = "RuongLua#2026x"
ORIGIN = "http://localhost:1825"
RP_ID = "localhost"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class SoftAuthenticator:
    """Như vân tay trên điện thoại: giữ khoá bí mật, chỉ đưa khoá công khai + chữ ký."""

    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.count = 0
        self.user_handle = b""

    def _cose(self) -> bytes:
        n = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})

    def create(self, options: dict, origin: str = ORIGIN) -> dict:
        self.user_handle = unb64u(options["user"]["id"])
        cd = json.dumps({"type": "webauthn.create", "challenge": options["challenge"], "origin": origin}).encode()
        auth_data = (hashlib.sha256(options["rp"]["id"].encode()).digest() + bytes([0x45]) + struct.pack(">I", 0)
                     + bytes(16) + struct.pack(">H", len(self.cred_id)) + self.cred_id + self._cose())
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(cd), "attestationObject": b64u(att), "transports": ["internal"]},
                "clientExtensionResults": {}}

    def get(self, options: dict, origin: str = ORIGIN, flags: int = 0x05, tamper: bool = False) -> dict:
        self.count += 1
        cd = json.dumps({"type": "webauthn.get", "challenge": options["challenge"], "origin": origin}).encode()
        auth_data = hashlib.sha256(options["rpId"].encode()).digest() + bytes([flags]) + struct.pack(">I", self.count)
        sig = self.key.sign(auth_data + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        if tamper:
            sig = sig[:-1] + bytes([sig[-1] ^ 1])
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(cd), "authenticatorData": b64u(auth_data), "signature": b64u(sig),
                             "userHandle": b64u(self.user_handle)},
                "clientExtensionResults": {}}


@pytest.fixture
def c(tmp_path, monkeypatch):
    from app import db as dbmod
    from app.services import quota
    engine = create_engine(f"sqlite:///{tmp_path/'a.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    dbmod.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmod, "engine", engine)
    monkeypatch.setattr(dbmod, "SessionLocal", Session)
    monkeypatch.setenv("TERRATWIN_WEBAUTHN_ORIGINS", ORIGIN)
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
        yield cl
    app.dependency_overrides.clear()
    quota.reset()


def _reg(c, email):
    r = c.post("/api/auth/register", json={"email": email, "password": PW, "name": "N"})
    assert r.status_code in (200, 201), r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}", "Origin": ORIGIN}


def _add_passkey(c, h, dev: SoftAuthenticator) -> dict:
    o = c.post("/api/auth/passkey/register/options", headers=h)
    assert o.status_code == 200, o.text
    opts = o.json()["options"]
    assert opts["rp"]["id"] == RP_ID and opts["authenticatorSelection"]["userVerification"] == "required"
    r = c.post("/api/auth/passkey/register/verify", headers=h,
               json={"state": o.json()["state"], "credential": dev.create(opts), "name": "Điện thoại"})
    assert r.status_code == 200, r.text
    return r.json()


def _login(c, dev: SoftAuthenticator, **kw):
    o = c.post("/api/auth/passkey/login/options", headers={"Origin": ORIGIN}).json()
    return c.post("/api/auth/passkey/login/verify", headers={"Origin": ORIGIN},
                  json={"state": o["state"], "credential": dev.get(o["options"], **kw)}), o


def test_dang_ky_roi_dang_nhap_bang_van_tay(c):
    h = _reg(c, "nongdan@vd.vn")
    dev = SoftAuthenticator()
    k = _add_passkey(c, h, dev)
    assert k["name"] == "Điện thoại" and k["rp_id"] == RP_ID
    r, _ = _login(c, dev)
    assert r.status_code == 200, r.text
    tok = r.json()["access_token"]
    me = c.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert me.json()["email"] == "nongdan@vd.vn"
    lst = c.get("/api/auth/passkeys", headers=h).json()["passkeys"]
    assert len(lst) == 1 and lst[0]["last_used_at"] and "public_key" not in lst[0]
    r2, _ = _login(c, dev)                                   # lần hai: bộ đếm tăng, vẫn được
    assert r2.status_code == 200


def test_trang_khac_ten_mien_bi_tu_choi(c):
    h = _reg(c, "a@vd.vn")
    bad = dict(h, Origin="https://terratwin-gia.example")
    assert c.post("/api/auth/passkey/register/options", headers=bad).status_code == 400
    assert c.post("/api/auth/passkey/login/options", headers={"Origin": "https://lua-dao.example"}).status_code == 400
    assert c.post("/api/auth/passkey/login/options").status_code == 400          # không có Origin


def test_trang_lua_dao_chuyen_tiep_phan_hoi_bi_tu_choi(c):
    """Trang lừa đảo lấy được thử thách thật rồi nhờ thiết bị ký — trình duyệt ghi origin của trang lừa vào clientData."""
    h = _reg(c, "b@vd.vn")
    dev = SoftAuthenticator()
    _add_passkey(c, h, dev)
    r, _ = _login(c, dev, origin="https://lua-dao.example")
    assert r.status_code == 400


def test_thu_thach_chi_dung_mot_lan(c):
    h = _reg(c, "c@vd.vn")
    dev = SoftAuthenticator()
    _add_passkey(c, h, dev)
    r, o = _login(c, dev)
    assert r.status_code == 200
    again = c.post("/api/auth/passkey/login/verify", headers={"Origin": ORIGIN},
                   json={"state": o["state"], "credential": dev.get(o["options"])})
    assert again.status_code == 400 and "hết hạn" in again.json()["detail"]


def test_chu_ky_gia_va_thieu_xac_minh_nguoi_dung(c):
    h = _reg(c, "d@vd.vn")
    dev = SoftAuthenticator()
    _add_passkey(c, h, dev)
    assert _login(c, dev, tamper=True)[0].status_code == 400
    assert _login(c, dev, flags=0x01)[0].status_code == 400          # chỉ chạm, KHÔNG vân tay/khuôn mặt → từ chối
    assert _login(c, dev)[0].status_code == 200


def test_passkey_la_khong_dang_ky(c):
    _reg(c, "e@vd.vn")
    r, _ = _login(c, SoftAuthenticator())
    assert r.status_code == 400


def test_xoa_passkey_va_nguoi_khac_khong_xoa_duoc(c):
    h1, h2 = _reg(c, "f@vd.vn"), _reg(c, "g@vd.vn")
    dev = SoftAuthenticator()
    k = _add_passkey(c, h1, dev)
    assert c.delete(f"/api/auth/passkeys/{k['id']}", headers=h2).status_code == 404
    assert c.delete(f"/api/auth/passkeys/{k['id']}", headers=h1).status_code == 200
    assert _login(c, dev)[0].status_code == 400


def test_khong_dang_ky_trung_va_xuat_du_lieu(c):
    h = _reg(c, "h@vd.vn")
    dev = SoftAuthenticator()
    _add_passkey(c, h, dev)
    o = c.post("/api/auth/passkey/register/options", headers=h).json()
    assert [x["id"] for x in o["options"]["excludeCredentials"]] == [b64u(dev.cred_id)]
    dup = c.post("/api/auth/passkey/register/verify", headers=h, json={"state": o["state"], "credential": dev.create(o["options"])})
    assert dup.status_code == 409
    ex = c.get("/api/account/export", headers=h).json()
    assert len(ex["passkeys"]) == 1


def test_phien_cua_nguoi_khac_khong_dung_duoc(c):
    h1, h2 = _reg(c, "i@vd.vn"), _reg(c, "j@vd.vn")
    o = c.post("/api/auth/passkey/register/options", headers=h1).json()
    r = c.post("/api/auth/passkey/register/verify", headers=h2,
               json={"state": o["state"], "credential": SoftAuthenticator().create(o["options"])})
    assert r.status_code == 400
