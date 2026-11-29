"""PASSKEYS — đăng nhập bằng vân tay / khuôn mặt / mã khoá màn hình (WebAuthn Level 3, FIDO2), 29/11/2026.

Thư viện chuẩn py_webauthn (Duo Labs) kiểm chữ ký, nguồn gốc (origin), mã băm RP ID, cờ "người dùng có mặt"/"đã xác minh",
bộ đếm chữ ký. TerraTwin chỉ giữ KHOÁ CÔNG KHAI — vân tay, khuôn mặt KHÔNG BAO GIỜ rời điện thoại; máy chủ bị lộ CSDL cũng
không đăng nhập được thay người dùng, và trang lừa đảo khác tên miền không dùng được passkey (chống lừa đảo theo thiết kế).

  · Thử thách (challenge) 32 byte ngẫu nhiên, dùng MỘT lần, hết hạn 5 phút — giữ trong kv_cache (sống qua nhiều worker).
  · Origin phải nằm trong danh sách frontend được phép (TERRATWIN_WEBAUTHN_ORIGINS, mặc định = TERRATWIN_CORS khi không phải
    "*", dev thêm localhost). RP ID = tên miền của origin đó: passkey tạo ở terratwin-web.vercel.app chỉ dùng được ở đó.
  · Đăng nhập đòi user_verification (vân tay/khuôn mặt/mã máy) → passkey tự nó là HAI lớp (có thiết bị + sinh trắc), nên
    không hỏi thêm mã TOTP — cùng cách Google, Apple, Microsoft làm.
"""
from __future__ import annotations

import json
import os
import secrets
from urllib.parse import urlparse

from webauthn import (base64url_to_bytes, generate_authentication_options, generate_registration_options,
                      options_to_json, verify_authentication_response, verify_registration_response)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from app.services import cache_store

RP_NAME = "TerraTwin"
TTL_S = 300
MAX_PER_USER = 10
_DEV_ORIGINS = ["http://localhost:1825", "http://127.0.0.1:1825", "http://localhost:3000"]


class PasskeyError(ValueError):
    """Lỗi người dùng đọc được (400) — không lộ chi tiết mật mã."""


def allowed_origins() -> list[str]:
    env = os.environ.get("TERRATWIN_WEBAUTHN_ORIGINS", "").strip()
    if env:
        return [o.strip().rstrip("/") for o in env.split(",") if o.strip()]
    cors = os.environ.get("TERRATWIN_CORS", "*").strip()
    out = [] if cors in ("", "*") else [o.strip().rstrip("/") for o in cors.split(",") if o.strip()]
    if os.environ.get("TERRATWIN_ENV", "prod").strip().lower() == "dev" or not out:
        out += [o for o in _DEV_ORIGINS if o not in out]
    return out


def rp_for(origin: str | None) -> tuple[str, str]:
    """(origin, rp_id) — origin phải khớp CHÍNH XÁC danh sách được phép (không bao giờ nhận '*')."""
    o = (origin or "").strip().rstrip("/")
    if not o or o not in allowed_origins():
        raise PasskeyError("Trang này không được phép dùng passkey của TerraTwin.")
    host = urlparse(o).hostname
    if not host:
        raise PasskeyError("Nguồn (origin) không hợp lệ.")
    return o, host


def _put_state(kind: str, origin: str, challenge: bytes, user_id: int | None) -> str:
    sid = secrets.token_urlsafe(24)
    cache_store.put(f"webauthn:{sid}", {"kind": kind, "origin": origin, "challenge": bytes_to_base64url(challenge),
                                        "user_id": user_id}, ttl_seconds=TTL_S)
    return sid


def _take_state(sid: str, kind: str, origin: str) -> dict:
    key = f"webauthn:{sid or ''}"
    st = cache_store.get(key)
    cache_store.delete(key)                        # một lần — gửi lại cùng phản hồi là bị từ chối
    if not st or st.get("kind") != kind or st.get("origin") != origin:
        raise PasskeyError("Phiên xác thực đã hết hạn — bấm lại nút để thử lần nữa.")
    return st


def registration_options(user, origin: str | None, existing_ids: list[str]) -> dict:
    o, rp_id = rp_for(origin)
    if len(existing_ids) >= MAX_PER_USER:
        raise PasskeyError(f"Mỗi tài khoản tối đa {MAX_PER_USER} passkey — xoá bớt cái không dùng.")
    opts = generate_registration_options(
        rp_id=rp_id, rp_name=RP_NAME, user_id=f"tt-{user.id}".encode(), user_name=user.email,
        user_display_name=getattr(user, "name", None) or user.email, timeout=TTL_S * 1000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,          # passkey "tự tìm": đăng nhập không cần gõ email
            user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c)) for c in existing_ids])
    return {"state": _put_state("reg", o, opts.challenge, user.id), "options": json.loads(options_to_json(opts))}


def verify_registration(user, origin: str | None, state: str, credential: dict) -> dict:
    o, rp_id = rp_for(origin)
    st = _take_state(state, "reg", o)
    if st.get("user_id") != user.id:
        raise PasskeyError("Phiên xác thực không thuộc tài khoản này.")
    try:
        v = verify_registration_response(credential=credential, expected_challenge=base64url_to_bytes(st["challenge"]),
                                         expected_rp_id=rp_id, expected_origin=o, require_user_verification=True)
    except Exception as e:  # noqa: BLE001 — InvalidRegistrationResponse và lỗi phân tích đều là phản hồi hỏng
        raise PasskeyError("Thiết bị trả phản hồi không hợp lệ — thử lại.") from e
    transports = credential.get("response", {}).get("transports") or []
    return {"credential_id": bytes_to_base64url(v.credential_id), "public_key": bytes_to_base64url(v.credential_public_key),
            "sign_count": int(v.sign_count), "rp_id": rp_id, "backed_up": bool(v.credential_backed_up),
            "transports": ",".join(str(t) for t in transports)[:120]}


def authentication_options(origin: str | None) -> dict:
    o, rp_id = rp_for(origin)
    opts = generate_authentication_options(rp_id=rp_id, timeout=TTL_S * 1000,
                                           user_verification=UserVerificationRequirement.REQUIRED)
    return {"state": _put_state("auth", o, opts.challenge, None), "options": json.loads(options_to_json(opts))}


def credential_id_of(credential: dict) -> str:
    cid = str(credential.get("rawId") or credential.get("id") or "")
    if not cid or len(cid) > 1400:
        raise PasskeyError("Thiếu mã passkey.")
    return cid


def verify_authentication(origin: str | None, state: str, credential: dict, stored) -> int:
    """Trả bộ đếm chữ ký mới. stored = bản ghi Passkey của credential_id. Sai → PasskeyError."""
    o, rp_id = rp_for(origin)
    st = _take_state(state, "auth", o)
    if stored is None or stored.rp_id != rp_id:
        raise PasskeyError("Passkey này chưa đăng ký với TerraTwin trên trang này.")
    try:
        v = verify_authentication_response(credential=credential, expected_challenge=base64url_to_bytes(st["challenge"]),
                                           expected_rp_id=rp_id, expected_origin=o,
                                           credential_public_key=base64url_to_bytes(stored.public_key),
                                           credential_current_sign_count=int(stored.sign_count or 0),
                                           require_user_verification=True)
    except Exception as e:  # noqa: BLE001 — chữ ký sai, bộ đếm lùi (thiết bị bị nhân bản), sai origin…
        raise PasskeyError("Xác thực passkey không thành công.") from e
    return int(v.new_sign_count)
