"""API LỊCH SỬ NƯỚC (radar Sentinel-1) — GĐ2 kế hoạch tổng. Xem services/water_history.py.

Lần đầu một thửa cần đọc vài trăm cảnh radar (vài phút) → chạy qua hàng đợi việc BỀN; các lần sau
trả ngay từ cache. Chỉ bật cho người dùng khi CỔNG GĐ2 đạt (data/water_gate.json: thấy đúng lũ Huế
10/2020 và miền Trung 10/2025, 0 đợt ở đất cao) — không đạt thì nói rõ là chưa bật.
"""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import auth
from app.db import User, get_session
from app.services import cache_store, jobs_db, reqlang, water_history
from app.services.reqlang import tr

router = APIRouter(tags=["water"])
GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "water_gate.json")


def gate() -> dict:
    try:
        with open(GATE, encoding="utf-8") as f:
            g = json.load(f)
        return {"passed": bool(g.get("passed")), "run_at": g.get("run_at"),
                "cases": [{"case": c["case"], "n_events": c["n_events"], "checks": c["checks"]} for c in g.get("cases", [])]}
    except (OSError, ValueError):
        return {"passed": False, "run_at": None, "cases": []}


class WaterIn(BaseModel):
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.0)


@router.get("/api/water/status")
def water_status(lang: str = "vi") -> dict:
    reqlang.set_lang(lang)
    g = gate()
    return {"enabled": g["passed"], "gate": g, "method": {"water_db": water_history.WATER_DB, "drop_db": water_history.DROP_DB,
            "merge_gap_days": water_history.MERGE_GAP_DAYS, "collection": water_history.COLLECTION}}


class DamageIn(BaseModel):
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.0)
    start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    area_ha: float | None = Field(default=None, gt=0, le=10_000)


@router.post("/api/damage-report")
def damage_report_api(body: DamageIn, request: Request, lang: str = "vi", user: User = Depends(auth.current_user),
                      db: Session = Depends(get_session)) -> dict:
    """v1.50.0 — Hồ sơ thiệt hại thiên tai cho MỘT đợt nước của thửa (radar + mưa ERA5 + cây trồng trước–sau + báo chí), ký Ed25519.
    Đòi đăng nhập (hồ sơ ký số) + một lượt hạn mức sàng lọc (gọi Sentinel-2 + ERA5). services/damage_report."""
    from app.routes_eudr import enforce_quota
    from app.services import damage_report as dr
    reqlang.set_lang(lang)
    _h, ev = dr._events(body.lat, body.lon)                  # chỉ bộ đệm — kiểm có đợt trước khi trừ hạn mức (rà mã PR #145)
    if ev and (body.start is None or any(e["start"] == body.start for e in ev)):
        enforce_quota("screen", request, user)
    rep = dr.build(body.lat, body.lon, body.start, body.area_ha)
    return dr.sign(db, rep) if rep.get("available") else rep


@router.get("/api/damage-report/events")
def damage_events(lat: float, lon: float, lang: str = "vi") -> dict:
    """Các đợt nước radar ĐÃ đọc của thửa (chỉ bộ đệm, không khởi chạy việc đọc) — để chọn đợt lập hồ sơ thiệt hại."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
    from app.services import damage_report as dr
    reqlang.set_lang(lang)
    h, ev = dr._events(lat, lon)
    return {"read": h is not None and bool(h.get("available")),
            "events": [{"start": e["start"], "end": e.get("end") or e["start"], "n_scenes": e.get("n_scenes", 1),
                        "flag_pct": e.get("flag_pct"), "cover": e.get("peak_cover")} for e in reversed(ev)]}


class DamageVerifyIn(BaseModel):
    report: dict


@router.post("/api/damage-report/verify")
def damage_report_verify(body: DamageVerifyIn, db: Session = Depends(get_session)) -> dict:
    """Kiểm chữ ký một hồ sơ thiệt hại (công khai — ai nhận hồ sơ cũng tự kiểm được: UBND xã, công ty bảo hiểm)."""
    from app.services import damage_report as dr
    ok = dr.verify(db, body.report)
    return {"valid": ok, "key_id": body.report.get("key_id"),
            "message": tr("Chữ ký hợp lệ — nội dung đúng như lúc TerraTwin phát hành.", "Valid signature — content is exactly as TerraTwin issued it.")
            if ok else tr("Chữ ký KHÔNG hợp lệ — hồ sơ đã bị sửa hoặc không do TerraTwin phát hành.",
                          "INVALID signature — the report was altered or not issued by TerraTwin.")}


@router.get("/api/land-change")
def land_change_api(lat: float, lon: float, request: Request, lang: str = "vi",
                    user: User | None = Depends(auth.optional_user)) -> dict:
    """v1.49.0 — Canh đất từ xa: đổi khác theo năm (AlphaEarth, phân vị so với đất quanh) + gần đây (Sentinel-2 cùng kỳ năm
    trước). Bộ đệm theo tháng. services/land_change."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
    from app.routes_eudr import enforce_quota
    from app.services import cache_store, land_change
    reqlang.set_lang(lang)
    # tải vài MB vectơ AlphaEarth + ảnh Sentinel-2 cho thửa CHƯA có trong bộ đệm tháng → tính một lượt hạn mức sàng lọc
    if cache_store.get(land_change.cache_key(lat, lon)) is None:
        enforce_quota("screen", request, user)
    return land_change.assess(lat, lon)


@router.get("/api/site-brief")
def site_brief(lat: float, lon: float, lang: str = "vi") -> dict:
    """v1.48.0 — Đi xem đất: đường mặt trời (NOAA), tiện ích gần nhất (OSM), địa hình, nước (chỉ bộ đệm). services/site_visit."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
    from app.services import site_visit
    reqlang.set_lang(lang)
    return site_visit.brief(lat, lon)


@router.get("/api/water/quick")
def water_quick(lat: float, lon: float) -> dict:
    """Điểm chặn 5 (26/12/2026): thửa MỚI đợi radar ~1–2 phút (461 cảnh từ 2017, máy chủ miễn phí). Trong lúc đó trả ngay
    những gì biết được trong vài giây — KHÔNG phải kết luận ngập: radar có mù ở khung đo không (ESA WorldCover), xếp hạng dễ
    ngập theo độ cao, báo chí ghi đúng huyện ngập, người dân báo (≥ 3 người). Lỗi từng nguồn → bỏ phần đó."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
    from app.services import listing_check
    blind = None
    try:
        u = water_history.urban(lat, lon)
        c = None if u else water_history.canopy(lat, lon)
        if u or c:
            blind = {"kind": "urban" if u else "canopy", "note": (u or c)["note"]}
    except Exception:  # noqa: BLE001
        pass
    try:
        ctx, src = listing_check.urban_context_src(lat, lon)
    except Exception:  # noqa: BLE001
        ctx, src = "", ""
    return {"blind": blind, "context": ctx, "sources": src.strip(" ·"),
            "note": tr("Xem nhanh trong lúc radar đang đọc — chưa phải kết luận ngập của thửa.",
                       "Quick look while the radar is being read — not yet a flood verdict for the plot.")}


@router.get("/api/water/summary")
def water_summary(points: str, lang: str = "vi") -> dict:
    """Số đợt nước radar của tối đa 50 thửa (`points=lat,lon;lat,lon`), CHỈ từ bộ nhớ đệm — để mọi chỗ hiện điểm hiểm
    hoạ 7 ngày đặt lịch sử ngập cạnh điểm. Không khởi chạy việc đọc radar, không trừ hạn mức (kiểm 24/10/2026, việc 2)."""
    import re
    reqlang.set_lang(lang)
    pts = []
    for raw in points.split(";"):
        m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", raw)
        if not m or not (8.0 <= float(m[1]) <= 24.0 and 102.0 <= float(m[2]) <= 110.0):
            raise HTTPException(422, tr("Toạ độ không hợp lệ (dạng lat,lon;lat,lon trong Việt Nam).",
                                        "Invalid coordinates (lat,lon;lat,lon within Vietnam)."))
        pts.append((float(m[1]), float(m[2])))
    if not 1 <= len(pts) <= 50:
        raise HTTPException(422, tr("Từ 1 đến 50 thửa mỗi lần.", "Between 1 and 50 plots per request."))
    if not gate()["passed"]:
        return {"enabled": False, "items": []}
    return {"enabled": True, "items": [water_history.summary(la, lo) for la, lo in pts]}


@router.post("/api/water/history")
def water_history_start(body: WaterIn, request: Request, lang: str = "vi",
                        user: User | None = Depends(auth.optional_user),
                        db: Session = Depends(get_session)) -> dict:
    reqlang.set_lang(lang)
    if not gate()["passed"]:
        raise HTTPException(409, tr("Lịch sử nước radar chưa bật: chưa qua cổng kiểm chứng (lũ Huế 10/2020, miền Trung 10/2025, đất cao 0 đợt).",
                                    "Radar water history not enabled: it has not passed its verification gate yet."))
    hit = cache_store.get(water_history.cache_key(body.lat, body.lon))
    if hit is not None:
        return {"state": "done", "result": water_history._annotate(hit, body.lat, body.lon)}
    # Giao diện TỰ đọc khi mở thửa (mục 4 báo cáo 12/10/2026): nhiều tab / nhiều người cùng mở một thửa thì nối vào
    # việc đang chạy, không xếp thêm việc và không trừ hạn mức lần nữa.
    from app.db import Job
    label = f"Lịch sử nước {body.lat:.4f},{body.lon:.4f}"
    running = (db.query(Job).filter(Job.kind == water_history.JOB_KIND, Job.label == label,
                                   Job.state.in_(("queued", "running"))).order_by(Job.created_at.desc()).first())
    if running is not None:
        return {"state": running.state, "job_id": running.id}
    from app.routes_eudr import enforce_quota
    enforce_quota("screen", request, user)
    job_id = jobs_db.submit(db, water_history.JOB_KIND, {"lat": body.lat, "lon": body.lon}, label=label)
    return {"state": "queued", "job_id": job_id}


# Kiểm 9/12/2026 trên production: lượt cron 18:27 UTC 8/12 ghi thửa mẫu Tuệ Tĩnh "cached", vài giờ sau bản lưu (hạn 6 ngày)
# hết hạn → khách mở thửa mẫu phải chờ 1–3 phút. Cron GitHub chạy thưa hơn lịch (8–18 giờ/lần thay vì 6) nên "chỉ đọc khi
# đã mất" để hở. Nay bản lưu cũ quá 3 ngày là đọc lại ngay (chỉ tốn phần cảnh mới) — còn dư 3 ngày cho cron trễ.
DEMO_REFRESH_AGE_S = 3 * 24 * 3600


def _demo_stale(hit: dict) -> bool:
    """Bản lưu lịch sử nước đã cũ quá DEMO_REFRESH_AGE_S? Không có giờ tính (bản lưu rất cũ / dữ liệu thử) → coi là còn mới."""
    from datetime import datetime, timezone
    c = (hit or {}).get("computed")
    if not c:
        return False
    try:
        t = datetime.fromisoformat(str(c).replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - t).total_seconds() > DEMO_REFRESH_AGE_S


@router.post("/api/water/warm-demo")
def water_warm_demo(authorization: str | None = Header(default=None), x_cron_key: str | None = Header(default=None),
                    db: Session = Depends(get_session)) -> dict:
    """Hâm nóng lịch sử nước radar + loại đất AlphaEarth cho các thửa demo (services/demo_plots.py).

    Thửa nào đã có trong cache thì bỏ qua; đang đọc thì không xếp thêm. Lịch sử nước chạy qua hàng đợi bền như
    người dùng bấm; loại đất chạy tuần tự trong một luồng nền (mỗi thửa ~10–15 s, rồi nằm trong cache)."""
    import threading
    from app.db import Job
    from app.routes_data import _require_cron_or_admin
    from app.services import aef_landuse, demo_plots
    _require_cron_or_admin(authorization, x_cron_key, db)
    out = []
    for lat, lon, name in demo_plots.DEMO_PLOTS:
        hit = cache_store.get(water_history.cache_key(lat, lon))
        if hit is not None and not _demo_stale(hit):
            out.append({"name": name, "water": "cached"})
            continue
        refresh = hit is not None
        label = f"Lịch sử nước {lat:.4f},{lon:.4f}"
        running = db.query(Job).filter(Job.kind == water_history.JOB_KIND, Job.label == label,
                                       Job.state.in_(("queued", "running"))).first()
        args = {"lat": lat, "lon": lon, **({"refresh": True} if refresh else {})}
        jid = running.id if running else jobs_db.submit(db, water_history.JOB_KIND, args, label=label)
        out.append({"name": name, "water": "running" if running else ("refreshing" if refresh else "queued"), "job_id": jid})

    def _landcover():
        for lat, lon, _ in demo_plots.DEMO_PLOTS:
            try:
                aef_landuse.change(lat, lon)
            except Exception:  # noqa: BLE001 — một thửa hỏng không dừng cả lượt
                pass
    if gate()["passed"]:
        threading.Thread(target=_landcover, name="warm-landcover", daemon=True).start()
    # U-Net bản 3 (23/10/2026): ý kiến thứ hai cho từng đợt của THỬA MẪU "Xem ngay" — đúng ngày giao diện mở
    # (wettestOfEvent: cảnh trung vị VV thấp nhất của đợt). Mỗi đợt ~20 s nền (lâu hơn khi máy bận), giữ 400 ngày → tốn một lần.
    unet: dict[str, int] = {}
    from app.services import s1_unet
    if s1_unet.v3_available():
        lat, lon, _ = demo_plots.DEMO_PLOTS[0]
        h = cache_store.get(water_history.cache_key(lat, lon)) or {}
        p50 = {s[0]: s[1] for s in h.get("series") or []}
        for e in h.get("events") or []:
            ds = e.get("dates") or [e.get("start")]
            r = s1_unet.water_share_bg(lat, lon, min(ds, key=lambda d: p50.get(d, 0)))
            st = "cached" if isinstance(r, dict) else (r or "unreadable")
            unet[st] = unet.get(st, 0) + 1
    return {"plots": out, "n_cached": sum(1 for o in out if o["water"] in ("cached", "refreshing")), "n_total": len(out),
            "n_refreshing": sum(1 for o in out if o["water"] == "refreshing"), "unet_demo": unet}


class ConfirmIn(BaseModel):
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.0)
    event_start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    answer: str = Field(pattern=r"^(yes|no|unsure)$")


def _cell(lat: float, lon: float) -> str:
    return f"{lat:.3f},{lon:.3f}"


@router.post("/api/water/confirm")
def water_confirm(body: ConfirmIn, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """"Ruộng tôi có ngập đợt này không?" — sự thật mặt đất cho TỪNG đợt radar (17/10/2026). Cần đăng nhập: một người một
    câu trả lời mỗi đợt, bấm lại là sửa. "Có" ở đợt v1 "ngoài mùa" → thêm ca kiểm thật cho lớp mùa lũ v4 (season_cases).
    Không ghi vào bảng quan sát (bảng đó nuôi hiệu chuẩn ngưỡng cảnh báo theo vùng)."""
    from datetime import datetime, timezone
    from app.db import WaterConfirm
    from app.services import flood_season as fs, season_cases
    h = cache_store.get(water_history.cache_key(body.lat, body.lon))
    if not h or not any(e["start"] == body.event_start for e in h.get("events") or []):
        raise HTTPException(404, tr("Không có đợt nước này trong lịch sử radar của thửa.",
                                    "No such water event in this plot's radar history."))
    s = fs.season(body.lat, body.lon) if fs.gate_passed() else None
    v1 = fs.label(body.event_start, s) if s else None
    cell = _cell(body.lat, body.lon)
    row = db.query(WaterConfirm).filter(WaterConfirm.user_id == user.id, WaterConfirm.cell == cell,
                                        WaterConfirm.event_start == body.event_start).first()
    if row is None:
        db.add(WaterConfirm(user_id=user.id, lat=body.lat, lon=body.lon, cell=cell, event_start=body.event_start,
                            answer=body.answer, v1_label=v1))
    else:
        row.answer, row.v1_label, row.updated_at = body.answer, v1, datetime.now(timezone.utc).replace(tzinfo=None)
    case = None
    if body.answer == "yes" and v1 == "out":
        case = season_cases.capture_at(db, body.lat, body.lon, body.event_start, user.id, "event")
    db.commit()
    if case is not None:
        msg = tr("Cảm ơn — đợt này nằm ngoài mùa lũ, câu trả lời của bạn được lưu làm ca kiểm thật cho phiên bản sau.",
                 "Thanks — this event is outside the flood season; your answer is saved as a real test case for the next version.")
    else:
        msg = tr("Cảm ơn — đã ghi xác nhận của bạn cho đợt này.", "Thanks — your confirmation for this event is recorded.")
    return {"ok": True, "answer": body.answer, "v1_label": v1, "season_case": case is not None, "message": msg}


@router.get("/api/water/confirmations")
def water_confirmations(lat: float, lon: float, user: User | None = Depends(auth.optional_user),
                        db: Session = Depends(get_session)) -> dict:
    """Đếm xác nhận theo từng đợt ở thửa (gom ô ~100 m). Chỉ trả SỐ ĐẾM — không lộ ai trả lời gì; câu của chính mình
    trả riêng khi đã đăng nhập."""
    from app.db import WaterConfirm
    rows = db.query(WaterConfirm).filter(WaterConfirm.cell == _cell(lat, lon)).all()
    out: dict[str, dict] = {}
    for r in rows:
        c = out.setdefault(r.event_start, {"yes": 0, "no": 0, "unsure": 0, "mine": None})
        c[r.answer] += 1
        if user is not None and r.user_id == user.id:
            c["mine"] = r.answer
    return {"events": out}


@router.get("/api/water/field-check")
def water_field_check(db: Session = Depends(get_session)) -> dict:
    """Kiểm thực địa bộ phát hiện đợt nước (giao thức đăng ký trước 17/10/2026): tiến độ so với cỡ mẫu tối thiểu, và
    kết quả nếu đã chấm. Chỉ số đếm."""
    from app.services import field_truth
    st = field_truth.status(db)
    return {**st, "protocol": "backend/data/eval/water_field_protocol.json"}


@router.get("/api/water/scene")
def water_scene(lat: float, lon: float, date: str, lang: str = "vi") -> dict:
    """Ô ảnh radar + mặt nạ nước của cảnh chụp thửa ngày `date` — để kéo thanh thời gian trên bản đồ."""
    import re
    reqlang.set_lang(lang)
    if not gate()["passed"]:
        raise HTTPException(409, tr("Lịch sử nước radar chưa bật.", "Radar water history not enabled."))
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise HTTPException(422, tr("Toạ độ hoặc ngày không hợp lệ.", "Invalid coordinates or date."))
    s = water_history.scene(lat, lon, date)
    if s is None:
        raise HTTPException(404, tr("Không có cảnh radar nào chụp thửa vào ngày này.", "No radar scene over this plot on that day."))
    return s


@router.get("/api/water/unet")
def water_unet(lat: float, lon: float, date: str, lang: str = "vi") -> dict:
    """Ý kiến thứ hai của U-Net radar cho cảnh ngày `date` (services/s1_unet.py). Chỉ có khi phép kiểm đăng ký trước
    ĐẠT — nay là bản 3 (s1_unet_v3_protocol.json, đạt 23/10/2026); không đổi danh sách đợt, không vào hồ sơ ký.
    Bản 3 chưa có trong bộ nhớ thì chạy nền và trả {"pending": true} — giao diện hỏi lại sau `retry_after_s`."""
    import re

    from app.services import s1_unet
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise HTTPException(422, tr("Toạ độ hoặc ngày không hợp lệ.", "Invalid coordinates or date."))
    if not s1_unet.available():
        return {"available": False, "reason": tr("U-Net radar chưa bật (chưa qua phép kiểm đăng ký trước).",
                                                 "Radar U-Net not enabled (pre-registered check not passed).")}
    if s1_unet.v3_available():
        r = s1_unet.water_share_bg(lat, lon, date)
        if r == "pending":
            return {"available": True, "pending": True, "retry_after_s": 10}
    else:
        r = s1_unet.water_share(lat, lon, date)
    if r is None:
        raise HTTPException(503, tr("Chưa đọc được ảnh radar để chạy U-Net — thử lại sau.",
                                    "Could not read the radar image for the U-Net — try again later."))
    return {"available": True, **r}


def _cached_history(lat: float, lon: float) -> dict | None:
    """Lịch sử nước ĐÃ chú giải, chỉ từ bộ nhớ đệm (không khởi chạy việc đọc radar) — None nếu thửa chưa được đọc."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
    if not gate()["passed"]:
        raise HTTPException(409, tr("Lịch sử nước radar chưa bật.", "Radar water history not enabled."))
    hit = cache_store.get(water_history.cache_key(lat, lon))
    return None if hit is None else water_history._annotate(hit, lat, lon)


@router.get("/api/water/index-backtest")
def water_index_backtest(request: Request, lat: float, lon: float, cover: str = "25", min_scenes: int = 1, months: str = "",
                         sum_insured: float | None = None, exclude_crop_starts: bool = False,
                         mode: str = "radar", rain_mm: float | None = None, lang: str = "vi",
                         user: User | None = Depends(auth.optional_user)) -> dict:
    """Thử ngược một ngưỡng bảo hiểm chỉ số viễn thám (services/flood_index.py) trên lịch sử radar ĐÃ đọc của thửa.
    `months` = "9,10,11" (trống = mùa lũ của điểm). Chưa đọc radar → {"cached": false}: giao diện gọi POST /api/water/history
    trước (đúng luồng có hạn mức), xong thì gọi lại đây."""
    import re

    from app.services import flood_index
    reqlang.set_lang(lang)
    if months and (not re.fullmatch(r"\s*\d{1,2}(\s*,\s*\d{1,2})*\s*", months)
                   or any(not 1 <= int(m) <= 12 for m in months.split(","))):
        raise HTTPException(422, tr("Tháng dạng 9,10,11 (mỗi tháng 1–12).", "Months as 9,10,11 (each 1–12)."))
    bad_rain = rain_mm is not None and not 1 <= rain_mm <= 2000
    if not 1 <= min_scenes <= 10 or (sum_insured is not None and not 0 <= sum_insured <= 1e12) or mode not in flood_index.MODES \
            or bad_rain:
        raise HTTPException(422, tr("Tham số ngoài khoảng cho phép.", "Parameter out of range."))
    mlist = [int(m) for m in months.split(",")] if months.strip() else None
    if mode == "rain":
        # v1.3 (9/12/2026): chỉ số MƯA độc lập với radar — luôn tính trên chuỗi mưa đầy đủ của điểm (rà mã PR #78: trước đây có
        # radar thì bị cắt theo mùa radar, radar tắt thì bị chặn 409). Mỗi lần tính có thể tải 10 năm ERA5 từ nguồn dùng
        # chung → tính vào hạn mức "screen" theo IP / tài khoản như các thao tác nặng khác.
        if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
            raise HTTPException(422, tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Vietnam."))
        from app.routes_eudr import enforce_quota
        from app.services import flood_season
        enforce_quota("screen", request, user)
        ms = mlist
        if not ms:                       # trống = mùa lũ của điểm (cùng bản ERA5 với chuỗi mưa — không tốn thêm lượt)
            try:
                ms = (flood_season.season(lat, lon) or {}).get("months") or []
            except Exception:  # noqa: BLE001
                ms = []
        try:
            rows = flood_season._rain_rows(lat, lon) if ms else None
        except Exception:  # noqa: BLE001
            rows = None
        return {"cached": True, **flood_index.rain_backtest(rows or [], ms or [], rain_mm=rain_mm, sum_insured=sum_insured)}
    r = _cached_history(lat, lon)
    if r is None:
        return {"cached": False}
    # Chỉ số thứ hai — mưa ERA5 (9/12/2026): cùng bản 2016–2025 lớp mùa lũ đã đọc (bộ nhớ đệm 30 ngày), thêm đuôi 2026. Nguồn
    # bị giới hạn lượt thì chỉ số radar vẫn chạy; chế độ cần mưa thì báo rõ.
    from app.services import flood_season
    rain_rows = None
    if mode != "radar":                 # chỉ radar → không chờ tải mưa, không tốn lượt nguồn (rà mã 9/12/2026)
        try:
            rain_rows = flood_season._rain_rows(lat, lon)
        except Exception:  # noqa: BLE001
            rain_rows = None
    return {"cached": True, **flood_index.backtest(r, cover=cover, min_scenes=min_scenes, months=mlist, sum_insured=sum_insured,
                                                      exclude_crop_starts=exclude_crop_starts, rain_rows=rain_rows,
                                                      rain_mm=rain_mm, mode=mode)}


@router.get("/api/water/rice-calendar.csv")
def water_rice_calendar_csv(lat: float, lon: float, lang: str = "vi"):
    """Lịch vụ lúa đo bằng radar dạng CSV (UTF-8 có BOM để Excel đọc đúng dấu) — đính vào hồ sơ MRV / hợp tác xã."""
    import csv
    import io

    from fastapi.responses import Response

    from app.services import rice_calendar
    reqlang.set_lang(lang)
    r = _cached_history(lat, lon)
    rc = (r or {}).get("rice_calendar")
    if not rc:
        raise HTTPException(404, tr("Chưa có lịch vụ: thửa chưa được đọc radar, hoặc khung đo không phải ruộng.",
                                    "No crop calendar: radar not read yet, or the frame is not cropland."))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f"# TerraTwin — lich vu lua do bang radar Sentinel-1 · {lat:.5f} {lon:.5f} · {r.get('first')} → {r.get('last')}"])
    w.writerow(["# CAN DUOI: lan cho nuoc roi giua hai lan chup (6-12 ngay) hoac gieo sa tren ruong da rut can se bi lot"])
    w.writerow(["# CO THE CO DAU VU GIA: lu tu song cung la nuoc mat ruong; ngay la UNG VIEN, can doi chieu nhat ky dong ruong"])
    w.writerow(["# KHONG kiem duoc tuoi ngap - kho xen ke (AWD) giua vu bang radar bang C"])
    w.writerows(rice_calendar.csv_rows(rc))
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="terratwin-lich-vu-{lat:.4f}-{lon:.4f}.csv"'})


@router.get("/api/water/history/{job_id}")
def water_history_poll(job_id: str, db: Session = Depends(get_session)) -> dict:
    st = jobs_db.status(db, job_id)
    if st is None or st.get("kind") != water_history.JOB_KIND:
        raise HTTPException(404, "Không có việc này.")
    return st


# ------------------------------------------------------------------ GĐ3: kiểm chứng tin đăng

class ListingIn(BaseModel):
    text: str = Field(min_length=3, max_length=5000)
    lat: float = Field(ge=8.0, le=24.0)
    lon: float = Field(ge=102.0, le=110.0)


class AskIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    lat: float | None = Field(default=None, ge=8.0, le=24.0)
    lon: float | None = Field(default=None, ge=102.0, le=110.5)


@router.post("/api/hoi")
def ask_terratwin(body: AskIn, request: Request, lang: str = "vi", user: User | None = Depends(auth.optional_user)) -> dict:
    """v1.65.0 — HỎI TERRATWIN: một ô cho mọi thứ. Có thửa → trả lời bằng số đo (trợ lý theo thửa); EUDR → trả lời có trích dẫn;
    chủ đề khác → đúng công cụ đã đo được; chưa có thửa mà hỏi về ngập / canh đất → mời chọn thửa (services/ask.py).
    (Đường /api/ask cũ là hỏi kịch bản giả định — giữ nguyên.) Câu có thửa gọi mô hình ngôn ngữ → tính hạn mức như một lượt hỏi trợ lý."""
    from app.services import ask
    reqlang.set_lang(lang)
    if (body.lat is not None and body.lon is not None) or ask.find_coord(body.text):
        from app.routes_eudr import enforce_quota
        enforce_quota("screen", request, user)
    return ask.ask(body.text, body.lat, body.lon)


class CoordsIn(BaseModel):
    text: str | None = Field(default=None, max_length=8000)
    points: list[list[float]] | None = Field(default=None, max_length=200)
    province: str | None = Field(default=None, max_length=60)
    area_m2: float | None = Field(default=None, gt=0, lt=1e9)
    lat: float | None = Field(default=None, ge=8.0, le=24.0)
    lon: float | None = Field(default=None, ge=102.0, le=110.5)


@router.post("/api/so-do/toa-do")
def so_do_coords(body: CoordsIn, lang: str = "vi") -> dict:
    """v1.63.0 — bảng toạ độ góc thửa trên sổ đỏ (VN-2000) → vị trí WGS-84, diện tích theo toạ độ so với số ghi trên sổ, khoảng cách
    tới chỗ người dùng đứng (lat/lon). Không đoán kinh tuyến trục khi mơ hồ (reason = "ambiguous" + danh sách tỉnh). Tính thuần,
    không lưu (services/vn2000.py). Giao diện /so-do tính ngay trong trình duyệt; đường này cho đối tác tích hợp."""
    from app.services import vn2000
    reqlang.set_lang(lang)
    if body.points:
        # rà mã PR #161: kiểm TỪNG cặp trước khi chiếu — toạ độ ngoài Việt Nam / không phải số làm tràn số học
        if any(len(p) != 2 or not vn2000.valid_point(float(p[0]), float(p[1])) for p in body.points):
            raise HTTPException(422, reqlang.tr("Mỗi điểm phải là [X, Y] VN-2000 (X 900 000–2 700 000 m, Y 300 000–900 000 m).",
                                                "Each point must be a VN-2000 [X, Y] (X 900,000–2,700,000 m, Y 300,000–900,000 m)."))
        pts, skipped = [(float(p[0]), float(p[1])) for p in body.points], []
    else:
        pts, skipped = vn2000.parse_points(body.text or ""), vn2000.skipped_lines(body.text or "")
    if body.province and body.province not in vn2000.MERIDIAN:
        raise HTTPException(422, reqlang.tr("Tỉnh không có trong bảng 63 tỉnh cũ (trước 7/2025).", "Province not in the 63 pre-2025 provinces."))
    here = (body.lat, body.lon) if body.lat is not None and body.lon is not None else None
    # tên tỉnh trong chữ trên sổ chỉ là GỢI Ý (có thể là địa chỉ chủ / tên sau sáp nhập) — không tự dùng để chọn kinh tuyến
    out = vn2000.locate(pts, province=body.province, area_m2=body.area_m2, here=here)
    out["province_suggested"] = vn2000.province_in_text(body.text) if body.text else None
    out["skipped_lines"] = skipped
    return out


class CopyIn(BaseModel):
    a: str = Field(min_length=3, max_length=5000)
    b: str = Field(min_length=3, max_length=5000)


@router.post("/api/listing/copy-check")
def listing_copy_check(body: CopyIn, lang: str = "vi") -> dict:
    """v1.61.0 — hai tin người dùng dán: đoạn CHÉP NGUYÊN VĂN và con số bị ĐỔI trong đoạn chép (mảng hậu tố + LCP,
    services/copy_evidence.py). Tính thuần trên chữ, không gọi nguồn ngoài, không lưu chữ nào."""
    from app.services import copy_evidence
    reqlang.set_lang(lang)
    return copy_evidence.compare(body.a, body.b)


@router.post("/api/listing/check")
def listing_check_api(body: ListingIn, request: Request, lang: str = "vi",
                      user: User | None = Depends(auth.optional_user)) -> dict:
    """Tách câu khẳng định trong tin đăng người dùng TỰ DÁN và đối chiếu với số đo của thửa. Không lưu nội dung — chỉ lưu
    DẤU VÂN TAY ẩn danh (MinHash) để phát hiện tin bị chép/đăng lại ở nơi khác (services/listing_print.py)."""
    from app.routes_eudr import enforce_quota
    from app.services import listing_check, listing_print
    reqlang.set_lang(lang)
    enforce_quota("screen", request, user)
    out = listing_check.check(body.text, body.lat, body.lon)
    try:
        out["fingerprint"] = listing_print.record_and_compare(body.text, body.lat, body.lon, out)
    except Exception:  # noqa: BLE001 — dấu vân tay là phần thêm, lỗi không làm hỏng phần kiểm chính
        out["fingerprint"] = None
    if (out.get("fingerprint") or {}).get("reuse"):     # rà mã PR #142: tin chép ở nơi khác phải đổi được kết luận phiếu
        from app.services import land_card
        try:
            out["card"] = land_card.build(out)
        except Exception:  # noqa: BLE001
            pass
    return out


@router.post("/api/climate/warm")
def climate_warm(authorization: str | None = Header(default=None), x_cron_key: str | None = Header(default=None),
                 db: Session = Depends(get_session)) -> dict:
    """Đọc sẵn khí hậu nền 10 năm (ERA5) cho thửa demo + thửa người dùng đã lưu (kiểm A–Z 21/11/2026, P1-2).

    Khí hậu nền là thứ duy nhất KHÔNG có nguồn dự phòng: archive-api bị chặn vì hạn mức đúng lúc cache trống thì lũ, hạn,
    sạt lở, cháy đều "Chưa kết luận được". Cron (radar.yml, 6 giờ/lần) gọi đây để các thửa quan trọng luôn có sẵn bản trong
    bộ nhớ đệm bền. Gộp theo ô lưới archive (0,1°) — một ô chỉ tải một lần; lượt trúng cache không gọi ra ngoài; lượt gọi
    thật được giãn nhịp (realdata.ARCHIVE_GAP). Chạy ở luồng nền, trả ngay."""
    import threading

    from app.db import Plot
    from app.routes_data import _require_cron_or_admin
    from app.services import calibration, demo_plots, realdata
    _require_cron_or_admin(authorization, x_cron_key, db)
    pts = [(la, lo) for la, lo, _ in demo_plots.DEMO_PLOTS]
    pts += [(p.lat, p.lon) for p in db.query(Plot).order_by(Plot.id.desc()).limit(50)]
    todo = list(dict.fromkeys((round(la, 2), round(lo, 2)) for la, lo in pts))
    cells = {(realdata._snap_clim(la), realdata._snap_clim(lo)) for la, lo in todo}

    def _run():
        for la, lo in todo:
            for mid in ("flood", "landslide", "drought", "wildfire", "rain7"):
                try:
                    calibration.climatology(mid, la, lo)
                except Exception:       # một điểm lỗi không được chặn các điểm sau
                    pass
        # P1-5: sổ điểm (90 ngày, hai ngôn ngữ) + bản đồ nhiệt lũ của thửa demo — để lần mở đầu sau khi máy chủ ngủ dậy
        # đọc bản đã tính (dưới 5 giây) thay vì chờ 37–40 giây.
        try:
            from app.routes_trust import _SC_STALE, _SC_TTL, scorecard_payload
            for lg in ("vi", "en"):
                key = cache_store.make_key("scorecard", 90, lg)
                cache_store.put(key, {"at": __import__("time").time(), "data": scorecard_payload(90, lg)}, int(_SC_STALE))
        except Exception:
            pass
        # Kiểm A–Z lần 2: bản đồ nhiệt của 3 thửa demo × 4 hiểm hoạ tính sẵn (lần đầu ở thửa mới ~37 giây). Bản bền 24 giờ,
        # cron 6 giờ/lần → luôn có sẵn.
        from app.services import heatmap
        for la, lo, _ in demo_plots.DEMO_PLOTS[:3]:
            for mid in ("flood", "landslide", "drought", "wildfire"):
                try:
                    heatmap.build(mid, la, lo)
                except Exception:
                    pass

    threading.Thread(target=_run, name="climate-warm", daemon=True).start()
    return {"queued_points": len(todo), "archive_cells": len(cells)}
