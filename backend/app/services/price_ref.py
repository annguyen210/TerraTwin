"""GIÁ NÀY CÓ HỢP LÝ KHÔNG? (v1.29.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có")

Đọc giá + diện tích trong chữ tin rao, đổi ra giá/m², đặt cạnh phân bố GIÁ RAO đất cùng cỡ ở cùng huyện (bảng
data/price_reference.json, dựng bằng ops/price_reference.py từ 153 291 tin đất thật đăng 6–9/2025). Giá thấp bất thường
được nối với chính những gì TerraTwin đo được cho thửa đó (radar bác câu "không ngập", rủi ro giấy tờ trong chữ tin —
services/listing_check.py) — đó là chỗ khác biệt: trang rao bán cho xem giá, TerraTwin cho xem giá CẠNH lý do có thể khiến
nó rẻ.

Thận trọng:
  · Giá rao ≠ giá giao dịch ≠ bảng giá Nhà nước; tin 2025, giá có thể đã đổi.
  · Đọc số bằng LUẬT, trả đúng cụm đã đọc ("2,5 tỷ", "120 m²") để người dùng thấy máy đọc gì; không đọc được thì không so.
  · Không đọc "sào"/"công" (mỗi vùng một cỡ) — không đoán.
  · Nhóm < 20 tin thì lên cấp tỉnh; tỉnh cũng thiếu thì nói "chưa đủ tin để so".
"""
from __future__ import annotations

import json
import math
import os
import re
from functools import lru_cache

from app.services.reqlang import cur_lang, tr

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "price_reference.json")
BAND_LABEL = {"nho": ("lô ≤ 1.000 m²", "plots ≤ 1,000 m²"), "lon": ("đất > 1.000 m² (vườn, rẫy)", "land > 1,000 m² (gardens, farms)")}

_W = r"(?![\wÀ-ỹ])"                                            # hết từ (kể cả chữ có dấu)
_NUM = r"(\d{1,3}(?:[.,]\d{3}){2,}|\d+(?:[.,]\d+)?)"
_TRIEU = r"(?:triệu|trieu|tr|củ|cu)"
_PPM2 = re.compile(_NUM + r"\s*(tỷ|tỉ|ty|triệu|trieu|tr|củ|cu|nghìn|ngàn|nghin|ngan|k)\s*/\s*"
                   r"(?:m2|m²|m\s*vuông|mét\s*vuông|met\s*vuong|mét|met|m)" + _W, re.I)
# "2 tỷ", "2,5 tỷ", "2 tỷ 5" (= 2,5 tỷ), "2 tỷ 500" / "2 tỷ 500 triệu" (= 2,5 tỷ); số đuôi không được là diện tích/kích thước
_TY = re.compile(_NUM + r"\s*(?:tỷ|tỉ|ty)" + _W +
                 r"(?:\s*(\d{1,3})(?!\d)(?!\s*(?:m2|m²|m\b|ha\b|x|×|km|%|mét|met|tầng|phòng))(?:\s*(" + _TRIEU + r")" + _W + r")?)?", re.I)
_TR = re.compile(_NUM + r"\s*" + _TRIEU + _W, re.I)
_VND = re.compile(r"(\d{1,3}(?:[.,]\d{3}){2,})\s*(?:đ|đồng|dong|vnd|vnđ)" + _W, re.I)
_M2 = re.compile(r"(?<![/\d.,])" + _NUM + r"\s*(?:m2|m²|m\s*vuông|mét\s*vuông|met\s*vuong)" + _W, re.I)
_HA = re.compile(r"(?<![/\d.,])" + _NUM + r"\s*(?:ha|hecta|héc\s*ta|hec\s*ta)" + _W, re.I)
_DIM = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d+)?)\s*m?\s*[x×]\s*(\d{1,3}(?:[.,]\d+)?)\s*m?" + _W, re.I)
_PART = re.compile(r"(?:thổ\s*cư|tho\s*cu|\btc|đất\s*ở|dat\s*o|\bont|\bodt|xây\s*dựng|xay\s*dung)\s*:?\s*$", re.I)
_RENT = re.compile(r"^\s*/\s*(?:tháng|thang|năm|nam)", re.I)
_NEAR_GIA = re.compile(r"(?:giá|gia)\s*(?:bán|ban|chỉ|chi|chỉ còn|:)?\s*$", re.I)
_UNIT = {"tỷ": 1e9, "tỉ": 1e9, "ty": 1e9, "triệu": 1e6, "trieu": 1e6, "tr": 1e6, "củ": 1e6, "cu": 1e6,
         "nghìn": 1e3, "ngàn": 1e3, "nghin": 1e3, "ngan": 1e3, "k": 1e3}


def _num(s: str, thousands_ok: bool) -> float:
    """'2,5' → 2.5; '1.200.000.000' → 1200000000; '2.500' (trước triệu) → 2500. Một dấu + đúng 3 chữ số chỉ là hàng nghìn
    khi `thousands_ok`; trước 'tỷ' luôn là thập phân ('1,250 tỷ' = 1,25 tỷ)."""
    seps = re.findall(r"[.,]", s)
    if len(seps) >= 2:
        return float(re.sub(r"[.,]", "", s))
    if len(seps) == 1:
        a, b = re.split(r"[.,]", s)
        return float(a + b) if thousands_ok and len(b) == 3 else float(f"{a}.{b}")
    return float(s)


def _total(x: re.Match, kind: str) -> float:
    if kind == "ty":
        v = _num(x.group(1), thousands_ok=False) * 1e9
        tail = x.group(2)
        # "2 tỷ 5" → +500 triệu; "2 tỷ 50" / "2 tỷ 500" → +50 / +500 triệu; có chữ "triệu" thì luôn là triệu:
        # "2 tỷ 5 triệu" = 2,005 tỷ (rà mã PR #112)
        if tail:
            v += float(tail) * (1e8 if len(tail) == 1 and not x.group(3) else 1e6)
        return v
    return _num(x.group(1), thousands_ok=True) * (1e6 if kind == "tr" else 1)


def parse(text: str) -> dict:
    """{price_vnd, price_said, area_m2, area_said, ppm2, ppm2_said} — None khi không đọc được. Chỉ đọc 5 000 ký tự đầu."""
    t = (text or "")[:5000]
    out: dict = {"price_vnd": None, "price_said": None, "area_m2": None, "area_said": None, "ppm2": None, "ppm2_said": None}
    # giá thuê theo m² ("5tr/m2/tháng") không phải giá bán (rà mã PR #112) — lấy cụm giá/m² đầu tiên KHÔNG phải giá thuê
    m = next((x for x in _PPM2.finditer(t) if not _RENT.match(t[x.end():x.end() + 12])), None)
    if m:
        unit = _UNIT[m.group(2).lower()]
        v = _num(m.group(1), thousands_ok=unit < 1e9) * unit
        if 1_000 <= v <= 2e9:
            out.update(ppm2=v, ppm2_said=m.group(0).strip())
    # tổng giá: ưu tiên cụm đứng ngay sau chữ "giá"; giá thuê ("/tháng") không phải giá bán
    cands = []
    for rx, kind in ((_TY, "ty"), (_TR, "tr"), (_VND, "vnd")):
        for x in rx.finditer(t):
            if m and x.start() < m.end() and x.end() > m.start():
                continue                                       # chính là cụm giá/m² ở trên
            if t[x.end():x.end() + 3].lstrip().startswith("/") or _RENT.match(t[x.end():x.end() + 12]):
                continue
            v = _total(x, kind)
            if 5e7 <= v <= 2e12:
                near = bool(_NEAR_GIA.search(t[max(0, x.start() - 16):x.start()]))
                cands.append((0 if near else 1, x.start(), v, x.group(0).strip()))
    # "2 tỷ 500 triệu": cụm "500 triệu" nằm trong cụm tỷ — bỏ cụm con
    cands = [c for c in cands if not any(o is not c and o[1] <= c[1] < o[1] + len(o[3]) and len(o[3]) > len(c[3]) for o in cands)]
    if cands:
        _p, _s, v, said = min(cands)
        out.update(price_vnd=v, price_said=said)
    # diện tích: cụm m² không phải phần "thổ cư 60 m²"; rồi ha; không có mới đọc ngang × dài
    areas = []
    for x in _M2.finditer(t):
        a = _num(x.group(1), thousands_ok=True)
        if 10 <= a <= 1_000_000:
            areas.append((1 if _PART.search(t[max(0, x.start() - 14):x.start()]) else 0, x.start(), a, x.group(0).strip()))
    for x in _HA.finditer(t):
        a = _num(x.group(1), thousands_ok=False) * 10_000
        if 10 <= a <= 1_000_000:
            areas.append((0, x.start(), a, x.group(0).strip()))
    if not areas:
        for x in _DIM.finditer(t):
            w, d = _num(x.group(1), False), _num(x.group(2), False)
            if 2 <= w <= 300 and 2 <= d <= 300:
                areas.append((0, x.start(), w * d, x.group(0).strip()))
                break
    if areas:
        _p, _s, a, said = min(areas)
        out.update(area_m2=a, area_said=said)
    if out["ppm2"] is None and out["price_vnd"] and out["area_m2"]:
        out["ppm2"] = out["price_vnd"] / out["area_m2"]
    return out


@lru_cache(maxsize=1)
def table() -> dict:
    try:
        with open(DATA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def area(lat: float, lon: float) -> dict | None:
    """{district, province, province_name} cho vị trí (district/province có thể None), hoặc None khi chưa có tin."""
    from app.services import flood_reports
    loc = flood_reports.locate(lat, lon)
    tb = table()
    if not loc or not tb:
        return None
    d = (tb.get("districts") or {}).get(f"{loc['province_key']}|{loc['district_key']}")
    p = (tb.get("provinces") or {}).get(loc["province_key"])
    return {"district": d, "province": p, "province_name": loc["province"]} if (d or p) else None


def percentile(v: float, q: list[float]) -> float:
    """Vị trí xấp xỉ (0–100) của v trong phân bố: nội suy giữa các phân vị đã lưu trên thang LOG giá; ngoài hai đầu thì
    giảm dần về 0 / tăng dần tới 100 khi lệch thêm một bậc e (≈ 2,7 lần)."""
    qs = table().get("meta", {}).get("quantiles") or [5, 10, 25, 50, 75, 90, 95]
    lv, lq = math.log(v), [math.log(x) for x in q]
    if lv <= lq[0]:
        return qs[0] * max(0.0, 1 - (lq[0] - lv))
    if lv >= lq[-1]:
        return qs[-1] + (100 - qs[-1]) * min(1.0, lv - lq[-1])
    for i in range(len(lq) - 1):
        if lq[i] <= lv <= lq[i + 1]:
            f = (lv - lq[i]) / (lq[i + 1] - lq[i]) if lq[i + 1] > lq[i] else 0.0
            return qs[i] + f * (qs[i + 1] - qs[i])
    return 50.0


def _pick(a: dict, band: str) -> tuple[dict | None, str | None, str | None]:
    """(số liệu nhóm, 'district'/'province', tên nơi) — ưu tiên huyện, thiếu thì tỉnh."""
    d, p = a.get("district"), a.get("province")
    if d and band in d["bands"]:
        return d["bands"][band], "district", d["district"]
    if p and band in p["bands"]:
        return p["bands"][band], "province", p["province"]
    return None, None, None


def money(v: float) -> str:
    """Giá/m²: '18,5 triệu/m²', '850 nghìn/m²' (en: '18.5 million VND/m²')."""
    en = cur_lang() == "en"
    if v >= 1e6:
        s = f"{v / 1e6:.1f}".rstrip("0").rstrip(".") if v < 1e8 else f"{v / 1e6:.0f}"
        return (s if en else s.replace(".", ",")) + tr(" triệu/m²", " million VND/m²")
    return f"{v / 1e3:.0f}" + tr(" nghìn/m²", " thousand VND/m²")


def _count(n: int) -> str:
    return f"{n:,}" if cur_lang() == "en" else f"{n:,}".replace(",", ".")


def total(v: float) -> str:
    """Tổng tiền: '2,4 tỷ', '850 triệu' (en: '2.4 billion VND')."""
    en = cur_lang() == "en"
    if v >= 1e9:
        s = f"{v / 1e9:.1f}".rstrip("0").rstrip(".")
        return (s if en else s.replace(".", ",")) + tr(" tỷ", " billion VND")
    return f"{v / 1e6:.0f}" + tr(" triệu", " million VND")


MIN_AREA_M2 = 10      # ops/price_reference.py bỏ tin dưới 10 m² (rà mã PR #122: diện tích nhỏ hơn ra "0 triệu – 0 triệu")


def estimate(lat: float, lon: float, area_m2: float) -> dict:
    """Khoảng giá RAO cho một thửa có diện tích `area_m2` (24/12/2026): giá/m² của nhóm cỡ đúng (≤ / > 1.000 m²) ở huyện
    × diện tích. Trung vị + khoảng giữa (25–75%). KHÔNG phải định giá: giá rao do người bán tự đặt, chưa trừ mặc cả."""
    if area_m2 < MIN_AREA_M2:
        return {"available": False, "message": tr(f"Diện tích phải từ {MIN_AREA_M2} m² — bộ dữ liệu giá bỏ tin dưới mức này.",
                                                  f"Area must be at least {MIN_AREA_M2} m² — the price data drops listings below that.")}
    ref = at(lat, lon)
    if not ref.get("available"):
        return ref
    small_max = table().get("meta", {}).get("small_max_m2", 1000)
    want = "nho" if area_m2 <= small_max else "lon"
    bands = {b["band"]: b for b in ref["bands"]}
    b = bands.get(want)
    if b is None:
        # Thiếu nhóm cỡ đúng → KHÔNG đưa con số (rà mã PR #122): giá/m² lô nhỏ × 5.000 m² ra "68–144 tỷ" — sai xa dù có ghi chú.
        return {"available": False, "band": want, "message": tr(
            f"Chưa đủ tin rao {BAND_LABEL[want][0]} ở khu vực này để ước — giá/m² của cỡ đất khác chênh nhiều nên không dùng thay.",
            f"Not enough listings for {BAND_LABEL[want][1]} here to estimate — the per-m² price of other sizes differs too much to substitute.")}
    lo, mid, hi = b["p25"] * area_m2, b["p50"] * area_m2, b["p75"] * area_m2
    return {"available": True, "area_m2": area_m2, "band": b["band"], "band_label": b["label"],
            "level": b["level"], "place": b["place"], "n": b["n"], "low_vnd": round(lo), "median_vnd": round(mid), "high_vnd": round(hi),
            "text": tr(f"Đất {f'{area_m2:,.0f}'.replace(',', '.')} m² ở đây thường được RAO khoảng {total(lo)} – {total(hi)} (trung vị {total(mid)})",
                       f"{area_m2:,.0f} m² of land here is usually ADVERTISED at about {total(lo)} – {total(hi)} (median {total(mid)})"),
            "period": ref.get("period"), "source": ref.get("source"), "note": ref.get("note")}


def at(lat: float, lon: float) -> dict:
    """Thẻ "giá rao đất quanh đây" cho trang thửa: trung vị + khoảng giữa (25–75%) của từng cỡ đất."""
    a = area(lat, lon)
    meta = table().get("meta", {})
    bands = []
    for b in ("nho", "lon"):
        s, lvl, name = _pick(a, b) if a else (None, None, None)
        if s:
            bands.append({"band": b, "label": tr(*BAND_LABEL[b]), "level": lvl, "place": name, "n": s["n"],
                          "p25": s["q"][2], "p50": s["q"][3], "p75": s["q"][4],
                          "median": money(s["q"][3]), "range": f"{money(s['q'][2])} – {money(s['q'][4])}"})
    if not bands:
        return {"available": False, "message": tr("Chưa có đủ tin rao đất ở khu vực này để làm giá tham chiếu.",
                                                  "Not enough land listings in this area for a reference price.")}
    return {"available": True, "bands": bands, "period": meta.get("period"), "source": meta.get("source"),
            "note": tr("Giá RAO trên tin đăng 6–9/2025 (người bán tự đặt) — không phải giá mua bán thật hay bảng giá Nhà nước. "
                       "Huyện theo ranh 2020; huyện chưa đủ 20 tin thì lấy số cả tỉnh. Nguồn: bộ dữ liệu công khai "
                       "tinixai/vietnam-real-estates (CC BY-NC 4.0).",
                       "ASKING prices in listings posted Jun–Sep 2025 (set by sellers) — not real sale prices or the State price "
                       "table. Districts use 2020 boundaries; districts with fewer than 20 listings use the whole province. "
                       "Source: public dataset tinixai/vietnam-real-estates (CC BY-NC 4.0).")}


_ADVICE = {
    "very_low": ("Giá thấp bất thường so với khu vực. Đất rẻ hơn hẳn xung quanh thường có lý do — ngập, giấy tờ chưa sạch, quy "
                 "hoạch, lối đi, hoặc tin “mồi”. Hỏi rõ vì sao rẻ trước khi đặt cọc.",
                 "Unusually cheap for the area. Land far cheaper than its surroundings usually has a reason — flooding, unclear "
                 "papers, zoning, access, or a bait listing. Ask why before paying a deposit."),
    "low": ("Giá thấp hơn phần lớn tin cùng khu vực — hỏi rõ lý do.", "Cheaper than most listings in the area — ask why."),
    "typical": ("Giá nằm trong khoảng phổ biến của khu vực.", "The price is within the usual range for the area."),
    "high": ("Giá cao hơn phần lớn tin cùng khu vực — xem có lợi thế thật (mặt tiền, đường lớn, thổ cư đủ) tương xứng không.",
             "Dearer than most listings in the area — check that real advantages (frontage, wide road, full residential status) "
             "justify it."),
    "very_high": ("Giá cao bất thường so với khu vực — so thêm vài tin cùng đường trước khi trả giá.",
                  "Unusually expensive for the area — compare a few listings on the same road before negotiating."),
}


def compare(text: str, lat: float, lon: float, fields: dict | None = None) -> dict:
    """Khối "Giá này so với khu vực" cho ô kiểm tin rao. `fields`: thẻ CRF (services/listing_fields.read) — CRF đọc GIÁ đúng hơn
    luật trên tập kiểm (0,942 vs 0,892, data/eval/listing_crf_result.json) nên dùng giá + diện tích CRF khi có; tin ghi thẳng
    giá theo m² ("18 tr/m²") thì vẫn theo luật vì CRF chỉ học GIÁ TỔNG."""
    r = parse(text)
    f = (fields or {}).get("fields") or {}
    if not r["ppm2_said"] and (f.get("PRICE") or f.get("AREA")):
        if isinstance((f.get("PRICE") or {}).get("value"), (int, float)):
            r.update(price_vnd=float(f["PRICE"]["value"]), price_said=f["PRICE"]["said"])
        if isinstance((f.get("AREA") or {}).get("value"), (int, float)):
            r.update(area_m2=float(f["AREA"]["value"]), area_said=f["AREA"]["said"])
        r["ppm2"] = r["price_vnd"] / r["area_m2"] if r["price_vnd"] and r["area_m2"] else None
        r["reader"] = "crf"
    meta = table().get("meta", {})
    base = {"read": r, "period": meta.get("period"), "source": meta.get("source")}
    if r["ppm2"] is None:
        miss = tr("giá", "price") if not r["price_vnd"] else tr("diện tích", "area")
        return {**base, "available": False, "verdict": "unread",
                "message": tr(f"Không đọc được {miss} trong tin nên chưa so giá. Tin ghi kiểu “2,5 tỷ”, “120 m²” hoặc "
                              "“18 triệu/m²” thì TerraTwin so được.",
                              f"Couldn't read the {miss} in the listing, so no price comparison. Written like “2.5 tỷ”, “120 m²” "
                              "or “18 triệu/m²”, TerraTwin can compare it.")}
    a = area(lat, lon)
    assumed = r["area_m2"] is None
    band = "nho" if assumed or r["area_m2"] <= meta.get("small_max_m2", 1000) else "lon"
    s, lvl, name = _pick(a, band) if a else (None, None, None)
    if not s:
        return {**base, "available": False, "verdict": "no_data", "ppm2": r["ppm2"],
                "message": tr(f"Giá trong tin ≈ {money(r['ppm2'])}, nhưng chưa có đủ tin rao đất cùng cỡ ở khu vực này để so.",
                              f"The listing's price ≈ {money(r['ppm2'])}, but there aren't enough similar land listings here "
                              "to compare.")}
    pct = percentile(r["ppm2"], s["q"])
    verdict = "very_low" if pct < 10 else "low" if pct < 25 else "typical" if pct <= 75 else "high" if pct <= 90 else "very_high"
    where = (tr(f"huyện {name} (cũ)", f"{name} district (former)") if lvl == "district"
             else tr(f"cả tỉnh {name} (huyện chưa đủ 20 tin)", f"the whole of {name} province (district under 20 listings)"))
    pos = (tr(f"thấp hơn khoảng {round(100 - pct)}%", f"lower than about {round(100 - pct)}%") if pct < 50
           else tr(f"cao hơn khoảng {round(pct)}%", f"higher than about {round(pct)}%"))
    msg = tr(f"Giá trong tin ≈ {money(r['ppm2'])} — {pos} tin rao {BAND_LABEL[band][0]} ở {where} ({_count(s['n'])} tin "
             f"6–9/2025, trung vị {money(s['q'][3])}).",
             f"The listing's price ≈ {money(r['ppm2'])} — {pos} of listings for {BAND_LABEL[band][1]} in {where} "
             f"({_count(s['n'])} listings Jun–Sep 2025, median {money(s['q'][3])}).")
    return {**base, "available": True, "verdict": verdict, "ppm2": r["ppm2"], "percentile": round(pct, 1), "band": band,
            "band_label": tr(*BAND_LABEL[band]), "level": lvl, "place": name, "n": s["n"], "q": s["q"],
            "quantiles": meta.get("quantiles"), "median_text": money(s["q"][3]), "ppm2_text": money(r["ppm2"]),
            "message": msg, "advice": tr(*_ADVICE[verdict]),
            "assumed_note": (tr("Tin không ghi diện tích — đang so với lô ≤ 1.000 m², loại phổ biến nhất.",
                                "The listing gives no area — compared with plots ≤ 1,000 m², the most common kind.")
                             if assumed else None),
            "note": tr("Giá RAO (người bán tự đặt) trên tin 6–9/2025 — không phải giá mua bán thật hay bảng giá Nhà nước; giá có thể "
                       "đã đổi. Nguồn: bộ dữ liệu công khai tinixai/vietnam-real-estates (CC BY-NC 4.0).",
                       "ASKING prices (set by sellers) in listings from Jun–Sep 2025 — not real sale prices or the State price "
                       "table; prices may have changed. Source: public dataset tinixai/vietnam-real-estates (CC BY-NC 4.0).")}
