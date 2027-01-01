"""Tài khoản, danh mục thửa đất, và khóa Twin API.

Thay hoàn toàn localStorage: thửa đất nay lưu trong database nên đồng bộ đa
thiết bị và bán được cho doanh nghiệp (nhiều người dùng, phân quyền theo user).
"""
from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth
from app.services import plans
from app.db import (
    ActionLog, Alert, ApiKey, AuditLog, BatchRun, Dataset, Device, Dossier, EudrSet, FieldPhoto, Lot,
    KnowledgeNote, LabelerGrant, LabelV3, NotifyChannel, Observation, Passkey, PilotFeedback, Plot, PushSub, SeasonCase,
    SensorReading, Twin,
    UpgradeRequest, User, WaterConfirm, FieldEntry, VerdictCheck, get_session,
)
from app.schemas import Location

router = APIRouter(tags=["account"])

_MIN_PW = 8


def log_audit(db: Session, user_id: int, action: str, detail: str = "") -> None:
    """Đ12 — ghi một hành động nhạy cảm vào nhật ký kiểm toán của tài khoản.

    Nuốt lỗi có chủ đích: ghi audit KHÔNG được phép làm hỏng chính hành động
    (đổi mật khẩu vẫn phải thành công dù ghi nhật ký trục trặc). Không commit ở
    đây — để nó đi cùng giao dịch của hành động gọi nó.
    """
    try:
        db.add(AuditLog(user_id=user_id, action=action[:40], detail=detail[:200]))
    except Exception:      # noqa: BLE001 — nhật ký hỏng không được kéo sập hành động
        pass


# ---------- Kiểu dữ liệu ----------

class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=_MIN_PW, max_length=256)
    name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    otp: str | None = Field(default=None, max_length=32)   # GĐ7 — mã 6 số hoặc mã khôi phục


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str = "user"        # Đ11 — để giao diện ẩn/hiện mục quản trị
    email_verified: bool = False   # N1 — giao diện hiện banner nhắc xác thực
    consent_alerts: bool = True         # N8
    consent_observations: bool = True   # N8
    consent_research: bool = False      # N8
    coop_code: str = ""                 # Đ11
    share_with_coop: bool = False       # Đ11
    totp_enabled: bool = False          # GĐ7


class PlotIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    location: Location
    score: int | None = Field(default=None, ge=0, le=100)
    grade: str | None = Field(default=None, max_length=4)
    # Mã định danh địa điểm 12 chữ số (Nghị định 326/2026) — None: giữ nguyên mã đã lưu; "": xoá.
    location_code: str | None = Field(default=None, max_length=24)


class PlotCodeIn(BaseModel):
    location_code: str = Field(default="", max_length=24)


class PlotRenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class PlotOut(BaseModel):
    id: int
    name: str
    lat: float
    lon: float
    area_ha: float | None
    score: int | None
    grade: str | None
    scored_at: datetime | None = None
    location_code: str = ""
    alerts_on: bool = True
    created_at: datetime


class PlotAlertsIn(BaseModel):
    on: bool


class ApiKeyOut(BaseModel):
    id: int
    label: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked: bool
    calls_total: int = 0
    calls_period: int = 0
    period: str = ""
    monthly_quota: int = 0
    plan: str = "free"


class ApiKeyCreated(ApiKeyOut):
    key: str      # bản rõ — chỉ trả về DUY NHẤT một lần


TokenOut.model_rebuild()


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name,
                   role=getattr(u, "role", "user") or "user",
                   email_verified=bool(getattr(u, "email_verified", 0)),
                   consent_alerts=bool(getattr(u, "consent_alerts", 1)),
                   consent_observations=bool(getattr(u, "consent_observations", 1)),
                   consent_research=bool(getattr(u, "consent_research", 0)),
                   coop_code=getattr(u, "coop_code", "") or "",
                   share_with_coop=bool(getattr(u, "share_with_coop", 0)),
                   totp_enabled=bool(getattr(u, "totp_enabled", 0)))


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _plot_out(p: Plot) -> PlotOut:
    return PlotOut(id=p.id, name=p.name, lat=p.lat, lon=p.lon, area_ha=p.area_ha,
                   score=p.score, grade=p.grade, scored_at=p.scored_at,
                   location_code=getattr(p, "location_code", "") or "",
                   alerts_on=getattr(p, "alerts_on", 1) != 0,      # None (hàng cũ trước khi có cột) = bật
                   created_at=p.created_at)


def _location_code(raw: str | None) -> str:
    from app.services import location_code
    try:
        return location_code.normalize(raw)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


def _check_password_strength(pw: str) -> None:
    if len(pw) < _MIN_PW:
        raise HTTPException(422, f"Mật khẩu cần tối thiểu {_MIN_PW} ký tự.")
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise HTTPException(422, "Mật khẩu cần có cả chữ và số.")
    from app.services import pw_bloom
    if pw_bloom.is_common(pw):                         # Bloom filter 10 000 mật khẩu hay bị lộ (26/11/2026)
        raise HTTPException(422, "Mật khẩu này nằm trong danh sách mật khẩu phổ biến hay bị lộ — chọn mật khẩu khác.")


# Đ11 sửa sau kiểm toán — trước đây role="admin" CHỈ gán được bằng cách sửa
# thẳng database, không có đường cấp quyền nào qua phần mềm. Đọc MỖI LẦN gọi
# (không cache ở import-time) để đổi biến môi trường có hiệu lực ngay không
# cần khởi động lại — quan trọng lúc mới triển khai, chưa muốn restart để thử.
def _admin_emails() -> set[str]:
    raw = os.environ.get("TERRATWIN_ADMIN_EMAILS", "")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def _is_admin_email(email: str) -> bool:
    return email.strip().lower() in _admin_emails()


# ---------- Tài khoản ----------

@router.post("/api/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_session)) -> TokenOut:
    _check_password_strength(body.password)
    email = body.email.strip().lower()
    user = User(email=email, password_hash=auth.hash_password(body.password),
                name=body.name.strip(),
                role="admin" if _is_admin_email(email) else "user")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email này đã được đăng ký.")
    db.refresh(user)
    _send_verification_email(user)   # N1 — best-effort, không làm hỏng đăng ký
    return TokenOut(access_token=auth.create_token(user.id), user=_out(user))


# ------------------------------------------------------------------ GĐ7: xác thực hai lớp (TOTP)

_OTP_HDR = {"X-OTP-Required": "1"}


def _check_second_factor(db: Session, user: User, code: str | None) -> None:
    """Mã 6 số từ ứng dụng Authenticator, hoặc một mã khôi phục dùng một lần. Sai → 401; dò → 429."""
    from app.services import quota, totp
    if not code:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            "Tài khoản bật xác thực hai lớp — nhập mã 6 số từ ứng dụng Authenticator.",
                            headers=_OTP_HDR)
    wait = quota.take("otp", f"u{user.id}", True)
    if wait is not None:
        raise HTTPException(429, f"Nhập sai mã quá nhiều lần — thử lại sau {wait // 60 + 1} phút.",
                            headers={"Retry-After": str(wait)})
    try:
        secret = totp.unseal(user.totp_secret or "")
    except Exception:  # noqa: BLE001 — khoá máy chủ đổi: chỉ còn đường mã khôi phục
        secret = None
    st = totp.verify(secret, code, user.totp_last_step) if secret else None
    if st is not None:
        user.totp_last_step = st
        return
    left = totp.use_recovery(user.totp_recovery, code)
    if left is not None:
        user.totp_recovery = left
        log_audit(db, user.id, "2fa_recovery_used")
        return
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Mã xác thực hai lớp không đúng hoặc đã dùng.",
                        headers=_OTP_HDR)


class OtpIn(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class Disable2faIn(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(min_length=6, max_length=32)


@router.post("/api/auth/2fa/setup")
def twofa_setup(user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Bước 1: sinh bí mật (chưa bật). Trả URI otpauth + mã QR để quét bằng ứng dụng Authenticator."""
    from app.services import totp
    if getattr(user, "totp_enabled", 0):
        raise HTTPException(409, "Xác thực hai lớp đã bật.")
    sec = totp.new_secret()
    try:
        user.totp_pending = totp.seal(sec)
    except totp.NoStableSecret as e:
        raise HTTPException(503, str(e))
    db.commit()
    u = totp.uri(sec, user.email)
    try:
        import segno
        qr = segno.make(u, error="m").svg_data_uri(scale=4, border=2)
    except Exception:  # noqa: BLE001
        qr = None
    return {"secret": sec, "otpauth_uri": u, "qr": qr}


@router.post("/api/auth/2fa/enable")
def twofa_enable(body: OtpIn, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Bước 2: nhập mã đang hiện trên ứng dụng (chứng minh đã quét đúng) → bật. Trả 8 mã khôi phục, một lần."""
    from app.services import quota, totp
    if not user.totp_pending:
        raise HTTPException(409, "Chưa có bước thiết lập — gọi /api/auth/2fa/setup trước.")
    wait = quota.take("otp", f"u{user.id}", True)
    if wait is not None:
        raise HTTPException(429, "Nhập sai mã quá nhiều lần — thử lại sau.", headers={"Retry-After": str(wait)})
    sec = totp.unseal(user.totp_pending)
    st = totp.verify(sec, body.code, None)
    if st is None:
        raise HTTPException(422, "Mã không khớp — kiểm tra giờ trên điện thoại và nhập mã đang hiện.")
    codes, stored = totp.new_recovery_codes()
    user.totp_secret, user.totp_pending, user.totp_enabled = user.totp_pending, None, 1
    user.totp_last_step, user.totp_recovery = st, stored
    log_audit(db, user.id, "2fa_enabled")
    db.commit()
    return {"enabled": True, "recovery_codes": codes,
            "note": "Lưu 8 mã khôi phục ở nơi an toàn — mỗi mã dùng một lần khi mất điện thoại. Chúng không hiện lại."}


@router.post("/api/auth/2fa/disable")
def twofa_disable(body: Disable2faIn, user: User = Depends(auth.current_user),
                  db: Session = Depends(get_session)) -> dict:
    """Tắt cần CẢ mật khẩu lẫn mã (hoặc mã khôi phục) — token bị lộ một mình không tắt được lớp bảo vệ."""
    if not getattr(user, "totp_enabled", 0):
        return {"enabled": False}
    if not auth.verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Mật khẩu không đúng.")
    _check_second_factor(db, user, body.code)
    user.totp_enabled, user.totp_secret, user.totp_recovery, user.totp_last_step = 0, None, None, None
    log_audit(db, user.id, "2fa_disabled")
    db.commit()
    return {"enabled": False}


# ---------------------------------------------------------------------------
# PASSKEYS (29/11/2026) — đăng nhập bằng vân tay / khuôn mặt (WebAuthn). Lõi mật mã ở services/passkey.py.
# ---------------------------------------------------------------------------

class PasskeyVerifyIn(BaseModel):
    state: str = Field(max_length=64)
    credential: dict
    name: str | None = Field(default=None, max_length=64)


def _pk_err(e: Exception) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


def _pk_out(k: Passkey) -> dict:
    return {"id": k.id, "name": k.name or "Passkey", "rp_id": k.rp_id, "backed_up": bool(k.backed_up),
            "created_at": k.created_at.isoformat() if k.created_at else None,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None}


@router.get("/api/auth/passkeys")
def passkey_list(user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    rows = db.execute(select(Passkey).where(Passkey.user_id == user.id).order_by(Passkey.id)).scalars().all()
    return {"passkeys": [_pk_out(k) for k in rows]}


@router.post("/api/auth/passkey/register/options")
def passkey_register_options(request: Request, user: User = Depends(auth.current_user),
                             db: Session = Depends(get_session)) -> dict:
    from app.services import passkey
    ids = db.execute(select(Passkey.credential_id).where(Passkey.user_id == user.id)).scalars().all()
    try:
        return passkey.registration_options(user, request.headers.get("origin"), list(ids))
    except passkey.PasskeyError as e:
        raise _pk_err(e) from e


@router.post("/api/auth/passkey/register/verify")
def passkey_register_verify(body: PasskeyVerifyIn, request: Request, user: User = Depends(auth.current_user),
                            db: Session = Depends(get_session)) -> dict:
    from app.services import passkey
    try:
        v = passkey.verify_registration(user, request.headers.get("origin"), body.state, body.credential)
    except passkey.PasskeyError as e:
        raise _pk_err(e) from e
    if db.execute(select(Passkey.id).where(Passkey.credential_id == v["credential_id"])).first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Passkey này đã được đăng ký.")
    name = (body.name or "").strip()[:64] or ("Passkey đồng bộ" if v["backed_up"] else "Passkey trên thiết bị này")
    k = Passkey(user_id=user.id, credential_id=v["credential_id"], public_key=v["public_key"], sign_count=v["sign_count"],
                rp_id=v["rp_id"], name=name, transports=v["transports"], backed_up=int(v["backed_up"]))
    db.add(k)
    log_audit(db, user.id, "passkey_added")
    db.commit()
    return _pk_out(k)


@router.delete("/api/auth/passkeys/{pk_id}")
def passkey_delete(pk_id: int, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    k = db.get(Passkey, pk_id)
    if k is None or k.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không thấy passkey này.")
    db.delete(k)
    log_audit(db, user.id, "passkey_removed")
    db.commit()
    return {"ok": True}


@router.post("/api/auth/passkey/login/options")
def passkey_login_options(request: Request) -> dict:
    from app.services import passkey
    try:
        return passkey.authentication_options(request.headers.get("origin"))
    except passkey.PasskeyError as e:
        raise _pk_err(e) from e


@router.post("/api/auth/passkey/login/verify", response_model=TokenOut)
def passkey_login_verify(body: PasskeyVerifyIn, request: Request, db: Session = Depends(get_session)) -> TokenOut:
    """Passkey có xác minh người dùng (vân tay/khuôn mặt/mã máy) = hai lớp sẵn → không hỏi thêm mã TOTP."""
    import hashlib
    from app.main import _client_ip
    from app.services import passkey, quota
    try:
        cid = passkey.credential_id_of(body.credential)
    except passkey.PasskeyError as e:
        raise _pk_err(e) from e
    lk, ip = "pk-" + hashlib.sha256(cid.encode("utf-8")).hexdigest()[:29], _client_ip(request)
    wait = quota.login_blocked(lk, ip)
    if wait is not None:
        raise HTTPException(429, f"Thử quá nhiều lần — thử lại sau {wait // 60 + 1} phút.", headers={"Retry-After": str(wait)})
    k = db.execute(select(Passkey).where(Passkey.credential_id == cid)).scalar_one_or_none()
    try:
        new_count = passkey.verify_authentication(request.headers.get("origin"), body.state, body.credential, k)
    except passkey.PasskeyError as e:
        quota.login_failed(lk, ip)
        raise _pk_err(e) from e
    user = db.get(User, k.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Tài khoản không còn tồn tại.")
    k.sign_count, k.last_used_at = new_count, datetime.now(timezone.utc).replace(tzinfo=None)
    quota.login_ok(lk, ip)
    if user.role != "admin" and _is_admin_email(user.email):
        user.role = "admin"
    log_audit(db, user.id, "login_passkey")
    db.commit()
    return TokenOut(access_token=auth.create_token(user.id), user=_out(user))


class GoogleIn(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)
    otp: str | None = Field(default=None, max_length=32)


@router.get("/api/auth/google/config")
def google_config() -> dict:
    """Client ID là thông tin CÔNG KHAI (nằm trong trang web) — giao diện chỉ hiện nút khi máy chủ đã cấu hình."""
    from app.services import google_auth
    return {"enabled": google_auth.configured(), "client_id": google_auth.client_id() or None}


@router.post("/api/auth/google", response_model=TokenOut)
def login_google(body: GoogleIn, request: Request, db: Session = Depends(get_session)) -> TokenOut:
    """6/12/2026 — đăng nhập / đăng ký bằng Google (OIDC). Máy chủ tự kiểm ID token (services/google_auth.py).
    Email trùng tài khoản có sẵn → vào đúng tài khoản đó (Google đã xác minh email thuộc người này). Tài khoản bật hai lớp
    vẫn phải nhập mã: Google chỉ thay MẬT KHẨU, không thay lớp thứ hai."""
    import hashlib
    import secrets
    from app.main import _client_ip
    from app.services import google_auth, quota
    if not google_auth.configured():
        raise HTTPException(503, "Máy chủ chưa bật đăng nhập Google.")
    ip = _client_ip(request)
    # Đếm lượt SAI theo IP (mỗi ID token mỗi lần một khác nên đếm theo token là vô nghĩa): 10 lần / 15 phút.
    lk = "g-" + hashlib.sha256(ip.encode("utf-8")).hexdigest()[:30]
    wait = quota.login_blocked(lk, ip)
    if wait is not None:
        raise HTTPException(429, f"Thử quá nhiều lần — thử lại sau {wait // 60 + 1} phút.", headers={"Retry-After": str(wait)})
    try:
        g = google_auth.verify(body.credential)
    except google_auth.GoogleAuthError:
        quota.login_failed(lk, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Đăng nhập Google không hợp lệ hoặc đã hết hạn — bấm lại nút Google.")
    user = db.execute(select(User).where(User.email == g["email"])).scalar_one_or_none()
    created = user is None
    if created:
        # Mật khẩu ngẫu nhiên không ai biết: muốn đăng nhập bằng email + mật khẩu thì dùng "Quên mật khẩu" để đặt.
        user = User(email=g["email"], password_hash=auth.hash_password(secrets.token_urlsafe(32)),
                    name=g["name"] or g["email"].split("@")[0], role="admin" if _is_admin_email(g["email"]) else "user",
                    email_verified=1)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.execute(select(User).where(User.email == g["email"])).scalar_one()
            created = False
        db.refresh(user)
    elif getattr(user, "totp_enabled", 0):
        _check_second_factor(db, user, body.otp)
    first_verify = created or not user.email_verified
    if not user.email_verified:
        user.email_verified = 1
    if first_verify:
        # v1.70.0 — Google đã xác thực email (người mới, hoặc tài khoản cũ chưa xác thực — rà mã PR #172): nhận cảnh báo qua email ngay
        ensure_email_channel(db, user)
    if user.role != "admin" and _is_admin_email(user.email):
        user.role = "admin"
    quota.login_ok(lk, ip)
    log_audit(db, user.id, "register_google" if created else "login_google")
    db.commit()
    return TokenOut(access_token=auth.create_token(user.id), user=_out(user))


@router.post("/api/auth/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_session)) -> TokenOut:
    import hashlib
    from app.main import _client_ip
    from app.services import quota
    email = body.email.strip().lower()
    # Kiểm 25/10/2026: lượt SAI → 429 khi email+IP sai 10 lần HOẶC email sai 50 lần (mọi IP) trong 15 phút, kể cả khi
    # lần sau gõ đúng. Hai bộ đếm (thay cho một theo email) để người ngoài không khoá được tài khoản (vd. admin) chỉ bằng
    # 10 lần gõ sai. Đếm theo mã băm — email chưa đăng ký bị đếm y hệt, cùng thông báo: không lộ email nào tồn tại.
    lk, ip = hashlib.sha256(email.encode("utf-8")).hexdigest()[:32], _client_ip(request)
    wait = quota.login_blocked(lk, ip)
    if wait is not None:
        raise HTTPException(429, f"Đăng nhập sai quá nhiều lần — thử lại sau {wait // 60 + 1} phút.",
                            headers={"Retry-After": str(wait)})
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    # Cùng một thông báo cho email sai và mật khẩu sai — không tiết lộ email nào tồn tại.
    if user is None:
        # Băm giả để thời gian phản hồi KHÔNG tiết lộ email nào đã đăng ký (chống
        # dò tài khoản qua đo thời gian). Vẫn báo lỗi y hệt nhánh sai mật khẩu.
        auth.verify_password(body.password, auth.DUMMY_HASH)
        quota.login_failed(lk, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email hoặc mật khẩu không đúng.")
    if not auth.verify_password(body.password, user.password_hash):
        quota.login_failed(lk, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email hoặc mật khẩu không đúng.")
    if auth.needs_rehash(user.password_hash):          # bcrypt cũ → Argon2id, trong suốt với người dùng (26/11/2026)
        user.password_hash = auth.hash_password(body.password)
        db.commit()
    if getattr(user, "totp_enabled", 0):
        _check_second_factor(db, user, body.otp)       # mã hai lớp có hạn mức riêng ("otp")
    quota.login_ok(lk, ip)                             # đăng nhập đúng → xoá cả hai bộ đếm lượt sai
    # Đ11 sửa sau kiểm toán — email nằm trong TERRATWIN_ADMIN_EMAILS được
    # NÂNG lên admin mỗi lần đăng nhập (bắt được cả trường hợp tài khoản đã
    # tồn tại TRƯỚC khi email được thêm vào danh sách). CỐ Ý không tự động
    # HẠ quyền khi email bị rút khỏi danh sách — gõ nhầm biến môi trường một
    # lần không được phép âm thầm khoá admin ra khỏi chính hệ thống của họ;
    # hạ quyền là việc phải làm CHỦ ĐỘNG (sửa thẳng database).
    if user.role != "admin" and _is_admin_email(email):
        user.role = "admin"
    log_audit(db, user.id, "login")                    # Đ12
    db.commit()
    return TokenOut(access_token=auth.create_token(user.id), user=_out(user))


@router.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> UserOut:
    # GĐ7 — dấu "đang dùng" tối đa MỘT lần mỗi ngày mỗi tài khoản (để đo tỉ lệ quay lại 7 ngày, xem
    # routes_data.return_7d). Giao diện gọi /me mỗi lần mở app; không ghi thêm gì định danh.
    try:
        today = datetime.now(timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
        if db.execute(select(AuditLog.id).where(AuditLog.user_id == user.id, AuditLog.action == "active",
                                                AuditLog.at >= today).limit(1)).first() is None:
            log_audit(db, user.id, "active")
            db.commit()
    except Exception:  # noqa: BLE001 — đo lường không bao giờ được làm hỏng /me
        db.rollback()
    return _out(user)


# M5 — "bạn đã góp N quan sát · khu vực của bạn đã được xác minh M lần". Số
# THẬT lấy từ chính dữ liệu (Observation/Alert của người dùng), không phải
# con số trang trí — trước đây _contribution() trong onetap.py chỉ hiện MỘT
# LẦN ngay sau khi trả lời một chạm, tài khoản có sẵn không có chỗ xem lại.
@router.get("/api/account/contribution")
def my_contribution(user: User = Depends(auth.current_user),
                    db: Session = Depends(get_session)) -> dict:
    observations = db.execute(
        select(func.count(Observation.id)).where(Observation.user_id == user.id)
    ).scalar_one()
    verified = db.execute(
        select(func.count(Alert.id)).where(
            Alert.user_id == user.id, Alert.outcome.is_not(None))
    ).scalar_one()
    hits = db.execute(
        select(func.count(Alert.id)).where(
            Alert.user_id == user.id, Alert.outcome == "hit")
    ).scalar_one()
    return {
        "observations_contributed": int(observations),
        "alerts_verified": int(verified),
        "alerts_hit": int(hits),
    }


# N8 — đồng ý TÁCH TỪNG MỤC ĐÍCH, không phải một ô "đồng ý điều khoản" gộp
# hết. Đổi được bất cứ lúc nào (không chỉ lúc đăng ký) — tắt "nhận cảnh báo"
# thì radar.sweep_user() ngừng gửi ra kênh ngoài (cộng dồn với N1: cả hai
# điều kiện — đã xác thực email VÀ đồng ý — đều phải đạt); tắt "góp quan sát"
# thì không còn bị hỏi câu một chạm (xem radar._ask_one).
class ConsentIn(BaseModel):
    consent_alerts: bool | None = None
    consent_observations: bool | None = None
    consent_research: bool | None = None


@router.put("/api/account/consent", response_model=UserOut)
def update_consent(body: ConsentIn, user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)) -> UserOut:
    if body.consent_alerts is not None:
        user.consent_alerts = 1 if body.consent_alerts else 0
    if body.consent_observations is not None:
        user.consent_observations = 1 if body.consent_observations else 0
    if body.consent_research is not None:
        user.consent_research = 1 if body.consent_research else 0
    log_audit(db, user.id, "update_consent")            # Đ12
    db.commit()
    db.refresh(user)
    return _out(user)


# Đ11 — vai trò coop thật: người dùng tự gõ MÃ NHÓM (coop_code) để "vào cùng
# nhóm" với ai gõ đúng chuỗi đó, và BẬT RIÊNG share_with_coop mới bị người có
# vai trò coop trong nhóm nhìn thấy thửa. Đặt mã nhóm không tự động đồng ý lộ
# thửa — hai việc tách nhau như N8 tách consent_alerts khỏi consent_research.
class CoopIn(BaseModel):
    coop_code: str | None = Field(default=None, max_length=64)
    share_with_coop: bool | None = None


@router.put("/api/account/coop", response_model=UserOut)
def update_coop(body: CoopIn, user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)) -> UserOut:
    if body.coop_code is not None:
        user.coop_code = body.coop_code.strip()
    if body.share_with_coop is not None:
        user.share_with_coop = 1 if body.share_with_coop else 0
    log_audit(db, user.id, "update_coop")                # Đ12
    db.commit()
    db.refresh(user)
    return _out(user)


# ---------- Danh mục thửa đất (thay localStorage) ----------

@router.get("/api/plots", response_model=list[PlotOut])
def list_plots(user: User = Depends(auth.current_user),
               db: Session = Depends(get_session)) -> list[PlotOut]:
    rows = db.execute(
        select(Plot).where(Plot.user_id == user.id)
        .order_by(Plot.score.desc().nullslast(), Plot.created_at.desc())
    ).scalars().all()
    return [_plot_out(p) for p in rows]


@router.get("/api/plots/dashboard")
def plots_dashboard(lang: str = "vi", user: User = Depends(auth.current_user),
                    db: Session = Depends(get_session)) -> dict:
    """Bảng điều khiển danh mục (9/12/2026, trang /danh-muc) — MỞ TỨC THÌ từ dữ liệu đã có (điểm, cảnh báo gần nhất, lịch sử
    nước radar trong bộ nhớ đệm), không quét lại. Xem services/portfolio_dashboard.py."""
    from app.services import portfolio_dashboard, reqlang
    reqlang.set_lang(lang)
    return portfolio_dashboard.build(db, user)


class FieldPlanIn(BaseModel):
    mode: str = Field(default="estimate", pattern="^(estimate|hunt)$")
    stops: int = Field(default=12, ge=1, le=50)
    teams: int = Field(default=1, ge=1, le=5)
    seed: int = Field(default=0, ge=0, le=2_147_483_647)
    years: int = Field(default=3, ge=1, le=5)
    base_lat: float | None = Field(default=None, ge=8.0, le=24.0)
    base_lon: float | None = Field(default=None, ge=102.0, le=110.0)
    split: str = Field(default="nearest", pattern="^(nearest|balanced)$")     # v1.26.0: chia đều tải (luồng chi phí nhỏ nhất)
    max_km: float | None = Field(default=None, gt=0, le=200)                   # đội chỉ nhận thửa trong bán kính này (Dinic)


class FieldSyncEntry(BaseModel):
    key: str = Field(max_length=80)
    value: object
    lamport: int = Field(ge=0, le=10**12)
    vclock: dict[str, int]


class FieldSyncIn(BaseModel):
    device: str = Field(pattern=r"^[A-Za-z0-9_-]{4,40}$")
    entries: list[FieldSyncEntry] = Field(default_factory=list, max_length=200)


@router.post("/api/field/sync")
def field_sync(body: FieldSyncIn, lang: str = "vi", user: User = Depends(auth.current_user),
               db: Session = Depends(get_session)) -> dict:
    """Đồng bộ phiếu thực địa ngoại tuyến (11/12/2026): Lamport + đồng hồ vector, xung đột đồng thời được ghi lại chứ không
    ghi đè im lặng. Lô rỗng = chỉ kéo trạng thái. services/field_sync.py."""
    from app.services import field_sync as fs, reqlang
    reqlang.set_lang(lang)
    for e in body.entries:
        if not fs.KEY_RE.match(e.key) or not fs.valid_value(e.key, e.value):
            raise HTTPException(422, f"Mục phiếu không hợp lệ: {e.key[:40]}")
        if len(e.vclock) > 50 or any(not re.fullmatch(r"[A-Za-z0-9_-]{4,40}", k) or not 0 <= v <= 10**9 for k, v in e.vclock.items()):
            raise HTTPException(422, "Đồng hồ vector không hợp lệ.")
    return fs.sync(db, user, body.device, [e.model_dump() for e in body.entries])


@router.post("/api/field/plan")
def field_plan(body: FieldPlanIn, lang: str = "vi", user: User = Depends(auth.current_user),
               db: Session = Depends(get_session)) -> dict:
    """Kế hoạch đi thực địa (10/12/2026): chọn thửa cần hỏi (Neyman / Thompson Sampling) + lộ trình (nhiều bộ giải TSP).
    Chỉ đọc lịch sử nước đã có; không lưu gì. services/field_campaign.py + services/route_opt.py."""
    from app.services import field_campaign, reqlang
    reqlang.set_lang(lang)
    if (body.base_lat is None) != (body.base_lon is None):
        raise HTTPException(422, "Điểm xuất phát cần đủ cả vĩ độ và kinh độ.")
    base = (body.base_lat, body.base_lon) if body.base_lat is not None else None
    return field_campaign.plan(db, user, mode=body.mode, stops=body.stops, teams=body.teams, seed=body.seed,
                               base=base, years=body.years, split=body.split, max_km=body.max_km)


@router.get("/api/plots/risk-network")
def plots_risk_network(seed: int = Query(default=0, ge=0, le=2_147_483_647), lang: str = "vi",
                       user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Rủi ro tương quan của danh mục (11/12/2026): mạng ngập cùng nhau (Louvain, PageRank, phân cụm phổ), chuỗi Markov năm
    sau, chế độ nước (PCA, t-SNE, 4 thuật toán phân cụm, NMF). Chỉ đọc lịch sử nước đã có. services/risk_network.py."""
    from app.services import reqlang, risk_network
    reqlang.set_lang(lang)
    return risk_network.build(db, user, seed=seed)


@router.get("/api/plots/month-board")
def plots_month_board(lang: str = "vi", user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Lịch nước theo tháng của cả danh mục (10/12/2026) — chỉ đọc lịch sử nước đã có. services/month_board.py."""
    from app.services import month_board, reqlang
    reqlang.set_lang(lang)
    return month_board.build(db, user)


@router.get("/api/plots/rice-calendar")
def plots_rice_calendar(lang: str = "vi", user: User = Depends(auth.current_user),
                        db: Session = Depends(get_session)) -> dict:
    """Lịch vụ lúa của cả danh mục (10/12/2026) — chỉ từ lịch sử nước đã đọc, không khởi chạy radar. services/rice_board.py."""
    from app.services import reqlang, rice_board
    reqlang.set_lang(lang)
    return rice_board.build(db, user)


@router.get("/api/plots/index-portfolio")
def plots_index_portfolio(cover: str = "50", min_scenes: int = 1, months: str = "", sum_insured: float | None = None,
                          exclude_crop_starts: bool = False, lang: str = "vi", user: User = Depends(auth.current_user),
                          db: Session = Depends(get_session)) -> dict:
    """Thử ngược chỉ số ngập viễn thám cho CẢ danh mục (10/12/2026) — năm nào chi bao nhiêu thửa, năm tệ nhất. Chỉ đọc lịch sử
    nước đã có. services/index_portfolio.py."""
    from app.services import index_portfolio, reqlang
    reqlang.set_lang(lang)
    if cover not in ("10", "25", "50") or not 1 <= min_scenes <= 10 or (sum_insured is not None and not 0 <= sum_insured <= 1e12):
        raise HTTPException(422, "Tham số ngoài khoảng cho phép.")
    if months and (not re.fullmatch(r"\s*\d{1,2}(\s*,\s*\d{1,2})*\s*", months)
                   or any(not 1 <= int(m) <= 12 for m in months.split(","))):
        raise HTTPException(422, "Tháng dạng 9,10,11 (mỗi tháng 1–12).")
    ms = [int(m) for m in months.split(",")] if months.strip() else None
    return index_portfolio.build(db, user, cover=cover, min_scenes=min_scenes, months=ms, sum_insured=sum_insured,
                                 exclude_crop_starts=exclude_crop_starts)


@router.get("/api/plots/overview")
def plots_overview(heavy: bool = False,
                   user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)) -> dict:
    """C08 — nhìn cả danh mục như một VÙNG, không phải một danh sách.

    Hợp tác xã 200 thửa không hỏi "thửa số 137 thế nào" mà hỏi "chỗ nào của tôi
    sắp gãy". Gộp theo ô ~11 km và xếp vùng nặng nhất lên đầu.
    """
    from app.services import portfolio

    rows = db.execute(
        select(Plot).where(Plot.user_id == user.id)
        .order_by(Plot.created_at.desc())).scalars().all()
    return portfolio.overview(rows, include_heavy=heavy)


@router.post("/api/plots", response_model=PlotOut, status_code=201)
def create_plot(body: PlotIn, user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)) -> PlotOut:
    loc = body.location
    code = None if body.location_code is None else _location_code(body.location_code)
    existing = db.execute(
        select(Plot).where(Plot.user_id == user.id,
                           Plot.lat == loc.lat, Plot.lon == loc.lon)
    ).scalar_one_or_none()
    if existing:                       # lưu lại cùng toạ độ = cập nhật
        existing.name = body.name
        existing.area_ha = loc.area_ha
        existing.score = body.score
        existing.grade = body.grade
        existing.scored_at = _now_utc() if body.score is not None else None
        if code is not None:
            existing.location_code = code
        db.commit()
        return _plot_out(existing)

    p = Plot(user_id=user.id, name=body.name, lat=loc.lat, lon=loc.lon,
             area_ha=loc.area_ha, score=body.score, grade=body.grade,
             scored_at=_now_utc() if body.score is not None else None, location_code=code or "")
    db.add(p)
    db.commit()
    db.refresh(p)
    return _plot_out(p)


@router.patch("/api/plots/{plot_id}/name", response_model=PlotOut)
def rename_plot(plot_id: int, body: PlotRenameIn, user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)) -> PlotOut:
    """Đổi TÊN một thửa đã lưu — chỉ tên (9/12/2026). Trước đây muốn đổi tên phải lưu lại cùng toạ độ, việc đó ghi đè điểm,
    hạng và GIỜ CHẤM thành "vừa chấm" — nói sai về độ mới của điểm số."""
    p = db.get(Plot, plot_id)
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy thửa đất.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in body.name):
        raise HTTPException(422, "Tên thửa có ký tự điều khiển không hợp lệ.")   # NUL làm PostgreSQL lỗi 500 (rà mã PR #79)
    name = " ".join(body.name.split())
    if not name:
        raise HTTPException(422, "Tên thửa không được để trống.")
    p.name = name
    db.commit()
    return _plot_out(p)


@router.patch("/api/plots/{plot_id}/location-code", response_model=PlotOut)
def set_plot_location_code(plot_id: int, body: PlotCodeIn, user: User = Depends(auth.current_user),
                           db: Session = Depends(get_session)) -> PlotOut:
    """Khai / sửa / xoá mã định danh địa điểm 12 chữ số của một thửa đã lưu (Nghị định 326/2026/NĐ-CP)."""
    p = db.get(Plot, plot_id)
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy thửa đất.")
    p.location_code = _location_code(body.location_code)
    db.commit()
    return _plot_out(p)


@router.patch("/api/plots/{plot_id}/alerts", response_model=PlotOut)
def set_plot_alerts(plot_id: int, body: PlotAlertsIn, user: User = Depends(auth.current_user),
                    db: Session = Depends(get_session)) -> PlotOut:
    """Bật / tắt gửi cảnh báo của MỘT thửa ra kênh ngoài (sổ tay thửa, 23/12/2026). Tắt không xoá cảnh báo: thửa vẫn được rà
    soát, cảnh báo vẫn lưu và hiện trong app."""
    p = db.get(Plot, plot_id)
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy thửa đất.")
    p.alerts_on = 1 if body.on else 0
    db.commit()
    return _plot_out(p)


@router.delete("/api/plots/{plot_id}", status_code=204,
               response_class=Response, response_model=None)
def delete_plot(plot_id: int, user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)):
    p = db.get(Plot, plot_id)
    # Không phân biệt "không tồn tại" với "của người khác" — tránh dò ID.
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy thửa đất.")
    db.delete(p)
    db.commit()


# ---------- Khóa Twin API (C12) ----------

@router.get("/api/keys", response_model=list[ApiKeyOut])
def list_keys(user: User = Depends(auth.current_user),
              db: Session = Depends(get_session)) -> list[ApiKeyOut]:
    rows = db.execute(
        select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at.desc())
    ).scalars().all()
    return [ApiKeyOut(id=k.id, label=k.label, prefix=k.prefix,
                      created_at=k.created_at, last_used_at=k.last_used_at,
                      revoked=bool(k.revoked),
                      calls_total=k.calls_total or 0,
                      calls_period=k.calls_period or 0,
                      period=k.period or "",
                      plan=plans.effective(user),
                      monthly_quota=plans.quota_for(plans.effective(user)))
            for k in rows]


@router.post("/api/keys", response_model=ApiKeyCreated, status_code=201)
def create_key(label: str = "", plan: str | None = None,
               user: User = Depends(auth.current_user),
               db: Session = Depends(get_session)) -> ApiKeyCreated:
    """Khoá API mang gói CỦA TÀI KHOẢN (quản trị cấp). Không tự chọn gói cao hơn được nữa — trước đây ai cũng tự
    ghi plan=enterprise để lấy 50.000 lượt/tháng. Gói chỉ đổi hạn mức; mọi tính năng mở cho mọi tài khoản."""
    if plan is not None and plan not in plans.PLANS:
        raise HTTPException(
            status_code=400,
            detail=f"Gói không hợp lệ. Chọn một trong: {', '.join(plans.PLANS)}")
    eff = plans.effective(user)
    if plan is not None and plan != eff and plans.PLANS[plan]["quota"] > plans.PLANS[eff]["quota"]:
        raise HTTPException(
            status_code=403,
            detail=("Gói do quản trị cấp. Muốn hạn mức cao hơn, gửi yêu cầu nâng cấp ở Tài khoản của tôi → "
                    "Gói & hạn mức. (Mọi tính năng đã mở cho mọi tài khoản — gói chỉ đổi hạn mức.)"))
    plan = eff
    raw, digest, prefix = auth.generate_api_key()
    k = ApiKey(user_id=user.id, label=label[:120], key_hash=digest,
               prefix=prefix, plan=plan)
    db.add(k)
    log_audit(db, user.id, "create_api_key", f"prefix {prefix}")   # Đ12
    db.commit()
    db.refresh(k)
    return ApiKeyCreated(id=k.id, label=k.label, prefix=k.prefix,
                         created_at=k.created_at, last_used_at=None,
                         revoked=False, plan=plan,
                         monthly_quota=plans.quota_for(plan), key=raw)


@router.get("/api/plans")
def plan_catalogue() -> dict:
    """Bảng giá đề xuất. Luôn kèm ghi chú là CHƯA có ai trả tiền."""
    return plans.catalogue()


@router.get("/api/usage")
def usage(user: User = Depends(auth.current_user),
          db: Session = Depends(get_session)) -> dict:
    """Bảng kê sử dụng từng khoá — đủ chi tiết để xuất hoá đơn khi có cổng thu.

    Hiện đúng số đã dùng và phần VƯỢT nếu có, không giấu sau chữ "gần hết".
    """
    rows = db.execute(
        select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.revoked == 0)
    ).scalars().all()
    kê = [plans.statement(k, plans.effective(user)) for k in rows]
    return {
        "keys": kê,
        "total_calls_this_period": sum(k["used"] for k in kê),
        "billing_status": "chưa thu tiền — chưa có cổng thanh toán",
        "next_step": ("Thu tiền cần giấy phép kinh doanh và hợp đồng thương "
                      "nhân với VNPay/MoMo. Đó là bước pháp lý, không phải "
                      "bước lập trình."),
    }


@router.delete("/api/keys/{key_id}", status_code=204,
               response_class=Response, response_model=None)
def revoke_key(key_id: int, user: User = Depends(auth.current_user),
               db: Session = Depends(get_session)):
    k = db.get(ApiKey, key_id)
    if k is None or k.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy khóa.")
    k.revoked = 1
    log_audit(db, user.id, "revoke_api_key", f"prefix {k.prefix}")   # Đ12
    db.commit()


# ---------------------------------------------------------------------------
# QUYỀN RIÊNG TƯ — xuất toàn bộ dữ liệu & xoá tài khoản (khớp chính sách công bố)
# ---------------------------------------------------------------------------

# Các bảng thuộc về người dùng. Giữ ở một chỗ để export và delete KHÔNG bao giờ
# lệch nhau: quên một bảng ở delete là để lại dữ liệu cá nhân sau khi "đã xoá".
_OWNED = [
    ("plots", Plot), ("twins", Twin), ("channels", NotifyChannel),
    ("observations", Observation), ("actions", ActionLog),
    ("knowledge_notes", KnowledgeNote), ("api_keys", ApiKey),
    ("datasets", Dataset), ("alerts", Alert), ("audit_logs", AuditLog),
    ("push_subs", PushSub), ("batch_runs", BatchRun), ("eudr_sets", EudrSet),
    ("devices", Device), ("upgrade_requests", UpgradeRequest), ("water_confirms", WaterConfirm),
    ("passkeys", Passkey), ("field_entries", FieldEntry), ("verdict_checks", VerdictCheck),
]
# Xuất nhưng KHÔNG xoá theo tài khoản: hồ sơ đất số nằm trong sổ đăng ký công
# khai móc xích — xoá một hồ sơ là gãy mọi mắt xích sau nó; ảnh đã gắn vào hồ sơ
# là bằng chứng của hồ sơ đó. Xoá tài khoản thì GỠ liên kết (user_id = NULL).
_EXPORT_ONLY = [("dossiers", Dossier), ("field_photos", FieldPhoto), ("lots", Lot),
                ("pilot_feedback", PilotFeedback), ("labels_v3", LabelV3)]


def _row_to_dict(row) -> dict:
    out = {}
    for c in row.__table__.columns:
        v = getattr(row, c.name)
        if isinstance(v, datetime):
            v = v.isoformat()
        # Không bao giờ xuất bí mật ra ngoài, kể cả cho chính chủ: hash mật khẩu
        # và hash khoá API là thứ không được rời database.
        if c.name in ("password_hash", "key_hash", "prefix_hash", "totp_secret", "totp_pending", "totp_recovery"):
            continue
        if isinstance(v, (bytes, bytearray)):
            continue                     # ảnh thu nhỏ: tải qua /api/evidence/{id}/thumb
        out[c.name] = v
    return out


@router.get("/api/account/export")
def export_my_data(user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)) -> dict:
    """Xuất TOÀN BỘ dữ liệu của tài khoản dưới dạng JSON — quyền của người dùng.

    Không kèm hash mật khẩu/khoá (bí mật không rời database). Đây là bản sao đầy
    đủ để người dùng tự giữ hoặc chuyển đi.
    """
    data: dict = {
        "account": {"id": user.id, "email": user.email, "name": user.name,
                    "created_at": user.created_at.isoformat() if user.created_at else None},
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    for label, model in _OWNED + _EXPORT_ONLY:
        rows = db.execute(
            select(model).where(model.user_id == user.id)).scalars().all()
        data[label] = [_row_to_dict(r) for r in rows]
    return data


_AUDIT_LABELS = {
    "login": "Đăng nhập",
    "change_password": "Đổi mật khẩu",
    "reset_password": "Đặt lại mật khẩu",
    "create_api_key": "Tạo khoá API",
    "revoke_api_key": "Thu hồi khoá API",
    "verify_email": "Xác thực email",
    "update_consent": "Đổi lựa chọn đồng ý",
    "update_coop": "Đổi mã/chia sẻ hợp tác xã",
    "2fa_enabled": "Bật xác thực hai lớp",
    "2fa_disabled": "Tắt xác thực hai lớp",
    "2fa_recovery_used": "Dùng mã khôi phục hai lớp",
    "passkey_added": "Thêm passkey (vân tay/khuôn mặt)",
    "passkey_removed": "Xoá passkey",
    "login_passkey": "Đăng nhập bằng passkey",
    "active": "Mở ứng dụng",
    "upgrade_requested": "Gửi yêu cầu nâng hạn mức",
    "upgrade_rejected": "Yêu cầu nâng hạn mức bị từ chối",
    "admin_grant": "Quản trị cấp quyền / gói",
    "admin_grant_given": "Cấp quyền / gói cho tài khoản khác",
    "admin_user_deleted": "Xoá một tài khoản khác (quản trị)",
}

# Vai trò nói bằng lời — người dùng không cần biết chữ "admin" hay "coop" nghĩa là gì.
_ROLE_TEXT = {
    "user": ("Người dùng", "Lưu thửa, nhận cảnh báo, phát hành hồ sơ của chính mình."),
    "coop": ("Hợp tác xã", "Như người dùng, thêm: xem thửa của thành viên đã đồng ý chia sẻ trong cùng mã hợp tác xã."),
    "admin": ("Quản trị (admin)", "Vận hành hệ thống: sức khoẻ máy chủ, phễu người dùng, góp ý thí điểm, gán nhãn kiểm định, sao lưu."),
}


@router.get("/api/account/summary")
def my_summary(user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Trang "Tài khoản của tôi": thông tin, vai trò bằng lời, mọi thứ tài khoản đang có (đếm từng loại) và vài
    mục gần đây để bấm mở. Chỉ dữ liệu của CHÍNH người gọi."""
    import json as _json
    counts = {}
    for label, model in _OWNED + _EXPORT_ONLY:
        if label == "audit_logs":
            continue
        counts[label] = int(db.scalar(select(func.count()).select_from(model).where(model.user_id == user.id)) or 0)
    dossiers = []
    for d in db.execute(select(Dossier).where(Dossier.user_id == user.id).order_by(Dossier.created_at.desc()).limit(10)).scalars():
        try:
            f = _json.loads(d.facts_json)
        except ValueError:
            f = {}
        loc = f.get("location") or {}
        dossiers.append({"id": d.id, "seq": d.seq, "issued_at": d.created_at.isoformat(timespec="seconds") + "Z",
                         "kind": f.get("kind") or "land",
                         "where": (f.get("plot") or {}).get("ref") or (f"{loc.get('lat')}, {loc.get('lon')}" if loc else "")})
    plots = [{"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon, "created_at": p.created_at.isoformat(timespec="seconds") + "Z"}
             for p in db.execute(select(Plot).where(Plot.user_id == user.id).order_by(Plot.created_at.desc()).limit(10)).scalars()]
    role = getattr(user, "role", "user") or "user"
    name, what = _ROLE_TEXT.get(role, _ROLE_TEXT["user"])
    return {"account": {**_out(user).model_dump(), "created_at": user.created_at.isoformat(timespec="seconds") + "Z" if user.created_at else None,
                        "morning_brief": bool(getattr(user, "morning_brief", 0))},
            "role": {"id": role, "name": name, "can": what}, "counts": counts,
            "recent_dossiers": dossiers, "recent_plots": plots}


@router.get("/api/account/audit")
def my_audit(limit: int = 50, user: User = Depends(auth.current_user),
             db: Session = Depends(get_session)) -> dict:
    """Đ12 — hoạt động nhạy cảm gần đây trên CHÍNH tài khoản này.

    Chủ nhà tự thấy tài khoản mình đăng nhập/đổi mật khẩu/tạo khoá lúc nào —
    phát hiện được truy cập lạ mà không cần hỏi người vận hành.
    """
    rows = db.execute(
        select(AuditLog).where(AuditLog.user_id == user.id)
        .order_by(AuditLog.at.desc()).limit(max(1, min(limit, 200)))
    ).scalars().all()
    return {"entries": [
        {"at": a.at.isoformat(timespec="seconds"), "action": a.action,
         "label": _AUDIT_LABELS.get(a.action, a.action), "detail": a.detail}
        for a in rows]}


@router.delete("/api/account", status_code=204, response_class=Response,
               response_model=None)
def delete_my_account(user: User = Depends(auth.current_user),
                      db: Session = Depends(get_session)):
    """Xoá vĩnh viễn tài khoản và MỌI dữ liệu thuộc về nó — xem purge_user."""
    purge_user(db, user)
    db.commit()


def purge_user(db: Session, user: User) -> None:
    """Xoá một tài khoản và mọi dữ liệu thuộc về nó (chưa commit). Dùng cho cả "xoá tài khoản của tôi" lẫn quản trị
    xoá tài khoản thử (routes_admin) — một đường xoá duy nhất, không có bản thứ hai sót bảng.

    Xoá tường minh từng bảng thay vì dựa vào cascade của cơ sở dữ liệu: SQLite
    mặc định KHÔNG bật khoá ngoại, nên 'ON DELETE CASCADE' có thể im lặng không
    chạy và để lại dữ liệu mồ côi sau khi người dùng tưởng đã xoá sạch.
    """
    # Số đo IoT không có user_id — xoá theo thiết bị của người dùng, TRƯỚC khi xoá thiết bị.
    dev_ids = [d.id for d in db.execute(select(Device).where(Device.user_id == user.id)).scalars().all()]
    if dev_ids:
        for r in db.execute(select(SensorReading).where(SensorReading.device_id.in_(dev_ids))).scalars().all():
            db.delete(r)
    for _, model in _OWNED:
        for r in db.execute(
                select(model).where(model.user_id == user.id)).scalars().all():
            db.delete(r)
    # Hồ sơ đã phát hành ở lại sổ công khai (không gãy chuỗi), chỉ gỡ người phát
    # hành. Ảnh chưa gắn hồ sơ nào thì xoá; ảnh đã gắn là bằng chứng của hồ sơ.
    for d in db.execute(select(Dossier).where(Dossier.user_id == user.id)).scalars():
        d.user_id = None
        # Phần riêng (muối + họ tên thật của tiết lộ chọn lọc) là dữ liệu cá nhân: xoá.
        # Nội dung đã ký chỉ còn cam kết băm — không dò ngược ra tên được nữa.
        d.private_json = None
    # Lô hàng nháp: xoá. Lô đã có chứng thư: gỡ chủ (user_id=0) nhưng GIỮ các đợt nhập —
    # nông hộ cần chúng để lấy bằng chứng thuộc lô; chỉ có mã hồ sơ + kg, không có tên ai.
    for lot in db.execute(select(Lot).where(Lot.user_id == user.id)).scalars().all():
        if lot.state == "certified":
            lot.user_id = 0
        else:
            db.delete(lot)
    for ph in db.execute(select(FieldPhoto).where(FieldPhoto.user_id == user.id)).scalars().all():
        if ph.dossier_id:
            ph.user_id = None
        else:
            db.delete(ph)
    # Góp ý của chính mình: xoá. Phiếu giấy cán bộ nhập hộ là góp ý của NGƯỜI KHÁC: giữ, gỡ người nhập.
    for fb in db.execute(select(PilotFeedback).where(PilotFeedback.user_id == user.id)).scalars().all():
        if fb.source == "paper":
            fb.user_id = None
        else:
            db.delete(fb)
    # Nhãn kiểm định v3 là THƯỚC ĐO đã dùng/sẽ dùng để chấm — giữ, nhưng gỡ khỏi tài khoản
    # (user_id âm: không trỏ tới ai, vẫn tách được hai người gán). Quyền gán nhãn: xoá.
    for lb in db.execute(select(LabelV3).where(LabelV3.user_id == user.id)).scalars().all():
        lb.user_id = -user.id
    # Ca mùa lũ v4 cũng là thước đo (có thể đã đăng ký vào cổng): giữ, gỡ người báo.
    for sc in db.execute(select(SeasonCase).where(SeasonCase.user_id == user.id)).scalars().all():
        sc.user_id = None
    g = db.get(LabelerGrant, (user.email or "").strip().lower())
    if g is not None:
        db.delete(g)
    db.delete(user)


# ---------------------------------------------------------------------------
# N1 — QUÊN / ĐẶT LẠI / ĐỔI MẬT KHẨU
# ---------------------------------------------------------------------------
#
# Trước đây chỉ có register/login/me: quên mật khẩu là mất VĨNH VIỄN mọi thửa,
# cảnh báo, quan sát — và người vận hành cũng không giúp được. Chuyện này xảy ra
# với người dùng thứ mười, không phải thứ nghìn.
#
# Token đặt lại dùng lại đúng cơ chế JWT ký số của onetap: chứa id người dùng,
# loại "reset", hết hạn 1 giờ. KHÔNG phải phiên đăng nhập — chỉ đổi được đúng
# mật khẩu của đúng tài khoản đó.

import jwt as _jwt                                            # noqa: E402
from app.auth import _ALGO as _AUTH_ALGO, _SECRET as _AUTH_SECRET   # noqa: E402

_RESET_TTL_MIN = 60


def _pw_version(pw_hash: str) -> str:
    """Vân tay ngắn của hash mật khẩu hiện tại. Gắn vào token đặt lại để token
    thành DÙNG-MỘT-LẦN: sau khi đặt lại, hash đổi → vân tay đổi → token cũ (kể cả
    bị chuyển tiếp hay dùng lại trong 1 giờ) không còn hợp lệ."""
    return hashlib.sha256(pw_hash.encode("utf-8")).hexdigest()[:16]


def _make_reset_token(user_id: int, pw_hash: str) -> str:
    now = datetime.now(timezone.utc)
    return _jwt.encode(
        {"u": int(user_id), "k": "reset", "pv": _pw_version(pw_hash), "iat": now,
         "exp": now + timedelta(minutes=_RESET_TTL_MIN)},
        _AUTH_SECRET, algorithm=_AUTH_ALGO)


def _read_reset_token(token: str) -> dict | None:
    """Trả nguyên payload (để reset_password còn kiểm 'pv'), hoặc None nếu chữ ký
    sai / hết hạn / nhầm loại token."""
    try:
        d = _jwt.decode(token, _AUTH_SECRET, algorithms=[_AUTH_ALGO])
    except _jwt.PyJWTError:
        return None
    if d.get("k") != "reset":
        return None
    return d


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str
    password: str = Field(min_length=_MIN_PW, max_length=256)


class ChangePwIn(BaseModel):
    old_password: str = Field(max_length=256)
    new_password: str = Field(min_length=_MIN_PW, max_length=256)


@router.post("/api/auth/forgot")
def forgot_password(body: ForgotIn, db: Session = Depends(get_session)) -> dict:
    """Gửi liên kết đặt lại mật khẩu. LUÔN trả 200 dù email không tồn tại —
    trả 404 là để lộ email nào đã đăng ký."""
    email = body.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    out: dict = {"message": ("Nếu email có trong hệ thống, chúng tôi đã gửi liên "
                             "kết đặt lại (hết hạn sau 1 giờ).")}
    if user is not None:
        from app.services import notify, onetap
        token = _make_reset_token(user.id, user.password_hash)
        link = f"{onetap.base_url()}/reset/{token}"
        if notify.smtp_configured():
            notify.send_email(
                email, "TerraTwin — đặt lại mật khẩu",
                f"Bấm vào liên kết để đặt lại mật khẩu (hết hạn sau 1 giờ):\n\n{link}\n\n"
                f"Nếu không phải bạn yêu cầu, bỏ qua email này.")
        elif os.environ.get("TERRATWIN_ENV", "prod").strip().lower() == "dev":
            # Chưa cấu hình SMTP + đang chạy dev → trả link ra để thử được ngay.
            out["dev_link"] = link
    return out


@router.post("/api/auth/reset")
def reset_password(body: ResetIn, db: Session = Depends(get_session)) -> dict:
    _check_password_strength(body.password)
    d = _read_reset_token(body.token)
    if d is None:
        raise HTTPException(400, "Liên kết đặt lại không hợp lệ hoặc đã hết hạn (1 giờ).")
    try:
        uid = int(d["u"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Liên kết đặt lại không hợp lệ hoặc đã hết hạn (1 giờ).")
    user = db.get(User, uid)
    if user is None:
        raise HTTPException(400, "Tài khoản không còn tồn tại.")
    # Token gắn với hash mật khẩu lúc phát: nếu mật khẩu đã đổi (token đã dùng
    # rồi, hoặc đã đổi bằng đường khác) thì vân tay lệch → từ chối. Đây là chốt
    # DÙNG-MỘT-LẦN: một liên kết đặt lại bị rò/chuyển tiếp không xài lại được.
    if d.get("pv") != _pw_version(user.password_hash):
        raise HTTPException(400, "Liên kết đặt lại đã được dùng hoặc đã hết hạn (1 giờ).")
    user.password_hash = auth.hash_password(body.password)
    log_audit(db, user.id, "reset_password")           # Đ12
    db.commit()
    return {"message": "Đã đặt lại mật khẩu. Hãy đăng nhập lại."}


@router.post("/api/auth/change-password")
def change_password(body: ChangePwIn, user: User = Depends(auth.current_user),
                    db: Session = Depends(get_session)) -> dict:
    if not auth.verify_password(body.old_password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Mật khẩu cũ không đúng.")
    _check_password_strength(body.new_password)
    user.password_hash = auth.hash_password(body.new_password)
    log_audit(db, user.id, "change_password")          # Đ12
    db.commit()
    return {"message": "Đã đổi mật khẩu."}


# ---------------------------------------------------------------------------
# N1 — XÁC THỰC EMAIL
# ---------------------------------------------------------------------------
#
# Không xác thực thì tài khoản vẫn dùng app đầy đủ (lưu thửa, xem cảnh báo
# trong app) — chỉ KHÔNG được gửi cảnh báo ra kênh ngoài (email/Zalo/Telegram/
# webhook) thay họ, xem radar.sweep_user(). Một địa chỉ gõ sai lúc đăng ký
# hoặc một tài khoản tạo hàng loạt không được phép biến TerraTwin thành máy
# gửi thư rác hộ tới một hộp thư không phải của người đăng ký.
#
# Token dùng lại đúng cơ chế JWT ký số của reset mật khẩu — nhưng KHÔNG cần
# vân tay dùng-một-lần: xác thực hai lần chỉ là no-op vô hại, không như đặt
# lại mật khẩu (đổi trạng thái nhạy cảm, phải chặn dùng lại).

_VERIFY_TTL_MIN = 24 * 60   # 24 giờ — không khẩn như reset (1h), người dùng mở email chậm vẫn kịp


def _make_verify_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return _jwt.encode(
        {"u": int(user_id), "k": "verify", "iat": now,
         "exp": now + timedelta(minutes=_VERIFY_TTL_MIN)},
        _AUTH_SECRET, algorithm=_AUTH_ALGO)


def _read_verify_token(token: str) -> dict | None:
    try:
        d = _jwt.decode(token, _AUTH_SECRET, algorithms=[_AUTH_ALGO])
    except _jwt.PyJWTError:
        return None
    if d.get("k") != "verify":
        return None
    return d


def _send_verification_email(user: User) -> str | None:
    """Best-effort tuyệt đối — KHÔNG được làm hỏng đăng ký nếu SMTP hỏng hoặc
    chưa cấu hình. Im lặng bỏ qua nếu chưa cấu hình SMTP; xem /api/health và
    /api/auth/resend-verification cho đường xử lý khi người dùng cần biết.

    Trả về None khi máy chủ thư nhận thư, chuỗi lỗi khi không — notify.send_email báo lỗi bằng GIÁ TRỊ TRẢ VỀ chứ
    không ném ngoại lệ; trước 27/10/2026 giá trị đó bị bỏ qua nên "gửi lại" luôn báo "đã gửi" dù thư không đi."""
    from app.services import notify, onetap
    if not notify.smtp_configured():
        return "chưa cấu hình SMTP"
    token = _make_verify_token(user.id)
    link = f"{onetap.base_url()}/verify-email/{token}"
    try:
        return notify.send_email(
            user.email, "TerraTwin — xác thực email",
            f"Bấm vào liên kết để xác thực email (hết hạn sau 24 giờ):\n\n{link}\n\n"
            "Chưa xác thực thì bạn vẫn dùng app bình thường — chỉ là chưa nhận "
            "được cảnh báo gửi qua email/Zalo/Telegram/webhook.")
    except Exception as e:      # noqa: BLE001 — gửi hỏng không được làm hỏng đăng ký
        return f"SMTP lỗi: {type(e).__name__}."


class VerifyEmailIn(BaseModel):
    token: str


def ensure_email_channel(db: Session, user: User) -> bool:
    """v1.70.0 — email ĐÃ XÁC THỰC → tự có kênh email nhận cảnh báo mức "cảnh báo" trở lên cho các thửa đã lưu (trước đây người
    dùng mới không có kênh nào: radar thấy nguy cơ mà không tin nào tới tay, trừ khi tự tìm vào cài đặt). Đã có kênh email (kể cả
    đã tắt) thì KHÔNG tạo lại — tôn trọng lựa chọn tắt. Mỗi email có link tắt một chạm. Không commit (bên gọi commit)."""
    from app.db import NotifyChannel
    if not user.email or not getattr(user, "email_verified", 0):
        return False
    if not getattr(user, "consent_alerts", 1):     # người đã chọn KHÔNG nhận cảnh báo ra kênh ngoài → không tự bật (rà mã PR #172)
        return False
    has = db.execute(select(NotifyChannel.id).where(NotifyChannel.user_id == user.id, NotifyChannel.kind == "email")).first()
    if has:
        return False
    db.add(NotifyChannel(user_id=user.id, kind="email", target=user.email, min_level="warning"))
    return True


@router.post("/api/auth/verify-email")
def verify_email(body: VerifyEmailIn, db: Session = Depends(get_session)) -> dict:
    d = _read_verify_token(body.token)
    if d is None:
        raise HTTPException(400, "Liên kết xác thực không hợp lệ hoặc đã hết hạn (24 giờ).")
    try:
        uid = int(d["u"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Liên kết xác thực không hợp lệ hoặc đã hết hạn (24 giờ).")
    user = db.get(User, uid)
    if user is None:
        raise HTTPException(400, "Tài khoản không còn tồn tại.")
    already = bool(getattr(user, "email_verified", 0))
    user.email_verified = 1
    if not already:
        log_audit(db, user.id, "verify_email")          # Đ12
    # chỉ ở LẦN XÁC THỰC ĐẦU — mở lại link xác thực cũ không tạo lại kênh người dùng đã xoá (rà mã PR #172)
    added = ensure_email_channel(db, user) if not already else False
    db.commit()
    return {"message": ("Email này đã xác thực từ trước." if already and not added
                        else "Đã xác thực email. Từ giờ TerraTwin gửi cảnh báo của các thửa bạn lưu về email này — mỗi email có "
                             "link tắt một chạm, và bạn thêm Zalo / Telegram trong trang Tài khoản."),
            "already_verified": already, "email_alerts_on": added}


@router.post("/api/auth/resend-verification")
def resend_verification(user: User = Depends(auth.current_user),
                        db: Session = Depends(get_session)) -> dict:
    if getattr(user, "email_verified", 0):
        return {"message": "Email của bạn đã được xác thực rồi.", "sent": False}
    from app.services import notify
    if not notify.smtp_configured():
        return {"message": ("Máy chủ chưa cấu hình gửi email (SMTP) — liên hệ người "
                            "vận hành để được xác thực thủ công."),
                "sent": False}
    err = _send_verification_email(user)
    if err:
        return {"message": f"KHÔNG gửi được thư xác thực ({err}) — liên hệ người vận hành.", "sent": False, "error": err}
    return {"message": ("Đã gửi lại liên kết xác thực — kiểm tra hộp thư, mục Spam/Quảng cáo; nếu máy chủ gửi bằng chính "
                        "địa chỉ của bạn thì Gmail có thể chỉ cất thư trong mục 'Đã gửi'."),
            "sent": True}
