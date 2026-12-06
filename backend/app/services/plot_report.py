"""BÁO CÁO THẨM ĐỊNH THỬA ĐẤT cho ngân hàng, bảo hiểm (6/12/2026).

Ngân hàng cần MỘT tài liệu để đưa vào hồ sơ tín dụng / bảo hiểm: thửa này là gì, từng ngập chưa, cao hay thấp, xa sông
biển bao nhiêu, mười năm hiểm hoạ ra sao — mỗi con số ghi NGUỒN và cách đo. Báo cáo chỉ GHÉP dịch vụ đã có và đã kiểm
định (không mô hình mới, không chấm điểm tổng, không định giá):
  · batch.appraise   — loại đất thật, mức rủi ro hiện tại, TerraScore 7 ngày tới, lịch sử 10 năm (như Thẩm định hàng loạt)
  · plot_compare.one — 13 số đo của trang So sánh (lịch sử nước radar, cao độ, độ dốc, sông, biển, mặn, 10 năm hiểm hoạ)
  · listing_check._water — lịch sử nước radar + chỉ số ngập đo thật (khoảng tin cậy 95%) khi đã đọc
Mã vân tay = SHA-256 của nội dung báo cáo (JSON chuẩn hoá) — để đối chiếu bản in với bản trên web; KHÔNG phải chữ ký số
(bản có chữ ký = Hồ sơ đất số).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.services.reqlang import tr


def _caveats() -> list[str]:
    return [
        tr("Báo cáo tổng hợp dữ liệu đo từ nguồn mở; KHÔNG phải số liệu ngập chính thức, KHÔNG xác nhận pháp lý thửa đất "
           "(loại đất pháp lý, quy hoạch, chủ sở hữu chỉ có trên giấy chứng nhận và ở cơ quan đăng ký đất đai), KHÔNG phải định giá.",
           "A summary of measured open data; NOT official flood data, NOT a legal confirmation of the plot (legal land type, "
           "zoning and ownership exist only on the certificate and at the land registry), NOT a valuation."),
        tr("Radar Sentinel-1 chụp lại 6–12 ngày một lần: đợt ngập ngắn có thể lọt, nên số đợt nước là CẬN DƯỚI. Thửa giữa "
           "nhà cửa hoặc dưới tán cây dày thì radar không thấy ngập — báo cáo ghi rõ khi gặp.",
           "Sentinel-1 radar revisits every 6–12 days: short floods can be missed, so water events are a LOWER BOUND. Under "
           "buildings or dense canopy radar cannot see floods — the report says so when it happens."),
        tr("\"Điểm 7 ngày tới\" là thời tiết sắp tới, không phải lịch sử. Lịch sử nằm ở các cột 10 năm và lịch sử nước radar.",
           "\"Score, next 7 days\" is the coming weather, not history. History is in the 10-year rows and the radar water history."),
        tr("Muốn bản có CHỮ KÝ SỐ, ai cũng tự kiểm được và không sửa được: phát hành Hồ sơ đất số cho thửa này.",
           "For a DIGITALLY SIGNED version anyone can verify and nobody can alter: issue a Land Dossier for this plot."),
    ]


def build(lat: float, lon: float, report_url: str | None = None) -> dict:
    from app.services import batch, jobs, listing_check, plot_compare, region
    reg = region.classify(lat, lon)
    if not reg.get("serviceable", True):
        return {"available": False, "message": reg.get("note") or tr("Ngoài phạm vi phục vụ.", "Out of service area.")}
    appraisal, col, water = jobs.gather([
        lambda: batch.appraise({"ref": f"{lat:.5f}, {lon:.5f}", "lat": lat, "lon": lon, "area_ha": None}),
        lambda: plot_compare.one(lat, lon),
        lambda: listing_check._water(lat, lon)], timeout=120)
    col = col or {}
    measurements = [{"key": k, "label": tr(vi, en), "unit": unit, "value": col.get(k), "source": src}
                    for k, vi, en, unit, _better, src in plot_compare.ROWS]
    annual = (water or {}).get("annual") if water else None
    events = [{"start": e.get("start"), "end": e.get("end"), "season": e.get("season")}
              for e in ((water or {}).get("events") or [])][-12:]
    content = {
        "lat": round(lat, 6), "lon": round(lon, 6),
        "appraisal": {k: (appraisal or {}).get(k) for k in ("land_group", "land_label", "risk_level", "score", "grade",
                                                             "drivers", "history_10y", "real_data_ratio", "error")},
        "measurements": measurements,
        "water": ({"scenes": water.get("n_scenes"), "first": water.get("first"), "last": water.get("last"),
                   "events": events, "annual": annual} if water else None),
    }
    canon = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    out = {
        "available": True,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fingerprint": hashlib.sha256(canon.encode("utf-8")).hexdigest(),
        **content,
        "caveats": _caveats(),
        "method": tr("Ghép dịch vụ đã kiểm định của TerraTwin (cùng nguồn với Hồ sơ đất số, Thẩm định hàng loạt, So sánh). "
                     "Không chấm điểm tổng, không khuyên vay hay không vay.",
                     "Combines TerraTwin's validated services (same sources as the Land Dossier, Batch appraisal and Compare). "
                     "No overall score, no lending advice."),
    }
    if report_url:
        from app.routes_dossier import _qr_data_uri
        out["url"], out["qr"] = report_url, _qr_data_uri(report_url)
    return out
