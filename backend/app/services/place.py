"""Tìm địa điểm theo TÊN — để người dùng gõ "Ba Tri, Bến Tre" thay vì mò bản đồ.

VÌ SAO CẦN: màn hình đầu trước đây mở ra là một bản đồ trống, và cách duy nhất
để bắt đầu là tự tìm đúng thửa của mình giữa bản đồ cả nước. Với người mở lần
đầu, đó là một bài đố chứ không phải một sản phẩm. Gõ tên xã là cách mà bất kỳ
ai cũng biết làm mà không cần hướng dẫn.

Đây là chiều XUÔI (tên → toạ độ). Chiều ngược (toạ độ → tên) đã có trong
region.py và phục vụ việc khác: xác định điểm có nằm trong đất liền Việt Nam
hay không.

TÔN TRỌNG CHÍNH SÁCH NOMINATIM — đây là dịch vụ cộng đồng, miễn phí, dễ bị lạm
dụng: tối đa một lời gọi mỗi giây (ép bằng cổng một khe), có User-Agent nhận
dạng được, và cache kết quả. Tên xã không đổi, nên cache một tháng là hợp lý và
gần như mọi lần gõ lại đều không chạm mạng.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request

from app.services import cache_store

SEARCH = "https://nominatim.openstreetmap.org/search"
# Phải THUẦN ASCII: header HTTP mã hoá latin-1, một chữ có dấu là hỏng cả lời gọi.
USER_AGENT = "TerraTwin/0.7 (Vietnam land digital twin; contact via repo)"
TIMEOUT = 12.0
_TTL = 30 * 86400
_LIMIT = 10

# Nominatim cho phép tối đa 1 lời gọi/giây. Một khe, và tự giãn cách.
_GATE = threading.BoundedSemaphore(1)
_last = [0.0]
_MIN_GAP = 1.1


# BA NGUỒN, thử lần lượt — và đây là bài học phải trả giá.
#
# Bản đầu chỉ dùng Nominatim. Nó bị CHẶN HẲN từ máy này ("connection forcibly
# closed"), nên ô tìm kiếm trả rỗng cho MỌI truy vấn. Người dùng gõ tên xã của
# mình, không ra gì, và kết luận phần mềm chỉ chạy được ở tám nơi có sẵn trong
# danh sách chọn nhanh. Họ kết luận đúng với thứ họ trải nghiệm.
#
# Một dịch vụ cộng đồng miễn phí CÓ THỂ chặn bất kỳ ai bất kỳ lúc nào. Cho
# đường vào chính của sản phẩm phụ thuộc vào đúng một dịch vụ như thế là lỗi
# thiết kế, không phải rủi ro vận hành.
#
# Đo thật, cùng truy vấn "Ba Tri Ben Tre":
#   Open-Meteo Geocoding  1,0s  · sạch, chỉ địa danh hành chính
#   Photon (Komoot)       1,0s  · phủ dày hơn (tìm được Trà Leng, Đất Mũi)
#                                 nhưng lẫn quán ăn, nhà hát → phải lọc
#   Nominatim             HỎNG  · bị chặn
GEO_OM = "https://geocoding-api.open-meteo.com/v1/search"
PHOTON = "https://photon.komoot.io/api/"

# Loại địa điểm Photon được nhận. Không lọc thì "Ba Tri" ra "Bánh Bao Bến Tre".
_PHOTON_OK = {
    "city", "town", "village", "hamlet", "suburb", "quarter", "neighbourhood",
    "municipality", "administrative", "county", "state", "province", "region",
    "district", "locality", "island", "national_park",
}


def _get(url: str, timeout: float = TIMEOUT) -> dict | None:
    try:
        from app.services import openmeteo
        req = urllib.request.Request(        # khoá Open-Meteo trả phí (nếu có) chèn ở bước gửi đi
            openmeteo.sign(url), headers={"User-Agent": USER_AGENT, "Accept-Language": "vi,en"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


# Kiểm A–Z 24/11/2026: nhãn "Ba Tri · Huyện Ba Tri · Vinh Long" — GeoNames (qua Open-Meteo) trả tên tỉnh KHÔNG DẤU và cấp
# huyện đã bỏ từ 1/7/2025. Tên tỉnh/thành (34 đơn vị sau sáp nhập + 63 tên cũ còn gặp trong dữ liệu) đưa về đúng dấu;
# cấp huyện/quận/thị xã giữ (người dân vẫn quen gọi, giúp phân biệt nơi trùng tên) nhưng ghi "(cũ)".
_TINH = (
    "Hà Nội", "Hải Phòng", "Huế", "Đà Nẵng", "Hồ Chí Minh", "Cần Thơ", "Lai Châu", "Điện Biên", "Sơn La", "Lạng Sơn",
    "Quảng Ninh", "Thanh Hóa", "Nghệ An", "Hà Tĩnh", "Cao Bằng", "Tuyên Quang", "Lào Cai", "Thái Nguyên", "Phú Thọ",
    "Bắc Ninh", "Hưng Yên", "Ninh Bình", "Quảng Trị", "Quảng Ngãi", "Gia Lai", "Khánh Hòa", "Lâm Đồng", "Đắk Lắk",
    "Đồng Nai", "Tây Ninh", "Vĩnh Long", "Đồng Tháp", "Cà Mau", "An Giang",
    # tên cũ (trước 1/7/2025)
    "Bà Rịa - Vũng Tàu", "Bắc Giang", "Bắc Kạn", "Bạc Liêu", "Bến Tre", "Bình Định", "Bình Dương", "Bình Phước",
    "Bình Thuận", "Đắk Nông", "Hà Giang", "Hà Nam", "Hải Dương", "Hậu Giang", "Hòa Bình", "Kiên Giang", "Kon Tum",
    "Long An", "Nam Định", "Ninh Thuận", "Phú Yên", "Quảng Bình", "Quảng Nam", "Sóc Trăng", "Thái Bình",
    "Thừa Thiên Huế", "Tiền Giang", "Trà Vinh", "Vĩnh Phúc", "Yên Bái",
)
_HUYEN_CU = ("huyen ", "quan ", "thi xa ")


def _ten_tinh(a1: str | None) -> str | None:
    if not a1:
        return a1
    f = _fold(a1)
    for pre in ("tinh ", "thanh pho ", "tp "):
        if f.startswith(pre):
            f = f[len(pre):]
    f = f.removesuffix(" province").removesuffix(" city")
    for n in _TINH:
        if _fold(n) == f:
            return n
    return a1


def _cap_huyen(a2: str | None) -> str | None:
    return f"{a2} (cũ)" if a2 and _fold(a2).startswith(_HUYEN_CU) else a2


def _from_open_meteo(q: str) -> list | None:
    d = _get(GEO_OM + "?" + urllib.parse.urlencode(
        {"name": q, "count": _LIMIT, "language": "vi"}))
    if not d:
        return None
    out = []
    for it in d.get("results", []):
        if it.get("country_code") != "VN":
            continue
        # admin3 = xã/phường, admin2 = huyện/quận, admin1 = tỉnh — nêu đủ để phân
        # biệt hàng nghìn thửa cùng tên khác xã.
        phu = " · ".join(x for x in (it.get("admin3"), _cap_huyen(it.get("admin2")),
                                     _ten_tinh(it.get("admin1"))) if x)
        try:
            out.append({"label": f"{it['name']}" + (f" · {phu}" if phu else ""),
                        "lat": float(it["latitude"]), "lon": float(it["longitude"]),
                        "kind": it.get("feature_code") or "", "source": "open-meteo"})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _from_photon(q: str) -> list | None:
    d = _get(PHOTON + "?" + urllib.parse.urlencode(
        {"q": q, "limit": _LIMIT * 3, "lang": "en"}))
    if not d:
        return None
    out = []
    for f in d.get("features", []):
        p = f.get("properties", {})
        if p.get("countrycode") != "VN":
            continue
        if p.get("osm_value") not in _PHOTON_OK:
            continue
        try:
            c = f["geometry"]["coordinates"]
            phu = " · ".join(x for x in (p.get("county"), p.get("state")) if x)
            out.append({"label": f"{p.get('name')}" + (f" · {phu}" if phu else ""),
                        "lat": float(c[1]), "lon": float(c[0]),
                        "kind": p.get("osm_value") or "", "source": "photon"})
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if len(out) >= _LIMIT:
            break
    return out


def _label(it: dict) -> str:
    """Nhãn ngắn từ một kết quả Nominatim (jsonv2 + addressdetails): "Tên · huyện/phường · tỉnh".

    8/11/2026: hàm này bị gọi nhưng CHƯA TỪNG được định nghĩa — ở máy phát triển Nominatim bị chặn nên nhánh này không
    chạy; trên Render Nominatim trả kết quả và mọi truy vấn rơi xuống tới đây ("Phú Khương, Bến Tre") thành lỗi 500."""
    a = it.get("address") or {}
    name = it.get("name") or (it.get("display_name") or "").split(",")[0].strip()
    # MỘT cấp địa phương gần nhất + LUÔN giữ tỉnh — cắt theo số phần tử từng làm mất tỉnh khi có nhiều cấp (review #6),
    # mà tỉnh là thứ phân biệt hai nơi trùng tên.
    local = next((a[k] for k in ("suburb", "quarter", "village", "town", "city_district", "county", "city")
                  if a.get(k) and a[k] != name), None)
    tinh = next((a[k] for k in ("state", "province") if a.get(k) and a[k] not in (name, local)), None)
    phu = [x for x in (local, tinh) if x]
    return name + (" · " + " · ".join(phu) if phu else "")


def _from_nominatim(q: str) -> list | None:
    """Giữ lại làm nguồn cuối. Bị chặn từ máy phát triển nhưng có thể chạy được
    ở nơi khác, và nó phủ dày nhất trong ba nguồn khi hoạt động."""
    with _GATE:
        gap = time.time() - _last[0]
        if gap < _MIN_GAP:
            time.sleep(_MIN_GAP - gap)
        try:
            # featureType=settlement: chỉ lấy lớp địa chỉ (tỉnh → xóm). 8/11/2026 trên production, "Phú Khương, Bến Tre"
            # trả 10 kết quả toàn ngân hàng, cửa hàng Honda, quán cà phê… có chữ "Bến Tre" trong tên, KHÔNG có chính
            # phường Phú Khương — người dùng chọn kết quả đầu là rơi vào chỗ khác.
            d = _get(SEARCH + "?" + urllib.parse.urlencode({
                "q": q, "format": "jsonv2", "countrycodes": "vn",
                "limit": _LIMIT, "addressdetails": 1, "featureType": "settlement"}))
        finally:
            _last[0] = time.time()
    if not d:
        return None
    out = []
    for it in d:
        # Lọc thêm ở phía mình, phòng khi máy chủ Nominatim bỏ qua featureType: chỉ giữ địa danh (place) và ranh hành
        # chính (boundary); bỏ amenity/shop/office/leisure/historic.
        if it.get("category") not in _NOMINATIM_OK:
            continue
        try:
            out.append({"label": _label(it), "lat": float(it["lat"]),
                        "lon": float(it["lon"]),
                        "kind": it.get("addresstype") or it.get("type") or "",
                        "source": "nominatim"})
        except (KeyError, TypeError, ValueError):
            continue
    return out


_NOMINATIM_OK = {"place", "boundary"}

_SOURCES = (_from_open_meteo, _from_photon, _from_nominatim)

# Tỉnh CŨ → tỉnh MỚI sau sắp xếp đơn vị hành chính 1/7/2025 (34 tỉnh, thành). Tin rao và người dùng vẫn gõ tên cũ
# ("Phú Khương, Bến Tre") trong khi nguồn địa danh đã ghi tên mới ("Phường Phú Khương · Vĩnh Long") — góp ý dùng thử
# 7/11/2026: gõ đúng tên phường trong tin rao mà "Chưa tìm được". Khoá/giá trị đã bỏ dấu, chữ thường.
_OLD_PROVINCE = {
    "ben tre": "vinh long", "tra vinh": "vinh long", "soc trang": "can tho", "hau giang": "can tho",
    "tien giang": "dong thap", "long an": "tay ninh", "binh duong": "ho chi minh", "ba ria vung tau": "ho chi minh",
    "vung tau": "ho chi minh", "binh phuoc": "dong nai", "binh thuan": "lam dong", "dak nong": "lam dong",
    "ninh thuan": "khanh hoa", "phu yen": "dak lak", "binh dinh": "gia lai", "kon tum": "quang ngai",
    "quang nam": "da nang", "quang binh": "quang tri", "ha nam": "ninh binh", "nam dinh": "ninh binh",
    "thai binh": "hung yen", "hai duong": "hai phong", "bac giang": "bac ninh", "vinh phuc": "phu tho",
    "hoa binh": "phu tho", "yen bai": "lao cai", "ha giang": "tuyen quang", "bac kan": "thai nguyen",
    "kien giang": "an giang", "bac lieu": "ca mau",
}


def _fold(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    return " ".join(s.replace("-", " ").replace("–", " ").split())


def _context_terms(ctx: str) -> list[str]:
    """'Bến Tre' → ['ben tre', 'vinh long']; bỏ tiền tố 'tỉnh', 'tp', 'thành phố', 'huyện', 'quận', 'thị xã'."""
    c = _fold(ctx)
    for pre in ("tinh ", "thanh pho ", "tp. ", "tp ", "huyen ", "quan ", "thi xa ", "tx "):
        if c.startswith(pre):
            c = c[len(pre):]
    terms = [c] if c else []
    if c in _OLD_PROVINCE:
        terms.append(_OLD_PROVINCE[c])
    return terms


def _by_name_then_context(q: str) -> tuple[list, list, str]:
    """'Tên, Nơi' không ra gì → tìm riêng 'Tên' ở cả hai nguồn nhanh, ưu tiên kết quả nhắc tới 'Nơi' (cả tên tỉnh mới).
    Trả (khớp nơi, mọi kết quả theo tên, tên)."""
    name, ctx = (x.strip() for x in q.split(",", 1))
    if len(name) < 2:
        return [], [], name
    seen, hits = set(), []
    terms = _context_terms(ctx)
    good: list = []
    # Nominatim chậm (tối thiểu 1,1 s/lượt) nên chỉ hỏi khi hai nguồn nhanh không có nơi khớp — nhưng PHẢI hỏi: nơi chỉ
    # Nominatim biết mà bỏ qua thì thành "Không tìm thấy" (review Qodo PR #7).
    for lay in (_from_open_meteo, _from_photon, _from_nominatim):
        if lay is _from_nominatim and good:
            break
        for h in lay(name) or []:
            if h["label"] not in seen:
                seen.add(h["label"])
                hits.append(h)
        good = [h for h in hits if any(_matches_component(t, h["label"]) for t in terms)]
    return good, hits, name


def _matches_component(term: str, label: str) -> bool:
    """Khớp NGUYÊN TỪ trong một thành phần của nhãn ("Tên · Huyện · Tỉnh") — không phải chuỗi con bất kỳ: "Quận 1"
    không được khớp "Quận 11" (góp ý review PR #5)."""
    import re
    if not term:
        return False
    pat = re.compile(r"(^|\s)" + re.escape(term) + r"($|\s)")
    return any(pat.search(_fold(part)) for part in label.split("·"))


def search(q: str) -> dict:
    """Tìm địa điểm ở Việt Nam theo tên. Không bao giờ bịa kết quả."""
    q = (q or "").strip()
    if len(q) < 2:
        return {"query": q, "results": [],
                "message": "Gõ ít nhất hai ký tự."}

    # "v2" (8/11/2026): bỏ danh sách cũ đã cache 30 ngày lúc Nominatim còn trả ngân hàng/cửa hàng thay cho địa danh.
    key = f"place:v2:{q.lower()}"
    hit = cache_store.get(key)
    if hit is not None:
        return {"query": q, "results": hit, "cached": True}

    # Thử lần lượt, dừng ở nguồn ĐẦU TIÊN có kết quả. Không gộp kết quả các
    # nguồn: chúng đặt tên khác nhau nên gộp lại sinh ra danh sách trùng lặp
    # trông như lỗi.
    out, hong = [], 0
    for lay in _SOURCES:
        r = lay(q)
        if r is None:
            hong += 1
            continue
        if r:
            out = r
            break

    if not out and "," in q:
        good, theo_ten, ten = _by_name_then_context(q)
        if good:
            out = good
        elif theo_ten:
            # Có nơi trùng TÊN nhưng không khớp phần sau dấu phẩy — đưa ra để người dùng tự chọn, không cache.
            return {"query": q, "results": theo_ten[:_LIMIT],
                    "message": f"Không thấy đúng “{q}”; đây là các nơi tên “{ten}” — chọn đúng nơi."}

    if not out:
        # 25/11/2026: từ điển nội bộ 708 huyện + 63 tỉnh (Trie + Jaro-Winkler/Levenshtein) — bắt gõ không dấu, sai chính tả,
        # và vẫn chạy khi cả ba dịch vụ ngoài sập. Không cache (dịch vụ ngoài có thể có kết quả tốt hơn ở lần sau).
        from app.services import gazetteer
        local = gazetteer.suggest(q, _LIMIT)
        if local:
            why = ("ba dịch vụ tra địa danh không phản hồi" if hong == len(_SOURCES)
                   else f"không thấy đúng “{q}”")
            return {"query": q, "results": local,
                    "message": f"Đã tìm trong từ điển 708 huyện, 63 tỉnh ({why}) — có phải bạn muốn tìm một trong các nơi này?"}

    if not out and hong == len(_SOURCES):
        return {"query": q, "results": [],
                "message": ("Chưa tìm được — cả ba dịch vụ tra cứu địa danh đều "
                            "không phản hồi. Bạn vẫn bấm thẳng lên bản đồ được, "
                            "hoặc dùng nút định vị.")}

    if not out:
        # CỐ Ý KHÔNG CACHE KẾT QUẢ RỖNG. Rỗng có thể chỉ là nhất thời — dịch vụ
        # trả về danh sách trống lúc quá tải, hoặc địa danh mới được thêm vào
        # OpenStreetMap hôm sau. Cache 30 ngày một câu "không tìm thấy" nghĩa là
        # người dùng gõ đúng tên xã của mình vẫn bị từ chối suốt một tháng, và
        # không cách nào tự sửa được.
        return {"query": q, "results": [],
                "message": f"Không tìm thấy “{q}” ở Việt Nam. Thử tên xã hoặc huyện."}

    cache_store.put(key, out, ttl_seconds=_TTL)
    try:                                       # nơi được tìm nhiều nhất (Count-Min Sketch, 26/11/2026) — chỉ tên đã chuẩn hoá
        from app.services import sketches
        sketches.search_hit(_fold(q))
    except Exception:  # noqa: BLE001
        pass
    return {"query": q, "results": out}


# ── TÊN NƠI THEO TOẠ ĐỘ (14/12/2026, bảng điều khiển thửa v1.17) ─────────────────────────────────────────────────────────
# Kiểm Chrome 14/12: sổ tay thửa mở ra chỉ có "20.9716, 106.2834" — người xem không biết đang ở đâu. Photon (OpenStreetMap)
# tra ngược trả đơn vị hành chính SAU sáp nhập, có dấu ("Xã Ninh Phước", "Khánh Hòa"); hỏng thì lùi về ranh huyện 2020 có sẵn
# (không dấu, ghi rõ "huyện cũ"). Đây là tên NƠI GẦN điểm (đối tượng OSM gần nhất), không phải địa chỉ pháp lý của thửa.
# v1.18 (kiểm production 14/12): trên Render Photon không trả lời → trang hiện "Ninh Thuận (ranh 2020)" (tỉnh đã sáp nhập); và
# Photon theo Accept-Language "vi,en" trả TÊN TIẾNG ANH ("Khanh Hoa province"). Nay: Nominatim tra theo RANH HÀNH CHÍNH CHỨA
# điểm (đúng hơn "đối tượng gần nhất") làm nguồn chính, Photon `lang=default` (tên gốc có dấu) dự phòng, ranh 2020 cuối cùng
# — tỉnh đã sáp nhập ghi "… cũ". Nominatim: ≤ 1 lượt/giây, có User-Agent, kết quả đệm 30 ngày (đúng chính sách dùng).
PHOTON_REVERSE = "https://photon.komoot.io/reverse"
NOMINATIM_REVERSE = "https://nominatim.openstreetmap.org/reverse"
_PREFIX = ("tỉnh ", "thành phố ")


def _short_province(name: str | None) -> str | None:
    if not name:
        return name
    low = name.lower()
    for p in _PREFIX:
        if low.startswith(p):
            return name[len(p):]
    return name


def _pair(commune: str | None, province: str | None, source: str) -> dict | None:
    province = _short_province(province)
    if commune and province and _fold(commune) == _fold(province):
        commune = None
    if not (commune or province):
        return None
    return {"available": True, "commune": commune, "province": province,
            "label": ", ".join(x for x in (commune, province) if x), "source": source}


def _from_nominatim_reverse(lat: float, lon: float) -> dict | None:
    d = _get(NOMINATIM_REVERSE + "?" + urllib.parse.urlencode(
        {"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "format": "jsonv2", "zoom": 12, "accept-language": "vi"}))
    a = (d or {}).get("address") or {}
    if not a or a.get("country_code", "vn") != "vn":
        return None
    commune = (a.get("town") or a.get("village") or a.get("suburb") or a.get("county") or a.get("city_district")
               or a.get("municipality") or (a.get("city") if a.get("state") else None))   # "Châu Đốc" nằm ở city khi có state
    return _pair(commune, a.get("state") or a.get("city"), "OpenStreetMap (Nominatim)")


def _from_photon_reverse(lat: float, lon: float) -> dict | None:
    d = _get(PHOTON_REVERSE + "?" + urllib.parse.urlencode({"lat": f"{lat:.5f}", "lon": f"{lon:.5f}", "limit": 1, "lang": "default"}))
    feats = (d or {}).get("features") or []
    p = feats[0].get("properties", {}) if feats else {}
    if not p or p.get("countrycode", "VN") != "VN":
        return None
    return _pair(p.get("county") or p.get("district") or p.get("locality"), p.get("state") or p.get("city"), "OpenStreetMap (Photon)")


def reverse(lat: float, lon: float) -> dict:
    key = cache_store.make_key("place-at", 2, round(lat, 4), round(lon, 4))
    hit = cache_store.get(key)
    if hit is not None:
        return hit
    for src in (_from_nominatim_reverse, _from_photon_reverse):
        out = src(lat, lon)
        if out:
            cache_store.put(key, out, ttl_seconds=_TTL)
            return out
    try:
        from app.services import flood_reports
        loc = flood_reports.locate(lat, lon)
    except Exception:  # noqa: BLE001
        loc = None
    if loc:
        # không cache — lần sau dịch vụ OSM có thể trả tên xã/tỉnh hiện hành
        prov = loc["province"] + (" cũ" if _fold(loc["province"]) in _OLD_PROVINCE else "")
        return {"available": True, "commune": None, "province": prov,
                "label": f"{prov} (ranh 2020)", "source": "geoBoundaries ADM2 2020"}
    return {"available": False}
