"""NỐI TELEGRAM MỘT CHẠM (v1.72.0).

Trước đây: máy chủ đã gửi thẳng được tin Telegram (notify.send_telegram theo chat_id), nhưng giao diện bảo người dùng tự lấy
chat_id qua @userinfobot rồi TỰ DỰNG webhook trung gian — người thường không làm nổi, nên không ai nối.

Nay: nút "Nối Telegram" mở https://t.me/<bot>?start=<mã nối>. Người dùng bấm Start trong Telegram → bot nhận "/start <mã>".
Máy chủ đọc tin bằng getUpdates (KHÔNG cần webhook: máy chủ miễn phí ngủ khi vắng, và không phải đăng ký URL với Telegram),
kiểm chữ ký của mã → biết đúng tài khoản nào → lưu chat_id thành kênh "telegram", trả lời ngay trong Telegram.

Mã nối: "u<id>_<hạn base36>_<6 hex ngẫu nhiên + 16 hex HMAC>" — Telegram chỉ cho 1–64 ký tự [A-Za-z0-9_-]. Hết hạn sau 30 phút; ai đoán
mã cũng không nối được tài khoản người khác (chữ ký bằng khoá bí mật của máy chủ).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.request

from sqlalchemy import select
from sqlalchemy.orm import Session

TTL_S = 30 * 60
TIMEOUT = 10
_bot_cache: dict[str, tuple[float, str | None]] = {}


def _token() -> str | None:
    return os.environ.get("TERRATWIN_TELEGRAM_TOKEN") or None


def _secret() -> bytes:
    from app.auth import _SECRET
    return (_SECRET if isinstance(_SECRET, str) else str(_SECRET)).encode("utf-8")


def _sig(uid: int, exp36: str, nonce: str) -> str:
    return hmac.new(_secret(), f"tg-link:{uid}:{exp36}:{nonce}".encode(), hashlib.sha256).hexdigest()[:16]


def make_code(user_id: int, now: float | None = None) -> str:
    """Mỗi lần một mã KHÁC (phần ngẫu nhiên): hai lần bấm trong cùng giây không ra cùng một mã đã bị đánh dấu dùng rồi."""
    exp36 = _b36(int((now if now is not None else time.time()) + TTL_S))
    nonce = secrets.token_hex(3)
    return f"u{int(user_id)}_{exp36}_{nonce}{_sig(int(user_id), exp36, nonce)}"


def read_code(code: str, now: float | None = None) -> int | None:
    """id tài khoản, hoặc None khi mã sai dạng / sai chữ ký / hết hạn."""
    try:
        head, exp36, tail = (code or "").strip().split("_")
        if not head.startswith("u") or len(tail) != 22 or any(c not in "0123456789abcdef" for c in tail):
            return None
        uid = int(head[1:])
        exp = int(exp36, 36)
        if not hmac.compare_digest(tail[6:], _sig(uid, exp36, tail[:6])):
            return None
    except (ValueError, AttributeError, TypeError):
        return None
    if (now if now is not None else time.time()) > exp:
        return None
    return uid


def _b36(n: int) -> str:
    s = ""
    while True:
        n, r = divmod(n, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
        if n == 0:
            return s


def _api(method: str, body: dict | None = None) -> dict | None:
    tok = _token()
    if not tok:
        return None
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}",
                                 data=json.dumps(body or {}).encode("utf-8"), headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8") or "{}")
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    return data if data.get("ok") else None


def bot_username() -> str | None:
    """Tên bot (hỏi Telegram getMe từ chính token — không cần thêm biến môi trường). Nhớ 6 giờ."""
    tok = _token()
    if not tok:
        return None
    hit = _bot_cache.get(tok)
    if hit and time.time() - hit[0] < 6 * 3600 and hit[1]:
        return hit[1]
    d = _api("getMe")
    name = (d or {}).get("result", {}).get("username") if d else None
    _bot_cache[tok] = (time.time(), name)
    return name


def link_url(user_id: int) -> tuple[str, str] | None:
    """(url, mã) — hoặc None khi chưa hỏi được tên bot."""
    name = bot_username()
    if not name:
        return None
    code = make_code(user_id)
    return f"https://t.me/{name}?start={code}", code


def _kenh_url() -> str:
    """Chỗ nối kênh: trang Tài khoản → Kênh nhận cảnh báo (/tai-khoan#kenh, v1.72.1 — ai đăng nhập cũng vào được). Chưa đặt gốc
    URL công khai thật → chỉ đường bằng chữ, không gửi link localhost (rà mã PR #176)."""
    from app.services import onetap
    base = onetap.public_base()
    return f"{base}/tai-khoan#kenh" if base else "Tài khoản → Kênh nhận cảnh báo"


def _reply(chat_id: int | str, text: str) -> None:
    _api("sendMessage", {"chat_id": chat_id, "text": text})


def _used_key(code: str) -> str:
    return "tg-link-used:" + hashlib.sha256(code.encode("utf-8")).hexdigest()[:32]


def code_owner_linked(code: str, user_id: int) -> bool:
    """Mã nối NÀY đã được dùng cho ĐÚNG tài khoản này chưa (giao diện hỏi lặp theo mã — không theo "có kênh Telegram bất kỳ"
    — nên nối thêm Telegram thứ hai không báo xong nhầm; rà mã PR #175)."""
    from app.services import cache_store
    v = cache_store.get(_used_key(code))
    return bool(v) and int(v.get("u", -1)) == int(user_id)


def _handle(db: Session, m: dict) -> int | None:
    from app.db import NotifyChannel, User
    from app.services import cache_store
    text = (m.get("text") or "").strip()
    chat = m.get("chat") or {}
    cid = chat.get("id")
    if cid is None or not text.startswith("/start"):
        return None
    if chat.get("type") not in (None, "private"):
        # nhóm / kênh: cảnh báo kèm link thửa không được lọt vào nhóm đông người (rà mã PR #175)
        _reply(cid, "TerraTwin chỉ nối Telegram trong tin nhắn riêng với bot — mở bot và bấm Start ở đó.")
        return None
    parts = text.split(maxsplit=1)
    code = parts[1].strip() if len(parts) > 1 else ""
    uid = read_code(code) if code else None
    if uid is not None and cache_store.get(_used_key(code)):
        uid = None                                   # mã dùng MỘT lần: link bị lộ không thêm được người nhận khác
    if uid is None or db.get(User, uid) is None:     # tài khoản đã xoá → không gắn kênh mồ côi
        _reply(cid, "Chào bạn! Để nhận cảnh báo thửa đất qua Telegram: mở TerraTwin → Kênh nhận cảnh báo (" + _kenh_url() + ") → "
                    "Telegram → bấm \"Mở Telegram và nối\". (Mỗi mã nối dùng một lần, hết hạn sau 30 phút — bấm lại nút để lấy mã mới.)")
        return None
    has = db.execute(select(NotifyChannel).where(NotifyChannel.user_id == uid, NotifyChannel.kind == "telegram",
                                                 NotifyChannel.target == str(cid))).scalars().first()
    if has is None:
        db.add(NotifyChannel(user_id=uid, kind="telegram", target=str(cid), min_level="warning"))
    else:
        has.enabled = 1
    db.commit()
    cache_store.put(_used_key(code), {"u": uid}, ttl_seconds=TTL_S + 60)
    _reply(cid, "Đã nối TerraTwin ✅ Cảnh báo của các thửa bạn lưu (mức \"cảnh báo\" trở lên, khi bạn bật nhận cảnh báo) sẽ tới "
                "đây, kèm link mở đúng thửa. Tắt kênh: " + _kenh_url())
    return uid


def process_updates(db: Session, updates: list[dict] | None = None) -> list[int] | None:
    """Đọc tin mới của bot (getUpdates), nối mọi "/start <mã>" hợp lệ. Trả danh sách id tài khoản vừa nối; None khi KHÔNG hỏi
    được Telegram (giao diện báo lỗi thay vì cứ chờ — rà mã PR #175). Một tin hỏng bị bỏ qua, không chặn các tin sau; tin đã
    xử lý được xác nhận (offset) để lượt sau không đọc lại."""
    fetched = updates is None
    if updates is None:
        d = _api("getUpdates", {"timeout": 0, "allowed_updates": ["message"]})
        if d is None:
            return None
        updates = d.get("result") or []
    linked: list[int] = []
    last = None
    for u in updates:
        last = u.get("update_id", last)
        try:
            uid = _handle(db, u.get("message") or {})
        except Exception:  # noqa: BLE001 — một tin hỏng không được chặn việc nối của người khác
            db.rollback()
            uid = None
        if uid is not None:
            linked.append(uid)
    if fetched and last is not None:
        _api("getUpdates", {"offset": int(last) + 1, "timeout": 0})   # xác nhận đã đọc — lượt sau không xử lý lại
    return linked
