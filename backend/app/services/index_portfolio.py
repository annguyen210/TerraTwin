"""THỬ NGƯỢC CHỈ SỐ NGẬP VIỄN THÁM CHO CẢ DANH MỤC (12/12/2026, trang /chi-so-bao-hiem, mục "Cả danh mục").

Công ty bảo hiểm không hỏi "thửa này mấy năm chi một lần" mà hỏi "cả danh mục, năm nào phải chi bao nhiêu, năm TỆ NHẤT là
bao nhiêu" — vì lũ đánh nhiều thửa cùng một năm (rủi ro tương quan). Ở đây: chạy CÙNG một ngưỡng radar (services/flood_index.py)
cho mọi thửa đã lưu có lịch sử nước TRONG BỘ NHỚ ĐỆM, rồi gộp theo mùa:
  · mỗi mùa: bao nhiêu thửa radar quan sát đủ, bao nhiêu thửa chạm ngưỡng, tiền phải chi (số thửa chạm × số tiền mỗi thửa);
    tháng bảo hiểm để trống thì mỗi thửa dùng mùa lũ của chính nó → các mùa gộp theo NĂM BẮT ĐẦU mùa (rà mã PR #83);
  · chi trả kỳ vọng mỗi năm = tổng (số mùa chạm / số mùa quan sát × số tiền) của từng thửa — tỉ lệ chưa làm tròn;
  · năm tệ nhất = mùa có nhiều thửa chạm ngưỡng nhất (chỉ xét mùa ≥ một nửa số thửa quan sát được và có ít nhất một thửa chạm).
KHÔNG khởi chạy đọc radar, không gọi ERA5. Lớp phủ đất WorldCover: đọc bộ nhớ đệm; thửa chưa có thì đọc mới tối đa
LANDCOVER_FETCHES lần mỗi lượt, quá thì ghi rõ "chưa có lớp phủ đất" (rà mã PR #83: không để một lượt gọi ra ngoài hàng trăm
lần). Mọi thửa không thử ngược được đều có lý do riêng. Chỉ số radar không tách được lũ với nước cho vào ruộng. Không phải tư
vấn định phí.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

MAX_PLOTS = 100
LANDCOVER_FETCHES = 10     # số thửa tối đa mỗi lượt được đọc mới WorldCover (mỗi lần ~1–3 giây)


def _plot_history(p, auto_months: bool, budget: list[int]) -> tuple[str, dict | None]:
    """(trạng thái, lịch sử nước + đúng các lớp chỉ số cần). Trạng thái: ok / unread / unavailable / no_landcover / no_season."""
    from app.services import cache_store, flood_season, landuse, rice_calendar, water_history
    hit = cache_store.get(water_history.cache_key(p.lat, p.lon))
    if hit is None:
        return "unread", None
    if not hit.get("available"):
        return "unavailable", None
    if landuse.cached_raw(p.lat, p.lon, water_history.RADIUS_M) is None:
        if budget[0] <= 0:
            return "no_landcover", None
        budget[0] -= 1
    s = flood_season.season_cached(p.lat, p.lon) if flood_season.gate_passed() else None
    if auto_months and not s:
        # Mùa lũ của điểm chỉ được tính khi có người mở lịch sử nước có đợt nước — thửa khô chưa có. Không gọi ERA5 ở đây;
        # ghi rõ để người dùng chọn tháng bảo hiểm (rà mã PR #83: trước bị gộp vào "bỏ qua" không lý do).
        return "no_season", None
    urb = water_history.urban(p.lat, p.lon)
    can = None if urb else water_history.canopy(p.lat, p.lon)
    ws = water_history.water_surface(hit.get("baseline_db"))
    r = {**hit, "urban": urb, "canopy": can, "water_surface": ws,
         "flood_season": {"months": s["months"]} if s else None}
    crop = water_history.cropland(p.lat, p.lon)
    r["rice_calendar"] = rice_calendar.build(r, crop["crop_pct"] if crop else None)
    return "ok", r


def build(db: Session, user, cover: str = "50", min_scenes: int = 1, months: list[int] | None = None,
          sum_insured: float | None = None, exclude_crop_starts: bool = False) -> dict:
    from app.db import Plot
    from app.services import flood_index
    q = select(Plot).where(Plot.user_id == user.id)
    n_plots = db.execute(select(func.count()).select_from(q.subquery())).scalar_one()
    plots = db.execute(q.order_by(Plot.created_at).limit(MAX_PLOTS)).scalars().all()      # trần cả câu truy vấn (rà mã PR #83)
    per_plot, seasons, budget = [], {}, [LANDCOVER_FETCHES]
    for p in plots:
        base = {"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon}
        state, r = _plot_history(p, not months, budget)
        if r is None:
            per_plot.append({**base, "state": state})
            continue
        b = flood_index.backtest(r, cover=cover, min_scenes=min_scenes, months=months, exclude_crop_starts=exclude_crop_starts)
        if not b.get("ok"):
            per_plot.append({**base, "state": "blind" if b.get("blind") else "skipped", "message": b.get("message")})
            continue
        for row in b["rows"]:
            y = row["year"]                                      # năm bắt đầu mùa
            s = seasons.setdefault(y, {"label": row["label"] if months else str(y), "year": y, "observed": 0, "triggered": 0})
            s["observed"] += 1
            s["triggered"] += bool(row["triggered"])
        n, k = b["years_observed"], b["years_triggered"]
        per_plot.append({**base, "state": "ok", "years_observed": n, "years_triggered": k, "rate": k / n if n else 0.0,
                         "freq": b["freq"], "months": b["trigger"]["months"],
                         # số mùa chạm ngưỡng CHỈ nhờ đợt trùng đầu vụ (đếm của flood_index, không phải đợt đem ra hiển thị)
                         "crop_only_seasons": int(b.get("years_triggered_on_crop_start") or 0)})
    ok = [x for x in per_plot if x["state"] == "ok"]
    rows = sorted(seasons.values(), key=lambda s: s["year"])
    si = float(sum_insured) if sum_insured and sum_insured > 0 else None
    for s in rows:
        s["share_pct"] = round(100 * s["triggered"] / s["observed"], 1) if s["observed"] else 0.0
        if si:
            s["payout"] = round(s["triggered"] * si)
    big = [s for s in rows if ok and s["observed"] * 2 >= len(ok) and s["triggered"]]   # không mùa nào chạm → không có "năm tệ nhất"
    worst = max(big, key=lambda s: (s["triggered"], s["share_pct"])) if big else None
    count = lambda st: sum(1 for x in per_plot if x["state"] == st)                     # noqa: E731
    out = {
        "n_plots": n_plots, "evaluated": len(ok), "truncated": n_plots > MAX_PLOTS, "max_plots": MAX_PLOTS,
        "unread": count("unread"), "unavailable": count("unavailable"), "blind": count("blind"), "skipped": count("skipped"),
        "no_season": count("no_season"), "no_landcover": count("no_landcover"),
        "trigger": {"cover": cover, "min_scenes": min_scenes, "months": months, "exclude_crop_starts": exclude_crop_starts},
        "seasons": rows, "worst": worst,
        "crop_warning_plots": sum(1 for x in ok if x["crop_only_seasons"]),
        "note": tr("Chỉ số radar, cùng một ngưỡng cho mọi thửa đã đọc radar; tháng bảo hiểm để trống thì mỗi thửa dùng mùa lũ của "
                   "chính nó và các mùa gộp theo năm bắt đầu. Năm tệ nhất chỉ xét mùa có ít nhất một nửa số thửa quan sát được. "
                   "Chỉ số radar không tách được lũ với nước cho vào ruộng; đợt ngập ngắn hơn chu kỳ chụp bị lọt. Không phải tư "
                   "vấn định phí.",
                   "Radar index, one trigger for every plot read by radar; empty insured months means each plot uses its own "
                   "flood season and seasons are grouped by starting year. The worst year only considers seasons where at least "
                   "half of the plots were observed. Radar cannot tell floods from field flooding; floods shorter than the "
                   "revisit are missed. Not pricing advice."),
    }
    if si:
        out["sum_insured"] = round(si)
        out["expected_payout_per_year"] = round(sum(x["rate"] * si for x in ok))    # tỉ lệ chưa làm tròn (rà mã PR #83)
        out["total_insured"] = round(si * len(ok))
    out["plots"] = [{k: v for k, v in x.items() if k != "rate"} for x in per_plot]
    return out
