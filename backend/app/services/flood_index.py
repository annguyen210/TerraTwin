"""CHỈ SỐ NGẬP VIỄN THÁM CHO BẢO HIỂM — thử ngược một ngưỡng chi trả trên lịch sử radar của ĐÚNG một thửa (8/12/2026).

VÌ SAO: Nghị định 346/2026/NĐ-CP (sửa Nghị định 58/2018 về bảo hiểm nông nghiệp, hiệu lực 20/10/2026) bổ sung bảo hiểm
theo chỉ số thời tiết và CHỈ SỐ VIỄN THÁM. Bảo hiểm chỉ số chi trả khi chỉ số vượt ngưỡng, không chờ giám định thiệt hại —
nhưng công ty bảo hiểm cần biết TRƯỚC: với ngưỡng này, bao nhiêu năm trong quá khứ sẽ phải chi? Lịch sử nước radar
Sentinel-1 từ 2017 của TerraTwin trả lời đúng câu đó cho từng thửa.

CÁCH TÍNH (không mô hình — đếm trên các đợt nước đã phát hiện, cùng bộ dò đã qua cổng GĐ2):
  · Người dùng chọn ngưỡng: mức phủ tối thiểu ("10–25%", "25–50%", "≥50%" khung thửa), số cảnh radar tối thiểu của đợt
    (đợt kéo dài qua nhiều lần chụp), và các tháng bảo hiểm (mặc định = mùa lũ của chính điểm).
  · Một năm "chạm ngưỡng" khi có ít nhất một đợt bắt đầu trong các tháng đó và đạt cả hai điều kiện.
  · Chỉ đếm những năm radar phủ ĐỦ mọi tháng bảo hiểm (năm dở dang không tính).
  · Tần suất k/n kèm khoảng tin cậy 95% Wilson (chỉ ~9 năm → khoảng rộng, phải nói ra); nếu có số tiền bảo hiểm thì
    nhân ra mức chi trả kỳ vọng mỗi năm (phí thuần, CHƯA cộng chi phí, lợi nhuận, an toàn vốn).

GIỚI HẠN — NÓI RA: rủi ro cơ sở (chỉ số chạm ngưỡng ≠ thiệt hại thật, và ngược lại); radar 6–12 ngày chụp một lần nên đợt
ngập ngắn bị lọt (chỉ số thiên thấp); ở ruộng, nước tưới theo vụ cũng là "nước phủ" → mặc định chỉ đếm mùa lũ, và cảnh
báo khi người dùng chọn tháng ngoài mùa lũ. Không phải tư vấn định phí; sản phẩm bảo hiểm phải được Bộ Tài chính chấp thuận.
"""
from __future__ import annotations

from app.services.reqlang import tr
from app.services.water_history import _wilson

COVER_ORDER = {"10–25%": 1, "25–50%": 2, "≥50%": 3}
MODES = ("radar", "rain", "both", "either")
RAIN_AUTO_PCT = 80.0          # ngưỡng mưa mặc định: tổng mưa 3 ngày lớn nhất mùa bảo hiểm mà ~5 năm mới vượt một lần


COVER_ALIASES = {"10": "10–25%", "25": "25–50%", "50": "≥50%"}


def season_start(months: list[int]) -> int:
    """Tháng mở đầu mùa bảo hiểm. Mùa vắt qua năm mới (vd 10, 11, 12, 1 — mùa lũ miền Trung) bắt đầu ở đoạn chứa tháng 1,
    lùi về tháng đầu của đoạn đó (10); không vắt năm → 1 (đếm theo năm dương lịch). Rà mã 9/12/2026: trước đây đếm theo năm
    dương lịch nên một mùa 10–1 bị tách thành hai "năm"."""
    ms = set(months)
    if len(ms) == 12 or not (1 in ms and 12 in ms):
        return 1
    m = 12
    while (m - 1) in ms:
        m -= 1
    return m


def _sy(y: int, m: int, start: int) -> int:
    """Năm của MÙA chứa tháng (y, m): mùa bắt đầu ở `start`; tháng trước `start` thuộc mùa của năm trước."""
    return y if m >= start else y - 1


def _season_months(sy: int, months: list[int], start: int) -> list[tuple[int, int]]:
    return [(sy, m) for m in months if m >= start] + [(sy + 1, m) for m in months if m < start]


def _observed_seasons(r: dict, months: list[int], start: int) -> list[int]:
    """Các mùa radar QUAN SÁT ĐỦ: mọi tháng bảo hiểm của mùa có ≥ 1 cảnh đọc được, và không tháng nào là tháng của cảnh cuối
    (tháng đó còn dở). Rà mã 9/12/2026: trước đây chỉ suy từ cảnh đầu/cuối — tháng thiếu ảnh hay tháng 11 mới tới ngày 21
    vẫn vào mẫu số như một năm "không chạm ngưỡng", kéo tần suất và chi trả kỳ vọng xuống."""
    fy, fm = int(r["first"][:4]), int(r["first"][5:7])
    ly, lm = int(r["last"][:4]), int(r["last"][5:7])
    series = r.get("series") or []
    have = {(int(x[0][:4]), int(x[0][5:7])) for x in series} if series else None
    out = []
    for sy in range(fy - 1, ly + 1):
        ok = True
        for ym in _season_months(sy, months, start):
            if not ((fy, fm) <= ym < (ly, lm)) or (have is not None and ym not in have):
                ok = False
                break
        if ok:
            out.append(sy)
    return out


def season_label(sy: int, start: int) -> str:
    return str(sy) if start == 1 else f"{sy}–{(sy + 1) % 100:02d}"


def rain_index(rows: list[dict], years: list[int], months: list[int], threshold_mm: float | None = None,
               start: int = 1) -> dict | None:
    """CHỈ SỐ THỨ HAI — mưa (9/12/2026). Mỗi MÙA: tổng mưa 3 ngày lớn nhất (ERA5 tại điểm) trong các tháng bảo hiểm; chạm ngưỡng
    khi ≥ `threshold_mm`. Mặc định ngưỡng = phân vị 80 của các mùa 2016–2025 (≈ 5 năm mới vượt một lần) — một ĐỊNH NGHĨA chu
    kỳ lặp như bảo hiểm chỉ số thời tiết vẫn làm, không phải ngưỡng chỉnh cho khớp radar.

    KHÔNG dùng để kết luận đợt nước nào là lũ: quy tắc "mưa lớn trong 12 ngày trước đợt" khi dùng để TÁCH nước tưới đã TRƯỢT
    kiểm định đăng ký trước 17/10/2026 (data/eval/flood_season_v2_result.json). Ở đây mưa chỉ là chỉ số độc lập để so."""
    import calendar
    from datetime import date as _d, timedelta as _td

    from app.services.flood_season import percentile, three_day_sums
    days: dict[tuple[int, int], int] = {}
    for x in rows:
        ym = (int(x["date"][:4]), int(x["date"][5:7]))
        days[ym] = days.get(ym, 0) + 1
    # tháng ĐỦ mọi ngày (rà mã PR #78: "≥ 28 ngày" để lọt tháng 31 ngày bị cắt — tháng thiếu làm ngưỡng thấp đi)
    have = {ym for ym, n in days.items() if n >= calendar.monthrange(*ym)[1]}
    best: dict[int, tuple[float, str]] = {}
    for d, v in three_day_sums(rows).items():
        y, m = int(d[:4]), int(d[5:7])
        d0 = _d.fromisoformat(d)
        # cả 3 ngày phải thuộc tháng bảo hiểm VÀ cùng một mùa — mưa 30–31/12 không được tính cho mùa sau (rà mã PR #77, #78)
        back = [d0 - _td(days=k) for k in range(3)]
        if any(b.month not in months or _sy(b.year, b.month, start) != _sy(y, m, start) for b in back):
            continue
        sy = _sy(y, m, start)
        if sy not in best or v > best[sy][0]:
            best[sy] = (v, d)
    full = {sy for sy in best if all(ym in have for ym in _season_months(sy, months, start))}
    # mùa nền: MỌI tháng nằm trong 2016–2025 (rà mã PR #78: mùa 10/2025–1/2026 từng lấy cả mưa 2026 để đặt ngưỡng)
    base = [best[sy][0] for sy in full if all(2016 <= yy <= 2025 for yy, _ in _season_months(sy, months, start))]
    auto = threshold_mm is None
    if auto and len(base) < 5:           # tự nhập ngưỡng thì không cần mùa nền (rà mã PR #78)
        return None
    thr = round(percentile(base, RAIN_AUTO_PCT), 1) if auto else float(threshold_mm)
    per = {y: {"max3_mm": round(best[y][0], 1), "date": best[y][1], "triggered": best[y][0] >= thr}
           for y in years if y in best and y in full}
    return {"threshold_mm": thr, "auto": auto, "per_year": per,
            # Open-Meteo Archive mặc định "best match" (ERA5 / ERA5-Land của ECMWF) — ghi đúng như vậy (rà mã 9/12/2026)
            "source": tr("Mưa ngày tái phân tích ECMWF (ERA5 / ERA5-Land, chế độ best match của Open-Meteo Archive), tại toạ độ điểm",
                         "ECMWF reanalysis daily rainfall (ERA5 / ERA5-Land, Open-Meteo Archive best match), at the point"),
            **({"in_sample_note": tr(
                f"Ngưỡng tự đặt tính từ chính các mùa 2016–2025, nên số mùa chạm ngưỡng trong những năm đó là TRONG MẪU (theo định "
                f"nghĩa khoảng {100 - RAIN_AUTO_PCT:g}%) — không phải dự báo. Muốn đánh giá công bằng, tự nhập ngưỡng mm.",
                f"The auto trigger is computed from the 2016–2025 seasons themselves, so triggers in those years are IN-SAMPLE (about "
                f"{100 - RAIN_AUTO_PCT:g}% by definition) — not a forecast. Enter your own mm trigger for a fair test.")} if auto else {})}


def _crop_windows(r: dict) -> list[tuple[str, str]]:
    """Khoảng [đầu, cuối] các lần nước mặt ruộng đầu vụ mà lịch vụ radar (services/rice_calendar.py) đã ghi trên thửa."""
    return [(s["start"], s["end"]) for s in ((r.get("rice_calendar") or {}).get("seasons") or [])]


def backtest(r: dict, cover: str = "25–50%", min_scenes: int = 1, months: list[int] | None = None,
             sum_insured: float | None = None, exclude_crop_starts: bool = False,
             rain_rows: list[dict] | None = None, rain_mm: float | None = None, mode: str = "radar") -> dict:
    """Thử ngược ngưỡng trên kết quả lịch sử nước `r` (đã chú giải). Luôn trả dict có `ok`.

    Đo 8/12/2026 trên ruộng thật (Thoại Sơn, An Giang): mùa lũ của điểm (tháng 7–11) trùng mùa làm đất vụ Thu Đông và Đông
    Xuân → mọi năm chạm ngưỡng đều chồng lên một lần nước mặt ruộng đầu vụ mà lịch vụ radar ghi. LƯU Ý (rà mã 9/12/2026): lịch
    vụ dựng từ CÙNG các cảnh radar có nước, nên sự trùng này KHÔNG chứng minh đó là nước tưới — nó cho thấy radar không tách
    được lũ với nước cho vào ruộng ở thửa này. Mỗi năm vẫn được đánh dấu để người dùng thấy; `exclude_crop_starts` bỏ hẳn."""
    cover = COVER_ALIASES.get(str(cover), cover)
    if mode not in MODES:
        return {"ok": False, "message": tr("Cách kết hợp không hợp lệ.", "Invalid combination mode.")}
    if cover not in COVER_ORDER:
        return {"ok": False, "message": tr("Mức phủ không hợp lệ (10, 25 hoặc 50).", "Invalid cover level (10, 25 or 50).")}
    if not r.get("available") or not r.get("first") or not r.get("last"):
        return {"ok": False, "message": r.get("message") or tr("Chưa có lịch sử radar của thửa.", "No radar history for this plot.")}
    if r.get("urban") or r.get("canopy"):
        return {"ok": False, "blind": True,
                "message": tr("Radar không nhìn thấy nước ở thửa này (giữa nhà cửa hoặc dưới tán cây dày) — chỉ số viễn thám "
                              "sẽ luôn báo \"không chạm ngưỡng\", không dùng được để bảo hiểm.",
                              "Radar cannot see water at this plot (between buildings or under dense canopy) — a remote-sensing "
                              "index would always read \"not triggered\"; unusable for insurance.")}
    if r.get("water_surface"):
        # Rà mã 9/12/2026: khung đo có mặt nước thường xuyên → bộ dò so với NỀN của chính thửa (đã ướt sẵn) nên "mức phủ" không
        # còn nghĩa như quảng cáo; trả 0 năm chạm ngưỡng ở đây là nói sai.
        return {"ok": False, "blind": True,
                "message": tr("Khung đo có mặt nước thường xuyên (ao, kênh, sông) — mức nước phủ thửa không diễn giải được, chỉ số "
                              "viễn thám này không dùng được. Dời điểm vào giữa phần đất của thửa rồi thử lại.",
                              "The frame contains permanent water (pond, canal, river) — plot water cover can't be interpreted, so "
                              "this remote-sensing index is unusable. Move the point onto the land of the plot and retry.")}
    season = (r.get("flood_season") or {}).get("months") or []
    chosen = sorted({int(m) for m in (months or season) if 1 <= int(m) <= 12})
    if not chosen:
        return {"ok": False, "message": tr("Chưa xác định được mùa lũ của điểm — hãy chọn các tháng bảo hiểm.",
                                           "The point's flood season is unknown — choose the insured months.")}
    start = season_start(chosen)
    years = _observed_seasons(r, chosen, start)
    if len(years) < 3:
        return {"ok": False, "message": tr("Radar mới quan sát đủ dưới 3 mùa cho các tháng này — quá ít để thử ngược.",
                                           "Fewer than 3 fully observed seasons for these months — too few to backtest.")}
    need = COVER_ORDER[cover]
    min_scenes = max(1, int(min_scenes))
    crop = _crop_windows(r)
    by_year: dict[int, dict] = {}
    noncrop: set[int] = set()           # mùa có ÍT NHẤT MỘT đợt đạt ngưỡng KHÔNG trùng đầu vụ
    n_skipped = 0
    for e in r.get("events") or []:
        ey, m = int(e["start"][:4]), int(e["start"][5:7])
        y = _sy(ey, m, start)
        if y not in years or m not in chosen:
            continue
        if COVER_ORDER.get(e.get("peak_cover"), 0) < need or int(e.get("n_scenes") or 1) < min_scenes:
            continue
        # Chồng KHOẢNG, không chỉ ngày bắt đầu (kiểm 8/12/2026 trên Thoại Sơn: đợt 17→29/8/2020 phủ lần nước đầu vụ 23/8).
        e_end = e.get("end") or e["start"]
        on_crop = any(e["start"] <= b and e_end >= a for a, b in crop)
        if on_crop and exclude_crop_starts:
            n_skipped += 1
            continue
        if not on_crop:
            noncrop.add(y)
        cur = by_year.get(y)
        ev = {"start": e["start"], "end": e_end, "cover": e["peak_cover"], "n_scenes": int(e.get("n_scenes") or 1),
              "crop_start": on_crop}
        # Hiển thị: đợt mạnh nhất của mùa; cùng mức thì ưu tiên đợt KHÔNG trùng đầu vụ.
        if cur is None or (COVER_ORDER[ev["cover"]], not on_crop) > (COVER_ORDER[cur["cover"]], not cur["crop_start"]):
            by_year[y] = ev
    rain = rain_index(rain_rows, years, chosen, rain_mm, start) if rain_rows else None
    if mode != "radar" and rain is None:
        return {"ok": False, "message": tr("Chưa lấy được số liệu mưa ERA5 của điểm (nguồn có thể đang giới hạn lượt) — thử lại "
                                           "sau, hoặc dùng chỉ số radar.",
                                           "Could not get ERA5 rainfall for this point (the source may be rate-limiting) — try "
                                           "again later, or use the radar index.")}
    rp = (rain or {}).get("per_year", {})
    if mode != "radar":
        years = [y for y in years if y in rp]           # mùa thiếu số liệu mưa không được tính là "không chạm ngưỡng"
        if len(years) < 3:
            return {"ok": False, "message": tr("Số liệu mưa phủ đủ dưới 3 mùa cho các tháng này.",
                                               "Rainfall covers fewer than 3 full seasons for these months.")}

    def hit(y: int) -> bool:
        a, b = y in by_year, bool(rp.get(y, {}).get("triggered"))
        return {"radar": a, "rain": b, "both": a and b, "either": a or b}[mode]
    rows = [{"year": y, "label": season_label(y, start), "triggered": hit(y), "radar": y in by_year,
             "event": by_year.get(y), "rain": rp.get(y)} for y in years]
    n, k = len(years), sum(1 for x in rows if x["triggered"])
    # Mùa chạm ngưỡng mà MỌI đợt đạt ngưỡng đều trùng đầu vụ (rà mã 9/12/2026: trước đây chỉ xét đợt đem ra hiển thị).
    n_crop = 0 if mode == "rain" else sum(1 for y in by_year if y not in noncrop and hit(y))
    lo, hi = _wilson(k, n)
    out = {
        "ok": True, "mode": mode, "trigger": {"cover": cover, "min_scenes": min_scenes, "months": chosen},
        "radar_years_triggered": len(by_year),
        "season_months": season, "outside_season": bool(season) and any(m not in season for m in chosen),
        "years_observed": n, "years_triggered": k, "rows": rows, "season_start": start, "season_wraps": start != 1,
        "has_crop_calendar": bool(crop), "exclude_crop_starts": bool(exclude_crop_starts),
        "years_triggered_on_crop_start": n_crop, "events_excluded_crop_start": n_skipped,
        "freq": round(k / n, 3), "freq_ci95": [round(lo, 3), round(hi, 3)],
        "return_period_years": round(n / k, 1) if k else None,
        "first": r["first"], "last": r["last"],
        "basis_risk": tr(
            "Rủi ro cơ sở: mưa lớn tại điểm không có nghĩa là ruộng ngập hay mất mùa (nước có thể thoát, hoặc lũ đến từ thượng nguồn "
            "khi tại chỗ không mưa), và ngược lại. Số liệu mưa là tái phân tích lưới ~9–25 km, không phải trạm đo tại ruộng.",
            "Basis risk: heavy rain at the point does not mean the field flooded or the crop failed (water may drain, or floods "
            "may come from upstream without local rain), and vice versa. Rainfall is gridded reanalysis (~9–25 km), not a field "
            "gauge.") if mode == "rain" else tr(
            "Rủi ro cơ sở: chỉ số chạm ngưỡng không có nghĩa là mất mùa, và ngược lại — đợt ngập ngắn hơn chu kỳ chụp 6–12 ngày "
            "bị lọt nên tần suất radar ở đây thiên THẤP. Nên kết hợp kiểm tra thực địa mẫu hoặc chỉ số thứ hai (lượng mưa).",
            "Basis risk: a triggered index does not mean crop loss, and vice versa — floods shorter than the 6–12 day revisit "
            "are missed, so the radar frequency here is biased LOW. Pair with sample field checks or a second index (rainfall)."),
        "note": tr(
            "Thử ngược trên ảnh radar đo thật, không phải mô hình. Không phải tư vấn định phí; sản phẩm bảo hiểm chỉ số viễn thám "
            "(Nghị định 346/2026/NĐ-CP) cần được Bộ Tài chính chấp thuận.",
            "Backtest on measured radar images, not a model. Not pricing advice; remote-sensing index insurance products "
            "(Decree 346/2026/ND-CP) need Ministry of Finance approval."),
    }
    if rain:
        both = sum(1 for x in rows if x["radar"] and x["rain"] and x["rain"]["triggered"])
        r_only = sum(1 for x in rows if x["radar"] and not (x["rain"] and x["rain"]["triggered"]))
        w_only = sum(1 for x in rows if not x["radar"] and x["rain"] and x["rain"]["triggered"])
        out["rain"] = {"threshold_mm": rain["threshold_mm"], "auto": rain["auto"], "source": rain["source"],
                       "in_sample_note": rain.get("in_sample_note"),
                       "years_triggered": sum(1 for v in rp.values() if v["triggered"]),
                       "agreement": {"both": both, "radar_only": r_only, "rain_only": w_only, "neither": n - both - r_only - w_only},
                       "note": tr("Mưa là chỉ số THỨ HAI độc lập để so, không dùng để kết luận đợt nước nào là lũ (quy tắc tách nước "
                                  "tưới bằng mưa đã trượt kiểm định 17/10/2026). Năm radar có nước mà mưa không lớn có thể là nước chủ "
                                  "động cho vào ruộng, cũng có thể là lũ từ thượng nguồn — hai con số này không nói được là cái nào.",
                                  "Rainfall is an independent SECOND index for comparison, not proof of which water event was a "
                                  "flood (the rain-based irrigation filter failed its check on 17 Oct 2026). Years with radar water "
                                  "but little rain may be deliberate field flooding or floods from upstream — these two numbers "
                                  "cannot tell which.")}
    if k and n_crop * 2 >= k:
        out["crop_warning"] = tr(
            f"{n_crop}/{k} mùa chạm ngưỡng chỉ nhờ những đợt nước trùng đúng lần nước mặt ruộng đầu vụ mà lịch vụ radar ghi. Lịch vụ "
            "dựng từ CÙNG các ảnh radar đó nên sự trùng này không chứng minh là nước tưới — nó cho thấy ở thửa này radar không tách "
            "được lũ với nước cho vào ruộng, và chỉ số đơn thuần có thể chi trả sai. Dùng thêm chỉ số mưa (“cả hai cùng năm”), "
            "tăng số lần radar thấy nước, hoặc đối chiếu lịch thời vụ chính thức của địa phương.",
            f"{n_crop}/{k} triggered seasons trigger only through water events that coincide with season-start field water in the "
            "radar crop calendar. That calendar is built from the SAME radar images, so the overlap does not prove irrigation — it "
            "shows that here radar cannot tell floods from field flooding, and the index alone may pay out wrongly. Add the "
            "rainfall index (“both”), require more radar detections, or check the official local cropping calendar.")
    if exclude_crop_starts and n_skipped and n_skipped >= k and mode != "rain":
        # Đo 8/12/2026 (Thoại Sơn, Tháp Mười): bỏ hết đợt trùng đầu vụ thì còn 0/10 năm — "0" ở đây KHÔNG có nghĩa là không
        # ngập, mà là radar không tách được hai loại nước. Nói ra, không để con số 0 đứng một mình.
        out["exclusion_note"] = tr(
            f"Đã bỏ {n_skipped} đợt trùng lần cho nước đầu vụ, còn {k} năm chạm ngưỡng. Con số thấp này KHÔNG có nghĩa là thửa "
            "ít ngập: radar không tách được lũ với nước cho vào ruộng, nên lũ rơi đúng mùa làm đất cũng bị bỏ. Trên thửa này chỉ số "
            "viễn thám đơn thuần không đủ — cần chỉ số thứ hai (mực nước trạm thuỷ văn, lượng mưa) hoặc lịch thời vụ chính thức.",
            f"{n_skipped} event(s) coinciding with season-start flooding were excluded; {k} year(s) still trigger. This low number "
            "does NOT mean the plot rarely floods: radar cannot tell floods from field flooding, so floods during land preparation "
            "are dropped too. A remote-sensing index alone is not enough here — add a second index (gauge water level, rainfall) "
            "or the official cropping calendar.")
    if mode != "rain" and out["outside_season"] and (r.get("rice_calendar") or r.get("cropland")):
        out["irrigation_warning"] = tr(
            "Đã chọn tháng ngoài mùa lũ trên khung đo là ruộng: nước tưới đầu vụ cũng là \"nước phủ\" và sẽ làm chỉ số chạm "
            "ngưỡng giả. Xem lịch vụ đo bằng radar trước khi chọn tháng.",
            "Months outside the flood season were chosen on cropland: season-start irrigation also reads as \"water cover\" "
            "and will trigger the index falsely. Check the radar crop calendar before choosing months.")
    if sum_insured and sum_insured > 0:
        out["sum_insured"] = round(float(sum_insured))
        out["expected_payout_per_year"] = round(float(sum_insured) * k / n)
        out["expected_payout_ci95"] = [int(round(float(sum_insured) * lo, -3)), int(round(float(sum_insured) * hi, -3))]  # tròn nghìn
    return out


def rain_backtest(rain_rows: list[dict], months: list[int], rain_mm: float | None = None,
                  sum_insured: float | None = None) -> dict:
    """CHỈ SỐ MƯA ĐỨNG MỘT MÌNH (v1.3, 9/12/2026) — không cần lịch sử radar của thửa: kết quả tức thì ở bất kỳ điểm nào có số
    liệu mưa (công ty bảo hiểm thử chỉ số thời tiết không phải chờ radar đọc vài phút). Cùng định nghĩa với rain_index."""
    chosen = sorted({int(m) for m in months if 1 <= int(m) <= 12})
    if not chosen:
        return {"ok": False, "message": tr("Chưa xác định được mùa lũ của điểm — hãy chọn các tháng bảo hiểm.",
                                           "The point's flood season is unknown — choose the insured months.")}
    if not rain_rows:
        return {"ok": False, "message": tr("Chưa lấy được số liệu mưa ERA5 của điểm (nguồn có thể đang giới hạn lượt) — thử lại sau.",
                                           "Could not get ERA5 rainfall for this point (the source may be rate-limiting) — try again later.")}
    start = season_start(chosen)
    y0, y1 = int(rain_rows[0]["date"][:4]), int(rain_rows[-1]["date"][:4])
    rain = rain_index(rain_rows, list(range(y0 - 1, y1 + 1)), chosen, rain_mm, start)
    if rain is None or len(rain["per_year"]) < 3:
        return {"ok": False, "message": tr("Số liệu mưa phủ đủ dưới 3 mùa cho các tháng này.",
                                           "Rainfall covers fewer than 3 full seasons for these months.")}
    per = rain["per_year"]
    years = sorted(per)
    rows = [{"year": y, "label": season_label(y, start), "triggered": per[y]["triggered"], "radar": False, "event": None,
             "rain": per[y]} for y in years]
    n, k = len(years), sum(1 for x in rows if x["triggered"])
    lo, hi = _wilson(k, n)
    out = {
        "ok": True, "mode": "rain", "radar_available": False,
        "trigger": {"cover": None, "min_scenes": None, "months": chosen},
        "years_observed": n, "years_triggered": k, "rows": rows, "season_start": start, "season_wraps": start != 1,
        "freq": round(k / n, 3), "freq_ci95": [round(lo, 3), round(hi, 3)], "return_period_years": round(n / k, 1) if k else None,
        "first": rain_rows[0]["date"], "last": rain_rows[-1]["date"],
        "rain": {"threshold_mm": rain["threshold_mm"], "auto": rain["auto"], "source": rain["source"],
                 "in_sample_note": rain.get("in_sample_note"), "years_triggered": k,
                 "agreement": None,
                 "note": tr("Chỉ số mưa đứng một mình — chưa có lịch sử radar của thửa để đặt cạnh. Mở thửa trên bản đồ để radar đọc "
                            "(vài phút), rồi chọn “cả hai cùng năm” để so hai nguồn.",
                            "Rainfall index on its own — the plot has no radar history to compare yet. Open the plot on the map so "
                            "radar reads it (a few minutes), then pick “both” to compare the two sources.")},
        "basis_risk": tr(
            "Rủi ro cơ sở: mưa lớn tại điểm không có nghĩa là ruộng ngập hay mất mùa (nước có thể thoát, hoặc lũ đến từ thượng nguồn "
            "khi tại chỗ không mưa), và ngược lại. Số liệu mưa là tái phân tích lưới ~9–25 km, không phải trạm đo tại ruộng.",
            "Basis risk: heavy rain at the point does not mean the field flooded or the crop failed (water may drain, or floods "
            "may come from upstream without local rain), and vice versa. Rainfall is gridded reanalysis (~9–25 km), not a field "
            "gauge."),
        "note": tr(
            "Thử ngược trên số liệu mưa tái phân tích, không phải mô hình dự báo. Không phải tư vấn định phí; sản phẩm bảo hiểm chỉ "
            "số thời tiết (Nghị định 346/2026/NĐ-CP) cần được Bộ Tài chính chấp thuận.",
            "Backtest on reanalysis rainfall, not a forecast model. Not pricing advice; weather-index insurance products (Decree "
            "346/2026/ND-CP) need Ministry of Finance approval."),
    }
    if sum_insured and sum_insured > 0:
        out["sum_insured"] = round(float(sum_insured))
        out["expected_payout_per_year"] = round(float(sum_insured) * k / n)
        out["expected_payout_ci95"] = [int(round(float(sum_insured) * lo, -3)), int(round(float(sum_insured) * hi, -3))]
    return out
