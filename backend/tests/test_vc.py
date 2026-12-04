"""Hồ sơ dạng W3C VC 2.0 (services/vc.py) — phải tái tạo ĐÚNG TỪNG BYTE bộ ví dụ kiểm tra B.3 của đặc tả
"Data Integrity EdDSA Cryptosuites v1.0" (eddsa-jcs-2022), rồi mới tin được khi ký hồ sơ thật."""
from __future__ import annotations

import hashlib

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.services import vc

# --- Bộ ví dụ W3C (https://www.w3.org/TR/vc-di-eddsa/ — Examples 29–38), chép nguyên văn ---
PUB_MB = "z6MkrJVnaZkeFzdQyMZu1cgjg7k1pZZ6pvBQ7XJPt4swbTQ2"
SEC_MB = "z3u2en7t5LR2WtQH5PfFqMqwVHBeXouLzo6haApm8XHqvjxq"
UNSIGNED = {
    "@context": ["https://www.w3.org/ns/credentials/v2", "https://www.w3.org/ns/credentials/examples/v2"],
    "id": "urn:uuid:58172aac-d8ba-11ed-83dd-0b3aef56cc33",
    "type": ["VerifiableCredential", "AlumniCredential"],
    "name": "Alumni Credential",
    "description": "A minimum viable example of an Alumni Credential.",
    "issuer": "https://vc.example/issuers/5678",
    "validFrom": "2023-01-01T00:00:00Z",
    "credentialSubject": {"id": "did:example:abcdefgh", "alumniOf": "The School of Examples"},
}
CANON = ('{"@context":["https://www.w3.org/ns/credentials/v2","https://www.w3.org/ns/credentials/examples/v2"],'
         '"credentialSubject":{"alumniOf":"The School of Examples","id":"did:example:abcdefgh"},'
         '"description":"A minimum viable example of an Alumni Credential.","id":"urn:uuid:58172aac-d8ba-11ed-83dd-0b3aef56cc33",'
         '"issuer":"https://vc.example/issuers/5678","name":"Alumni Credential","type":["VerifiableCredential","AlumniCredential"],'
         '"validFrom":"2023-01-01T00:00:00Z"}')
DOC_HASH = "59b7cb6251b8991add1ce0bc83107e3db9dbbab5bd2c28f687db1a03abc92f19"
OPTS_HASH = "66ab154f5c2890a140cb8388a22a160454f80575f6eae09e5a097cabe539a1db"
SIG_HEX = ("407cd12654b33d718ecbb99179a1506daaa849450bf3fc523cce3e1c96f8b80351da3f253d725c6f00b07c9e5448d50b3ef78012b9ab54255116d069c6dd2808")
PROOF_VALUE = "z2HnFSSPPBzR36zdDgK8PbEHeXbR56YF24jwMpt3R1eHXQzJDMWS93FCzpvJpwTWd3GAVFuUfjoJdcnTMuVor51aX"
CREATED = "2023-02-24T23:36:38Z"


def _w3c_key() -> Ed25519PrivateKey:
    raw = vc.from_multibase(SEC_MB)
    assert raw[:2] == vc.ED25519_PRIV and len(raw) == 34
    return Ed25519PrivateKey.from_private_bytes(raw[2:])


def test_jcs_khop_vi_du_w3c():
    assert vc.canonical(UNSIGNED) == CANON
    assert hashlib.sha256(CANON.encode()).hexdigest() == DOC_HASH


def test_did_key_khop_khoa_cong_khai_w3c():
    from cryptography.hazmat.primitives import serialization
    pub = _w3c_key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    assert vc.did_key(pub) == "did:key:" + PUB_MB
    assert vc.public_from_did(vc.verification_method(pub)) == pub


def test_chu_ky_tai_tao_dung_tung_byte_vi_du_w3c():
    signed = vc.add_proof(UNSIGNED, _w3c_key(), created=CREATED)
    p = signed["proof"]
    opts = {k: v for k, v in p.items() if k != "proofValue"}
    assert hashlib.sha256(vc.canonical(opts).encode()).hexdigest() == OPTS_HASH
    assert vc.from_multibase(p["proofValue"]).hex() == SIG_HEX
    assert p["proofValue"] == PROOF_VALUE
    assert vc.verify(signed) == {"valid": True, "reason": "ok", "signer": "did:key:" + PUB_MB}


def test_sua_mot_chu_la_hong():
    signed = vc.add_proof(UNSIGNED, _w3c_key(), created=CREATED)
    bad = {**signed, "credentialSubject": {**signed["credentialSubject"], "alumniOf": "The School of Exampless"}}
    assert vc.verify(bad)["valid"] is False
    bad2 = {**signed, "proof": {**signed["proof"], "created": "2024-01-01T00:00:00Z"}}
    assert vc.verify(bad2)["valid"] is False
    assert vc.verify({"x": 1})["valid"] is False


@pytest.mark.parametrize("x,want", [(1.5, "1.5"), (100.0, "100"), (1e-7, "1e-7"), (1e-6, "0.000001"), (1e21, "1e+21"),
                                    (1e20, "100000000000000000000"), (-0.25, "-0.25"), (20.9716, "20.9716"), (0, "0"),
                                    (5e-324, "5e-324")])
def test_so_theo_ecmascript(x, want):
    assert vc.canonical(x) == want


def test_ho_so_terratwin_xuat_va_kiem_duoc(env):  # noqa: F811
    c, _ = env
    from tests.test_dossier import _issue
    d = _issue(c)
    r = c.get(f"/api/dossier/{d['id']}/vc")
    assert r.status_code == 200 and "attachment" in r.headers.get("content-disposition", "")
    cred = r.json()
    assert cred["@context"][0] == "https://www.w3.org/ns/credentials/v2"
    assert cred["type"] == ["VerifiableCredential", "TerraTwinLandDossier"]
    assert cred["issuer"].startswith("did:key:z6Mk") and cred["credentialSubject"]["dossier"]["id"] == d["id"]
    assert cred["credentialSubject"]["facts"] == d["facts"]
    assert vc.verify(cred)["valid"] is True
    # bên nhận sửa một số đo → hỏng
    cred["credentialSubject"]["facts"]["location"]["area_ha"] = 99
    assert vc.verify(cred)["valid"] is False
    assert c.get("/api/dossier/khongcoma123/vc").status_code == 404


from tests.test_dossier import env  # noqa: E402,F401 — fixture CSDL SQLite tạm + khoá ký tạm
