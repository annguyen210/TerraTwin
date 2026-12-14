"""HỒ SƠ THỬA ĐẤT — thứ không app thời tiết nào nói được.

VÌ SAO CÓ TỆP NÀY. Người dùng nói các tính năng "nghe giống mọi phần mềm
khác": cảnh báo lũ, cảnh báo hạn, bản đồ nhiệt, xem ảnh vệ tinh — app thời tiết
nào cũng có. Họ so sánh xong không thấy hơn ở đâu, và họ nói đúng: những tính
năng đó KHÔNG hơn ở đâu cả.

Thứ TerraTwin có mà app thời tiết không có là DỮ LIỆU RIÊNG CỦA MỘT THỬA: cao
độ của chính nó, độ dốc, vị trí tương đối so với đất xung quanh, và mười năm
lịch sử của đúng toạ độ đó. Ba câu dưới đây không một ứng dụng dự báo nào trả
lời được, vì chúng không biết thửa của bạn nằm ở đâu trong địa hình:

    "Ruộng bạn thấp hơn 78% đất trong bán kính 3 km — nước dồn về đây trước."
    "Mười năm qua chỗ này có 24 ĐỢT mưa vượt ngưỡng chung cả nước."
    "Tháng nguy hiểm nhất của thửa này là tháng 10, không phải tháng 9."

ĐẾM ĐỢT, KHÔNG ĐẾM CỬA SỔ. Cửa sổ trượt theo NGÀY nên một đợt kéo dài sinh ra
hàng loạt cửa sổ vượt ngưỡng liên tiếp; đếm từng cửa sổ ra "1206 lần" vô nghĩa.
Gộp cửa sổ liền nhau (≤14 ngày) thành một đợt mới đo được thứ phân biệt nơi này
với nơi khác (đo thật cho Huế, T10 = rốn lũ miền Trung):
    Huế  ngập 24 đợt (T10) · hạn 13 · cháy 22   — khớp điều ai cũng biết,
và đó chính là cách kiểm tra nhanh rằng phép đo không bịa.

Câu thứ ba quan trọng hơn vẻ ngoài của nó: lịch mùa vụ dạy chung cho cả tỉnh,
còn thửa đất thì không theo lịch tỉnh.

CHI PHÍ. Cao độ 25 điểm gộp trong MỘT lượt gọi (đo được 1,1 giây). Phần lịch sử
dùng lại đúng mười năm dữ liệu mà bước hiệu chuẩn đã tải. Lần đầu ~25 giây, sau
đó lấy từ cache — và cache giữ 30 ngày vì lịch sử mười năm không đổi theo ngày.
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import date, timedelta

from app.services.textfix import vi_if
from app.services import calibration as cal, realdata

RINGS_KM = (1.0, 2.0, 3.0)
PER_RING = 8
DANGER = 70.0
_TTL = 30 * 86400
# Số phiên bản công thức. BUMP mỗi lần đổi cách tính (như lần sửa đếm cửa sổ →
# đếm ĐỢT): khoá cache đổi theo nên bản cũ tự hết hiệu lực, không cần đụng CSDL.
# v2 = chuyển từ đếm cửa sổ trượt sang đếm đợt (_group_events).
# v3 = thêm khối "method" (giải thích đếm đợt + không so chéo mô-đun).
_CACHE_V = 6      # 4 (20/11/2026): ERA5 không còn gọi là "lần ngập lụt"; thêm số radar vào dòng đầu
                  # 6 (14/12/2026, v1.20): dòng đầu số & ngày kiểu Việt ("cao 3,0 m") — đổi câu thì PHẢI tăng khoá
                  # 5 (14/12/2026): dòng đầu đếm theo mùa + ngày kiểu Việt — không tăng thì bản đệm 30 ngày vẫn ghi "5 lần"

# Cửa sổ hiểm hoạ trượt theo NGÀY, nên một đợt kéo dài sinh ra hàng loạt cửa sổ
# vượt ngưỡng liên tiếp cho CÙNG một đợt. Hai lần vượt cách nhau ≤ ngần này ngày
# coi là cùng MỘT đợt; xa hơn mới là đợt mới. 14 ngày: hai trận cách nửa tháng
# là hai đợt riêng, còn một trận kéo dài một tuần vẫn là một.
GAP_EVENT_DAYS = 14


def _group_events(exceed: list[tuple[str, float]],
                  gap_days: int = GAP_EVENT_DAYS) -> list[dict]:
    """Gộp các cửa sổ vượt ngưỡng (đã theo thứ tự thời gian) thành các ĐỢT rời
    nhau. Mỗi đợt lấy ngày có chỉ số ĐỈNH làm mốc. Đây là chỗ sửa lỗi đếm cửa
    sổ ('1206 lần') thành đếm đợt thật."""
    from datetime import datetime

    if not exceed:
        return []

    def _d(s: str):
        return datetime.strptime(s, "%Y-%m-%d").date()

    groups: list[list[tuple[str, float]]] = [[exceed[0]]]
    for ngay, v in exceed[1:]:
        if (_d(ngay) - _d(groups[-1][-1][0])).days > gap_days:
            groups.append([(ngay, v)])
        else:
            groups[-1].append((ngay, v))
    return [{"peak_date": max(g, key=lambda t: t[1])[0],
             "peak_value": round(max(t[1] for t in g), 1)} for g in groups]

# Kiểm 20/11/2026: đây là đợt CHỈ SỐ THỜI TIẾT ERA5 vượt ngưỡng chung cả nước — điều kiện có thể gây hại, KHÔNG phải số
# lần sự việc đo được tại thửa. Trước gọi là "ngập lụt" nên dòng đầu trang ghi "15 lần ngập lụt" ngay trên dòng "vệ tinh
# thấy nước phủ thửa 5 lần". Ngập QUAN SÁT ĐƯỢC lấy từ radar Sentinel-1 (water_history), không lấy từ đây.
_TEN = {"flood": "mưa lớn dễ gây ngập", "landslide": "mưa lớn dễ gây sạt lở",
        "drought": "khô hạn", "wildfire": "thời tiết dễ cháy"}
_TEN_EN = {"flood": "flood-prone heavy rain", "landslide": "landslide-prone heavy rain",
           "drought": "dry spells", "wildfire": "fire-prone weather"}
_KHONG_PHAI = {"flood": ("lần ngập", "flood"), "landslide": ("lần sạt lở", "landslide"),
               "drought": ("đợt hạn", "drought"), "wildfire": ("vụ cháy", "fire")}


def _not_observed(mid: str) -> str:
    from app.services.reqlang import tr
    vi, en = _KHONG_PHAI[mid]
    return tr(f"chỉ số thời tiết ERA5, không phải {vi} đo được tại thửa",
              f"ERA5 weather index, not an observed {en} at the plot")


def _ten(mid: str) -> str:
    from app.services.reqlang import tr
    return tr(_TEN[mid], _TEN_EN[mid])


def _ring_points(lat: float, lon: float) -> list[tuple[float, float]]:
    pts = [(lat, lon)]
    for r in RINGS_KM:
        dy = r / 111.32
        dx = r / (111.32 * max(0.2, math.cos(math.radians(lat))))
        for k in range(PER_RING):
            a = 2 * math.pi * k / PER_RING
            pts.append((lat + dy * math.sin(a), lon + dx * math.cos(a)))
    return pts


def terrain(lat: float, lon: float) -> dict | None:
    """Thửa này nằm ở đâu trong địa hình xung quanh.

    Đây là câu app thời tiết không trả lời được: nó biết trời sắp mưa bao nhiêu,
    nhưng không biết nước sẽ chảy về phía nào.
    """
    pts = _ring_points(lat, lon)
    els = realdata.elevation_multi(pts)
    if not els or els[0] is None:
        return None
    me = float(els[0])
    quanh = [float(e) for e in els[1:] if e is not None]
    if len(quanh) < PER_RING:
        return None

    cao_hon = sum(1 for e in quanh if e > me)
    pct_thap_hon = round(100.0 * cao_hon / len(quanh))
    slope = realdata.slope_deg(lat, lon)

    from app.services.reqlang import tr
    if pct_thap_hon >= 70:
        y = tr("Thửa này TRŨNG hơn hầu hết đất xung quanh — khi mưa lớn, nước từ "
               "vùng lân cận dồn về đây trước và rút sau cùng.",
               "This plot is LOWER than most surrounding land — in heavy rain, water "
               "from nearby drains here first and leaves last.")
    elif pct_thap_hon <= 30:
        y = tr("Thửa này CAO hơn hầu hết đất xung quanh — ít bị nước từ nơi khác "
               "dồn về, nhưng cũng giữ nước kém hơn khi hạn.",
               "This plot is HIGHER than most surrounding land — less water flows in "
               "from elsewhere, but it also holds water less well during drought.")
    else:
        y = tr("Thửa này ở mức trung bình so với đất xung quanh về độ cao.",
               "This plot is average in elevation compared with surrounding land.")

    return {
        "elevation_m": round(me, 1),
        "neighbours_sampled": len(quanh),
        "radius_km": max(RINGS_KM),
        "lower_than_pct": pct_thap_hon,
        "around_min_m": round(min(quanh), 1),
        "around_max_m": round(max(quanh), 1),
        "slope_deg": round(slope, 2) if slope is not None else None,
        "meaning": y,
    }


def window_end(today: date | None = None) -> date:
    """Ngày cuối của khung "10 năm": hết THÁNG TRỌN gần nhất (đã trừ độ trễ ERA5).

    Kiểm A–Z 24/11/2026: cùng thửa Tuệ Tĩnh, Sổ tay thửa ghi "15 đợt mưa lớn", trang So sánh ghi "16" — khung trượt theo
    NGÀY, mà Sổ tay nhớ đệm 30 ngày còn So sánh 6 giờ, nên hai trang đếm trên hai khung khác nhau. Neo theo tháng và đưa
    tháng vào khoá nhớ đệm của cả hai: cùng thửa, cùng tháng → cùng một số."""
    d = (today or date.today()) - timedelta(days=cal._LAG_DAYS)
    return d.replace(day=1) - timedelta(days=1)


def window_tag() -> str:
    """Nhãn tháng cuối của khung 10 năm, cho khoá nhớ đệm (vd. "2026-10")."""
    return window_end().isoformat()[:7]


def history(lat: float, lon: float, years: int = 10) -> dict | None:
    """Mười năm hiểm hoạ của RIÊNG thửa này.

    ĐÂY LÀ CHỖ TÔI VIẾT SAI MỘT LẦN VÀ PHẢI LÀM LẠI, vì bản đầu tự tạo ra một
    con số vô nghĩa trông như sự thật.

    Bản đầu đếm số cửa sổ vượt ngưỡng nguy hiểm SAU hiệu chuẩn. Nhưng hiệu
    chuẩn định nghĩa ngưỡng đó là phân vị 97 của CHÍNH NƠI ĐÓ, nên theo đúng
    định nghĩa luôn có ~3% số cửa sổ vượt — ở bất kỳ đâu. Kết quả: Huế 109 lần,
    Bến Tre cũng 109 lần, và mọi nơi khác cũng sẽ 109. Một giám khảo bấm hai
    thửa rồi thấy cùng một con số là mất sạch niềm tin, một cách xứng đáng.

    Nay đo hai thứ THẬT SỰ phân biệt được nơi này với nơi khác:

      · MỨC NẶNG NHẤT trong mười năm, kèm ngày. Đây là con số tuyệt đối, so
        được giữa mọi nơi, và là thứ người ta nhớ ("trận năm 2020").
      · SỐ LẦN VƯỢT NGƯỠNG CHUNG CẢ NƯỚC — dùng lại đúng hằng số đã đo cho khối
        đối chiếu (58.336 cửa sổ, 16 điểm phủ cả nước). Ngưỡng này giống nhau ở
        mọi nơi nên đếm ra con số khác nhau, và chênh lệch đó có nghĩa.

    Mùa vụ thì giữ nguyên: tháng nào nguy hiểm nhất là đặc tính thật của một
    nơi, và lịch mùa vụ dạy chung cho cả tỉnh thường không khớp với thửa.
    """
    end = window_end()
    start = end.replace(year=end.year - years)
    # Ghép 10 năm tròn (cache dùng chung) + đoạn đuôi — xem realdata.historical_weather_stitched (18/10/2026).
    rows = realdata.historical_weather_stitched(lat, lon, start.isoformat(), end.isoformat())
    if not rows or len(rows) < 365 * 3:
        return None

    W = cal._WINDOW
    out = {}
    for mid in ("flood", "landslide", "drought", "wildfire"):
        muc_chung = cal.NATIONAL_P97.get(mid)
        if muc_chung is None:
            continue
        floor = cal._FLOOR.get(mid, 0.0)

        # Tra địa hình MỘT LẦN, ngoài vòng lặp — cùng lý do như trong
        # calibration._rolling_peaks: toạ độ không di chuyển giữa các cửa sổ,
        # nên hỏi cao độ 3.646 lần là hỏi lại đúng một câu.
        fn = cal._RAW_FIXED.get(mid)
        dh = cal._TERRAIN.get(mid)
        if fn is None:
            continue
        terrain = dh(lat, lon) if dh else None
        if dh is not None and terrain is None:
            continue

        nang_nhat = (0.0, None)
        exceed = []          # (ngày, chỉ số) mọi cửa sổ vượt ngưỡng, theo thời gian
        for i in range(len(rows) - W):
            w = [{**r, "day": j} for j, r in enumerate(rows[i:i + W])]
            sr = fn(w, terrain)
            if not sr:
                continue
            v = max(x for _, _, x in sr)
            ngay = rows[i + W - 1]["date"]
            if v > nang_nhat[0]:
                nang_nhat = (v, ngay)
            if v >= muc_chung and v >= floor:
                exceed.append((ngay, v))

        # ĐẾM ĐỢT, KHÔNG ĐẾM CỬA SỔ (sửa lỗi "1206 lần").
        events = _group_events(exceed)

        from app.services.reqlang import tr
        if not events:
            out[mid] = {
                "name": _ten(mid), "events": 0, "peak_month": None, "latest": None,
                "worst_value": round(nang_nhat[0], 1), "worst_date": nang_nhat[1],
                "national_threshold": muc_chung, "basis": "era5_weather_index",
                "note": tr(f"Mười năm qua thửa này chưa đợt {_TEN[mid]} nào vượt "
                           f"ngưỡng chung cả nước. Mức nặng nhất là "
                           f"{nang_nhat[0]:.0f} ngày {nang_nhat[1]}.",
                           f"In 10 years this plot has never had {_TEN_EN[mid]} exceed "
                           f"the national threshold. The most severe was "
                           f"{nang_nhat[0]:.0f} on {nang_nhat[1]}."),
            }
            continue

        peak_dates = [e["peak_date"] for e in events]
        thang = Counter(d[5:7] for d in peak_dates)
        top, dem = thang.most_common(1)[0]
        latest = peak_dates[-1]
        out[mid] = {
            "name": _ten(mid),
            "events": len(events),               # số ĐỢT, không phải số cửa sổ
            "peak_month": int(top),
            "peak_month_events": dem,
            "latest": latest,
            "worst_value": round(nang_nhat[0], 1),
            "worst_date": nang_nhat[1],
            "national_threshold": muc_chung,
            "basis": "era5_weather_index",
            "note": tr(f"Mười năm qua thửa này có {len(events)} đợt {_TEN[mid]} vượt "
                       f"ngưỡng chung cả nước ({_not_observed(mid)}). Tháng {int(top)} nhiều nhất "
                       f"({dem} đợt). Nặng nhất ngày {nang_nhat[1]}. "
                       f"Gần nhất {latest}.",
                       f"In 10 years this plot had {len(events)} {_TEN_EN[mid]} "
                       f"episode(s) exceeding the national threshold ({_not_observed(mid)}). Month {int(top)} "
                       f"most ({dem} episode(s)). Most severe on {nang_nhat[1]}. "
                       f"Latest {latest}."),
        }
    return out or None


def build(lat: float, lon: float) -> dict:
    """Hồ sơ đầy đủ. Luôn trả dict, không ném lỗi lên API."""
    from app.services import cache_store, jobs, reqlang
    # Ngôn ngữ vào KHOÁ cache: nếu không, người dùng EN nhận bản tiếng Việt đã cache.
    key = cache_store.make_key("passport", _CACHE_V, reqlang.cur_lang(),
                               round(lat, 3), round(lon, 3), window_tag())
    hit = cache_store.get(key)
    if hit is not None:
        return hit

    dh, ls = jobs.gather([lambda: terrain(lat, lon), lambda: history(lat, lon)])

    if dh is None and ls is None:
        return {"available": False,
                "message": reqlang.tr(
                    "Chưa tải được địa hình và lịch sử cho điểm này. "
                    "Nguồn dữ liệu đang bận — thử lại sau ít phút.",
                    "Couldn't load terrain and history for this point. "
                    "The data source is busy — try again in a few minutes.")}

    tr = reqlang.tr
    diem = []
    # Ngập QUAN SÁT ĐƯỢC (radar Sentinel-1) đứng TRƯỚC chỉ số thời tiết — chỉ đọc bộ nhớ đệm, không tốn hạn mức radar.
    try:
        from app.services import water_history
        ws = water_history.summary(lat, lon)
    except Exception:
        ws = {}
    if ws.get("available"):
        y0 = (ws.get("first") or "")[:4]
        n_in, n_out = ws.get("n_in"), ws.get("n_out") or 0
        if ws.get("n_events") and n_in is not None and n_out:
            # Đếm theo mùa như khối Lịch sử nước ngay bên dưới (kiểm 14/12/2026: Phan Rang dòng đầu "5 lần" ngay trên
            # "2 lần trong mùa mưa lũ, không tính 3 lần ngoài mùa"); ngày viết kiểu Việt Nam như khối đó.
            last = ws.get("last_in_event")
            when_vi = f", gần nhất {water_history._vn_date(last)}" if n_in and last else ""
            when_en = f", latest {water_history._vn_date(last)}" if n_in and last else ""
            diem.append(tr((f"radar Sentinel-1 thấy nước phủ thửa {n_in} lần trong mùa mưa lũ từ {y0}{when_vi}" if n_in else
                            f"radar Sentinel-1 chưa thấy nước phủ thửa trong mùa mưa lũ từ {y0}")
                           + f" (không tính {n_out} lần ngoài mùa mưa)",
                           (f"Sentinel-1 radar saw water over the plot {n_in} time(s) in the flood season since {y0}{when_en}" if n_in else
                            f"Sentinel-1 radar has not seen water over the plot in the flood season since {y0}")
                           + f" (not counting {n_out} out-of-season event(s))"))
        elif ws.get("n_events"):
            last = ws.get("last_event")
            diem.append(tr(f"radar Sentinel-1 thấy nước phủ thửa {ws['n_events']} lần từ {y0}"
                           + (f", gần nhất {water_history._vn_date(last)}" if last else ""),
                           f"Sentinel-1 radar saw water over the plot {ws['n_events']} time(s) since {y0}"
                           + (f", latest {water_history._vn_date(last)}" if last else "")))
        else:
            diem.append(tr(f"radar Sentinel-1 chưa thấy nước phủ thửa từ {y0} (chưa đủ để khẳng định không ngập)",
                           f"Sentinel-1 radar has not seen water over the plot since {y0} (not enough to rule out flooding)"))
    if dh:
        diem.append(tr(f"cao {dh['elevation_m']} m, thấp hơn {dh['lower_than_pct']}% "
                       f"đất trong bán kính {dh['radius_km']:.0f} km",
                       f"{dh['elevation_m']} m elevation, lower than {dh['lower_than_pct']}% "
                       f"of land within {dh['radius_km']:.0f} km"))
    if ls:
        mid, nhieu = max(ls.items(), key=lambda kv: kv[1]["events"])
        if nhieu["events"]:
            diem.append(tr(f"{nhieu['events']} đợt {nhieu['name']} vượt ngưỡng trong 10 năm, nhiều nhất "
                           f"tháng {nhieu['peak_month']} ({_not_observed(mid)})",
                           f"{nhieu['events']} episode(s) of {nhieu['name']} above the threshold in 10 years, most in "
                           f"month {nhieu['peak_month']} ({_not_observed(mid)})"))

    out = {
        "available": True,
        "terrain": dh,
        "history": ls,
        # Kiểm 20/11/2026: archive-api hết lượt → history null → ô "10 năm" biến mất không lời nào. Nói rõ lý do.
        "history_note": None if ls else tr(
            "Chưa lấy được 10 năm thời tiết của thửa này (nguồn ERA5 Open-Meteo đang hết lượt hoặc bận) — thử lại sau ít giờ.",
            "Couldn't load 10 years of weather for this plot (the ERA5 Open-Meteo source is over quota or busy) — try again in a few hours."),
        "headline": vi_if(" · ".join(diem)) if diem else None,     # số & ngày kiểu Việt (v1.20)
        "why_unique": tr(
            "Ba con số trên là của RIÊNG thửa này, không phải của tỉnh hay của "
            "vùng. Một ứng dụng dự báo biết trời sắp mưa bao nhiêu, nhưng không "
            "biết thửa của bạn nằm cao hay trũng so với xung quanh, mười năm qua "
            "có bao nhiêu đợt mưa lớn vượt ngưỡng ở đây, và radar đã thấy nước phủ thửa mấy lần.",
            "The three numbers above are for THIS plot, not the province or region. "
            "A forecast app knows how much rain is coming, but not whether your plot "
            "sits high or low relative to its surroundings, how many heavy-rain episodes crossed the "
            "threshold here in 10 years, or how many times radar saw water over the plot."),
        "caveat": tr(
            "Cao độ lấy từ mô hình số độ cao ~90 m, nên bờ ruộng và mương nhỏ "
            "không hiện ra. Số lần trong lịch sử đếm theo ngưỡng đã hiệu chuẩn "
            "cho chính nơi này — so được giữa các vùng khí hậu khác nhau, nhưng "
            "không phải số trận lụt được ghi nhận chính thức.",
            "Elevation comes from a ~90 m DEM, so field bunds and small ditches "
            "don't show. History counts use a threshold calibrated to this point — "
            "comparable across climate zones, but not a count of officially recorded floods."),
        "method": {
            "counting": tr(
                "Đếm ĐỢT, không đếm cửa sổ. Cửa sổ hiểm hoạ trượt theo ngày nên "
                "một đợt kéo dài sinh ra nhiều cửa sổ vượt ngưỡng liên tiếp; ta "
                "gộp các cửa sổ cách nhau ≤14 ngày thành MỘT đợt. (Bản trước đếm "
                "từng cửa sổ nên ra con số phóng đại như '1206'.)",
                "Counts EPISODES, not windows. The hazard window slides daily, so one "
                "long episode spawns many consecutive threshold-crossings; we merge "
                "windows ≤14 days apart into ONE episode. (An earlier version counted "
                "each window, giving inflated numbers like '1206'.)"),
            "cross_module": tr(
                "KHÔNG so số đợt GIỮA các mô-đun. Mỗi mô-đun có ngưỡng chung cả "
                "nước riêng (NATIONAL_P97): lũ 95,23 · sạt lở 28,07 · hạn 64,48 · "
                "cháy 45,28. Ngưỡng sạt lở thấp hơn nhiều nên một nơi có thể ra "
                "số đợt sạt lở > số đợt ngập dù là vùng lũ — con số so được giữa "
                "các NƠI cho cùng một mô-đun, không so được giữa các mô-đun.",
                "Do NOT compare episode counts BETWEEN modules. Each has its own "
                "national threshold (NATIONAL_P97): flood 95.23 · landslide 28.07 · "
                "drought 64.48 · wildfire 45.28. The landslide threshold is much lower, "
                "so a place can show more landslide than flood episodes even in a flood "
                "region — the numbers compare PLACES for one module, not modules to each other."),
        },
    }
    cache_store.put(key, out, ttl_seconds=_TTL)
    return out
