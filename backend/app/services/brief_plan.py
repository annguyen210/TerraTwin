"""BẢN TIN SÁNG THEO TỪNG THỬA (v1.51.0, 27/12/2026) — luồng 5. Bản cũ (services/brief.py) chỉ đếm: "Đang canh 3 thửa, 2 cảnh
báo" — người nhận không biết hôm nay phải LÀM gì. Bản này trả lời đúng câu đó cho từng thửa, xếp theo mức quan trọng.

Mỗi thửa (đang bật chuông, tối đa MAX_PLOTS) gom MỤC từ dữ liệu thật đã có:
  · cảnh báo còn hiệu lực (services/alert_current — mức nguy hiểm / cảnh báo của lượt rà soát gần nhất)
  · mưa 48 giờ tới (dự báo 7 ngày thật, services/realdata.weather_7d) — ≥ HEAVY_MM là mưa lớn
  · việc đồng HÔM NAY (services/field_week.plan): phun được / đừng phun, bón được / đừng bón, cần tưới
Mỗi mục một ĐIỂM ƯU TIÊN cố định (công khai ở PRIORITY) → mỗi thửa giữ 2 mục cao nhất, thửa có mục cao hơn lên trước. Không có
mô hình học nào ở đây — chỉ sắp xếp những gì đã đo / dự báo, để tin ngắn mà đúng việc.
"""
from __future__ import annotations

from app.services.reqlang import tr

MAX_PLOTS = 5          # số thửa HIỆN trong tin đẩy / thẻ (email: mọi thửa tới SCAN_PLOTS)
SCAN_PLOTS = 20        # số thửa được CHẤM trước khi cắt — xếp hạng trước, cắt sau (rà mã PR #146)
PER_PLOT = 2
HEAVY_MM = 50.0
PRIORITY = {"danger": 100, "warning": 70, "heavy_rain": 60, "no_spray": 30, "irrigate": 25, "no_forecast": 12, "spray_ok": 10,
            "fert_ok": 8, "calm": 0}


def _weather(lat: float, lon: float):
    """Dự báo 7 ngày thật — tách riêng để bộ kiểm chặn được (không gọi mạng thật trong test)."""
    from app.services import realdata
    return realdata.weather_7d(lat, lon)


def plot_items(db, user_id: int, p, cur: dict[int, dict] | None = None) -> list[dict]:
    """Các mục của MỘT thửa, đã xếp giảm dần theo ưu tiên."""
    from app.services import field_week
    items: list[dict] = []
    for a in (cur or {}).get(p.id, []):
        lvl = a.get("level")
        if lvl in ("danger", "warning"):
            head = a.get("headline", "")
            head = head.split(": ", 1)[1] if head.startswith(f"{p.name}: ") else head
            items.append({"kind": lvl, "score": PRIORITY[lvl], "text": head})
    try:
        rows = _weather(p.lat, p.lon)
    except Exception:  # noqa: BLE001
        rows = None
    if not rows:
        items.append({"kind": "no_forecast", "score": PRIORITY["no_forecast"],
                      "text": tr("Chưa lấy được dự báo thời tiết — chưa biết việc đồng hôm nay.", "No weather forecast yet — today's field work is unknown.")})
    if rows:
        known = [r.get("precip") for r in rows[:2]]
        r48 = sum(float(p) for p in known if p is not None) if all(p is not None for p in known) else None   # thiếu số ≠ 0 mm
        if r48 is not None and r48 >= HEAVY_MM:
            items.append({"kind": "heavy_rain", "score": PRIORITY["heavy_rain"],
                          "text": tr(f"Mưa lớn ~{r48:.0f} mm trong 48 giờ tới — khơi rãnh, kê cao đồ đạc.",
                                     f"Heavy rain ~{r48:.0f} mm in the next 48 h — clear drains, raise belongings.")})
        fw = field_week.plan(rows)
        d0 = (fw.get("days") or [None])[0] if fw.get("available") else None
        if d0:
            if d0.get("spray") == "avoid":
                items.append({"kind": "no_spray", "score": PRIORITY["no_spray"], "text": tr("Hôm nay ĐỪNG phun thuốc — ", "Don't spray today — ") + d0.get("spray_why", "")})
            elif d0.get("spray") in ("ok", "cool"):
                items.append({"kind": "spray_ok", "score": PRIORITY["spray_ok"],
                              "text": tr("Hôm nay phun được", "Spraying OK today") + (tr(" (sáng sớm)", " (early morning)") if d0.get("spray") == "cool" else "") + "."})
            if d0.get("irrigate"):
                items.append({"kind": "irrigate", "score": PRIORITY["irrigate"], "text": tr("Đất khô — nên tưới.", "Soil is dry — irrigate.")})
            if d0.get("fertilize") == "ok":
                items.append({"kind": "fert_ok", "score": PRIORITY["fert_ok"], "text": tr("Bón phân được.", "Fertilising OK.")})
    if not items:
        items.append({"kind": "calm", "score": 0, "text": tr("Không có gì bất thường.", "Nothing unusual.")})
    return sorted(items, key=lambda x: -x["score"])


def build(db, user, full: bool = False) -> dict | None:
    """{title, lines[{plot, items[], top}], push_body, text} — None khi người dùng chưa có thửa đang bật chuông."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import or_, select

    from app.db import Plot
    from app.services import alert_current
    plots = db.execute(select(Plot).where(Plot.user_id == user.id, or_(Plot.alerts_on.is_(None), Plot.alerts_on != 0))
                       .order_by(Plot.id)).scalars().all()
    if not plots:
        return None
    from app.db import Alert
    cur: dict[int, list[dict]] = {}
    try:
        cm = alert_current.current_map(db, user.id)               # alert_id → {level, headline}
        if cm:
            for aid, pid in db.execute(select(Alert.id, Alert.plot_id).where(Alert.id.in_(list(cm)))).all():
                if pid is not None:
                    cur.setdefault(pid, []).append(cm[aid])
    except Exception:  # noqa: BLE001
        cur = {}
    lines = []
    for p in plots[:SCAN_PLOTS]:                      # CHẤM trước, cắt sau — thửa nguy hiểm thứ 6 không được rơi mất
        its = plot_items(db, user.id, p, cur)
        lines.append({"plot": p.name, "plot_id": p.id, "items": its if full else its[:PER_PLOT], "top": its[0]["score"]})
    lines.sort(key=lambda x: -x["top"])
    shown = len(plots)
    if not full:
        lines = lines[:MAX_PLOTS]
    day = (datetime.now(timezone.utc) + timedelta(hours=7)).strftime("%d/%m")
    n_alert = sum(1 for ln in lines for i in ln["items"] if i["kind"] in ("danger", "warning"))
    title = tr(f"☀️ TerraTwin — bản tin sáng {day} · {len(plots)} thửa", f"☀️ TerraTwin — morning brief {day} · {len(plots)} plots") + \
        (tr(f" · {n_alert} cảnh báo", f" · {n_alert} alerts") if n_alert else "")
    text = "\n".join(f"• {ln['plot']}: " + " ".join(i["text"] for i in ln["items"]) for ln in lines)
    if shown > len(lines):
        text += "\n" + tr(f"(+{shown - len(lines)} thửa khác — mở TerraTwin để xem.)", f"(+{shown - len(lines)} more plots — open TerraTwin.)")
    push_body = " · ".join(f"{ln['plot']}: {ln['items'][0]['text']}" for ln in lines)[:300]
    return {"title": title, "lines": lines, "text": text, "push_body": push_body,
            "note": tr("Tham khảo — bản tin chính thức: nchmf.gov.vn.", "For reference — official bulletins: nchmf.gov.vn.")}
