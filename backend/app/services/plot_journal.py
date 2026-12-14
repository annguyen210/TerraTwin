"""GĐ6 · NĂNG LỰC 5 + 6 — NHẬT KÝ THỬA: "từ lần mở trước có gì đổi", và ĐỐI CHIẾU BA CHIỀU.

Lý do người ta mở TerraTwin mỗi sáng. Không bảng mới, không tác vụ nền tốn giờ máy: nhật ký dựng KHI
MỞ từ những gì đã có — cảnh báo đã phát + kết quả chấm, câu trả lời một chạm / quan sát thực địa, ảnh
thực địa đã kiểm, số đo cảm biến ĐÃ KÝ, mưa đo được (Open-Meteo, vài ngày gần nhất), cảnh radar
Sentinel-1 mới (so với nền của chính thửa nếu đã đọc lịch sử nước).

QUY TẮC "KHÔNG CÓ THAY ĐỔI THẬT THÌ IM": mỗi sự kiện có cờ `significant`. Chỉ những thứ sau là thay đổi
thật: mưa ≥ 50 mm/ngày (mưa rất to), radar thấy nước phủ, cảnh báo mới / kết quả chấm cảnh báo, người
dùng trả lời hoặc gửi ảnh, cảm biến vượt ngưỡng nhắc (đất khô, mặn). Cảnh radar mới KHÔNG thấy nước,
mưa nhỏ, số đo bình thường → chỉ là bối cảnh, không bật cờ "có thay đổi".

ĐỐI CHIẾU BA CHIỀU: mỗi câu trả lời "ruộng có ngập không" của người dùng được đặt cạnh radar cùng tuần
(±6 ngày) và mưa 3 ngày trước đó → khớp / lệch / chưa đủ dữ liệu. (Nhận nước TRONG ẢNH bằng SegFormer
cần mô hình qua cổng GĐ5 — chưa bật; ảnh hiện vào nhật ký như bằng chứng người dùng, không chấm tự động.)
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services import cache_store
from app.services.reqlang import tr
from app.services.textfix import alert_text, vi_if

RAIN_HEAVY_MM = 50.0        # mưa rất to: > 50 mm/24 giờ (phân cấp mưa của KTTV)
RAIN_CONTEXT_MM = 16.0      # mưa to: hiện làm bối cảnh, không bật cờ
SALINITY_PPT = 4.0          # nhắc chung: lúa thường bị hại khi nước > 4‰ — không phải khuyến cáo theo giống
DEVICE_NEAR_M = 500.0
RECONCILE_DAYS = 6
_EXT_TTL = 3600
_SEEN_TTL = 400 * 86400
DEFAULT_LOOKBACK = timedelta(days=7)
MAX_LOOKBACK = timedelta(days=30)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


VN_OFFSET = timedelta(hours=7)


def _vi_events(out: dict) -> dict:
    """Số & ngày kiểu Việt cho câu tóm tắt và câu từng sự kiện (textfix.vi_text) — chỉ khi yêu cầu tiếng Việt (v1.20)."""
    for k in ("summary", "summary_short"):
        if out.get(k):
            out[k] = vi_if(out[k])
    for e in out.get("events") or []:
        if isinstance(e.get("text"), str):
            e["text"] = vi_if(e["text"])
    return out


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat() + "Z"


def _dist_m(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# ------------------------------------------------------------------ "lần mở trước"

def _seen_key(user_id: int, plot_id: int) -> str:
    return cache_store.make_key("journal-seen", user_id, plot_id)


def last_seen(user_id: int, plot_id: int) -> datetime | None:
    v = cache_store.get(_seen_key(user_id, plot_id))
    try:
        return datetime.fromisoformat(v.rstrip("Z")) if v else None
    except (TypeError, ValueError):
        return None


def mark_seen(user_id: int, plot_id: int, at: datetime | None = None) -> str:
    at = at or _now()
    cache_store.put(_seen_key(user_id, plot_id), _iso(at), _SEEN_TTL)
    return _iso(at)


# ------------------------------------------------------------------ nguồn ngoài (cache 1 giờ)

def rain(lat: float, lon: float, days: int) -> list[dict] | None:
    """Mưa ngày đo được các ngày vừa qua (Open-Meteo, phân tích mô hình gần thời gian thực)."""
    from app.services import realdata
    url = ("https://api.open-meteo.com/v1/forecast"
           f"?latitude={realdata._cell(lat)}&longitude={realdata._cell(lon)}"   # gộp theo ô như dự báo (kiểm 24/10/2026)
           f"&daily=precipitation_sum&past_days={max(1, min(days, 31))}&forecast_days=1&timezone=auto")
    d = realdata._get(url)
    try:
        t, p = d["daily"]["time"], d["daily"]["precipitation_sum"]
    except (KeyError, TypeError):
        return None
    today = date.today().isoformat()
    return [{"date": t[i], "precip": float(p[i])} for i in range(len(t)) if p[i] is not None and t[i] <= today]


def radar(lat: float, lon: float, since: date) -> dict | None:
    """Cảnh Sentinel-1 RTC mới từ `since`. Nếu đã đọc lịch sử nước của thửa (cache) thì so với nền của
    chính thửa và cùng quỹ đạo → có nước / không; chưa đọc thì chỉ báo có cảnh mới."""
    from app.services import mpc, water_history as wh
    box = mpc.bbox_around(lat, lon, wh.RADIUS_M)
    r = mpc._call(mpc.STAC, {"collections": [wh.COLLECTION], "bbox": box,
                             "datetime": f"{since.isoformat()}/{date.today().isoformat()}", "limit": 50})
    if r is None:
        return None
    feats = r.get("features") or []
    hist = cache_store.get(wh.cache_key(lat, lon))
    base = track = None
    if hist and hist.get("available"):
        base = hist["baseline_db"]
        track = (hist["track"]["orbit"], hist["track"]["relative_orbit"])
        feats = [f for f in feats if (f["properties"].get("sat:orbit_state"),
                                      f["properties"].get("sat:relative_orbit")) == track]
    seen, rows = set(), []
    for f in sorted(feats, key=lambda f: f["properties"]["datetime"])[-8:]:
        d = f["properties"]["datetime"][:10]
        if d in seen:
            continue
        seen.add(d)
        s = wh._scene(f["id"], box) if base else None
        rows.append({"date": d, "p50": s["p50"] if s else None,
                     "water": wh.flag({"date": d, **s}, base) if (s and base) else None,
                     "judged": bool(s and base)})
    return {"scenes": rows, "has_baseline": base is not None, "urban": bool(wh.urban(lat, lon) or wh.canopy(lat, lon))}


def _external(lat: float, lon: float, since: datetime) -> dict:
    from app.services import water_history as wh
    # Có/chưa có nền radar (lịch sử nước) là một phần của khoá: vừa đọc xong lịch sử nước thì nhật ký so nền ngay,
    # không giữ câu "chưa so nền" thêm 1 giờ.
    based = cache_store.get(wh.cache_key(lat, lon)) is not None
    key = cache_store.make_key("journal-ext", round(lat, 4), round(lon, 4), since.date().isoformat(), based)
    hit = cache_store.get(key)
    if hit is not None:
        return hit
    days = max(1, (date.today() - since.date()).days + 1)
    out = {"rain": None, "radar": None}
    try:
        out["rain"] = rain(lat, lon, days + 3)          # +3 ngày để đối chiếu mưa trước câu trả lời
    except Exception:  # noqa: BLE001 — nguồn hỏng thì nhật ký ghi "không lấy được", không sập
        pass
    try:
        out["radar"] = radar(lat, lon, since.date() - timedelta(days=RECONCILE_DAYS))
    except Exception:  # noqa: BLE001
        pass
    cache_store.put(key, out, _EXT_TTL)
    return out


# ------------------------------------------------------------------ đối chiếu ba chiều

def reconcile(observed_on: str, occurred: bool, rain_rows: list[dict] | None, scenes: list[dict] | None) -> dict:
    """Câu trả lời của người dùng ↔ radar cùng tuần ↔ mưa 3 ngày trước. Không phán ai đúng — chỉ nói khớp/lệch."""
    d = date.fromisoformat(observed_on)
    near = [s for s in (scenes or []) if s.get("judged") and abs((date.fromisoformat(s["date"]) - d).days) <= RECONCILE_DAYS]
    r3 = None
    if rain_rows:
        win = [x["precip"] for x in rain_rows if 0 <= (d - date.fromisoformat(x["date"])).days <= 3]
        r3 = round(sum(win), 1) if win else None
    radar_wet = any(s["water"] for s in near) if near else None
    rain_heavy = (r3 >= RAIN_HEAVY_MM) if r3 is not None else None
    votes = [v for v in (radar_wet, rain_heavy) if v is not None]
    if not votes:
        verdict = "insufficient"
    elif all(v == occurred for v in votes):
        verdict = "match"
    elif any(v == occurred for v in votes):
        verdict = "partial"
    else:
        verdict = "mismatch"
    return {"verdict": verdict, "radar_water": radar_wet, "radar_dates": [s["date"] for s in near],
            "rain_3d_mm": r3, "user_says": "flooded" if occurred else "not_flooded"}


# ------------------------------------------------------------------ nhật ký

def _ev(at: str, kind: str, significant: bool, text: str, source: str, **extra) -> dict:
    return {"at": at, "kind": kind, "significant": significant, "text": text, "source": source, **extra}


def _db_events(db: Session, user_id: int, plot, since: datetime) -> list[dict]:
    from app.db import Alert, Device, FieldPhoto, Observation, SensorReading
    from app.modules.registry import module_label
    from app.services import iot
    out: list[dict] = []

    # Kiểm Chrome 23/11/2026: /hom-nay hiện 2 dòng TRÙNG HỆT "17/11 13:59 Bảo Lộc… Bê tông hoá 69.5%…" (CSDL có 2 bản ghi
    # cùng phút — hai lượt rà soát chạy chồng). Cùng thửa (nhật ký này đã theo thửa) + cùng câu + cùng phút → một dòng.
    alert_seen: set = set()
    for a in db.execute(select(Alert).where(Alert.plot_id == plot.id, Alert.retro == 0,
                                            Alert.created_at >= since)).scalars():
        text = alert_text(a.headline)
        # Câu cảnh báo bắt đầu bằng tên thửa LÚC TẠO. Kiểm 14/12/2026: /hom-nay còn "Bảo Lộc… (Claude chọn): Thảm thực vật…" dù
        # thửa đã bỏ nhãn đó (9/12/2026) — tên cũ chỉ khác tên hiện tại ở nhãn đó thì hiện tên hiện tại; không sửa CSDL.
        head, sep, rest = text.partition(": ")
        if sep and head != plot.name and head.replace(" (Claude chọn)", "").strip() == plot.name:
            text = plot.name + sep + rest
        k = (text, a.created_at.strftime("%Y-%m-%d %H:%M"))
        if k in alert_seen:
            continue
        alert_seen.add(k)
        out.append(_ev(_iso(a.created_at), "alert", True, text, "TerraTwin radar",
                       module_id=a.module_id, risk_level=a.risk_level))
    graded_seen: set = set()      # kiểm 18/11/2026: hàng "bỏ sót" ghi trùng trong CSDL → chỉ hiện một dòng
    for a in db.execute(select(Alert).where(Alert.plot_id == plot.id, Alert.verified_at.is_not(None),
                                            Alert.verified_at >= since)).scalars():
        k = (a.module_id, a.created_at.date(), a.outcome)
        if k in graded_seen:
            continue
        graded_seen.add(k)
        lab = {"hit": tr("ĐÚNG", "CORRECT"), "false_alarm": tr("báo nhầm", "false alarm"),
               "miss": tr("BỎ SÓT", "MISSED"), "expired": tr("hết hạn, không chấm được", "expired, ungradable")}
        out.append(_ev(_iso(a.verified_at), "graded", a.outcome != "expired",
                       tr(f"Chấm cảnh báo «{module_label(a.module_id)}» ngày {a.created_at.date()}: {lab.get(a.outcome, a.outcome)}",
                          f"Graded «{module_label(a.module_id)}» alert of {a.created_at.date()}: {lab.get(a.outcome, a.outcome)}"),
                       tr("Sổ điểm tự chấm", "Self-graded scorecard"), outcome=a.outcome))

    obs = db.execute(select(Observation).where(Observation.user_id == user_id, Observation.created_at >= since)).scalars().all()
    for o in obs:
        if o.plot_id != plot.id and _dist_m(o.lat, o.lon, plot.lat, plot.lon) > DEVICE_NEAR_M:
            continue
        occurred = o.outcome == "occurred"
        out.append(_ev(_iso(o.created_at), "answer", True,
                       tr(f"Bạn báo «{module_label(o.module_id)}» ngày {o.observed_on}: {'có xảy ra' if occurred else 'không xảy ra'}",
                          f"You reported «{module_label(o.module_id)}» on {o.observed_on}: {'happened' if occurred else 'did not happen'}"),
                       tr("Câu trả lời của bạn", "Your answer"), module_id=o.module_id, observed_on=o.observed_on,
                       occurred=occurred))

    # Xác nhận TỪNG đợt nước radar của chính chủ thửa (18/10/2026) — sự thật mặt đất, cùng loại với câu trả lời một chạm.
    from app.db import WaterConfirm
    lab = {"yes": tr("có ngập", "flooded"), "no": tr("không ngập", "not flooded"), "unsure": tr("không rõ", "not sure")}
    for w in db.execute(select(WaterConfirm).where(WaterConfirm.user_id == user_id, WaterConfirm.updated_at >= since)).scalars():
        if _dist_m(w.lat, w.lon, plot.lat, plot.lon) > DEVICE_NEAR_M:
            continue
        out.append(_ev(_iso(w.updated_at or w.created_at), "water_confirm", w.answer != "unsure",
                       tr(f"Bạn xác nhận đợt nước radar {w.event_start}: {lab.get(w.answer, w.answer)}",
                          f"You confirmed the radar water event of {w.event_start}: {lab.get(w.answer, w.answer)}"),
                       tr("Câu trả lời của bạn", "Your answer"), event_start=w.event_start, answer=w.answer))

    for ph in db.execute(select(FieldPhoto).where(FieldPhoto.user_id == user_id, FieldPhoto.created_at >= since)).scalars():
        if _dist_m(ph.plot_lat, ph.plot_lon, plot.lat, plot.lon) > DEVICE_NEAR_M:
            continue
        wr = getattr(ph, "water_ratio", None)
        seen = (tr(f" · máy thấy ~{wr * 100:.0f}% ảnh là nước (SegFormer, tham khảo)", f" · model sees ~{wr * 100:.0f}% water in the photo (SegFormer, reference)")
                if wr is not None else "")
        out.append(_ev(_iso(ph.created_at), "photo", True,
                       tr(f"Ảnh thực địa mới (kiểm GPS/thời điểm: {ph.verdict})", f"New field photo (GPS/time check: {ph.verdict})") + seen,
                       tr("Ảnh của bạn", "Your photo"), photo_id=ph.id, water_ratio=wr))

    devs = [d for d in db.execute(select(Device).where(Device.user_id == user_id, Device.revoked == 0)).scalars()
            if d.lat is not None and d.lon is not None and _dist_m(d.lat, d.lon, plot.lat, plot.lon) <= DEVICE_NEAR_M]
    for dv in devs:
        rows = db.execute(select(SensorReading).where(SensorReading.device_id == dv.id, SensorReading.received_at >= since)
                          .order_by(SensorReading.measured_at.desc()).limit(200)).scalars().all()
        if not rows:
            continue
        last = json.loads(rows[0].metrics_json)
        sim = tr(" (giả lập)", " (simulated)") if dv.kind == "simulator" else ""
        parts = [f"{iot.METRICS[k][3] if k in iot.METRICS else k} {v}{iot.METRICS[k][2] if k in iot.METRICS else ''}"
                 for k, v in last.items() if k != "battery_v"]
        sal = last.get("salinity_ppt")
        dry = last.get("soil_moisture_pct")
        alarm = (sal is not None and sal >= SALINITY_PPT) or (dry is not None and dry < iot.DRY_SOIL_PCT)
        text = tr(f"Cảm biến “{dv.name}”{sim}: {', '.join(parts)} ({len(rows)} số đo mới)",
                  f"Sensor “{dv.name}”{sim}: {', '.join(parts)} ({len(rows)} new readings)")
        if sal is not None and sal >= SALINITY_PPT:
            text += tr(f" — mặn ≥ {SALINITY_PPT:g}‰ (ngưỡng nhắc chung)", f" — salinity ≥ {SALINITY_PPT:g}‰ (generic reminder)")
        out.append(_ev(_iso(rows[0].measured_at), "sensor", alarm, text, tr("Số đo đã ký Ed25519", "Ed25519-signed readings"),
                       device_id=dv.id, metrics=last, simulated=dv.kind == "simulator",
                       received_at=_iso(rows[0].received_at)))
    return out


def _ext_events(ext: dict, since: datetime) -> tuple[list[dict], dict]:
    out: list[dict] = []
    ctx: dict = {"rain_total_mm": None, "radar_latest": None, "rain_ok": ext.get("rain") is not None,
                 "radar_ok": ext.get("radar") is not None}
    rr = [x for x in (ext.get("rain") or []) if x["date"] >= since.date().isoformat()]
    if ext.get("rain") is not None:
        ctx["rain_total_mm"] = round(sum(x["precip"] for x in rr), 1)
    for x in rr:
        if x["precip"] >= RAIN_HEAVY_MM:
            out.append(_ev(x["date"] + "T00:00:00Z", "rain", True,
                           tr(f"Mưa rất to {x['precip']:.0f} mm ngày {x['date']}", f"Very heavy rain {x['precip']:.0f} mm on {x['date']}"),
                           "Open-Meteo", precip_mm=x["precip"]))
        elif x["precip"] >= RAIN_CONTEXT_MM:
            out.append(_ev(x["date"] + "T00:00:00Z", "rain", False,
                           tr(f"Mưa to {x['precip']:.0f} mm ngày {x['date']}", f"Heavy rain {x['precip']:.0f} mm on {x['date']}"),
                           "Open-Meteo", precip_mm=x["precip"]))
    rad = ext.get("radar") or {}
    for s in rad.get("scenes") or []:
        if s["date"] < since.date().isoformat():
            continue
        if s["water"]:
            out.append(_ev(s["date"] + "T00:00:00Z", "water", True,
                           tr(f"Radar ngày {s['date']} thấy nước phủ {s['water']} thửa", f"Radar on {s['date']} saw water over {s['water']} of the plot"),
                           "Sentinel-1 RTC", cover=s["water"]))
        else:
            urb = rad.get("urban")
            out.append(_ev(s["date"] + "T00:00:00Z", "radar", False,
                           tr(f"Ảnh radar mới ngày {s['date']}" + ((": không thấy nước" + (" (đô thị/tán cây dày: radar không thấy được ngập ở đây)" if urb else ""))
                                                                    if s["judged"] else " (chưa đọc lịch sử nước nên chưa so với nền)"),
                              f"New radar image on {s['date']}" + ((": no water" + (" (urban/dense canopy: radar can't see flooding here)" if urb else ""))
                                                                    if s["judged"] else " (water history not read yet, no baseline)")),
                           "Sentinel-1 RTC"))
        ctx["radar_latest"] = s
    return out, ctx


def journal(db: Session, user_id: int, plot, since: datetime | None = None, fast: bool = False) -> dict:
    """Nhật ký một thửa từ `since` (mặc định: lần mở trước, chưa mở bao giờ thì 7 ngày)."""
    seen = last_seen(user_id, plot.id)
    since = since or seen or (_now() - DEFAULT_LOOKBACK)
    since = max(since, _now() - MAX_LOOKBACK)
    events = _db_events(db, user_id, plot, since)
    ctx: dict = {}
    ext = None
    if not fast:
        ext = _external(plot.lat, plot.lon, since)
        more, ctx = _ext_events(ext, since)
        events += more
        scenes = (ext.get("radar") or {}).get("scenes")
        for e in events:
            if e["kind"] == "answer" and e.get("module_id") == "flood":
                e["reconcile"] = reconcile(e["observed_on"], e["occurred"], ext.get("rain"), scenes)
    events.sort(key=lambda e: e["at"], reverse=True)
    sig = [e for e in events if e["significant"]]
    return _vi_events({
        "plot_id": plot.id, "since": _iso(since), "first_open": seen is None, "fast": fast,
        "changed": bool(sig), "n_significant": len(sig),
        "summary": summary(since, sig, ctx) if not fast else None,
        "summary_short": summary(since, sig, ctx, with_events=False) if not fast else None,
        "events": events, "context": ctx,
        "rule": tr("Chỉ báo khi có thay đổi thật: mưa ≥ 50 mm/ngày, radar thấy nước, cảnh báo mới hoặc kết quả chấm, "
                   "câu trả lời/ảnh của bạn, cảm biến vượt ngưỡng nhắc. Còn lại là bối cảnh.",
                   "Only real changes count: rain ≥ 50 mm/day, radar sees water, a new alert or grading, your "
                   "answer/photo, a sensor crossing a reminder threshold. Everything else is context."),
    })


def summary(since: datetime, sig: list[dict], ctx: dict, with_events: bool = True) -> str:
    """with_events=False cho chỗ hiện tóm tắt NGAY TRÊN danh sách sự kiện (PlotJournal, WatchHere): kiểm 18/11/2026 thấy
    "Chấm cảnh báo … BỎ SÓT" hiện hai lần liền — một trong câu tóm tắt, một trong danh sách. Bản đó chỉ đếm."""
    when = (since + VN_OFFSET).strftime("%d/%m %H:%M")      # since là UTC — in theo giờ Việt Nam (UTC+7, không đổi giờ mùa)
    bits: list[str] = []
    if ctx.get("rain_total_mm") is not None:
        bits.append(tr(f"mưa tổng {ctx['rain_total_mm']:g} mm", f"total rain {ctx['rain_total_mm']:g} mm"))
    s = ctx.get("radar_latest")
    if s and not any(e["kind"] == "water" for e in sig):
        bits.append(tr(f"ảnh radar mới ngày {s['date']} " + ("thấy nước" if s["water"] else "không thấy nước" if s["judged"] else "chưa so nền"),
                       f"new radar image {s['date']} " + ("shows water" if s["water"] else "no water" if s["judged"] else "no baseline yet")))
    head = [e["text"] for e in sig if e["kind"] != "rain"][:3]
    if not with_events and head:
        n = sum(1 for e in sig if e["kind"] != "rain")
        head = [tr(f"{n} thay đổi (xem dưới)", f"{n} change(s) (see below)")]
    if not sig:
        return vi_if(tr(f"Từ {when}: không có thay đổi đáng kể" + (f" ({', '.join(bits)})." if bits else "."),
                        f"Since {when}: no significant change" + (f" ({', '.join(bits)})." if bits else ".")))
    return vi_if(tr(f"Từ {when}: ", f"Since {when}: ") + "; ".join(bits + head) + ".")


# ------------------------------------------------------------------ nhật ký CÔNG KHAI (chưa đăng nhập)

# Các thửa mẫu (8 từ 17/10/2026) mà tác vụ .github/workflows/journal-live.yml canh MỖI NGÀY bằng dữ liệu thật (giữ khớp với
# ops/journal_gate.py PLOTS). Kết quả ghi trên nhánh `journal-log` của kho công khai.
SAMPLE_PLOTS = [("Quảng Điền, Huế (lúa)", 16.5751, 107.4952), ("Phong Điền, Cần Thơ", 10.0452, 105.7469),
                ("Đông Anh, Hà Nội", 21.1405, 105.8468), ("Lâm Hà, Lâm Đồng (cà phê)", 11.7536, 108.2190),
                ("Trần Văn Thời, Cà Mau", 9.0820, 104.9690), ("Điện Bàn, Quảng Nam", 15.8890, 108.2500),
         # 17/10/2026: thêm 2 thửa RUỘNG không thuộc đô thị (Đông Anh, Điện Bàn nằm giữa phố — radar mù), giữ 6 thửa cũ
         ("Ruộng lúa Bến Tre", 10.07, 106.57), ("Ruộng lúa ven đô Hà Nội", 21.12, 105.89)]
LIVE_URL = "https://raw.githubusercontent.com/annguyen210/TerraTwin/journal-log/journal.jsonl"
LIVE_BRANCH = "https://github.com/annguyen210/TerraTwin/tree/journal-log"
_live_memo: dict = {"at": 0.0, "v": None}


def live_samples() -> dict | None:
    """Bản ghi mới nhất của nhật ký sống các thửa mẫu (cache 1 giờ). Lỗi mạng → bản cũ hoặc None."""
    import time
    import urllib.request
    if _live_memo["v"] is not None and time.time() - _live_memo["at"] < 3600:
        return _live_memo["v"]
    try:
        req = urllib.request.Request(LIVE_URL, headers={"User-Agent": "terratwin-journal/1"})
        with urllib.request.urlopen(req, timeout=8) as r:
            lines = [ln for ln in r.read().decode("utf-8").splitlines() if ln.strip()]
        rec = json.loads(lines[-1])
    except Exception:  # noqa: BLE001
        _live_memo["at"] = time.time() - 3300            # thử lại sau 5 phút
        return _live_memo["v"]
    where = {n: (la, lo) for n, la, lo in SAMPLE_PLOTS}
    v = {"at": rec.get("at"), "days": rec.get("days"), "n_days": len(lines), "branch": LIVE_BRANCH,
         "plots": [{"name": p.get("name"), "lat": where.get(p.get("name"), (None, None))[0],
                    "lon": where.get(p.get("name"), (None, None))[1], "rain_total_mm": p.get("rain_total_mm"),
                    "n_significant": len(p.get("significant") or []), "significant": p.get("significant") or [],
                    "rain_ok": p.get("rain_ok"), "radar_ok": p.get("radar_ok")} for p in rec.get("plots", [])]}
    _live_memo.update(at=time.time(), v=v)
    return v


def public_journal(lat: float, lon: float, days: int = 7) -> dict:
    """Nhật ký `days` ngày qua của MỘT TOẠ ĐỘ chỉ từ nguồn công khai (mưa Open-Meteo, radar Sentinel-1) — cho người
    chưa đăng nhập (báo cáo kiểm toàn bộ 12/10/2026, mục 5: tab Canh đất gần như trống). Không có câu trả lời, ảnh,
    cảm biến — những thứ đó cần thửa đã lưu."""
    since = datetime.combine(date.today() - timedelta(days=max(1, min(days, 30))), datetime.min.time())
    ext = _external(lat, lon, since)
    events, ctx = _ext_events(ext, since)
    events.sort(key=lambda e: e["at"], reverse=True)
    sig = [e for e in events if e["significant"]]
    return _vi_events({"lat": lat, "lon": lon, "since": _iso(since), "days": days, "changed": bool(sig), "n_significant": len(sig),
            "summary": summary(since, sig, ctx), "summary_short": summary(since, sig, ctx, with_events=False),
            "events": events, "context": ctx,
            "rule": tr("Chỉ nguồn công khai: mưa ≥ 50 mm/ngày (Open-Meteo), radar Sentinel-1 thấy nước. Lưu thửa để thêm "
                       "câu trả lời, ảnh, cảm biến và báo đẩy.",
                       "Public sources only: rain ≥ 50 mm/day (Open-Meteo), Sentinel-1 radar sees water. Save the plot to add "
                       "your answers, photos, sensors and push alerts."),
            "samples": live_samples()})
