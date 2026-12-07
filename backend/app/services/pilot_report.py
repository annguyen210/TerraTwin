"""BÁO CÁO ĐỢT THÍ ĐIỂM (7/12/2026) — hiệu quả đo bằng SỐ ĐẾM THẬT, không tô vẽ.

Giải thưởng Chuyển đổi số Việt Nam 2026 đặt "hiệu quả thực tiễn" (năng suất, chi phí, doanh thu, mức hài lòng) ở tỉ trọng
cao nhất (VietTimes 18/4/2026, VnEconomy 14/10/2026). Báo cáo này đếm đúng những thứ đo được trong hệ thống cho MỘT đợt:
  · tài khoản vào từ link mời (users.pilot_code) và số người QUAY LẠI (dấu "active" trong nhật ký ở ≥ 2 ngày khác nhau)
  · việc họ làm: hồ sơ đất số phát hành, thửa đã lưu, thửa đã thẩm định hàng loạt, lô hàng EUDR, kênh cảnh báo đã bật
  · phiếu góp ý của đợt: dễ dùng, tin kết quả, có dùng tiếp, số phút làm, và THỜI GIAN TIẾT KIỆM (chỉ tính trên phiếu có cả
    "trước đây mất bao nhiêu phút" lẫn "lần này mất bao nhiêu phút" — trung vị của hiệu số từng phiếu, không trừ hai trung vị)
Phiếu đã LOẠI (thử nội bộ, rác) không vào số. Dưới 5 phiếu thì KHÔNG hiện điểm trung bình (dễ nhận ra từng người, và chưa
có nghĩa); dưới 30 phiếu thì ghi rõ "dấu hiệu, chưa phải kết luận". Không tên, không email, không liên hệ — kể cả cho quản trị.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

MIN_FOR_MEANS = 5
MIN_FOR_CONCLUSION = 30


def _median(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 1) if xs else None


def _mean(xs: list[int]) -> float | None:
    return round(sum(xs) / len(xs), 2) if xs else None


def feedback_block(rows: list) -> dict:
    n = len(rows)
    paired = [r.minutes_before - r.minutes for r in rows if r.minutes is not None and r.minutes_before is not None]
    show = n >= MIN_FOR_MEANS
    return {
        "n": n,
        "ease_mean": _mean([r.ease for r in rows]) if show else None,
        "trust_mean": _mean([r.trust for r in rows]) if show else None,
        "would_use": {k: sum(1 for r in rows if r.would_use == k) for k in ("yes", "maybe", "no")},
        "minutes_median": _median([r.minutes for r in rows if r.minutes is not None]),
        "minutes_before_median": _median([r.minutes_before for r in rows if r.minutes_before is not None]),
        "minutes_saved_median": _median(paired),
        "minutes_saved_n": len(paired),
    }


def build(db: Session, cohort) -> dict:
    from app.db import AuditLog, BatchRun, Dossier, Lot, NotifyChannel, PilotFeedback, Plot, User
    ids = [i for (i,) in db.execute(select(User.id).where(User.pilot_code == cohort.code))]
    counts = {"accounts": len(ids), "returned": 0, "dossiers": 0, "plots_saved": 0, "plots_batch": 0, "lots": 0,
              "alert_channels": {}}
    if ids:
        days = func.date(AuditLog.at)
        per_user = (select(AuditLog.user_id, func.count(func.distinct(days)).label("d"))
                    .where(AuditLog.user_id.in_(ids), AuditLog.action == "active").group_by(AuditLog.user_id).subquery())
        counts["returned"] = db.execute(select(func.count()).select_from(per_user).where(per_user.c.d >= 2)).scalar_one()
        counts["dossiers"] = db.execute(select(func.count(Dossier.id)).where(Dossier.user_id.in_(ids))).scalar_one()
        counts["plots_saved"] = db.execute(select(func.count(Plot.id)).where(Plot.user_id.in_(ids))).scalar_one()
        counts["plots_batch"] = int(db.execute(select(func.coalesce(func.sum(BatchRun.n_rows), 0))
                                               .where(BatchRun.user_id.in_(ids))).scalar_one())
        counts["lots"] = db.execute(select(func.count(Lot.id)).where(Lot.user_id.in_(ids))).scalar_one()
        for kind, n in db.execute(select(NotifyChannel.kind, func.count(NotifyChannel.id))
                                  .where(NotifyChannel.user_id.in_(ids), NotifyChannel.enabled == 1)
                                  .group_by(NotifyChannel.kind)):
            counts["alert_channels"][kind] = n
    fb = db.execute(select(PilotFeedback).where(PilotFeedback.cohort == cohort.code,
                                                PilotFeedback.excluded_at.is_(None))).scalars().all()
    block = feedback_block(fb)
    notes = []
    if block["n"] < MIN_FOR_MEANS:
        notes.append(f"Dưới {MIN_FOR_MEANS} phiếu góp ý nên chưa hiện điểm trung bình.")
    if block["n"] < MIN_FOR_CONCLUSION:
        notes.append(f"Dưới {MIN_FOR_CONCLUSION} phiếu: mọi tỉ lệ chỉ là dấu hiệu, chưa phải kết luận.")
    if counts["accounts"] == 0:
        notes.append("Chưa có tài khoản nào vào từ link mời của đợt này.")
    return {
        "cohort": {"code": cohort.code, "name": cohort.name, "region": cohort.region,
                   "since": cohort.created_at.date().isoformat() if cohort.created_at else None,
                   "public": bool(cohort.public)},
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "usage": counts,
        "feedback": block,
        "notes": notes,
        "method": ("Số đếm thẳng từ cơ sở dữ liệu lúc mở trang. Người quay lại = mở ứng dụng ở ít nhất 2 ngày khác nhau. "
                   "Thời gian tiết kiệm = trung vị của (phút trước đây − phút lần này) trên từng phiếu ghi cả hai. "
                   "Phiếu đã loại (thử nội bộ, rác) không tính."),
    }
