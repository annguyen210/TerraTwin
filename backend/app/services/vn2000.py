"""TOẠ ĐỘ GÓC THỬA TRÊN SỔ ĐỎ → VỊ TRÍ THẬT (v1.63.0, 30/12/2026).

Vì sao: chiêu lừa hay gặp khi mua đất là "lô đất có diện tích bằng với lô đã cọc, nhưng vị trí lại không nằm ở chỗ đã xem"
(báo chí, diễn đàn nhà đất); người mua được khuyên đối chiếu "hình thể thửa đất trên giấy chứng nhận và thực tế" nhưng toạ độ in
trên sổ là hệ VN-2000 (X, Y theo mét) — phải dùng app riêng để đổi. Ngân hàng cũng gặp "hồ sơ thế chấp khác xa thực tế".

Tính chuyển (không cần thư viện ngoài, đối chiếu với PROJ/EPSG trong bài kiểm):
  · Hệ VN-2000: elipxoit WGS-84, lưới chiếu UTM múi 3° cho bản đồ địa chính, k0 = 0,9999, dịch Đông 500 000 m
    (Thông tư 973/2001/TT-TCĐC; EPSG 5896–5899, 9205–9218). Kinh tuyến trục THEO TỈNH (ranh tỉnh cũ, trước sáp nhập 2025).
  · VN-2000 → WGS-84: 7 tham số Quyết định 05/2007/QĐ-BTNMT (EPSG:6960, quy ước khung toạ độ "coordinate frame").
Không biết tỉnh: thử từng kinh tuyến trục, giữ kết quả rơi đúng vào tỉnh dùng kinh tuyến đó (ranh 2020) — tự nhất quán.

Giới hạn nói thẳng: toạ độ sổ đúng tới mức đo đạc của sổ (thường vài chục cm – vài mét); ảnh vệ tinh nền có thể lệch vài mét;
sổ cũ (trước khoảng 2009) có thể dùng hệ HN-72 — không đổi được bằng công thức này. Đây là ĐỐI CHIẾU vị trí, không thay đo đạc
địa chính hay xác minh của Văn phòng đăng ký đất đai.
"""
from __future__ import annotations

import math
import re

A = 6378137.0
F = 1 / 298.257223563
E2 = F * (2 - F)
K0 = 0.9999
FE = 500000.0

# Kinh tuyến trục (độ thập phân) theo tỉnh cũ — 53 tỉnh theo vùng áp dụng EPSG 5899/9205–9218, 10 tỉnh còn lại dùng múi chuẩn
# 105°00' (EPSG 5897) và 108°00' (EPSG 5898); khớp Thông tư 973/2001/TT-TCĐC.
MERIDIAN: dict[str, float] = {
    "Lai Châu": 103.0, "Điện Biên": 103.0,
    "Sơn La": 104.0,
    "Kiên Giang": 104.5, "Cà Mau": 104.5,
    "Lào Cai": 104.75, "Yên Bái": 104.75, "Phú Thọ": 104.75, "Nghệ An": 104.75, "An Giang": 104.75,
    "Hà Nội": 105.0, "Hà Nam": 105.0, "Ninh Bình": 105.0, "Thanh Hóa": 105.0, "Vĩnh Phúc": 105.0, "Đồng Tháp": 105.0,
    "Cần Thơ": 105.0, "Hậu Giang": 105.0, "Bạc Liêu": 105.0,
    "Hà Giang": 105.5, "Bắc Ninh": 105.5, "Hưng Yên": 105.5, "Hải Dương": 105.5, "Nam Định": 105.5, "Thái Bình": 105.5,
    "Hà Tĩnh": 105.5, "Tây Ninh": 105.5, "Vĩnh Long": 105.5, "Trà Vinh": 105.5, "Sóc Trăng": 105.5,
    "Cao Bằng": 105.75, "Long An": 105.75, "Tiền Giang": 105.75, "Bến Tre": 105.75, "Hải Phòng": 105.75,
    "TP Hồ Chí Minh": 105.75, "Bình Dương": 105.75,
    "Tuyên Quang": 106.0, "Hòa Bình": 106.0, "Quảng Bình": 106.0,
    "Quảng Trị": 106.25, "Bình Phước": 106.25,
    "Bắc Kạn": 106.5, "Thái Nguyên": 106.5,
    "Bắc Giang": 107.0, "Thừa Thiên Huế": 107.0,
    "Lạng Sơn": 107.25,
    "Kon Tum": 107.5,
    "Quảng Ninh": 107.75, "Đồng Nai": 107.75, "Bà Rịa – Vũng Tàu": 107.75, "Quảng Nam": 107.75, "Lâm Đồng": 107.75,
    "Đà Nẵng": 107.75,
    "Quảng Ngãi": 108.0,
    "Phú Yên": 108.5, "Gia Lai": 108.5, "Đắk Lắk": 108.5, "Đắk Nông": 108.5, "Bình Thuận": 108.5,
    "Khánh Hòa": 108.25, "Bình Định": 108.25, "Ninh Thuận": 108.25,
}

# Quyết định 05/2007/QĐ-BTNMT — VN-2000 → WGS-84 (m, giây cung, ppm), quy ước "coordinate frame" (EPSG:6960)
HELMERT = (-191.90441429, -39.30318279, -111.45032835, -0.00928836, 0.01975479, -0.00427372, 0.252906278)


def _tm_inverse(northing: float, easting: float, lon0: float) -> tuple[float, float]:
    """Nghịch chiếu Transverse Mercator (chuỗi Krüger bậc 6, sai số cỡ mm trong múi 3°) → (vĩ độ, kinh độ) trên elipxoit."""
    n = F / (2 - F)
    a_ = A / (1 + n) * (1 + n ** 2 / 4 + n ** 4 / 64 + n ** 6 / 256)
    beta = [n / 2 - 2 * n ** 2 / 3 + 37 * n ** 3 / 96 - n ** 4 / 360 - 81 * n ** 5 / 512 + 96199 * n ** 6 / 604800,
            n ** 2 / 48 + n ** 3 / 15 - 437 * n ** 4 / 1440 + 46 * n ** 5 / 105 - 1118711 * n ** 6 / 3870720,
            17 * n ** 3 / 480 - 37 * n ** 4 / 840 - 209 * n ** 5 / 4480 + 5569 * n ** 6 / 90720,
            4397 * n ** 4 / 161280 - 11 * n ** 5 / 504 - 830251 * n ** 6 / 7257600,
            4583 * n ** 5 / 161280 - 108847 * n ** 6 / 3991680,
            20648693 * n ** 6 / 638668800]
    xi = northing / (K0 * a_)
    eta = (easting - FE) / (K0 * a_)
    xi_p, eta_p = xi, eta
    for j, b in enumerate(beta, start=1):
        xi_p -= b * math.sin(2 * j * xi) * math.cosh(2 * j * eta)
        eta_p -= b * math.cos(2 * j * xi) * math.sinh(2 * j * eta)
    chi = math.asin(math.sin(xi_p) / math.cosh(eta_p))
    lam = math.atan2(math.sinh(eta_p), math.cos(xi_p))
    # vĩ độ hình học từ vĩ độ bảo giác (lặp Newton, hội tụ < 1e-12)
    e = math.sqrt(E2)
    tau_p = math.tan(chi)
    tau = tau_p
    for _ in range(8):
        sig = math.sinh(e * math.atanh(e * tau / math.sqrt(1 + tau ** 2)))
        tp = tau * math.sqrt(1 + sig ** 2) - sig * math.sqrt(1 + tau ** 2)
        d = (tau_p - tp) / math.sqrt(1 + tp ** 2) * (1 + (1 - E2) * tau ** 2) / ((1 - E2) * math.sqrt(1 + tau ** 2))
        tau += d
        if abs(d) < 1e-14:
            break
    return math.degrees(math.atan(tau)), lon0 + math.degrees(lam)


def _helmert(lat: float, lon: float) -> tuple[float, float]:
    """Kinh vĩ độ VN-2000 → WGS-84 (7 tham số, coordinate frame, độ cao 0)."""
    phi, lam = math.radians(lat), math.radians(lon)
    N = A / math.sqrt(1 - E2 * math.sin(phi) ** 2)
    X = N * math.cos(phi) * math.cos(lam)
    Y = N * math.cos(phi) * math.sin(lam)
    Z = N * (1 - E2) * math.sin(phi)
    tx, ty, tz, rx, ry, rz, s = HELMERT
    rx, ry, rz = (math.radians(v / 3600.0) for v in (rx, ry, rz))
    m = 1 + s * 1e-6
    X2 = tx + m * (X + rz * Y - ry * Z)
    Y2 = ty + m * (-rz * X + Y + rx * Z)
    Z2 = tz + m * (ry * X - rx * Y + Z)
    p = math.hypot(X2, Y2)
    lon2 = math.atan2(Y2, X2)
    phi2 = math.atan2(Z2, p * (1 - E2))
    for _ in range(10):
        N2 = A / math.sqrt(1 - E2 * math.sin(phi2) ** 2)
        h = p / math.cos(phi2) - N2
        nxt = math.atan2(Z2, p * (1 - E2 * N2 / (N2 + h)))
        if abs(nxt - phi2) < 1e-13:
            phi2 = nxt
            break
        phi2 = nxt
    return math.degrees(phi2), math.degrees(lon2)


def to_wgs84(x_north: float, y_east: float, lon0: float) -> tuple[float, float]:
    """Một điểm toạ độ sổ đỏ (X bắc, Y đông, mét) + kinh tuyến trục → (vĩ độ, kinh độ) WGS-84 như Google Maps."""
    return _helmert(*_tm_inverse(x_north, y_east, lon0))


def _num(s: str) -> float | None:
    s = s.strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", s):        # 2.345.678,90 (kiểu Việt)
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d+", s):                        # 2345678,90
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def skipped_lines(text: str) -> list[int]:
    """Dòng CÓ SỐ LỚN nhưng không đọc thành cặp X–Y (thiếu một góc làm sai hình thể — rà mã PR #161)."""
    out = []
    for i, line in enumerate((text or "").splitlines(), start=1):
        nums = [v for v in (_num(t) for t in re.findall(r"\d+(?:[.,]\d+)*", line)) if v is not None]
        has_pair = any(900_000 <= v <= 2_700_000 for v in nums) and any(300_000 <= v < 900_000 for v in nums)
        if not has_pair and any(v >= 10_000 for v in nums):
            out.append(i)
    return out


def valid_point(x: float, y: float) -> bool:
    return math.isfinite(x) and math.isfinite(y) and 900_000 <= x <= 2_700_000 and 300_000 <= y < 900_000


def parse_points(text: str) -> list[tuple[float, float]]:
    """Bảng toạ độ góc thửa dán / đọc từ ảnh sổ → [(X bắc, Y đông)]. Nhận "1  2345678.90  567890.12", "X: … Y: …", dấu phẩy
    hoặc chấm. X hợp lệ 900 000–2 700 000 m (Việt Nam), Y 300 000–700 000 m (trong múi 3°)."""
    pts: list[tuple[float, float]] = []
    for line in (text or "").splitlines():
        nums = [v for v in (_num(t) for t in re.findall(r"\d+(?:[.,]\d+)*", line)) if v is not None]
        xs = [v for v in nums if 900_000 <= v <= 2_700_000]
        ys = [v for v in nums if 300_000 <= v < 900_000]
        if xs and ys:
            pts.append((xs[0], ys[0]))
    out: list[tuple[float, float]] = []
    for p in pts:                                   # bỏ điểm lặp liền nhau (điểm khép kín cuối bảng)
        if not out or (abs(out[-1][0] - p[0]) > 1e-3 or abs(out[-1][1] - p[1]) > 1e-3):
            out.append(p)
    if len(out) > 2 and abs(out[0][0] - out[-1][0]) < 1e-3 and abs(out[0][1] - out[-1][1]) < 1e-3:
        out.pop()
    return out


def _area_m2(pts: list[tuple[float, float]]) -> float:
    """Diện tích theo toạ độ phẳng VN-2000 (công thức Gauss) — đúng cách sổ đỏ tính diện tích."""
    s = 0.0
    for i, (x1, y1) in enumerate(pts):
        x2, y2 = pts[(i + 1) % len(pts)]
        s += y1 * x2 - y2 * x1
    return abs(s) / 2.0


def _dist_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    k = math.pi / 180
    dx = (lon2 - lon1) * k * math.cos((lat1 + lat2) / 2 * k) * 6371008.8
    dy = (lat2 - lat1) * k * 6371008.8
    return math.hypot(dx, dy)


def province_in_text(text: str) -> str | None:
    """Tên tỉnh CŨ in trên sổ (địa chỉ thửa đất) — so khớp không dấu; nhiều tỉnh cùng xuất hiện (vd địa chỉ chủ ở tỉnh khác)
    thì không chọn (None)."""
    import unicodedata

    def fold(x: str) -> str:
        x = unicodedata.normalize("NFD", x.lower().replace("đ", "d"))
        return re.sub(r"\s+", " ", "".join(c for c in x if unicodedata.category(c) != "Mn"))
    t = fold(text or "")
    alias = {"TP Hồ Chí Minh": ("ho chi minh",), "Bà Rịa – Vũng Tàu": ("ba ria", "vung tau"), "Thừa Thiên Huế": ("thua thien hue",)}
    hit = {p for p in MERIDIAN if any(a in t for a in alias.get(p, (fold(p),)))}
    return hit.pop() if len(hit) == 1 else None


HINT_KM = 10.0          # hai kinh tuyến trục kề nhau cách 0,25° ≈ 26 km — GPS đứng ở thửa chỉ lệch vài chục mét


def locate(points: list[tuple[float, float]], province: str | None = None, area_m2: float | None = None,
           here: tuple[float, float] | None = None) -> dict:
    """Đổi các góc thửa sang WGS-84 và đối chiếu: diện tích theo toạ độ vs diện tích ghi trên sổ, khoảng cách tới chỗ người
    dùng đang đứng (GPS).

    Kinh tuyến trục: tỉnh người dùng chọn → nếu không, tỉnh duy nhất mà toạ độ rơi đúng vào (tự nhất quán) → nếu NHIỀU tỉnh cùng
    nhất quán (đo 30/12/2026: toạ độ một thửa ở Hà Nội đổi theo kinh tuyến Sơn La cũng rơi vào Sơn La, lệch 104 km) thì dùng vị trí
    GPS làm gợi ý (≤ HINT_KM), còn không thì KHÔNG đoán — trả danh sách để người dùng chọn tỉnh."""
    from app.services import flood_reports
    if len(points) < 3:
        return {"ok": False, "reason": "need_3_points", "n_points": len(points)}
    rings: dict[float, list] = {}

    def ring_of(lon0: float):
        if lon0 not in rings:
            rings[lon0] = [to_wgs84(x, y, lon0) for x, y in points]
        r = rings[lon0]
        return r, sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)
    how = "chosen"
    if province in MERIDIAN:
        prov = province
    else:
        matches = []
        for p in sorted(MERIDIAN, key=lambda k: MERIDIAN[k]):
            _r, la, lo = ring_of(MERIDIAN[p])
            loc = flood_reports.locate(la, lo)
            if loc and loc["province"] == p:
                matches.append((p, la, lo))
        if not matches:
            return {"ok": False, "reason": "no_province_match", "n_points": len(points)}
        cands = [{"province": p, "lat": round(la, 5), "lon": round(lo, 5)} for p, la, lo in matches]
        if here:
            near = sorted(matches, key=lambda m: _dist_m(here[0], here[1], m[1], m[2]))
            if _dist_m(here[0], here[1], near[0][1], near[0][2]) <= HINT_KM * 1000:
                prov, how = near[0][0], "gps_hint"
            elif len(matches) == 1:
                prov, how = matches[0][0], "unique"
            else:
                return {"ok": False, "reason": "ambiguous", "candidates": cands, "n_points": len(points)}
        elif len(matches) == 1:
            prov, how = matches[0][0], "unique"
        else:
            return {"ok": False, "reason": "ambiguous", "candidates": cands, "n_points": len(points)}
    lon0 = MERIDIAN[prov]
    ring, clat, clon = ring_of(lon0)
    loc = flood_reports.locate(clat, clon)
    area = _area_m2(points)
    out = {"ok": True, "province": prov, "how": how, "meridian": lon0, "n_points": len(points),
           "polygon": [[round(lon, 7), round(lat, 7)] for lat, lon in ring],
           "centroid": {"lat": round(clat, 6), "lon": round(clon, 6)},
           "district_at_centroid": (loc or {}).get("district_key"), "province_at_centroid": (loc or {}).get("province"),
           "area_m2_from_coords": round(area, 1)}
    if loc and loc["province"] != prov:
        out["province_mismatch"] = True                    # toạ độ đổi theo tỉnh đã chọn lại rơi sang tỉnh khác → chọn sai tỉnh?
    if area_m2:
        out["area_m2_declared"] = float(area_m2)
        out["area_diff_pct"] = round(100.0 * (area - float(area_m2)) / float(area_m2), 1)
    if here:
        out["here"] = {"lat": here[0], "lon": here[1], "distance_to_centroid_m": round(_dist_m(here[0], here[1], clat, clon), 1),
                       "inside": _inside(here, ring)}
    return out


def _inside(pt: tuple[float, float], ring: list[tuple[float, float]]) -> bool:
    lat, lon = pt
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi = ring[i]
        yj, xj = ring[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-30) + xi:
            c = not c
        j = i
    return c
