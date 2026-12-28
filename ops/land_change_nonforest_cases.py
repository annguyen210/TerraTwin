"""BỘ CA "canh đất" trên RUỘNG và KHU DÂN CƯ ổn định (v1.58.0) — nhãn ESA WorldCover 2020 v100 + 2021 v200 (độc lập với TerraTwin).

    cd backend && python ../ops/land_change_nonforest_cases.py      # ghi data/eval/land_change_nonforest_cases.json (chạy một lần, chốt)

Cổng 1.56 chỉ đo báo nhầm trên RỪNG ổn định. Ở đây: điểm ngẫu nhiên (hạt giống cố định) trong 6 vùng đồng bằng và 6 thành phố; giữ
điểm mà ô 70 × 70 m quanh nó (đúng cỡ ô thửa của land_change) là ĐẤT TRỒNG TRỌT ≥ 90 % (vùng đồng bằng) hoặc BỀ MẶT XÂY DỰNG ≥ 90 %
(thành phố) ở CẢ HAI bản WorldCover 2020 và 2021. Nhãn chỉ nói chắc về 2020→2021 → cổng chỉ chấm năm 2021. Các ca cách nhau ≥ 1,5 km.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from app.services import landuse, mpc  # noqa: E402

OUT = os.path.join(HERE, "..", "backend", "data", "eval", "land_change_nonforest_cases.json")
SEED = 20261228
HALF = 0.12            # nửa cạnh vùng lấy mẫu (độ) ≈ 13 km
PER = 10
MAX_TRIES = 60
CROP = [("Cần Thơ", 10.10, 105.62), ("An Giang", 10.42, 105.30), ("Đồng Tháp", 10.50, 105.72), ("Thái Bình", 20.45, 106.35),
        ("Nam Định", 20.28, 106.20), ("Nghệ An", 18.92, 105.55)]
BUILT = [("Hà Nội", 21.02, 105.84), ("TP Hồ Chí Minh", 10.78, 106.68), ("Đà Nẵng", 16.06, 108.21), ("Hải Phòng", 20.85, 106.68),
         ("Cần Thơ (đô thị)", 10.03, 105.77), ("Huế", 16.46, 107.59)]


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.32, (a[1] - b[1]) * 111.32 * math.cos(math.radians(a[0])))


def items(box):
    r = mpc._call(mpc.STAC, {"collections": [landuse.COLLECTION], "bbox": box, "limit": 5})
    feats = sorted((r or {}).get("features") or [], key=lambda f: f.get("properties", {}).get("start_datetime", ""))
    return [f["id"] for f in feats]


def share(item, box, code):
    h = landuse._histogram(item, box)
    if not h:
        return None
    return h.get(code, 0.0) / sum(h.values())


def main() -> None:
    rnd = random.Random(SEED)
    cases, took = [], []
    for kind, code, regions in (("crop", 40, CROP), ("built", 50, BUILT)):
        for name, lat0, lon0 in regions:
            got = tries = 0
            while got < PER and tries < MAX_TRIES:
                tries += 1
                lat = round(lat0 + rnd.uniform(-HALF, HALF), 5)
                lon = round(lon0 + rnd.uniform(-HALF, HALF), 5)
                if any(km((lat, lon), t) < 1.5 for t in took):
                    continue
                box = mpc.bbox_around(lat, lon, 35.0)
                its = items(box)
                y20 = next((i for i in its if "2020" in i), None)
                y21 = next((i for i in its if "2021" in i), None)
                if not (y20 and y21):
                    continue
                a = share(y20, box, code)
                if a is None or a < 0.9:
                    continue
                b = share(y21, box, code)
                if b is None or b < 0.9:
                    continue
                took.append((lat, lon))
                cid = f"{kind}-{name}-{lat:.5f},{lon:.5f}"
                cases.append({"id": cid, "kind": kind, "region": name, "lat": lat, "lon": lon, "wc2020": round(a, 3), "wc2021": round(b, 3)})
                got += 1
            print(f"{kind} {name}: {got} ca / {tries} lần thử", flush=True)
    body = {"source": "ESA WorldCover 10 m 2020 v100 + 2021 v200 (Microsoft Planetary Computer, collection esa-worldcover)",
            "seed": SEED, "half_deg": HALF, "share_min": 0.9, "box_m": 70, "cases": cases}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(body, f, ensure_ascii=False, indent=1)
    print(len(cases), "ca; sha256", hashlib.sha256(open(OUT, "rb").read()).hexdigest())


if __name__ == "__main__":
    main()
