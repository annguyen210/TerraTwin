"""VIỆC ĐỒNG 7 NGÀY TỚI CỦA THỬA (24/12/2026, NGUOI_DUNG_MUON_GI.md mục 5: "app nhắc tôi việc cần làm tuần này").

"Kế hoạch thửa" (advisor.py) biến CẢNH BÁO thành việc có ngày. Nông hộ còn hỏi việc THƯỜNG NGÀY: hôm nào phun thuốc được,
hôm nào đừng bón phân, có cần gặt trước cơn mưa lớn, có phải tưới. Ở đây đọc dự báo 7 ngày THẬT của đúng thửa (Open-Meteo,
MET Norway dự phòng — realdata.weather_7d) và áp vài QUY TẮC CANH TÁC THÔNG DỤNG, ghi rõ từng ngưỡng:

  · Phun thuốc: KHÔNG nếu hôm đó hoặc hôm sau mưa ≥ 5 mm (thuốc bị rửa trôi trước khi ngấm — nhãn thuốc BVTV thường dặn
    không phun khi sắp mưa); ngày nắng ≥ 35 °C thì chỉ phun sáng sớm / chiều mát (thuốc bay hơi, dễ cháy lá).
  · Bón phân: KHÔNG nếu 2 ngày tới (kể cả hôm đó) mưa cộng dồn ≥ 20 mm (phân, nhất là đạm, bị rửa trôi).
  · Gặt / thu hoạch: nếu 3 ngày tới có ngày mưa ≥ 50 mm → nhắc thu hoạch TRƯỚC ngày đó (cây đã chín).
  · Tưới: nếu 3 ngày tới mưa cộng dồn trừ bốc thoát hơi (ET0) < −12 mm → đất thiếu nước, nên tưới (nếu không phải ruộng ngập).

KHÔNG có gió trong nguồn dự báo đang dùng → câu nói rõ "chưa xét gió" (gió mạnh cũng làm thuốc bay dạt). Đây là GỢI Ý theo
quy tắc chung, không thay hướng dẫn trên nhãn thuốc hay cán bộ khuyến nông.
"""
from __future__ import annotations

from datetime import date

from app.services.reqlang import cur_lang, tr

SPRAY_RAIN_MM = 5.0
HOT_C = 35.0
FERT_RAIN_2D_MM = 20.0
HARVEST_RAIN_MM = 50.0
IRRIGATE_BALANCE_MM = -12.0

_WD_VI = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
_WD_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _wd(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return (_WD_EN if cur_lang() == "en" else _WD_VI)[d.weekday()] + f" {d.day}/{d.month}"


def _p(r: dict) -> float:
    return float(r.get("precip") or 0.0)


def _known(r: dict | None, k: str) -> float | None:
    """Số của ô k, None nếu ngoài dự báo hoặc nguồn không có (cờ "missing" của realdata) — KHÔNG coi thiếu là 0 (rà mã PR #124)."""
    if r is None or k in (r.get("missing") or []) or r.get(k) is None:
        return None
    return float(r[k])


def plan(rows: list[dict] | None) -> dict:
    """rows: [{date, precip, et0, tmax, source}] 7 ngày (realdata.weather_7d). Trả {available, days[], summary[], rules, note}."""
    rows = [r for r in (rows or []) if r.get("date")]
    if len(rows) < 3:
        return {"available": False, "message": tr("Chưa lấy được dự báo 7 ngày cho thửa này — thử lại sau ít phút.",
                                                  "Could not get the 7-day forecast for this plot — try again in a few minutes.")}
    days = []
    for i, r in enumerate(rows):
        p = _known(r, "precip")
        nxt = _known(rows[i + 1] if i + 1 < len(rows) else None, "precip")   # ngày cuối: hôm sau ngoài dự báo → chưa rõ
        tmax = _known(r, "tmax")
        rain_known = max(p or 0.0, nxt or 0.0)
        if rain_known >= SPRAY_RAIN_MM:
            spray, spray_why = "avoid", tr(f"mưa {rain_known:.0f} mm {'hôm nay' if (p or 0) >= SPRAY_RAIN_MM else 'hôm sau'} — thuốc bị rửa trôi",
                                           f"{rain_known:.0f} mm rain {'today' if (p or 0) >= SPRAY_RAIN_MM else 'tomorrow'} — spray would wash off")
        elif p is None or nxt is None:
            spray, spray_why = "unknown", tr("chưa có dự báo mưa " + ("hôm nay" if p is None else "hôm sau") + " — chưa nói được",
                                             "no rain forecast for " + ("today" if p is None else "tomorrow") + " — can't tell")
        elif tmax is not None and tmax >= HOT_C:
            spray, spray_why = "cool", tr(f"nắng {tmax:.0f} °C — chỉ phun sáng sớm / chiều mát", f"{tmax:.0f} °C — spray only early morning / late afternoon")
        else:
            spray, spray_why = "ok", tr("khô, không quá nóng", "dry, not too hot")
        two = (p or 0.0) + (nxt or 0.0)
        if two >= FERT_RAIN_2D_MM:
            fert, fert_why = "avoid", tr(f"2 ngày mưa {two:.0f} mm — phân bị rửa trôi", f"{two:.0f} mm rain over 2 days — fertiliser washes off")
        elif p is None or nxt is None:
            fert, fert_why = "unknown", tr("thiếu dự báo mưa 2 ngày — chưa nói được", "2-day rain forecast incomplete — can't tell")
        else:
            fert, fert_why = "ok", tr("mưa ít", "little rain")
        # Tưới: cần ĐỦ 3 ngày có cả mưa lẫn bốc thoát hơi (cửa sổ cụt ở cuối dự báo hay ô thiếu → không kết luận)
        win = rows[i:i + 3]
        vals = [(_known(x, "precip"), _known(x, "et0")) for x in win]
        irrigate = (sum(a - b for a, b in vals) < IRRIGATE_BALANCE_MM) if len(win) == 3 and all(a is not None and b is not None for a, b in vals) else None
        days.append({
            "date": r["date"][:10], "label": _wd(r["date"]), "precip_mm": None if p is None else round(p, 1),
            "tmax_c": None if tmax is None else round(tmax, 1),
            "spray": spray, "spray_why": spray_why, "fertilize": fert, "fertilize_why": fert_why, "irrigate": irrigate,
        })
    summary: list[str] = []
    if len(days) < 7:
        summary.append(tr(f"Dự báo chỉ có {len(days)} ngày (nguồn dự phòng) — lời khuyên dưới đây chỉ phủ {len(days)} ngày đó.",
                          f"The forecast has only {len(days)} days (fallback source) — the advice below covers those {len(days)} days only."))
    heavy = next((d for d in days[:3] if (d["precip_mm"] or 0) >= HARVEST_RAIN_MM), None)
    if heavy:
        summary.append(tr(f"{heavy['label']} mưa {heavy['precip_mm']:.0f} mm — lúa/màu đã chín thì gặt, thu hoạch TRƯỚC ngày đó; khơi thông rãnh thoát nước.",
                          f"{heavy['label']}: {heavy['precip_mm']:.0f} mm rain — harvest ripe crops BEFORE that day; clear the drains."))
    ok_spray = [d["label"] for d in days if d["spray"] == "ok"]
    summary.append(tr(f"Ngày phun thuốc được: {', '.join(ok_spray)}." if ok_spray else "7 ngày tới không có ngày khô ráo hẳn để phun thuốc — hoãn nếu chưa gấp.",
                      f"Days you can spray: {', '.join(ok_spray)}." if ok_spray else "No fully dry day to spray in the next 7 days — postpone if not urgent."))
    no_fert = [d["label"] for d in days if d["fertilize"] == "avoid"]
    if no_fert:
        summary.append(tr(f"Đừng bón phân: {', '.join(no_fert)} (mưa sẽ rửa trôi).", f"Don't fertilise: {', '.join(no_fert)} (rain washes it off)."))
    dry = [d["label"] for d in days if d["irrigate"]]
    if dry:
        summary.append(tr(f"Đất thiếu nước quanh {', '.join(dry[:3])} — vườn, màu nên tưới (ruộng lúa giữ mực nước).",
                          f"Soil short of water around {', '.join(dry[:3])} — water gardens and vegetables (keep paddy water level)."))
    return {
        "available": True, "n_days": len(days), "days": days, "summary": summary,
        "source": rows[0].get("source"),
        "rules": {"spray_rain_mm": SPRAY_RAIN_MM, "hot_c": HOT_C, "fertilize_rain_2d_mm": FERT_RAIN_2D_MM,
                  "harvest_rain_mm": HARVEST_RAIN_MM, "irrigate_balance_mm": IRRIGATE_BALANCE_MM},
        "note": tr("Gợi ý theo quy tắc canh tác thông dụng trên dự báo 7 ngày của đúng thửa — CHƯA xét gió (nguồn dự báo không có). "
                   "Luôn làm theo hướng dẫn trên nhãn thuốc và cán bộ khuyến nông.",
                   "Suggestions from common farming rules applied to this plot's 7-day forecast — wind NOT considered (the forecast "
                   "source lacks it). Always follow the product label and your extension officer."),
    }
