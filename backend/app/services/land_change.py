"""CANH ĐẤT TỪ XA (v1.49.0, 26/12/2026) — luồng 3: đất ở quê / ở xa, chủ sợ bị lấn chiếm, xây trái phép, san lấp, chặt cây.

Hai lớp, cả hai là SỐ ĐO thật, không phải mô hình tự huấn luyện chưa qua cổng:

1. THEO NĂM — AlphaEarth Foundations (Google DeepMind, 64 chiều / 10 m / mỗi năm 2017–2025, services/aef.py):
   · mỗi năm đọc lưới vectơ quanh thửa (±WIN_M), chuẩn hoá từng điểm ảnh;
   · mức đổi khác của một điểm ảnh giữa năm t−1 và t = 1 − cos(v_{t−1}, v_t);
   · mức đổi khác của THỬA = trung vị trên ô thửa (±PLOT_PX điểm ảnh); so với PHÂN BỐ của mọi điểm ảnh xung quanh trong CÙNG
     năm → phân vị. Ngưỡng "đổi khác bất thường" là phân vị (≥ P90 của chính vùng quanh thửa), không phải một hằng số đặt tay —
     cả vùng cùng đổi (mùa vụ, khác biệt cảm biến giữa các năm) thì thửa không bị báo.
2. GẦN ĐÂY — Sentinel-2 L2A đã lọc mây (services/mpc.index_series): NDVI (cây xanh) và NDBI (bề mặt xây dựng) trung bình 60
   ngày gần nhất so với CÙNG KỲ năm trước (khử mùa vụ). Gọi tên loại thay đổi bằng luật công khai:
   NDBI tăng + NDVI giảm → "có thể xây dựng / san lấp"; NDVI giảm mạnh → "mất cây xanh (chặt cây, thu hoạch, đất trống)";
   NDVI tăng mạnh → "cây xanh tăng". Ngưỡng ΔNDVI/ΔNDBI ghi trong hằng số ở dưới.

ĐỘ CHÍNH XÁC ĐÃ ĐO (v1.56.0, 27/12/2026 — cổng đăng ký trước, ops/land_change_gate.py, nhãn độc lập Hansen GFC v1.12):
   lớp theo năm ở P90, tập test 32 vụ mất cây thật + 35 rừng ổn định: bắt 72 % (23/32), báo nhầm 4,6 % mỗi năm–thửa (ngưỡng 5 %,
   biên mỏng) → ĐẠT, được tự gửi cảnh báo. Lớp gần đây Sentinel-2 và loại "xây dựng / san lấp" CHƯA CÓ nhãn độc lập → chỉ hiện
   trên trang, KHÔNG tự gửi cảnh báo. Âm tính chỉ là rừng ổn định — chưa đo báo nhầm trên ruộng / khu dân cư.

v1.58.0 (28/12/2026, cổng thứ hai — ops/land_change_nonforest_gate.py, nhãn ESA WorldCover 2020+2021, chỉ năm 2021): KHU DÂN CƯ
   ổn định báo nhầm 0/35 → ĐẠT; RUỘNG ổn định báo nhầm 9/60 = 15 % → TRƯỢT (đổi cây trồng / luân canh). Vì vậy chỉ TỰ GỬI cảnh báo
   theo năm cho thửa có loại đất chính (WorldCover, ô 70 m) là cây / rừng hoặc khu dân cư; ruộng và loại chưa đo: hiện, không gửi.

v1.60.0 (28/12/2026, cổng độ nhạy — ops/land_change_built_gate.py, nhãn Impact Observatory theo năm): RUỘNG BỊ SAN LẤP / XÂY
   MỚI ở 8 vùng ven đô — P97 chỉ bắt 14/64 = 22 %, P90 24/64 → TRƯỢT (cần ≥ 60 %). Giao diện nói thẳng: đừng chỉ chờ cảnh báo.

Giới hạn nói thẳng: AlphaEarth là ẢNH NĂM (mới nhất 2025) — không thấy thay đổi tuần trước; Sentinel-2 bị mây che mùa mưa → có
lúc "chưa đủ ảnh". Thay đổi bất thường = nên ĐI XEM / hỏi người trông đất, không phải kết luận có người lấn chiếm.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from functools import lru_cache

import numpy as np

from app.services import cache_store
from app.services.reqlang import tr

WIN_M = 600.0           # nửa cạnh vùng so sánh quanh thửa
PLOT_PX = 3             # ô thửa: (2·3+1)² = 49 điểm ảnh ≈ 70 × 70 m
UNUSUAL_PCT = 90.0      # phân vị so với vùng quanh để gọi "đổi khác bất thường"
D_NDVI = 0.15           # |ΔNDVI| cùng kỳ năm trước được coi là thay đổi rõ
D_NDBI = 0.08
_TTL = 14 * 24 * 3600
PROBE = 8               # số cảnh Sentinel-2 dò mây tối đa mỗi chuỗi (rà mã PR #144: mặc định 24 × 4 chuỗi = 96 lượt)
_V = 5                  # v1.60.0: thêm accuracy.crop_sensitivity — đổi khoá để bản lưu thiếu trường mới không sống tiếp
_RESULT = os.path.join(os.path.dirname(__file__), "..", "..", "data", "eval", "land_change_result.json")
_RESULT_NF = os.path.join(os.path.dirname(__file__), "..", "..", "data", "eval", "land_change_nonforest_result.json")
_RESULT_CROP = os.path.join(os.path.dirname(__file__), "..", "..", "data", "eval", "land_change_crop_result.json")
_RESULT_BUILT = os.path.join(os.path.dirname(__file__), "..", "..", "data", "eval", "land_change_built_result.json")


@lru_cache(maxsize=1)
def crop_gate() -> dict:
    """v1.59.0 — ngưỡng RIÊNG cho ruộng (cổng ops/land_change_crop_gate.py): chọn trên 60 ô dev, kiểm trên 63 ô mới. Chưa đạt → {}."""
    try:
        with open(_RESULT_CROP, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return {}
    if not r.get("passed") or not r.get("T"):
        return {}
    t = r.get("test") or {}
    return {"T": float(r["T"]), "false_alarms": t.get("false_alarms"), "read": t.get("read"), "rate": t.get("rate"), "passed": True}


@lru_cache(maxsize=1)
def built_gate() -> dict:
    """v1.60.0 — ĐỘ NHẠY trên ruộng bị san lấp / xây mới (cổng ops/land_change_built_gate.py, nhãn Impact Observatory theo năm,
    64 ca ở 8 vùng ven đô). Trả số đo ở P97 (ngưỡng ruộng) và P90 — dù đạt hay trượt, để giao diện nói thật. Không có tệp → {}."""
    try:
        with open(_RESULT_BUILT, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return {}
    bt = r.get("by_threshold") or {}
    p97, p90 = bt.get("97") or {}, bt.get("90") or {}
    if not p97.get("n"):
        return {}
    return {"T": 97.0, "hits": p97.get("hits"), "n": p97.get("n"), "recall": p97.get("recall"), "passed": bool(r.get("passed")),
            "p90": {"hits": p90.get("hits"), "n": p90.get("n"), "recall": p90.get("recall")}, "run_at": r.get("run_at"),
            "labels": "Impact Observatory 10 m Annual LULC"}


@lru_cache(maxsize=1)
def class_gate() -> dict:
    """Báo nhầm đo được theo LOẠI ĐẤT (cổng v1.58.0): {"crop": {...}, "built": {...}}; không có tệp → {}."""
    try:
        with open(_RESULT_NF, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return {}
    if r.get("T") != UNUSUAL_PCT:
        return {}
    return {k: {kk: r[k].get(kk) for kk in ("n", "read", "false_alarms", "rate", "wilson95", "passed")} for k in ("crop", "built") if k in r}


def alert_groups() -> set[str]:
    """Nhóm loại đất (landuse.CLASSES) được TỰ GỬI cảnh báo theo năm: chỉ nhóm đã đo và đạt."""
    ok = set()
    if gate().get("passed"):
        ok.add("tree")                                   # cổng 1.56: rừng (Hansen GFC)
    for k, v in class_gate().items():
        if v.get("passed"):
            ok.add(k)
    return ok


PURE = 0.9              # nhóm đất chính phải chiếm ≥ 90 % ô thửa — đúng quần thể các cổng đã đo


def plot_group(lat: float, lon: float) -> str | None:
    """Nhóm loại đất CHÍNH của ô thửa 70 m theo ESA WorldCover (tree / crop / built / open / water). Không nhóm nào ≥ PURE → "mixed".
    Các cổng đo trên ô ≥ 90 % một loại (ruộng, khu dân cư: WorldCover; rừng: khối tán ≥ 50 % mọi điểm) — đất pha chưa đo nên không
    tự gửi (rà mã PR #151, #153). Không đọc được → None."""
    from app.services import landuse
    raw = landuse.fetch_raw(lat, lon, radius_m=35.0)
    if not raw:
        return None
    by: dict[str, float] = {}
    for code, n in (raw.get("hist") or {}).items():
        g = landuse.CLASSES.get(int(code), (None, None, None))[2]
        if g:
            by[g] = by.get(g, 0.0) + float(n)
    if not by:
        return None
    top = max(by, key=by.get)
    return top if by[top] / sum(by.values()) >= PURE else "mixed"


@lru_cache(maxsize=1)
def gate() -> dict:
    """Kết quả cổng đã chấm (data/eval/land_change_result.json) — không có tệp / chưa đạt = KHÔNG tự gửi cảnh báo theo năm."""
    try:
        with open(_RESULT, encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return {"passed": False}
    t = r.get("test_at_chosen") or {}
    return {"passed": bool(r.get("passed")) and t.get("T") == UNUSUAL_PCT, "T": t.get("T"), "recall": t.get("recall"), "hits": t.get("hits"),
            "n_pos": t.get("n_pos"), "false_alarm_per_year": t.get("false_alarm_per_year"), "false_alarms": t.get("false_alarms"),
            "neg_years": t.get("neg_years"), "run_at": r.get("run_at"), "labels": "Hansen/UMD Global Forest Change v1.12"}


def _unit(g: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """[64,H,W] int8 → (vectơ đơn vị [H,W,64], mặt nạ hợp lệ [H,W])."""
    from app.services import aef
    ok = ~(g == aef.NODATA).any(axis=0)
    v = aef.dequantize(g.astype(np.float32)).transpose(1, 2, 0)
    n = np.linalg.norm(v, axis=2, keepdims=True)
    return v / np.where(n == 0, 1, n), ok & (n[..., 0] > 0)


def yearly(lat: float, lon: float, years: tuple[int, ...] | None = None) -> dict | None:
    """`years` = chỉ tính các năm này (mỗi năm so với năm liền trước) — cổng chấm dùng để khỏi đọc đủ 9 năm; mặc định mọi năm."""
    from app.services import aef
    d = WIN_M / 111_320.0
    dl = d / max(0.2, np.cos(np.radians(lat)))
    prev = None
    rows = []
    need = None if years is None else {y for t in years for y in (t - 1, t)}
    for y in aef.YEARS:
        if need is not None and y not in need:
            prev = None
            continue
        try:
            g, _b = aef.grid(lat - d, lon - dl, lat + d, lon + dl, y)
        except Exception:  # noqa: BLE001
            return None
        v, ok = _unit(g)
        if prev is not None:
            pv, pok = prev
            h, w = min(v.shape[0], pv.shape[0]), min(v.shape[1], pv.shape[1])
            both = ok[:h, :w] & pok[:h, :w]
            chg = 1.0 - np.clip((v[:h, :w] * pv[:h, :w]).sum(axis=2), -1, 1)
            cy, cx = h // 2, w // 2
            box = (slice(cy - PLOT_PX, cy + PLOT_PX + 1), slice(cx - PLOT_PX, cx + PLOT_PX + 1))
            plot_ok = both[box]
            if plot_ok.sum() >= 10 and both.sum() >= 200:
                pc = float(np.median(chg[box][plot_ok]))
                mask = both.copy()
                mask[box] = False
                ref = chg[mask]
                pct = float((ref < pc).mean() * 100)
                if years is None or y in years:
                    rows.append({"year": y, "change": round(pc, 4), "pct": round(pct, 1), "area_median": round(float(np.median(ref)), 4),
                                 "unusual": pct >= UNUSUAL_PCT})
        prev = (v, ok)
    if not rows:
        return None
    top = max(rows, key=lambda r: r["pct"])
    return {"years": rows, "top": top, "n_unusual": sum(r["unusual"] for r in rows)}


def _mean(series: list[dict] | None) -> float | None:
    vals = [s["mean"] for s in (series or []) if s.get("mean") is not None and (s.get("coverage_pct") or 0) >= 50]
    return round(float(np.median(vals)), 3) if vals else None


def recent(lat: float, lon: float, today: date | None = None) -> dict | None:
    from app.services import mpc
    today = today or date.today()
    out: dict = {}

    def pair(idx: str) -> dict | None:
        try:
            now = mpc.index_series(lat, lon, idx, days=60, buffer_m=60, end=today, max_scenes=6, max_probe=PROBE)
            ago = mpc.index_series(lat, lon, idx, days=60, buffer_m=60, end=today - timedelta(days=365), max_scenes=6, max_probe=PROBE)
        except Exception:  # noqa: BLE001
            return None
        return {"now": _mean(now), "year_ago": _mean(ago)}
    nv = pair("NDVI")
    if nv is None:
        return None
    out["NDVI"] = nv
    # rà mã PR #144: NDBI chỉ khi cây xanh đã đổi (xây dựng / san lấp gần như luôn kéo NDVI xuống) — bớt một nửa lượt gọi ảnh
    if nv["now"] is not None and nv["year_ago"] is not None and abs(nv["now"] - nv["year_ago"]) >= D_NDBI:
        nb = pair("NDBI")
        if nb is None:
            return None
    else:
        nb = {"now": 0.0, "year_ago": 0.0}
    out["NDBI"] = nb
    if None in (nv["now"], nv["year_ago"], nb["now"], nb["year_ago"]):
        return {**out, "label": None, "text": tr("Chưa đủ ảnh Sentinel-2 không mây trong 60 ngày gần nhất / cùng kỳ năm trước để so.",
                                               "Not enough cloud-free Sentinel-2 images in the last 60 days / same period last year to compare.")}
    dv, db = nv["now"] - nv["year_ago"], nb["now"] - nb["year_ago"]
    if db >= D_NDBI and dv <= -D_NDBI:
        lab = "built"
        txt = tr("Bề mặt xây dựng TĂNG và cây xanh GIẢM so với cùng kỳ năm trước — có thể đang xây dựng / san lấp.",
                 "Built surface UP and vegetation DOWN versus the same period last year — possibly construction / land filling.")
    elif dv <= -D_NDVI:
        lab = "cleared"
        txt = tr("Cây xanh GIẢM rõ so với cùng kỳ năm trước — chặt cây, thu hoạch hoặc để đất trống.",
                 "Vegetation clearly DOWN versus the same period last year — tree cutting, harvest or bare land.")
    elif dv >= D_NDVI:
        lab = "greener"
        txt = tr("Cây xanh TĂNG rõ so với cùng kỳ năm trước.", "Vegetation clearly UP versus the same period last year.")
    else:
        lab = "stable"
        txt = tr("Không thấy thay đổi rõ so với cùng kỳ năm trước.", "No clear change versus the same period last year.")
    return {**out, "d_ndvi": round(dv, 3), "d_ndbi": round(db, 3), "label": lab, "text": txt}


def cache_key(lat: float, lon: float, today: date | None = None) -> str:
    from app.services import reqlang
    return cache_store.make_key("land_change", _V, round(lat, 4), round(lon, 4), (today or date.today()).isoformat()[:7], reqlang.cur_lang())


def assess(lat: float, lon: float, today: date | None = None) -> dict:
    key = cache_key(lat, lon, today)
    hit = cache_store.get(key)
    if hit is not None:
        return hit
    y = None
    try:
        y = yearly(lat, lon)
    except Exception:  # noqa: BLE001
        y = None
    r = recent(lat, lon, today)
    # rà mã PR #144: BÁO khi có điều MỚI — thay đổi 60 ngày gần nhất (xây dựng / mất cây) hoặc năm ảnh MỚI NHẤT bất thường. Đổi
    # khác ở năm cũ chỉ là lịch sử (hiện trên trang, không báo lại mỗi tháng). Tiêu đề nói ĐÚNG lý do báo; `reason` để chống lặp.
    recent_hit = bool(r and r.get("label") in ("built", "cleared"))
    latest = y["years"][-1] if y and y["years"] else None
    g = gate()
    # v1.56.0: TỰ GỬI cảnh báo chỉ theo lớp ĐÃ ĐẠT cổng (theo năm). Lớp gần đây Sentinel-2 chưa có nhãn độc lập → hiện, không gửi.
    alert = bool(g["passed"] and latest and latest["unusual"])
    # v1.58.0: và chỉ ở loại đất đã đo đạt (ruộng báo nhầm 15 % → không tự gửi; loại chưa đo / không đọc được → không gửi)
    # Luôn tra loại đất khi có số theo năm (để trang hiện báo nhầm ĐO RIÊNG cho loại đất của thửa — rà mã PR #151)
    grp = None
    lookup_failed = False
    if y:
        try:
            grp = plot_group(lat, lon)
        except Exception:  # noqa: BLE001
            grp = None
        lookup_failed = grp is None
    cg = crop_gate()
    if alert and grp == "crop" and cg:
        # v1.59.0: ruộng đã có ngưỡng RIÊNG đạt cổng (luân canh làm P90 báo nhầm 15 %) → chỉ báo khi vượt ngưỡng đó
        blocked = latest["pct"] < cg["T"]
    else:
        blocked = bool(alert and grp not in alert_groups())
    if blocked:
        alert = False
    reason = None
    if alert:
        reason = f"year-{latest['year']}"
        head = tr(f"Năm {latest['year']}: thửa đổi khác nhiều hơn {round(latest['pct'])}% đất trong vòng {WIN_M / 1000:g} km — nên đi xem / hỏi người trông đất.",
                  f"In {latest['year']}: the plot changed more than {round(latest['pct'])}% of land within {WIN_M / 1000:g} km — worth a visit / asking the caretaker.")
    elif recent_hit:
        td = today or date.today()
        reason = f"recent-{r['label']}-{td.isoformat()[:7]}"
        head = tr(f"Tháng {td.month}/{td.year}: ", f"{td.isoformat()[:7]}: ") + r["text"]     # tháng trong tiêu đề → chống báo lặp
    elif latest and latest["unusual"]:
        reason = f"year-{latest['year']}"
        head = tr(f"Năm {latest['year']}: thửa đổi khác nhiều hơn {round(latest['pct'])}% đất trong vòng {WIN_M / 1000:g} km — nên đi xem / hỏi người trông đất.",
                  f"In {latest['year']}: the plot changed more than {round(latest['pct'])}% of land within {WIN_M / 1000:g} km — worth a visit / asking the caretaker.")
    elif y and y["n_unusual"]:
        t = y["top"]
        head = tr(f"Năm {t['year']}: thửa từng đổi khác nhiều hơn {round(t['pct'])}% đất trong vòng {WIN_M / 1000:g} km (lịch sử, không phải mới đây).",
                  f"In {t['year']}: the plot changed more than {round(t['pct'])}% of land within {WIN_M / 1000:g} km (history, not recent).")
    elif y:
        head = tr("Từ 2017 tới 2025 thửa không đổi khác bất thường so với đất xung quanh.",
                  "From 2017 to 2025 the plot did not change unusually compared with surrounding land.")
    else:
        head = tr("Chưa đọc được ảnh năm AlphaEarth cho điểm này.", "Couldn't read the AlphaEarth yearly imagery for this point.")
    measured = bool(y) or bool(r and r.get("label"))           # có số đo thật (để lượt quét biết có nên chờ 30 ngày không)
    # Tra loại đất hỏng đúng lúc năm mới nhất bất thường: KHÔNG coi là đã đo (lượt quét thử lại sớm, không chờ 30 ngày) và không lưu
    # bộ đệm — một lần Planetary Computer chập chờn không được tắt cảnh báo thật cả tháng (rà mã PR #151)
    retry_class = bool(lookup_failed and latest and latest["unusual"] and g["passed"])
    if retry_class:
        measured = False
    out = {"yearly": y, "recent": r, "alert": alert, "reason": reason, "measured": measured, "headline": head,
           "accuracy": {"yearly": g, "recent": None, "by_class": class_gate(), "plot_class": grp, "crop_threshold": cg or None,
                        "crop_sensitivity": built_gate() or None},
           "alert_blocked": (grp or "unknown") if blocked else None,
           "method": tr(f"AlphaEarth 2017–2025: 1 − cos giữa vectơ hai năm liền, so phân vị với đất trong {WIN_M / 1000:g} km "
                        f"(bất thường ≥ P{UNUSUAL_PCT:g}). Sentinel-2: NDVI/NDBI 60 ngày gần nhất so cùng kỳ năm trước.",
                        f"AlphaEarth 2017–2025: 1 − cosine between consecutive years, percentile against land within {WIN_M / 1000:g} km "
                        f"(unusual ≥ P{UNUSUAL_PCT:g}). Sentinel-2: NDVI/NDBI last 60 days vs the same period last year."),
           "note": tr("Đổi khác bất thường = nên đi xem / hỏi người trông đất, KHÔNG phải kết luận có người lấn chiếm.",
                      "Unusual change = go and look / ask the caretaker, NOT a finding that someone encroached."),
           "attribution": "The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind."}
    if (y or r) and not retry_class:
        cache_store.put(key, out, ttl_seconds=_TTL)
    return out
