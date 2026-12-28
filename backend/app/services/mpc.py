"""Ảnh Sentinel-2 KHÔNG CẦN KHOÁ, qua Microsoft Planetary Computer.

VÌ SAO CÓ TỆP NÀY. Năm mũi nhọn quang học (sâu bệnh, sinh trưởng, carbon, thiệt
hại sau bão, xây dựng trái phép) đã viết xong từ lâu nhưng nằm im vì chờ một
khoá Copernicus. Người dùng mở app lên thấy "5 mục chưa đủ dữ liệu" và kết luận
phần mềm sơ sài — họ kết luận đúng với thứ họ được cho xem.

Planetary Computer phục vụ ĐÚNG bộ dữ liệu Sentinel-2 L2A đó, công khai, không
đăng ký, và có sẵn dịch vụ tính thống kê ngay trên máy chủ. Nghĩa là chất lượng
dữ liệu KHÔNG đổi — chỉ đổi chỗ lấy. Không có sự đánh đổi nào bị giấu ở đây.

ĐÃ KIỂM CHỨNG BẰNG SỐ trước khi tin, vì một API trả về 200 chưa có nghĩa là nó
trả về đúng:
    ruộng Bến Tre   NDVI 0,441   ✓ hợp lý cho đất nông nghiệp
    đô thị TP.HCM   NDVI 0,129   ✓ hợp lý cho bê tông dày đặc
Lần thử đầu ra 0,015 và tôi suýt kết luận API hỏng — hoá ra toạ độ tôi chọn rơi
đúng giữa sông Hàm Luông. API đúng, phép thử của tôi sai.

ĐÁNH ĐỔI THẬT, nói ra chứ không giấu:
  · Copernicus Statistics API gộp cả chuỗi thời gian vào MỘT lời gọi. Ở đây
    phải gọi riêng từng ảnh, nên chậm hơn — bù lại bằng chạy song song và cache.
  · Che mây: máy chủ này không nhận biểu thức lồng điều kiện, nên không lọc
    được từng điểm ảnh ngay trong công thức. Thay vào đó dò lớp SCL riêng cho
    ĐÚNG THỬA rồi mới quyết nhận hay bỏ cả ảnh. Tốn hai lời gọi mỗi ảnh, nhưng
    lọc chính xác hơn hẳn cách nhìn độ mây cả cảnh — đo được ở Bến Tre: cảnh
    46,6% mây cho NDVI 0,498 dùng tốt, còn cảnh 55,4% mây cho 0,136 toàn rác.
    Độ quang tại thửa được ghi vào từng kết quả (`coverage_pct`).
"""
from __future__ import annotations

import http.client
import json
import math
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

from app import TLS_CONTEXT
from app.services.reqlang import tr

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
DATA = "https://planetarycomputer.microsoft.com/api/data/v1/item/statistics"
COLLECTION = "sentinel-2-l2a"
USER_AGENT = "TerraTwin/0.7 (Vietnam land digital twin; contact via repo)"

TIMEOUT = 60.0
# Ngưỡng mây của CẢ CẢNH, để rộng có chủ ý. Độ mây cảnh tính trên ô ảnh 110 km
# nên gần như không nói gì về một thửa 600 m: đo thật ở Bến Tre thấy cảnh 46,6%
# mây cho NDVI 0,498 hoàn hảo, còn cảnh 55,4% mây cho 0,136 toàn rác. Lọc thật
# nằm ở CLEAR_MIN bên dưới. Để ngưỡng này chặt (40%) làm mất 25/26 ảnh trong
# mùa mưa — đó chính là lý do năm mũi nhọn quang học tưởng như không có dữ liệu.
MAX_CLOUD = 95.0
MAX_SCENES = 6            # trần số ảnh mỗi chuỗi — giữ độ trễ trong tầm kiểm soát
CLEAR_MIN = 70.0          # % điểm ảnh quang mây TRONG THỬA thì mới nhận
MAX_PROBE = 24            # số ảnh dò lớp SCL trước khi bỏ cuộc

# Lớp phân loại cảnh SCL được coi là nhìn thấy mặt đất/nước:
#   4 thực vật · 5 đất trần · 6 nước · 7 chưa phân loại · 11 tuyết
# Bỏ: 3 bóng mây · 8,9 mây · 10 mây ti
SCL_CLEAR = (4, 5, 6, 7)          # 28/12/2026: bỏ 11 (tuyết) — Việt Nam không có tuyết; giữ mặt nạ đủ ngắn cho giới hạn 384 ký tự
# Ngưỡng cho thống kê ĐÃ CHE MÂY TỪNG ĐIỂM ẢNH (masked_stats). Trung bình chỉ tính trên
# điểm ảnh quang nên không còn bị mây kéo lệch; ngưỡng chỉ còn giữ cho phần nhìn thấy
# đủ đại diện cho thửa (40% của ô 600 m ≈ 1.400 điểm ảnh 10 m).
CLEAR_MIN_MASKED = 40.0
# 28/12/2026: Planetary Computer GIỚI HẠN tham số `expression` ở 384 ký tự (trả 400 BadRequestError) — masked_stats từng gửi 5
# biểu thức một lượt (851 ký tự với cảnh có lệch 1000) nên MỌI chuỗi chỉ số Sentinel-2 im lặng trả None (cổng v1.58 lộ ra: 0/160
# điểm UNOSAT đọc được). Mặt nạ viết gọn (cùng tập lớp 4,5,6,7,11 với SCL nguyên) + masked_stats chia lượt gọi ≤ EXPR_MAX.
_SCL_MASK = "((SCL>3)&(SCL<8))"
assert set(SCL_CLEAR) == {4, 5, 6, 7}, "đổi SCL_CLEAR thì viết lại _SCL_MASK"
EXPR_MAX = 384
_TTL_RECENT = 12 * 3600
_TTL_CLOSED = 7 * 86400   # cửa sổ quá khứ đã đóng thì không bao giờ đổi nữa

# Cùng bộ chỉ số với lớp Copernicus, viết theo cú pháp biểu thức của máy chủ này.
EXPR = {
    "NDVI": "(B08-B04)/(B08+B04)",
    "NDWI": "(B03-B08)/(B03+B08)",
    "NDMI": "(B08-B11)/(B08+B11)",
    "NDBI": "(B11-B08)/(B11+B08)",
}

# LỆCH 1000 CỦA L2A TỪ 25/01/2022. Từ phiên bản xử lý 04.00, ESA lưu DN = 10000·ρ + 1000
# (BOA_ADD_OFFSET) và Planetary Computer KHÔNG trừ hộ. Chỉ số chuẩn hoá tính thẳng trên DN
# thì mẫu số dư 2000 → NDVI thấp đi rất nhiều: đo 20/10/2026 cùng một cảnh An Giang
# (04/2024, PB 05.10) 0,232 thay vì 0,392; Lâm Đồng 0,222 thay vì 0,359 — các ngưỡng
# tuyệt đối (trơ 0,20 / thưa 0,40 / khoẻ 0,60, tán 0,55 của carbon) đọc sai, và chuỗi
# nhiều năm có một bậc tụt giả đúng tháng 1/2022. Trước 04.00 không có lệch.
# DN ≤ 1000 (phản xạ ≤ 0, mặt nước tối) chặn về 1 để mẫu số không về 0 hay đổi dấu.
BOA_OFFSET = 1000
_BAND = re.compile(r"\bB(?:0[1-9]|1[0-2]|8A)\b")


def has_offset(item: dict | None) -> bool:
    """Cảnh có lệch 1000 không — theo s2:processing_baseline; thiếu thuộc tính thì theo ngày (≥ 25/01/2022)."""
    p = (item or {}).get("properties") or {}
    pb = p.get("s2:processing_baseline")
    try:
        if pb:
            return float(pb) >= 4.0
    except ValueError:
        pass
    return str(p.get("datetime", ""))[:10] >= "2022-01-25"


_PAIR = re.compile(r"^\((B\w+)-(B\w+)\)/\(\1\+\2\)$")


def index_expr(index: str, offset: bool) -> str:
    """Biểu thức chỉ số đọc đúng phản xạ. Cảnh có lệch: (A−1000 − (B−1000)) / (A−1000 + B−1000) = (A−B)/(A+B−2000), mẫu số
    ≤ 0 (cả hai băng ≈ phản xạ 0, mặt nước tối) → 0. 28/12/2026: viết gọn thay 4 lần where(Bxx>1000, Bxx−1000, 1) (111 ký tự) để
    5 thống kê của masked_stats vừa MỘT lượt gọi dưới giới hạn 384 ký tự — mỗi lượt tốn hạn mức Planetary Computer dùng chung.
    Khác bản cũ chỉ ở điểm ảnh có MỘT băng phản xạ âm (hiếm)."""
    e = EXPR[index]
    if not offset:
        return e
    a, b = _PAIR.match(e).groups()
    d = 2 * BOA_OFFSET
    return f"where({a}+{b}>{d},({a}-{b})/({a}+{b}-{d}),0)"


def available() -> bool:
    """Luôn sẵn sàng — không cần khoá. Vẫn có thể hỏng lúc gọi, và khi đó trả None."""
    return True


_PC_HOST = "planetarycomputer.microsoft.com"
_tls = threading.local()


def _pc_conn(timeout: float) -> http.client.HTTPSConnection:
    """Kết nối HTTPS GIỮ MỞ (keep-alive) tới Planetary Computer, một kết nối mỗi luồng. Đọc ~460 cảnh radar trước đây
    mở ~460 kết nối TLS mới — mỗi lần bắt tay mã hoá tốn CPU và vài vòng mạng (18/10/2026)."""
    c = getattr(_tls, "conn", None)
    if c is None:
        # Context dùng chung (app.TLS_CONTEXT): luồng của jobs.gather là luồng MỚI mỗi lượt, nên kết nối mới liên tục —
        # không truyền context thì mỗi kết nối nạp lại kho CA, giữ GIL (8/11/2026).
        c = http.client.HTTPSConnection(_PC_HOST, timeout=timeout, context=TLS_CONTEXT)
        _tls.conn = c
    else:
        c.timeout = timeout
    return c


def _pc_request(url: str, payload: dict | None, timeout: float):
    """Gọi Planetary Computer qua kết nối giữ mở; kết nối hỏng (máy chủ đóng, hết hạn) → mở lại MỘT lần."""
    u = urllib.parse.urlsplit(url)
    path = u.path + (f"?{u.query}" if u.query else "")
    body = json.dumps(payload).encode("utf-8") if payload else None
    headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json", "Connection": "keep-alive"}
    for attempt in (0, 1):
        c = _pc_conn(timeout)
        try:
            c.request("POST" if body is not None else "GET", path, body=body, headers=headers)
            r = c.getresponse()
            data = r.read()
            if r.status >= 400:
                return None
            return json.loads(data.decode("utf-8"))
        except (http.client.HTTPException, OSError):
            try:
                c.close()
            finally:
                _tls.conn = None
            if attempt:
                return None
    return None


def _call(url: str, payload: dict | None = None, timeout: float = TIMEOUT):
    from app.services import jobs

    pc = urllib.parse.urlsplit(url).hostname == _PC_HOST
    with jobs.upstream("pc" if pc else "default") as allowed:
        if not allowed:
            return None
        try:
            if pc:
                return _pc_request(url, payload, timeout)
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8") if payload else None,
                headers={"User-Agent": USER_AGENT,
                         "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return None


def bbox_around(lat: float, lon: float, buffer_m: float = 300.0) -> list[float]:
    dlat = buffer_m / 111_320.0
    dlon = buffer_m / (111_320.0 * max(0.2, abs(__import__("math").cos(
        __import__("math").radians(lat)))))
    return [lon - dlon, lat - dlat, lon + dlon, lat + dlat]


def _poly(box: list[float]) -> dict:
    x0, y0, x1, y1 = box
    return {"type": "Feature", "properties": {},
            "geometry": {"type": "Polygon",
                         "coordinates": [[[x0, y0], [x1, y0], [x1, y1],
                                          [x0, y1], [x0, y0]]]}}


def search(box: list[float], start: date, end: date,
           max_cloud: float = MAX_CLOUD, limit: int = 40) -> list[dict] | None:
    """Tìm ảnh Sentinel-2 phủ vùng này. Trả None nếu gọi hỏng (KHÁC với rỗng)."""
    r = _call(STAC, {
        "collections": [COLLECTION],
        "bbox": box,
        "datetime": f"{start.isoformat()}/{end.isoformat()}",
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "limit": limit,
        "sortby": [{"field": "datetime", "direction": "desc"}],
    })
    if r is None or "features" not in r:
        return None
    return r["features"]


def clear_fraction(item_id: str, box: list[float]) -> float | None:
    """% điểm ảnh trong THỬA thật sự nhìn thấy mặt đất, theo lớp SCL.

    Đây là phép lọc thật, thay cho độ mây của cả cảnh. Đo được ở Bến Tre:
        cảnh 46,6% mây → thửa quang 100%  → NDVI 0,498  (dùng được)
        cảnh 69,9% mây → thửa quang   0%  → NDVI 0,027  (rác, phải bỏ)
    Hai cảnh có độ mây gần nhau nhưng một cái dùng được một cái không — chỉ
    nhìn ở mức thửa mới phân biệt nổi.
    """
    q = urllib.parse.urlencode({
        "collection": COLLECTION, "item": item_id,
        "expression": "SCL", "asset_as_band": "true",
        "histogram_bins": "12", "histogram_range": "0,12",
    })
    r = _call(f"{DATA}?{q}", _poly(box))
    if not r:
        return None
    try:
        st = list(r["properties"]["statistics"].values())[0]
        counts, edges = st["histogram"][0], st["histogram"][1]
    except (KeyError, IndexError, TypeError):
        return None
    total = sum(counts)
    if total <= 0:
        return None
    clear = sum(n for n, lo in zip(counts, edges) if int(lo) in SCL_CLEAR)
    return 100.0 * clear / total


def _stats_one(item_id: str, box: list[float], index: str, offset: bool = False) -> dict | None:
    q = urllib.parse.urlencode({
        "collection": COLLECTION, "item": item_id,
        "expression": index_expr(index, offset), "asset_as_band": "true",
    })
    r = _call(f"{DATA}?{q}", _poly(box))
    if not r:
        return None
    try:
        st = list(r["properties"]["statistics"].values())[0]
    except (KeyError, IndexError, TypeError):
        return None
    if not st or st.get("count", 0) < 1:
        return None
    return st


def masked_stats(item_id: str, box: list[float], index: str, offset: bool = False) -> dict | None:
    """Thống kê chỉ số CHỈ trên điểm ảnh quang mây (lớp SCL), một lượt gọi.

    Bản cũ lấy trung bình MỌI điểm ảnh của cảnh đã qua ngưỡng 70% quang: tới 30%
    điểm ảnh còn lại là mây (NDVI ≈ 0) vẫn bị cộng vào. Đo thật 18/9/2026 ở Lâm Đồng,
    cảnh quang 66%: trung bình cũ 0,358, chỉ trên điểm quang 0,411 — lệch 13%, đủ để
    "phát hiện sâu bệnh" báo cây yếu đi chỉ vì trời có mây.

    Data API không nhận nodata tuỳ ý cho biểu thức, nên xin 5 băng trong cùng một
    lượt gọi rồi tính đúng: tổng có che, số điểm quang, tổng bình phương có che, min
    và max có che. Lượt gọi này cũng cho luôn % quang — thay cho lượt dò SCL riêng.
    """
    v, m = index_expr(index, offset), _SCL_MASK
    # bình phương viết (v)**2 (cùng kết quả với (v)*(v) — đo 28/12/2026). Cả 5 biểu thức vừa MỘT lượt gọi (bài kiểm khoá): E2E #381–#382
    # trượt khi masked_stats tốn 2–3 lượt — vượt trần 16 lượt Planetary Computer cùng lúc, radar và ảnh 10 m bị bỏ lượt
    parts = [f"where({m},{v},0)", f"where({m},1,0)", f"where({m},({v})**2,0)",
             f"where({m},{v},2)", f"where({m},{v},-2)"]
    stats: list = []
    for chunk in pack_expressions(parts):
        q = urllib.parse.urlencode({"collection": COLLECTION, "item": item_id,
                                    "expression": ";".join(chunk), "asset_as_band": "true"})
        # thống kê ảnh quang học giữ trần CON trước trần chung Planetary Computer (jobs._PC_OPT_LIMIT) — radar luôn còn lượt
        from app.services import jobs
        with jobs.upstream("pc-opt") as ok:
            r = _call(f"{DATA}?{q}", _poly(box)) if ok else None
        if not r:
            return None
        try:
            got = list(r["properties"]["statistics"].values())[:len(chunk)]
        except (KeyError, TypeError, AttributeError):
            return None
        if len(got) != len(chunk):
            return None
        stats += got
    try:
        a, b, c, mn, mx = stats
        n, f = float(a["count"]), float(b["mean"])
    except (KeyError, ValueError, TypeError):
        return None
    if not n or not math.isfinite(f) or f <= 0:
        return {"clear_pct": 0.0, "count": 0}
    mean = a["mean"] / f
    if not math.isfinite(mean):
        return None
    return {"mean": mean, "std": math.sqrt(max(0.0, c["mean"] / f - mean * mean)),
            "min": mn["min"], "max": mx["max"], "count": int(round(n * f)),
            "clear_pct": 100.0 * f}


def pack_expressions(parts: list[str], limit: int = EXPR_MAX) -> list[list[str]]:
    """Gom biểu thức (nối bằng ';') thành các lượt gọi không vượt `limit` ký tự, giữ thứ tự. Một biểu thức tự nó dài hơn
    giới hạn là lỗi lập trình — báo ngay thay vì để máy chủ trả 400 rồi chuỗi chỉ số im lặng rỗng."""
    out: list[list[str]] = []
    cur: list[str] = []
    for p in parts:
        if len(p) > limit:
            raise ValueError(f"biểu thức {len(p)} ký tự > {limit}")
        if cur and len(";".join(cur + [p])) > limit:
            out.append(cur)
            cur = []
        cur.append(p)
    if cur:
        out.append(cur)
    return out


def _one_per_date(items: list[dict]) -> list[dict]:
    """Mỗi ngày bay MỘT cảnh (độ mây cảnh thấp nhất), giữ thứ tự mới → cũ.

    Thửa nằm ở mép hai ô lưới MGRS thì mỗi lần bay có HAI cảnh trùng ngày: chúng ăn
    gấp đôi suất dò và làm chuỗi đếm một ngày thành hai quan sát.
    """
    best: dict[str, dict] = {}
    for it in items:
        d = it["properties"]["datetime"][:10]
        cc = float(it["properties"].get("eo:cloud_cover") or 100.0)
        if d not in best or cc < float(best[d]["properties"].get("eo:cloud_cover") or 100.0):
            best[d] = it
    return sorted(best.values(), key=lambda it: it["properties"]["datetime"], reverse=True)


def _spread(items: list[dict], n: int) -> list[dict]:
    """Chọn n ảnh TRẢI ĐỀU theo thời gian, không phải n ảnh mới nhất.

    Lấy n ảnh mới nhất thì cả chuỗi có thể dồn vào một tuần, và mọi so sánh
    "trước / sau" mất nghĩa. Trải đều giữ được hình dạng diễn biến.
    """
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def index_series(lat: float, lon: float, index: str = "NDVI",
                 days: int = 90, buffer_m: float = 300.0,
                 end: date | None = None,
                 max_scenes: int = MAX_SCENES, max_probe: int = 0) -> list[dict] | None:
    """Chuỗi thống kê chỉ số quang học. Cùng dạng trả về với lớp Copernicus.

    Mỗi phần tử: date, mean, std, min, max, valid_px, total_px, coverage_pct,
    cloud_pct. Trả None khi không lấy được — người gọi PHẢI phân biệt "không có
    dữ liệu" với "có dữ liệu và nó bằng 0".
    """
    if index not in EXPR:
        raise ValueError(f"Chỉ số không hỗ trợ: {index}")

    end = end or date.today()
    start = end - timedelta(days=int(days))
    box = bbox_around(lat, lon, buffer_m)

    from app.services import cache_store, jobs
    key = cache_store.make_key("mpc-series-m4", index, round(lat, 4), round(lon, 4),
                               int(days), int(buffer_m), end.isoformat(),
                               int(buffer_m), max_scenes)
    hit = cache_store.get(key)
    if hit is not None:
        return hit

    # limit đủ cho cả cửa sổ: mặc định 40 cảnh (mới → cũ, hai ô lưới mỗi ngày) chỉ phủ
    # ~100 ngày, nên chuỗi "180 ngày" của mô-đun năng suất âm thầm mất nửa đầu.
    items = search(box, start, end, limit=400)
    if items is None:
        return None
    if not items:
        return []

    # MỘT lượt gọi mỗi cảnh: thống kê đã che mây từng điểm ảnh, kèm luôn % quang.
    probe = _spread(_one_per_date(items), min(max_probe or MAX_PROBE, len(items)))   # max_probe: canh đất (v1.49) dò ít hơn
    got = [g for g in jobs.gather([lambda it=it: (it, masked_stats(it["id"], box, index, has_offset(it)))
                                   for it in probe]) if g is not None]
    if not any(st is not None for _, st in got):
        return None                      # mọi lượt gọi đều hỏng — KHÁC với "toàn mây"
    good = [(it, st) for it, st in got
            if st is not None and st.get("clear_pct", 0.0) >= CLEAR_MIN_MASKED and "mean" in st]
    if not good:
        return []
    # Không còn cắt ở max_scenes: trần đó để tiết kiệm lượt gọi thống kê thứ hai, mà
    # nay mỗi cảnh chỉ một lượt — bỏ đi cảnh quang đã trả tiền gọi là phí dữ liệu thật
    # (mùa mưa, "năng suất" cần 5 điểm trong 180 ngày; trần 6 làm hụt).
    chosen = good

    span_m = buffer_m * 2.0
    expect = max(1.0, (span_m / 10.0) ** 2)

    def one(pair):
        it, st = pair
        cov = st["clear_pct"]
        return {
            "date": it["properties"]["datetime"][:10],
            "mean": round(st["mean"], 4),
            "std": round(st.get("std", 0.0), 4),
            "min": round(st.get("min", 0.0), 4),
            "max": round(st.get("max", 0.0), 4),
            "valid_px": int(st.get("count", 0)),
            "total_px": int(expect),
            "coverage_pct": round(cov, 1),
            "cloud_pct": round(float(it["properties"].get("eo:cloud_cover") or 0.0), 1),
            "scene": it["id"],
        }

    rows = [one(p) for p in chosen]
    rows.sort(key=lambda r: r["date"])
    if not rows:
        return None

    closed = end < date.today() - timedelta(days=14)
    cache_store.put(key, rows, ttl_seconds=_TTL_CLOSED if closed else _TTL_RECENT)
    return rows


def _add_months(d: date, delta: int) -> date:
    m = d.month - 1 + delta
    y = d.year + m // 12
    return date(y, m % 12 + 1, 1)


MONTHLY_MAX_PER_MONTH = 2   # trần số cảnh dò mỗi tháng — giữ tổng lời gọi trong tầm


def monthly_index_series(lat: float, lon: float, index: str = "NDVI",
                         months: int = 24, buffer_m: float = 300.0,
                         end: date | None = None,
                         max_per_month: int = MONTHLY_MAX_PER_MONTH) -> list[dict] | None:
    """Chuỗi THÁNG cho A7 (change_detect) — mỗi điểm là TRUNG VỊ của các cảnh
    quang mây trong đúng tháng đó, không phải một cảnh đơn lẻ hay N cảnh sạch
    tuyệt đối rải khắp cả cửa sổ.

    VÌ SAO: Sentinel-2 bay qua vị trí bất kỳ ở Việt Nam ~5 ngày/lần (hai vệ
    tinh chồng quỹ đạo có nơi dày hơn), nên 24 tháng thường có trên trăm cảnh
    thô. index_series() ở trên đòi MAX_SCENES cảnh "sạch tuyệt đối" xếp hạng
    theo độ quang toàn chuỗi — với ngưỡng CLEAR_MIN=70% tại đúng thửa, mùa mưa
    có thể chỉ còn 5-6 cảnh sống sót cho CẢ HAI NĂM, dưới hẳn MIN_POINTS=8 mà
    change_detect.detect_from_series() cần. Gộp trung vị theo tháng khoan
    dung hơn: chỉ cần MỘT cảnh quang mây trong một tháng là tháng đó có điểm,
    và trung vị của vài cảnh (khi tháng đó có nhiều) khử nhiễu tốt hơn hẳn một
    cảnh đơn lẻ xui gặp mây rìa.
    """
    if index not in EXPR:
        raise ValueError(f"Chỉ số không hỗ trợ: {index}")

    end = end or date.today()
    end_month = date(end.year, end.month, 1)
    start = _add_months(end_month, -(months - 1))
    box = bbox_around(lat, lon, buffer_m)

    from app.services import cache_store, jobs

    key = cache_store.make_key("mpc-monthly-m3", index, round(lat, 4), round(lon, 4),
                               months, int(buffer_m), end.isoformat())
    hit = cache_store.get(key)
    if hit is not None:
        return hit

    items = search(box, start, end, max_cloud=MAX_CLOUD, limit=400)
    if items is None:
        return None
    if not items:
        return []

    buckets: dict[tuple[int, int], list[dict]] = {}
    for it in _one_per_date(items):
        d = date.fromisoformat(it["properties"]["datetime"][:10])
        if d < start:
            continue
        mk = (d.year, d.month)
        buckets.setdefault(mk, []).append(it)

    probe_pairs: list[tuple[tuple[int, int], dict]] = []
    for mk, its in buckets.items():
        chosen_probe = _spread(sorted(its, key=lambda x: x["properties"]["datetime"]),
                               min(max_per_month, len(its)))
        probe_pairs.extend((mk, it) for it in chosen_probe)

    got = jobs.gather([lambda p=p: (p[0], masked_stats(p[1]["id"], box, index, has_offset(p[1])))
                       for p in probe_pairs])
    vals_by_month: dict[tuple[int, int], list[float]] = {}
    for res in got:
        if res is None:
            continue
        mk, st = res
        if st is not None and st.get("clear_pct", 0.0) >= CLEAR_MIN_MASKED and "mean" in st:
            vals_by_month.setdefault(mk, []).append(st["mean"])

    rows: list[dict] = []
    for mk in sorted(vals_by_month):
        vals = sorted(vals_by_month[mk])
        n = len(vals)
        median = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0
        rows.append({
            "date": date(mk[0], mk[1], 15).isoformat(),
            "mean": round(median, 4),
            "n_scenes": n,
        })

    if not rows:
        return None

    closed = end < date.today() - timedelta(days=14)
    cache_store.put(key, rows, ttl_seconds=_TTL_CLOSED if closed else _TTL_RECENT)
    return rows


def index_distribution(lat: float, lon: float, index: str = "NDVI",
                       days: int = 60, buffer_m: float = 600.0,
                       bins: int = 20, end: date | None = None) -> dict | None:
    """PHÂN BỐ giá trị trên toàn ô, không chỉ trung bình.

    Cần cho việc đo che phủ: một ô nửa rừng già nửa đất trống và một ô toàn cây
    bụi thưa cho cùng NDVI trung bình, nhưng trữ lượng carbon khác hẳn nhau.
    """
    if index not in EXPR:
        raise ValueError(f"Chỉ số không hỗ trợ: {index}")

    end = end or date.today()
    start = end - timedelta(days=int(days))
    box = bbox_around(lat, lon, buffer_m)

    from app.services import cache_store
    key = cache_store.make_key("mpc-hist-m3", index, round(lat, 4), round(lon, 4),
                               int(days), int(buffer_m), bins, end.isoformat())
    hit = cache_store.get(key)
    if hit is not None:
        return hit

    items = search(box, start, end, max_cloud=MAX_CLOUD, limit=200)
    if not items:
        return None

    # Ảnh QUANG NHẤT TẠI THỬA (một cảnh mỗi ngày bay), đo bằng chính lượt thống kê đã
    # che mây — cùng cách với index_series. Bản cũ đòi 70% quang và vẽ histogram trên
    # MỌI điểm ảnh: mùa mưa thường không có cảnh nào đạt (carbon "thiếu ảnh"), còn khi
    # đạt thì mây (NDVI ≈ 0) vẫn nằm trong phân bố, kéo lệch tỉ lệ che phủ.
    probe = _spread(_one_per_date(items), min(12, len(items)))
    from app.services import jobs as _j
    fr = [g for g in _j.gather([lambda it=it: (it, masked_stats(it["id"], box, index, has_offset(it)))
                                for it in probe]) if g is not None]
    ok = [(it, st_) for it, st_ in fr
          if st_ is not None and st_.get("clear_pct", 0.0) >= CLEAR_MIN_MASKED and "mean" in st_]
    if not ok:
        return None
    ok.sort(key=lambda p: -p[1]["clear_pct"])
    it, mst = ok[0]

    # Điểm ảnh mây nhận giá trị -2, nằm NGOÀI khoảng histogram [-1, 1] nên bị loại khỏi
    # phân bố; trung bình/độ lệch lấy từ masked_stats (chỉ điểm ảnh quang).
    q = urllib.parse.urlencode({
        "collection": COLLECTION, "item": it["id"],
        "expression": f"where({_SCL_MASK},{index_expr(index, has_offset(it))},-2)", "asset_as_band": "true",
        "histogram_bins": str(int(bins)), "histogram_range": "-1,1",
    })
    r = _call(f"{DATA}?{q}", _poly(box))
    if not r:
        return None
    try:
        st = dict(list(r["properties"]["statistics"].values())[0])
        counts, edges = st["histogram"][0], st["histogram"][1]
    except (KeyError, IndexError, TypeError):
        return None
    st.update({"mean": mst["mean"], "std": mst["std"], "count": mst["count"]})

    # ĐỦ MỌI TRƯỜNG mà bản Copernicus trả về. Thiếu một cái là hàm dùng nó nổ
    # KeyError hoặc trả None, và triệu chứng lộ ra ở tận mô-đun carbon dưới dạng
    # "không dựng được phân bố" — nghe như thiếu ảnh, trong khi ảnh đã có sẵn.
    # Đã sập hai lần liên tiếp (thiếu `bins`, rồi thiếu `area_ha`), nên lần này
    # đối chiếu thẳng danh sách trường mà mrv.py thật sự đọc.
    px = 10.0
    valid = int(st.get("count", 0))
    tong = max(1, int((buffer_m * 2 / px) ** 2))
    out = {
        "date": it["properties"]["datetime"][:10],
        "observed_window": [start.isoformat(), end.isoformat()],
        "pixel_m": px,
        "area_ha": round((buffer_m * 2) ** 2 / 10_000.0, 3),
        "valid_px": valid,
        "total_px": tong,
        "coverage_pct": round(100.0 * valid / tong, 1),
        "index": index,
        "mean": round(st["mean"], 4),
        "std": round(st.get("std", 0.0), 4),
        "valid_px": int(st.get("count", 0)),
        # ĐÚNG DẠNG mà sentinel.fraction_above() mong đợi: danh sách bin có
        # low/high/count. Bản đầu trả {counts, edges} theo dạng thô của máy chủ,
        # nên fraction_above() trả None và mô-đun carbon báo "không dựng được
        # phân bố" — trong khi ảnh vốn đã lấy được. Lệch hợp đồng giữa bản dự
        # phòng và bản gốc, không phải thiếu dữ liệu.
        "bins": [{"low": float(edges[i]), "high": float(edges[i + 1]),
                  "count": int(counts[i])}
                 for i in range(min(len(counts), len(edges) - 1))],
        "histogram": {"counts": counts, "edges": edges},
        "cloud_pct": round(float(it["properties"].get("eo:cloud_cover") or 0.0), 1),
        "scene": it["id"],
        "source": tr("Microsoft Planetary Computer · Sentinel-2 L2A (không cần khoá)",
                     "Microsoft Planetary Computer · Sentinel-2 L2A (no key needed)"),
    }
    closed = end < date.today() - timedelta(days=14)
    cache_store.put(key, out, ttl_seconds=_TTL_CLOSED if closed else _TTL_RECENT)
    return out
