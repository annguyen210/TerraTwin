"""HỒ SƠ ĐẤT SỐ DẠNG W3C VERIFIABLE CREDENTIAL 2.0 (4/12/2026).

Vì sao: ngân hàng, bên nhập khẩu EU, ví định danh số (EUDI Wallet) và khung chuỗi cung ứng VSC đều nói chung một chuẩn — W3C
Verifiable Credentials Data Model v2.0. Hồ sơ TerraTwin vốn đã ký Ed25519 trong sổ công khai; bản VC này gói lại đúng chuẩn đó
để phần mềm của BÊN KHÁC tự kiểm được, không cần biết định dạng riêng của TerraTwin, không cần gọi máy chủ TerraTwin.

Chuẩn dùng (đều là W3C Recommendation):
  · VC Data Model 2.0 — "@context": https://www.w3.org/ns/credentials/v2 (từ ngữ riêng như "facts" rơi vào @vocab
    issuer-dependent của context gốc — hợp lệ).
  · VC Data Integrity EdDSA Cryptosuites v1.0, cryptosuite "eddsa-jcs-2022": chuẩn hoá JSON bằng JCS (RFC 8785), băm SHA-256
    cấu hình bằng chứng + tài liệu, nối (cấu hình TRƯỚC, tài liệu SAU), ký Ed25519, proofValue = multibase base58-btc.
  · Người ký: did:key từ khoá công khai Ed25519 (multicodec 0xed01) — tự mô tả, không cần máy chủ phân giải.
Kiểm đúng chuẩn: backend/tests/test_vc.py tái tạo ĐÚNG TỪNG BYTE bộ ví dụ kiểm tra B.3 của đặc tả W3C (chữ ký z2HnFSSPP…).
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
ED25519_PUB = b"\xed\x01"            # multicodec ed25519-pub
ED25519_PRIV = b"\x80\x26"           # multicodec ed25519-priv
CONTEXT = "https://www.w3.org/ns/credentials/v2"
SUITE = "eddsa-jcs-2022"


# ------------------------------------------------------------------ base58-btc / multibase

def b58encode(b: bytes) -> str:
    n = int.from_bytes(b, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + out


def b58decode(s: str) -> bytes:
    n = 0
    for c in s:
        n = n * 58 + _B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\0" * (len(s) - len(s.lstrip("1"))) + raw


def multibase(b: bytes) -> str:
    return "z" + b58encode(b)


def from_multibase(s: str) -> bytes:
    if not s.startswith("z"):
        raise ValueError("chỉ hỗ trợ multibase base58-btc (tiền tố z)")
    return b58decode(s[1:])


# ------------------------------------------------------------------ JCS (RFC 8785)

def _num(x) -> str:
    """Số theo quy tắc ECMAScript Number.prototype.toString (RFC 8785 §3.2.2.3): chữ số ngắn nhất khứ hồi được (repr của
    Python cho cùng dãy chữ số với ES), rồi chọn dạng thường / thập phân / mũ theo vị trí dấu phẩy n."""
    from decimal import Decimal
    if isinstance(x, bool):
        raise TypeError("bool không phải số")
    if isinstance(x, int):
        return str(x)
    if not math.isfinite(x):
        raise ValueError("JCS không nhận NaN/Infinity")
    if x == 0:
        return "0"
    sign, digs, exp = Decimal(repr(float(x))).as_tuple()
    digits = "".join(map(str, digs)).lstrip("0")
    stripped = digits.rstrip("0")
    exp += len(digits) - len(stripped)
    digits = stripped
    k = len(digits)
    n = k + exp                                    # giá trị = 0.d1…dk × 10^n
    neg = "-" if sign else ""
    if k <= n <= 21:
        return neg + digits + "0" * (n - k)
    if 0 < n <= 21:
        return neg + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return neg + "0." + "0" * (-n) + digits
    e = n - 1
    return neg + digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if e >= 0 else "-") + str(abs(e))


def _str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def canonical(v) -> str:
    """JCS: khoá sắp theo đơn vị mã UTF-16, không khoảng trắng, chuỗi UTF-8 (không thoát ký tự ngoài ASCII)."""
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return _num(v)
    if isinstance(v, str):
        return _str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(canonical(x) for x in v) + "]"
    if isinstance(v, dict):
        keys = sorted(v, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(_str(k) + ":" + canonical(v[k]) for k in keys) + "}"
    raise TypeError(f"kiểu không hỗ trợ: {type(v).__name__}")


# ------------------------------------------------------------------ did:key + chữ ký

def did_key(public_raw: bytes) -> str:
    return "did:key:" + multibase(ED25519_PUB + public_raw)


def verification_method(public_raw: bytes) -> str:
    d = did_key(public_raw)
    return f"{d}#{d.split(':')[-1]}"


def public_from_did(vm: str) -> bytes:
    if not vm.startswith("did:key:z"):
        raise ValueError("chỉ hỗ trợ did:key")
    raw = from_multibase(vm.split("#")[0][len("did:key:"):])
    if raw[:2] != ED25519_PUB or len(raw) != 34:
        raise ValueError("did:key không phải Ed25519")
    return raw[2:]


def _hash_data(document: dict, proof_options: dict) -> bytes:
    doc = {k: v for k, v in document.items() if k != "proof"}
    return hashlib.sha256(canonical(proof_options).encode()).digest() + hashlib.sha256(canonical(doc).encode()).digest()


def add_proof(document: dict, priv, created: str | None = None) -> dict:
    """Ký tài liệu bằng eddsa-jcs-2022. `priv`: Ed25519PrivateKey (cryptography)."""
    from cryptography.hazmat.primitives import serialization
    pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    opts = {"type": "DataIntegrityProof", "cryptosuite": SUITE,
            "created": created or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "verificationMethod": verification_method(pub), "proofPurpose": "assertionMethod"}
    if "@context" in document:
        opts["@context"] = document["@context"]
    sig = priv.sign(_hash_data(document, opts))
    return {**{k: v for k, v in document.items() if k != "proof"}, "proof": {**opts, "proofValue": multibase(sig)}}


def verify(document: dict) -> dict:
    """Kiểm một VC eddsa-jcs-2022 — {valid, reason, signer}. Không cần mạng."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    proof = (document or {}).get("proof")
    if not isinstance(proof, dict) or proof.get("type") != "DataIntegrityProof" or proof.get("cryptosuite") != SUITE:
        return {"valid": False, "reason": "không có bằng chứng DataIntegrityProof eddsa-jcs-2022"}
    if proof.get("proofPurpose") != "assertionMethod":
        return {"valid": False, "reason": "proofPurpose phải là assertionMethod"}
    opts = {k: v for k, v in proof.items() if k != "proofValue"}
    ctx = opts.get("@context")
    if ctx is not None and list(document.get("@context") or [])[:len(ctx)] != list(ctx):
        return {"valid": False, "reason": "@context của bằng chứng không khớp tài liệu"}
    try:
        pub = public_from_did(opts["verificationMethod"])
        sig = from_multibase(proof["proofValue"])
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, _hash_data(document, opts))
    except (InvalidSignature, ValueError, KeyError) as e:
        return {"valid": False, "reason": f"chữ ký không hợp lệ ({type(e).__name__})"}
    return {"valid": True, "reason": "ok", "signer": opts["verificationMethod"].split("#")[0]}


# ------------------------------------------------------------------ hồ sơ TerraTwin → VC

def dossier_credential(doc: dict, url: str) -> dict:
    """VC chưa ký từ bản công khai của hồ sơ (dossier.document): nội dung đã ký + mã băm + chữ ký gốc trong sổ."""
    proof = doc.get("proof") or {}
    issued = str(doc.get("issued_at") or "")
    valid_from = issued if issued.endswith("Z") else (issued.split(".")[0] + "Z" if issued else None)
    return {
        "@context": [CONTEXT],
        "id": url,
        "type": ["VerifiableCredential", "TerraTwinLandDossier"],
        "name": "Hồ sơ đất số TerraTwin",
        "description": "Số đo vệ tinh của một thửa đất, đã ký Ed25519 và ghi vào sổ minh bạch công khai của TerraTwin. "
                       "Không phải giấy chứng nhận quyền sử dụng đất; không chứa dự báo.",
        **({"validFrom": valid_from} if valid_from else {}),
        "credentialSubject": {
            "id": url,
            "dossier": {"id": doc.get("id"), "seq": doc.get("seq"), "schema": proof.get("schema"),
                        "facts_hash": proof.get("facts_hash"), "entry_hash": proof.get("entry_hash"),
                        "registry_signature": {"algorithm": proof.get("algorithm"), "key_id": proof.get("key_id"),
                                               "signature": proof.get("signature")}},
            "facts": doc.get("facts"),
        },
    }
