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
        return f"{int(h):02d}:{int(round((h % 1) * 60)) % 60:02d}"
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


def amenities(lat: float, lon: float, radius_m: float = RADIUS_M) -> dict | None:
    """Cái gần nhất mỗi loại trong `radius_m` — một truy vấn Overpass gộp. None khi Overpass hỏng."""
    from app.services import datasources as ds, osm
    s, w, n, e = osm._bbox(lat, lon, radius_m)
    bb = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    parts = "".join(f"node{sel}({bb});way{sel}({bb});" for _k, _l, sel in _KINDS)
    d = osm._query(f"[out:json][timeout:35];({parts});out center tags;")
    if d is None or "elements" not in d:
        return None
    best: dict[str, dict] = {}
    for el in d["elements"]:
        c = el.get("center") or {"lat": el.get("lat"), "lon": el.get("lon")}
        if c.get("lat") is None or c.get("lon") is None:
            continue
        tags = el.get("tags") or {}
        k = _classify(tags)
        if not k:
            continue
        km = ds._haversine_km(lat, lon, c["lat"], c["lon"])
        if k not in best or km < best[k]["km"]:
            best[k] = {"km": round(km, 2), "name": tags.get("name") or tr("chưa có tên", "unnamed"), "lat": c["lat"], "lon": c["lon"]}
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
    return {"read": True, "blind": blind, "n_events": len(ev), "last": last,
            "text": (tr("Radar KHÔNG nhìn thấy nước ở đây (nhà cửa / tán cây) — hỏi người dân xung quanh.",
                        "Radar CANNOT see water here (buildings / canopy) — ask the neighbours.") if blind and not ev else
                     tr(f"Radar ghi {len(ev)} đợt nước phủ từ 2017" + (f", gần nhất {last[8:10]}/{last[5:7]}/{last[:4]}." if last else "."),
                        f"Radar recorded {len(ev)} water events since 2017" + (f", latest {last}." if last else ".")))}


def brief(lat: float, lon: float) -> dict:
    out: dict = {"lat": lat, "lon": lon}
    for key, fn in (("sun", sun), ("amenities", amenities), ("water", water)):
        try:
            out[key] = fn(lat, lon)
        except Exception:  # noqa: BLE001 — từng phần hỏng thì bỏ phần đó
            out[key] = None
    try:
        from app.services import passport
        out["terrain"] = passport.terrain(lat, lon)
    except Exception:  # noqa: BLE001
        out["terrain"] = None
    return out
