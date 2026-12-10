"""BẢNG LỊCH VỤ LÚA CỦA CẢ DANH MỤC — cho hợp tác xã / hồ sơ MRV đề án 1 triệu ha (11/12/2026, mục ở /danh-muc).

Mỗi thửa đã lưu một hàng, mỗi năm một cột: số lần nước mặt ruộng đầu vụ radar thấy (services/rice_calendar.py). CHỈ đọc lịch
sử nước ĐÃ có trong bộ nhớ đệm — thửa chưa đọc radar ghi "chưa đọc", không tự khởi chạy đọc ảnh (tốn hạn mức). Thửa không
phải ruộng (WorldCover < 50% trồng trọt), giữa nhà cửa hay dưới tán cây → không có lịch vụ, nói rõ lý do.
Vẫn là CẬN DƯỚI: năm ảnh thưa (12 ngày một lần chụp) lọt nhiều đầu vụ; radar không tách được lũ với nước cho vào ruộng.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

MAX_PLOTS = 100        # mỗi thửa đã đọc phải chú giải lại (lớp phủ đất, mùa lũ…) — trần để trang không chậm


def build(db: Session, user) -> dict:
    from app.db import Plot
    from app.services import cache_store, water_history
    plots = db.execute(select(Plot).where(Plot.user_id == user.id).order_by(Plot.created_at)).scalars().all()
    rows, years = [], set()
    for p in plots[:MAX_PLOTS]:
        base = {"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon}
        hit = cache_store.get(water_history.cache_key(p.lat, p.lon))
        if hit is None:
            rows.append({**base, "state": "unread"})
            continue
        if not hit.get("available"):
            rows.append({**base, "state": "unavailable"})
            continue
        r = water_history._annotate(hit, p.lat, p.lon)
        rc = r.get("rice_calendar")
        if not rc:
            why = "urban" if r.get("urban") else "canopy" if r.get("canopy") else "water" if r.get("water_surface") else "not_rice"
            rows.append({**base, "state": why})
            continue
        ys = {str(y["year"]): {"n": y["n_starts"], "starts": y["starts"], "sparse": y["sparse"], "partial": y["partial"]}
              for y in rc["years"]}
        years.update(ys)
        rows.append({**base, "state": "rice", "years": ys, "typical": rc.get("typical_per_year"),
                     "max": rc.get("max_per_year"), "n_seasons": len(rc.get("seasons") or [])})
    rice = [r for r in rows if r["state"] == "rice"]
    return {
        "rows": rows, "years": sorted(years), "truncated": len(plots) > MAX_PLOTS, "n_plots": len(plots),
        "counts": {"rice": len(rice), "unread": sum(1 for r in rows if r["state"] == "unread"),
                   "other": sum(1 for r in rows if r["state"] not in ("rice", "unread"))},
        "note": tr("Số lần nước mặt ruộng đầu vụ radar thấy mỗi năm — CẬN DƯỚI: năm ảnh thưa (12 ngày một lần chụp, 2022–2025) "
                   "lọt nhiều đầu vụ; radar không tách được lũ với nước cho vào ruộng; không kiểm được tưới ngập – khô xen kẽ giữa vụ. "
                   "Là bằng chứng độc lập đi kèm nhật ký đồng ruộng, không thay nó.",
                   "Season-start field flooding seen by radar per year — a LOWER BOUND: sparse years (12-day revisit, 2022–2025) "
                   "miss many starts; radar cannot tell floods from field flooding; mid-season wetting-drying is not verifiable. "
                   "Independent evidence alongside field diaries, not a replacement."),
    }
