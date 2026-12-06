"""GÓI SẴN SÀNG THIÊN TAI — dùng được khi MẤT SÓNG (6/12/2026).

Chủ dự án: người vùng cao hay gặp sạt lở, lũ quét không lường trước; chỉ có điện thoại, nhiều lúc không sóng. Sự thật phải
nói: khi mất sóng HOÀN TOÀN, không phần mềm nào nhận được cảnh báo MỚI. Điều làm được: lúc CÒN sóng (vài KB, 2G cũng tải
được) điện thoại cất sẵn một gói nhỏ; mất mạng thì trang offline của ứng dụng tự hiện gói này. Gói gồm:
  · CHỖ ĐẤT CAO GẦN NHẤT (services/high_ground.py) — địa hình không đổi, KHÔNG bao giờ cũ: phần giá trị nhất khi mất sóng
  · nguy cơ 7 ngày tới ĐỌC LẦN CUỐI (bộ quét đang dùng) — luôn kèm giờ đọc + hạn; giao diện ghi rõ là bản cũ, có thể đã đổi
  · địa hình + số đợt sạt lở / lũ 10 năm tại đúng chỗ (Sổ tay thửa)
  · dấu hiệu tự nhận biết sạt lở, lũ quét theo khuyến cáo phòng chống thiên tai phổ biến + số khẩn cấp
Chỉ ghép dịch vụ đã có — không mô hình mới. KHÔNG thay lệnh sơ tán của chính quyền.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.reqlang import tr


def _signs() -> dict:
    return {
        "landslide": [
            tr("Mặt đất, sườn đồi, tường nhà có vết nứt mới hoặc vết nứt to ra", "New cracks, or widening cracks, in the ground, hillside or house walls"),
            tr("Cây cối, cột điện, hàng rào bị nghiêng", "Trees, power poles or fences starting to tilt"),
            tr("Đất đá lăn, rơi từ sườn dốc", "Soil and rocks rolling or falling from the slope"),
            tr("Nước đục bất thường chảy ra từ chân dốc", "Unusually muddy water seeping from the foot of the slope"),
            tr("Nghe tiếng nứt, tiếng gầm lạ trong lòng đất", "Strange cracking or rumbling sounds from the ground"),
        ],
        "flash_flood": [
            tr("Mưa to kéo dài nhiều giờ ở vùng thượng nguồn", "Heavy rain for many hours upstream"),
            tr("Nước sông suối dâng nhanh, đục ngầu, cuốn theo cành cây, rác", "Rivers and streams rising fast, turning muddy, carrying branches and debris"),
            tr("Nghe tiếng ầm ầm từ phía thượng nguồn", "A roaring sound from upstream"),
            tr("Nước suối đột ngột cạn bất thường giữa lúc mưa to (có thể bị chặn phía trên, sắp vỡ)", "A stream suddenly drops during heavy rain (it may be blocked upstream and about to burst)"),
        ],
        "do": [
            tr("Rời ngay chân dốc, ven suối; đi lên chỗ cao theo hướng vuông góc với dòng chảy, không đi dọc lòng suối", "Leave the foot of slopes and stream banks now; go up to high ground across the flow, never along the stream bed"),
            tr("Không vượt suối, ngầm tràn khi nước đang lên", "Do not cross streams or flooded fords while the water is rising"),
            tr("Báo ngay cho thôn bản, hàng xóm; làm theo lệnh sơ tán của chính quyền", "Alert the village and neighbours at once; follow the authorities' evacuation orders"),
        ],
    }


def _emergency() -> list[dict]:
    return [{"number": "112", "label": tr("Tìm kiếm cứu nạn", "Search and rescue")},
            {"number": "114", "label": tr("Cứu hoả, cứu nạn cứu hộ", "Fire and rescue")},
            {"number": "115", "label": tr("Cấp cứu y tế", "Medical emergency")}]


def build(lat: float, lon: float, refresh_url: str | None = None) -> dict:
    from app.schemas import Location
    from app.services import hazard, high_ground, jobs, passport, region, scan
    reg = region.classify(lat, lon)
    if not reg.get("serviceable", True):
        return {"available": False, "message": reg.get("note") or tr("Ngoài phạm vi phục vụ.", "Out of service area.")}
    sc, hg, pp = jobs.gather([lambda: scan.scan(Location(lat=lat, lon=lon)),
                              lambda: high_ground.find(lat, lon, 3.0),
                              lambda: passport.build(lat, lon)], timeout=90)
    now = datetime.now(timezone.utc)
    hazards = []
    if sc is not None:
        hazards = [{"id": m.id, "name": m.name, "risk_level": m.risk_level, "headline": m.headline,
                    "recommendation": m.recommendation, "measured": bool(m.is_real)}
                   for m in sc.modules if m.id in hazard.IDS and getattr(m, "status", "ok") == "ok"]
    terr = (pp or {}).get("terrain") if pp and pp.get("available") else None
    hist = (pp or {}).get("history") if pp and pp.get("available") else None
    out = {
        "available": True,
        "lat": round(lat, 5), "lon": round(lon, 5),
        "generated_at": now.isoformat(timespec="seconds"),
        # dự báo chỉ có nghĩa trong cửa sổ 7 ngày — sau mốc này giao diện ghi "HẾT HẠN, đừng dựa vào"
        "forecast_valid_until": (now + timedelta(days=7)).isoformat(timespec="seconds"),
        "hazards": hazards,
        "high_ground": ({k: hg.get(k) for k in ("found", "text", "caveat", "target", "dist_m", "rise_m", "radius_m")}
                        if hg and hg.get("available") else None),
        "terrain": ({"elevation_m": terr.get("elevation_m"), "slope_deg": terr.get("slope_deg"),
                     "lower_than_pct": terr.get("lower_than_pct"), "meaning": terr.get("meaning")} if terr else None),
        "history_10y": ({k: (v or {}).get("events") for k, v in hist.items()} if hist else None),
        "signs": _signs(),
        "emergency": _emergency(),
        "note": tr("Gói lưu trên điện thoại để xem khi mất sóng. Chỗ đất cao và địa hình không đổi; nguy cơ 7 ngày tới là bản đọc lúc "
                   "còn sóng — có thể đã khác. Không thay lệnh sơ tán của chính quyền.",
                   "Stored on the phone for use without signal. Higher ground and terrain do not change; the 7-day risk is the copy "
                   "read while online — it may have changed. Not a substitute for official evacuation orders."),
    }
    if refresh_url:
        # 6/12/2026 — PHIẾU IN DÁN TƯỜNG cho nhà không có điện thoại thông minh: QR in trên phiếu → ai có sóng quét là tải gói mới.
        from app.routes_dossier import _qr_data_uri
        out["refresh_url"], out["qr"] = refresh_url, _qr_data_uri(refresh_url)
    return out
