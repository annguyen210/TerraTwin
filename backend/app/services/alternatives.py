"""KHU VỰC THAY THẾ CÙNG TẦM GIÁ, ÍT THẤY NƯỚC HƠN (v1.32.0, 20/12/2026 — đợt G7 của file full upgrade: Content-Based Filtering).

Người mua vừa thấy tin mình định mua có dấu hiệu rủi ro (radar bác câu "không ngập", giá rẻ bất thường). Câu hỏi tiếp theo là
"vậy nên tìm ở đâu?". Gợi ý dựa trên NỘI DUNG của từng huyện (không dựa vào hành vi người dùng khác — TerraTwin không theo dõi
ai): mỗi huyện là một vectơ đặc trưng — giá rao trung vị lô ≤ 1.000 m² (thang log), tỉ lệ điểm radar đã thấy nước, khoảng cách
tới thửa — và xếp các huyện lân cận theo độ GIỐNG về giá với chỗ đang xem nhưng ÍT nước hơn.

Dữ liệu: backend/data/district_profile.json (ops/price_map.py) = bảng giá v1.29 (153 291 tin thật 6–9/2025) + 1 098 điểm đã
đo nước bằng radar Sentinel-1 2017→2025. Thận trọng (in ra cho người dùng): điểm radar THƯA (thường 1–5 điểm/huyện) — huyện
"0 điểm thấy nước" chỉ có nghĩa các điểm đã đo ở đó không thấy nước, KHÔNG phải cả huyện không bao giờ ngập; luôn mở hồ sơ thửa
cụ thể trước khi quyết định.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache

from app.services.reqlang import cur_lang, tr

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "district_profile.json")
RADIUS_KM = 45.0
PRICE_BAND = 0.35          # cùng tầm giá: trung vị trong ±35% (thang tuyệt đối)
TOP = 3


@lru_cache(maxsize=1)
def profiles() -> dict:
    try:
        with open(DATA, encoding="utf-8") as f:
            return json.load(f).get("districts") or {}
    except (OSError, ValueError):
        return {}


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    p1, l1, p2, l2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def _wet(p: dict) -> float | None:
    return p["rw"] / p["rp"] if p.get("rp") else None


def suggest(lat: float, lon: float, ppm2: float | None = None, plot_wet: bool | None = None) -> dict:
    """Tối đa 3 huyện lân cận cùng tầm giá với khu vực đang xem (trung vị huyện; chưa có thì giá/m² của tin) mà tỉ lệ điểm radar
    thấy nước THẤP HƠN. `plot_wet`: chính thửa đang xem đã thấy nước (radar của thửa) — khi đó so với 100% (gợi ý nơi các điểm đo
    ít/không thấy nước), vì bằng chứng của thửa mạnh hơn vài điểm đo thưa của cả huyện."""
    from app.services import flood_reports
    prof = profiles()
    loc = flood_reports.locate(lat, lon)
    here = prof.get(f"{loc['province_key']}|{loc['district_key']}") if loc else None
    ref_price = ((here or {}).get("m") or 0) * 1e6 or (ppm2 or 0)
    if not prof or not ref_price:
        return {"available": False, "items": [], "here": None}
    here_wet = 1.0 if plot_wet else (_wet(here) if here else None)
    cands = []
    for k, p in prof.items():
        if here and k == f"{loc['province_key']}|{loc['district_key']}":
            continue
        if not p.get("m") or not p.get("rp"):
            continue
        km = _km((lat, lon), (p["cy"], p["cx"]))
        if km > RADIUS_KM:
            continue
        price = p["m"] * 1e6
        if abs(price - ref_price) / ref_price > PRICE_BAND:
            continue
        wet = _wet(p)
        if here_wet is not None and wet >= here_wet:
            continue
        if here_wet is None and wet > 0:
            continue
        # khoảng cách đặc trưng (nội dung): giá (log), nước, đường đi — nhỏ hơn = giống chỗ đang xem hơn mà an toàn hơn
        d = abs(math.log(price / ref_price)) / math.log(1 + PRICE_BAND) + 1.5 * wet + km / RADIUS_KM
        cands.append((d, k, p, km))
    cands.sort(key=lambda x: x[0])
    en = cur_lang() == "en"
    items = []
    for _d, k, p, km in cands[:TOP]:
        m = f"{p['m']:.1f}".rstrip("0").rstrip(".")
        items.append({"key": k, "district": p["d"], "province": p["p"], "km": round(km, 1), "median_m": p["m"], "n": p.get("n"),
                      "radar_points": p["rp"], "radar_wet": p["rw"], "lat": p["cy"], "lon": p["cx"],
                      "text": tr(f"{p['d']}, {p['p']} — cách ~{km:.0f} km, giá rao trung vị {m.replace('.', ',')} triệu/m², "
                                 f"radar {p['rw']}/{p['rp']} điểm đã đo thấy nước",
                                 f"{p['d']}, {p['p']} — ~{km:.0f} km away, median asking price {m} million VND/m², "
                                 f"radar saw water at {p['rw']}/{p['rp']} measured points")})
    here_txt = None
    if plot_wet:
        here_txt = tr("Chính thửa đang xem: radar đã thấy nước phủ.", "The plot itself: radar has seen water on it.")
    elif here and here.get("rp"):
        here_txt = tr(f"Chỗ đang xem ({here['d']}): radar {here['rw']}/{here['rp']} điểm đã đo thấy nước.",
                      f"Where you're looking ({here['d']}): radar saw water at {here['rw']}/{here['rp']} measured points.")
    _ = en
    return {"available": bool(items), "items": items, "here": here_txt,
            "method": tr("Gợi ý theo nội dung từng huyện (giá rao trung vị, tỉ lệ điểm radar thấy nước, khoảng cách) — không dựa "
                         "vào hành vi người dùng khác.",
                         "Content-based: each district's median asking price, share of radar points that saw water, and distance "
                         "— not other users' behaviour."),
            "note": tr("Điểm radar thưa (thường 1–5 điểm mỗi huyện): “0 điểm thấy nước” chỉ nói các điểm đã đo ở đó không thấy nước, "
                       "không phải cả huyện không bao giờ ngập. Mở hồ sơ một thửa cụ thể trước khi quyết định. Giá rao 6–9/2025.",
                       "Radar points are sparse (usually 1–5 per district): “0 points saw water” only means the measured points "
                       "there did not, not that the whole district never floods. Open a specific plot record before deciding. "
                       "Asking prices from Jun–Sep 2025.")}
