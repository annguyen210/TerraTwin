"""BỘ CA "ruộng bị san lấp / xây mới" (v1.60.0) — đo ĐỘ NHẠY của "canh đất" trên ruộng, nhãn Impact Observatory theo năm.

    cd backend && python ../ops/land_change_built_cases.py      # ghi data/eval/land_change_built_cases.json (chạy một lần, chốt)

Nhãn: Impact Observatory / Esri 10 m Annual Land Use Land Cover v02 (2017–2023, Planetary Computer `io-lulc-annual-v02`) — mô hình
của hãng khác, độc lập với AlphaEarth (Google) mà land_change dùng. GHSL (JRC) đã định dùng nhưng máy chủ tải của JRC đang tạm ngưng
(28/12/2026, mọi đường dẫn chuyển sang trang "temporary unavailability"), và GHSL chỉ có mốc 5 năm nên không cho biết NĂM xây.

Ca dương tính = ô 70 × 70 m (7 × 7 điểm ảnh IO, đúng cỡ ô thửa của land_change) mà:
  · năm 2017 … Y−2: đất trồng trọt (IO lớp 5) ≥ 80 % (ít nhất 2017);
  · năm Y−1: tự do (giai đoạn san lấp — đất trống / cỏ);
  · năm Y … 2023: bề mặt xây dựng (IO lớp 7) ≥ 70 % mọi năm (xây xong và giữ nguyên).
  Y ∈ 2019 … 2022. Vùng: 8 vùng ven đô đang mở rộng (khác các vùng của cổng ruộng trước). Hạt giống cố định, ≤ PER ca mỗi vùng,
  các ca cách nhau ≥ 1 km. Cổng (ops/land_change_built_gate.py) đối chiếu thêm ESA WorldCover 2020/2021 (nguồn thứ ba).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys
import urllib.request

import numpy as np
import rasterio
from rasterio.warp import transform, transform_bounds
from rasterio.windows import from_bounds

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "backend", "data", "eval", "land_change_built_cases.json")
SEED = 20261229
HALF = 0.06            # nửa cạnh vùng đọc (độ) ≈ 6,6 km
B = 7                  # cạnh khối (điểm ảnh 10 m) = ô thửa 70 m
PER = 8
YEARS = list(range(2017, 2024))
CROP, BUILT = 5, 7
REGIONS = [("Đông Anh (Hà Nội)", 21.13, 105.86), ("Văn Giang (Hưng Yên)", 20.94, 105.93), ("Thuận An–Tân Uyên (Bình Dương)", 11.03, 106.72),
           ("Nhơn Trạch (Đồng Nai)", 10.72, 106.90), ("Thuỷ Nguyên (Hải Phòng)", 20.93, 106.66), ("Điện Bàn (Quảng Nam)", 15.93, 108.24),
           ("Việt Yên (Bắc Giang)", 21.27, 106.10), ("Bình Xuyên (Vĩnh Phúc)", 21.30, 105.66)]
STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
UA = {"User-Agent": "TerraTwin/eval (+https://github.com/annguyen210/TerraTwin)", "Content-Type": "application/json"}


def get(url, data=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=90))


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.32, (a[1] - b[1]) * 111.32 * math.cos(math.radians(a[0])))


def stack(lat0, lon0, tok):
    """Đọc IO 2017–2023 cùng một cửa sổ → (mảng [7,H,W], transform, crs)."""
    box = [lon0 - HALF, lat0 - HALF, lon0 + HALF, lat0 + HALF]
    feats = get(STAC, {"collections": ["io-lulc-annual-v02"], "intersects": {"type": "Point", "coordinates": [lon0, lat0]}, "limit": 20})["features"]
    by = {int(f["properties"]["start_datetime"][:4]): f for f in feats}
    arrs, tf, crs, win = [], None, None, None
    for y in YEARS:
        with rasterio.open(by[y]["assets"]["data"]["href"] + "?" + tok) as ds:
            if win is None:
                crs = ds.crs
                win = from_bounds(*transform_bounds("EPSG:4326", crs, *box), ds.transform).round_offsets().round_lengths()
                tf = ds.window_transform(win)
            arrs.append(ds.read(1, window=win, boundless=True, fill_value=0))
    h = min(a.shape[0] for a in arrs) // B * B
    w = min(a.shape[1] for a in arrs) // B * B
    return np.stack([a[:h, :w] for a in arrs]), tf, crs


def blocks(a, code):
    """Tỉ lệ lớp `code` trong từng khối B × B → [năm, hb, wb]."""
    t, h, w = a.shape
    return (a == code).reshape(t, h // B, B, w // B, B).mean(axis=(2, 4))


def candidates(st):
    crop, built = blocks(st, CROP), blocks(st, BUILT)
    out = []
    for Y in range(2019, 2023):
        i = YEARS.index(Y)
        pre = (crop[: i - 1] >= 0.8).all(axis=0)            # 2017 … Y−2
        post = (built[i:] >= 0.7).all(axis=0)                # Y … 2023
        for r, c in zip(*np.nonzero(pre & post)):
            out.append((Y, int(r), int(c), [round(float(x), 2) for x in crop[:, r, c]], [round(float(x), 2) for x in built[:, r, c]]))
    return out


def main() -> None:
    rnd = random.Random(SEED)
    tok = get("https://planetarycomputer.microsoft.com/api/sas/v1/token/io-lulc-annual-v02")["token"]
    cases, took = [], []
    for name, lat0, lon0 in REGIONS:
        st, tf, crs = stack(lat0, lon0, tok)
        cand = candidates(st)
        rnd.shuffle(cand)
        got = 0
        for Y, r, c, crop, built in cand:
            x, y = tf * ((c + 0.5) * B, (r + 0.5) * B)
            lon, lat = (v[0] for v in transform(crs, "EPSG:4326", [x], [y]))
            lat, lon = round(lat, 5), round(lon, 5)
            if any(km((lat, lon), t) < 1.0 for t in took):
                continue
            took.append((lat, lon))
            cases.append({"id": f"built-{name}-{lat:.5f},{lon:.5f}", "region": name, "lat": lat, "lon": lon, "Y": Y,
                          "io_crop": dict(zip(map(str, YEARS), crop)), "io_built": dict(zip(map(str, YEARS), built))})
            got += 1
            if got >= PER:
                break
        print(f"{name}: {len(cand)} khối đủ tiêu chí → lấy {got}", flush=True)
    body = {"source": "Impact Observatory / Esri 10 m Annual LULC v02 2017–2023 (Planetary Computer io-lulc-annual-v02)",
            "rule": "2017…Y−2 trồng trọt ≥ 80 %; Y…2023 xây dựng ≥ 70 %; Y−1 tự do; ô 7 × 7 điểm ảnh", "seed": SEED, "cases": cases}
    raw = json.dumps(body, ensure_ascii=False, indent=1).encode("utf-8")
    with open(OUT, "wb") as f:
        f.write(raw)
    print(len(cases), "ca · sha256", hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
