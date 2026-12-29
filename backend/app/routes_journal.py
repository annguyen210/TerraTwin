"""GĐ6 — nhật ký thửa ("từ lần mở trước có gì đổi") và so sánh 2–4 thửa.

Xem services/plot_journal.py và services/plot_compare.py.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app import auth
from app.db import Plot, User, get_session
from app.services import plot_compare, plot_journal, reqlang

router = APIRouter(tags=["journal"])


def _own(db: Session, user: User, plot_id: int) -> Plot:
    p = db.get(Plot, plot_id)
    if p is None or p.user_id != user.id:
        raise HTTPException(404, reqlang.tr("Không tìm thấy thửa này.", "Plot not found."))
    return p


@router.get("/api/plots/{plot_id}/journal")
def get_journal(plot_id: int, fast: bool = False, since: str | None = None, lang: str = "vi",
                user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Nhật ký thửa từ lần mở trước. `fast=1`: chỉ sự kiện trong CSDL (cảm biến, câu trả lời, ảnh, cảnh
    báo) — giao diện gọi mỗi vài giây để số đo cảm biến hiện lên trong 10 giây."""
    reqlang.set_lang(lang)
    p = _own(db, user, plot_id)
    when = None
    if since:
        try:
            when = datetime.fromisoformat(since.rstrip("Z"))
        except ValueError:
            raise HTTPException(422, reqlang.tr("Thời điểm không hợp lệ.", "Invalid timestamp."))
    return plot_journal.journal(db, user.id, p, since=when, fast=fast)


@router.get("/api/journal/public")
def public_journal(lat: float, lon: float, days: int = 7, lang: str = "vi") -> dict:
    """Nhật ký công khai của một toạ độ + nhật ký sống các thửa mẫu — KHÔNG cần đăng nhập (tab Canh đất).
    Không trừ hạn mức sàng lọc: chỉ mưa + tìm cảnh radar, cache theo (toạ độ, ngày)."""
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, reqlang.tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
    return plot_journal.public_journal(round(lat, 4), round(lon, 4), days=max(1, min(days, 30)))


@router.get("/api/journal/samples")
def journal_samples() -> dict:
    """Bản ghi mới nhất của nhật ký sống các thửa mẫu (nhánh journal-log) — cho trang Hôm nay khi chưa có thửa."""
    return {"samples": plot_journal.live_samples()}


@router.post("/api/plots/{plot_id}/journal/seen")
def journal_seen(plot_id: int, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """Đánh dấu đã xem — lần mở sau nhật ký chỉ kể từ thời điểm này."""
    p = _own(db, user, plot_id)
    return {"seen_at": plot_journal.mark_seen(user.id, p.id)}


class Pt(BaseModel):
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.5)
    name: str = Field(default="", max_length=80)


class CompareIn(BaseModel):
    points: list[Pt] = Field(min_length=2, max_length=4)

    @field_validator("points")
    @classmethod
    def _distinct(cls, v: list[Pt]) -> list[Pt]:
        if len({(round(p.lat, 5), round(p.lon, 5)) for p in v}) != len(v):
            raise ValueError("các thửa phải khác nhau")
        return v


@router.post("/api/compare")
def compare(body: CompareIn, request: Request, lang: str = "vi",
            user: User | None = Depends(auth.optional_user)) -> dict:
    """So sánh 2–4 thửa — không cần đăng nhập (người mua đang cân hai tin đăng); tính như thao tác nặng."""
    reqlang.set_lang(lang)
    from app.routes_eudr import enforce_quota
    enforce_quota("screen", request, user)
    return plot_compare.compare([p.model_dump() for p in body.points])


@router.get("/api/report/plot")
def plot_report(request: Request, lat: float, lon: float, lang: str = "vi",
                user: User | None = Depends(auth.optional_user)) -> dict:
    """BÁO CÁO THẨM ĐỊNH một thửa cho ngân hàng, bảo hiểm (6/12/2026) — ghép dịch vụ đã kiểm định, mỗi số ghi nguồn,
    mã vân tay SHA-256 của nội dung, QR tới bản trên web. Không cần đăng nhập; tính như thao tác nặng (cùng hạn mức So sánh)."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(422, "lat/lon")
    reqlang.set_lang(lang)
    from app.routes_eudr import enforce_quota
    from app.services import onetap, plot_report as pr
    enforce_quota("screen", request, user)
    return pr.build(lat, lon, f"{onetap.base_url()}/bao-cao?lat={lat:.6f}&lon={lon:.6f}")


@router.get("/api/ready-pack")
def ready_pack(request: Request, lat: float, lon: float, lang: str = "vi",
               user: User | None = Depends(auth.optional_user)) -> dict:
    """GÓI SẴN SÀNG THIÊN TAI (6/12/2026) — vài KB để điện thoại cất sẵn lúc còn sóng, xem được khi mất mạng: chỗ đất cao
    gần nhất, nguy cơ 7 ngày tới (kèm giờ đọc + hạn), địa hình, 10 năm sạt lở/lũ, dấu hiệu nhận biết, số khẩn cấp."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(422, "lat/lon")
    reqlang.set_lang(lang)
    from app.routes_eudr import enforce_quota
    from app.services import ready_pack as rp
    enforce_quota("screen", request, user)
    from app.services import onetap
    return rp.build(lat, lon, f"{onetap.base_url()}/san-sang?lat={lat:.5f}&lon={lon:.5f}")


@router.get("/api/landcover/change")
def landcover_change(lat: float, lon: float, request: Request, lang: str = "vi",
                     user: User | None = Depends(auth.optional_user)) -> dict:
    """GĐ5 — loại đất 2021 so với năm mới nhất, bằng AlphaEarth + bộ phân loại đã qua kiểm định đăng ký trước.
    DỰ ĐOÁN, tham khảo — không vào hồ sơ ký. Mỗi lượt có thể tải vài MB vectơ → tính hạn mức như một lượt quét."""
    from app.services import aef_landuse, cache_store
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, reqlang.tr("Ngoài phạm vi Việt Nam.", "Outside Vietnam."))
    m = aef_landuse.model()
    if m is not None and cache_store.get(cache_store.make_key("aef-lc", round(lat, 5), round(lon, 5), m.get("miou_test"))) is None:
        from app.routes_eudr import enforce_quota
        enforce_quota("screen", request, user)
    return aef_landuse.change(lat, lon)


@router.get("/api/analogs")
def analogs_near(lat: float, lon: float, request: Request, lang: str = "vi",
                 user: User | None = Depends(auth.optional_user)) -> dict:
    """Đợt E — Nơi giống thửa này: 8 nơi giống nhất trong 1 098 điểm đã đo radar (AlphaEarth 2025, tìm chính xác), 8 điểm đo
    gần nhất (cây KD) và ảnh độ giống quanh thửa. Lần đầu tải vài MB vectơ → tính hạn mức như một lượt quét."""
    from app.services import analogs, cache_store
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, reqlang.tr("Ngoài phạm vi Việt Nam.", "Outside Vietnam."))
    key = analogs.cache_key(lat, lon)
    if key is not None and cache_store.get(key) is None:
        from app.routes_eudr import enforce_quota
        enforce_quota("screen", request, user)
    return analogs.similar(lat, lon)


@router.get("/api/flood-susceptibility")
def flood_susceptibility_at(lat: float, lon: float, lang: str = "vi") -> dict:
    """v1.61.0 — khả năng ngập theo độ cao (mô hình v3 đã qua cổng, AUC 0,82) KÈM khoảng 95 % do số điểm mẫu có hạn
    (Hessian + Jacobian, đối chiếu bootstrap — ops/flood_susceptibility_uncertainty.py). Xếp hạng, không phải xác suất ngập."""
    from app.services import flood_susceptibility as fs
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, reqlang.tr("Ngoài phạm vi Việt Nam.", "Outside Vietnam."))
    r = fs.assess(lat, lon)
    if r is None:
        raise HTTPException(503, reqlang.tr("Chưa đọc được độ cao của thửa — thử lại sau.", "Could not read the plot's elevation — try later."))
    return {**r, "sentence": fs.sentence(r)}


@router.get("/api/basemap/meta")
def basemap_meta(lat: float, lon: float, lang: str = "vi") -> dict:
    """Ngày chụp, độ phân giải, nguồn của ẢNH NỀN độ phân giải cao (Esri World Imagery) dưới thửa — ảnh nền không phải
    ảnh hôm nay, nên phải nói nó cũ bao nhiêu (services/basemap.py)."""
    from app.services import basemap
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, reqlang.tr("Ngoài phạm vi Việt Nam.", "Outside Vietnam."))
    r = basemap.meta(lat, lon)
    if r is None:
        raise HTTPException(503, reqlang.tr("Chưa đọc được thông tin ảnh nền — thử lại sau.", "Could not read basemap info — try later."))
    return r


@router.get("/api/optical/ndmi10")
def ndmi10(lat: float, lon: float, request: Request, lang: str = "vi",
           user: User | None = Depends(auth.optional_user)) -> dict:
    """S10 ① — NDMI 10 m trong thửa: B11 20 m làm sắc bằng các băng 10 m đã đo (s2_sharpen_protocol.json). Chỉ có khi
    phép kiểm Wald đăng ký trước ĐẠT. Tham khảo — không vào hồ sơ ký."""
    from app.services import cache_store, s2_sharpen
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, reqlang.tr("Ngoài phạm vi Việt Nam.", "Outside Vietnam."))
    if not s2_sharpen.available():
        return {"available": False, "reason": reqlang.tr("NDMI 10 m chưa bật (chưa qua phép kiểm đăng ký trước).",
                                                         "10 m NDMI not enabled (pre-registered check not passed).")}
    if cache_store.get(s2_sharpen.cache_key(lat, lon)) is None:
        from app.routes_eudr import enforce_quota
        enforce_quota("screen", request, user)
    r = s2_sharpen.ndmi_map(lat, lon)
    if r is None:
        raise HTTPException(503, reqlang.tr("Chưa đọc được ảnh Sentinel-2 — thử lại sau.",
                                            "Could not read Sentinel-2 imagery — try again later."))
    return r


@router.get("/api/models/cards")
def model_cards(lang: str = "vi") -> dict:
    """GĐ5 — thẻ mô hình cho mọi mô hình/quy tắc AI, kể cả cái đã trượt. Số đọc thẳng từ tệp kiểm định đã commit."""
    from app.services import model_cards as mc
    reqlang.set_lang(lang)
    return {"cards": mc.cards(),
            "rule": reqlang.tr("Ngưỡng ghi TRƯỚC khi chạy; tập giữ lại chấm một lần; trượt thì công bố và không bật.",
                               "Thresholds written BEFORE running; held-out set scored once; failures are published and stay off.")}
