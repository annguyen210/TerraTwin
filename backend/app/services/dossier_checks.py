"""ĐẾM LƯỢT BÊN KHÁC KIỂM HỒ SƠ (3/12/2026).

Chủ hồ sơ (nông hộ, người bán đất) thấy "đã được kiểm X lần bởi người khác" — bằng chứng người mua, ngân hàng, bên nhập
khẩu thật sự mở và kiểm hồ sơ. Đây là cơ chế lan truyền: người bán gửi link/QR → người mua kiểm → người bán thấy số tăng.

Đếm TRUNG THỰC, không thổi phồng:
  · Không tính chủ hồ sơ: tài khoản đã phát hành (user_id) và trình duyệt đã phát hành (frontend gửi self=1).
  · Không tính tài khoản QUẢN TRỊ (4/12/2026): nhân viên mở hồ sơ để hỗ trợ không phải "bên khác kiểm" — như phễu người dùng.
  · Không tính máy tự động: trình duyệt không đầu, bot, công cụ dòng lệnh, cờ E2E.
  · Một thiết bị tối đa 1 lượt/ngày/hồ sơ — mở lại 10 lần vẫn là 1.
Riêng tư: chỉ lưu sha256(bí mật | ngày | IP | trình duyệt) cắt 32 ký tự; ngày nằm trong mã băm nên không nối được một người
qua các ngày, và không ai (kể cả quản trị) đọc ngược ra IP.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import DossierCheck

_BOT = re.compile(r"HeadlessChrome|Playwright|bot\b|crawler|spider|preview|facebookexternalhit|Zalo.*Bot|curl/|python-|"
                  r"Go-http|okhttp|axios|node-fetch|wget", re.I)
_FALLBACK = secrets.token_hex(16)       # khi chưa đặt TERRATWIN_SECRET (máy dev): đổi mỗi lần khởi động — chỉ ảnh hưởng chống trùng
VIAS = ("web", "file", "ai")


def _client_ip(request) -> str:
    from app.main import _client_ip as ip
    try:
        return ip(request)
    except Exception:  # noqa: BLE001
        return "?"


def is_automated(request) -> bool:
    ua = request.headers.get("user-agent", "")
    return (not ua or bool(_BOT.search(ua)) or request.query_params.get("e2e") == "1"
            or "tt_e2e" in request.headers.get("cookie", ""))


def record(db: Session, dossier_id: str, request, via: str, *, owner_id: int | None = None,
           viewer_id: int | None = None, viewer_role: str | None = None) -> bool:
    """Ghi một lượt kiểm nếu là BÊN KHÁC thật. Trả True khi là lượt mới. Lỗi ghi không bao giờ làm hỏng việc xem hồ sơ."""
    if via not in VIAS:
        raise ValueError(via)
    if request.query_params.get("self") == "1" or is_automated(request):
        return False
    if owner_id is not None and viewer_id is not None and owner_id == viewer_id:
        return False
    if viewer_role == "admin":
        return False
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    secret = os.environ.get("TERRATWIN_SECRET") or _FALLBACK
    raw = f"{secret}|{day}|{_client_ip(request)}|{request.headers.get('user-agent', '')}"
    visitor = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
    try:
        db.add(DossierCheck(dossier_id=dossier_id, day=day, visitor=visitor, via=via))
        db.commit()
        return True
    except IntegrityError:               # thiết bị này đã được tính hôm nay
        db.rollback()
        return False
    except Exception:  # noqa: BLE001 — đếm là phần thêm
        db.rollback()
        return False


def summary(db: Session, dossier_id: str) -> dict:
    rows = db.execute(select(DossierCheck.via, func.count(), func.max(DossierCheck.day))
                      .where(DossierCheck.dossier_id == dossier_id).group_by(DossierCheck.via)).all()
    by = {v: int(n) for v, n, _ in rows}
    last = max((d for _, _, d in rows if d), default=None)
    return {"others": sum(by.values()), "by_via": {v: by.get(v, 0) for v in VIAS}, "last": last}


def counts(db: Session, ids: list[str]) -> dict[str, int]:
    """Số lượt kiểm của nhiều hồ sơ một lần (bảng tiến độ HTX)."""
    if not ids:
        return {}
    rows = db.execute(select(DossierCheck.dossier_id, func.count()).where(DossierCheck.dossier_id.in_(ids))
                      .group_by(DossierCheck.dossier_id)).all()
    return {d: int(n) for d, n in rows}
