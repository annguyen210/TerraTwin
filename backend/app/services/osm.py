"""OpenStreetMap qua Overpass API — hạ tầng do con người dựng, miễn phí, không key.

VÌ SAO CẦN NGUỒN NÀY: ba ngành còn trống trong bản thiết kế (Đô thị & Quy hoạch,
Khai khoáng & Hạ tầng, Chuỗi cung ứng) đều hỏi về thứ VỆ TINH VÀ KHÍ TƯỢNG KHÔNG
TRẢ LỜI ĐƯỢC: ở đây có bao nhiêu nhà, bao nhiêu đường, có mỏ nào không, đi ra
quốc lộ mất bao xa. Đó là dữ liệu hạ tầng, và OSM là nguồn mở tốt nhất cho nó ở
Việt Nam.

Ảnh vệ tinh nhìn thấy "bề mặt cứng"; OSM nói cho biết bề mặt cứng đó LÀ GÌ —
nhà ở, nhà máy, mỏ đá, hay đường cao tốc. Hai nguồn bổ sung nhau chứ không thay
nhau.

GIỚI HẠN PHẢI BIẾT VÀ PHẢI NÓI RA:
  · OSM do tình nguyện viên vẽ. Thành phố lớn ở VN khá đầy đủ; nông thôn và
    miền núi thì thưa. "Không có nhà nào trong OSM" KHÔNG có nghĩa là không có
    nhà — nên mọi kết quả đều kèm mức độ đầy đủ của dữ liệu.
  · Overpass công cộng có hạn mức và hay chậm. Timeout ngắn, cache 7 ngày (hạ
    tầng không đổi theo giờ), hỏng thì trả None chứ không đoán.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app.services.reqlang import tr

# Overpass công cộng chỉ cho MỖI IP 2 slot chạy cùng lúc; quá thì trả 429 hoặc
# 504. Trần chung của phần mềm là 6 lượt gọi ra ngoài, nên nếu không có cổng
# riêng cho OSM thì chính phần mềm tự làm hỏng lời gọi của mình — đúng lỗi đã
# gặp: mô-đun mỏ hỏng ba lần liên tiếp chỉ vì chạy ngay sau mấy lượt OSM khác.
_GATE = threading.BoundedSemaphore(1)

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",   # gương, dùng khi cái đầu nghẽn
    # GĐ6 (9/10/2026): trên Render hai máy trên hay trả 504/429 cho IP dùng chung → khoảng cách tới sông
    # thành "không tra được". Gương thứ ba, chậm hơn (~25 s) nhưng nhận truy vấn khi hai máy kia nghẽn.
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
ENDPOINT = ENDPOINTS[0]
# Overpass yêu cầu User-Agent nhận dạng được. Phải THUẦN ASCII — header HTTP
# mã hoá latin-1, một chữ tiếng Việt có dấu ở đây là hỏng cả lời gọi.
USER_AGENT = "TerraTwin/0.6 (Vietnam land digital twin; contact via repo)"
TIMEOUT = float(os.environ.get("TERRATWIN_OVERPASS_TIMEOUT", "30"))  # quận nội thành ~20 s
# CẦU DAO: máy chủ vừa hết giờ / 429 / 504 thì bỏ qua nó một lúc. Thiếu cái này, trên
# Render mỗi lượt gọi OSM chờ trọn 2 × 60 giây rồi vẫn "chưa đủ dữ liệu" (10/2026) —
# giữ luồng, giữ cổng 1 slot, và kéo theo mọi mô-đun xếp hàng sau nó.
_COOLDOWN = 600.0
_down_until: dict[str, float] = {}
_TTL = 7 * 86400          # hạ tầng không đổi theo giờ
_STALE = 90 * 86400       # phao cứu sinh khi mọi gương đều không trả lời

# Diện tích sàn trung bình một công trình ở VN khi OSM không vẽ đường bao (chỉ
# đánh dấu điểm). Con số thô, chỉ dùng để ước lượng bậc độ lớn — luôn công bố.
_ASSUMED_BUILDING_M2 = 90.0

# Giá trị thẻ highway KHÔNG dành cho xe cơ giới.
_FOOT_ONLY = {"footway", "path", "steps", "pedestrian", "cycleway",
              "bridleway", "corridor", "track"}


def _fetch(q: str) -> dict | None:
    """Gọi Overpass (không cache). None = không máy chủ nào trả lời được."""
    d = None
    # CHỈ dùng cổng riêng của OSM, KHÔNG lấy thêm suất của jobs.upstream().
    #
    # Lý do phải nói rõ, vì đây là một lần treo thật: ban đầu hàm này giữ
    # một suất gọi-ra-ngoài toàn cục RỒI mới xếp hàng ở cổng OSM. Overpass
    # công cộng chậm 10–60 giây và chỉ chạy một truy vấn một lúc, nên vài
    # luồng OSM giữ hết suất toàn cục trong lúc chờ nhau — Open-Meteo không
    # xin được suất nào và cả bộ test đứng im. Cổng 1 slot ở đây đã chặt hơn
    # trần toàn cục rồi, nên chồng thêm chỉ có hại.
    # Thử lần lượt các máy chủ. 429/504 nghĩa là "đang bận, quay lại sau"
    # chứ không phải "không có dữ liệu" — bỏ cuộc ngay ở đó là biến một lần
    # nghẽn tạm thời thành câu "chưa đủ dữ liệu" gửi tới người dùng.
    with _GATE:
        data = urllib.parse.urlencode({"data": q}).encode()
        alive = [u for u in ENDPOINTS if _down_until.get(u, 0.0) <= time.time()]
        for url in alive:
            try:
                # Header HTTP mã hoá latin-1. Một chữ tiếng Việt có dấu
                # trong User-Agent là hỏng cả lời gọi — giữ THUẦN ASCII.
                req = urllib.request.Request(
                    url, data=data,
                    headers={"User-Agent": USER_AGENT,
                             "Content-Type":
                                 "application/x-www-form-urlencoded"})
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    d = json.loads(r.read().decode("utf-8"))
                _down_until.pop(url, None)
                break
            except urllib.error.HTTPError as e:
                if e.code == 400:
                    return None          # truy vấn sai — máy chủ khác cũng trả như vậy
                # 429/5xx/403: máy này bận hoặc chặn IP dùng chung — thử gương kế tiếp, đừng bỏ cuộc.
                _down_until[url] = time.time() + _COOLDOWN
            except Exception:            # hết giờ, mất kết nối
                _down_until[url] = time.time() + _COOLDOWN
    return d


def _r6(v):
    return round(v, 6) if isinstance(v, float) else v


def _slim_geom(g):
    return [{"lat": _r6(p.get("lat")), "lon": _r6(p.get("lon"))} for p in (g or []) if isinstance(p, dict)]


def slim(d: dict | None) -> dict | None:
    """v1.73.0 — bỏ mọi thứ không dùng khỏi phản hồi Overpass trước khi lưu đệm (id nút, danh sách nút, version, timestamp…), toạ độ
    làm tròn 6 chữ số (~0,1 m — dư cho đo khoảng cách / diện tích cấp mét). Đo Neon 2/1/2027: khối osm trung bình 332 KB, lớn nhất
    8,5 MB, bị kéo qua mạng mỗi lần đọc. Giữ type, tags, lat/lon, bounds, center, geometry, members (role + geometry)."""
    if not isinstance(d, dict):
        return d
    out = []
    for e in d.get("elements") or []:
        if not isinstance(e, dict):
            continue
        x = {"type": e.get("type")}
        if e.get("tags"):
            x["tags"] = e["tags"]
        for k in ("lat", "lon"):
            if k in e:
                x[k] = _r6(e[k])
        if isinstance(e.get("bounds"), dict):                 # site_visit dùng bounds (khung bao của đường / vùng)
            x["bounds"] = {k: _r6(v) for k, v in e["bounds"].items()}
        if isinstance(e.get("center"), dict):
            x["center"] = {"lat": _r6(e["center"].get("lat")), "lon": _r6(e["center"].get("lon"))}
        if e.get("geometry"):
            x["geometry"] = _slim_geom(e["geometry"])
        if e.get("members"):
            x["members"] = [{"type": m.get("type"), "role": m.get("role"), **({"geometry": _slim_geom(m["geometry"])} if m.get("geometry") else {})}
                            for m in e["members"] if isinstance(m, dict)]
        out.append(x)
    return {"elements": out}


def _query(q: str) -> dict | None:
    from app.services import cache_store, jobs

    key = cache_store.make_key("osm", q)
    hit = cache_store.get(key)
    if hit is not None:
        return hit

    # Kiểm A–Z 21/11/2026, P1-2: cả 3 gương Overpass không trả lời → mỏ cát "need_data" dù tuần trước đã đọc được. Giữ
    # thêm một bản 90 ngày làm phao: hạ tầng (đường, sông, mỏ) đổi theo tháng chứ không theo ngày.
    old_key = cache_store.make_key("osm-old", q)

    def _work():
        h = cache_store.get(key)
        if h is not None:
            return h
        d = slim(_fetch(q))
        if d is None:
            return cache_store.get(old_key)
        cache_store.put(key, d, _TTL)
        cache_store.put(old_key, d, _STALE)
        return d

    return jobs.single_flight(f"osm:{key}", _work)


def _bbox(lat: float, lon: float, radius_m: float) -> tuple[float, float, float, float]:
    dlat = radius_m / 111_320.0
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(lat))))
    return (lat - dlat, lon - dlon, lat + dlat, lon + dlon)


def _poly_area_m2(geom: list[dict]) -> float:
    """Diện tích đa giác từ toạ độ độ, xấp xỉ phẳng cục bộ (đủ cho quy mô km)."""
    if not geom or len(geom) < 3:
        return 0.0
    lat0 = sum(p["lat"] for p in geom) / len(geom)
    k = math.cos(math.radians(lat0))
    pts = [((p["lon"] * k) * 111_320.0, p["lat"] * 111_320.0) for p in geom]
    s = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def built_environment(lat: float, lon: float, radius_m: float = 1000.0) -> dict | None:
    """Mật độ xây dựng, đường sá và loại đất sử dụng quanh một điểm.

    Trả None khi Overpass không phản hồi — người gọi PHẢI phân biệt "không hỏi
    được" với "hỏi được và không có gì".
    """
    s, w, n, e = _bbox(lat, lon, radius_m)
    bb = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    q = f"""[out:json][timeout:35];
(
  way["building"]({bb});
  way["highway"]({bb});
  way["landuse"~"quarry|industrial|residential|commercial|forest|farmland"]({bb});
  way["waterway"]({bb});
  node["amenity"~"marketplace|hospital|school"]({bb});
);
out geom;"""
    d = _query(q)
    if d is None or "elements" not in d:
        return None

    area_m2 = math.pi * radius_m * radius_m
    buildings = 0
    roads_m = paths_m = 0.0
    building_m2 = 0.0
    landuse: dict[str, float] = {}
    waterways = 0
    amenities: dict[str, int] = {}

    for el in d["elements"]:
        tags = el.get("tags") or {}
        geom = el.get("geometry") or []
        if "building" in tags:
            buildings += 1
            a = _poly_area_m2(geom)
            building_m2 += a if a > 0 else _ASSUMED_BUILDING_M2
        elif "highway" in tags:
            length = 0.0
            for i in range(len(geom) - 1):
                p, qq = geom[i], geom[i + 1]
                dy = (qq["lat"] - p["lat"]) * 111_320.0
                dx = ((qq["lon"] - p["lon"]) * 111_320.0
                      * math.cos(math.radians(p["lat"])))
                length += math.hypot(dx, dy)
            # OSM gắn thẻ highway cho CẢ lối đi bộ, bậc thang, đường mòn. Gộp
            # tất cả vào "đường" cho ra mật độ 48 km/km² ở quận nội thành —
            # con số vô nghĩa. Tách xe cơ giới ra khỏi lối đi bộ.
            if tags["highway"] in _FOOT_ONLY:
                paths_m += length
            else:
                roads_m += length
        elif "landuse" in tags:
            landuse[tags["landuse"]] = landuse.get(tags["landuse"], 0.0) + \
                _poly_area_m2(geom)
        elif "waterway" in tags:
            waterways += 1
        elif tags.get("amenity"):
            amenities[tags["amenity"]] = amenities.get(tags["amenity"], 0) + 1

    built_frac = min(1.0, building_m2 / area_m2) if area_m2 else 0.0

    # Mức đầy đủ của dữ liệu. OSM thưa ở nông thôn VN, nên phải nói rõ độ tin
    # cậy thay vì để người đọc tưởng "0 nhà" nghĩa là đất trống.
    # NHÀ là tín hiệu chính, đường chỉ là phụ. Chấm theo "nhà HOẶC đường" cho ra
    # nghịch lý đã gặp: một điểm ven biển Cà Mau có 0 nhà nhưng 20 km đường vẫn
    # được xếp "đầy đủ" — trong khi 0 nhà chính là bằng chứng rõ nhất rằng chưa
    # ai vẽ nhà ở đó.
    if buildings == 0:
        completeness, comp_note = tr("thưa", "sparse"), tr(
            "OSM chưa vẽ công trình nào ở đây. Gần như chắc chắn là CHƯA AI VẼ "
            "chứ không phải thực địa trống — không được đọc con số này như bằng "
            "chứng vắng công trình.",
            "OSM has no buildings mapped here. This almost certainly means "
            "NO ONE HAS MAPPED IT YET, not that the ground is empty — don't "
            "read this number as evidence of no buildings.")
    elif buildings >= 200 and roads_m >= 10_000:
        completeness, comp_note = tr("tốt", "good"), tr(
            "OSM ở đây được vẽ khá đầy đủ.", "OSM coverage here is fairly complete.")
    elif buildings >= 20:
        completeness, comp_note = tr("vừa", "moderate"), tr(
            "OSM ở đây vẽ ở mức trung bình; số nhà thực tế có thể cao hơn.",
            "OSM coverage here is moderate; the real building count may be higher.")
    else:
        completeness, comp_note = tr("thưa", "sparse"), tr(
            "OSM ở đây rất thưa. Con số thấp có thể do CHƯA AI VẼ chứ không phải "
            "do thực địa trống — đừng đọc là bằng chứng vắng công trình.",
            "OSM coverage here is very sparse. A low count may mean NO ONE HAS "
            "MAPPED IT YET, not that the ground is empty — don't read it as "
            "evidence of no buildings.")

    return {
        "radius_m": radius_m,
        "area_ha": round(area_m2 / 10_000.0, 1),
        "buildings": buildings,
        "building_area_m2": round(building_m2),
        "built_fraction": round(built_frac, 4),
        "built_pct": round(built_frac * 100, 2),
        "road_km": round(roads_m / 1000.0, 2),
        "path_km": round(paths_m / 1000.0, 2),
        "road_density_km_per_km2": round(
            (roads_m / 1000.0) / max(0.01, area_m2 / 1_000_000.0), 2),
        "landuse_ha": {k: round(v / 10_000.0, 2) for k, v in sorted(
            landuse.items(), key=lambda kv: kv[1], reverse=True)},
        "waterways": waterways,
        "amenities": amenities,
        "completeness": completeness,
        "completeness_note": comp_note,
        "source": tr("OpenStreetMap qua Overpass API (dữ liệu mở, cộng đồng đóng góp)",
                     "OpenStreetMap via Overpass API (open data, community-contributed)"),
    }


def nearest(lat: float, lon: float, selector: str, radius_m: float = 25_000.0,
            limit: int = 5) -> list[dict] | None:
    """Các đối tượng gần nhất khớp một selector Overpass, kèm khoảng cách.

    `selector` ví dụ: '["highway"~"trunk|primary"]' hoặc '["landuse"="quarry"]'.
    """
    from app.services import datasources as ds

    s, w, n, e = _bbox(lat, lon, radius_m)
    bb = f"{s:.5f},{w:.5f},{n:.5f},{e:.5f}"
    q = f"""[out:json][timeout:35];
(
  node{selector}({bb});
  way{selector}({bb});
);
out center;"""
    d = _query(q)
    if d is None or "elements" not in d:
        return None

    out = []
    for el in d["elements"]:
        c = el.get("center") or ({"lat": el.get("lat"), "lon": el.get("lon")})
        if c.get("lat") is None or c.get("lon") is None:
            continue
        km = ds._haversine_km(lat, lon, c["lat"], c["lon"])
        tags = el.get("tags") or {}
        out.append({"lat": c["lat"], "lon": c["lon"], "km": round(km, 2),
                    # Kiểm 20/11/2026: "(không tên)" có sẵn ngoặc, nơi ghép câu lại bọc thêm → "((không tên))".
                    "name": tags.get("name") or tr("chưa có tên", "unnamed"),
                    "tags": {k: v for k, v in tags.items()
                             if k in ("highway", "landuse", "man_made",
                                      "industrial", "amenity", "name")}})
    out.sort(key=lambda r: r["km"])
    return out[:limit]
