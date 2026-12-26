"""Ảnh RADAR Sentinel-1 THẬT cho phần "nhìn như TerraTwin nhìn" ở trang đầu (v1.39.0, 26/12/2026).

Cùng khung với ảnh màu thật `kiem-tue-tinh` (ops/page_images.py: tâm 20.9716, 106.2834, ~6 km × 2,2 km) để người xem gạt qua
lại giữa ba lớp của CÙNG một nơi: màu thật (Sentinel-2) · radar ngày khô · radar lúc bão Yagi (UNOSAT ghi ngập 10/9/2024).
Lớp radar = VV tuyến tính 0–0,25 thang xám (đúng tham số lớp radar trên bản đồ, services/water_history.scene) + mặt nạ nước
VV < −18 dB tô xanh. Không ảnh AI, không tô vẽ thêm.

Chạy:  backend/.venv/Scripts/python ops/radar_images.py
Ghi:   frontend/public/img/radar-tue-tinh-{yagi,kho}.webp + frontend/lib/radar-images.json (ngày, cảnh, quỹ đạo, % điểm ảnh dưới ngưỡng nước — gồm cả sông, KHÔNG phải đợt nước của thửa).
"""
from __future__ import annotations

import io
import json
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ops"))
from app.services import mpc  # noqa: E402
from page_images import H, W, box  # noqa: E402  — cùng khung với ảnh màu thật

from PIL import Image  # noqa: E402

OUT = ROOT / "frontend" / "public" / "img"
DATA = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox"
COLL = "sentinel-1-rtc"
LAT, LON = 20.9716, 106.2834
WATER_LIN = 10 ** -1.8          # −18 dB
# (tên, khoảng ngày tìm, nhãn vi, nhãn en)
WANT = [
    ("yagi", date(2024, 9, 9), date(2024, 9, 14), "Lúc bão Yagi", "During Typhoon Yagi"),
    ("kho", date(2024, 12, 1), date(2025, 2, 28), "Mùa khô", "Dry season"),
]


def _items(bb: list[float], a: date, b: date) -> list[dict]:
    r = mpc._call(mpc.STAC, {"collections": [COLL], "bbox": bb, "datetime": f"{a.isoformat()}T00:00:00Z/{b.isoformat()}T23:59:59Z",
                             "limit": 50})
    feats = (r or {}).get("features") or []
    full = [f for f in feats if len(f.get("bbox") or []) == 4 and f["bbox"][0] <= bb[0] and f["bbox"][1] <= bb[1]
            and f["bbox"][2] >= bb[2] and f["bbox"][3] >= bb[3]]
    return full


def _png(item: str, bb: list[float], params: dict) -> Image.Image:
    q = urllib.parse.urlencode({"collection": COLL, "item": item, "width": W, "height": H, **params})
    url = f"{DATA}/{','.join(f'{v:.5f}' for v in bb)}.png?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "TerraTwin-ops/1.0"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return Image.open(io.BytesIO(r.read()))


def render(item: str, bb: list[float]) -> tuple[Image.Image, float, float]:
    grey = _png(item, bb, {"assets": "vv", "rescale": "0,0.25", "colormap_name": "greys_r"}).convert("RGBA")
    mask = _png(item, bb, {"expression": f"where((vv>0)&(vv<{WATER_LIN:.4f}),1,0)", "asset_as_band": "True",
                           "colormap": '{"1":[29,120,200,215]}', "nodata": "0"}).convert("RGBA")
    px = list(mask.getdata())
    water = sum(1 for p in px if p[3] > 0) / max(1, len(px))
    g = list(grey.convert("L").getdata())
    nodata = sum(1 for v in g if v == 0) / max(1, len(g))
    return Image.alpha_composite(grey, mask).convert("RGB"), water, nodata


def main() -> None:
    bb = box(LAT, LON)
    meta: dict[str, dict] = {}
    track = None
    for name, a, b, vi, en in WANT:
        items = _items(bb, a, b)
        if track:   # ngày khô: cùng quỹ đạo với cảnh Yagi để hai ảnh so được với nhau
            items = [f for f in items if (f["properties"].get("sat:orbit_state"), f["properties"].get("sat:relative_orbit")) == track]
        if not items:
            raise SystemExit(f"{name}: không có cảnh Sentinel-1 phủ trọn khung {bb} trong {a}…{b}")
        best = None
        for f in sorted(items, key=lambda f: f["properties"]["datetime"])[:8]:
            img, water, nodata = render(f["id"], bb)
            if nodata > 0.01:
                continue
            # Yagi: lấy cảnh nhiều nước nhất trong cửa sổ; mùa khô: ít nước nhất
            score = water if name == "yagi" else -water
            if best is None or score > best[0]:
                best = (score, f, img, water)
        if best is None:
            raise SystemExit(f"{name}: các cảnh đều có mảng không dữ liệu")
        _, f, img, water = best
        if name == "yagi":
            track = (f["properties"].get("sat:orbit_state"), f["properties"].get("sat:relative_orbit"))
        path = OUT / f"radar-tue-tinh-{name}.webp"
        img.save(path, "WEBP", quality=80, method=6)
        meta[name] = {"src": f"/img/radar-tue-tinh-{name}.webp", "w": W, "h": H, "date": f["properties"]["datetime"][:10],
                      "scene": f["id"], "orbit": f["properties"].get("sat:orbit_state"),
                      "relative_orbit": f["properties"].get("sat:relative_orbit"),
                      "water_pct": round(100 * water, 1), "label_vi": vi, "label_en": en, "lat": LAT, "lon": LON}
        print(f"{name}: {meta[name]['date']} {meta[name]['orbit']} #{meta[name]['relative_orbit']} nước {meta[name]['water_pct']}% · "
              f"{path.stat().st_size // 1024} KB")
    (ROOT / "frontend" / "lib" / "radar-images.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
