"""KIỂM CHỨNG TIN ĐĂNG BÁN ĐẤT (GĐ3 kế hoạch tổng) — đối chiếu TỪNG CÂU KHẲNG ĐỊNH với số đo của thửa.

Người bán có động cơ giấu ("đất cao ráo, không bao giờ ngập"). TerraTwin không kết tội ai: mỗi câu khẳng
định được tách ra và đặt cạnh dữ liệu đo — Khớp / Mâu thuẫn / Không đủ dữ liệu — kèm con số, ngày, nguồn.

  · CHỈ nhận chữ người dùng tự dán vào — KHÔNG cào trang bất động sản (rủi ro pháp lý, xem kế hoạch).
  · KHÔNG lưu nội dung tin đăng.
  · Bước 1 (đây): luật từ khoá tiếng Việt có dấu và không dấu. Bước 2 (khi có ~1.000 câu gán nhãn + GPU):
    tinh chỉnh PhoBERT, chỉ thay luật khi F1 ≥ 0,8 trên tập giữ lại (ops/listing_gate.py đo trên tin thật).
  · Loại đất PHÁP LÝ (thổ cư, đất ở) chỉ có trên sổ đỏ — vệ tinh không kiểm được, nói thẳng như vậy.
"""
from __future__ import annotations

import re
import unicodedata

from app.services.reqlang import tr

# (loại, nhãn VI, nhãn EN, mẫu — viết KHÔNG DẤU, so trên văn bản đã bỏ dấu)
CLAIMS: list[tuple[str, str, str, list[str]]] = [
    ("no_flood", "Không ngập", "Never floods", [
        r"khong (bao gio |he |bi |lo )*ngap", r"chua (tung|bao gio) (bi )?ngap", r"khong (bi )?ung ngap",
        r"kho rao quanh nam", r"khong lo (bi )?ngap", r"ngap (lut )?(la )?khong (co|bao gio)",
        # Lần 11 (9/11/2026) theo lỗi lần 10 (nhãn người không độc lập — nay là tập phát triển): máy SÓT 2/2 câu "không ngập"
        # vì chỉ nhận chữ "không" + "ngập". Hai KIỂU nói: phủ định viết tắt/khẩu ngữ ("ko/k/hông/chẳng bao giờ ngập") và
        # "lụt" thay "ngập" ("không lụt", "chưa từng lụt"). Không thêm "không úng" trơn — bỏ dấu trùng "không ưng (ý)".
        r"\b(ko|k|kg|hong|chang|cha)\b (bao gio |he |bi |lo |co |tung )*(ngap|lut)\b",
        r"\bkhong (bao gio |he |bi |lo |co |tung )*lut\b", r"\bchua (tung|bao gio) (bi )?lut\b"]),
    # Lần 5 (26/10/2026) theo lỗi lần 4 (tin Facebook của môi giới, dùng làm TẬP PHÁT TRIỂN) — hai KIỂU nói, không phải
    # vá ba câu: đất ngang/bằng mặt đường (= đã san bằng, không trũng); thời gian ra biển xen chữ ("ra biển và Đồi Rồng
    # chỉ 3 phút") hoặc số đứng TRƯỚC ("5 phút ra biển"). Mẫu thời gian chỉ nhận PHÚT — "đường ra biển rộng 12m" không tính.
    ("high_ground", "Đất cao ráo", "High ground", [
        r"cao rao", r"nen (dat )?cao", r"(the|vi tri) dat cao", r"dat cao\b", r"khong (bi )?trung",
        r"cao (hon|ngang|bang|tren) (voi )?(mat )?(duong|khu vuc|nen duong)", r"\b(ngang|bang) (voi )?mat duong\b",
        # Lần 9 (29/10/2026) theo lỗi lần 8 (nhãn Claude, ghi nhầm là nhãn người tới 8/11/2026 — nay là tập phát triển): "cao thoáng", "mặt bằng cao".
        r"\bcao thoang\b", r"\bmat bang (dat )?cao\b"]),
    # Lần 2 (18/10/2026) sửa theo lỗi cổng GĐ3 lần 1 — chấm lại trên mẫu MỚI (listing_gate_v2_protocol.json):
    # "dòng sông", "bao quanh bởi sông", "cách biển <tên> 100m", "bãi tắm"; "đất ở khu dân cư" là NẰM Ở, không phải
    # loại đất ở; "lên/làm thổ cư" là chuyển đổi tương lai (chỉ tính "đã lên thổ"); "mặt bằng vuông/đẹp" là hình dáng.
    # Lần 3 (19/10/2026) theo lỗi lần 2 — cách nói VÒNG: "gió sông", "bờ sông", "nhìn ra sông"; "đi/ra biển 10 phút",
    # "bên bờ vịnh", "đường bao biển". Không thêm "phố biển" (bỏ dấu trùng "phổ biến").
    ("near_river", "Gần sông", "Near a river", [
        r"(gan|ven|giap|sat|view|mat tien|canh|ke) (bo |dong |con )?song", r"(gan|ven|giap|sat|view|mat tien|canh|ke) (kenh|rach)",
        r"(bao quanh|bao boc|om tron) (boi )?(\d |hai |cac )?(dong |con )?song", r"cach (dong )?(song|kenh|rach)\b[^.,;]{0,25}?\d",
        r"\bgio song\b", r"\bbo song\b", r"(nhin|huong|mat) ra (dong |con )?song",
        # Lần 9: "kế bên bến đò … qua sông là tới chợ" — lô sát bến đò / sát sông nói vòng.
        r"(ke ben|gan|canh|sat|ngay) ben (do|pha|ghe)\b", r"\bqua (dong |con )?song (la|da) (toi|den)\b"]),
    ("near_sea", "Gần biển", "Near the sea", [
        r"(gan|ven|giap|sat|view|mat tien|canh|ke) (bai )?(bien|bai tam)\b", r"cach (bai )?(bien|bai tam)\b[^.,;]{0,25}?\d",
        r"\b(di|ra|xuong|toi|den) (bai )?(bien|bai tam)\b[^.,;]{0,15}?\d+ ?(p|ph|phut|km|m|met)\b", r"(ben bo|bo|ven|sat|giap|view|nhin ra) vinh\b",
        r"\b(di|ra|xuong|toi|den) (bai )?(bien|bai tam)\b[^.,;]{0,40}?\d+ ?(p|ph|phut)\b",
        # Lần 9: "ra biển và các dự án Novaworld, Safari chỉ 7km" — cho phép dấu phẩy, tối đa 45 ký tự tới con số.
        r"\b(di|ra|xuong|toi|den) (bai )?(bien|bai tam)\b[^.;]{0,45}?\d+ ?(p|ph|phut|km)\b",
        r"\b\d+ ?(p|ph|phut|km)\b (di |chay |lai xe |xe may )?(ra|den|toi|xuong) (bai )?(bien|bai tam)\b",
        # Lần 11 theo lỗi lần 10: "Cách KDL Biển Cửa Việt 4Km" — khoảng cách tới khu du lịch biển / bãi tắm có tên.
        # Sau lần 11 (review PR #9): không vượt dấu phẩy và không lấy số đi sau "đường/rộng/lộ giới/ngang/mặt tiền/diện tích"
        # ("Cách KDL Biển X, đường vào rộng 4m" là bề rộng đường, không phải khoảng cách); nhận cả "4ph" như các mẫu bên cạnh.
        r"\bcach (khu du lich |kdl |khu nghi duong )?(bai )?(bien|bai tam)\b"
        r"(?:(?!duong|rong|lo gioi|ngang|mat tien|dien tich)[^.,;]){0,30}?\d+ ?(km|m|p|ph|phut)\b",
        r"duong bao bien", r"(nhin|huong|mat) ra (bai )?bien\b", r"\bgio bien\b"]),
    ("flat", "Bằng phẳng", "Flat", [r"bang phang", r"dat phang", r"khong (bi )?doc", r"mat bang phang"]),
    ("no_landslide", "Không sạt lở", "No landslides", [r"khong (bi |lo )?sat lo", r"chua (tung )?sat lo"]),
    # Lần 7 (27/10/2026) theo lỗi lần 6 (nhãn Claude, ghi nhầm là nhãn người tới 8/11/2026; 20 tin Facebook — nay là tập phát triển): "quy hoạch đất ở" là vùng
    # QUY HOẠCH, chưa phải đất ở; "chưa thổ cư" là PHỦ ĐỊNH. Loại cả ba ngữ cảnh: quy hoạch, phủ định, chuyển đổi tương lai.
    ("residential", "Đất ở / thổ cư", "Residential land", [
        r"(?<!len )(?<!lam )(?<!chua )(?<!chua co )(?<!khong co )(?<!khong phai )(?<!quy hoach )(?<!quy hoach la )(?<!qh )tho cu",
        # Lần 11 theo lỗi đã biết từ lần 9: "miếng/mảnh đất ở Vĩnh Châu" — "ở" chỉ NƠI CHỐN, không phải loại đất ở.
        r"(?<!quy hoach )(?<!quy hoach la )(?<!qh )(?<!len )(?<!chuyen )(?<!chua co )(?<!khong phai )(?<!mieng )(?<!manh )"
        r"dat o\b(?! (khu|tai|gan|ngay|trong|thon|xom|xa|phuong|quan|huyen|duong|pho|ap|to|day|"
        r"vi tri|cho|noi|mat|sau|cuoi|dau|canh|giua|ven|nong thon|thanh pho|trung tam))",
        # Lần 9 theo lỗi lần 8: "quy hoạch đất ở ONT", "QH full ONT" là QUY HOẠCH, chưa phải đã có đất ở.
        r"(?<!quy hoach )(?<!quy hoach dat o )(?<!quy hoach la )(?<!quy hoach full )(?<!qh )(?<!qh full )(?<!qh dat o )"
        r"\b(odt|ont)\b",
        r"da (duoc )?lenh? tho\b", r"\b(full|100%?) ?tc\b", r"\btc 100",
        # Lần 11: "Full thổ" (lỗi lần 10, 2 tin) và "tc 60m" (lỗi đã biết từ lần 9) — thổ cư viết gọn kèm "full" / diện tích.
        r"\bfull tho\b", r"\btc \d+ ?(m|m2)\b",
        # Sau lần 11 (review PR #9): lookbehind "miếng/mảnh" ở trên chặn cả "Mảnh đất ở 60m²", "mảnh đất ở đô thị" — nhận lại
        # khi ngay sau là diện tích / loại đất ở, không phải địa danh.
        r"\b(mieng|manh) dat o (\d|do thi|nong thon|lau dai|odt|ont|100)",
        # Lần 9: "Tho 150+ cây lâu năm", "thổ 100%" — "thổ" kèm số/"hết". Loại tên riêng có "Thọ" đứng sau
        # (Phước Lộc Thọ, Phúc Thọ, Trường Thọ, Đông Thọ, Vĩnh Thọ…) — sau khi bỏ dấu "thọ" và "thổ" trùng nhau.
        r"(?<!loc )(?<!phuc )(?<!truong )(?<!dong )(?<!vinh )(?<!xuan )(?<!hoa )(?<!an )(?<!phu )(?<!chua )\btho (\d|het\b)"]),
    ("fresh_water", "Nước ngọt", "Fresh water", [r"nuoc ngot", r"khong (bi )?(nhiem )?man", r"gieng ngot"]),
]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


# Sau lần 11 (review PR #9): câu MIỄN TRỪ không phải lời hứa — "không cam kết ko ngập", "không đảm bảo không lụt", "chưa
# chắc thổ cư". Xoá cụm miễn trừ (tới dấu ngắt gần nhất) trên chữ đã bỏ dấu TRƯỚC khi dò loại câu.
_DISCLAIM = re.compile(r"\b(khong|ko|k|chua)\s+(cam ket|dam bao|bao dam|chac chan|chac|hua hen|hua)\b[^.,;]{0,40}")


def _strip_disclaimers(f: str) -> str:
    return _DISCLAIM.sub(" ", f)


# Kiểm A–Z 24/11/2026: "cách sông 50m" đo được 430 m vẫn chấm KHỚP, "cách biển 2km" đo được 12 km chỉ "không đủ dữ liệu" —
# vì luật chỉ xét "gần" chung chung, bỏ qua CON SỐ người bán ghi. Đọc khoảng cách ghi trong vế câu (số + km/m/mét, gần chữ
# sông/kênh/biển nhất; bỏ số đi sau chữ bề rộng đường, mặt tiền, diện tích; bỏ m2/m²) rồi so với số đo.
_DIST = re.compile(r"(\d+(?:[.,]\d+)?)\s?(km|met|m)\b(?![²2])")
_DIST_NOT = re.compile(r"(rong|ngang|mat tien|dien tich|lo gioi|dai|duong|hem|ngo|cao)\s*$")
_DIST_KEY = {"near_river": re.compile(r"\b(song|kenh|rach|muong|ben do)\b"),
             "near_sea": re.compile(r"\b(bien|bai tam|vinh)\b")}


def stated_km(typ: str, sentence: str) -> float | None:
    """Khoảng cách (km) người bán GHI trong vế câu — None nếu không ghi số (vd "gần sông", "5 phút ra biển")."""
    key = _DIST_KEY.get(typ)
    if key is None or not sentence:
        return None
    f = fold(sentence)
    keys = [m.start() for m in key.finditer(f)]
    best = None
    for m in _DIST.finditer(f):
        if _DIST_NOT.search(f[max(0, m.start() - 14):m.start()]):
            continue
        gap = min((abs(m.start() - k) for k in keys), default=None)
        if gap is None or gap > 40:
            continue
        num = m.group(1)
        # "1,5km" / "1.5km" = 1,5; "1.200m" = 1.200 (dấu chấm phân nghìn kiểu Việt khi đúng 3 chữ số sau dấu)
        whole, _sep, frac = num.replace(",", ".").partition(".")
        v = float(whole + frac) if len(frac) == 3 and m.group(2) != "km" else float(num.replace(",", "."))
        km = v if m.group(2) == "km" else v / 1000.0
        if km <= 0 or km > 200:
            continue
        if best is None or gap < best[0]:
            best = (gap, km)
    return best[1] if best else None


def _fmt_dist(km: float) -> str:
    return f"{round(km * 1000 / 10) * 10:.0f} m" if km < 1 else f"{km:.1f} km".replace(".0 km", " km")


def _judge_stated(typ: str, said: float, ev: dict) -> tuple[str, str, str] | None:
    """Đối chiếu khoảng cách GHI trong tin với số đo. None = không đo được → để luật chung xử lý."""
    if typ == "near_sea":
        km = ev.get("coast_km")
        if km is None:
            return None
        src = tr("đường bờ biển xấp xỉ", "approximate coastline")
        if km < said / 3 and said - km >= 2:
            return "insufficient", tr(f"Tin ghi cách biển {_fmt_dist(said)}, nhưng bờ biển gần nhất chỉ cách khoảng {_fmt_dist(km)} — "
                                      "GẦN HƠN NHIỀU so với tin: gió bão, nước dâng, nhiễm mặn có thể nặng hơn tin nói. Đường bờ "
                                      "biển chỉ xấp xỉ — hỏi rõ người bán.",
                                      f"The listing says {_fmt_dist(said)} from the sea, but the nearest coast is only about "
                                      f"{_fmt_dist(km)} away — MUCH CLOSER than stated: storms, surges and salinity may be worse "
                                      "than the listing implies. The coastline is approximate — ask the seller."), src
        if km <= said + max(1.5, 0.5 * said):
            return "consistent", tr(f"Tin ghi cách biển {_fmt_dist(said)}; đo được khoảng {_fmt_dist(km)} tới bờ biển gần nhất.",
                                    f"The listing says {_fmt_dist(said)} from the sea; measured about {_fmt_dist(km)} to the nearest coast."), src
        if km >= 2 * said + 3:
            return "contradicted", tr(f"Tin ghi cách biển {_fmt_dist(said)}, nhưng bờ biển gần nhất cách khoảng {_fmt_dist(km)}.",
                                      f"The listing says {_fmt_dist(said)} from the sea, but the nearest coast is about {_fmt_dist(km)} away."), src
        return "insufficient", tr(f"Tin ghi cách biển {_fmt_dist(said)}; đo được khoảng {_fmt_dist(km)} — lệch, nhưng đường bờ biển chỉ xấp xỉ.",
                                  f"The listing says {_fmt_dist(said)} from the sea; measured about {_fmt_dist(km)} — off, but the coastline is approximate."), src
    km = ev.get("river_km")                                     # near_river
    if km is None:
        return None
    gap_note = tr(" Kênh, rạch nhỏ có thể chưa có trên OpenStreetMap — hãy tự ra xem.",
                  " Small canals may be missing from OpenStreetMap — go and look.")
    if km == float("inf"):
        return "contradicted", tr(f"Tin ghi cách sông/kênh {_fmt_dist(said)}, nhưng OpenStreetMap không có sông/kênh nào trong 3 km.",
                                  f"The listing says {_fmt_dist(said)} from a river/canal, but OpenStreetMap has none within 3 km.") + gap_note, "OpenStreetMap"
    # Kiểm trên production 29/11/2026: tin "cách sông 1 km", sông/kênh gần nhất 130 m → từng chấm "Khớp". Gần sông hơn tin
    # ghi là rủi ro ngập / sạt bờ bị giấu — không được gọi là khớp. Không chấm thẳng "Mâu thuẫn" vì dòng nước gần nhất có thể
    # là kênh nhỏ còn "sông" trong tin là sông chính.
    if km < said / 3 and said - km >= 0.3:
        return "insufficient", tr(f"Tin ghi cách sông/kênh {_fmt_dist(said)}, nhưng trên bản đồ có sông/kênh chỉ cách khoảng "
                                  f"{_fmt_dist(km)} — GẦN HƠN NHIỀU so với tin: nếu đó là sông chính thì rủi ro ngập, sạt lở bờ "
                                  "cao hơn tin nói; nếu chỉ là kênh nhỏ thì hỏi rõ người bán.",
                                  f"The listing says {_fmt_dist(said)} from a river/canal, but the map shows one only about "
                                  f"{_fmt_dist(km)} away — MUCH CLOSER than stated: if it is the main river, flood and bank-"
                                  "collapse risk is higher than implied; if it is a small canal, ask the seller."), "OpenStreetMap"
    if km <= said + max(0.15, 0.5 * said):
        return "consistent", tr(f"Tin ghi cách sông/kênh {_fmt_dist(said)}; sông/kênh gần nhất cách khoảng {_fmt_dist(km)}.",
                                f"The listing says {_fmt_dist(said)} from a river/canal; the nearest is about {_fmt_dist(km)} away."), "OpenStreetMap"
    if km >= 3 * said + 0.5:
        return "contradicted", tr(f"Tin ghi cách sông/kênh {_fmt_dist(said)}, nhưng sông/kênh gần nhất trên bản đồ cách khoảng {_fmt_dist(km)}.",
                                  f"The listing says {_fmt_dist(said)} from a river/canal, but the nearest mapped one is about {_fmt_dist(km)} away.") + gap_note, "OpenStreetMap"
    return "insufficient", tr(f"Tin ghi cách sông/kênh {_fmt_dist(said)}; sông/kênh gần nhất trên bản đồ cách khoảng {_fmt_dist(km)}.",
                              f"The listing says {_fmt_dist(said)} from a river/canal; the nearest mapped one is about {_fmt_dist(km)} away.") + gap_note, "OpenStreetMap"


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;\n])\s+|\n+|[•\-–]\s+", text)
    return [p.strip(" .;!?") for p in parts if p and len(p.strip()) >= 3]


def clauses(sentence: str) -> list[str]:
    """Vế câu: tách theo dấu phẩy, chấm phẩy, hai chấm, ngoặc, gạch nối có khoảng trắng — và trước cụm giá không có dấu
    ngăn ("…không bao giờ ngập lụt chỉ 5tr/m2", tin thật Sịa 2/11/2026: đoạn trích dính cả giá). Chỉ đổi ĐOẠN TRÍCH;
    loại câu vẫn dò trên cả câu như cũ."""
    # Dấu phẩy GIỮA hai chữ số là dấu thập phân ("cách sông 1,2km"), không phải chỗ ngắt vế (kiểm 24/11/2026).
    parts = re.split(r"\s*(?:(?<!\d),(?!\d)|[;:()])\s*|\s+[-–—]\s+|\s+(?=(?:chỉ|giá|chi|gia)\s+\d)", sentence, flags=re.I)
    return [p.strip(" .!?") for p in parts if p and len(p.strip()) >= 2]


def extract(text: str) -> list[dict]:
    """Câu khẳng định trong tin đăng → [{type, sentence}] (một câu có thể chứa nhiều loại).

    `sentence` là ĐÚNG VẾ chứa khẳng định đó, không phải cả câu (báo cáo kiểm toàn bộ 12/10/2026, mục 7: "Gần
    sông" trích "Đất cao ráo" vì cả câu bị trích cho mọi loại). Mẫu vắt qua dấu phẩy thì trích cả câu."""
    out, seen = [], set()
    for s in sentences(text[:5000]):
        f = _strip_disclaimers(fold(s))
        cl = [(c, _strip_disclaimers(fold(c))) for c in clauses(s)]
        for typ, _vi, _en, pats in CLAIMS:
            if not any(re.search(p, f) for p in pats):
                continue
            quote = next((c for c, fc in cl if any(re.search(p, fc) for p in pats)), s)
            if (typ, quote) not in seen:
                seen.add((typ, quote))
                out.append({"type": typ, "sentence": quote})
    return out


def _label(typ: str) -> str:
    for t, vi, en, _ in CLAIMS:
        if t == typ:
            return tr(vi, en)
    return typ


# ------------------------------------------------------------------ bằng chứng

def _water(lat: float, lon: float) -> dict | None:
    from app import routes_water
    from app.services import cache_store, water_history as wh
    if not routes_water.gate()["passed"]:
        return None
    r = cache_store.get(wh.cache_key(lat, lon))
    return wh._annotate(r, lat, lon) if r and r.get("available") else None


def _nearest_river_km(lat: float, lon: float, radius_m: float = 3000.0) -> float | None:
    """Khoảng cách tới ĐIỂM GẦN NHẤT trên sông/kênh (không phải tâm đường — sông dài có tâm rất xa).

    Ưu tiên lưới sông/kênh OSM đóng gói (services/river_grid.py: tức thì, không phụ thuộc Overpass — trên Render
    Overpass hay 429/504 nên trước đây luôn ra "—"). Chỉ gọi Overpass khi không có lưới hoặc điểm nằm ngoài lưới."""
    from app.services import datasources as ds, osm, river_grid
    km = river_grid.nearest_km(lat, lon, radius_m)
    if km is not None:
        return km
    s, w, n, e = osm._bbox(lat, lon, radius_m)
    d = osm._query(f'[out:json][timeout:30];way["waterway"~"river|canal"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});out geom;')
    if d is None or "elements" not in d:
        return None
    best = None
    for el in d["elements"]:
        for p in el.get("geometry") or []:
            km = ds._haversine_km(lat, lon, p["lat"], p["lon"])
            best = km if best is None or km < best else best
    return round(best, 2) if best is not None else float("inf")


def evidence(lat: float, lon: float, types: set[str]) -> dict:
    """Chỉ lấy nguồn mà các câu cần — không gọi mạng thừa."""
    from app.services import datasources as ds, passport
    ev: dict = {}
    if types & {"no_flood", "high_ground"}:
        ev["water"] = _water(lat, lon)
        from app.services import water_history as wh
        w = ev["water"] or {}
        ev["urban"] = w.get("urban") if ev["water"] else wh.urban(lat, lon)
        ev["canopy"] = (w.get("canopy") if ev["water"] else wh.canopy(lat, lon)) if not ev["urban"] else None
        ev["cropland"] = w.get("cropland")
        if ev["urban"] or ev["canopy"]:
            ev["urban_ctx"], ev["urban_ctx_src"] = urban_context_src(lat, lon)
    if types & {"high_ground", "flat", "no_landslide"}:
        try:
            ev["terrain"] = passport.terrain(lat, lon)
        except Exception:               # noqa: BLE001
            ev["terrain"] = None
    if types & {"near_sea", "fresh_water"}:
        ev["coast_km"] = ds.distance_to_coast_km(lat, lon)
    if "fresh_water" in types:
        ev["salinity_zone"] = ds.salinity_zone(lat, lon)
    if "near_river" in types:
        try:
            ev["river_km"] = _nearest_river_km(lat, lon)
        except Exception:               # noqa: BLE001
            ev["river_km"] = None
    return ev


def urban_context(lat: float, lon: float) -> str:
    return urban_context_src(lat, lon)[0]


def urban_context_src(lat: float, lon: float) -> tuple[str, str]:
    """B5 (danh sách A–Z, 26/12/2026) — khi radar MÙ (nhà cửa, tán cây dày) vẫn nói được điều gì đó có nguồn: xếp hạng dễ ngập
    theo độ cao (mô hình đã qua cổng, data/ml/flood_susceptibility.json) + số bài báo ghi ĐÚNG huyện cũ này ngập (sổ lũ công
    khai). Không đổi kết luận — đây là ngữ cảnh, không phải số đo ngập của chính thửa. Lỗi / thiếu nguồn → chuỗi rỗng."""
    from app.services import flood_reports, flood_susceptibility as fs
    parts, srcs = [], []                 # rà mã PR #137: chỉ ghi nguồn nào THẬT SỰ góp câu
    try:
        r = fs.assess(lat, lon)
        if r:
            parts.append(fs.sentence(r))
            srcs.append(tr("độ cao (mô hình)", "elevation (model)"))
    except Exception:  # noqa: BLE001
        pass
    try:
        h = flood_reports.district_history(lat, lon)
        if h and h["n"]:
            ds_ = ", ".join(_vn_date(d) for d in h["dates"])
            parts.append(tr(f"Sổ lũ công khai có {h['n']} bài báo ghi ĐÚNG huyện cũ của thửa bị ngập (đợt {ds_}) — tin báo nêu huyện, "
                            "không chứng minh chính thửa này ngập.",
                            f"The public flood register has {h['n']} news report(s) naming the plot's former district as flooded "
                            f"(events {ds_}) — news names the district, not this exact plot."))
            srcs.append(tr("báo chí", "news"))
        elif h:
            parts.append(tr(f"Sổ lũ công khai ({h['registry_size']} bài) chưa có tin báo nêu đúng huyện này ngập — không có nghĩa là không ngập.",
                            f"The public flood register ({h['registry_size']} reports) has no news naming this district — that does not mean no flooding."))
            srcs.append(tr("sổ lũ công khai", "public flood register"))
    except Exception:  # noqa: BLE001
        pass
    try:                                   # điểm chặn 1: người dân báo ngập quanh điểm (≥ 3 người mới công bố)
        from app import db as _db
        from app.services import ground_flood
        with _db.SessionLocal() as ses:
            g = ground_flood.nearby(ses, lat, lon)
        if g["enough"]:
            parts.append(g["text"])
            srcs.append(tr("người dân báo (TerraTwin)", "local reports (TerraTwin)"))
    except Exception:  # noqa: BLE001
        pass
    return " ".join(parts), "".join(" · " + x for x in srcs)


def _vn_date(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return f"{int(d)}/{int(m)}/{y}"


def judge(typ: str, ev: dict, sentence: str = "") -> tuple[str, str, str]:
    """(verdict, bằng chứng, nguồn). verdict ∈ consistent | contradicted | insufficient.

    Khu đô thị (17/10/2026): radar không thấy ngập giữa nhà cửa → "không ngập"/"cao ráo" KHÔNG BAO GIỜ được chấm Khớp
    ở đó — hạ xuống Không đủ dữ liệu kèm lý do. Radar mà VẪN thấy nước (có đợt) thì "mâu thuẫn" vẫn đúng."""
    said = stated_km(typ, sentence) if typ in _DIST_KEY else None
    hit = _judge_stated(typ, said, ev) if said is not None else None
    if hit is not None:
        return hit
    if typ == "fresh_water" and not re.search(_NO_SALT, fold(sentence)):
        ev = {**ev, "_salt_soft": True}
    v, msg, src = _judge(typ, ev)
    u = ev.get("urban") or ev.get("canopy")          # radar mù: giữa nhà cửa, dưới tán cây dày
    crop = ev.get("cropland")
    if crop and typ in ("no_flood", "high_ground") and v == "contradicted":
        months = sorted({e["start"][5:7] for e in ((ev.get("water") or {}).get("events") or [])})
        msg += " " + crop["note"] + (tr(f" Tháng các đợt: {', '.join(months)}.", f" Event months: {', '.join(months)}.") if months else "")
    if typ == "no_flood" and v == "contradicted" and ev.get("water"):
        from app.services import flood_reports        # sổ lũ công khai: bằng chứng độc lập kèm radar (14/11/2026)
        w = ev["water"]
        extra = flood_reports.evidence(w.get("events") or [], season_only="n_in" in w)
        if extra:
            msg, src = msg + extra, src + tr(" · báo chí", " · news")
    radar_zero = typ == "no_flood" and v == "insufficient" and bool(ev.get("water")) and not (ev["water"].get("events") or [])
    ctx = ev.get("urban_ctx") or ""
    ctx_src = (ev.get("urban_ctx_src") or "") if ctx else ""
    if u and typ in ("no_flood", "high_ground") and (v == "consistent" or radar_zero):
        return ("insufficient", u["note"] + tr(f" (Phần đo được: {msg})", f" (What was measured: {msg})") + (" " + ctx if ctx else ""),
                "ESA WorldCover / Sentinel-1" + ctx_src)
    if u and typ in ("no_flood", "high_ground") and v == "insufficient" and not ev.get("water"):
        return "insufficient", u["note"] + (" " + ctx if ctx else ""), "ESA WorldCover" + ctx_src
    if u and ctx and typ in ("no_flood", "high_ground") and v == "insufficient":   # rà mã PR #137: có radar mà vẫn chưa kết luận
        return v, msg + " " + ctx, src + ctx_src
    return v, msg, src


def _judge(typ: str, ev: dict) -> tuple[str, str, str]:
    w, terr = ev.get("water"), ev.get("terrain")
    if typ in ("no_flood", "high_ground") and w and w.get("water_surface"):
        ws = w["water_surface"]
        return ("contradicted" if ws["pct"] >= 25 else "insufficient"), ws["note"], "Sentinel-1 RTC"
    if typ == "no_flood":
        if not w:
            return "insufficient", tr("Chưa đọc lịch sử nước radar cho thửa này — đọc lịch sử nước (thường 1–3 phút với thửa mới) rồi kiểm lại.",
                                      "Radar water history not read for this plot yet — read the water history (usually 1–3 min for a new plot) and re-check."), "Sentinel-1"
        if "n_in" in w:                                   # lớp mùa lũ (cổng đạt 17/10/2026)
            fsn = w["flood_season"]
            if w["n_in"] > 0:
                ins = [e["start"] for e in w["events"] if e.get("season") == "in"]
                return "contradicted", (tr(f"Radar ghi nhận nước phủ {w['n_in']} đợt TRONG mùa lũ của điểm (tháng {fsn['text']}, mưa ERA5 {fsn['window']}); gần nhất: {', '.join(ins[-3:])}.",
                                           f"Radar recorded water {w['n_in']} times IN the point's flood season (months {fsn['text']}, ERA5 rain {fsn['window']}); latest: {', '.join(ins[-3:])}.")
                                        + (tr(f" Thêm {w['n_out']} đợt ngoài mùa ({w['out_note']}).", f" Plus {w['n_out']} out-of-season event(s) ({w['out_note']}).") if w["n_out"] else "")), "Sentinel-1 RTC · ERA5"
            if w["n_out"] > 0:
                return "insufficient", tr(f"Radar thấy nước phủ {w['n_out']} đợt nhưng đều NGOÀI mùa lũ của điểm (tháng {fsn['text']}, mưa ERA5 {fsn['window']}) — {w['out_note']}; không đủ để kết luận đất bị ngập.",
                                          f"Radar saw water {w['n_out']} times but all OUTSIDE the point's flood season (months {fsn['text']}, ERA5 rain {fsn['window']}) — {w['out_note']}; not enough to conclude the land floods."), "Sentinel-1 RTC · ERA5"
        if w["n_events"] > 0:
            dates = ", ".join(e["start"] for e in w["events"][-3:])
            return "contradicted", tr(f"Radar ghi nhận nước phủ {w['n_events']} đợt từ {w['first'][:4]} (gần nhất: {dates}).",
                                      f"Radar recorded water {w['n_events']} times since {w['first'][:4]} (latest: {dates})."), "Sentinel-1 RTC"
        # 15/11/2026: KHÔNG chấm "khớp" nữa — hai phép kiểm hồ sơ công khai có đối chứng (water_records v1, v2) đều trượt,
        # và radar chụp lại 6–12 ngày một lần: "0 đợt" không đủ chứng minh đất không ngập.
        return "insufficient", tr(f"Radar không thấy đợt nước phủ nào trong {w['n_scenes']} cảnh từ {w['first'][:4]}, nhưng như vậy CHƯA ĐỦ để "
                                  "khẳng định đất không ngập: radar chụp lại 6–12 ngày một lần nên có thể lọt đợt ngập ngắn hoặc nông. "
                                  "Hỏi thêm hàng xóm hoặc cán bộ xã trước khi tin câu này.",
                                  f"Radar saw no water events in {w['n_scenes']} scenes since {w['first'][:4]}, but that is NOT ENOUGH to confirm "
                                  "the land never floods: radar revisits every 6–12 days and can miss short or shallow floods. "
                                  "Ask neighbours or the commune office before trusting this claim."), "Sentinel-1 RTC"
    if typ == "high_ground":
        if not terr:
            return "insufficient", tr("Không lấy được địa hình lúc này.", "Terrain unavailable right now."), "DEM"
        low = terr["lower_than_pct"]          # % điểm đo quanh thửa CAO HƠN thửa (passport.terrain)
        # chỉ đợt TRONG mùa lũ tính là "ướt" khi có lớp mùa lũ (nước tưới theo vụ không làm đất thành "thấp trũng")
        wet = (w or {}).get("n_in", (w or {}).get("n_events", 0))
        in_season = tr(" trong mùa lũ", " in the flood season") if "n_in" in (w or {}) else ""
        # Kiểm 7/11/2026 mục 5: "Thửa thấp hơn 38% đất trong bán kính" đọc như đất cao. Nói theo kiểu đếm được:
        # cứ 100 điểm đo quanh thửa thì bao nhiêu điểm cao hơn — và nếu mâu thuẫn là do nước thì nói thẳng là do nước.
        rk = terr.get("radius_km") or 5
        count = tr(f"cứ 100 điểm đo quanh thửa (bán kính {rk:g} km) thì {low} điểm cao hơn thửa",
                   f"of every 100 points measured around the plot (within {rk:g} km), {low} are higher than it")
        level = (tr("thửa trũng hơn hầu hết đất xung quanh", "the plot is lower than most surrounding land") if low >= 70
                 else tr("thửa cao hơn phần lớn đất xung quanh", "the plot is higher than most surrounding land") if low <= 30
                 else tr("thửa ở mức giữa so với đất xung quanh, không phải chỗ cao", "the plot sits mid-level, not on high ground"))
        if low >= 70 or wet >= 2:
            if wet >= 2 and low < 70:
                msg = tr(f"Mâu thuẫn chủ yếu vì radar thấy nước phủ thửa {wet} đợt{in_season}. Về địa hình, {level}: {count}.",
                         f"Contradicted mainly because radar saw water cover the plot {wet} times{in_season}. Terrain-wise, {level}: {count}.")
            else:
                msg = tr(f"Địa hình: {level} — {count}.", f"Terrain: {level} — {count}.")
                if wet:
                    msg += tr(f" Radar còn thấy nước phủ {wet} đợt{in_season}.", f" Radar also saw water {wet} time(s){in_season}.")
            return "contradicted", msg, "DEM + Sentinel-1"
        if low <= 30 and not wet:
            return "consistent", tr(f"Địa hình: {level} — {count} (cao độ {terr['elevation_m']} m).",
                                    f"Terrain: {level} — {count} (elevation {terr['elevation_m']} m)."), "DEM"
        msg = tr(f"Địa hình: {level} — {count}; không đủ để nói là cao ráo hay trũng.",
                 f"Terrain: {level} — {count}; not enough to call it high or low.")
        if wet:
            msg += tr(f" Radar thấy nước phủ {wet} đợt{in_season}.", f" Radar saw water {wet} time(s){in_season}.")
        return "insufficient", msg, "DEM"
    if typ == "flat":
        if not terr or terr.get("slope_deg") is None:
            return "insufficient", tr("Không lấy được độ dốc.", "Slope unavailable."), "DEM"
        sl = terr["slope_deg"]
        if sl <= 5:
            return "consistent", tr(f"Độ dốc {sl}°.", f"Slope {sl}°."), "DEM 90 m"
        if sl >= 15:
            return "contradicted", tr(f"Độ dốc {sl}° — không phải đất bằng.", f"Slope {sl}° — not flat."), "DEM 90 m"
        return "insufficient", tr(f"Độ dốc {sl}° — dốc nhẹ, DEM 90 m không đủ chi tiết để kết luận.",
                                  f"Slope {sl}° — gentle; a 90 m DEM is too coarse to conclude."), "DEM 90 m"
    if typ == "no_landslide":
        if not terr or terr.get("slope_deg") is None:
            return "insufficient", tr("Không lấy được độ dốc.", "Slope unavailable."), "DEM"
        sl = terr["slope_deg"]
        if sl >= 25:
            return "contradicted", tr(f"Độ dốc {sl}° — sườn dốc thuộc nhóm có nguy cơ sạt lở khi mưa lớn.",
                                      f"Slope {sl}° — a steep slope in the landslide-prone range in heavy rain."), "DEM 90 m"
        if sl < 10:
            return "consistent", tr(f"Độ dốc {sl}° — địa hình thoải.", f"Slope {sl}° — gentle terrain."), "DEM 90 m"
        return "insufficient", tr(f"Độ dốc {sl}° — cần khảo sát thực địa.", f"Slope {sl}° — needs a field survey."), "DEM 90 m"
    if typ == "near_sea":
        km = ev.get("coast_km")
        if km is None:
            return "insufficient", tr("Không tính được khoảng cách tới biển.", "Couldn't compute distance to the sea."), ""
        if km <= 5:
            return "consistent", tr(f"Cách bờ biển khoảng {km:.1f} km.", f"About {km:.1f} km from the coast."), tr("đường bờ biển xấp xỉ", "approximate coastline")
        if km >= 20:
            return "contradicted", tr(f"Cách bờ biển khoảng {km:.0f} km.", f"About {km:.0f} km from the coast."), tr("đường bờ biển xấp xỉ", "approximate coastline")
        return "insufficient", tr(f"Cách bờ biển khoảng {km:.0f} km — \"gần\" tuỳ cách hiểu.", f"About {km:.0f} km from the coast — \"near\" is subjective."), tr("đường bờ biển xấp xỉ", "approximate coastline")
    if typ == "near_river":
        km = ev.get("river_km")
        if km is None:
            return "insufficient", tr("Không tra được sông/kênh từ OpenStreetMap lúc này.", "Couldn't query rivers/canals from OpenStreetMap now."), "OpenStreetMap"
        if km == float("inf"):
            return "contradicted", tr("Không có sông/kênh nào trong 3 km theo OpenStreetMap.", "No river/canal within 3 km per OpenStreetMap."), "OpenStreetMap"
        if km <= 1:
            return "consistent", tr(f"Sông/kênh gần nhất cách khoảng {km * 1000:.0f} m.", f"Nearest river/canal about {km * 1000:.0f} m away."), "OpenStreetMap"
        return "insufficient", tr(f"Sông/kênh gần nhất cách khoảng {km:.1f} km.", f"Nearest river/canal about {km:.1f} km away."), "OpenStreetMap"
    if typ == "residential":
        return "insufficient", tr("Loại đất PHÁP LÝ (thổ cư, đất ở) chỉ có trên giấy chứng nhận — ảnh vệ tinh không kiểm được. Hãy xem sổ đỏ và tra quy hoạch.",
                                  "LEGAL land category (residential) is only on the land certificate — satellites can't verify it. Check the certificate and zoning."), ""
    if typ == "fresh_water":
        # Nâng cấp 24/11/2026: trước đây LUÔN "không đủ dữ liệu". Xâm nhập mặn từ biển kiểm được theo vùng + khoảng cách biển;
        # chất lượng nước giếng (phèn, sắt, mặn ngầm) thì vẫn phải thử tại chỗ — nói rõ cả hai.
        km, zone = ev.get("coast_km"), ev.get("salinity_zone")
        # Kiểm như người dùng 26/12/2026: Ba Tri (trong vùng mặn ĐBSCL, cách biển 12 km) — tin ghi "không nhiễm mặn" mà máy chỉ
        # "không đủ dữ liệu". Hạn mặn 2016, 2020 lấn 50–90 km vào sâu; trong vùng mặn và ≤ 25 km từ biển thì lời "không nhiễm
        # mặn" TRÁI với bản đồ vùng mặn — chỉ đúng khi người bán đưa được số đo độ mặn mùa khô (giếng khoan, ao trữ ngọt).
        if zone and km is not None and km <= SALT_CONTRA_KM and not ev.get("_salt_soft"):
            return "contradicted", tr(
                f"Thửa nằm TRONG vùng xâm nhập mặn nông nghiệp {zone}, chỉ cách biển khoảng {km:.0f} km — mùa khô (tháng 2–4) "
                "mặn vào kênh rạch gần như năm nào cũng có, nặng nhất 2016, 2020. Lời \"không nhiễm mặn\" chỉ đúng nếu người bán "
                "đưa được số đo độ mặn mùa khô (giếng khoan, ao trữ ngọt) — hãy hỏi và tự đo.",
                f"The plot is INSIDE the {zone} agricultural salinity zone, only about {km:.0f} km from the sea — in the dry season "
                "(Feb–Apr) salt water reaches the canals almost every year, worst in 2016 and 2020. \"No salinity\" only holds if the "
                "seller can show dry-season salinity readings (drilled well, fresh-water pond) — ask and measure."), tr("vùng mặn TerraTwin · đường bờ biển xấp xỉ", "TerraTwin salinity zones · approximate coastline")
        if zone:
            return "insufficient", tr(
                f"Thửa nằm trong vùng xâm nhập mặn nông nghiệp {zone} (cách biển khoảng {km:.0f} km). Mùa khô (tháng 2–4) "
                "mặn có thể vào kênh rạch, nặng nhất các năm 2016, 2020 — \"nước ngọt quanh năm\" phải kiểm bằng máy đo độ mặn "
                "vào mùa khô và hỏi người dân các năm hạn mặn.",
                f"The plot is inside the {zone} agricultural salinity zone (about {km:.0f} km from the sea). In the dry season "
                "(Feb–Apr) salt water can enter the canals, worst in 2016 and 2020 — \"fresh water all year\" must be checked with "
                "a salinity meter in the dry season and by asking residents about drought years."), tr("vùng mặn TerraTwin · đường bờ biển xấp xỉ", "TerraTwin salinity zones · approximate coastline")
        if km is not None and km >= 30:
            return "consistent", tr(
                f"Ngoài vùng xâm nhập mặn nông nghiệp, cách biển khoảng {km:.0f} km — mặn từ biển khó vào tới đây. Chất lượng "
                "nước giếng (phèn, sắt, nhiễm bẩn) vẫn cần thử tại chỗ.",
                f"Outside the agricultural salinity zones, about {km:.0f} km from the sea — sea water is unlikely to reach here. "
                "Well-water quality (alum, iron, contamination) still needs an on-site test."), tr("vùng mặn TerraTwin · đường bờ biển xấp xỉ", "TerraTwin salinity zones · approximate coastline")
        if km is not None:
            return "insufficient", tr(
                f"Cách biển khoảng {km:.0f} km — nước giếng ven biển có thể lợ. Thử nước giếng thực tế, nhất là mùa khô.",
                f"About {km:.0f} km from the sea — coastal well water can be brackish. Test the well water, especially in the dry season."), tr("đường bờ biển xấp xỉ", "approximate coastline")
        return "insufficient", tr("Chưa có số đo độ mặn tại chỗ — TerraTwin chỉ có ước lượng mô hình, không đủ để xác nhận \"nước ngọt\". Thử nước giếng thực tế.",
                                  "No on-site salinity measurement — TerraTwin only has a model estimate, not enough to confirm \"fresh water\". Test the well water."), ""
    return "insufficient", "", ""


_NO_SALT = r"khong (bi )?(nhiem )?man"   # rà mã PR #137: "có giếng khoan nước ngọt" có thể thật (nước ngầm) — chỉ lời phủ định mặn mới mâu thuẫn
SALT_CONTRA_KM = 25.0   # trong vùng mặn + gần biển hơn mức này → "không nhiễm mặn" là mâu thuẫn

_ORDER = {"location": -1, "no_flood": 0, "high_ground": 1, "no_landslide": 2, "flat": 3, "near_river": 4, "near_sea": 5}


def _lower1(s: str) -> str:
    return s[:1].lower() + s[1:] if s[:2] != s[:2].upper() else s       # giữ nguyên chữ viết tắt (ESA, OSM…)


def headline(rows: list[dict], ev: dict, needs_water: bool) -> dict | None:
    """MỘT CÂU đầu kết quả cho người định mua (việc b, 2/11/2026): câu tin viết mà dữ liệu trái nhất, nói bằng lời thường —
    ngập thì dùng đúng câu của lịch sử nước (`water_history.plain`). Không có câu nào trái thì nói vậy, kèm lời nhắc khớp
    dữ liệu chưa phải bảo đảm. Chỉ diễn đạt lại phán quyết từng câu, không đổi phán quyết."""
    if not rows:
        return None
    bad = sorted((r for r in rows if r["verdict"] == "contradicted"), key=lambda r: _ORDER.get(r["type"], 9))
    if bad:
        top = bad[0]
        if top["type"] == "location":     # lệch vị trí: mọi câu khác đang được kiểm ở SAI chỗ — nói thẳng, đứng đầu
            text = top["evidence"]
            if len(bad) > 1:
                text += tr(f" (Thêm {len(bad) - 1} câu khác trái với dữ liệu ở điểm đang chọn.)",
                           f" ({len(bad) - 1} more claim(s) contradict the data at the selected point.)")
            return {"level": "bad", "text": text}
        p = (ev.get("water") or {}).get("plain") or {}
        why = p["short"] if top["type"] in ("no_flood", "high_ground") and p.get("level") == "water" else top["evidence"]
        text = tr(f"Tin viết “{top['sentence']}” — nhưng {_lower1(why)}", f"The listing says “{top['sentence']}” — but {_lower1(why)}")
        if len(bad) > 1:
            text += tr(f" Thêm {len(bad) - 1} câu khác cũng trái với dữ liệu đo.", f" {len(bad) - 1} more claim(s) also contradict the data.")
        return {"level": "bad", "text": text}
    if needs_water:
        return {"level": "wait", "text": tr("Câu về ngập cần lịch sử nước của thửa — bấm đọc bên dưới (thường 1–3 phút), xong sẽ tự đối chiếu lại.",
                                            "The flood claim needs the plot's water history — read it below (usually 1–3 min); it re-checks by itself.")}
    blind = ev.get("urban") or ev.get("canopy")
    wet = next((r for r in rows if r["type"] in ("no_flood", "high_ground") and r["verdict"] == "insufficient"), None)
    if blind and wet:
        what = tr("nhà cửa", "buildings") if ev.get("urban") else tr("tán cây dày", "dense trees")
        return {"level": "na", "text": tr(f"Tin viết “{wet['sentence']}” — vệ tinh KHÔNG kiểm được câu này: thửa ở giữa {what}, radar không "
                                          "nhìn thấy nước ở đó. Hỏi người dân hoặc chính quyền địa phương trước khi đặt cọc.",
                                          f"The listing says “{wet['sentence']}” — satellites CANNOT check this: the plot is among {what}, "
                                          "where radar can't see water. Ask residents or the local authority before paying a deposit.")}
    ok = sum(1 for r in rows if r["verdict"] == "consistent")
    na = len(rows) - ok
    if ok:
        return {"level": "ok", "text": tr(f"Chưa thấy câu nào trong tin trái với dữ liệu đo ({ok} câu khớp, {na} câu chưa đủ dữ liệu). "
                                          "Khớp dữ liệu chưa phải bảo đảm — vẫn xem sổ đỏ và hỏi người dân trước khi đặt cọc.",
                                          f"No claim in the listing contradicts the measured data ({ok} consistent, {na} not enough data). "
                                          "Consistent is not a guarantee — still check the certificate and ask residents before paying a deposit.")}
    return {"level": "na", "text": tr("Dữ liệu vệ tinh chưa đủ để kiểm các câu trong tin này — lý do từng câu ở dưới; hỏi người dân và xem sổ đỏ.",
                                      "Satellite data is not enough to check this listing's claims — reasons below; ask residents and check the certificate.")}


def check(text: str, lat: float, lon: float) -> dict:
    from app.services import region
    claims = extract(text)
    ev = evidence(lat, lon, {c["type"] for c in claims}) if claims else {}
    # Điểm nằm TRÊN mặt nước thường xuyên (16/10/2026: giữa sông Thu Bồn, 0 đợt nước chỉ vì nước có quanh năm):
    # câu "không ngập"/"cao ráo" mâu thuẫn với chính vị trí, không được chấm "khớp".
    on_water = region.inland_water(lat, lon) if any(c["type"] in ("no_flood", "high_ground") for c in claims) else None
    rows = []
    for c in claims:
        verdict, msg, src = judge(c["type"], ev, c["sentence"])
        if on_water and c["type"] in ("no_flood", "high_ground"):
            verdict, src = "contradicted", "ESA WorldCover / Sentinel-1"
            msg = tr("Điểm đang chọn nằm trên mặt nước thường xuyên (sông/kênh/ao): ", "The selected point is on permanent water (river/canal/pond): ") + "; ".join(on_water["why"]) + "."
        rows.append({**c, "label": _label(c["type"]), "verdict": verdict, "evidence": msg, "source": src})
    # 3/12/2026 — câu "vị trí": huyện/tỉnh tin ghi có chứa thửa đang kiểm không (services/listing_place.py).
    from app.services import listing_place
    where = listing_place.judge(text, lat, lon)
    if where:
        rows.insert(0, {**where, "label": tr("Vị trí (huyện/tỉnh tin ghi)", "Location (district/province in the listing)")})
    count = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("consistent", "contradicted", "insufficient")}
    # Câu về ngập/cao ráo cần lịch sử nước radar; chưa đọc thì giao diện mời đọc (~2 phút) rồi tự đối chiếu lại.
    needs_water = any(r["type"] in ("no_flood", "high_ground") for r in rows) and not ev.get("water")
    needs_water = needs_water and not on_water
    # P2-2 (kiểm A–Z 21/11/2026): câu thổ cư/quy hoạch "Không đủ dữ liệu" → chỉ cổng tra quy hoạch CHÍNH THỨC của tỉnh.
    # Khoá riêng ở cấp trên — KHÔNG nằm trong từng câu, nên không vào nội dung hồ sơ đã ký (dossier.listing_section).
    # v1.25.0 (đợt G2): chữ tin tự nói ra rủi ro giấy tờ (vi bằng, giấy tay, sổ chung, lộ giới…) — services/listing_risk.py
    from app.services import listing_risk
    paper = listing_risk.scan(text)
    zoning = None
    if any(r["type"] == "residential" and r["verdict"] == "insufficient" for r in rows) or             any(i["id"] in ("quy_hoach", "nong_nghiep", "gop_von") for i in paper["items"]):
        from app.services import zoning_portals
        zoning = zoning_portals.for_point(lat, lon)
    flood_bad = any(r["type"] in ("no_flood", "high_ground") and r["verdict"] == "contradicted" for r in rows)
    # v1.29.0 (đợt G6): giá/m² trong tin so với giá rao đất cùng cỡ cùng huyện (services/price_ref.py); giá thấp thì nối với
    # chính những dấu hiệu vừa tìm ở tin này — lý do đất có thể rẻ
    from app.services import alternatives, listing_fields, listing_hype, price_ref
    fields = listing_fields.read(text)                       # v1.32.0: CRF — giá/diện tích đọc đúng hơn luật
    price = price_ref.compare(text, lat, lon, fields)
    if price.get("verdict") in ("very_low", "low"):
        why = []
        if flood_bad:
            why.append(tr("radar bác câu “không ngập / cao ráo” của tin", "the radar contradicts the listing's “no flooding / high ground”"))
        hi = [i["label"] for i in paper["items"] if i.get("severity") == "high"]
        if hi:
            why.append(tr("rủi ro giấy tờ mức cao: ", "high paperwork risk: ") + ", ".join(hi[:3]))
        if any(i["id"] in ("quy_hoach", "nong_nghiep") for i in paper["items"]):
            why.append(tr("tin nhắc quy hoạch / đất nông nghiệp", "the listing mentions zoning / farmland"))
        price["linked"] = why
    # v1.27.0 (đợt G4): các bước mua đất an toàn, xếp tô-pô theo dấu hiệu vừa tìm (services/buy_steps.py)
    from app.services import buy_steps
    steps = buy_steps.plan({i["id"] for i in paper["items"]}, flood_contradicted=flood_bad,
                           the_chap_phrases={ph for i in paper["items"] if i["id"] == "the_chap" for ph in i["phrases"]},
                           price_low=price.get("verdict") == "very_low")
    # v1.30.0 (đợt G6): câu nên hỏi người bán — mỗi câu từ một dấu hiệu của chính tin này (services/seller_questions.py)
    from app.services import seller_questions
    questions = seller_questions.build(rows, paper, price)
    # v1.32.0 (đợt G7): thẻ thông tin đọc bằng CRF (chỉ trường đã đạt ngưỡng) + tin tự mâu thuẫn; khu vực thay thế khi có rủi ro
    hype = listing_hype.assess(text)
    alt = (alternatives.suggest(lat, lon, price.get("ppm2"), plot_wet=flood_bad or None)
           if flood_bad or price.get("verdict") == "very_low" else None)
    res = {"claims": rows, "counts": count, "location": {"lat": lat, "lon": lon}, "needs_water": needs_water, "buy_steps": steps,
            "on_water": on_water, "headline": headline(rows, ev, needs_water), "zoning": zoning, "paper": paper, "price": price,
            "questions": questions, "fields": fields, "alternatives": alt, "hype": hype,
            "note": tr("Đối chiếu từ dữ liệu đo, lời văn trung lập — không phải kết luận pháp lý về người bán. "
                       "Nội dung tin đăng không được lưu.",
                       "Compared against measured data, in neutral wording — not a legal finding about the seller. "
                       "The listing text is not stored.")}
    # v1.47.0: phiếu kiểm đất 30 giây — kết luận trước, cờ theo 6 mặt, khoảng giá để trả giá (services/land_card.py)
    try:
        from app.services import land_card
        res["card"] = land_card.build(res)
    except Exception:  # noqa: BLE001 — phiếu hỏng không được làm hỏng phần kiểm, nhưng phải để lại dấu vết (rà mã PR #142)
        import logging
        logging.getLogger("terratwin.land_card").exception("land_card.build hỏng")
        res["card"] = None
    return res
