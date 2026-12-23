"""BẢNG ĐIỀU KHIỂN DANH MỤC — /danh-muc (9/12/2026): toàn cảnh mọi thửa đã lưu của một tài khoản, MỞ TỨC THÌ.

Vì sao khác services/portfolio.py (/api/plots/overview): bản đó QUÉT LẠI mọi thửa lúc mở (18 mô-đun × N thửa, chậm và tốn hạn
mức nguồn miễn phí). Bảng điều khiển chỉ dùng thứ ĐÃ CÓ: điểm/hạng và giờ chấm (lượt rà soát nền ghi vào thửa), trạng thái
cảnh báo của lượt rà soát gần nhất (Plot.alert_state), lịch sử nước radar CHỈ từ bộ nhớ đệm (water_history.summary — không đọc
ảnh mới), mã định danh địa điểm. Nút "quét lại toàn bộ" ở giao diện vẫn gọi bản quét đầy đủ khi người dùng muốn.

Những gì ngân hàng / bảo hiểm / HTX cần thấy ở một màn: bao nhiêu thửa đang có cảnh báo, phân bố hạng, năm nào NHIỀU thửa
cùng có nước (rủi ro tương quan — một trận lũ đánh nhiều thửa), cụm thửa gần nhau (DBSCAN, services/concentration.py), vùng
~11 km nặng nhất.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.reqlang import tr

_RANK = {"danger": 0, "warning": 1, "safe": 2, "unknown": 3}
STALE_DAYS = 3
MAX_CLUSTER_PLOTS = 500        # DBSCAN cấp O(n²) — trên trần này không xét cụm (rà mã PR #80: danh mục lớn ăn CPU máy chủ)


def _level(p, now: datetime) -> tuple[str, str | None]:
    """Mức nặng nhất trong lượt rà soát gần nhất của thửa + câu tiêu đề. Cùng quy tắc hết hạn với cảnh báo hiện hành
    (alert_current.STALE_HOURS = 48 giờ): lượt rà soát cũ hơn → "unknown" (không còn biết), không tính là đang cảnh báo.
    Lượt rà soát CÓ mà không có mô-đun nào cảnh báo → "safe" (rà mã PR #80: trước hiện nhầm là "chưa rà soát")."""
    from datetime import timedelta

    from app.services import alert_current
    st = alert_current.sweep_state(p)
    if not st:
        return "unknown", None
    at = st["at"] if st["at"].tzinfo else st["at"].replace(tzinfo=timezone.utc)
    if now - at > timedelta(hours=alert_current.STALE_HOURS):
        return "unknown", None
    mods = st.get("modules") or {}
    if not mods:
        return "safe", None
    worst = min(mods.values(), key=lambda m: _RANK.get(m.get("level"), 9))
    # kiểm Chrome 16/12/2026: /hom-nay in "Bê tông hoá 55.3% … mưa 71.4 mm" — câu lưu từ lượt rà soát chưa qua số kiểu Việt
    from app.services.textfix import alert_text
    return (worst.get("level") or "unknown"), alert_text(worst.get("headline"))


def build(db: Session, user) -> dict:
    from app.db import Plot
    from app.services import concentration, portfolio, water_history
    plots = db.execute(select(Plot).where(Plot.user_id == user.id).order_by(Plot.created_at)).scalars().all()
    if not plots:
        return {"available": False, "message": tr("Danh mục chưa có thửa nào — mở một thửa trên bản đồ rồi bấm Lưu.",
                                                  "No saved plots yet — open a plot on the map and press Save.")}
    now = datetime.now(timezone.utc)
    rows = []
    for p in plots:
        lvl, head = _level(p, now)
        w = water_history.summary(p.lat, p.lon)
        sa = p.scored_at.replace(tzinfo=timezone.utc) if p.scored_at and p.scored_at.tzinfo is None else p.scored_at
        rows.append({
            "id": p.id, "name": p.name, "lat": p.lat, "lon": p.lon, "area_ha": p.area_ha,
            "score": p.score, "grade": p.grade, "scored_at": sa.isoformat() if sa else None,
            "stale": bool(sa and (now - sa).days >= STALE_DAYS),
            "level": lvl, "headline": head, "location_code": getattr(p, "location_code", "") or "",
            "alerts_on": getattr(p, "alerts_on", 1) != 0,      # None (hàng cũ trước khi có cột) = bật
            "water": {"cached": w.get("cached", False), "available": w.get("available"), "n_events": w.get("n_events"),
                      "n_in": w.get("n_in"), "n_out": w.get("n_out"), "last_event": w.get("last_event"),
                      # năm của CẢ đầu và cuối đợt — đợt vắt qua năm mới không mất năm sau (rà mã PR #80)
                      "years": sorted({y for e in (w.get("events") or []) for y in (e["start"][:4], (e.get("end") or e["start"])[:4])}),
                      "p_year": (w.get("annual") or {}).get("p_year"),
                      # radar mù (nhà cửa / tán cây) — trang Hôm nay không được nói "radar chưa thấy nước" ở đây (15/12/2026)
                      "blind": w.get("blind")},
        })
    n = len(rows)
    levels = Counter(r["level"] for r in rows)
    grades = Counter(r["grade"] or "—" for r in rows)
    ha = sum(float(r["area_ha"] or 0) for r in rows)
    at_risk = [r for r in rows if r["level"] in ("danger", "warning")]
    read = [r for r in rows if r["water"]["cached"] and r["water"]["available"]]
    wet = [r for r in read if r["water"]["n_events"]]
    by_year = Counter(y for r in read for y in r["water"]["years"])
    scores = [r["score"] for r in rows if r["score"] is not None]

    # Rủi ro tương quan: năm nhiều thửa CÙNG có nước radar. Gộp theo NĂM, không phải cùng ngày — đợt cách nhau vài tháng (kể cả
    # nước tưới theo vụ) vẫn chung một năm; nói đúng là "trong cùng năm", không nói "cùng lúc" (rà mã PR #80).
    years = [{"year": int(y), "plots": k, "share_pct": round(100 * k / len(read), 1)} for y, k in sorted(by_year.items())] if read else []
    worst_year = max(years, key=lambda x: x["plots"]) if years else None

    # Cụm thửa gần nhau — DBSCAN có sẵn (bán kính, số điểm tối thiểu như thẩm định hàng loạt).
    clusters = []
    if concentration.MIN_PTS <= n <= MAX_CLUSTER_PLOTS:
        labels = concentration.dbscan([(r["lat"], r["lon"]) for r in rows])
        for c in sorted(set(labels) - {-1}):
            mem = [r for r, lb in zip(rows, labels) if lb == c]
            clat, clon = sum(r["lat"] for r in mem) / len(mem), sum(r["lon"] for r in mem) / len(mem)
            clusters.append({"n": len(mem), "share_pct": round(100 * len(mem) / n, 1),
                             "center": {"lat": round(clat, 5), "lon": round(clon, 5)},
                             "radius_km": round(max(concentration.haversine_km((clat, clon), (r["lat"], r["lon"])) for r in mem), 2),
                             "at_risk": sum(1 for r in mem if r["level"] in ("danger", "warning")),
                             "with_water": sum(1 for r in mem if r["water"]["n_events"]),
                             "names": [r["name"] for r in mem][:12]})
        clusters.sort(key=lambda c: (-c["n"], -c["at_risk"]))

    cells: dict[str, dict] = {}
    for r in rows:
        c = cells.setdefault(portfolio._cell(r["lat"], r["lon"]), {"cell": portfolio._cell(r["lat"], r["lon"]), "plots": 0, "at_risk": 0})
        c["plots"] += 1
        c["at_risk"] += r["level"] in ("danger", "warning")
    top_cells = sorted(cells.values(), key=lambda c: (-c["at_risk"], -c["plots"]))[:6]

    rows.sort(key=lambda r: (_RANK.get(r["level"], 9), r["score"] if r["score"] is not None else 999))
    head = (tr(f"{len(at_risk)}/{n} thửa đang có cảnh báo trong lượt rà soát gần nhất",
               f"{len(at_risk)}/{n} plots have an alert in the latest review")
            + (tr(f"; trong năm {worst_year['year']} có {worst_year['plots']}/{len(read)} thửa có nước radar",
                  f"; in {worst_year['year']}, {worst_year['plots']}/{len(read)} plots had radar water during the year")
               if worst_year and worst_year["plots"] >= 2 else "") + ".")
    return {
        "available": True, "headline": head,
        "kpis": {"plots": n, "area_ha": round(ha, 2) or None, "at_risk": len(at_risk),
                 "at_risk_pct": round(100 * len(at_risk) / n, 1), "avg_score": round(sum(scores) / len(scores)) if scores else None,
                 "radar_read": len(read), "radar_wet": len(wet), "codes": sum(1 for r in rows if r["location_code"]),
                 "stale": sum(1 for r in rows if r["stale"])},
        "levels": {k: levels.get(k, 0) for k in ("danger", "warning", "safe", "unknown")},
        "grades": dict(sorted(grades.items())),
        "flood_years": years, "worst_year": worst_year,
        "clusters": clusters, "eps_km": concentration.EPS_KM, "min_pts": concentration.MIN_PTS,
        "clusters_skipped": n > MAX_CLUSTER_PLOTS,
        "cells": top_cells, "plots": rows,
        "notes": {
            "radar": tr("Lịch sử nước chỉ lấy từ thửa đã được đọc radar (mở thửa trên bản đồ để đọc); thửa chưa đọc không tính là "
                        "\"không ngập\".",
                        "Water history only covers plots already read by radar (open a plot on the map to read it); unread plots "
                        "are not counted as \"no flooding\"."),
            "level": tr("Mức cảnh báo lấy từ lượt rà soát nền gần nhất của từng thửa (7 ngày tới), không quét lại khi mở trang.",
                        "Alert levels come from each plot's latest background review (next 7 days); the page does not rescan."),
            "clusters": tr("Gần nhau không có nghĩa chắc chắn cùng gặp thiên tai (khác độ cao, khác lưu vực) — chỉ báo để xem lại "
                           "hạn mức theo vùng.",
                           "Being close does not mean being hit together (different elevation or catchment) — a signal to "
                           "review exposure by area."),
        },
    }
