"""PHIẾU KIỂM ĐẤT 30 GIÂY (v1.47.0, 26/12/2026) — luồng 1 của "đánh đúng nỗi đau người mua đất".

Kiểm tin rao (services/listing_check.py) đã trả rất nhiều thứ thật — câu khẳng định đối chiếu số đo, vị trí tin ghi vs thửa,
giá so với 153 291 tin cùng huyện, rủi ro giấy tờ trong chữ tin, độ "nổ" của lời rao, câu nên hỏi người bán — nhưng bày thành
một danh sách dài, người mua phải tự ghép. Phiếu này ghép sẵn, KẾT LUẬN TRƯỚC:

  1. Tín hiệu tổng (KHÔNG phải lời khuyên mua): "Dừng lại — làm rõ trước khi đặt cọc" khi có cờ đỏ; "Cần kiểm thêm" khi chỉ có
     cờ vàng; "Chưa thấy dấu hiệu bất lợi trong phần kiểm được" khi không có cờ nào — luôn kèm ĐỘ PHỦ bằng chứng (bao nhiêu câu
     trong tin kiểm được bằng số đo), để "không thấy gì" không bị đọc thành "an toàn".
  2. Cờ theo 6 mặt (vị trí · ngập · giá · giấy tờ · quy hoạch · lời rao), mỗi cờ một câu lý do + nguồn. Luật cờ CỐ ĐỊNH, công
     khai ở đây — không có trọng số học máy nào chưa qua cổng.
  3. Trả giá có căn cứ: từ phân vị giá RAO đất cùng cỡ cùng huyện (P5…P95). Giá rao cao hơn P75 → mức mở đầu = trung vị, khoảng
     phổ biến P25–P75 (đổi ra tổng tiền khi đọc được diện tích); kèm các cờ trong phiếu làm LÝ DO trả giá. Rẻ hơn P25 → không
     gợi ý trả giá, mà cảnh báo "rẻ bất thường — tìm lý do". Không bịa phần trăm giảm giá cho từng rủi ro (chưa có dữ liệu giao
     dịch để đo) — chỉ nêu sự việc.
"""
from __future__ import annotations

from app.services.reqlang import tr

AREAS = ("place", "flood", "price", "paper", "zoning", "hype")
_AREA_LABEL = {
    "place": ("Vị trí", "Location"), "flood": ("Ngập", "Flooding"), "price": ("Giá", "Price"),
    "paper": ("Giấy tờ", "Paperwork"), "zoning": ("Quy hoạch", "Zoning"), "hype": ("Lời rao", "Ad wording"),
}
_FLOOD_TYPES = ("no_flood", "high_ground")


def _flag(area: str, level: str, title: str, why: str, source: str = "") -> dict:
    return {"area": area, "area_label": tr(*_AREA_LABEL[area]), "level": level, "title": title, "why": why, "source": source}


def _money(v: float) -> str:
    """Giá/m² ('12,5 triệu/m²', '850 nghìn/m²') — đã kèm đơn vị."""
    from app.services import price_ref
    return price_ref.money(v)


def negotiate(price: dict, flags: list[dict]) -> dict | None:
    """Khoảng giá để trả giá từ phân vị giá rao cùng cỡ cùng huyện. None khi không so được giá."""
    if not price or not price.get("available") or not price.get("q"):
        return None
    q = price["q"]                                   # [P5, P10, P25, P50, P75, P90, P95] đồng/m²
    ask, pct = price["ppm2"], price.get("percentile", 50.0)
    area = (price.get("read") or {}).get("area_m2")
    p25, p50, p75 = q[2], q[3], q[4]
    out = {"ask_ppm2": ask, "p25": p25, "p50": p50, "p75": p75, "q": q, "percentile": pct, "area_m2": area,
           "place": price.get("place"), "n": price.get("n"), "band_label": price.get("band_label"),
           "ask_total": ask * area if area else None,
           "range_total": [p25 * area, p75 * area] if area else None,
           "anchor_total": p50 * area if area else None,
           "reasons": [f["title"] for f in flags if f["level"] in ("red", "amber") and f["area"] != "price"][:4]}
    if pct > 75:
        gap = round(100 * (1 - p50 / ask)) if ask else 0
        out["stance"] = "negotiate"
        out["message"] = tr(
            f"Giá rao cao hơn khoảng {round(pct)}% tin cùng loại ở {price.get('place')}. Mức phổ biến {_money(p25)} – {_money(p75)}; "
            f"mở đầu trả giá ở trung vị {_money(p50)} (thấp hơn giá rao ~{gap}%).",
            f"The asking price is higher than about {round(pct)}% of similar listings in {price.get('place')}. Typical range "
            f"{_money(p25)} – {_money(p75)}; open negotiations at the median {_money(p50)} (~{gap}% below the ask).")
    elif pct < 25:
        out["stance"] = "too_cheap"
        out["message"] = tr(
            f"Giá rao THẤP hơn khoảng {round(100 - pct)}% tin cùng loại — đừng vội mừng: tìm lý do trước (ngập, giấy tờ, quy hoạch, "
            "tranh chấp). Các cờ trong phiếu là chỗ bắt đầu.",
            f"The asking price is LOWER than about {round(100 - pct)}% of similar listings — don't celebrate yet: find the reason "
            "first (flooding, papers, zoning, disputes). The flags on this card are where to start.")
    else:
        out["stance"] = "typical"
        out["message"] = tr(
            f"Giá rao nằm trong khoảng phổ biến ({_money(p25)} – {_money(p75)}) ở {price.get('place')} — trả giá dựa vào các cờ "
            "trong phiếu (nếu có), không dựa vào giá khu vực.",
            f"The asking price is within the typical range ({_money(p25)} – {_money(p75)}) in {price.get('place')} — negotiate on "
            "the card's flags (if any), not on area prices.")
    out["note"] = tr("Giá RAO 6–9/2025 (người bán tự đặt), không phải giá giao dịch — dùng để biết mặt bằng, không phải định giá.",
                     "ASKING prices Jun–Sep 2025 (set by sellers), not sale prices — a sense of the market, not a valuation.") \
        + ((" " + price["assumed_note"]) if price.get("assumed_note") else "")
    return out


def build(r: dict) -> dict:
    """Phiếu từ kết quả listing_check.check()."""
    flags: list[dict] = []
    claims = r.get("claims") or []
    # 1 · vị trí
    for c in claims:
        if c.get("type") == "location":
            if c.get("verdict") == "contradicted":
                flags.append(_flag("place", "red", tr("Địa danh trong tin KHÔNG khớp vị trí thửa", "The listing's place name does NOT match the plot"),
                                   c.get("evidence", ""), c.get("source", "")))
            elif c.get("verdict") == "consistent":
                # rà mã PR #142: chỉ là huyện/tỉnh tin ghi CHỨA điểm đang kiểm — không chứng minh đúng mảnh đất được rao
                flags.append(_flag("place", "green", tr("Huyện/tỉnh tin ghi khớp vị trí điểm đang kiểm", "The district/province in the listing contains this point"),
                                   c.get("evidence", "") + " " + tr("(Chưa chứng minh đây đúng là mảnh được rao — đối chiếu sổ đỏ / đi xem đất.)",
                                                                    "(Not proof this is the advertised parcel — check the certificate / visit the site.)"),
                                   c.get("source", "")))
            else:
                flags.append(_flag("place", "amber", tr("Chưa xác nhận được vị trí tin ghi", "The listing's location couldn't be confirmed"),
                                   c.get("evidence", ""), c.get("source", "")))
    # 2 · ngập
    fl = [c for c in claims if c.get("type") in _FLOOD_TYPES]
    if any(c["verdict"] == "contradicted" for c in fl):
        c = next(c for c in fl if c["verdict"] == "contradicted")
        flags.append(_flag("flood", "red", tr(f"Tin ghi “{c.get('sentence', '')[:60]}” — số đo nói KHÁC", f"The listing says “{c.get('sentence', '')[:60]}” — the data says OTHERWISE"),
                           c.get("evidence", ""), c.get("source", "")))
    elif fl and all(c["verdict"] == "consistent" for c in fl):
        flags.append(_flag("flood", "green", tr("Câu về ngập khớp với số đo radar", "The flooding claim matches the radar"),
                           fl[0].get("evidence", ""), fl[0].get("source", "")))
    elif fl or r.get("needs_water"):
        c = fl[0] if fl else {}
        flags.append(_flag("flood", "amber", tr("Chưa kiểm được chuyện ngập", "Flooding not verified yet"),
                           c.get("evidence") or tr("Cần đọc lịch sử nước radar của thửa.", "The plot's radar water history needs reading."),
                           c.get("source", "")))
    for c in claims:                                 # câu khác (gần sông, nước ngọt, mặt tiền…) bị số đo bác
        if c.get("verdict") == "contradicted" and c.get("type") not in _FLOOD_TYPES and c.get("type") != "location":
            flags.append(_flag("flood" if c.get("type") in ("near_river", "fresh_water", "near_sea") else "place", "red",
                               tr(f"“{c.get('sentence', '')[:60]}” trái với số đo", f"“{c.get('sentence', '')[:60]}” contradicts the data"),
                               c.get("evidence", ""), c.get("source", "")))
    # 3 · giá
    p = r.get("price") or {}
    if p.get("available"):
        v = p.get("verdict")
        if v == "very_low":
            lvl = "red" if p.get("linked") else "amber"
            flags.append(_flag("price", lvl, tr("Giá rẻ bất thường so với khu vực", "Unusually cheap for the area"),
                               p.get("message", "") + ((" " + tr("Có thể vì: ", "Possibly because: ") + "; ".join(p["linked"])) if p.get("linked") else ""),
                               p.get("source", "")))
        elif v == "very_high":
            flags.append(_flag("price", "amber", tr("Giá rao cao hơn hầu hết tin cùng loại", "Asking price above most similar listings"),
                               p.get("message", ""), p.get("source", "")))
        elif v == "low":
            flags.append(_flag("price", "amber", tr("Giá thấp hơn mặt bằng khu vực — tìm lý do", "Below the local range — find out why"),
                               p.get("message", ""), p.get("source", "")))
        elif v == "high":
            flags.append(_flag("price", "amber", tr("Giá cao hơn mặt bằng — có cơ sở trả giá", "Above the local range — grounds to negotiate"),
                               p.get("message", ""), p.get("source", "")))
        elif v == "typical":
            flags.append(_flag("price", "green", tr("Giá rao trong mặt bằng khu vực", "Asking price within the local range"),
                               p.get("message", ""), p.get("source", "")))
    # 4 · giấy tờ
    paper = (r.get("paper") or {}).get("items") or []
    for it in paper:
        if it["id"] in ("quy_hoach", "nong_nghiep"):
            continue
        lvl = ("red" if it.get("severity") == "high" else "amber" if it.get("severity") == "medium"
               else "amber" if it["id"] == "ep_coc" else None)     # rà mã PR #142: giục đặt cọc không được lọt khỏi phiếu
        if lvl:
            q = (it.get("quotes") or [""])[0]
            flags.append(_flag("paper", lvl, it["label"], (f"“{q}” — " if q else "") + it.get("why", ""), tr("chữ trong tin", "listing text")))
    # 5 · quy hoạch
    zp = [it for it in paper if it["id"] in ("quy_hoach", "nong_nghiep", "gop_von")]
    if zp or any(c.get("type") == "residential" and c.get("verdict") == "insufficient" for c in claims):
        why = (zp[0].get("why", "") if zp else tr("Loại đất pháp lý chỉ có trên sổ và bản đồ quy hoạch — vệ tinh không kiểm được.",
                                                     "The legal land category is only on the certificate and zoning map — satellites can't check it."))
        portal = (r.get("zoning") or {}).get("name")
        flags.append(_flag("zoning", "amber", tr("Phải tra quy hoạch trước khi cọc", "Check zoning before any deposit"),
                           why + (tr(f" Tra tại: {portal}.", f" Check at: {portal}.") if portal else ""), tr("cổng quy hoạch tỉnh", "provincial zoning portal")))
    reuse = ((r.get("fingerprint") or {}).get("reuse") or [])
    if reuse:
        far = reuse[0]
        flags.append(_flag("place", "red", tr("Cùng bài rao đã được kiểm cho mảnh đất ở nơi khác", "The same ad was checked for land elsewhere"),
                           tr(f"Nội dung giống {round(far.get('similarity', 0) * 100)}% một tin đã kiểm ở {far.get('province', '?')} — có thể tin chép / "
                              "đăng cho nhiều mảnh.", f"Content {round(far.get('similarity', 0) * 100)}% similar to an ad checked in "
                              f"{far.get('province', '?')} — possibly copied / posted for several plots."), tr("dấu vân tay tin rao", "listing fingerprint")))
    # 6 · lời rao
    h = r.get("hype") or {}
    if h.get("level") == "high":
        flags.append(_flag("hype", "amber", tr("Lời rao giục giã, cường điệu", "Pushy, exaggerated ad wording"), h.get("message", ""),
                           tr("từ điển lời rao", "ad-wording lexicon")))
    rank = {"red": 0, "amber": 1, "green": 2}
    flags.sort(key=lambda f: (rank[f["level"]], AREAS.index(f["area"])))
    n_red = sum(f["level"] == "red" for f in flags)
    n_amber = sum(f["level"] == "amber" for f in flags)
    cnt = r.get("counts") or {}
    checked = cnt.get("consistent", 0) + cnt.get("contradicted", 0)
    total = checked + cnt.get("insufficient", 0)
    coverage = {"checked": checked, "total": total, "pct": round(100 * checked / total) if total else None}
    if n_red:
        signal, title = "stop", tr("Dừng lại — làm rõ trước khi đặt cọc", "Stop — clarify before any deposit")
    elif n_amber:
        signal, title = "check", tr("Cần kiểm thêm trước khi quyết", "Check more before deciding")
    else:
        signal, title = "clear", tr("Chưa thấy dấu hiệu bất lợi trong phần kiểm được", "No adverse sign in what could be checked")
    sub = tr(f"{n_red} cờ đỏ · {n_amber} cờ vàng · kiểm được bằng số đo {checked}/{total} câu trong tin",
             f"{n_red} red · {n_amber} amber · {checked}/{total} listing claims checked against data") if total else \
        tr(f"{n_red} cờ đỏ · {n_amber} cờ vàng · tin không có câu nào kiểm được bằng số đo", f"{n_red} red · {n_amber} amber · no checkable claims in the listing")
    return {
        "signal": signal, "title": title, "subtitle": sub, "flags": flags, "coverage": coverage,
        "negotiate": negotiate(p, flags),
        "questions": [q["q"] for q in ((r.get("questions") or {}).get("questions") or [])[:3] if q.get("q")],
        "steps": [s["text"] for s in ((r.get("buy_steps") or {}).get("steps") or [])[:3] if s.get("text")],
        "note": tr("Phiếu gom kết quả đối chiếu số đo — KHÔNG phải lời khuyên mua hay kết luận pháp lý về người bán.",
                   "The card summarises data checks — NOT buying advice or a legal finding about the seller."),
    }
