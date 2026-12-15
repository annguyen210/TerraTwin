"""KẾT LUẬN NÀY CÓ ĐÚNG VỚI THỰC TẾ KHÔNG? (v1.23.0, 15/12/2026)

Người dùng đối chiếu từng kết luận của TerraTwin ở thửa của họ với điều họ biết tận mắt. Đây là cách duy nhất đo phần mềm
sát thực tế đến đâu với NGƯỜI DÙNG THẬT — tách riêng khỏi số kiểm định đăng ký trước (nhãn radar, nhãn người độc lập).

Khuôn giống xác nhận đợt nước (/api/water/confirm): cần đăng nhập, một người một câu cho mỗi loại kết luận ở mỗi ô ~100 m,
bấm lại = sửa; số công khai CHỈ là số đếm, không lộ ai trả lời gì; ghi chú (vì sao sai) chỉ chủ tài khoản và quản trị xem.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import auth
from app.db import User, VerdictCheck, get_session
from app.services.reqlang import tr

router = APIRouter()

KINDS = {
    "flood": ("Ngập / nước phủ", "Flooding / water cover"),
    "land": ("Loại đất & lớp phủ", "Land type & cover"),
    "crop": ("Cây trồng / mùa vụ", "Crop / season"),
    "headline": ("Câu kết luận đầu hồ sơ", "Passport headline"),
}


class VerdictIn(BaseModel):
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.0)
    kind: str = Field(pattern=r"^(flood|land|crop|headline)$")
    answer: str = Field(pattern=r"^(yes|no|unsure)$")
    note: str | None = Field(default=None, max_length=280)


def _cell(lat: float, lon: float) -> str:
    return f"{lat:.3f},{lon:.3f}"


MIN_FOR_RATE = 10


def agree_rate(yes: int, no: int) -> float | None:
    """Tỉ lệ "đúng" trên các câu đã chọn đúng/sai; dưới MIN_FOR_RATE câu thì None ("chưa đủ") — không khoe tỉ lệ từ 2–3 câu."""
    n = yes + no
    return round(yes / n, 3) if n >= MIN_FOR_RATE else None


@router.post("/api/verdict/check")
def verdict_check(body: VerdictIn, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    cell = _cell(body.lat, body.lon)
    note = (body.note or "").strip() or None
    row = db.query(VerdictCheck).filter(VerdictCheck.user_id == user.id, VerdictCheck.cell == cell,
                                        VerdictCheck.kind == body.kind).first()
    if row is None:
        db.add(VerdictCheck(user_id=user.id, lat=body.lat, lon=body.lon, cell=cell, kind=body.kind, answer=body.answer, note=note))
    else:
        row.answer, row.note, row.updated_at = body.answer, note, datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return {"ok": True, "kind": body.kind, "answer": body.answer,
            "message": tr("Cảm ơn — đã ghi. Câu trả lời của người dùng thật được đếm công khai trên trang Mô hình.",
                          "Thanks — recorded. Real users' answers are counted publicly on the Models page.")}


@router.get("/api/verdict/checks")
def verdict_checks(lat: float, lon: float, user: User | None = Depends(auth.optional_user),
                   db: Session = Depends(get_session)) -> dict:
    """Số đếm ở một thửa (ô ~100 m) theo loại kết luận + câu của chính mình (khi đăng nhập)."""
    out = {k: {"yes": 0, "no": 0, "unsure": 0, "mine": None} for k in KINDS}
    for r in db.query(VerdictCheck).filter(VerdictCheck.cell == _cell(lat, lon)).all():
        if r.kind not in out:
            continue
        out[r.kind][r.answer] += 1
        if user is not None and r.user_id == user.id:
            out[r.kind]["mine"] = r.answer
    return {"kinds": out}


@router.get("/api/verdict/stats")
def verdict_stats(db: Session = Depends(get_session)) -> dict:
    """Tổng công khai: mỗi loại kết luận bao nhiêu câu đúng / sai / không chắc, từ bao nhiêu người, ở bao nhiêu thửa.
    Tỉ lệ đúng chỉ tính trên câu 'đúng' + 'sai' và chỉ khi có từ 10 câu trở lên (ít hơn thì ghi 'chưa đủ')."""
    rows = db.query(VerdictCheck).all()
    out = {}
    for k, (vi, en) in KINDS.items():
        rs = [r for r in rows if r.kind == k]
        yes, no = sum(r.answer == "yes" for r in rs), sum(r.answer == "no" for r in rs)
        out[k] = {"label": tr(vi, en), "yes": yes, "no": no, "unsure": sum(r.answer == "unsure" for r in rs),
                  "users": len({r.user_id for r in rs}), "plots": len({r.cell for r in rs}), "agree_rate": agree_rate(yes, no)}
    return {"kinds": out, "min_for_rate": MIN_FOR_RATE, "total": len(rows)}
