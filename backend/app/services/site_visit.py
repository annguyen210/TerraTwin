"""ĐI XEM ĐẤT (v1.48.0, 26/12/2026) — luồng 2: người mua đứng tại mảnh đất, mở TerraTwin.

Thứ máy chủ trả (một lần gọi, mỗi phần hỏng thì bỏ phần đó — không đoán):
  · Đường đi mặt trời (thuật toán vị trí mặt trời NOAA — Spencer/Meeus rút gọn, sai số ~1 phút giờ mọc/lặn, < 1° phương vị):
    phương vị mọc/lặn + độ cao giữa trưa hôm nay, hạ chí, đông chí; hướng của nắng gắt buổi chiều (15 giờ). Nhà mặt tiền nhìn về
    hướng nắng chiều thì nóng — điều người mua hỏi ngoài thực địa mà ảnh rao không nói.
  · Tiện ích gần nhất (OpenStreetMap, MỘT truy vấn Overpass gộp): trường học, chợ/siêu thị, cơ sở y tế, đường lớn; mỗi loại cái
    gần nhất + khoảng cách đường chim bay. OSM nông thôn thưa → "không thấy trong OSM" ≠ "không có".
  · Địa hình (DEM Copernicus, passport.terrain): thửa cao/trũng hơn đất quanh.
  · Nước (CHỈ bộ đệm radar — không khởi chạy việc đọc 1–2 phút): số đợt nước phủ từ 2017, đợt gần nhất, radar có mù không.
Khoảng cách / hướng từ người tới thửa tính TRÊN ĐIỆN THOẠI theo GPS (cập nhật liên tục, không cần mạng).
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from app.services.reqlang import tr

VN_TZ = 7.0
_DIRS_VI = ("Bắc", "Đông Bắc", "Đông", "Đông Nam", "Nam", "Tây Nam", "Tây", "Tây Bắc")
_DIRS_EN = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")


def compass(deg: float) -> str:
    i = int(((deg % 360) + 22.5) // 45) % 8
    return tr(_DIRS_VI[i], _DIRS_EN[i])


def _solar(lat: float, lon: float, d: date, hour_local: float) -> tuple[float, float]:
    """(độ cao °, phương vị ° từ Bắc theo chiều kim đồng hồ) của mặt trời lúc `hour_local` (giờ VN) ngày `d` — NOAA."""
    n = d.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1 + (hour_local - VN_TZ - 12) / 24)            # góc năm (rad)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))   # phương trình thời gian (phút)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))   # xích vĩ (rad)
    tst = hour_local * 60 + eqt + 4 * lon - 60 * VN_TZ                            # giờ mặt trời thật (phút)
    ha = math.radians(tst / 4 - 180)                                              # góc giờ
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    zen = math.acos(max(-1.0, min(1.0, cz)))
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(la) - math.tan(decl) * math.cos(la))) + 180
    return 90 - math.degrees(zen), az % 360


def _rise_set(lat: float, lon: float, d: date) -> dict:
    """Giờ + phương vị mọc/lặn (độ cao −0,833°: khúc xạ + bán kính đĩa) và độ cao giữa trưa — tìm bằng chia đôi trên đường cao."""
    def alt(h: float) -> float:
        return _solar(lat, lon, d, h)[0] + 0.833

    noon = max((h / 20 for h in range(0, 480)), key=lambda h: _solar(lat, lon, d, h)[0])

    def bisect(a: float, b: float) -> float:
        for _ in range(40):
            m = (a + b) / 2
            if (alt(a) < 0) == (alt(m) < 0):
                a = m
            else:
                b = m
        return (a + b) / 2
    rise, sett = bisect(0.0, noon), bisect(noon, 24.0)

    def hm(h: float) -> str:
        hh, mm = divmod(int(round(h * 60)), 60)          # 05:59:36 → 06:00 (rà mã PR #143)
        return f"{hh % 24:02d}:{mm:02d}"
    return {"rise": hm(rise), "set": hm(sett), "rise_az": round(_solar(lat, lon, d, rise)[1]), "set_az": round(_solar(lat, lon, d, sett)[1]),
            "noon": hm(noon), "noon_alt": round(_solar(lat, lon, d, noon)[0]), "pm_az": round(_solar(lat, lon, d, 15.0)[1]),
            "pm_alt": round(_solar(lat, lon, d, 15.0)[0])}


def sun(lat: float, lon: float, today: date | None = None) -> dict:
    today = today or (datetime.now(timezone.utc) + timedelta(hours=VN_TZ)).date()
    y = today.year
    days = {"today": today, "june": date(y, 6, 21), "december": date(y, 12, 21)}
    out = {k: _rise_set(lat, lon, d) for k, d in days.items()}
    pm = out["june"]["pm_az"], out["december"]["pm_az"]
    out["afternoon"] = tr(
        f"Nắng gắt buổi chiều (15 giờ) chiếu từ hướng {compass(pm[0])} vào mùa hè và {compass(pm[1])} vào mùa đông — mặt nhà / cửa "
        f"nhìn về phía {compass((pm[0] + pm[1]) / 2)} sẽ nóng nhất.",
        f"Harsh afternoon sun (3 pm) comes from the {compass(pm[0])} in summer and the {compass(pm[1])} in winter — façades / doors "
        f"facing {compass((pm[0] + pm[1]) / 2)} get the hottest.")
    out["method"] = tr("Thuật toán vị trí mặt trời NOAA (sai số ~1 phút, < 1°).", "NOAA solar position algorithm (~1 min, < 1° error).")
    return out


_KINDS = (
    ("school", ("Trường học", "School"), '["amenity"~"^(school|kindergarten|college|university)$"]'),
    ("market", ("Chợ / siêu thị", "Market / supermarket"), '["amenity"="marketplace"]'),
    ("market", None, '["shop"~"^(supermarket|convenience|mall)$"]'),
    ("health", ("Y tế", "Health care"), '["amenity"~"^(hospital|clinic|doctors|pharmacy)$"]'),
    ("road", ("Đường lớn", "Main road"), '["highway"~"^(trunk|primary|secondary)$"]'),
)
RADIUS_M = 3000.0


def _classify(tags: dict) -> str | None:
    a, h, s = tags.get("amenity", ""), tags.get("highway", ""), tags.get("shop", "")
    if a in ("school", "kindergarten", "college", "university"):
        return "school"
    if a == "marketplace" or s in ("supermarket", "convenience", "mall"):
        return "market"
    if a in ("hospital", "clinic", "doctors", "pharmacy"):
        return "health"
    if h in ("trunk", "primary", "secondary"):
        return "road"
    return None


def _seg_km(lat: float, lon: float, pts: list[dict]) -> float | None:
    """Khoảng cách (km) từ điểm tới ĐƯỜNG GẤP KHÚC gần nhất — chiếu phẳng cục bộ (sai số không đáng kể trong vài km).
    Rà mã PR #143: đo tới TÂM của một con đường dài thì đường chạy sát đất vẫn ra "cách vài km"."""
    if not pts:
        return None
    kx, ky = 111.320 * math.cos(math.radians(lat)), 110.574
    xy = [((p["lon"] - lon) * kx, (p["lat"] - lat) * ky) for p in pts if p.get("lat") is not None]
    if len(xy) == 1:
        return math.hypot(*xy[0])
    best = None
    for (x1, y1), (x2, y2) in zip(xy, xy[1:]):
        dx, dy = x2 - x1, y2 - y1
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / (dx * dx + dy * dy)))
        dd = math.hypot(x1 + t * dx, y1 + t * dy)
        best = dd if best is None or dd < best else best
    return best


def amenities(lat: float, lon: float, radius_m: float = RADIUS_M) -> dict | None:
    """Cái gần nhất mỗi loại trong `radius_m` — một truy vấn Overpass gộp. None khi Overpass hỏng."""
    from app.services import datasources as ds, osm
    s, w, n, e = osm._bbox(lat, lon, radius_m)
    bb = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    parts = "".join(f"nwr{sel}({bb});" for _k, _l, sel in _KINDS)           # cả relation (rà mã PR #143)
    d = osm._query(f"[out:json][timeout:25];({parts});out geom tags;")
    if d is None or "elements" not in d:
        return None
    best: dict[str, dict] = {}
    for el in d["elements"]:
        tags = el.get("tags") or {}
        k = _classify(tags)
        if not k:
            continue
        geom = el.get("geometry") or []
        if el.get("type") == "node":
            km = ds._haversine_km(lat, lon, el["lat"], el["lon"]) if el.get("lat") is not None else None
            c = {"lat": el.get("lat"), "lon": el.get("lon")}
        elif geom:
            km = _seg_km(lat, lon, geom)
            c = min(geom, key=lambda p: (p["lat"] - lat) ** 2 + (p["lon"] - lon) ** 2)
        else:
            b = el.get("bounds") or {}
            if not b:
                continue
            c = {"lat": (b["minlat"] + b["maxlat"]) / 2, "lon": (b["minlon"] + b["maxlon"]) / 2}
            km = ds._haversine_km(lat, lon, c["lat"], c["lon"])
        if km is None or km * 1000 > radius_m:                              # hộp vuông → bỏ góc ngoài bán kính
            continue
        if k not in best or km < best[k]["km"]:
            best[k] = {"km": round(km, 3), "name": tags.get("name") or tr("chưa có tên", "unnamed"), "lat": c["lat"], "lon": c["lon"]}
    labels = {k: lbl for k, lbl, _ in _KINDS if lbl}
    items = [{"kind": k, "label": tr(*labels[k]), **best[k]} if k in best else
             {"kind": k, "label": tr(*labels[k]), "km": None,
              "name": tr(f"không thấy trong OpenStreetMap trong {radius_m / 1000:g} km", f"none in OpenStreetMap within {radius_m / 1000:g} km")}
             for k in ("road", "school", "market", "health")]
    return {"items": items, "radius_km": radius_m / 1000,
            "note": tr("Khoảng cách đường chim bay. OpenStreetMap do tình nguyện viên vẽ — nông thôn thưa, \"không thấy\" ≠ \"không có\".",
                       "Straight-line distance. OpenStreetMap is volunteer-mapped — sparse in rural areas; \"none found\" ≠ \"none exists\".")}


def water(lat: float, lon: float) -> dict | None:
    """Lịch sử nước radar CHỈ từ bộ đệm (không khởi chạy việc đọc 1–2 phút)."""
    from app.services import cache_store, water_history as wh
    h = cache_store.get(wh.cache_key(lat, lon))
    blind = wh.blind_cached(lat, lon)
    if not h or not h.get("available"):
        return {"read": False, "blind": blind,
                "text": tr("Chưa đọc lịch sử nước radar cho điểm này — mở trang thửa để đọc (1–2 phút).",
                           "The radar water history isn't read for this point yet — open the plot page to read it (1–2 min).")}
    ev = h.get("events") or []
    last = ev[-1]["start"] if ev else None
    first = str(h.get("first") or "")[:4] or "2017"          # năm của cảnh radar đầu tiên đọc được (rà mã PR #143)
    txt = tr(f"Radar ghi {len(ev)} đợt nước phủ từ {first}" + (f", gần nhất {last[8:10]}/{last[5:7]}/{last[:4]}." if last else "."),
             f"Radar recorded {len(ev)} water events since {first}" + (f", latest {last}." if last else "."))
    if h.get("n_failed"):
        txt += " " + tr(f"({h['n_failed']} cảnh chưa đọc được — có thể sót đợt.)", f"({h['n_failed']} scenes unread — events may be missing.)")
    if blind:
        txt = tr("Radar gần như MÙ ở đây (nhà cửa / tán cây) — số đợt dưới đây có thể thiếu, hỏi người dân xung quanh. ",
                 "Radar is nearly BLIND here (buildings / canopy) — the count below may be incomplete; ask the neighbours. ") + txt
    return {"read": True, "blind": blind, "n_events": len(ev), "last": last, "first": first, "text": txt}


AMENITY_BUDGET_S = 20.0


def brief(lat: float, lon: float) -> dict:
    """Mọi phần chạy SONG SONG; tiện ích OSM có hạn AMENITY_BUDGET_S — Overpass chậm (3 máy gương × 30 s) không được làm hỏng
    cả trang (rà mã PR #143): quá hạn thì phần đó None, phần còn lại vẫn trả."""
    import concurrent.futures as cf
    from app.services import passport, reqlang
    out: dict = {"lat": lat, "lon": lon}
    lang = reqlang.cur_lang()

    def run(fn):
        def go():
            reqlang.set_lang(lang)
            return fn(lat, lon)
        return go
    jobs = {"sun": sun, "amenities": amenities, "water": water, "terrain": passport.terrain}
    ex = cf.ThreadPoolExecutor(max_workers=4)
    futs = {k: ex.submit(run(fn)) for k, fn in jobs.items()}
    for k, f in futs.items():
        try:
            out[k] = f.result(timeout=AMENITY_BUDGET_S if k == "amenities" else 40.0)
        except Exception:  # noqa: BLE001 — từng phần hỏng / quá hạn thì bỏ phần đó
            out[k] = None
    ex.shutdown(wait=False, cancel_futures=True)
    return out
