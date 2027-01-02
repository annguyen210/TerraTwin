"""GIÁM SÁT DANH MỤC ĐỊNH KỲ (6/12/2026) — mở rộng 4/4.

Thẩm định một lần là ảnh chụp; ngân hàng cần biết KHI NÀO một thửa trong danh mục đổi mức rủi ro. Mỗi danh mục được theo
dõi (bảng batch_watches) được thẩm định LẠI mỗi tuần bằng ĐÚNG hàng đợi của Thẩm định hàng loạt (batch.JOB_KIND — một lô
một lúc mỗi tài khoản, giãn nhịp nguồn dữ liệu miễn phí), rồi so với lần trước:
  · thửa đổi mức rủi ro (an toàn → cảnh báo …), thêm mối đe doạ mới, số đợt hiểm hoạ 10 năm tăng, thẩm định lỗi
Chỉ báo qua kênh người dùng đã cài (email, Zalo, Telegram, webhook, ntfy) khi CÓ thay đổi đáng báo — không gửi "vẫn yên".
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

PERIOD = timedelta(days=7)
_RANK = {"danger": 0, "warning": 1, "safe": 2, "unknown": 3}
_LV = {"danger": ("Nguy hiểm", "Danger"), "warning": ("Cảnh báo", "Warning"), "safe": ("An toàn", "Safe"),
       "unknown": ("Chưa rõ", "Unknown")}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _lv(x: str | None) -> str:
    v = _LV.get(x or "unknown", _LV["unknown"])
    return tr(v[0], v[1])


def diff(prev_rows: list[dict], new_rows: list[dict]) -> dict:
    """So hai lượt thẩm định cùng danh sách thửa (khớp theo mã thửa). Trả {changed, n_changed, worse, headline}."""
    prev = {r.get("ref"): r for r in prev_rows}
    changed = []
    for r in new_rows:
        p = prev.get(r.get("ref"))
        if p is None:
            continue
        item = {"ref": r.get("ref"), "lat": r.get("lat"), "lon": r.get("lon"),
                "from_level": p.get("risk_level"), "to_level": r.get("risk_level"), "notes": []}
        if p.get("risk_level") != r.get("risk_level"):
            item["notes"].append(tr(f"mức rủi ro {_lv(p.get('risk_level'))} → {_lv(r.get('risk_level'))}",
                                    f"risk {_lv(p.get('risk_level'))} → {_lv(r.get('risk_level'))}"))
        new_drv = [d for d in (r.get("drivers") or []) if d not in (p.get("drivers") or [])]
        if new_drv:
            item["notes"].append(tr("mối đe doạ mới: ", "new threats: ") + ", ".join(new_drv))
        ph, nh = p.get("history_10y") or {}, r.get("history_10y") or {}
        up = {k: int(nh[k]) - int(ph.get(k) or 0) for k in nh
              if isinstance(nh.get(k), (int, float)) and int(nh[k]) > int(ph.get(k) or 0)}
        if up:
            item["notes"].append(tr("thêm đợt hiểm hoạ 10 năm: ", "more 10-year hazard episodes: ")
                                 + ", ".join(f"{k} +{n}" for k, n in up.items()))
        if r.get("error") and not p.get("error"):
            item["notes"].append(tr("lần này không thẩm định được", "could not be appraised this time"))
        if item["notes"]:
            item["worse"] = _RANK.get(r.get("risk_level"), 9) < _RANK.get(p.get("risk_level"), 9)
            changed.append(item)
    worse = sum(1 for c in changed if c.get("worse"))
    return {"changed": changed, "n_changed": len(changed), "worse": worse,
            "headline": (tr(f"{len(changed)} thửa có thay đổi ({worse} thửa xấu đi) so với lần trước.",
                            f"{len(changed)} plots changed ({worse} got worse) since last time.") if changed
                         else tr("Không thửa nào đổi so với lần trước.", "No plot changed since last time."))}


def _input_rows(run_rows: list[dict]) -> list[dict]:
    return [{"ref": r["ref"], "lat": r["lat"], "lon": r["lon"], "area_ha": r.get("area_ha")}
            for r in run_rows if r.get("ref") is not None and r.get("lat") is not None and r.get("lon") is not None]


def start_due(db: Session, max_n: int = 2) -> list[dict]:
    """Gửi lượt thẩm định lại cho các danh mục tới hạn (≥ 7 ngày từ lần kiểm cuối, chưa có lượt đang chạy, tài khoản không
    bận lô khác). Tối đa `max_n` mỗi lần gọi — máy chủ miễn phí. Gọi bởi cron (radar.yml) hoặc quản trị."""
    from app.db import BatchRun, BatchWatch
    from app.services import batch, jobs_db, reqlang
    started = []
    due = db.execute(select(BatchWatch).where(BatchWatch.active == 1, BatchWatch.pending_run_id.is_(None))
                     .order_by(BatchWatch.id)).scalars().all()
    due.sort(key=lambda w: w.last_checked_at or datetime.min)       # chưa kiểm lần nào → trước
    for w in due:
        if len(started) >= max_n:
            break
        if w.last_checked_at and _now() - w.last_checked_at < PERIOD:
            continue
        busy = db.execute(select(BatchRun.id).where(BatchRun.user_id == w.user_id,
                                                    BatchRun.state.in_(("queued", "running")))).first()
        if busy:
            continue
        base = db.get(BatchRun, w.last_run_id or w.source_run_id)
        rows = _input_rows(json.loads(base.rows_json or "[]")) if base else []
        if not rows:
            w.active = 0                                                # lượt gốc đã bị xoá: thôi theo dõi
            continue
        title = (tr("Giám sát: ", "Watch: ") + (w.title or w.source_run_id))[:200]
        job_id = jobs_db.submit(db, batch.JOB_KIND, {"user_id": w.user_id, "rows": rows, "lang": reqlang.cur_lang(),
                                                     "title": title, "run_created": True},
                                label=f"Giám sát {len(rows)} thửa")
        db.add(BatchRun(id=job_id, user_id=w.user_id, title=title, n_rows=len(rows), rows_json="[]", state="queued"))
        w.pending_run_id = job_id
        started.append({"watch_id": w.id, "run_id": job_id, "rows": len(rows)})
    db.commit()
    return started


def finish(db: Session, run) -> dict | None:
    """Lượt thẩm định vừa XONG: nếu là lượt giám sát thì so với mốc trước, lưu, và báo khi có thay đổi. Không ném lỗi."""
    from app.db import BatchRun, BatchWatch, NotifyChannel, User
    from app.services import notify
    w = db.execute(select(BatchWatch).where(BatchWatch.pending_run_id == run.id)).scalars().first()
    if w is None:
        return None
    base = db.get(BatchRun, w.last_run_id or w.source_run_id)
    d = diff(json.loads(base.rows_json or "[]") if base else [], json.loads(run.rows_json or "[]"))
    w.last_diff_json = json.dumps({**d, "run_id": run.id, "prev_run_id": base.id if base else None}, ensure_ascii=False)
    w.last_run_id, w.pending_run_id, w.last_checked_at = run.id, None, _now()
    db.commit()
    name = w.title or w.source_run_id
    alerts = [{"plot_id": None, "module_id": "batch_watch", "risk_level": c["to_level"] or "unknown",
               "headline": tr(f"Danh mục \"{name}\": thửa {c['ref']} — ", f"Portfolio \"{name}\": plot {c['ref']} — ")
                           + "; ".join(c["notes"]),
               "recommendation": tr("Mở báo cáo thẩm định của thửa để xem số đo và nguồn.",
                                    "Open the plot's appraisal report for measurements and sources.")}
              for c in d["changed"] if c.get("worse") or c["to_level"] in ("warning", "danger")]
    owner = db.get(User, w.user_id) if alerts else None
    if alerts and owner is not None and not getattr(owner, "consent_alerts", 1):
        alerts = []                        # chủ danh mục đã chọn KHÔNG nhận cảnh báo ra kênh ngoài (rà mã PR #172)
    if alerts:
        try:
            chans = db.execute(select(NotifyChannel).where(NotifyChannel.user_id == w.user_id)).scalars().all()
            notify.dispatch(chans, alerts)
            db.commit()
        except Exception:  # noqa: BLE001 — báo là phần thêm; kết quả so sánh đã lưu
            db.rollback()
    return d
