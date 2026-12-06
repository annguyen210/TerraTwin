"""ĐĂNG NHẬP BẰNG GOOGLE (OpenID Connect) — 6/12/2026, mục OAuth 2.0 + OIDC trong bản đồ công nghệ.

Nông hộ khỏi nhớ thêm một mật khẩu. Trang web dùng Google Identity Services: Google trả về một ID token (JWT ký RS256);
máy chủ KHÔNG tin trình duyệt mà tự kiểm theo tài liệu "Verify the Google ID token on your server side"
(developers.google.com/identity/gsi/web/guides/verify-google-id-token, đọc 6/12/2026):
  · chữ ký đúng một khoá trong JWKS công khai https://www.googleapis.com/oauth2/v3/certs (theo "kid")
  · aud == mã ứng dụng (client ID) của TerraTwin — token cấp cho trang khác không dùng được ở đây
  · iss là accounts.google.com hoặc https://accounts.google.com
  · exp chưa qua (lệch đồng hồ tối đa 60 giây)
  · email_verified đúng — Google đã xác minh email này thuộc người đăng nhập

Bật khi chủ dự án đặt TERRATWIN_GOOGLE_CLIENT_ID (tạo miễn phí ở Google Cloud Console → APIs & Services → Credentials →
OAuth client ID → Web application; thêm "Authorized JavaScript origins" là địa chỉ web). Client ID là thông tin công khai
(nằm trong trang web), không phải khoá bí mật.
"""
from __future__ import annotations

import os

import jwt

JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")

_jwks_client: jwt.PyJWKClient | None = None


class GoogleAuthError(Exception):
    pass


def client_id() -> str:
    return os.environ.get("TERRATWIN_GOOGLE_CLIENT_ID", "").strip()


def configured() -> bool:
    return bool(client_id())


def _signing_key(token: str):
    """Khoá công khai của Google theo "kid" trong token (PyJWKClient tự nhớ đệm bộ khoá)."""
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(JWKS_URL, cache_keys=True, lifespan=6 * 3600, timeout=10)
    return _jwks_client.get_signing_key_from_jwt(token).key


def verify(credential: str) -> dict:
    """Trả về các trường đã kiểm (sub, email, name). Sai bất kỳ điều kiện nào → GoogleAuthError (không lộ chi tiết)."""
    cid = client_id()
    if not cid:
        raise GoogleAuthError("not-configured")
    try:
        key = _signing_key(credential)
        claims = jwt.decode(credential, key, algorithms=["RS256"], audience=cid, issuer=list(ISSUERS), leeway=60,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"]})
    except (jwt.PyJWTError, OSError, ValueError) as e:
        raise GoogleAuthError(type(e).__name__) from e
    email = str(claims.get("email") or "").strip().lower()
    if not email or claims.get("email_verified") not in (True, "true"):
        raise GoogleAuthError("email-not-verified")
    return {"sub": str(claims["sub"]), "email": email, "name": str(claims.get("name") or "")[:120]}
