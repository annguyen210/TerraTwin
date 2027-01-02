"""NỐI TELEGRAM MỘT CHẠM (v1.72.0).

Trước đây: máy chủ đã gửi thẳng được tin Telegram (notify.send_telegram theo chat_id), nhưng giao diện bảo người dùng tự lấy
chat_id qua @userinfobot rồi TỰ DỰNG webhook trung gian — người thường không làm nổi, nên không ai nối.

Nay: nút "Nối Telegram" mở https://t.me/<bot>?start=<mã nối>. Người dùng bấm Start trong Telegram → bot nhận "/start <mã>".
Máy chủ đọc tin bằng getUpdates (KHÔNG cần webhook: máy chủ miễn phí ngủ khi vắng, và không phải đăng ký URL với Telegram),
kiểm chữ ký của mã → biết đúng tài khoản nào → lưu chat_id thành kênh "telegram", trả lời ngay trong Telegram.

Mã nối: "u<id>_<hạn base36>_<16 ký tự hex HMAC>" — Telegram chỉ cho 1–64 ký tự [A-Za-z0-9_-]. Hết hạn sau 30 phút; ai đoán
mã cũng không nối được tài khoản người khác (chữ ký bằng khoá bí mật của máy chủ).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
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


def _sig(uid: int, exp36: str) -> str:
    return hmac.new(_secret(), f"tg-link:{uid}:{exp36}".encode(), hashlib.sha256).hexdigest()[:16]


def make_code(user_id: int, now: float | None = None) -> str:
    exp36 = _b36(int((now if now is not None else time.time()) + TTL_S))
    return f"u{int(user_id)}_{exp36}_{_sig(int(user_id), exp36)}"


def read_code(code: str, now: float | None = None) -> int | None:
    """id tài khoản, hoặc None khi mã sai dạng / sai chữ ký / hết hạn."""
    try:
        head, exp36, sig = (code or "").strip().split("_")
        if not head.startswith("u"):
            return None
        uid = int(head[1:])
        exp = int(exp36, 36)
    except (ValueError, AttributeError):
        return None
    if not hmac.compare_digest(sig, _sig(uid, exp36)):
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


def link_url(user_id: int) -> str | None:
    name = bot_username()
    return f"https://t.me/{name}?start={make_code(user_id)}" if name else None


def _reply(chat_id: int | str, text: str) -> None:
    _api("sendMessage", {"chat_id": chat_id, "text": text})


def process_updates(db: Session, updates: list[dict] | None = None) -> list[int]:
    """Đọc tin mới của bot (getUpdates), nối mọi "/start <mã>" hợp lệ. Trả danh sách id tài khoản vừa nối. Idempotent: cùng
    tài khoản + cùng chat_id không tạo kênh thứ hai; tin đã xử lý được xác nhận (offset) để không đọc lại."""
    from app.db import NotifyChannel
    fetched = updates is None
    if updates is None:
        d = _api("getUpdates", {"timeout": 0, "allowed_updates": ["message"]})
        updates = (d or {}).get("result") or []
    linked: list[int] = []
    last = None
    for u in updates:
        last = u.get("update_id", last)
        m = u.get("message") or {}
        text = (m.get("text") or "").strip()
        chat = (m.get("chat") or {}).get("id")
        if chat is None or not text.startswith("/start"):
            continue
        parts = text.split(maxsplit=1)
        uid = read_code(parts[1]) if len(parts) > 1 else None
        if uid is None:
            _reply(chat, "Chào bạn! Để nhận cảnh báo thửa đất qua Telegram: mở TerraTwin → Tài khoản → Kênh nhận cảnh báo → "
                         "bấm \"Nối Telegram\". (Mã nối cũ hết hạn sau 30 phút — bấm lại nút để lấy mã mới.)")
            continue
        has = db.execute(select(NotifyChannel).where(NotifyChannel.user_id == uid, NotifyChannel.kind == "telegram",
                                                     NotifyChannel.target == str(chat))).scalars().first()
        if has is None:
            db.add(NotifyChannel(user_id=uid, kind="telegram", target=str(chat), min_level="warning"))
        else:
            has.enabled = 1
        db.commit()
        linked.append(uid)
        _reply(chat, "Đã nối TerraTwin ✅ Từ giờ cảnh báo của các thửa bạn lưu (mức \"cảnh báo\" trở lên) sẽ tới đây, kèm link "
                     "mở đúng thửa. Tắt / đổi mức: TerraTwin → Tài khoản → Kênh nhận cảnh báo.")
    if fetched and last is not None:
        _api("getUpdates", {"offset": int(last) + 1, "timeout": 0})   # xác nhận đã đọc — lượt sau không xử lý lại
    return linked
