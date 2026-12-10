"""LỊCH NƯỚC THEO THÁNG CỦA CẢ DANH MỤC (13/12/2026, trong /danh-muc) — mỗi thửa một hàng, 12 cột tháng: bao nhiêu năm tháng
đó radar thấy nước / bao nhiêu năm tháng đó có ảnh đọc được. Hàng tổng: tỉ lệ thửa-năm có nước theo tháng → "tháng nào cả danh
mục hay có nước" (lịch kiểm tra hiện trường, lịch giải ngân, mùa cần theo dõi).

Cùng cách đếm với lịch tháng của từng thửa (frontend lib/monthGrid.ts): một cảnh "có nước" khi ngày của nó nằm trong một đợt
nước bộ dò đã ghi (event.dates); tháng không có ảnh đọc được KHÔNG tính là khô. Chỉ đọc lịch sử nước đã có — không khởi chạy
radar. Thửa radar không nhìn thấy nước (đô thị, dưới tán cây, mặt nước thường xuyên) ghi rõ, không vẽ thành "khô". Lớp phủ đất
đọc mới tối đa LANDCOVER_FETCHES thửa mỗi lượt như bảng lịch vụ.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

MAX_PLOTS = 100
LANDCOVER_FETCHES = 10


def grid(series: list, events: list) -> tuple[list[dict], list[int]]:
    """12 ô {wet: số năm có nước, seen: số năm có ảnh} + danh sách năm có ảnh. Thuần — bài kiểm gọi thẳng."""
    wet_dates = {d[:10] for e in events for d in (e.get("dates") or [e["start"]])}
    seen: dict[int, set[int]] = {m: set() for m in range(12)}
    wet: dict[int, set[int]] = {m: set() for m in range(12)}
    years: set[int] = set()
    for row in series:
        d = str(row[0])
        y, m = int(d[:4]), int(d[5:7]) - 1
        years.add(y)
        seen[m].add(y)
        if d[:10] in wet_dates:
            wet[m].add(y)
    return [{"wet": len(wet[m]), "seen": len(seen[m])} for m in range(12)], sorted(years)


def build(db: Session, user) -> dict:
    from app.db import Plot
    from app.services import cache_store, landuse, water_history
    q = select(Plot).where(Plot.user_id == user.id)
    n_plots = db.execute(select(func.count()).select_from(q.subquery())).scalar_one()
    plots = db.execute(q.order_by(Plot.created_at).limit(MAX_PLOTS)).scalars().all()
    rows, budget = [], LANDCOVER_FETCHES
    tot_wet, tot_seen, plots_wet = [0] * 12, [0] * 12, [0] * 12
    for p in plots:
        base = {"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon}
        hit = cache_store.get(water_history.cache_key(p.lat, p.lon))
        if hit is None:
            rows.append({**base, "state": "unread"})
            continue
        if not hit.get("available"):
            rows.append({**base, "state": "unavailable"})
            continue
        if landuse.cached_raw(p.lat, p.lon, water_history.RADIUS_M) is None:
            if budget <= 0:
                rows.append({**base, "state": "no_landcover"})
                continue
            budget -= 1
        if water_history.urban(p.lat, p.lon):
            rows.append({**base, "state": "urban"})
            continue
        if water_history.canopy(p.lat, p.lon):
            rows.append({**base, "state": "canopy"})
            continue
        if water_history.water_surface(hit.get("baseline_db")):
            rows.append({**base, "state": "water"})
            continue
        cells, years = grid(hit.get("series") or [], hit.get("events") or [])
        for m, c in enumerate(cells):
            tot_wet[m] += c["wet"]
            tot_seen[m] += c["seen"]
            plots_wet[m] += c["wet"] > 0
        rows.append({**base, "state": "ok", "months": cells, "first": hit.get("first"), "last": hit.get("last"),
                     "n_years": len(years), "n_events": len(hit.get("events") or [])})
    ok = [r for r in rows if r["state"] == "ok"]
    months = [{"month": m + 1, "plot_years_wet": tot_wet[m], "plot_years_seen": tot_seen[m], "plots_wet": plots_wet[m],
               "share_pct": round(100 * tot_wet[m] / tot_seen[m], 1) if tot_seen[m] else None} for m in range(12)]
    ranked = sorted((x for x in months if x["share_pct"]), key=lambda x: -x["share_pct"])
    return {
        "n_plots": n_plots, "truncated": n_plots > MAX_PLOTS, "max_plots": MAX_PLOTS, "evaluated": len(ok),
        "rows": rows, "months": months, "peak_months": [x["month"] for x in ranked[:3]],
        "counts": {s: sum(1 for r in rows if r["state"] == s)
                   for s in ("unread", "unavailable", "no_landcover", "urban", "canopy", "water")},
        "note": tr("Một ô = số năm tháng đó radar thấy nước / số năm tháng đó có ảnh đọc được. Cùng các đợt nước của từng thửa, "
                   "xếp theo tháng — không thêm phép đo. Ở ruộng lúa, tháng có nước có thể là lúc cho nước vào ruộng đầu vụ; "
                   "đợt ngập ngắn hơn chu kỳ chụp (6–12 ngày) bị lọt.",
                   "One cell = years radar saw water in that month / years that month had readable images. The same water "
                   "events of each plot, laid out by month — no extra measurement. On rice fields a wet month may be "
                   "season-start irrigation; floods shorter than the revisit (6–12 days) are missed."),
    }
