"""LỊCH VỤ LÚA ĐO BẰNG RADAR — nước mặt ruộng đầu vụ của ĐÚNG một thửa, 2017 → nay (8/12/2026).

VÌ SAO: Đề án 1 triệu ha lúa chất lượng cao, phát thải thấp (ĐBSCL) thí điểm quy trình đo đạc – báo cáo – thẩm định (MRV)
năm 2026; hợp tác xã, doanh nghiệp, ngân hàng và bảo hiểm nông nghiệp (Nghị định 346/2026: thêm bảo hiểm chỉ số viễn thám)
đều cần biết thửa ruộng CÓ canh tác vụ nào, bắt đầu khi nào — mà không phải đi tận ruộng.

ĐO THẬT, KHÔNG MÔ HÌNH. Đầu vụ lúa ở ĐBSCL ruộng được cho nước để làm đất / gieo sạ → mặt nước lộ, radar VV tụt mạnh như
lũ. Khi lúa lên, thân lá làm tín hiệu tăng lại. Dùng ĐÚNG chuỗi đã đọc cho lịch sử nước (water_history.series: ngày, phân
vị 50 và 25 của VV trong khung 100 m), không đọc thêm ảnh nào.

QUY TẮC (giữ nguyên ngưỡng đã dùng cho lịch sử nước, không chỉnh theo dữ liệu dưới đây):
  · Cảnh "nước mặt ruộng" khi phân vị 25 < −18 dB (≥ 25% khung đo là mặt nước lộ) VÀ thấp hơn nền phân vị 25 của chính thửa
    ≥ 3 dB — cùng hai điều kiện của bộ dò lịch sử nước (rà mã 9/12/2026: chỉ "tối" mà không tụt so với nền thì một khung đo
    luôn tối sẽ sinh ra đầu vụ giả). Khung có mặt nước thường xuyên / nền đã tối sẵn → không dựng lịch vụ.
  · Các cảnh như vậy cách nhau ≤ 24 ngày ghép thành một đợt nước.
  · Một đợt nước là ĐẦU VỤ MỚI khi cách đợt trước ≥ 45 ngày (một vụ lúa ĐBSCL dài ~90–110 ngày; cùng một lần làm đất
    không bị tách thành hai vụ).

ĐO 8/12/2026 (radar thật, chưa đối chiếu nhật ký đồng ruộng): Thoại Sơn, An Giang 10.295, 105.23 — đầu vụ tháng 4, 7–8,
11–12 các năm 2017, 2020, 2021, 2024 (đúng lịch ba vụ Hè Thu – Thu Đông – Đông Xuân), nhưng 2018–2019 chỉ thấy 1 vụ/năm và
2022–2025 (chỉ còn Sentinel-1A, 12 ngày một lần chụp) lọt nhiều đầu vụ → con số là CẬN DƯỚI và phải nói ra.

GIỚI HẠN — NÓI RA:
  · Thấy được đợt cho nước ĐẦU vụ, KHÔNG kiểm được tưới ngập – khô xen kẽ GIỮA vụ: khi lúa khép tán, radar băng C
    (Sentinel-1) bị thân lá lấn át. Vệ tinh băng L (NISAR, dữ liệu miễn phí từ 7/2026) là lời giải — đang ở lộ trình.
  · Gieo sạ trên ruộng đã rút cạn, hoặc lần cho nước rơi giữa hai lần chụp → lọt đầu vụ. "Không thấy" ≠ "không trồng".
  · Radar không tách được nước cho vào ruộng với LŨ: ở vùng lũ chưa có đê bao (Đồng Tháp Mười, Tứ giác Long Xuyên), lũ về
    cũng là "nước mặt ruộng" và có thể bị đếm thành đầu vụ — đối chiếu lịch thời vụ chính thức của địa phương.
  · Không thay nhật ký đồng ruộng / xác nhận của hợp tác xã trong quy trình MRV — là bằng chứng ĐỘC LẬP đi kèm.
"""
from __future__ import annotations

import statistics
from datetime import date

from app.services.reqlang import tr

WATER_DB = -18.0           # = water_history.WATER_DB
MERGE_GAP_DAYS = 24        # = water_history.MERGE_GAP_DAYS
NEW_SEASON_GAP_DAYS = 45
CROP_MIN_PCT = 50.0        # = water_history.CROP_PCT — chỉ tính khi khung đo là ruộng
SPARSE_GAP_DAYS = 9        # trung vị khoảng cách giữa hai lần chụp > 9 ngày (≈ 12 ngày) → năm thưa ảnh, dễ lọt
HOLE_DAYS = 30             # có khoảng trống > 30 ngày không ảnh trong năm → cũng tính là năm thưa (rà mã 9/12/2026)
DROP_DB = 3.0              # = water_history.DROP_DB


def water_episodes(series: list, base_p25: float | None = None) -> list[dict]:
    """Các đợt nước mặt ruộng từ chuỗi [[ngày, p50, p25], ...] đã xếp theo ngày. `base_p25`: nền phân vị 25 của chính thửa —
    có thì cảnh phải thấp hơn nền ≥ DROP_DB."""
    out: list[dict] = []
    for d, _p50, p25 in series:
        if p25 is None or p25 >= WATER_DB or (base_p25 is not None and p25 > base_p25 - DROP_DB):
            continue
        dd = date.fromisoformat(d[:10])
        if out and (dd - out[-1]["_end"]).days <= MERGE_GAP_DAYS:
            out[-1]["_end"] = dd
            out[-1]["n_scenes"] += 1
            out[-1]["min_p25_db"] = min(out[-1]["min_p25_db"], round(p25, 2))
        else:
            out.append({"_start": dd, "_end": dd, "n_scenes": 1, "min_p25_db": round(p25, 2)})
    return out


def season_starts(series: list, base_p25: float | None = None) -> list[dict]:
    """Đợt nước bắt đầu một vụ mới (cách đợt trước ≥ NEW_SEASON_GAP_DAYS); đợt sát sau được gộp vào cùng vụ."""
    out: list[dict] = []
    for e in water_episodes(series, base_p25):
        if out and (e["_start"] - out[-1]["_end"]).days < NEW_SEASON_GAP_DAYS:
            out[-1]["_end"] = e["_end"]
            out[-1]["n_scenes"] += e["n_scenes"]
            out[-1]["min_p25_db"] = min(out[-1]["min_p25_db"], e["min_p25_db"])
        else:
            out.append(dict(e))
    return [{"start": e["_start"].isoformat(), "end": e["_end"].isoformat(), "n_scenes": e["n_scenes"],
             "min_p25_db": e["min_p25_db"]} for e in out]


def _median_gap(days: list[date]) -> float | None:
    if len(days) < 2:
        return None
    return float(statistics.median((b - a).days for a, b in zip(days, days[1:])))


def _max_gap(days: list[date]) -> int | None:
    if len(days) < 2:
        return None
    return max((b - a).days for a, b in zip(days, days[1:]))


def build(r: dict, crop_pct: float | None) -> dict | None:
    """Lịch vụ của thửa từ kết quả lịch sử nước `r`. None khi không phải ruộng (WorldCover < 50% trồng trọt), là đô thị /
    dưới tán cây (radar không thấy mặt nước), hoặc chuỗi quá ngắn."""
    if not r.get("available") or r.get("urban") or r.get("canopy") or r.get("water_surface"):
        return None
    if crop_pct is None or crop_pct < CROP_MIN_PCT:
        return None
    series = r.get("series") or []
    if len(series) < 20:
        return None
    base_p25 = (r.get("baseline_db") or {}).get("p25")
    if base_p25 is not None and base_p25 < WATER_DB:
        return None                     # nền đã tối như nước — không tách được lần cho nước mới
    starts = season_starts(series, base_p25)
    first, last = date.fromisoformat(series[0][0][:10]), date.fromisoformat(series[-1][0][:10])
    by_year: dict[int, list[date]] = {}
    for d, *_ in series:
        dd = date.fromisoformat(d[:10])
        by_year.setdefault(dd.year, []).append(dd)
    years = []
    for y in sorted(by_year):
        s_y = [s["start"] for s in starts if int(s["start"][:4]) == y]
        gap, hole = _median_gap(by_year[y]), _max_gap(by_year[y])
        partial = (y == first.year and first > date(y, 1, 31)) or (y == last.year and last < date(y, 12, 1))
        years.append({"year": y, "n_starts": len(s_y), "starts": s_y, "n_scenes": len(by_year[y]),
                      "median_gap_days": gap, "max_gap_days": hole,
                      "sparse": bool((gap and gap > SPARSE_GAP_DAYS) or (hole and hole > HOLE_DAYS)), "partial": partial})
    full = [y for y in years if not y["partial"]]
    dense = [y for y in full if not y["sparse"]]
    best = max((y["n_starts"] for y in full), default=0)
    typical = statistics.median([y["n_starts"] for y in dense]) if dense else None
    months = sorted({int(s["start"][5:7]) for s in starts})
    return {
        "rule_v": 1, "crop_pct": round(crop_pct, 1), "seasons": starts, "years": years,
        "max_per_year": best, "typical_per_year": typical, "start_months": months,
        "text": tr(
            f"Radar thấy {len(starts)} lần cho nước đầu vụ từ {first.year}; năm nhiều nhất {best} vụ"
            + (f", năm ảnh dày thường {typical:g} vụ" if typical is not None else "") + ". Đây là CẬN DƯỚI.",
            f"Radar saw {len(starts)} season-start flooding(s) since {first.year}; at most {best} season(s) in a year"
            + (f", typically {typical:g} in well-covered years" if typical is not None else "") + ". This is a LOWER BOUND."),
        "method": tr(
            f"Cảnh có nước mặt ruộng khi phân vị 25 của VV < {WATER_DB:g} dB; cảnh cách nhau ≤ {MERGE_GAP_DAYS} ngày ghép một đợt; "
            f"đợt cách đợt trước ≥ {NEW_SEASON_GAP_DAYS} ngày là đầu vụ mới. Cùng chuỗi radar với lịch sử nước, không đọc thêm ảnh.",
            f"A scene has open field water when the VV 25th percentile < {WATER_DB:g} dB; scenes ≤ {MERGE_GAP_DAYS} days apart merge; "
            f"an episode ≥ {NEW_SEASON_GAP_DAYS} days after the previous one starts a new season. Same radar series as the water "
            "history — no extra images."),
        "awd_note": tr(
            "KHÔNG kiểm được tưới ngập – khô xen kẽ GIỮA vụ: khi lúa khép tán, radar băng C bị thân lá lấn át. Vệ tinh băng L "
            "(NISAR, miễn phí từ 7/2026) mới nhìn được mặt nước dưới lúa — đang ở lộ trình của TerraTwin.",
            "Mid-season alternate wetting and drying CANNOT be verified: once the canopy closes, C-band radar is dominated by "
            "the plants. L-band (NISAR, free since July 2026) can see water under rice — on TerraTwin's roadmap."),
        "limits": tr(
            "Gieo sạ trên ruộng đã rút cạn, hoặc lần cho nước rơi giữa hai lần chụp (6–12 ngày) sẽ bị lọt — \"không thấy\" không "
            "có nghĩa là không trồng. Năm ghi \"ảnh thưa\" (12 ngày một lần chụp, 2022–2025) lọt nhiều nhất. Ở vùng lũ chưa có "
            "đê bao, lũ về cũng có thể bị đếm thành đầu vụ. Là bằng chứng độc lập đi kèm nhật ký đồng ruộng / xác nhận hợp tác "
            "xã, không thay chúng.",
            "Sowing on a drained field, or flooding between two passes (6–12 days), is missed — \"not seen\" does not mean "
            "\"not planted\". Years marked sparse (12-day revisit, 2022–2025) miss the most. In floodplains without full "
            "dykes, flood water may also be counted as a season start. Independent evidence alongside field diaries / "
            "cooperative records, not a replacement."),
    }


def csv_rows(rc: dict) -> list[list]:
    """Bảng xuất CSV cho hồ sơ MRV / hợp tác xã: một dòng mỗi lần cho nước đầu vụ."""
    rows = [["vu_bat_dau", "dot_nuoc_ket_thuc", "so_canh_radar", "p25_thap_nhat_db"]]
    rows += [[s["start"], s["end"], s["n_scenes"], s["min_p25_db"]] for s in rc.get("seasons", [])]
    return rows
