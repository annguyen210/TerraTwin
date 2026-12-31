"""PHÒNG GIAO DỊCH MUA – BÁN ĐẤT (v1.68.0) — services/deal_room.py. Khoá của từng bên đi trong tiêu đề X-Deal-Key (trình duyệt đọc
từ phần sau dấu # của link, không bao giờ nằm trong đường dẫn) — nên không vào nhật ký truy cập máy chủ."""
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import auth
from app.db import DealRoom, User, get_session
from app.services import reqlang
from app.services.reqlang import tr

router = APIRouter()


class DealIn(BaseModel):
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.5)
    title: str | None = Field(default=None, max_length=160)


class DealEventIn(BaseModel):
    kind: str = Field(pattern=r"^(step|question|answer|doc|note)$")
    body: dict = Field(default_factory=dict)


def _room(db: Session, room_id: str, key: str | None) -> tuple[DealRoom, str]:
    from app.services import deal_room
    room = db.get(DealRoom, room_id) if room_id and len(room_id) <= 16 else None
    role = deal_room.role_for(room, key) if room else None
    if room is None or role is None:
        # cùng một câu cho "không có phòng" và "sai khoá" — không cho dò xem mã phòng nào tồn tại
        raise HTTPException(404, tr("Không mở được phòng — link thiếu hoặc sai khoá.", "Can't open the room — the link's key is missing or wrong."))
    return room, role


@router.post("/api/deal")
def deal_create(body: DealIn, request: Request, lang: str = "vi", db: Session = Depends(get_session),
                user: User | None = Depends(auth.optional_user)) -> dict:
    """Mở phòng cho một thửa. Không cần đăng nhập; tính hạn mức như một lượt sàng lọc (chống tạo phòng hàng loạt)."""
    from app.routes_eudr import enforce_quota
    from app.services import deal_room
    reqlang.set_lang(lang)
    enforce_quota("screen", request, user)
    # đăng nhập chỉ để có hạn mức cao hơn — phòng KHÔNG gắn tài khoản (không lưu user_id)
    room, buyer_key, seller_key = deal_room.create(db, body.lat, body.lon, body.title or "")
    return {"id": room.id, "buyer_key": buyer_key, "seller_key": seller_key}


def _private(response: Response) -> None:
    # nội dung riêng của hai bên, khoá đi trong tiêu đề riêng — trình duyệt / proxy KHÔNG được lưu đệm theo URL (rà mã PR #167)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "X-Deal-Key"


@router.get("/api/deal/{room_id}")
def deal_get(room_id: str, response: Response, lang: str = "vi", db: Session = Depends(get_session),
             x_deal_key: str | None = Header(default=None)) -> dict:
    from app.services import deal_room
    reqlang.set_lang(lang)
    room, role = _room(db, room_id, x_deal_key)
    _private(response)
    return deal_room.view(db, room, role)


@router.post("/api/deal/{room_id}/event")
def deal_event(room_id: str, body: DealEventIn, response: Response, lang: str = "vi", db: Session = Depends(get_session),
               x_deal_key: str | None = Header(default=None)) -> dict:
    from app.services import deal_room
    reqlang.set_lang(lang)
    room, role = _room(db, room_id, x_deal_key)
    _private(response)
    try:
        deal_room.add_event(db, room, role, body.kind, body.body)
    except deal_room.BadEvent as e:
        raise HTTPException(422, str(e)) from None
    return deal_room.view(db, room, role)


@router.get("/api/deal/{room_id}/export")
def deal_export(room_id: str, response: Response, lang: str = "vi", db: Session = Depends(get_session),
                x_deal_key: str | None = Header(default=None)) -> dict:
    from app.services import deal_room
    reqlang.set_lang(lang)
    room, _role = _room(db, room_id, x_deal_key)
    _private(response)
    return deal_room.export(db, room)


@router.post("/api/deal/verify")
def deal_verify(doc: Any = Body(default=None), db: Session = Depends(get_session)) -> dict:
    """Kiểm một biên bản đã xuất: chữ ký Ed25519 + tính lại chuỗi băm. Không cần khoá phòng — ai cầm biên bản cũng kiểm được."""
    from app.services import deal_room
    return deal_room.verify_export(db, doc)
