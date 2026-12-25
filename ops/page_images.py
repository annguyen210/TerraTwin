"""Ảnh đầu trang từ Sentinel-2 THẬT (23/12/2026).

Các trang nhiều số (/kiem, /eudr, /danh-muc, /mo-hinh) không có tấm ảnh nào → trông khô. Không dùng ảnh tạo bằng AI hay
ảnh kho: TerraTwin nói "sự thật về một mảnh đất", nên ảnh minh hoạ cũng phải là ảnh vệ tinh thật của một nơi có thật, ghi
ngày chụp và nguồn ngay dưới ảnh. Cùng nguồn với ảnh trang chủ (hero-coffee-s2.png) và lớp ảnh thửa (services/imagery.py):
Planetary Computer, Sentinel-2 L2A (Copernicus, giấy phép mở).

Chạy:  backend/.venv/Scripts/python ops/page_images.py
Ghi:   frontend/public/img/<ten>.webp  +  frontend/lib/page-images.json (ngày chụp, cảnh, % mây, toạ độ — trang đọc
       chú thích từ đây, không gõ tay).
"""
from __future__ import annotations

import io
import json
import math
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services import imagery, mpc  # noqa: E402

from PIL import Image  # noqa: E402

OUT = ROOT / "frontend" / "public" / "img"
DATA = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox"
W, H = 1200, 440          # dải ngang đầu trang
HALF_W_M = 3000.0          # nửa bề ngang khung, mét → khung ~6 km × 2,2 km
WINDOW = (date(2025, 12, 1), date(2026, 4, 30))   # mùa khô: ít mây nhất trong năm ở cả hai miền

TRUE = "assets=visual&asset_bidx=visual%7C1%2C2%2C3&nodata=0"

# ten, vĩ độ, kinh độ, lớp, nơi (vi, en). Toạ độ đều là điểm đã dùng trong sản phẩm.
SHOTS = [
    ("eudr-lam-ha", 11.7536, 108.2190, "true",
     ("Vườn cà phê Lâm Hà, Lâm Đồng — quanh vườn mẫu EUDR", "Lâm Hà coffee farms, Lâm Đồng — around the EUDR sample plot")),
    ("kiem-tue-tinh", 20.9716, 106.2834, "true",
     ("Ruộng xã Tuệ Tĩnh, Hải Phòng — thửa demo bão Yagi", "Tuệ Tĩnh fields, Hải Phòng — the Typhoon Yagi demo plot")),
    ("danh-muc-dong-anh", 21.1405, 105.8468, "true",
     ("Ruộng ven đô Đông Anh, Hà Nội", "Đông Anh peri-urban fields, Hanoi")),
    ("mo-hinh-ndvi-lam-ha", 11.7536, 108.2190, "ndvi",
     ("Chỉ số sức sống cây (NDVI) — Lâm Hà, Lâm Đồng", "Vegetation vigour (NDVI) — Lâm Hà, Lâm Đồng")),
    # ── Đợt 2 (25/12/2026): trang còn trống ảnh — mỗi tấm là một nơi thật gắn chủ đề trang.
    ("home-tay-nguyen", 10.4000, 105.6400, "true",
     ("Ruộng lúa Đồng bằng sông Cửu Long — Cao Lãnh, Đồng Tháp", "Mekong Delta rice fields — Cao Lãnh, Đồng Tháp")),
    ("hom-nay-ca-lanh", 10.5225, 105.1390, "true",
     ("Ruộng lúa An Giang — vùng chuyên canh lúa", "An Giang rice fields — major rice-growing area")),
    ("lo-buon-ma-thuot", 12.6800, 108.0400, "true",
     ("Vùng cà phê Buôn Ma Thuột, Đắk Lắk — vùng nguyên liệu xuất khẩu", "Buôn Ma Thuột coffee region, Đắk Lắk — export growing area")),
    ("vay-von-thuan-an", 10.9200, 106.7000, "true",
     ("Đất ven đô Thuận An, Bình Dương", "Thuận An peri-urban land, Bình Dương")),
    ("batch-dak-lak", 12.6600, 108.0500, "true",
     ("Đắk Lắk — cao nguyên bazan, vùng sầu riêng & cà phê", "Đắk Lắk — basalt plateau, durian & coffee region")),
    ("gia-dat-can-tho", 10.0300, 105.7880, "true",
     ("Cần Thơ — đô thị trung tâm đồng bằng sông Cửu Long", "Cần Thơ — the Mekong Delta's central city")),
    ("ban-do-lu-hue", 16.4600, 107.5900, "true",
     ("Đồng bằng ven biển Thừa Thiên Huế — hay ngập lụt", "Coastal Thừa Thiên Huế plain — flood-prone")),
    ("so-sanh-da-lat", 11.9400, 108.4580, "true",
     ("Cao nguyên Lâm Đồng quanh Đà Lạt — đất nông nghiệp & nghỉ dưỡng", "Lâm Đồng plateau around Đà Lạt — farmland & resorts")),
    ("thuc-dia-sa-pa", 22.3400, 103.8400, "true",
     ("Ruộng bậc thang Sa Pa, Lào Cai — nơi đi thực địa hỏi dân", "Sa Pa terraced fields, Lào Cai — field-verification country")),
]


def box(lat: float, lon: float) -> list[float]:
    half_h = HALF_W_M * H / W
    dlat = half_h / 111_320
    dlon = HALF_W_M / (111_320 * math.cos(math.radians(lat)))
    return [lon - dlon, lat - dlat, lon + dlon, lat + dlat]


def candidates(bb: list[float]) -> list[dict]:
    """Cảnh ít mây nhất trước. bbox STAC chỉ là hình chữ nhật bao vùng dữ liệu — cảnh ở mép dải chụp có bbox phủ khung mà dữ
    liệu thật không phủ (rà mã PR #118) → lọc thô bằng bbox, rồi main() còn kiểm điểm đen trên chính ảnh trả về."""
    items = mpc.search(bb, *WINDOW, max_cloud=20.0, limit=60) or []
    full = [it for it in items if _covers(it, bb)]
    if not full:
        raise SystemExit(f"không có cảnh quang mây phủ trọn khung {bb}")
    return sorted(full, key=lambda it: float(it["properties"].get("eo:cloud_cover") or 100))


def _covers(it: dict, bb: list[float]) -> bool:
    b = it.get("bbox") or []
    return len(b) == 4 and b[0] <= bb[0] and b[1] <= bb[1] and b[2] >= bb[2] and b[3] >= bb[3]


def black_share(img: Image.Image) -> float:
    """Tỉ lệ điểm ảnh đen tuyền (nodata=0 ở lớp màu thật) — mép cảnh không có dữ liệu."""
    px = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
    return sum(1 for p in px if p == (0, 0, 0)) / max(1, len(px))


MAX_BLACK = 0.002   # > 0,2 % điểm đen tuyền = có mảng không dữ liệu → thử cảnh kế tiếp


def fetch(item: dict, bb: list[float], layer: str) -> Image.Image:
    # NDVI dùng đúng lớp của services/imagery (cảnh từ 2022 trừ lệch 1000 — không thì cây trông yếu hơn thật).
    lay = TRUE if layer == "true" else imagery._ndvi_layer(mpc.has_offset(item))
    q = f"collection={mpc.COLLECTION}&item={urllib.parse.quote(item['id'])}&width={W}&height={H}&{lay}"
    url = f"{DATA}/{','.join(f'{v:.5f}' for v in bb)}.png?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "TerraTwin-ops/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    meta: dict[str, dict] = {}
    for name, lat, lon, layer, (vi, en) in SHOTS:
        bb = box(lat, lon)
        for it in candidates(bb)[:6]:
            # kiểm điểm đen trên lớp MÀU THẬT (NDVI tô màu nên nodata không ra đen) rồi mới lấy lớp cần dùng
            if black_share(fetch(it, bb, "true")) <= MAX_BLACK:
                break
        else:
            raise SystemExit(f"{name}: 6 cảnh ít mây nhất đều có mảng không dữ liệu")
        img = fetch(it, bb, layer)
        path = OUT / f"{name}.webp"
        img.save(path, "WEBP", quality=78, method=6)
        meta[name] = {
            "src": f"/img/{name}.webp", "w": W, "h": H, "layer": layer,
            "date": it["properties"]["datetime"][:10], "scene": it["id"],
            "cloud_scene_pct": round(float(it["properties"].get("eo:cloud_cover") or 0.0), 1),
            "lat": lat, "lon": lon, "place_vi": vi, "place_en": en,
        }
        print(f"{name}: {meta[name]['date']} mây {meta[name]['cloud_scene_pct']}% · {path.stat().st_size // 1024} KB")
    (ROOT / "frontend" / "lib" / "page-images.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
