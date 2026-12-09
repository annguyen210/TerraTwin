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


def rain_index(rows: list[dict], years: list[int], months: list[int], threshold_mm: float | None = None) -> dict | None:
    """CHỈ SỐ THỨ HAI — mưa (9/12/2026). Mỗi năm: tổng mưa 3 ngày lớn nhất (ERA5 tại điểm) trong các tháng bảo hiểm; chạm ngưỡng
    khi ≥ `threshold_mm`. Mặc định ngưỡng = phân vị 80 của các giá trị năm 2016–2025 (≈ 5 năm mới vượt một lần) — một ĐỊNH
    NGHĨA chu kỳ lặp như bảo hiểm chỉ số thời tiết vẫn làm, không phải ngưỡng chỉnh cho khớp radar.

    KHÔNG dùng để kết luận đợt nước nào là lũ: quy tắc "mưa lớn trong 12 ngày trước đợt" khi dùng để TÁCH nước tưới đã TRƯỢT
    kiểm định đăng ký trước 17/10/2026 (data/eval/flood_season_v2_result.json). Ở đây mưa chỉ là chỉ số độc lập để so."""
    from app.services.flood_season import percentile, three_day_sums
    best: dict[int, tuple[float, str]] = {}
    for d, v in three_day_sums(rows).items():
        y, m = int(d[:4]), int(d[5:7])
        if m in months and (y not in best or v > best[y][0]):
            best[y] = (v, d)
    base = [best[y][0] for y in best if 2016 <= y <= 2025]
    if len(base) < 5:
        return None
    auto = threshold_mm is None
    thr = round(percentile(base, RAIN_AUTO_PCT), 1) if auto else float(threshold_mm)
    per = {y: {"max3_mm": round(best[y][0], 1), "date": best[y][1], "triggered": best[y][0] >= thr} for y in years if y in best}
    return {"threshold_mm": thr, "auto": auto, "per_year": per,
            "source": tr("Mưa ngày ERA5 (ECMWF) qua Open-Meteo Archive, tại toạ độ điểm",
                         "ERA5 (ECMWF) daily rainfall via Open-Meteo Archive, at the point")}
COVER_ALIASES = {"10": "10–25%", "25": "25–50%", "50": "≥50%"}


def _observed_years(first: str, last: str, months: list[int]) -> list[int]:
    f, la = (int(first[:4]), int(first[5:7])), (int(last[:4]), int(last[5:7]))
    return [y for y in range(f[0], la[0] + 1) if all(f <= (y, m) <= la for m in months)]


def _crop_windows(r: dict) -> list[tuple[str, str]]:
    """Khoảng [đầu, cuối] các lần cho nước đầu vụ mà lịch vụ radar (services/rice_calendar.py) đã thấy trên thửa."""
    return [(s["start"], s["end"]) for s in ((r.get("rice_calendar") or {}).get("seasons") or [])]


def backtest(r: dict, cover: str = "25–50%", min_scenes: int = 1, months: list[int] | None = None,
             sum_insured: float | None = None, exclude_crop_starts: bool = False,
             rain_rows: list[dict] | None = None, rain_mm: float | None = None, mode: str = "radar") -> dict:
    """Thử ngược ngưỡng trên kết quả lịch sử nước `r` (đã chú giải). Luôn trả dict có `ok`.

    Đo 8/12/2026 trên ruộng thật (Thoại Sơn, An Giang): mùa lũ của điểm (tháng 7–11) trùng lịch cho nước vụ Thu Đông và
    Đông Xuân → ngưỡng 25% "chạm" 9/10 năm, gần như toàn bộ là nước ĐẦU VỤ chứ không phải lũ. Vì vậy mỗi năm chạm ngưỡng
    được đánh dấu có trùng lần cho nước đầu vụ hay không, và `exclude_crop_starts` bỏ hẳn các đợt trùng."""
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
    season = (r.get("flood_season") or {}).get("months") or []
    chosen = sorted({int(m) for m in (months or season) if 1 <= int(m) <= 12})
    if not chosen:
        return {"ok": False, "message": tr("Chưa xác định được mùa lũ của điểm — hãy chọn các tháng bảo hiểm.",
                                           "The point's flood season is unknown — choose the insured months.")}
    years = _observed_years(r["first"], r["last"], chosen)
    if len(years) < 3:
        return {"ok": False, "message": tr("Radar mới phủ đủ dưới 3 năm cho các tháng này — quá ít để thử ngược.",
                                           "Fewer than 3 fully covered years for these months — too few to backtest.")}
    need = COVER_ORDER[cover]
    min_scenes = max(1, int(min_scenes))
    crop = _crop_windows(r)
    by_year: dict[int, dict] = {}
    n_skipped = 0
    for e in r.get("events") or []:
        y, m = int(e["start"][:4]), int(e["start"][5:7])
        if y not in years or m not in chosen:
            continue
        if COVER_ORDER.get(e.get("peak_cover"), 0) < need or int(e.get("n_scenes") or 1) < min_scenes:
            continue
        # Chồng KHOẢNG, không chỉ ngày bắt đầu (kiểm 8/12/2026 trên Thoại Sơn: đợt 17→29/8/2020 phủ lần cho nước đầu vụ 23/8
        # mà bắt đầu trước đó vài ngày — so ngày bắt đầu thì lọt).
        e_end = e.get("end") or e["start"]
        on_crop = any(e["start"] <= b and e_end >= a for a, b in crop)
        if on_crop and exclude_crop_starts:
            n_skipped += 1
            continue
        cur = by_year.get(y)
        ev = {"start": e["start"], "end": e.get("end") or e["start"], "cover": e["peak_cover"],
              "n_scenes": int(e.get("n_scenes") or 1), "crop_start": on_crop}
        # Một năm: giữ đợt mạnh nhất; cùng mức thì ưu tiên đợt KHÔNG trùng đầu vụ (để không gắn nhãn oan cả năm).
        if cur is None or (COVER_ORDER[ev["cover"]], not on_crop) > (COVER_ORDER[cur["cover"]], not cur["crop_start"]):
            by_year[y] = ev
    rain = rain_index(rain_rows, years, chosen, rain_mm) if rain_rows else None
    if mode != "radar" and rain is None:
        return {"ok": False, "message": tr("Chưa lấy được số liệu mưa ERA5 của điểm (nguồn có thể đang giới hạn lượt) — thử lại "
                                           "sau, hoặc dùng chỉ số radar.",
                                           "Could not get ERA5 rainfall for this point (the source may be rate-limiting) — try "
                                           "again later, or use the radar index.")}
    rp = (rain or {}).get("per_year", {})

    def hit(y: int) -> bool:
        a, b = y in by_year, bool(rp.get(y, {}).get("triggered"))
        return {"radar": a, "rain": b, "both": a and b, "either": a or b}[mode]
    rows = [{"year": y, "triggered": hit(y), "radar": y in by_year, "event": by_year.get(y),
             "rain": rp.get(y)} for y in years]
    n, k = len(years), sum(1 for x in rows if x["triggered"])
    n_crop = 0 if mode == "rain" else sum(1 for y, v in by_year.items() if v["crop_start"] and hit(y))
    lo, hi = _wilson(k, n)
    out = {
        "ok": True, "mode": mode, "trigger": {"cover": cover, "min_scenes": min_scenes, "months": chosen},
        "radar_years_triggered": len(by_year),
        "season_months": season, "outside_season": bool(season) and any(m not in season for m in chosen),
        "years_observed": n, "years_triggered": k, "rows": rows,
        "has_crop_calendar": bool(crop), "exclude_crop_starts": bool(exclude_crop_starts),
        "years_triggered_on_crop_start": n_crop, "events_excluded_crop_start": n_skipped,
        "freq": round(k / n, 3), "freq_ci95": [round(lo, 3), round(hi, 3)],
        "return_period_years": round(n / k, 1) if k else None,
        "first": r["first"], "last": r["last"],
        "basis_risk": tr(
            "Rủi ro cơ sở: chỉ số chạm ngưỡng không có nghĩa là mất mùa, và ngược lại — đợt ngập ngắn hơn chu kỳ chụp 6–12 ngày "
            "bị lọt nên tần suất ở đây thiên THẤP. Nên kết hợp kiểm tra thực địa mẫu hoặc chỉ số thứ hai (lượng mưa).",
            "Basis risk: a triggered index does not mean crop loss, and vice versa — floods shorter than the 6–12 day revisit "
            "are missed, so the frequency here is biased LOW. Pair with sample field checks or a second index (rainfall)."),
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
                       "years_triggered": sum(1 for v in rp.values() if v["triggered"]),
                       "agreement": {"both": both, "radar_only": r_only, "rain_only": w_only, "neither": n - both - r_only - w_only},
                       "note": tr("Mưa là chỉ số THỨ HAI độc lập để so, không dùng để kết luận đợt nước nào là lũ (quy tắc tách nước "
                                  "tưới bằng mưa đã trượt kiểm định 17/10/2026). Năm radar có nước mà mưa không lớn thường là nước "
                                  "chủ động cho vào ruộng — nhưng cũng có thể là lũ từ thượng nguồn.",
                                  "Rainfall is an independent SECOND index for comparison, not proof of which water event was a "
                                  "flood (the rain-based irrigation filter failed its check on 17 Oct 2026). Years with radar water "
                                  "but little rain are often deliberate field flooding — or floods from upstream.")}
    if k and n_crop * 2 >= k:
        out["crop_warning"] = tr(
            f"{n_crop}/{k} năm chạm ngưỡng rơi ĐÚNG lần cho nước đầu vụ mà radar thấy trên ruộng này. Radar không tách được "
            "lũ với nước cho vào ruộng — chỉ số nhiều khả năng đang đo việc canh tác và sẽ chi trả sai. Bật \"bỏ đợt trùng đầu "
            "vụ\", tăng số cảnh tối thiểu, hoặc chọn tháng không trùng lịch vụ; đối chiếu lịch thời vụ chính thức của địa phương.",
            f"{n_crop}/{k} triggered years fall EXACTLY on a season-start flooding the radar saw on this field. Radar cannot "
            "tell floods from deliberate field flooding — the index is likely measuring farming and would pay out wrongly. Turn "
            "on \"exclude season-start water\", raise the minimum scenes, or pick months outside the crop calendar; check the "
            "official local cropping calendar.")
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
    if out["outside_season"] and (r.get("rice_calendar") or r.get("cropland")):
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
