"""BẰNG CHỨNG THIỆT HẠI THIÊN TAI (v1.50.0, 27/12/2026) — luồng 4: nông dân / chủ đất sau lũ, ngập.

Sau một đợt lũ, người dân phải chứng minh thiệt hại để xin hỗ trợ (UBND xã lập biên bản) hoặc đòi bảo hiểm chi trả — thường chỉ
có lời kể và vài tấm ảnh chụp sau khi nước rút. Hồ sơ này gom SỐ ĐO độc lập cho ĐÚNG đợt đó, ký Ed25519 để không sửa được:

  1. Radar Sentinel-1 (chỉ từ lịch sử nước ĐÃ ĐỌC của thửa — services/water_history): ngày bắt đầu / kết thúc đợt nước phủ, số
     cảnh chụp thấy nước, tỉ lệ khung đo bị nước phủ lúc nặng nhất (flag_pct), mức phủ; × diện tích thửa (nếu biết) → diện tích
     ước bị ngập.
  2. Mưa ERA5 (Open-Meteo archive, ô 0,1°): tổng lượng mưa và ngày mưa lớn nhất từ 7 ngày trước đợt tới hết đợt. ERA5 trễ ~5 ngày
     → đợt quá mới thì nói rõ chưa có.
  3. Cây trồng (Sentinel-2 NDVI đã lọc mây): trung vị 30 ngày TRƯỚC đợt so với 15–45 ngày SAU khi nước rút → % sụt. Chưa đủ ngày
     sau đợt / mây che thì nói rõ, không đoán.
  4. Báo chí (sổ lũ công khai, services/flood_reports.match_event): bài nêu đúng huyện / tỉnh trong cửa sổ của đợt.

Giới hạn ghi trong chính hồ sơ: radar mù dưới nhà cửa / tán cây dày; diện tích ngập là ước từ tỉ lệ khung đo ~100 m quanh điểm,
không phải đo đạc ranh; hồ sơ là TÀI LIỆU KÈM THEO cho đơn xin hỗ trợ / yêu cầu bồi thường — không thay biên bản của cơ quan có
thẩm quyền hay giám định của công ty bảo hiểm.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from app.services.reqlang import tr

RAIN_BEFORE_DAYS = 7
NDVI_BEFORE_DAYS = 30
NDVI_AFTER = (15, 45)        # ngày sau khi nước rút
ERA5_LAG_DAYS = 6


def _events(lat: float, lon: float) -> tuple[dict | None, list[dict]]:
    from app.services import cache_store, water_history as wh
    h = cache_store.get(wh.cache_key(lat, lon))
    if not h or not h.get("available"):
        return h, []
    try:
        h = wh._annotate(h, lat, lon)          # chú thích radar mù (nhà cửa / tán cây) chỉ có ở bản đã annotate — rà mã PR #145
    except Exception:  # noqa: BLE001
        pass
    return h, list(h.get("events") or [])


def _rain(lat: float, lon: float, start: date, end: date, today: date) -> dict:
    from app.services import realdata
    s = start - timedelta(days=RAIN_BEFORE_DAYS)
    e = min(end, today - timedelta(days=ERA5_LAG_DAYS))
    if e < s:
        return {"available": False, "text": tr("Đợt quá mới — dữ liệu mưa ERA5 chưa có (trễ khoảng 5 ngày).",
                                               "Event too recent — ERA5 rainfall not available yet (~5-day lag).")}
    url = ("https://archive-api.open-meteo.com/v1/archive"
           f"?latitude={realdata._snap_clim(lat)}&longitude={realdata._snap_clim(lon)}"
           f"&start_date={s.isoformat()}&end_date={e.isoformat()}&daily=precipitation_sum&timezone=Asia%2FBangkok")
    d = realdata._get(url, timeout=25.0)
    try:
        days = [(t, float(p)) for t, p in zip(d["daily"]["time"], d["daily"]["precipitation_sum"]) if p is not None]
    except (KeyError, TypeError, ValueError):
        days = []
    if not days:
        return {"available": False, "text": tr("Chưa lấy được mưa ERA5 cho đợt này.", "Couldn't get ERA5 rainfall for this event.")}
    tot = round(sum(p for _, p in days), 1)
    mx = max(days, key=lambda x: x[1])
    return {"available": True, "from": s.isoformat(), "to": e.isoformat(), "total_mm": tot, "max_day": mx[0], "max_mm": round(mx[1], 1),
            "text": tr(f"Mưa ERA5 từ {s:%d/%m} tới {e:%d/%m/%Y}: tổng {tot:g} mm, lớn nhất {mx[1]:.0f} mm ngày {mx[0][8:10]}/{mx[0][5:7]}.",
                       f"ERA5 rainfall {s.isoformat()} to {e.isoformat()}: total {tot:g} mm, peak {mx[1]:.0f} mm on {mx[0]}.")}


_VALID = os.path.join(os.path.dirname(__file__), "..", "..", "data", "eval", "damage_ndvi_result.json")


@lru_cache(maxsize=1)
def crop_validation() -> dict | None:
    """Kết quả cổng v1.58.0 (ops/damage_ndvi_gate.py, nhãn UNOSAT): mức sụt NDVI ở điểm ngập vs không ngập cùng vùng, cùng mùa.
    Gắn vào khối cây trồng để người nhận hồ sơ biết con số này phân biệt được ngập tới đâu. Chưa chấm / trượt → None."""
    try:
        with open(_VALID, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return None
    av = r.get("available") or {}
    n_all = sum((av.get(k) or {}).get("n", 0) for k in ("pos", "neg"))
    n_read = sum((av.get(k) or {}).get("read", 0) for k in ("pos", "neg"))
    return {"auc": r.get("auc"), "auc_ci95": r.get("auc_ci95"), "median_drop_flooded": (r.get("median_drop") or {}).get("pos"),
            "median_drop_dry": (r.get("median_drop") or {}).get("neg"), "n_flooded": (r.get("n_veg") or {}).get("pos"),
            "n_dry": (r.get("n_veg") or {}).get("neg"), "read_pct": round(100 * n_read / n_all) if n_all else None,
            "run_at": r.get("run_at"), "labels": "UNOSAT/UNITAR (10 đợt 2020–2025)", "passed": bool(r.get("passed"))}


def _ndvi(lat: float, lon: float, start: date, end: date, today: date) -> dict:
    from app.services import mpc
    a0, a1 = end + timedelta(days=NDVI_AFTER[0]), end + timedelta(days=NDVI_AFTER[1])
    if a0 > today:
        return {"available": False, "text": tr(f"Cần chờ tới {a0:%d/%m/%Y} (15 ngày sau khi nước rút) mới so được cây trồng trước–sau.",
                                               f"Wait until {a0.isoformat()} (15 days after the water receded) to compare crops before/after.")}

    def med(series):
        v = sorted(s["mean"] for s in (series or []) if s.get("mean") is not None and (s.get("coverage_pct") or 0) >= 50)
        return v[len(v) // 2] if v else None
    e_after = min(a1, today)
    if (e_after - a0).days < 3:              # rà mã PR #145: không để cửa sổ "sau" lùi về trước ngày +15
        return {"available": False, "text": tr(f"Cần chờ thêm vài ngày (sau {a0:%d/%m/%Y}) mới đủ ảnh sau khi nước rút.",
                                               f"Wait a few more days (after {a0.isoformat()}) for post-flood images.")}
    # rà mã PR #151: chuỗi None = MỌI lượt gọi ảnh hỏng (mạng / máy chủ) — KHÁC "mây che" (có ảnh nhưng không đủ điểm quang)
    try:
        sb = mpc.index_series(lat, lon, "NDVI", days=NDVI_BEFORE_DAYS, buffer_m=60, end=start - timedelta(days=1), max_scenes=6, max_probe=8)
        sa = mpc.index_series(lat, lon, "NDVI", days=(e_after - a0).days, buffer_m=60, end=e_after, max_scenes=6, max_probe=8)
    except Exception:  # noqa: BLE001
        sb = sa = None
    if sb is None or sa is None:
        return {"available": False, "reason": "error", "text": tr("Chưa đọc được ảnh Sentinel-2 (máy chủ ảnh không trả lời) — lập lại hồ sơ sau ít phút.",
                                                                  "Couldn't read Sentinel-2 imagery (image server didn't answer) — rebuild the report in a few minutes.")}
    before, after = med(sb), med(sa)
    if before is None or after is None:
        return {"available": False, "reason": "cloud", "text": tr("Mây che — chưa đủ ảnh Sentinel-2 trước hoặc sau đợt để so cây trồng.",
                                                                  "Cloud cover — not enough Sentinel-2 images before or after the event to compare crops.")}
    drop = round(100 * (before - after) / before) if before > 0.05 else None
    return {"available": True, "before": round(before, 3), "after": round(after, 3), "drop_pct": drop, "validation": crop_validation(),
            "text": (tr(f"Chỉ số cây xanh NDVI: {before:.2f} trước đợt → {after:.2f} sau khi nước rút", f"NDVI: {before:.2f} before → {after:.2f} after")
                     + (tr(f" (giảm {drop}%).", f" ({drop}% lower).") if drop is not None and drop > 0
                        else tr(" (NDVI trước đợt quá thấp — không tính %).", " (pre-event NDVI too low — no % computed).") if drop is None
                        else tr(" (không giảm).", " (no drop)."))
                     + tr(" Cây giảm có thể do ngập, cũng có thể do thu hoạch đúng lúc — ghi cả lịch vụ khi nộp.",
                          " A drop can be flooding or a timely harvest — state the crop calendar when submitting."))}


def build(lat: float, lon: float, start: str | None = None, area_ha: float | None = None, today: date | None = None) -> dict:
    """Hồ sơ (CHƯA ký) cho đợt bắt đầu `start` (mặc định: đợt gần nhất)."""
    from app.services import flood_reports
    today = today or date.today()
    h, ev = _events(lat, lon)
    if h is None:
        return {"available": False, "message": tr("Chưa đọc lịch sử nước radar cho thửa này — mở trang thửa, đọc lịch sử nước (1–2 phút) rồi lập hồ sơ.",
                                                  "The radar water history isn't read for this plot — open the plot page, read it (1–2 min), then build the report.")}
    if not ev:
        return {"available": False, "message": tr("Radar chưa ghi đợt nước phủ nào ở thửa này từ 2017 — không có đợt để lập hồ sơ.",
                                                  "The radar hasn't recorded any water event on this plot since 2017 — no event to report.")}
    e = next((x for x in ev if x["start"] == start), None) if start else ev[-1]
    if e is None:
        return {"available": False, "message": tr("Không có đợt nước nào bắt đầu đúng ngày đó.", "No water event starts on that date.")}
    s, en = date.fromisoformat(e["start"]), date.fromisoformat(e.get("end") or e["start"])
    pct = e.get("flag_pct")
    radar = {"start": e["start"], "end": e.get("end") or e["start"], "n_scenes": e.get("n_scenes", 1), "cover": e.get("peak_cover"),
             "flag_pct": pct, "peak_date": e.get("flag_date"),
             "text": tr(f"Radar Sentinel-1 thấy nước phủ từ {s:%d/%m/%Y} tới {en:%d/%m/%Y} ({e.get('n_scenes', 1)} cảnh chụp)"
                        + (f", lúc nặng nhất ÍT NHẤT {pct:.0f}% khung đo ~100 m quanh điểm bị nước phủ." if isinstance(pct, (int, float)) else "."),
                        f"Sentinel-1 radar saw water from {s.isoformat()} to {en.isoformat()} ({e.get('n_scenes', 1)} scenes)"
                        + (f", at its worst AT LEAST {pct:.0f}% of the ~100 m frame around the point was covered." if isinstance(pct, (int, float)) else "."))}
    if area_ha and isinstance(pct, (int, float)):
        radar["affected_ha"] = round(area_ha * pct / 100, 2)
        radar["text"] += tr(f" Với thửa {area_ha:g} ha → ước ít nhất ~{radar['affected_ha']:g} ha bị ngập (radar đo theo nấc 10 / 25 / 50%).",
                            f" For a {area_ha:g} ha plot → at least ~{radar['affected_ha']:g} ha flooded (radar measures in 10 / 25 / 50% steps).")
    blind = h.get("urban") or h.get("canopy")
    press = None
    try:
        loc = flood_reports.locate(lat, lon)
        m = flood_reports.match_event(e["start"], loc) if loc else None
        if m:
            press = {"level": m["level"], "n": m["n_reports"],
                     "reports": [{"title": r.get("summary") or r.get("publisher"), "source": r.get("publisher"), "date": r.get("published"),
                                  "url": r.get("url")} for r in m["reports"][:5]]}
    except Exception:  # noqa: BLE001
        press = None
    return {
        "available": True, "kind": "terratwin.damage_report", "version": 1,
        "location": {"lat": round(lat, 5), "lon": round(lon, 5)}, "area_ha": area_ha, "event": radar,
        "rain": _rain(lat, lon, s, en, today), "crop": _ndvi(lat, lon, s, en, today), "press": press,
        "blind_note": (blind or {}).get("note") if blind else None,
        "limits": tr("Diện tích ngập là ƯỚC từ tỉ lệ khung đo ~100 m quanh điểm, không phải đo đạc ranh. Radar mù dưới nhà cửa / tán cây "
                     "dày. Hồ sơ là TÀI LIỆU KÈM THEO cho đơn xin hỗ trợ / yêu cầu bồi thường — không thay biên bản của UBND xã hay giám "
                     "định của công ty bảo hiểm.",
                     "The flooded area is an ESTIMATE from the ~100 m frame around the point, not a boundary survey. Radar is blind under "
                     "buildings / dense canopy. This is a SUPPORTING document for an aid application / insurance claim — it does not "
                     "replace the commune's official record or the insurer's assessment."),
        "sources": ["Copernicus Sentinel-1 RTC (Microsoft Planetary Computer)", "ERA5 (Open-Meteo archive)",
                    "Copernicus Sentinel-2 L2A", "Sổ lũ công khai TerraTwin (báo chí)"],
        "issued_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }


def _norm(v):
    """Số thực nguyên (2.0) → số nguyên (2): JavaScript ghi 2.0 thành "2" khi tải JSON về — không chuẩn hoá thì hồ sơ KHÔNG
    sửa gì vẫn báo chữ ký sai (rà mã PR #145)."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_norm(x) for x in v]
    return v


def canonical(rep: dict) -> bytes:
    body = _norm({k: v for k, v in rep.items() if k not in ("signature", "key_id", "sha256")})
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(db, rep: dict) -> dict:
    from app.services import signing
    msg = canonical(rep)
    sig, kid = signing.sign(db, msg)
    return {**rep, "sha256": hashlib.sha256(msg).hexdigest(), "signature": sig, "key_id": kid}


def verify(db, rep: dict) -> bool:
    """Chữ ký đúng VÀ mã băm ghi trong hồ sơ khớp nội dung (rà mã PR #145: trước chỉ kiểm chữ ký). Sai dạng → không hợp lệ."""
    from app.services import signing
    if not isinstance(rep, dict) or not isinstance(rep.get("signature"), str) or not isinstance(rep.get("key_id"), str):
        return False
    try:
        msg = canonical(rep)
        if rep.get("sha256") is not None and rep.get("sha256") != hashlib.sha256(msg).hexdigest():
            return False
        return signing.verify(db, msg, rep["signature"], rep["key_id"])
    except Exception:  # noqa: BLE001
        return False
