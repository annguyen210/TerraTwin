"""LỊCH SỬ NƯỚC NHÌN XUYÊN MÂY — Sentinel-1 (radar băng C) cho TỪNG THỬA, 2017 → nay (GĐ2 kế hoạch tổng).

ĐO THẬT, KHÔNG PHẢI DỰ BÁO. Mặt nước phẳng phản xạ radar ra xa vệ tinh → tán xạ ngược VV rất thấp
(≈ −20…−25 dB; đất, cây ≈ −5…−12 dB). Radar nhìn xuyên mây, kể cả giữa cơn bão khi ảnh quang học mù.
Đo 9/10/2026 trên đồng lúa Quảng Điền (Huế): trung vị VV từ ≈ −8 dB tụt còn −16,7 dB (10/10/2020) và
−18,3 dB (13/10/2020) — đúng tuần lũ lịch sử tháng 10/2020.

PHƯƠNG PHÁP (ngưỡng, có chủ đích đơn giản để kiểm được; GĐ5 cắm mô hình học sâu vào thay ĐÚNG hàm
`flag()` mà không đổi giao diện):
  · Chỉ MỘT quỹ đạo (cùng hướng bay + cùng quỹ đạo tương đối — cùng góc nhìn), cảnh RTC đã hiệu chỉnh địa hình.
  · Mỗi cảnh: phân vị 10/25/50/75 của VV (dB) trong khung thửa.
  · Nền của CHÍNH thửa = trung vị theo thời gian của từng phân vị → không nhầm ruộng lúa ngập theo vụ hay
    mặt nước thường trực là "đợt lũ".
  · Một cảnh có nước khi phân vị q < −18 dB VÀ thấp hơn nền cùng phân vị ≥ 3 dB.
    Mức phủ: q50 → "≥ 50% thửa", q25 → "25–50%", q10 → "10–25%".
  · Các cảnh có nước cách nhau ≤ 24 ngày ghép thành một ĐỢT.

GIỚI HẠN — NÓI RA: đô thị (phản xạ kép làm nước trông sáng), rừng rậm (tán che mặt nước), sườn dốc (bóng
radar), mặt cát/đường nhựa rất phẳng có thể tối như nước; chu kỳ chụp 6–12 ngày (2022–2025 chỉ còn
Sentinel-1A: 12 ngày) có thể lọt đợt ngập ngắn hơn chu kỳ.

CHÒM VỆ TINH 2026 (kiểm 8/12/2026 trên Planetary Computer, Tuệ Tĩnh — Hải Phòng): Sentinel-1A dừng 29/6/2026, Sentinel-1C/1D
thay (6 ngày một lần chụp từ 7/2026). Cùng bộ sưu tập RTC: 3–6/2026 27 cảnh đều sentinel-1a, 7–12/2026 29 cảnh đều
sentinel-1d → chuỗi của thửa KHÔNG đứt; `pick_track` lọc theo quỹ đạo tương đối nên không phụ thuộc tên vệ tinh.
"""
from __future__ import annotations

import os
import statistics
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

from app.services import cache_store, mpc
from app.services.reqlang import tr

COLLECTION = "sentinel-1-rtc"
START_YEAR = 2017
WATER_DB = -18.0
DROP_DB = 3.0
MERGE_GAP_DAYS = 24
RADIUS_M = 100.0
PCTS = (10, 25, 50, 75)
_SCENE_TTL = 400 * 24 * 3600          # cảnh cũ không đổi
_RESULT_TTL = 6 * 24 * 3600           # có cảnh mới mỗi 6–12 ngày
_PARTIAL_TTL = 6 * 3600                # còn cảnh lỗi mạng → đọc lại sớm (cảnh đã đọc nằm trong cache, chỉ đọc phần thiếu)
# Số lượt đọc song song tới Planetary Computer. Thời gian chủ yếu là CHỜ mạng (~1,3 s/cảnh), không phải CPU.
# Đo 18/10/2026 — production 4 luồng ~181 s · 8 luồng 459 cảnh / 71,6 s · 12 luồng 77,7 s. 8 và 12 như nhau vì MỌI lượt
# gọi ra ngoài lúc đó chung trần 6 (jobs._UPSTREAM_LIMIT) — không phải CPU như kết luận ban đầu. Nay Planetary Computer có
# trần riêng (jobs._PC_LIMIT = 16) + kết nối giữ mở (mpc._pc_request) → 12 luồng. Cảnh lỗi vẫn được thử lại, ghi số thiếu.
# 28/12/2026: mỗi lượt thống kê radar trên Planetary Computer đo được ~6–7 s (trước đây nhanh hơn nhiều) → thửa mới 341 cảnh mất ~344 s
# với 12 luồng. Nâng lên 14 — chừa 2 lượt trong trần chung 16 (jobs._PC_LIMIT) cho tìm STAC, WorldCover, ảnh 10 m (rà mã PR #153).
# 29/12/2026 (v1.61.1): 2 lượt là quá ít — EUDR cần ~16 lượt ngắn và trượt E2E #397 trên main khi radar thửa mẫu đang đọc. Nay radar đi
# làn hàng loạt (jobs._PC_BULK_LIMIT = 10) và số luồng = đúng làn đó: thửa mới ~4 phút thay vì ~3, đổi lại việc ngắn luôn còn lượt.
S1_WORKERS = max(1, int(os.environ.get("TERRATWIN_S1_WORKERS", "10")))
RETRY_ROUNDS = 2
JOB_KIND = "water_history"


def _db(v):
    import math
    return round(10 * math.log10(v), 2) if v and v > 0 else None


def _items(box: list[float], until: date) -> list[dict]:
    out = []
    for y in range(START_YEAR, until.year + 1):
        r = mpc._call(mpc.STAC, {"collections": [COLLECTION], "bbox": box,
                                 "datetime": f"{y}-01-01/{min(date(y, 12, 31), until).isoformat()}", "limit": 250})
        out += (r or {}).get("features") or []
    return out


def pick_track(items: list[dict]) -> tuple[str | None, int | None, list[dict]]:
    """Quỹ đạo có nhiều cảnh nhất (cùng hướng bay + cùng quỹ đạo tương đối)."""
    from collections import Counter
    c = Counter((f["properties"].get("sat:orbit_state"), f["properties"].get("sat:relative_orbit")) for f in items)
    if not c:
        return None, None, []
    (orbit, rel), _ = c.most_common(1)[0]
    sel = [f for f in items if (f["properties"].get("sat:orbit_state"), f["properties"].get("sat:relative_orbit")) == (orbit, rel)]
    seen, uniq = set(), []
    for f in sorted(sel, key=lambda f: f["properties"]["datetime"]):
        d = f["properties"]["datetime"][:10]
        if d not in seen:                       # một cảnh mỗi ngày (hai mảnh liền nhau cùng ngày)
            seen.add(d)
            uniq.append(f)
    return orbit, rel, uniq


def _scene_status(item_id: str, box: list[float]) -> tuple[str, dict | None]:
    """("ok", số đo) · ("empty", None) = cảnh không có điểm ảnh hợp lệ trong khung (đã cache) · ("error", None) = lỗi
    mạng / máy chủ — KHÔNG cache, phải thử lại. Trước 18/10/2026 hai trường hợp sau lẫn nhau: cảnh lỗi mạng bị bỏ im lặng."""
    key = cache_store.make_key("s1vv", item_id, [round(v, 5) for v in box])
    hit = cache_store.get(key)
    if hit is not None:
        return ("ok", hit) if hit else ("empty", None)
    q = urllib.parse.urlencode([("collection", COLLECTION), ("item", item_id), ("assets", "vv")] + [("p", p) for p in PCTS])
    from app.services import jobs
    with jobs.upstream("pc-bulk") as ok:        # làn hàng loạt (jobs._PC_BULK_LIMIT) — chừa lượt cho EUDR, canh đất, ảnh 10 m
        r = mpc._call(f"{mpc.DATA}?{q}", mpc._poly(box)) if ok else None
    try:
        st = list(r["properties"]["statistics"].values())[0]
        out = {f"p{p}": _db(st.get(f"percentile_{p}")) for p in PCTS}
        out["mean"] = _db(st.get("mean"))
        if any(v is None for v in out.values()):
            out = {}
    except (KeyError, IndexError, TypeError):
        return ("error", None)                  # lỗi mạng: không cache, lần sau thử lại
    cache_store.put(key, out, ttl_seconds=_SCENE_TTL)
    return ("ok", out) if out else ("empty", None)


def _scene(item_id: str, box: list[float]) -> dict | None:
    return _scene_status(item_id, box)[1]


def baseline(rows: list[dict]) -> dict:
    return {f"p{p}": round(statistics.median(r[f"p{p}"] for r in rows), 2) for p in PCTS}


def cache_key(lat: float, lon: float, radius_m: float = RADIUS_M) -> str:
    """Khoá cache kết quả lịch sử nước của thửa — MỘT chỗ duy nhất cho mọi nơi đọc (hồ sơ, tin đăng, sổ tay,
    so sánh). v2 (12/10/2026): mỗi đợt có thêm phân vị quyết định — kết quả cũ thiếu trường đó nên bỏ."""
    return cache_store.make_key("water", round(lat, 4), round(lon, 4), int(radius_m), "v2")


def flag_detail(row: dict, base: dict) -> tuple[str, int, float] | None:
    """(mức phủ, phân vị đã quyết định, giá trị dB của phân vị đó) — hoặc None nếu cảnh không có nước."""
    for p, label in ((50, "≥50%"), (25, "25–50%"), (10, "10–25%")):
        v = row[f"p{p}"]
        if v < WATER_DB and v <= base[f"p{p}"] - DROP_DB:
            return label, p, v
    return None


def flag(row: dict, base: dict) -> str | None:
    """Mức phủ nước của một cảnh, hoặc None. GĐ5 thay hàm này bằng mô hình học sâu khi vượt cổng."""
    d = flag_detail(row, base)
    return d[0] if d else None


def events(rows: list[dict], base: dict) -> list[dict]:
    order = {"10–25%": 1, "25–50%": 2, "≥50%": 3}
    out: list[dict] = []
    # Mỗi đợt ghi ĐÚNG đại lượng đã quyết định (báo cáo kiểm toàn bộ 12/10/2026, mục 6): trước đây chỉ in trung vị
    # (vd −14,48 dB) trong khi quy tắc bắt nước ở phân vị 10/25 < −18 dB — người đọc thấy "−14 mà gọi là nước?".
    # flag_pct = phân vị của mức phủ cao nhất trong đợt; min_flag_db = giá trị thấp nhất của phân vị đó trong đợt.
    for r in rows:
        det = flag_detail(r, base)
        if not det:
            continue
        f, pct, v = det
        d = date.fromisoformat(r["date"])
        if out and (d - date.fromisoformat(out[-1]["end"])).days <= MERGE_GAP_DAYS:
            e = out[-1]
            e["end"] = r["date"]
            e["n_scenes"] += 1
            e["dates"].append(r["date"])
            if order[f] > order[e["peak_cover"]]:
                e.update(peak_cover=f, flag_pct=pct, min_flag_db=v, flag_date=r["date"])
            elif f == e["peak_cover"] and v < e["min_flag_db"]:
                e.update(min_flag_db=v, flag_date=r["date"])
            e["min_p50_db"] = min(e["min_p50_db"], r["p50"])
        else:
            out.append({"start": r["date"], "end": r["date"], "n_scenes": 1, "dates": [r["date"]],
                        "peak_cover": f, "flag_pct": pct, "min_flag_db": v, "flag_date": r["date"],
                        "min_p50_db": r["p50"]})
    return out


def water_surface(base: dict | None) -> dict | None:
    """Khung đo có MẶT NƯỚC THƯỜNG XUYÊN không (theo nền của chính thửa)?

    Nền một phân vị dưới ngưỡng nước nghĩa là phần khung đó là nước ở HẦU HẾT các lần chụp — nước quanh năm thì
    không bao giờ "thấp hơn nền ≥ 3 dB", nên "0 đợt nước" ở phần đó KHÔNG có nghĩa là không ngập (16/10/2026,
    giữa sông Thu Bồn: nền p10 −19,1 dB, 0 đợt). Trả mức ≥ 10% / ≥ 25% / ≥ 50% khung, hoặc None."""
    if not base:
        return None
    for p, share in ((50, "≥50%"), (25, "≥25%"), (10, "≥10%")):
        v = base.get(f"p{p}")
        if v is not None and v < WATER_DB:
            return {"share": share, "pct": p, "baseline_db": v,
                    "note": tr(f"{share} khung đo 200 m là MẶT NƯỚC THƯỜNG XUYÊN (nền p{p} = {v:g} dB < {WATER_DB:g} dB). "
                               "Phần đó nước có sẵn quanh năm nên không đếm được \"đợt nước\" — \"0 đợt\" không có nghĩa là không ngập. "
                               "Kiểm lại ô ngắm có nằm đúng thửa đất không.",
                               f"{share} of the 200 m frame is PERMANENT WATER (baseline p{p} = {v:g} dB < {WATER_DB:g} dB). "
                               "That part holds water all year, so no \"water events\" can be counted there — \"0 events\" does not mean no flooding. "
                               "Check that the crosshair is on the actual plot.")}
    return None


URBAN_BUILT_PCT = 40.0      # WorldCover "Bề mặt xây dựng" (mã 50) trong khung đo → khu đô thị


CANOPY_PCT = 60.0          # WorldCover Tán cây (10) + Rừng ngập mặn (95) trong khung đo → tán dày che mặt nước
CROP_PCT = 50.0            # WorldCover Đất trồng trọt (40) → nhắc: nước tưới theo vụ cũng hiện thành "đợt nước"


def _frame_pct(lat: float, lon: float) -> dict[int, float] | None:
    """Tỉ lệ % từng mã WorldCover trong ĐÚNG khung đo radar (bán kính RADIUS_M), hoặc None nếu không đọc được."""
    from app.services import landuse
    try:
        raw = landuse.fetch_raw(lat, lon, RADIUS_M)
    except Exception:  # noqa: BLE001
        return None
    return _pct_from_raw(raw)


def _pct_from_raw(raw: dict | None) -> dict[int, float] | None:
    if not raw or not raw.get("hist"):
        return None
    hist = {int(k): float(v) for k, v in raw["hist"].items()}
    tot = sum(hist.values()) or 1.0
    return {k: 100.0 * v / tot for k, v in hist.items()}


def blind_cached(lat: float, lon: float) -> dict | None:
    """Radar có "mù" ở khung đo không (nhà cửa / tán cây dày) — CHỈ đọc WorldCover đã lưu, không gọi mạng (cho tóm tắt
    nhiều thửa). Kiểm Chrome 15/12/2026: danh mục ghi "Lịch sử ngập radar: 0 đợt" cho Bảo Lộc (84,7% nhà cửa) và Mỹ Xuyên
    (98,7%) trong khi trang thửa nói đúng "vệ tinh KHÔNG kết luận được" — "0 đợt" ở đó dễ đọc thành "không ngập"."""
    from app.services import landuse
    try:
        f = _pct_from_raw(landuse.cached_raw(lat, lon, RADIUS_M))
    except Exception:  # noqa: BLE001
        return None
    if not f:
        return None
    built, tree = round(f.get(50, 0.0), 1), round(f.get(10, 0.0) + f.get(95, 0.0), 1)
    if built >= URBAN_BUILT_PCT:
        return {"kind": "urban", "pct": built}
    if tree >= CANOPY_PCT:
        return {"kind": "canopy", "pct": tree}
    return None


POND_PCT = 20.0            # WorldCover Mặt nước thường xuyên (80) + Đầm lầy (90) trong khung đo → có ao/đầm/lồng bè


def pond(lat: float, lon: float) -> dict | None:
    """Tỉ lệ MẶT NƯỚC (ao, đầm, kênh nuôi) trong khung đo 100 m — để mô-đun ao nuôi chỉ chạy ở thửa CÓ ao/lồng bè (kiểm A–Z
    21/11/2026, P1-7: "Hội An — ven sông Thu Bồn" là thửa ĐẤT mà nhận "sóng cao 2.3 m — gia cố lồng bè"). None nếu không đọc
    được WorldCover (không suy diễn)."""
    f = _frame_pct(lat, lon)
    if not f:
        return None
    return {"water_pct": round(f.get(80, 0.0) + f.get(90, 0.0), 1)}


def canopy(lat: float, lon: float) -> dict | None:
    """Khung đo dưới TÁN CÂY DÀY (rừng, vườn dừa, cà phê, rừng ngập mặn): sóng radar băng C không xuyên tán dày nên
    không thấy nước bên dưới — "0 đợt" ở đây cũng KHÔNG có nghĩa là không ngập (cùng loại sai với đô thị, 17/10/2026)."""
    f = _frame_pct(lat, lon)
    if not f:
        return None
    pct = round(f.get(10, 0.0) + f.get(95, 0.0), 1)
    if pct < CANOPY_PCT:
        return None
    return {"tree_pct": pct,
            "note": tr(f"Tán cây dày (ESA WorldCover: {pct:g}% khung đo là tán cây/rừng ngập mặn): radar KHÔNG nhìn thấy được nước "
                       "dưới tán — \"0 đợt\" ở đây KHÔNG có nghĩa là không ngập.",
                       f"Dense tree canopy (ESA WorldCover: {pct:g}% of the frame is tree cover/mangrove): radar CANNOT see water "
                       "beneath the canopy — \"0 events\" here does NOT mean no flooding.")}


def cropland(lat: float, lon: float) -> dict | None:
    """Khung đo là ruộng: nước TƯỚI theo vụ (cho nước vào ruộng lúa) cũng làm VV tụt như lũ, nên một phần "đợt nước phủ"
    có thể là nước tưới. Đo 17/10/2026: ruộng phía đông Huế 16.43, 107.65 có đợt tháng 5–6 và 9–10 hằng năm (lịch cho
    nước), trong khi đồng lúa Quảng Điền 7 đợt đều rơi vào mùa lũ 10–1. Chỉ là LỜI NHẮC — không đổi quy tắc đã qua cổng."""
    f = _frame_pct(lat, lon)
    if not f or f.get(40, 0.0) < CROP_PCT:
        return None
    pct = round(f.get(40, 0.0), 1)
    return {"crop_pct": pct,
            "note": tr(f"Ruộng (ESA WorldCover: {pct:g}% khung đo là đất trồng trọt): nước tưới theo vụ cũng làm radar thấy \"nước phủ\" — "
                       "đối chiếu tháng của từng đợt với mùa lũ địa phương trước khi kết luận là lũ.",
                       f"Cropland (ESA WorldCover: {pct:g}% of the frame): seasonal irrigation also shows up as \"water cover\" — "
                       "compare each event's month with the local flood season before calling it a flood.")}


def urban(lat: float, lon: float) -> dict | None:
    """Khung đo radar (bán kính 100 m) có phải KHU ĐÔ THỊ không — nơi radar KHÔNG nhìn thấy được ngập.

    Giữa nhà cửa, sóng radar dội hai lần (mặt nước → tường → vệ tinh) nên vùng ngập trông SÁNG chứ không tối; "0 đợt
    nước" ở đó không có nghĩa là không ngập. Đo 17/10/2026 trên production, tin "Nhà phố không bao giờ ngập nước" bị
    chấm Khớp ở Hoàn Kiếm (0 đợt/284 cảnh), TP Bến Tre (0/451), TP Cà Mau (0/440). FAIL-OPEN: không đọc được
    WorldCover → None (không suy diễn là đô thị)."""
    f = _frame_pct(lat, lon)
    if not f:
        return None
    pct = round(f.get(50, 0.0), 1)
    if pct < URBAN_BUILT_PCT:
        return None
    return {"built_pct": pct,
            "note": tr(f"Khu đô thị (ESA WorldCover: {pct:g}% khung đo là bề mặt xây dựng): radar KHÔNG nhìn thấy được ngập giữa "
                       "nhà cửa — sóng dội vào tường làm nước trông sáng như đất. \"0 đợt\" ở đây KHÔNG có nghĩa là không ngập; "
                       "hỏi người dân, chính quyền địa phương hoặc bản đồ điểm ngập của đô thị.",
                       f"Urban area (ESA WorldCover: {pct:g}% of the frame is built-up): radar CANNOT see flooding between "
                       "buildings — the signal bounces off walls, making water look as bright as land. \"0 events\" here does NOT "
                       "mean no flooding; ask residents, local authorities or the city's flood-spot map.")}


def landcover_ready(lat: float, lon: float, budget: list[int]) -> bool:
    """WorldCover của khung đo đã có chưa — đọc bộ nhớ đệm; chưa có thì đọc mới nếu còn lượt (budget[0], dùng chung cả lượt).
    False khi hết lượt HOẶC đọc lỗi: khi đó urban()/canopy() trả None không có nghĩa "không phải đô thị", nên bảng danh mục
    ghi "chưa có lớp phủ đất" thay vì đếm thửa như khô (rà mã PR #84)."""
    from app.services import landuse
    if landuse.cached_raw(lat, lon, RADIUS_M) is not None:
        return True
    if budget[0] <= 0:
        return False
    budget[0] -= 1
    return landuse.fetch_raw(lat, lon, RADIUS_M) is not None


def _annotate(r: dict, lat: float | None = None, lon: float | None = None) -> dict:
    if r.get("available"):
        r = {**r, "water_surface": water_surface(r.get("baseline_db"))}
        if lat is not None and lon is not None:
            r["urban"] = urban(lat, lon)
            r["canopy"] = None if r["urban"] else canopy(lat, lon)
            crop = cropland(lat, lon)
            r["cropland"] = crop if r.get("n_events") else None
            r.update(seasons(lat, lon, r))
            if not r.get("flood_season"):
                # Thửa chưa có đợt nước: lớp mùa lũ không chạy, nhưng mưa theo tháng đã lưu thì vẫn đưa cho lịch tháng
                # (chỉ đọc bộ nhớ đệm, không gọi ERA5 — rà mã PR #84).
                from app.services import flood_season as fs
                s = fs.season_cached(lat, lon)
                r["rain_monthly"] = ({"monthly_mm": s["monthly_mm"], "window": s.get("window")}
                                     if s and len(s.get("monthly_mm") or []) == 12 else None)
            # Lịch vụ lúa đo bằng radar (8/12/2026) — cùng chuỗi, không đọc thêm ảnh; chỉ ở khung đo là ruộng.
            from app.services import rice_calendar
            r["rice_calendar"] = rice_calendar.build(r, crop["crop_pct"] if crop else None)
            from app.services import flood_reports       # sổ lũ công khai: sau mùa lũ để giữ nhãn mùa trên từng đợt
            r.update(flood_reports.annotate(r, lat, lon))
            r["plain"] = plain(r)
            r["plain_points"] = plain_points(r)
            r["annual"] = annual_index(r)
    return r


# Mức phủ là NẤC (cùng bảng xếp hạng với bộ dò đợt ở trên), không phải một con số — kiểm 22/11/2026 trên bản chính thức:
# đọc "25–50%" như số thì hỏng, "lần nặng nhất" bị chọn theo số ảnh radar thay vì mức phủ.
_COVER_ORDER = {"10–25%": 1, "25–50%": 2, "≥50%": 3}


def plain_points(r: dict) -> list[str] | None:
    """BA GẠCH ĐẦU DÒNG lời thường cho người mua (kiểm A–Z 21/11/2026, P2-1): đã từng có nước phủ mấy lần · lần nào nặng
    nhất · nghĩa là gì với người mua và nên hỏi ai. Chỉ diễn đạt lại các trường đã có (đợt, phủ bao nhiêu thửa, mùa lũ,
    đô thị/tán cây) — KHÔNG thêm phép đo, giữ nguyên số liệu. Phần kỹ thuật (dB, phân vị, ngưỡng) để giao diện thu gọn."""
    if not r.get("available"):
        return None
    ev = r.get("events") or []
    seasonal = "n_in" in r
    counted = [e for e in ev if not seasonal or e.get("season") == "in"]
    y0 = (r.get("first") or "")[:4]
    blind = r.get("urban") or r.get("canopy")
    if r.get("water_surface"):
        return [tr("Điểm đang chọn có mặt nước thường xuyên (ao, sông, kênh) — chưa tách được nước ngập khỏi mặt nước sẵn có.",
                   "The selected point has permanent water (pond, river, canal) — flooding can't be separated from standing water."),
                tr("Dời ô ngắm vào đúng giữa phần đất của thửa rồi xem lại.", "Move the crosshair onto the land of the plot and check again."),
                tr("Hỏi người bán và hàng xóm: mùa mưa nước lên tới đâu, mấy ngày thì rút.",
                   "Ask the seller and neighbours: how high the water rises in the rainy season, and how long until it drains.")]
    if counted:
        last = max(e["start"] for e in counted)
        top = max(_COVER_ORDER.get(e.get("peak_cover"), 0) for e in counted)
        tops = sorted((e for e in counted if _COVER_ORDER.get(e.get("peak_cover"), 0) == top), key=lambda e: e["start"])
        cover = tops[0].get("peak_cover")
        # Kiểm 22/11/2026: Tuệ Tĩnh có 3 đợt cùng nấc ≥50% (22/7/2018, 12/9/2024, 1/10/2025) — gọi một đợt là "lần nặng nhất"
        # là chọn bừa. Nhiều đợt cùng nấc cao nhất thì kể đủ.
        if len(tops) == 1:
            worst_line = tr(f"Lần nặng nhất: {_vn_date(tops[0]['start'])} — nước phủ {cover} thửa, thấy trên "
                            f"{tops[0].get('n_scenes', 1)} ảnh radar.",
                            f"Worst time: {_vn_date(tops[0]['start'])} — water covered {cover} of the plot, seen on "
                            f"{tops[0].get('n_scenes', 1)} radar image(s).")
        else:
            ngay = ", ".join(_vn_date(e["start"]) for e in tops)
            worst_line = tr(f"Mức nặng nhất — nước phủ {cover} thửa — xảy ra {len(tops)} lần: {ngay}.",
                            f"Worst level — water over {cover} of the plot — happened {len(tops)} times: {ngay}.")
        buyer = tr("Với người mua: đất này có lịch sử ngập. Hỏi người bán và hàng xóm về các đợt này (nước lên cao bao nhiêu, "
                   "mấy ngày thì rút); hỏi UBND xã về lịch sử ngập và kế hoạch đê, kênh trước khi đặt cọc.",
                   "For a buyer: this land has a flooding history. Ask the seller and neighbours about these events (how high, "
                   "how long until it drained); ask the commune office about flood history and dyke/canal plans before paying "
                   "a deposit.")
        # Ruộng lúa (8/12/2026, sửa 9/12): kiểm trên Thoại Sơn, An Giang — mọi đợt "trong mùa lũ" đều chồng lên một lần nước mặt
        # ruộng đầu vụ mà lịch vụ radar ghi. Lịch vụ dựng từ CÙNG các ảnh radar nên sự trùng không chứng minh là nước tưới (rà mã
        # 9/12/2026) — chỉ cho biết radar không tách được hai loại nước. Câu cho người mua giữ cả hai khả năng, không phủ nhận lũ.
        crop = [(s["start"], s["end"]) for s in ((r.get("rice_calendar") or {}).get("seasons") or [])]
        n_crop = sum(1 for e in counted if any(e["start"] <= b and (e.get("end") or e["start"]) >= a for a, b in crop))
        if n_crop and n_crop * 2 >= len(counted):
            buyer = tr(f"Ruộng lúa: {n_crop}/{len(counted)} lần nước phủ rơi đúng mùa làm đất, gieo sạ — radar không tách được lũ với "
                       "nước cho vào ruộng, nên có thể là lũ, cũng có thể là nước tưới. Hỏi người canh tác và UBND xã: các năm đó "
                       "nước lũ lên tới đâu, mấy ngày thì rút, trước khi đặt cọc.",
                       f"Rice field: {n_crop}/{len(counted)} water events fall in the land-preparation and sowing period — radar cannot "
                       "tell floods from water let into the field, so they may be floods or irrigation. Ask the farmers and the "
                       "commune office how high floods reached in those years and how long they lasted before paying a deposit.")
        return [
            tr(f"Đã từng có nước phủ thửa: {len(counted)} lần từ {y0}{' (trong mùa mưa lũ)' if seasonal else ''}, gần nhất "
               f"{_vn_date(last)}.",
               f"Water has covered this plot {len(counted)} time{'s' if len(counted) > 1 else ''} since {y0}"
               f"{' (in the rainy flood season)' if seasonal else ''}, most recently {_vn_date(last)}."),
            worst_line,
            buyer,
        ]
    if blind:
        return [tr("Vệ tinh KHÔNG kết luận được thửa này có ngập hay không — nhà cửa hoặc tán cây dày che mất mặt nước.",
                   "Satellites CANNOT tell whether this plot floods — buildings or dense trees hide the water."),
                tr("\"Chưa thấy đợt nào\" ở đây KHÔNG có nghĩa là không ngập.", "\"No events seen\" here does NOT mean it never floods."),
                tr("Hỏi người dân quanh đó hoặc UBND xã về các lần ngập trước đây.",
                   "Ask nearby residents or the commune office about past flooding.")]
    return [tr(f"Chưa thấy nước phủ thửa trong {r.get('n_scenes')} ảnh radar từ {y0}.",
               f"No water seen over the plot in {r.get('n_scenes')} radar images since {y0}."),
            tr("Ảnh chụp cách nhau 6–12 ngày nên lũ rút trong vài ngày có thể lọt — chưa thấy không có nghĩa là chắc chắn không ngập.",
               "Images are 6–12 days apart, so a flood that drains within days can be missed — none seen is not a guarantee."),
            tr("Vẫn nên hỏi hàng xóm về ngập ngắn ngày sau mưa lớn trước khi đặt cọc.",
               "Still ask neighbours about short floods after heavy rain before paying a deposit.")]


def _vn_date(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return f"{int(d)}/{int(m)}/{y}"


def plain(r: dict) -> dict | None:
    """MỘT CÂU cho người không đọc radar (việc b, 2/11/2026 — "kết quả còn nói giọng kỹ sư"): thửa này bị nước phủ mấy
    lần, lần gần nhất khi nào — hoặc vì sao vệ tinh không kết luận được. Chỉ diễn đạt lại các trường đã có (đợt, mùa lũ,
    đô thị/tán cây, mặt nước), không thêm phép đo. Có lớp mùa lũ thì chỉ đếm đợt TRONG mùa (đúng như kiểm tin đăng: chỉ
    đợt trong mùa mới làm "không ngập" mâu thuẫn); đợt ngoài mùa nói riêng là không tính và vì sao. Ca thật Sịa (Huế),
    2/11/2026: hai điểm cách nhau 1 km cùng "có nước" đúng một ảnh 31/5/2026, 8 ngày trước đó mưa tổng ~10 mm (ERA5)."""
    if not r.get("available"):
        return None
    ev = r.get("events") or []
    seasonal = "n_in" in r
    k = r["n_in"] if seasonal else len(ev)
    n_out = r.get("n_out", 0) if seasonal else 0
    y0 = (r.get("first") or "")[:4]
    blind = r.get("urban") or r.get("canopy")
    if r.get("water_surface"):
        level = "water_body"
        text = tr("Khung đo có mặt nước thường xuyên (ao, sông, kênh) — kiểm lại đã chọn đúng giữa thửa chưa; ở đây khó tách "
                  "nước ngập khỏi mặt nước sẵn có.",
                  "The frame contains permanent water (pond, river, canal) — check the point is in the middle of the plot; "
                  "here flooding is hard to separate from standing water.")
    elif k:
        level = "water"
        last = max(e["start"] for e in ev if not seasonal or e.get("season") == "in")
        text = tr(f"Từ {y0} đến nay, vệ tinh thấy nước phủ thửa này {k} lần{' trong mùa mưa lũ' if seasonal else ''}, "
                  f"lần gần nhất {_vn_date(last)}.",
                  f"Since {y0}, satellites have seen water covering this plot {k} time{'s' if k > 1 else ''}"
                  f"{' in the rainy flood season' if seasonal else ''}, most recently on {_vn_date(last)}.")
        if not seasonal and r.get("cropland"):
            text += tr(" Đây là ruộng: một phần có thể là nước tưới theo vụ.", " This is cropland: some of it may be seasonal irrigation.")
        if blind:
            text += tr(" Thửa ở giữa nhà cửa hoặc tán cây nên radar còn bỏ sót — số thật có thể nhiều hơn.",
                       " The plot is among buildings or trees, so radar misses some — the real count may be higher.")
    elif blind:
        level = "blind"
        u, c = r.get("urban") or {}, r.get("canopy") or {}
        what = tr("nhà cửa", "buildings") if u else tr("tán cây dày", "dense tree canopy")
        pct = u.get("built_pct") if u else c.get("tree_pct")
        # số kiểu Việt (kiểm Chrome 15/12/2026: thửa Hội An ghi "79.3%" giữa câu tiếng Việt)
        share = (tr(f" chiếm {f'{pct:g}'.replace('.', ',')}% khung đo", f" cover {pct:g}% of the frame")
                 if isinstance(pct, (int, float)) else "")
        text = tr(f"Vệ tinh KHÔNG kết luận được thửa này có ngập hay không: {what}{share}, radar không nhìn thấy nước giữa "
                  "chúng. Hãy hỏi người dân hoặc chính quyền địa phương.",
                  f"Satellites CANNOT tell whether this plot floods: {what}{share}, and radar can't see water among them. "
                  "Ask residents or the local authority.")
    else:
        level = "dry"
        text = (tr(f"Từ {y0} đến nay, vệ tinh chưa thấy nước phủ thửa này trong mùa mưa lũ ({r['n_scenes']} lần chụp).",
                   f"Since {y0}, satellites have not seen water covering this plot in the rainy flood season ({r['n_scenes']} images).")
                if n_out else
                tr(f"Từ {y0} đến nay, trong {r['n_scenes']} lần chụp, vệ tinh chưa lần nào thấy nước phủ thửa này.",
                   f"Since {y0}, in {r['n_scenes']} images, satellites have never seen water covering this plot."))
        text += tr(" Ảnh cách nhau 6–12 ngày nên lũ rút trong vài ngày có thể lọt.",
                   " Images are 6–12 days apart, so a flood that drains within days can be missed.")
    if n_out:
        lone = all(e.get("n_scenes", 1) <= 1 for e in ev if e.get("season") == "out")
        why = (tr("thường là nước tưới / nuôi trồng theo vụ", "usually irrigation / seasonal farming") if r.get("out_kind") == "irrigation"
               else tr("chỉ thấy trên ảnh lẻ — có thể là nhiễu hoặc mưa trái mùa", "seen on single images only — may be noise or off-season rain")
               if lone else tr("có thể là mưa trái mùa — đối chiếu thời tiết", "may be off-season rain — check the weather"))
        text += tr(f" Không tính {n_out} lần nước ngoài mùa mưa ({why}).", f" Not counted: {n_out} out-of-season water event(s) ({why}).")
    short = text.split(". ")[0].rstrip(".") + "."
    return {"level": level, "count": k, "text": text, "short": short}


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return max(0.0, (c - h) / d), min(1.0, (c + h) / d)


def annual_index(r: dict) -> dict | None:
    """CHỈ SỐ NGẬP ĐO THẬT (3/12/2026) — trả lời câu người mua hỏi nhất: "mấy năm thì ngập một lần?".

    Đối thủ quốc tế (First Street Flood Factor) đưa một con số rủi ro 30 năm từ MÔ HÌNH. Đây là con số từ ẢNH ĐO: số mùa lũ
    radar thấy nước phủ thửa / số mùa lũ radar đã quan sát đủ, kèm khoảng tin cậy 95% (Wilson — chỉ ~9 năm dữ liệu nên khoảng
    rộng, và phải nói ra). Quy ra khả năng gặp ÍT NHẤT một năm có nước trong 10 / 30 năm NẾU tần suất giữ nguyên.
    Đây là CẬN DƯỚI: radar 6–12 ngày mới chụp một lần, đợt nước ngắn có thể lọt.
    KHÔNG tính (trả None) khi: có đợt nước nhưng chưa tách được trong/ngoài mùa lũ (nước tưới sẽ bị đếm thành ngập); thửa
    giữa nhà/dưới tán cây (radar không nhìn thấy nước — "0 năm" sẽ là nói sai); dưới 3 mùa quan sát đủ.
    Một năm chỉ được đếm khi khoảng radar phủ ĐỦ mọi tháng mùa lũ năm đó (năm đang dở mùa không tính)."""
    if not r.get("available") or not r.get("first") or not r.get("last") or r.get("urban") or r.get("canopy"):
        return None
    ev = r.get("events") or []
    months = (r.get("flood_season") or {}).get("months")
    if ev and not months:
        return None
    basis = "season" if months else "any"
    months = months or list(range(1, 13))
    f, last = (int(r["first"][:4]), int(r["first"][5:7])), (int(r["last"][:4]), int(r["last"][5:7]))
    years = [y for y in range(f[0], last[0] + 1) if all(f <= (y, m) <= last for m in months)]
    if len(years) < 3:
        return None
    wet = sorted({int(e["start"][:4]) for e in ev
                  if (basis == "any" or e.get("season") == "in") and int(e["start"][:4]) in years})
    n, k = len(years), len(wet)
    p = k / n
    lo, hi = _wilson(k, n)

    def atleast(q: float, yrs: int) -> float:
        return round(1 - (1 - q) ** yrs, 3)

    return {"basis": basis, "years_observed": n, "years_with_water": k, "wet_years": wet,
            "first_year": years[0], "last_year": years[-1],
            "p_year": round(p, 3), "p_year_ci95": [round(lo, 3), round(hi, 3)],
            "p_10y": atleast(p, 10), "p_10y_ci95": [atleast(lo, 10), atleast(hi, 10)],
            "p_30y": atleast(p, 30), "p_30y_ci95": [atleast(lo, 30), atleast(hi, 30)],
            "note": tr("Từ ảnh radar đo thật, không phải mô hình. Cận dưới — radar 6–12 ngày chụp một lần, đợt nước ngắn có thể "
                       "lọt. Con số 10/30 năm giả định tần suất giữ nguyên; khí hậu đổi thì có thể khác.",
                       "From measured radar images, not a model. A lower bound — radar passes every 6–12 days, short floods "
                       "can be missed. The 10/30-year figures assume the frequency stays the same; climate change may alter it.")}


def seasons(lat: float, lon: float, r: dict) -> dict:
    """LỚP DIỄN GIẢI mùa lũ (services/flood_season.py, cổng đăng ký trước đạt 17/10/2026): gắn nhãn từng đợt trong/ngoài
    mùa lũ của CHÍNH điểm. Bộ phát hiện không đổi — không thêm/bớt đợt. Cổng chưa đạt / không có ERA5 → không gắn gì."""
    from app.services import flood_season as fs
    if not r.get("events") or not fs.gate_passed():
        return {}
    s = fs.season(lat, lon)
    if not s:
        return {}
    ev = [{**e, "season": fs.label(e["start"], s)} for e in r["events"]]
    n_in = sum(1 for e in ev if e["season"] == "in")
    n_out = len(ev) - n_in
    f = _frame_pct(lat, lon) or {}
    small_water = (r.get("water_surface") is not None) or (10.0 <= f.get(80, 0.0) < 50.0)
    use = n_out > 0 and (f.get(40, 0.0) >= CROP_PCT or small_water)
    out = {"events": ev, "n_in": n_in, "n_out": n_out,
           "flood_season": {"months": s["months"], "core": s["core"], "text": fs.months_text(s["months"]),
                            "window": s.get("window"), "source": s.get("source"), "rule_v": s.get("rule_v"),
                            # mưa trung bình từng tháng (mm) mà mùa lũ được tính ra — lịch tháng vẽ cạnh lịch nước (10/12/2026)
                            "monthly_mm": s.get("monthly_mm")},
           "out_note": (fs.seasonal_note() if use else tr("ngoài các tháng mưa lớn nhất của điểm — đối chiếu sự kiện thời tiết",
                                                           "outside the point's wettest months — check against weather events"))
                       if n_out else None,
           "out_kind": ("irrigation" if use else "weather") if n_out else None}
    if out["flood_season"]:
        out["cropland"] = None              # đã tách trong/ngoài mùa — lời nhắc chung không còn cần
    return out


def summary(lat: float, lon: float) -> dict:
    """Tóm tắt lịch sử nước CHỈ từ bộ nhớ đệm — không đọc radar, không gọi ERA5. Cho chỗ hiện điểm hiểm hoạ 7 ngày
    (embed, danh mục thửa) đặt số đợt nước CẠNH điểm, để hạng 'A' không đứng một mình (kiểm 24/10/2026: Quảng Điền
    100/100 hạng A dù có 7 đợt nước trong mùa lũ). cached=False: chưa ai mở lịch sử nước của thửa này."""
    from app.services import flood_season as fs
    base = {"lat": lat, "lon": lon}
    hit = cache_store.get(cache_key(lat, lon))
    if hit is None:
        return {**base, "cached": False}
    if not hit.get("available"):
        return {**base, "cached": True, "available": False}
    ev = hit.get("events") or []
    out = {**base, "cached": True, "available": True, "n_events": len(ev), "first": hit.get("first"),
           "last": hit.get("last"), "last_event": max((e["start"] for e in ev), default=None),
           # Kiểm 24/11/2026: trợ lý chỉ biết số đợt + đợt gần nhất nên hỏi "năm 2024 có ngập không" trả "không có dữ liệu"
           # dù radar thấy 26/7 và 12/9/2024 — kèm từng đợt (ngày, mức phủ thửa).
           "events": [{"start": e["start"], "end": e.get("end") or e["start"], "cover": e.get("peak_cover")}
                      for e in sorted(ev, key=lambda e: e["start"])],
           # radar mù ở khung đo → nơi hiện số đợt phải nói "không kết luận được", không nói "0 đợt" (15/12/2026)
           "blind": blind_cached(lat, lon),
           # v1.67.0 — khung đo có mặt nước thường xuyên (ao, sông, kênh): "0 đợt" ở đó KHÔNG có nghĩa là chưa từng có nước (thẻ chia sẻ)
           "water_surface": bool(hit.get("water_surface"))}
    s = fs.season_cached(lat, lon) if ev and fs.gate_passed() else None
    if s:
        n_in = sum(1 for e in ev if fs.label(e["start"], s) == "in")
        # đợt TRONG mùa gần nhất — dòng đầu sổ tay thửa đếm theo mùa như khối Lịch sử nước (kiểm 14/12/2026: Phan Rang dòng
        # đầu "5 lần" ngay trên "2 lần trong mùa mưa lũ, không tính 3 lần ngoài mùa")
        out.update(n_in=n_in, n_out=len(ev) - n_in,
                   last_in_event=max((e["start"] for e in ev if fs.label(e["start"], s) == "in"), default=None))
        # Chỉ số ngập đo thật — bản tóm tắt chỉ tính khi CÓ đợt nước và tách được mùa (không đọc lớp đô thị/tán cây ở đây,
        # nên không đưa con số "0 năm" có thể sai ở nơi radar không nhìn thấy nước).
        out["annual"] = annual_index({"available": True, "first": hit.get("first"), "last": hit.get("last"),
                                      "events": [{**e, "season": fs.label(e["start"], s)} for e in ev],
                                      "flood_season": {"months": s["months"]}})
    return out


def history(lat: float, lon: float, radius_m: float = RADIUS_M, today: date | None = None,
            progress=None, use_cache: bool = True) -> dict:
    today = today or date.today()
    key = cache_key(lat, lon, radius_m)
    if use_cache:
        hit = cache_store.get(key)
        if hit is not None:
            return _annotate(hit, lat, lon)
    box = mpc.bbox_around(lat, lon, radius_m)
    orbit, rel, items = pick_track(_items(box, today))
    if not items:
        return {"available": False, "message": tr("Không tìm thấy cảnh Sentinel-1 nào trên thửa này.",
                                                  "No Sentinel-1 scenes found over this plot.")}
    rows, done, failed = [], 0, []

    def one(f):
        return f, _scene_status(f["id"], box)
    with ThreadPoolExecutor(max_workers=S1_WORKERS) as ex:
        for f, (st, s) in ex.map(one, items):
            done += 1
            if st == "ok":
                rows.append({"date": f["properties"]["datetime"][:10], **s})
            elif st == "error":
                failed.append(f)
            if progress and done % 20 == 0:
                progress({"done": done, "total": len(items)})
    # Cảnh lỗi mạng: thử lại chậm hơn (2 luồng, nghỉ giữa các vòng) — một cảnh bị bỏ có thể chính là cảnh chụp lúc ngập.
    for rnd in range(RETRY_ROUNDS):
        if not failed:
            break
        time.sleep(2 + 3 * rnd)
        with ThreadPoolExecutor(max_workers=2) as ex:
            again = list(ex.map(one, failed))
        failed = []
        for f, (st, s) in again:
            if st == "ok":
                rows.append({"date": f["properties"]["datetime"][:10], **s})
            elif st == "error":
                failed.append(f)
    rows.sort(key=lambda r: r["date"])
    if len(rows) < 10:
        return {"available": False, "message": tr("Quá ít cảnh radar đọc được để dựng nền của thửa.",
                                                  "Too few readable radar scenes to build the plot baseline.")}
    base = baseline(rows)
    ev = events(rows, base)
    out = {
        "available": True, "evidence_class": "measured",
        "center": {"lat": lat, "lon": lon}, "radius_m": radius_m,
        "track": {"orbit": orbit, "relative_orbit": rel, "collection": COLLECTION},
        "n_scenes": len(rows), "first": rows[0]["date"], "last": rows[-1]["date"],
        "baseline_db": base, "events": ev, "n_events": len(ev),
        "series": [[r["date"], r["p50"], r["p25"]] for r in rows],
        "method": tr(
            f"Cảnh có nước khi phân vị VV < {WATER_DB:g} dB VÀ thấp hơn nền của chính thửa ≥ {DROP_DB:g} dB; "
            f"các cảnh cách nhau ≤ {MERGE_GAP_DAYS} ngày ghép thành một đợt. Một quỹ đạo cố định, ảnh RTC "
            "Sentinel-1 qua Microsoft Planetary Computer.",
            f"A scene has water when a VV percentile < {WATER_DB:g} dB AND ≥ {DROP_DB:g} dB below the plot's own "
            f"baseline; scenes ≤ {MERGE_GAP_DAYS} days apart merge into one event. One fixed orbit track, "
            "Sentinel-1 RTC via Microsoft Planetary Computer."),
        "limits": tr(
            "Đô thị (phản xạ kép), rừng rậm, sườn dốc và mặt rất phẳng có thể làm sai; chu kỳ chụp 6–12 ngày "
            "có thể lọt đợt ngập ngắn. Đây là số đo radar, không phải số liệu ngập chính thức.",
            "Urban areas (double bounce), dense forest, steep slopes and very smooth surfaces can mislead; the "
            "6–12 day revisit can miss short floods. These are radar measurements, not official flood records."),
        "computed": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }
    if failed:
        out["n_failed"] = len(failed)
        out["failed_dates"] = sorted(f["properties"]["datetime"][:10] for f in failed)
        out["failed_note"] = tr(
            f"{len(failed)} cảnh radar không đọc được (lỗi mạng sau {RETRY_ROUNDS + 1} lần thử) — đợt nước rơi đúng vào các "
            "cảnh đó có thể bị lọt. Mở lại thửa sau vài giờ để đọc lại phần thiếu.",
            f"{len(failed)} radar scene(s) could not be read (network error after {RETRY_ROUNDS + 1} tries) — a water event "
            "falling on those scenes may be missed. Reopen the plot in a few hours to re-read the missing part.")
    if failed and not use_cache:
        # Làm mới thửa demo (refresh) mà còn cảnh lỗi mạng: bản lưu ĐẦY ĐỦ còn hạn thì giữ nguyên — ghi đè bằng bản thiếu ảnh
        # (hạn 6 giờ) sẽ làm thửa mẫu trống sớm hơn (rà mã 9/12/2026). Lượt cron sau đọc lại.
        old = cache_store.get(key)
        if old is not None and old.get("available") and not old.get("n_failed"):
            return _annotate(old, lat, lon)
    cache_store.put(key, out, ttl_seconds=_PARTIAL_TTL if failed else _RESULT_TTL)
    return _annotate(out, lat, lon)


TILER = "https://planetarycomputer.microsoft.com/api/data/v1/item/tiles/WebMercatorQuad/{z}/{x}/{y}@1x"
# Mặt nạ hiển thị: điểm ảnh VV < −18 dB (tuyến tính 10^-1.8 ≈ 0,0158), bỏ điểm ngoài dải quét (VV = 0).
_MASK_EXPR = "where((vv>0)&(vv<0.0158),1,0)"
_MASK_COLOR = '{"1":[29,120,200,215]}'


def scene(lat: float, lon: float, day: str) -> dict | None:
    """Cảnh Sentinel-1 RTC chụp thửa ngày `day` (ưu tiên đúng quỹ đạo của lịch sử nước đã đọc) + mẫu URL
    ô ảnh để vẽ lên bản đồ: ảnh radar xám và mặt nạ nước. Trình duyệt tải ô thẳng từ Planetary Computer."""
    d = date.fromisoformat(day)
    key = cache_store.make_key("s1scene", round(lat, 4), round(lon, 4), d.isoformat())
    hit = cache_store.get(key)
    if hit is not None:
        return hit or None
    box = mpc.bbox_around(lat, lon, RADIUS_M)
    r = mpc._call(mpc.STAC, {"collections": [COLLECTION], "bbox": box,
                             "datetime": f"{d.isoformat()}T00:00:00Z/{d.isoformat()}T23:59:59Z", "limit": 10})
    if r is None:
        return None                                   # lỗi mạng: không cache
    feats = r.get("features") or []
    hist = cache_store.get(cache_key(lat, lon))
    if hist and hist.get("available"):
        tr_ = (hist["track"]["orbit"], hist["track"]["relative_orbit"])
        feats = sorted(feats, key=lambda f: (f["properties"].get("sat:orbit_state"),
                                             f["properties"].get("sat:relative_orbit")) != tr_)
    if not feats:
        cache_store.put(key, {}, 86400)
        return None
    f = feats[0]
    q = urllib.parse.urlencode
    out = {
        "item": f["id"], "date": f["properties"]["datetime"][:10],
        "orbit": f["properties"].get("sat:orbit_state"), "relative_orbit": f["properties"].get("sat:relative_orbit"),
        "radar_tiles": TILER + "?" + q({"collection": COLLECTION, "item": f["id"], "assets": "vv",
                                       "rescale": "0,0.25", "colormap_name": "greys_r"}),
        "water_tiles": TILER + "?" + q({"collection": COLLECTION, "item": f["id"], "expression": _MASK_EXPR,
                                       "asset_as_band": "True", "colormap": _MASK_COLOR, "nodata": "0"}),
        "legend": tr("Xanh: điểm ảnh VV < −18 dB — mặt nước lúc chụp, GỒM CẢ sông, hồ, đầm thường trực. "
                     "Đợt nước của thửa được tính so với nền của chính thửa, không phải lớp này.",
                     "Blue: pixels with VV < −18 dB — water at capture time, INCLUDING permanent rivers, lakes and lagoons. "
                     "The plot's water events are computed against its own baseline, not this layer."),
        "attribution": "Copernicus Sentinel-1 RTC · Microsoft Planetary Computer",
    }
    cache_store.put(key, out, 30 * 86400)
    return out


def _register() -> None:
    from app.services import jobs_db

    @jobs_db.register(JOB_KIND)
    def _handle(args: dict) -> dict:
        jid = args.get("_job_id")
        # refresh (9/12/2026): hâm thửa demo TRƯỚC khi bản lưu hết hạn — bỏ qua kết quả cũ; cảnh đã đọc vẫn lấy từ bộ nhớ
        # đệm từng cảnh (400 ngày) nên chỉ tốn phần cảnh mới.
        return history(float(args["lat"]), float(args["lon"]),
                       progress=lambda p: jobs_db.report_progress(jid, p), use_cache=not args.get("refresh"))


_register()
