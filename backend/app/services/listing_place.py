"""VỊ TRÍ TRONG TIN RAO (3/12/2026) — câu khẳng định "vị trí": tin ghi huyện/tỉnh nào, thửa đang kiểm có nằm ở đó không.

Vì sao: tin rao ghi "đất huyện Quảng Điền, Huế" mà điểm đang kiểm nằm ở huyện khác → hoặc người mua chọn nhầm thửa (mọi câu
còn lại đang được kiểm SAI chỗ), hoặc cùng một bài rao được dán cho nhiều mảnh đất (dấu hiệu lừa). Chưa sản phẩm tra quy hoạch
hay kiểm tin rao nào ở Việt Nam đặt địa danh trong tin cạnh vị trí thật của thửa.

Cách làm (nhận dạng địa danh bằng LUẬT + TỪ ĐIỂN, không học máy — chưa có nhãn người để học NER):
  · Chỉ nhận địa danh có TIỀN TỐ hành chính ("huyện/quận/thị xã/thành phố/TP/tỉnh …") — tên trơn như "Châu Thành" quá dễ trùng
    chữ thường.
  · Từ điển: 708 huyện + 63 tỉnh ranh 2020 (data/admin/vnm_adm2_2020.json) + 34 tỉnh sau sáp nhập 1/7/2025
    (Nghị quyết 202/2025/QH15) — tin mới ghi tên tỉnh MỚI, tin cũ ghi tên CŨ; cả hai đều đúng.
  · Thửa nằm ở đâu: flood_reports.locate (điểm-trong-đa-giác, ranh 2020).
Kết luận THẬN TRỌNG — chỉ "mâu thuẫn" khi chắc:
  · Tỉnh: khớp tỉnh cũ HOẶC tỉnh mới của thửa → khớp; là tên tỉnh khác hẳn → mâu thuẫn.
  · Huyện trùng tên (10 huyện "Châu Thành"): khớp nếu BẤT KỲ huyện cùng tên nào chứa thửa.
  · Thửa cách ranh huyện được nhắc < 1 km → "không đủ dữ liệu" (có thể chỉ lệch tay khi chạm bản đồ, ranh 2020 xấp xỉ).
  · Cấp xã: chưa có dữ liệu ranh xã → không kiểm (không đoán).
"""
from __future__ import annotations

import re
from functools import lru_cache

from app.services.reqlang import tr

# Nghị quyết 202/2025/QH15 — tỉnh cũ (ranh 2020) → tỉnh/thành sau sáp nhập (hiệu lực 1/7/2025). 11 đơn vị giữ nguyên.
MERGE_2025 = {
    "Hà Nội": "Hà Nội", "Thừa Thiên Huế": "Huế", "Lai Châu": "Lai Châu", "Điện Biên": "Điện Biên", "Sơn La": "Sơn La",
    "Lạng Sơn": "Lạng Sơn", "Quảng Ninh": "Quảng Ninh", "Thanh Hóa": "Thanh Hóa", "Nghệ An": "Nghệ An", "Hà Tĩnh": "Hà Tĩnh",
    "Cao Bằng": "Cao Bằng",
    "Tuyên Quang": "Tuyên Quang", "Hà Giang": "Tuyên Quang",
    "Lào Cai": "Lào Cai", "Yên Bái": "Lào Cai",
    "Thái Nguyên": "Thái Nguyên", "Bắc Kạn": "Thái Nguyên",
    "Phú Thọ": "Phú Thọ", "Vĩnh Phúc": "Phú Thọ", "Hòa Bình": "Phú Thọ",
    "Bắc Ninh": "Bắc Ninh", "Bắc Giang": "Bắc Ninh",
    "Hưng Yên": "Hưng Yên", "Thái Bình": "Hưng Yên",
    "Hải Phòng": "Hải Phòng", "Hải Dương": "Hải Phòng",
    "Ninh Bình": "Ninh Bình", "Hà Nam": "Ninh Bình", "Nam Định": "Ninh Bình",
    "Quảng Trị": "Quảng Trị", "Quảng Bình": "Quảng Trị",
    "Đà Nẵng": "Đà Nẵng", "Quảng Nam": "Đà Nẵng",
    "Quảng Ngãi": "Quảng Ngãi", "Kon Tum": "Quảng Ngãi",
    "Gia Lai": "Gia Lai", "Bình Định": "Gia Lai",
    "Khánh Hòa": "Khánh Hòa", "Ninh Thuận": "Khánh Hòa",
    "Lâm Đồng": "Lâm Đồng", "Đắk Nông": "Lâm Đồng", "Bình Thuận": "Lâm Đồng",
    "Đắk Lắk": "Đắk Lắk", "Phú Yên": "Đắk Lắk",
    "TP Hồ Chí Minh": "TP Hồ Chí Minh", "Bình Dương": "TP Hồ Chí Minh", "Bà Rịa – Vũng Tàu": "TP Hồ Chí Minh",
    "Đồng Nai": "Đồng Nai", "Bình Phước": "Đồng Nai",
    "Tây Ninh": "Tây Ninh", "Long An": "Tây Ninh",
    "Cần Thơ": "Cần Thơ", "Sóc Trăng": "Cần Thơ", "Hậu Giang": "Cần Thơ",
    "Vĩnh Long": "Vĩnh Long", "Bến Tre": "Vĩnh Long", "Trà Vinh": "Vĩnh Long",
    "Đồng Tháp": "Đồng Tháp", "Tiền Giang": "Đồng Tháp",
    "Cà Mau": "Cà Mau", "Bạc Liêu": "Cà Mau",
    "An Giang": "An Giang", "Kiên Giang": "An Giang",
}
BORDER_KM = 1.0

# Tiền tố KHÔNG phân biệt hoa/thường ("Huyện", "TP", "Tỉnh"); tên riêng thì PHẢI viết hoa chữ đầu (cờ cục bộ (?i:…)).
_PREFIX = (r"(?P<pre>(?i:huyện|quận|thị\s+xã|thành\s+phố|tp\.?|t\.p\.?|h\.|tx\.?|tỉnh|t\.))")
# Tên: 1–4 từ viết hoa chữ đầu (Quảng Điền, Bà Rịa – Vũng Tàu, Hồ Chí Minh); dừng ở dấu câu hoặc từ thường.
_NAME = r"(?P<name>[A-ZĐÂĂÊÔƠƯÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶÉÈẺẼẸẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢÚÙỦŨỤỨỪỬỮỰÝỲỶỸỴ][\wÀ-ỹ]*(?:[\s\-–]+[A-ZĐÂĂÊÔƠƯÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶÉÈẺẼẸẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢÚÙỦŨỤỨỪỬỮỰÝỲỶỸỴ][\wÀ-ỹ]*){0,3})"
_RX = re.compile(_PREFIX + r"\s+" + _NAME)


def _fold(s: str) -> str:
    from app.services.flood_reports import fold
    return re.sub(r"[\s\-–]+", " ", fold(s)).strip()


@lru_cache(maxsize=1)
def _index() -> tuple[dict, dict, dict]:
    """(huyện đã gập → [(tỉnh cũ, hình, tên gốc)], tỉnh cũ đã gập → tỉnh cũ, tỉnh mới đã gập → tỉnh mới)."""
    import json

    from app.services.flood_reports import _units
    names = {}
    try:
        from app.services.gazetteer import DATA
        for u in json.loads(DATA.read_text(encoding="utf-8")).get("units") or ():
            names[(_fold(u["name"]), _fold(u["province"]))] = u["name"]
    except Exception:  # noqa: BLE001 — chỉ để hiện tên đẹp
        pass
    dist: dict[str, list] = {}
    for d, prov, _pf, _bb, geom in _units():
        dist.setdefault(_fold(d), []).append((prov, geom, names.get((_fold(d), _fold(prov)), d)))
    old = {_fold(p): p for p in MERGE_2025}
    old.update({_fold("Hồ Chí Minh"): "TP Hồ Chí Minh", _fold("Huế"): "Thừa Thiên Huế", _fold("Bà Rịa Vũng Tàu"): "Bà Rịa – Vũng Tàu",
                _fold("Sài Gòn"): "TP Hồ Chí Minh"})
    new = {_fold(n): n for n in set(MERGE_2025.values())}
    new.update({_fold("Hồ Chí Minh"): "TP Hồ Chí Minh", _fold("Sài Gòn"): "TP Hồ Chí Minh"})
    return dist, old, new


def mentions(text: str) -> list[dict]:
    """Địa danh có tiền tố hành chính trong tin: [{level: district|province, name, said}] — không trùng lặp."""
    dist, old, new = _index()
    out, seen = [], set()
    for m in _RX.finditer(text or ""):
        pre = _fold(m.group("pre")).rstrip(".")
        words = m.group("name").replace("–", " ").replace("-", " ").split()
        # thử tên dài nhất trước ("Bà Rịa Vũng Tàu" trước "Bà Rịa")
        for k in range(len(words), 0, -1):
            name = " ".join(words[:k])
            f = _fold(name)
            is_prov = pre in ("tinh", "t") or (pre in ("thanh pho", "tp", "t p") and (f in old or f in new))
            if is_prov and (f in old or f in new):
                key = ("province", f)
                if key not in seen:
                    seen.add(key)
                    out.append({"level": "province", "name": old.get(f) or new.get(f), "key": f, "said": m.group(0)})
                break
            if not is_prov and f in dist:
                key = ("district", f)
                if key not in seen:
                    seen.add(key)
                    out.append({"level": "district", "name": name, "key": f, "said": m.group(0)})
                break
    return out


def judge(text: str, lat: float, lon: float) -> dict | None:
    """Một câu khẳng định "vị trí" cho bộ kiểm tin rao, hoặc None nếu tin không nêu huyện/tỉnh nào nhận ra được."""
    from shapely.geometry import Point

    from app.services import flood_reports
    ms = mentions(text)
    if not ms:
        return None
    here = flood_reports.locate(lat, lon)
    said = ", ".join(m["said"] for m in ms)
    base = {"type": "location", "sentence": said[:160]}
    if here is None:
        return {**base, "verdict": "insufficient", "source": "geoBoundaries 2020 · NQ 202/2025/QH15",
                "evidence": tr("Không xác định được thửa thuộc huyện/tỉnh nào (điểm ngoài ranh hành chính).",
                               "Could not tell which district/province the plot is in (point outside admin boundaries).")}
    dist, old, new = _index()
    prov_old = here["province"]
    prov_new = MERGE_2025.get(prov_old, prov_old)
    dname = next((nm for pv, _g, nm in dist.get(_fold(here["district_key"]), []) if _fold(pv) == here["province_key"]),
                 here["district_key"])
    where = tr(f"Thửa đang kiểm nằm ở huyện {dname} (cũ), tỉnh {prov_old} — nay thuộc {prov_new}.",
               f"The plot being checked is in {dname} district (former), {prov_old} province — now part of {prov_new}.")
    bad, near, ok = [], [], []
    p = Point(lon, lat)
    for m in ms:
        if m["level"] == "province":
            (ok if _fold(m["name"]) in (_fold(prov_old), _fold(prov_new)) else bad).append(m)
            continue
        cands = dist.get(m["key"], [])
        if any(_fold(pv) == here["province_key"] and m["key"] == _fold(here["district_key"]) for pv, _g, _n in cands):
            ok.append(m)
            continue
        km = min((g.distance(p) * 111.0 for _pv, g, _n in cands), default=None)
        (near if km is not None and km < BORDER_KM else bad).append(m)
    src = "geoBoundaries 2020 (ranh huyện) · NQ 202/2025/QH15 (sáp nhập tỉnh)"
    if bad:
        names = ", ".join(m["said"] for m in bad)
        return {**base, "verdict": "contradicted", "source": src,
                "evidence": tr(f"Tin ghi {names} — nhưng {where[0].lower() + where[1:]} Hãy hỏi người bán đúng thửa nào: "
                               f"có thể đang kiểm nhầm chỗ, hoặc cùng một bài rao được dán cho nhiều mảnh đất.",
                               f"The listing says {names} — but {where[0].lower() + where[1:]} Ask the seller which plot exactly: "
                               f"you may be checking the wrong place, or the same ad is pasted for several plots.")}
    if near:
        return {**base, "verdict": "insufficient", "source": src,
                "evidence": tr(f"Thửa nằm sát ranh (dưới {BORDER_KM:g} km) với {', '.join(m['said'] for m in near)} — ranh 2020 xấp xỉ, "
                               f"không kết luận. {where}",
                               f"The plot is within {BORDER_KM:g} km of {', '.join(m['said'] for m in near)} — the 2020 boundary is "
                               f"approximate, no conclusion. {where}")}
    return {**base, "verdict": "consistent", "source": src,
            "evidence": tr(f"Khớp: {where}", f"Consistent: {where}")}
