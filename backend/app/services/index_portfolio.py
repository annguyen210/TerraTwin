"""THỬ NGƯỢC CHỈ SỐ NGẬP VIỄN THÁM CHO CẢ DANH MỤC (12/12/2026, trang /chi-so-bao-hiem, mục "Cả danh mục").

Công ty bảo hiểm không hỏi "thửa này mấy năm chi một lần" mà hỏi "cả danh mục, năm nào phải chi bao nhiêu, năm TỆ NHẤT là
bao nhiêu" — vì lũ đánh nhiều thửa cùng một năm (rủi ro tương quan). Ở đây: chạy CÙNG một ngưỡng (services/flood_index.py,
chế độ radar) cho mọi thửa đã lưu có lịch sử nước TRONG BỘ NHỚ ĐỆM, rồi gộp theo mùa:
  · mỗi mùa: bao nhiêu thửa radar quan sát đủ, bao nhiêu thửa chạm ngưỡng, tiền phải chi (số thửa chạm × số tiền mỗi thửa);
  · chi trả kỳ vọng mỗi năm = tổng (tần suất từng thửa × số tiền) — mỗi thửa dùng mẫu số mùa của chính nó;
  · năm tệ nhất = mùa có nhiều thửa chạm ngưỡng nhất (chỉ xét mùa ≥ một nửa số thửa quan sát được, để không lấy mùa ít dữ liệu).
KHÔNG khởi chạy đọc radar (thửa chưa đọc ghi rõ); không gọi mạng ngoài lớp phủ đất đã lưu. Chỉ số radar không tách được lũ
với nước cho vào ruộng — cùng cảnh báo như từng thửa. Không phải tư vấn định phí.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

MAX_PLOTS = 100


def _plot_history(p) -> dict | None:
    """Lịch sử nước của thửa từ bộ nhớ đệm + đúng các lớp chỉ số cần (mùa lũ đã lưu, đô thị, tán cây, mặt nước, lịch vụ)."""
    from app.services import cache_store, flood_season, rice_calendar, water_history
    hit = cache_store.get(water_history.cache_key(p.lat, p.lon))
    if hit is None:
        return None
    if not hit.get("available"):
        return dict(hit)
    urb = water_history.urban(p.lat, p.lon)
    can = None if urb else water_history.canopy(p.lat, p.lon)
    ws = water_history.water_surface(hit.get("baseline_db"))
    s = flood_season.season_cached(p.lat, p.lon) if flood_season.gate_passed() else None
    r = {**hit, "urban": urb, "canopy": can, "water_surface": ws,
         "flood_season": {"months": s["months"]} if s else None}
    crop = water_history.cropland(p.lat, p.lon)
    r["rice_calendar"] = rice_calendar.build(r, crop["crop_pct"] if crop else None)
    return r


def build(db: Session, user, cover: str = "50", min_scenes: int = 1, months: list[int] | None = None,
          sum_insured: float | None = None, exclude_crop_starts: bool = False) -> dict:
    from app.db import Plot
    from app.services import flood_index
    plots = db.execute(select(Plot).where(Plot.user_id == user.id).order_by(Plot.created_at)).scalars().all()
    per_plot, seasons = [], {}
    for p in plots[:MAX_PLOTS]:
        base = {"id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon}
        r = _plot_history(p)
        if r is None:
            per_plot.append({**base, "state": "unread"})
            continue
        b = flood_index.backtest(r, cover=cover, min_scenes=min_scenes, months=months, exclude_crop_starts=exclude_crop_starts)
        if not b.get("ok"):
            per_plot.append({**base, "state": "blind" if b.get("blind") else "skipped", "message": b.get("message")})
            continue
        for row in b["rows"]:
            s = seasons.setdefault(row["label"], {"label": row["label"], "year": row["year"], "observed": 0, "triggered": 0,
                                                  "crop_start": 0})
            s["observed"] += 1
            if row["triggered"]:
                s["triggered"] += 1
                s["crop_start"] += bool((row.get("event") or {}).get("crop_start"))
        per_plot.append({**base, "state": "ok", "years_observed": b["years_observed"], "years_triggered": b["years_triggered"],
                         "freq": b["freq"], "months": b["trigger"]["months"],
                         "crop_warning": bool(b.get("crop_warning"))})
    ok = [x for x in per_plot if x["state"] == "ok"]
    rows = sorted(seasons.values(), key=lambda s: s["year"])
    si = float(sum_insured) if sum_insured and sum_insured > 0 else None
    for s in rows:
        s["share_pct"] = round(100 * s["triggered"] / s["observed"], 1) if s["observed"] else 0.0
        if si:
            s["payout"] = round(s["triggered"] * si)
    big = [s for s in rows if ok and s["observed"] * 2 >= len(ok) and s["triggered"]]   # không mùa nào chạm → không có "năm tệ nhất"
    worst = max(big, key=lambda s: (s["triggered"], s["share_pct"])) if big else None
    out = {
        "n_plots": len(plots), "evaluated": len(ok), "truncated": len(plots) > MAX_PLOTS,
        "unread": sum(1 for x in per_plot if x["state"] == "unread"),
        "blind": sum(1 for x in per_plot if x["state"] == "blind"),
        "skipped": sum(1 for x in per_plot if x["state"] == "skipped"),
        "trigger": {"cover": cover, "min_scenes": min_scenes, "months": months, "exclude_crop_starts": exclude_crop_starts},
        "seasons": rows, "worst": worst, "plots": per_plot,
        "crop_warning_plots": sum(1 for x in ok if x["crop_warning"]),
        "note": tr("Chạy cùng một ngưỡng radar cho mọi thửa đã đọc radar; tháng bảo hiểm để trống thì mỗi thửa dùng mùa lũ của chính "
                   "nó. Năm tệ nhất chỉ xét mùa có ít nhất một nửa số thửa quan sát được. Chỉ số radar không tách được lũ với nước "
                   "cho vào ruộng; đợt ngập ngắn hơn chu kỳ chụp bị lọt. Không phải tư vấn định phí.",
                   "The same radar trigger for every plot read by radar; empty insured months means each plot uses its own flood "
                   "season. The worst year only considers seasons where at least half of the plots were observed. Radar cannot "
                   "tell floods from field flooding; floods shorter than the revisit are missed. Not pricing advice."),
    }
    if si:
        out["sum_insured"] = round(si)
        out["expected_payout_per_year"] = round(sum(x["freq"] * si for x in ok))
        out["total_insured"] = round(si * len(ok))
    return out
