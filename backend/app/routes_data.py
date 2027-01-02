"""C11 Bring-Your-Own-Data · C05 Proactive Radar / S08 Autonomous Agent.

C11: người dùng tải lên danh sách điểm của mình (CSV hoặc GeoJSON) rồi chấm
     rủi ro hàng loạt — hợp tác xã có 200 thửa không phải bấm 200 lần.
C05: quét lại toàn bộ thửa đã lưu, chỉ ghi cảnh báo MỚI (không lặp lại cùng
     một cảnh báo mỗi lần quét), để về sau nối Zalo/email mà không spam.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import auth
from app.db import (Alert, Dataset, Event, Job, NotifyChannel, Plot, Twin, User,
                    get_session)
from app.schemas import VN_LAT_MAX, VN_LAT_MIN, VN_LON_MAX, VN_LON_MIN, Location
from app.services import jobs_db, notify, radar, reqlang, twin as twin_svc
from app.services.textfix import alert_head, alert_rec

router = APIRouter(tags=["data"])

_MAX_ROWS = 2000
_MAX_BYTES = 2_000_000


# ---------- Kiểu dữ liệu ----------

class UploadIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: str = Field(pattern="^(csv|geojson)$")
    content: str = Field(max_length=_MAX_BYTES)


class DatasetOut(BaseModel):
    id: int
    name: str
    kind: str
    row_count: int
    created_at: datetime


class AlertOut(BaseModel):
    id: int
    plot_id: int | None
    module_id: str
    risk_level: str
    headline: str
    recommendation: str
    created_at: datetime
    acknowledged: bool
    # Kết quả chấm lại sau khi cửa sổ dự báo trôi qua (services/verify.py).
    # None = chưa tới hạn chấm. Trả cả bằng chứng chứ không chỉ kết luận, để
    # người dùng đối chiếu được thay vì phải tin.
    outcome: str | None = None
    # Quét 23/11/2026: còn hiệu lực theo lượt rà soát gần nhất? Hết hiệu lực vẫn giữ trong lịch sử, chỉ được đánh dấu.
    current: bool = False
    current_level: str | None = None
    current_headline: str | None = None
    observed_peak: float | None = None
    verify_source: str = ""
    verify_note: str = ""


def _alert_out(a: Alert) -> AlertOut:
    return AlertOut(
        id=a.id, plot_id=a.plot_id, module_id=a.module_id,
        risk_level=a.risk_level, headline=alert_head(a),
        recommendation=alert_rec(a), created_at=a.created_at,
        acknowledged=bool(a.acknowledged), outcome=a.outcome,
        observed_peak=a.observed_peak, verify_source=a.verify_source or "",
        verify_note=a.verify_note or "")


# ---------- Phân tích tệp tải lên ----------

def _in_vn(lat: float, lon: float) -> bool:
    return VN_LAT_MIN <= lat <= VN_LAT_MAX and VN_LON_MIN <= lon <= VN_LON_MAX


def _parse_csv(text: str) -> list[dict]:
    """Chấp nhận cột lat/lon đặt tên linh hoạt (tiếng Việt lẫn tiếng Anh)."""
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(422, "CSV không có dòng tiêu đề.")
    norm = {(f or "").strip().lower(): f for f in reader.fieldnames}

    def pick(*names):
        for n in names:
            if n in norm:
                return norm[n]
        return None

    f_lat = pick("lat", "latitude", "vido", "vĩ độ", "vi_do")
    f_lon = pick("lon", "lng", "longitude", "kinhdo", "kinh độ", "kinh_do")
    f_name = pick("name", "ten", "tên", "label", "thua", "thửa")
    if not f_lat or not f_lon:
        raise HTTPException(
            422, f"CSV cần cột toạ độ. Đang có: {', '.join(reader.fieldnames)}. "
                 "Chấp nhận tên: lat/latitude/vido và lon/lng/longitude/kinhdo.")

    rows, skipped = [], 0
    for i, r in enumerate(reader):
        if len(rows) >= _MAX_ROWS:
            break
        try:
            lat, lon = float(r[f_lat]), float(r[f_lon])
        except (TypeError, ValueError):
            skipped += 1
            continue
        if not _in_vn(lat, lon):
            skipped += 1
            continue
        rows.append({"name": (r.get(f_name) or f"Điểm {i+1}").strip()[:120],
                     "lat": lat, "lon": lon})
    if not rows:
        raise HTTPException(422, "Không có dòng nào hợp lệ (toạ độ phải nằm trong Việt Nam).")
    return rows


def _parse_geojson(text: str) -> list[dict]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise HTTPException(422, f"GeoJSON không hợp lệ: {e.msg}")
    feats = data.get("features") if isinstance(data, dict) else None
    if not isinstance(feats, list):
        raise HTTPException(422, "GeoJSON cần có mảng 'features'.")

    rows = []
    for i, f in enumerate(feats):
        if len(rows) >= _MAX_ROWS:
            break
        geom = (f or {}).get("geometry") or {}
        if geom.get("type") != "Point":
            continue                     # bản này chỉ nhận điểm
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        if not _in_vn(lat, lon):
            continue
        props = f.get("properties") or {}
        rows.append({"name": str(props.get("name") or f"Điểm {i+1}")[:120],
                     "lat": lat, "lon": lon})
    if not rows:
        raise HTTPException(422, "Không tìm thấy điểm hợp lệ trong Việt Nam.")
    return rows


# ---------- C11 endpoints ----------

@router.post("/api/datasets", response_model=DatasetOut, status_code=201)
def upload(body: UploadIn, user: User = Depends(auth.current_user),
           db: Session = Depends(get_session)) -> DatasetOut:
    rows = _parse_csv(body.content) if body.kind == "csv" else _parse_geojson(body.content)
    d = Dataset(user_id=user.id, name=body.name, kind=body.kind,
                payload=json.dumps(rows, ensure_ascii=False), row_count=len(rows))
    db.add(d)
    db.commit()
    db.refresh(d)
    return DatasetOut(id=d.id, name=d.name, kind=d.kind,
                      row_count=d.row_count, created_at=d.created_at)


@router.get("/api/datasets", response_model=list[DatasetOut])
def list_datasets(user: User = Depends(auth.current_user),
                  db: Session = Depends(get_session)) -> list[DatasetOut]:
    rows = db.execute(
        select(Dataset).where(Dataset.user_id == user.id)
        .order_by(Dataset.created_at.desc())).scalars().all()
    return [DatasetOut(id=d.id, name=d.name, kind=d.kind,
                       row_count=d.row_count, created_at=d.created_at) for d in rows]


@router.delete("/api/datasets/{ds_id}", status_code=204,
               response_class=Response, response_model=None)
def delete_dataset(ds_id: int, user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)):
    d = db.get(Dataset, ds_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy dữ liệu.")
    db.delete(d)
    db.commit()


@router.post("/api/datasets/{ds_id}/score")
def score_dataset(ds_id: int, limit: int = 50,
                  user: User = Depends(auth.current_user),
                  db: Session = Depends(get_session)) -> dict:
    """Chấm TerraScore hàng loạt cho các điểm đã tải lên, xếp rủi ro cao trước."""
    from app.services import terrascore

    d = db.get(Dataset, ds_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy dữ liệu.")

    points = json.loads(d.payload)[:max(1, min(limit, 200))]
    scored = []
    for p in points:
        try:
            ts = terrascore.compute(Location(lat=p["lat"], lon=p["lon"]))
            scored.append({"name": p["name"], "lat": p["lat"], "lon": p["lon"],
                           "score": ts.score, "grade": ts.grade,
                           "summary": ts.summary,
                           "real_data_ratio": ts.real_data_ratio})
        except Exception:
            scored.append({"name": p["name"], "lat": p["lat"], "lon": p["lon"],
                           "score": None, "grade": None,
                           "summary": "Không chấm được điểm này.",
                           "real_data_ratio": 0.0})
    scored.sort(key=lambda r: (r["score"] is None, r["score"] if r["score"] is not None else 999))
    ok = [r for r in scored if r["score"] is not None]
    return {
        "dataset_id": d.id, "dataset_name": d.name,
        "total_points": d.row_count, "scored": len(scored),
        "truncated": d.row_count > len(points),
        "worst": scored[0] if scored else None,
        "average_score": round(sum(r["score"] for r in ok) / len(ok), 1) if ok else None,
        "results": scored,
    }


# ---------- C05 Proactive Radar / S08 ----------

def _queue_worker_running() -> bool:
    """Worker thăm dò hàng đợi bền có đang chạy không (main._jobs_poll_loop).
    Tắt (=0, vd chạy nhiều worker không ai giành việc, hoặc trong test) thì đẩy
    việc vào hàng đợi là để nó nằm 'queued' mãi — phải chạy tại chỗ."""
    import os as _os
    try:
        return float(_os.environ.get("TERRATWIN_JOBS_POLL_INTERVAL_S", "2") or 0) > 0
    except ValueError:
        return False


@router.post("/api/radar/run")
def run_radar(wait: bool = False,
              user: User = Depends(auth.current_user),
              db: Session = Depends(get_session)) -> dict:
    """Quét lại mọi thửa đã lưu, ghi CẢNH BÁO MỚI — CHẠY NỀN, trả job_id ngay.

    Logic nằm ở services/radar.py vì bộ hẹn giờ nền cũng gọi đúng logic đó —
    không được để hai bản khác nhau rồi lệch nhau.

    Đo thật: 3 thửa mất 196–519 giây. Giữ kết nối ngần ấy thì 10 thửa chắc
    chắn vượt thời gian chờ của proxy. Nay đẩy vào hàng đợi BỀN (bảng jobs) và
    trả ngay; hỏi tiến độ ở GET /api/radar/run/{job_id}. `wait=true` giữ kiểu
    chờ tại chỗ cũ cho script — không dùng từ trình duyệt.
    """
    n_plots = db.scalar(select(func.count()).select_from(Plot)
                        .where(Plot.user_id == user.id)) or 0
    # Chưa có thửa thì trả lời ngay, không đẩy việc rỗng vào hàng đợi.
    if wait or n_plots == 0 or not _queue_worker_running():
        return radar.sweep_user(user.id, db)

    # Bấm hai lần khi lượt trước chưa xong → trả lại đúng việc đang chạy, không
    # quét chồng hai lượt cho cùng một người.
    active = db.execute(select(Job).where(
        Job.kind == radar.RADAR_JOB_KIND,
        Job.state.in_(("queued", "running")))).scalars().all()
    for j in active:
        try:
            if json.loads(j.args_json or "{}").get("user_id") == user.id:
                return {"job_id": j.id, "state": j.state, "plots": n_plots,
                        "poll": f"/api/radar/run/{j.id}"}
        except ValueError:
            continue

    job_id = jobs_db.submit(db, radar.RADAR_JOB_KIND,
                            {"user_id": user.id, "lang": reqlang.cur_lang()},
                            label=f"Rà soát {n_plots} thửa")
    return {"job_id": job_id, "state": "queued", "plots": n_plots,
            "poll": f"/api/radar/run/{job_id}"}


@router.get("/api/radar/run/{job_id}")
def radar_run_status(job_id: str, user: User = Depends(auth.current_user),
                     db: Session = Depends(get_session)) -> dict:
    """Tiến độ + kết quả một lượt "Rà soát ngay". CHỈ chủ của lượt đó xem được —
    kết quả chứa cảnh báo trên thửa của họ."""
    args = jobs_db.args_of(db, job_id)
    if args is None or args.get("user_id") != user.id:
        raise HTTPException(404, "Không có lượt rà soát nào mang mã này.")
    return jobs_db.status(db, job_id)


def _require_cron_or_admin(authorization: str | None, x_cron_key: str | None,
                           db: Session) -> None:
    """Header X-Cron-Key khớp TERRATWIN_CRON_KEY (không hết hạn như JWT — cron
    ngoài dùng đường này), hoặc JWT của admin. Không đường nào hợp lệ → 401/403."""
    import os as _os

    cron_key = _os.environ.get("TERRATWIN_CRON_KEY", "").strip()
    if cron_key and x_cron_key and auth.constant_time_eq(x_cron_key, cron_key):
        return
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Cần X-Cron-Key hợp lệ hoặc đăng nhập admin.")
    uid = auth.decode_token(authorization.split(" ", 1)[1].strip())
    u = db.get(User, uid) if uid else None
    if u is None or getattr(u, "role", "user") != "admin":
        raise HTTPException(403, "Chỉ quản trị viên hoặc cron hợp lệ.")


@router.post("/api/radar/sweep-all")
def run_radar_sweep_all(wait: bool = False,
                        authorization: str | None = Header(default=None),
                        x_cron_key: str | None = Header(default=None),
                        db: Session = Depends(get_session)) -> dict:
    """Quét NỀN cho mọi người dùng (sweep_all) + quét bỏ sót (sweep_misses,
    tự throttle ~1 lần/ngày) — endpoint cho cron ngoài gọi, vì gói Render/Fly
    miễn phí không có cron riêng và bộ hẹn giờ trong tiến trình chỉ sống được
    khi dyno không ngủ.

    CHẠY NỀN: trả job_id ngay, hỏi tiến độ ở GET /api/radar/sweep-all/{id}
    (lý do ở radar.SWEEP_ALL_JOB_KIND). Gọi lại khi lượt trước chưa xong trả
    lại đúng việc đó — thử lại an toàn. `wait=true` giữ kiểu quét tại chỗ cũ.
    Xác thực giống /api/brief/run (xem _require_cron_or_admin).
    """
    _require_cron_or_admin(authorization, x_cron_key, db)
    if wait:
        return radar.sweep_all(db)
    # KHÔNG còn đường quét đồng bộ ngầm cho cron: đó đúng là kiểu từng gây 4 lượt
    # quét chồng (curl hết giờ → gửi lại). _queue_worker_running() chỉ đọc cấu
    # hình — worker được tạo trong lifespan, và uvicorn chạy xong lifespan TRƯỚC
    # khi nhận request; việc gửi tới sớm vẫn nằm chờ trong bảng jobs bền cho
    # worker nhặt. Worker bị TẮT bằng cấu hình thì báo 503, không quét tại chỗ.
    if not _queue_worker_running():
        raise HTTPException(503, "Worker nền đang tắt (TERRATWIN_JOBS_POLL_INTERVAL_S=0) "
                                 "— không quét đồng bộ trong request. Bật lại worker, "
                                 "hoặc gọi với wait=true nếu thật sự muốn quét tại chỗ.")

    job_id = radar.active_sweep_all_job(db)
    if job_id is None:
        job_id = jobs_db.submit(db, radar.SWEEP_ALL_JOB_KIND, {},
                                label="Quét nền mọi thửa")
    st = jobs_db.status(db, job_id) or {}
    return {"job_id": job_id, "state": st.get("state", "queued"),
            "poll": f"/api/radar/sweep-all/{job_id}"}


@router.get("/api/radar/sweep-all/{job_id}")
def radar_sweep_all_status(job_id: str,
                           authorization: str | None = Header(default=None),
                           x_cron_key: str | None = Header(default=None),
                           db: Session = Depends(get_session)) -> dict:
    """Tiến độ + kết quả một lượt quét nền. Cùng xác thực với POST — kết quả
    tổng hợp mọi người dùng, không để lộ qua /api/jobs công khai."""
    _require_cron_or_admin(authorization, x_cron_key, db)
    st = jobs_db.status(db, job_id)
    if st is None or st.get("kind") != radar.SWEEP_ALL_JOB_KIND:
        raise HTTPException(404, "Không có lượt quét nền nào mang mã này.")
    return st


# ---------- C01 Twin Builder ----------

class TwinIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    location: Location
    plot_id: int | None = None


class TwinSummary(BaseModel):
    id: int
    name: str
    lat: float
    lon: float
    area_ha: float | None
    score: int | None
    grade: str | None
    built_at: datetime


@router.post("/api/twins", status_code=201)
def create_twin(body: TwinIn, user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)) -> dict:
    """Dựng Twin đầy đủ rồi LƯU LẠI — ảnh chụp tại thời điểm dựng."""
    layers = twin_svc.build_layers(body.location)
    ts = layers.get("terrascore") or {}
    t = Twin(user_id=user.id, plot_id=body.plot_id, name=body.name,
             lat=body.location.lat, lon=body.location.lon,
             area_ha=body.location.area_ha,
             layers=twin_svc.to_json(layers),
             score=ts.get("score"), grade=ts.get("grade"))
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id, "name": t.name, "lat": t.lat, "lon": t.lon,
            "area_ha": t.area_ha, "score": t.score, "grade": t.grade,
            "built_at": t.built_at, "persisted": True, "layers": layers}


@router.get("/api/twins", response_model=list[TwinSummary])
def list_twins(user: User = Depends(auth.current_user),
               db: Session = Depends(get_session)) -> list[TwinSummary]:
    rows = db.execute(
        select(Twin).where(Twin.user_id == user.id)
        .order_by(Twin.built_at.desc())).scalars().all()
    return [TwinSummary(id=t.id, name=t.name, lat=t.lat, lon=t.lon,
                        area_ha=t.area_ha, score=t.score, grade=t.grade,
                        built_at=t.built_at) for t in rows]


@router.get("/api/twins/{twin_id}")
def get_twin(twin_id: int, user: User = Depends(auth.current_user),
             db: Session = Depends(get_session)) -> dict:
    t = db.get(Twin, twin_id)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy Twin.")
    return {"id": t.id, "name": t.name, "lat": t.lat, "lon": t.lon,
            "area_ha": t.area_ha, "score": t.score, "grade": t.grade,
            "built_at": t.built_at, "persisted": True,
            "layers": twin_svc.from_json(t.layers)}


@router.delete("/api/twins/{twin_id}", status_code=204,
               response_class=Response, response_model=None)
def delete_twin(twin_id: int, user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)):
    t = db.get(Twin, twin_id)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy Twin.")
    db.delete(t)
    db.commit()


# ---------- U01 Kênh gửi cảnh báo ----------

class ChannelIn(BaseModel):
    kind: str = Field(pattern="^(webhook|email|zalo|telegram|ntfy|sms)$")
    target: str = Field(min_length=3, max_length=500)
    min_level: str = Field(default="warning", pattern="^(warning|danger)$")


class ChannelOut(BaseModel):
    id: int
    kind: str
    target: str
    min_level: str
    enabled: bool
    created_at: datetime
    last_sent_at: datetime | None
    last_error: str | None


def _ch_out(c: NotifyChannel) -> ChannelOut:
    return ChannelOut(id=c.id, kind=c.kind, target=c.target,
                      min_level=c.min_level, enabled=bool(c.enabled),
                      created_at=c.created_at, last_sent_at=c.last_sent_at,
                      last_error=c.last_error)


@router.get("/api/channels", response_model=list[ChannelOut])
def list_channels(user: User = Depends(auth.current_user),
                  db: Session = Depends(get_session)) -> list[ChannelOut]:
    rows = db.execute(
        select(NotifyChannel).where(NotifyChannel.user_id == user.id)
        .order_by(NotifyChannel.created_at.desc())).scalars().all()
    return [_ch_out(c) for c in rows]


@router.post("/api/channels", response_model=ChannelOut, status_code=201)
def create_channel(body: ChannelIn, user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)) -> ChannelOut:
    # Kiểm ngay lúc tạo, không đợi tới lúc gửi — một kênh sai địa chỉ mà im
    # lặng nằm đó là kiểu hỏng tệ nhất: người dùng tin là mình đang được bảo vệ.
    target = body.target.strip()
    if body.kind == "webhook":
        err = notify.validate_webhook(target)
        if err:
            raise HTTPException(422, err)
    elif body.kind == "zalo":
        num = notify.normalize_phone(target)
        if not num:
            raise HTTPException(
                422, "Số điện thoại không hợp lệ. Nhập số di động Việt Nam, "
                     "ví dụ 0912345678.")
        target = num          # lưu dạng chuẩn 84xxxxxxxxx mà ZNS đòi hỏi
    elif body.kind == "ntfy":
        _u, err = notify.ntfy_url(target)
        if err:
            raise HTTPException(422, err)
    elif body.kind == "sms":
        # 6/12/2026 — SMS cho vùng sóng yếu (services/sms.py). Phải XÁC MINH số trước khi bật: không ai gửi được cảnh
        # báo tới số của người khác, và tin SMS tốn tiền thật.
        from app.services import sms
        if not sms.configured():
            raise HTTPException(503, "Máy chủ chưa cấu hình cổng SMS (eSMS.vn hoặc điện thoại Android làm trạm) — tạm thời chưa nhận cảnh báo qua SMS được.")
        num = notify.normalize_phone(target)
        if not num:
            raise HTTPException(422, "Số điện thoại không hợp lệ. Nhập số di động Việt Nam, ví dụ 0912345678.")
        if not sms.take_quota(f"otp-user-{user.id}", 3):
            raise HTTPException(429, "Đã gửi 3 mã xác nhận hôm nay — thử lại ngày mai.")
        c = NotifyChannel(user_id=user.id, kind="sms", target=num, min_level=body.min_level, enabled=0)
        db.add(c)
        db.commit()
        db.refresh(c)
        err = _send_sms_code(c)
        if err:
            db.delete(c)
            db.commit()
            raise HTTPException(502, f"Không gửi được mã xác nhận: {err}")
        return _ch_out(c)
    elif body.kind == "telegram":
        if not target.lstrip("-").isdigit():
            raise HTTPException(
                422, "chat_id Telegram phải là một dãy số. Nhắn /start cho bot "
                     "của bạn rồi lấy chat_id từ getUpdates.")
    elif "@" not in target:
        raise HTTPException(422, "Địa chỉ email không hợp lệ.")

    c = NotifyChannel(user_id=user.id, kind=body.kind, target=target,
                      min_level=body.min_level)
    db.add(c)
    db.commit()
    db.refresh(c)
    return _ch_out(c)


def _sms_code_key(channel_id: int) -> str:
    from app.services import cache_store
    return cache_store.make_key("sms-otp", channel_id)


def _sms_code_hash(channel_id: int, code: str) -> str:
    import hashlib
    import os as _os
    return hashlib.sha256(f"{_os.environ.get('TERRATWIN_SECRET', 'dev')}|{channel_id}|{code}".encode()).hexdigest()


def _send_sms_code(c: NotifyChannel) -> str | None:
    """Mã 6 số, chỉ lưu MÃ BĂM 10 phút (bộ nhớ đệm bền), tối đa 5 lần nhập."""
    import secrets as _secrets
    from app.services import cache_store, sms
    code = f"{_secrets.randbelow(1_000_000):06d}"
    cache_store.put(_sms_code_key(c.id), {"h": _sms_code_hash(c.id, code), "tries": 0}, ttl_seconds=600)
    return sms.send(c.target, sms.compose_code(code), request_id=f"tt-otp-{c.id}-{_secrets.token_hex(4)}", ttl_s=sms.CODE_TTL_S)


class SmsVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class UnsubIn(BaseModel):
    t: str = Field(..., max_length=400)


@router.get("/api/channels/telegram/link")
def telegram_link(user: User = Depends(auth.current_user)) -> dict:
    """v1.72.0 — link mở bot TerraTwin trong Telegram kèm mã nối có chữ ký của ĐÚNG tài khoản này (hết hạn 30 phút)."""
    from app.services import telegram_link as tg
    if not notify.telegram_configured():
        raise HTTPException(503, reqlang.tr("Máy chủ chưa bật Telegram.", "Telegram is not enabled on the server."))
    got = tg.link_url(user.id)
    if not got:
        raise HTTPException(502, reqlang.tr("Chưa hỏi được Telegram — thử lại sau ít giây.", "Could not reach Telegram — try again shortly."))
    url, code = got
    return {"url": url, "code": code, "bot": url.split("t.me/", 1)[1].split("?", 1)[0], "ttl_min": tg.TTL_S // 60}


class TgClaimIn(BaseModel):
    code: str = Field(..., max_length=64)


@router.post("/api/channels/telegram/claim")
def telegram_claim(body: TgClaimIn, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """v1.72.0 — sau khi người dùng bấm Start trong Telegram: đọc tin mới của bot, nối các "/start <mã>" hợp lệ (của MỌI tài
    khoản — ai bấm trước cũng được lưu), rồi báo ĐÚNG mã nối này đã được dùng cho tài khoản này chưa (rà mã PR #175: trước đây
    "có kênh Telegram bất kỳ" → nối Telegram thứ hai báo xong nhầm). Giao diện gọi lặp."""
    from app.services import telegram_link as tg
    if not notify.telegram_configured():
        raise HTTPException(503, reqlang.tr("Máy chủ chưa bật Telegram.", "Telegram is not enabled on the server."))
    ok = tg.process_updates(db)
    rows = db.execute(select(NotifyChannel).where(NotifyChannel.user_id == user.id, NotifyChannel.kind == "telegram")).scalars().all()
    return {"linked": tg.code_owner_linked(body.code, user.id), "telegram_ok": ok is not None,
            "channels": [_ch_out(r).model_dump() for r in rows]}


@router.post("/api/channels/unsubscribe")
def channel_unsubscribe(body: UnsubIn, db: Session = Depends(get_session)) -> dict:
    """v1.70.0 — TẮT email cảnh báo bằng link trong chính email (không cần đăng nhập). Chỉ TẮT kênh (bật lại được trong trang
    tài khoản), không xoá; token ký, mỗi token chỉ tắt đúng một kênh. POST từ trang có nút bấm — GET bị bộ lọc thư tự mở."""
    from app.services import onetap
    d = onetap.read_unsub_token(body.t)
    ch = db.get(NotifyChannel, d["c"]) if d else None
    if ch is None or not onetap.unsub_matches(d, ch):         # kênh đã xoá / id bị dùng lại cho kênh khác → không tắt nhầm
        raise HTTPException(400, reqlang.tr("Liên kết không hợp lệ (kênh này không còn).", "Invalid link (this channel no longer exists)."))
    was = bool(ch.enabled)
    ch.enabled = 0
    db.commit()
    return {"disabled": True, "was_enabled": was, "kind": ch.kind,
            "message": reqlang.tr("Đã tắt email cảnh báo. Muốn nhận lại: đăng nhập → Danh mục thửa → Kênh nhận cảnh báo → Bật lại.",
                          "Alert emails turned off. To get them again: sign in → Portfolio → Alert channels → Turn on.")}


class EnableIn(BaseModel):
    enabled: bool


@router.post("/api/channels/{channel_id}/enable", response_model=ChannelOut)
def channel_enable(channel_id: int, body: EnableIn, user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)) -> ChannelOut:
    """v1.70.0 — bật / tắt một kênh (email, Zalo, Telegram, ntfy, webhook) — người đã bấm "tắt" trong email bật lại được ở
    trang Tài khoản (rà mã PR #172). SMS bật bằng mã xác nhận, không qua đây."""
    c = db.get(NotifyChannel, channel_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy kênh.")
    if c.kind == "sms" and body.enabled:
        raise HTTPException(422, "Kênh SMS bật bằng mã xác nhận gửi tới số điện thoại.")
    c.enabled = 1 if body.enabled else 0
    db.commit()
    return _ch_out(c)


@router.post("/api/channels/{channel_id}/verify", response_model=ChannelOut)
def verify_sms_channel(channel_id: int, body: SmsVerifyIn, user: User = Depends(auth.current_user),
                       db: Session = Depends(get_session)) -> ChannelOut:
    """Nhập mã xác nhận đã nhận qua SMS → bật kênh SMS."""
    from app.services import cache_store
    c = db.get(NotifyChannel, channel_id)
    if c is None or c.user_id != user.id or c.kind != "sms":
        raise HTTPException(404, "Không tìm thấy kênh.")
    if c.enabled:
        return _ch_out(c)
    rec = cache_store.get(_sms_code_key(c.id))
    if not rec:
        raise HTTPException(410, "Mã đã hết hạn — bấm gửi lại mã.")
    if rec.get("tries", 0) >= 5:
        raise HTTPException(429, "Nhập sai quá 5 lần — bấm gửi lại mã.")
    import hmac
    if not hmac.compare_digest(rec["h"], _sms_code_hash(c.id, body.code)):
        cache_store.put(_sms_code_key(c.id), {**rec, "tries": rec.get("tries", 0) + 1}, ttl_seconds=600)
        raise HTTPException(422, "Mã không đúng.")
    c.enabled = 1
    db.commit()
    cache_store.put(_sms_code_key(c.id), {"h": "", "tries": 99}, ttl_seconds=1)
    return _ch_out(c)


@router.post("/api/channels/{channel_id}/resend")
def resend_sms_code(channel_id: int, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    from app.services import sms
    c = db.get(NotifyChannel, channel_id)
    if c is None or c.user_id != user.id or c.kind != "sms" or c.enabled:
        raise HTTPException(404, "Không tìm thấy kênh chờ xác nhận.")
    if not sms.take_quota(f"otp-user-{user.id}", 3):
        raise HTTPException(429, "Đã gửi 3 mã xác nhận hôm nay — thử lại ngày mai.")
    err = _send_sms_code(c)
    if err:
        raise HTTPException(502, f"Không gửi được mã xác nhận: {err}")
    return {"ok": True}


@router.delete("/api/channels/{channel_id}", status_code=204,
               response_class=Response, response_model=None)
def delete_channel(channel_id: int, user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)):
    c = db.get(NotifyChannel, channel_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy kênh.")
    db.delete(c)
    db.commit()


@router.post("/api/channels/{channel_id}/test")
def test_channel(channel_id: int, user: User = Depends(auth.current_user),
                 db: Session = Depends(get_session)) -> dict:
    """Gửi thử một cảnh báo giả — để người dùng biết kênh có chạy không."""
    c = db.get(NotifyChannel, channel_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy kênh.")
    demo = [{
        "plot_id": None, "module_id": "test", "risk_level": "danger",
        "headline": "[GỬI THỬ] Đây là cảnh báo mẫu từ TerraTwin.",
        "recommendation": "Không cần làm gì — chỉ để kiểm tra kênh nhận được.",
    }]
    res = notify.dispatch([c], demo)
    db.commit()
    ok = res["sent"] > 0
    return {"ok": ok, "detail": res["results"][0] if res["results"] else None,
            "smtp_configured": notify.smtp_configured(),
            "channels_ready": notify.channel_status()}


# ---------------------------------------------------------------------------
# N6 — ĐẾM SỰ KIỆN ẨN DANH + PHỄU CHUYỂN ĐỔI
# ---------------------------------------------------------------------------

# Đúng SÁU sự kiện, không hơn. Mỗi tên thêm vào là một chỗ để lỡ tay nhét dữ
# liệu định danh — giữ danh sách đóng thì chuyện đó không xảy ra được.
_FUNNEL = ["open", "scan", "save_plot", "view_scorecard", "tap_open", "tap_answer"]
# GĐ7 — phễu bán hàng của kế hoạch tổng: mở → chọn thửa → phát hành hồ sơ → trả tiền. "dossier" ghi phía máy chủ
# lúc phát hành; "pay" để sẵn = 0 cho tới khi có pháp nhân và cổng thanh toán (không giả số).
_SALES = ["open", "pick_plot", "dossier", "pay"]
_ALLOWED_EVENTS = set(_FUNNEL) | {"pick_plot", "return_alert"}   # v1.70.0 — mở lại TerraTwin từ link trong tin cảnh báo


class EventIn(BaseModel):
    name: str = Field(..., max_length=32)
    meta: dict | None = None


# Kiểm A–Z lần 2 (22/11/2026): phễu bị thổi phồng bởi máy chạy thử. Từ ngày này mới lọc (trình duyệt tự động, cờ E2E,
# tài khoản quản trị phía giao diện; User-Agent trình duyệt không giao diện phía máy chủ) — số TRƯỚC đó gồm cả lượt thử.
EVENT_FILTER_SINCE = "2026-11-22"
_BOT_UA = ("headlesschrome", "playwright", "puppeteer", "selenium", "phantomjs", "lighthouse")


@router.post("/api/events", status_code=204, response_class=Response,
             response_model=None)
def record_event(body: EventIn, request: Request, db: Session = Depends(get_session)):
    """Ghi một sự kiện ẨN DANH. KHÔNG đăng nhập, KHÔNG lưu ai gửi, KHÔNG lưu IP.

    Chỉ nhận đúng sáu tên đã định; tên lạ thì lặng lẽ bỏ qua và vẫn trả 204 —
    không biến endpoint đo lường thành kênh dò cho kẻ xấu.
    """
    name = body.name.strip()
    ua = (request.headers.get("user-agent") or "").lower()
    if any(b in ua for b in _BOT_UA):
        return                                  # máy chạy thử — không đếm (vẫn 204, không lộ gì)
    if name in _ALLOWED_EVENTS:
        meta = ""
        if body.meta:
            try:
                # Chỉ giữ cặp khoá-chuỗi ngắn; không bao giờ lưu thứ định danh.
                clean = {str(k): str(v)[:64] for k, v in body.meta.items()
                         if isinstance(k, str)}
                meta = json.dumps(clean, ensure_ascii=False)[:500]
            except (TypeError, ValueError):
                meta = ""
        db.add(Event(name=name, meta_json=meta))
        db.commit()
        if name == "open":
            # Số NGƯỜI khác nhau (HyperLogLog, 26/11/2026): chỉ cập nhật thanh ghi từ băm có muối-theo-ngày — IP không lưu.
            try:
                from app.main import _client_ip
                from app.services import sketches
                sketches.visit(_client_ip(request), request.headers.get("user-agent") or "")
            except Exception:  # noqa: BLE001 — đo lường không được làm hỏng gì
                pass


@router.get("/api/admin/funnel")
def funnel(days: int = 30, user: User = Depends(auth.require_admin),
           db: Session = Depends(get_session)) -> dict:
    """Phễu sáu bước — nhìn một bảng là biết người dùng rơi rụng ở đâu.

    Đòi đăng nhập vì là thông tin vận hành. Con số vẫn ẩn danh: không cách nào
    lần ngược từ đây ra một người cụ thể.
    """
    from datetime import timedelta, timezone
    since = (datetime.now(timezone.utc).replace(tzinfo=None)
             - timedelta(days=max(1, min(days, 365))))
    rows = db.execute(
        select(Event.name, func.count(Event.id))
        .where(Event.at >= since).group_by(Event.name)).all()
    counts = {k: 0 for k in _FUNNEL + _SALES}
    for name, n in rows:
        if name in counts:
            counts[name] = int(n)
    base = counts["open"]
    steps = [{"step": k, "count": counts[k],
              "pct_of_open": round(100.0 * counts[k] / base, 1) if base else None}
             for k in _FUNNEL]
    sales = [{"step": k, "count": counts[k],
              "pct_of_open": round(100.0 * counts[k] / base, 1) if base else None} for k in _SALES]
    from app.services import sketches
    ret_alert = db.execute(select(func.count(Event.id)).where(Event.at >= since, Event.name == "return_alert")).scalar() or 0
    return {
        "window_days": days, "counts": counts, "steps": steps, "sales": sales,
        "return_7d": return_7d(db, days),
        # v1.70.0 — lượt MỞ LẠI TerraTwin từ link trong tin cảnh báo (email / Zalo / Telegram / ntfy / đẩy): đo cảnh báo có kéo
        # người dùng quay lại thật không
        "return_from_alert": int(ret_alert),
        # 26/11/2026: số người khác nhau (HyperLogLog, không IP) + nơi được tìm nhiều nhất tháng này (Count-Min Sketch).
        "unique_visitors": sketches.visitors(min(days, 30)),
        "top_places": sketches.top_places(),
        "note": ("Đếm ẩn danh, không id người dùng, không IP. open=mở app · "
                 "scan=chạy quét · save_plot=lưu thửa · view_scorecard=xem sổ "
                 "điểm · tap_open=mở liên kết một chạm · tap_answer=trả lời."),
        "filter_since": EVENT_FILTER_SINCE,
        "filter_note": (f"Từ ngày {EVENT_FILTER_SINCE[8:10]}/{EVENT_FILTER_SINCE[5:7]}/{EVENT_FILTER_SINCE[:4]} mới lọc máy "
                        "chạy thử (trình duyệt tự động, cờ E2E, tài khoản quản trị); số trước đó gồm cả lượt thử — "
                        "không xoá số cũ."),
    }


def return_7d(db: Session, days: int = 30) -> dict:
    """GĐ7 — tỉ lệ QUAY LẠI trong 7 ngày của người đã đăng nhập: trong nhóm có hoạt động đầu tiên trong cửa sổ (và
    đã qua đủ 7 ngày), bao nhiêu người hoạt động lại trong 1–7 ngày sau. Hoạt động = nhật ký kiểm toán (đăng nhập,
    "active" ghi tối đa một lần mỗi ngày khi mở app). Chỉ trả SỐ ĐẾM gộp — không lộ ai."""
    from datetime import timedelta, timezone
    from app.db import AuditLog
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    since = now - timedelta(days=max(8, min(days, 365)))
    rows = db.execute(select(AuditLog.user_id, AuditLog.at).where(AuditLog.at >= since).order_by(AuditLog.at)).all()
    seen: dict[int, list[datetime]] = {}
    for uid, at in rows:
        seen.setdefault(uid, []).append(at)
    cohort = returned = 0
    for ats in seen.values():
        first = ats[0]
        if now - first < timedelta(days=7):
            continue                                  # chưa đủ 7 ngày để biết có quay lại không
        cohort += 1
        if any(timedelta(days=1) <= a - first <= timedelta(days=8) for a in ats[1:]):
            returned += 1
    return {"cohort": cohort, "returned": returned,
            "rate_pct": round(100.0 * returned / cohort, 1) if cohort else None,
            "note": "Người có hoạt động đầu tiên trong cửa sổ (đã qua ≥7 ngày) và quay lại trong ngày 1–7 sau đó."}


@router.get("/api/explain/{alert_id}/lineage")
def alert_lineage(alert_id: int, user: User = Depends(auth.current_user),
                  db: Session = Depends(get_session)) -> dict:
    """A5 — nguồn gốc dữ liệu + công thức tái lập cho một cảnh báo. Chỉ chủ cảnh
    báo xem được (không lộ thửa người khác). Nền bắt buộc cho G2/G3."""
    from app.services import lineage

    a = db.get(Alert, alert_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy cảnh báo.")
    out = lineage.for_alert(db, alert_id)
    if out is None:
        raise HTTPException(404, "Không dựng được nguồn gốc cho cảnh báo này.")
    return out


@router.post("/api/admin/cache/clear")
def clear_cache(prefix: str, user: User = Depends(auth.require_admin)) -> dict:
    """Xoá cache bền theo NHÓM (vd prefix=passport) khi đổi công thức mà không
    muốn đợi TTL 30 ngày. Chỉ admin. Bump version trong khoá là cách tự động;
    endpoint này là nút bấm tay khi cần dọn ngay."""
    from app.services import cache_store
    allowed = {"passport", "clim", "genome-ref", "heatmap", "timeline",
               "imagery", "mpc-series", "mpc-hist", "sentinel", "sentinel-hist",
               "timelapse", "country", "osm"}
    p = prefix.strip()
    if p not in allowed:
        raise HTTPException(400, f"Nhóm không hợp lệ. Chọn: {', '.join(sorted(allowed))}")
    return {"prefix": p, "deleted": cache_store.clear_prefix(p)}


@router.get("/api/admin/drift")
def drift_report(lat: float | None = None, lon: float | None = None,
                 module: str | None = None,
                 user: User = Depends(auth.require_admin),
                 db: Session = Depends(get_session)) -> dict:
    """A14 — trôi HIỆU NĂNG (toàn hệ thống, từ sổ điểm) + trôi DỮ LIỆU khí hậu
    (theo điểm nếu truyền lat/lon/module). Đòi đăng nhập: thông tin vận hành."""
    from app.services import drift

    out = drift.overview(db)
    if lat is not None and lon is not None and module:
        out["climate_drift"] = drift.climate_psi(module, lat, lon)
    return out


# ---------------------------------------------------------------------------
# A6 — SỔ ĐĂNG KÝ MÔ HÌNH + QUAY LUI
# ---------------------------------------------------------------------------

class ModelIn(BaseModel):
    kind: str = Field(..., max_length=32)
    version: str = Field(..., max_length=40)
    data_hash: str = Field(default="", max_length=64)
    metrics: dict | None = None
    artifact_path: str = Field(default="", max_length=255)
    notes: str = Field(default="", max_length=1000)
    activate: bool = False


@router.get("/api/models")
def list_models(kind: str | None = None,
                db: Session = Depends(get_session)) -> dict:
    """Liệt kê các phiên bản mô hình đã đăng ký. Công khai: minh bạch mô hình
    nào đang chạy, huấn luyện từ dữ liệu nào (mã băm), số liệu ra sao."""
    from app.services import model_registry
    return {"models": [model_registry.to_dict(m)
                       for m in model_registry.list_versions(db, kind)]}


@router.post("/api/models", status_code=201)
def register_model(body: ModelIn, user: User = Depends(auth.require_admin),
                   db: Session = Depends(get_session)) -> dict:
    """Đăng ký một phiên bản mô hình mới (pipeline huấn luyện gọi khi train xong)."""
    from app.services import model_registry
    mv = model_registry.register(
        db, body.kind, body.version, data_hash=body.data_hash,
        metrics=body.metrics, artifact_path=body.artifact_path,
        notes=body.notes, activate=body.activate)
    return model_registry.to_dict(mv)


@router.post("/api/models/{model_id}/activate")
def activate_model(model_id: int, user: User = Depends(auth.require_admin),
                   db: Session = Depends(get_session)) -> dict:
    """Chuyển mô hình đang hoạt động sang phiên bản này — KHÔNG cần deploy lại.
    Đây cũng là đường QUAY LUI: kích hoạt lại bản cũ bằng một lời gọi."""
    from app.services import model_registry
    mv = model_registry.activate(db, model_id)
    if mv is None:
        raise HTTPException(404, "Không tìm thấy phiên bản mô hình.")
    return model_registry.to_dict(mv)


# ---------------------------------------------------------------------------
# M1 — WEB PUSH
# ---------------------------------------------------------------------------

@router.get("/api/push/key")
def push_key() -> dict:
    """Khoá công khai VAPID cho frontend đăng ký. Công khai (khoá công khai vốn
    để lộ). Chưa cấu hình → configured=false, frontend ẩn nút bật thông báo."""
    from app.services import push
    return {"configured": push.configured(), "public_key": push.public_key()}


@router.post("/api/push/subscribe", status_code=204, response_class=Response,
             response_model=None)
def push_subscribe(sub: dict, user: User = Depends(auth.current_user),
                   db: Session = Depends(get_session)):
    """Lưu đăng ký push của thiết bị hiện tại cho người đang đăng nhập."""
    from app.services import push
    if not push.save_subscription(db, user.id, sub):
        raise HTTPException(422, "Đăng ký push không hợp lệ.")


@router.post("/api/push/test")
def push_test(user: User = Depends(auth.current_user),
              db: Session = Depends(get_session)) -> dict:
    """Gửi một thông báo thử tới các thiết bị của chính mình — để người dùng
    xác nhận đã bật thành công."""
    from app.services import push
    n = push.send_to_user(db, user.id, "TerraTwin",
                          "Thông báo đẩy đã bật. Bạn sẽ nhận cảnh báo tại đây.", "/")
    return {"sent": n}


# ---------------------------------------------------------------------------
# M4 — BẢN TIN SÁNG
# ---------------------------------------------------------------------------

@router.get("/api/brief/status")
def brief_status(user: User = Depends(auth.current_user)) -> dict:
    """Người này đã bật bản tin sáng chưa."""
    return {"enabled": bool(getattr(user, "morning_brief", 0))}


@router.get("/api/brief/today")
def brief_today(lang: str = "vi", user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """v1.51.0 — bản tin sáng HÔM NAY theo từng thửa (services/brief_plan) để xem / nghe trên web."""
    from app.services import brief_plan, reqlang
    reqlang.set_lang(lang)
    b = brief_plan.build(db, user)
    return b or {"title": "", "lines": [], "text": "", "push_body": "", "note": "", "empty": True}


@router.post("/api/brief/toggle")
def brief_toggle(on: bool, user: User = Depends(auth.current_user),
                 db: Session = Depends(get_session)) -> dict:
    """Bật/tắt bản tin sáng cho chính mình. Mặc định TẮT — người dùng tự bật."""
    user.morning_brief = 1 if on else 0
    db.commit()
    return {"enabled": bool(user.morning_brief)}


@router.post("/api/brief/preview")
def brief_preview(user: User = Depends(auth.current_user),
                  db: Session = Depends(get_session)) -> dict:
    """Gửi thử bản tin sáng cho chính mình ngay bây giờ (không đợi tới sáng)."""
    from app.services import brief, push
    composed = brief.compose(db, user)
    if composed is None:
        return {"sent": 0, "message": "Chưa lưu thửa nào để làm bản tin."}
    title, body = composed
    return {"sent": push.send_to_user(db, user.id, title, body, "/"),
            "title": title, "body": body}


@router.post("/api/brief/run")
def brief_run(force: bool = False,
              authorization: str | None = Header(default=None),
              x_cron_key: str | None = Header(default=None),
              db: Session = Depends(get_session)) -> dict:
    """Gửi bản tin sáng cho mọi người đã bật. Dedup theo ngày nên gọi nhiều lần
    trong sáng không gửi trùng.

    Xác thực HAI đường: (a) header X-Cron-Key khớp TERRATWIN_CRON_KEY — dành cho
    cron ngoài, KHÔNG hết hạn như JWT; hoặc (b) JWT của một admin. Không có đường
    nào hợp lệ → 401. Cron dùng đường (a) vì token đăng nhập hết hạn sau 72h thì
    lịch gửi sẽ chết âm thầm."""
    from app.services import brief

    _require_cron_or_admin(authorization, x_cron_key, db)
    return brief.run_all(db, force=force)


@router.get("/api/channels/status")
def channels_status() -> dict:
    """Kênh nào đã cấu hình xong ở phía máy chủ.

    Công khai vì giao diện cần biết TRƯỚC khi người dùng gõ số điện thoại vào
    một kênh chưa bao giờ gửi được. Không lộ gì: chỉ trả có/không, không trả
    token hay địa chỉ nào.
    """
    st = notify.channel_status()
    return {
        "ready": st,
        "note": {
            "zalo": ("Cần TERRATWIN_ZALO_TOKEN + TERRATWIN_ZALO_TEMPLATE_ID. "
                     "Zalo OA/ZNS đòi giấy phép kinh doanh và duyệt mẫu tin — "
                     "nộp hồ sơ sớm vì đó là thời gian chờ, không phải thời "
                     "gian làm."),
            "telegram": ("Cần TERRATWIN_TELEGRAM_TOKEN. Tạo bot với @BotFather "
                         "mất khoảng một phút, không phải xét duyệt gì."),
            "email": "Cần TERRATWIN_SMTP_HOST và các biến SMTP kèm theo.",
            "webhook": "Không cần cấu hình phía máy chủ.",
            "ntfy": ("Miễn phí, không cần tài khoản: cài app ntfy trên điện thoại, đăng ký đúng tên chủ đề (16–64 ký tự, "
                     "khó đoán — chủ đề ntfy.sh là công khai)."),
        },
    }


@router.get("/api/alerts", response_model=list[AlertOut])
def list_alerts(unread_only: bool = False, limit: int = 50, current_only: bool = False,
                user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)) -> list[AlertOut]:
    # retro == 0: hàng hồi cứu là những đợt phần mềm ĐÃ BỎ SÓT, ghi lại để tính
    # vào sổ điểm. Chúng chưa từng được gửi cho ai, nên hiện chúng ở đây sẽ là
    # nói dối rằng người dùng từng được cảnh báo.
    # current_only (quét 23/11/2026): mỗi (thửa, mô-đun) chỉ bản MỚI NHẤT còn hiệu lực — không bị trần `limit` cắt mất.
    from app.services import alert_current
    cur = alert_current.current_map(db, user.id)
    q = select(Alert).where(Alert.user_id == user.id, Alert.retro == 0)
    if unread_only:
        q = q.where(Alert.acknowledged == 0)
    if current_only:
        q = q.where(Alert.id.in_(list(cur) or [-1]))
    rows = db.execute(
        q.order_by(Alert.created_at.desc()).limit(max(1, min(limit, 200)))
    ).scalars().all()
    out = []
    for a in rows:
        o = _alert_out(a)
        if a.id in cur:
            o.current, o.current_level, o.current_headline = True, cur[a.id]["level"], cur[a.id]["headline"]
        out.append(o)
    return out


@router.post("/api/alerts/{alert_id}/ack", response_model=AlertOut)
def ack_alert(alert_id: int, user: User = Depends(auth.current_user),
              db: Session = Depends(get_session)) -> AlertOut:
    a = db.get(Alert, alert_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Không tìm thấy cảnh báo.")
    a.acknowledged = 1
    db.commit()
    return _alert_out(a)
