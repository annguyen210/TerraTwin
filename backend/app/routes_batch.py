"""Thẩm định hàng loạt — xem services/batch.py.

Cần đăng nhập: kết quả là danh mục khoản vay / hợp đồng của một tổ chức, chỉ
chủ lần chạy xem, tải và xoá được.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.db import BatchRun, User, get_session
from app.services import batch, jobs_db, reqlang

router = APIRouter(tags=["batch"])


class BatchIn(BaseModel):
    csv: str = Field(min_length=1, max_length=400_000)
    title: str = Field(default="", max_length=200)


def _active_run(db: Session, user_id: int) -> BatchRun | None:
    return db.execute(select(BatchRun).where(BatchRun.user_id == user_id,
                                             BatchRun.state.in_(("queued", "running")))
                      .order_by(BatchRun.created_at.desc())).scalars().first()


def _progress(db: Session, r: BatchRun) -> dict:
    """Tiến độ: ưu tiên bản việc nền đang báo (có pha 'chờ hạn mức'); máy chủ vừa
    thức dậy chưa ai báo thì tự đếm số thửa đã ghi."""
    st = jobs_db.status(db, r.id) or {}
    p = st.get("progress") or {}
    done = len(json.loads(r.rows_json or "[]"))
    return {"done": max(done, int(p.get("done") or 0)), "total": r.n_rows,
            "current": p.get("current") or "", "phase": p.get("phase") or r.state,
            "detail": p.get("detail")}


@router.get("/api/batch/template")
def batch_template() -> Response:
    """Tệp mẫu — cột ma, lat, lon, area_ha (cũng nhận vi_do/kinh_do/dien_tich)."""
    return Response("﻿" + batch.TEMPLATE, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="terratwin-mau.csv"'})


@router.post("/api/batch")
def submit_batch(body: BatchIn, lang: str = "vi",
                 user: User = Depends(auth.current_user),
                 db: Session = Depends(get_session)) -> dict:
    """Đọc CSV, báo lỗi từng dòng, đẩy phần hợp lệ vào hàng đợi bền."""
    reqlang.set_lang(lang)
    rows, errors = batch.parse_csv(body.csv)
    if not rows:
        raise HTTPException(422, {"message": reqlang.tr("Không có dòng hợp lệ nào.",
                                                        "No valid rows."), "errors": errors})
    active = _active_run(db, user.id)
    if active is not None:
        # Một lô một lúc cho mỗi tài khoản: mỗi thửa đã gọi nguồn dữ liệu miễn phí.
        raise HTTPException(409, {"message": reqlang.tr(
            "Bạn đang có một lô chưa chạy xong — đợi xong rồi gửi lô mới.",
            "You already have a batch running — wait for it to finish."), "job_id": active.id})
    job_id = jobs_db.submit(db, batch.JOB_KIND,
                            {"user_id": user.id, "rows": rows, "lang": reqlang.cur_lang(),
                             "title": body.title, "run_created": True},
                            label=f"Thẩm định {len(rows)} thửa")
    # Tạo bản ghi NGAY: kết quả ghi dần vào đây sau mỗi thửa (chạy tiếp được).
    db.add(BatchRun(id=job_id, user_id=user.id, title=body.title[:200], n_rows=len(rows),
                    rows_json="[]", state="queued"))
    db.commit()
    return {"job_id": job_id, "rows": len(rows), "errors": errors,
            "max_rows": batch.max_rows(), "poll": f"/api/batch/{job_id}"}


@router.get("/api/batch")
def list_batches(user: User = Depends(auth.current_user),
                 db: Session = Depends(get_session)) -> dict:
    runs = db.execute(select(BatchRun).where(BatchRun.user_id == user.id,
                                             BatchRun.state == "done")
                      .order_by(BatchRun.created_at.desc()).limit(50)).scalars().all()
    active = _active_run(db, user.id)
    return {
        "max_rows": batch.max_rows(),
        "active": ({"id": active.id, "state": active.state, "progress": _progress(db, active)}
                   if active else None),
        "runs": [{"id": r.id, "title": r.title, "n_rows": r.n_rows,
                  "created_at": r.created_at.isoformat(timespec="seconds") + "Z",
                  "headline": json.loads(r.summary_json or "{}").get("headline")}
                 for r in runs],
    }


def _own_run(db: Session, run_id: str, user: User) -> BatchRun | None:
    r = db.get(BatchRun, run_id)
    return r if r is not None and r.user_id == user.id else None


@router.get("/api/batch/{run_id}")
def get_batch(run_id: str, user: User = Depends(auth.current_user),
              db: Session = Depends(get_session)) -> dict:
    """Xong → kết quả đầy đủ (bền). Đang chạy → tiến độ. Không phải của bạn → 404."""
    r = _own_run(db, run_id, user)
    if r is None:
        raise HTTPException(404, reqlang.tr("Không có lần thẩm định này.", "No such batch."))
    return _payload(db, r)


def _payload(db: Session, r: BatchRun) -> dict:
    if r.state == "done":
        return {"id": r.id, "state": "done", "title": r.title,
                "created_at": r.created_at.isoformat(timespec="seconds") + "Z",
                "summary": json.loads(r.summary_json), "rows": json.loads(r.rows_json)}
    st = jobs_db.status(db, r.id) or {}
    return {"id": r.id, "state": r.state, "title": r.title, "progress": _progress(db, r),
            "error": st.get("error"), "message": st.get("message")}


# 8/12/2026 — TIẾN ĐỘ ĐẨY VỀ (Server-Sent Events) thay cho trình duyệt hỏi lặp mỗi 3 giây.
# Mỗi luồng tự đóng sau STREAM_MAX_S (gửi "event: reconnect") để trình duyệt mở lượt mới: máy chủ miễn phí của Render ngủ sau
# 15 phút KHÔNG có yêu cầu mới — một kết nối mở mãi có thể không được tính là đang dùng, lô thẩm định sẽ dừng giữa chừng.
# Có tiến độ mới mới gửi; giữ kết nối bằng dòng chú thích ": ping". Trình duyệt hỏng luồng thì tự quay về hỏi lặp như cũ.
STREAM_MAX_S = 120.0
STREAM_TICK_S = 1.5
STREAM_PING_S = 15.0


@router.get("/api/batch/{run_id}/events")
def batch_events(run_id: str, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> StreamingResponse:
    if _own_run(db, run_id, user) is None:
        raise HTTPException(404, reqlang.tr("Không có lần thẩm định này.", "No such batch."))
    uid = user.id

    async def gen():
        import asyncio
        import time

        from starlette.concurrency import run_in_threadpool

        from app import db as dbmod

        def snap():
            s = dbmod.SessionLocal()
            try:
                row = s.get(BatchRun, run_id)
                return _payload(s, row) if row is not None and row.user_id == uid else None
            finally:
                s.close()

        last, t0, pinged = None, time.monotonic(), time.monotonic()
        while True:
            data = await run_in_threadpool(snap)
            if data is None:
                yield "event: gone\ndata: {}\n\n"
                return
            text = json.dumps(data, ensure_ascii=False)
            if text != last:
                yield f"event: progress\ndata: {text}\n\n"
                last = text
            if data["state"] in ("done", "error"):
                return
            now = time.monotonic()
            if now - t0 >= STREAM_MAX_S:
                yield "event: reconnect\ndata: {}\n\n"
                return
            if now - pinged >= STREAM_PING_S:
                yield ": ping\n\n"
                pinged = now
            await asyncio.sleep(STREAM_TICK_S)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/api/batch/{run_id}/csv")
def batch_csv(run_id: str, user: User = Depends(auth.current_user),
              db: Session = Depends(get_session)) -> Response:
    r = _own_run(db, run_id, user)
    if r is None or r.state != "done":
        raise HTTPException(404, reqlang.tr("Không có lần thẩm định đã xong này.",
                                            "No finished batch with this ID."))
    return Response(batch.to_csv(json.loads(r.rows_json)), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="terratwin-tham-dinh-{r.id[:8]}.csv"'})


@router.delete("/api/batch/{run_id}", status_code=204)
def delete_batch(run_id: str, user: User = Depends(auth.current_user),
                 db: Session = Depends(get_session)) -> Response:
    r = _own_run(db, run_id, user)
    if r is None:
        raise HTTPException(404, reqlang.tr("Không có lần thẩm định này.", "No such batch."))
    db.delete(r)
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- giám sát danh mục định kỳ (6/12/2026)

def _watch_out(w) -> dict:
    import json as _json
    d = _json.loads(w.last_diff_json or "{}")
    return {"id": w.id, "source_run_id": w.source_run_id, "title": w.title, "active": bool(w.active),
            "created_at": w.created_at.isoformat(timespec="seconds") + "Z" if w.created_at else None,
            "last_checked_at": w.last_checked_at.isoformat(timespec="seconds") + "Z" if w.last_checked_at else None,
            "last_run_id": w.last_run_id, "pending_run_id": w.pending_run_id,
            "last_diff": ({"headline": d.get("headline"), "n_changed": d.get("n_changed", 0), "worse": d.get("worse", 0),
                           "changed": (d.get("changed") or [])[:20]} if d else None)}


@router.post("/api/batch/{run_id}/watch")
def watch_batch(run_id: str, lang: str = "vi", user: User = Depends(auth.current_user),
                db: Session = Depends(get_session)) -> dict:
    """Theo dõi hằng tuần một danh mục đã thẩm định xong (của chính mình). Gọi lại khi đã theo dõi: trả bản đang có."""
    from app.db import BatchWatch
    reqlang.set_lang(lang)
    run = db.get(BatchRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(404, reqlang.tr("Không tìm thấy lượt thẩm định.", "Appraisal run not found."))
    if run.state != "done":
        raise HTTPException(409, reqlang.tr("Lượt thẩm định chưa xong.", "The appraisal has not finished."))
    w = db.execute(select(BatchWatch).where(BatchWatch.user_id == user.id, BatchWatch.source_run_id == run_id,
                                            BatchWatch.active == 1)).scalars().first()
    if w is None:
        w = BatchWatch(user_id=user.id, source_run_id=run_id, title=(run.title or "")[:200], last_run_id=run_id,
                       last_checked_at=run.created_at)
        db.add(w)
        db.commit()
    return _watch_out(w)


@router.get("/api/batch-watches")
def list_watches(user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    from app.db import BatchWatch
    ws = db.execute(select(BatchWatch).where(BatchWatch.user_id == user.id, BatchWatch.active == 1)
                    .order_by(BatchWatch.created_at.desc())).scalars().all()
    return {"items": [_watch_out(w) for w in ws], "period_days": 7}


@router.delete("/api/batch-watches/{watch_id}")
def unwatch(watch_id: int, user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    from app.db import BatchWatch
    w = db.get(BatchWatch, watch_id)
    if w is None or w.user_id != user.id:
        raise HTTPException(404, "not found")
    w.active = 0
    db.commit()
    return {"ok": True}


@router.post("/api/batch-watches/run")
def run_due_watches(authorization: str | None = Header(default=None), x_cron_key: str | None = Header(default=None),
                    db: Session = Depends(get_session)) -> dict:
    """Cron (radar.yml, 6 giờ/lần) hoặc quản trị: gửi lượt thẩm định lại cho tối đa 2 danh mục tới hạn (≥ 7 ngày)."""
    from app.routes_data import _require_cron_or_admin
    from app.services import batch_watch
    _require_cron_or_admin(authorization, x_cron_key, db)
    return {"started": batch_watch.start_due(db)}
