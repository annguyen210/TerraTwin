"""BỘ CA KIỂM (test) cho ngưỡng RIÊNG của RUỘNG (v1.59.0) — 7 vùng đồng bằng MỚI, hạt giống MỚI, không trùng ca dev.

    cd backend && python ../ops/land_change_crop_cases.py      # ghi data/eval/land_change_crop_test_cases.json (chạy một lần, chốt)

Dev = 60 ô ruộng của cổng v1.58.0 (land_change_nonforest_rows.jsonl, đã chấm). Ở đây lấy 63 ô MỚI theo đúng tiêu chí cũ: ô 70 × 70 m là
đất trồng trọt ≥ 90 % ở cả ESA WorldCover 2020 và 2021, cách nhau ≥ 1,5 km, ở 7 vùng KHÁC 6 vùng dev.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from land_change_nonforest_cases import HALF, MAX_TRIES, items, km, share  # noqa: E402
from app.services import mpc  # noqa: E402

OUT = os.path.join(HERE, "..", "backend", "data", "eval", "land_change_crop_test_cases.json")
SEED = 20261229
PER = 9
REGIONS = [("Long An", 10.65, 106.25), ("Hậu Giang", 9.80, 105.60), ("Sóc Trăng", 9.60, 105.90), ("Hải Dương", 20.90, 106.35),
           ("Bắc Ninh", 21.10, 106.10), ("Thanh Hoá", 19.90, 105.75), ("Quảng Ngãi", 15.10, 108.80)]


def main() -> None:
    rnd = random.Random(SEED)
    cases, took = [], []
    for name, lat0, lon0 in REGIONS:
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
            a = share(y20, box, 40)
            if a is None or a < 0.9:
                continue
            b = share(y21, box, 40)
            if b is None or b < 0.9:
                continue
            took.append((lat, lon))
            cases.append({"id": f"crop-{name}-{lat:.5f},{lon:.5f}", "kind": "crop", "region": name, "lat": lat, "lon": lon,
                          "wc2020": round(a, 3), "wc2021": round(b, 3)})
            got += 1
        print(f"{name}: {got} ca / {tries} lần thử", flush=True)
    body = {"source": "ESA WorldCover 10 m 2020 v100 + 2021 v200 (Planetary Computer)", "seed": SEED, "share_min": 0.9, "box_m": 70, "cases": cases}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(body, f, ensure_ascii=False, indent=1)
    print(len(cases), "ca; sha256", hashlib.sha256(open(OUT, "rb").read()).hexdigest())


if __name__ == "__main__":
    main()
