"""BỘ CA CHẤM "CANH ĐẤT TỪ XA" (v1.56.0) — nhãn ĐỘC LẬP từ Hansen/UMD Global Forest Change v1.12, không do TerraTwin gán.

    cd backend && python ../ops/land_change_cases.py      # ghi data/eval/land_change_cases.json (chạy MỘT lần, rồi chốt)

Dương tính (có thay đổi thật): khối 3×3 điểm ảnh Hansen (~83 × 83 m, cỡ ô thửa 70 × 70 m của land_change) mà CẢ 9 điểm cùng
ghi mất tán cây trong một năm Y ∈ 2018–2024 — mảng chặt / cháy / đổ thật, không phải điểm lẻ.
Âm tính (không đổi): khối 11×11 (~300 m) KHÔNG điểm nào mất tán cây năm nào 2001–2024 và tán cây năm 2000 ≥ 50 % ở mọi điểm —
rừng ổn định. Giới hạn nói thẳng: bộ này chỉ chấm được loại "mất cây xanh"; "xây dựng / san lấp" KHÔNG có nhãn độc lập → chưa đo.

7 vùng có rừng trồng / rừng tự nhiên xen nhau (Tuyên Quang, Yên Bái, Nghệ An, Quảng Nam, Gia Lai, Đắk Nông, Bình Phước). Mỗi vùng
một cửa sổ 360 × 360 điểm ảnh (~10 km). Chọn ngẫu nhiên với hạt giống cố định, các ca cách nhau ≥ 1,5 km (vùng so sánh ±600 m
của land_change không chồng lên nhau). Tách dev / test theo SHA-256 của mã ca — cố định, không chọn tay.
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

import numpy as np  # noqa: E402

from app.services import hansen_gfc as hg  # noqa: E402

OUT = os.path.join(HERE, "..", "backend", "data", "eval", "land_change_cases.json")
SEED = 20261227
WIN = 360
REGIONS = [("Tuyên Quang", 21.80, 105.20), ("Yên Bái", 21.70, 104.60), ("Nghệ An", 19.20, 104.90), ("Quảng Nam", 15.60, 108.10),
           ("Gia Lai", 14.05, 108.20), ("Đắk Nông", 12.20, 107.60), ("Bình Phước", 11.80, 106.90)]
# Rừng ổn định hiếm ở vùng rừng trồng → thêm vùng ÂM TÍNH riêng là vườn quốc gia / khu bảo tồn (chỉ lấy âm tính ở đó)
NEG_REGIONS = [("Cúc Phương", 20.30, 105.60), ("Pù Mát", 18.95, 104.70), ("Bạch Mã", 16.20, 107.85), ("Chư Yang Sin", 12.40, 108.40),
               ("Cát Tiên", 11.45, 107.35)]
POS_PER_REGION = 10
NEG_PER_REGION = 10
NEG_HALF = 5                 # khối âm tính (2·5+1)² = 11 × 11 điểm ảnh ≈ 300 m
MIN_KM = 1.5


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.32, (a[1] - b[1]) * 111.32 * math.cos(math.radians(a[0])))


def main() -> None:
    rnd = random.Random(SEED)
    cases = []
    for name, lat, lon, neg_only in [(*r, False) for r in REGIONS] + [(*r, True) for r in NEG_REGIONS]:
        tile, top, left = hg.tile_name(lat, lon)
        r_c = int((top - lat) / hg.PIX) - WIN // 2
        c_c = int((lon - left) / hg.PIX) - WIN // 2
        loss = hg.read_rows("lossyear", tile, r_c, r_c + WIN, c_c, c_c + WIN).astype(np.int16)
        tc = hg.read_rows("treecover2000", tile, r_c, r_c + WIN, c_c, c_c + WIN)
        to_ll = lambda r, c: (round(top - (r_c + r + 0.5) * hg.PIX, 5), round(left + (c_c + c + 0.5) * hg.PIX, 5))  # noqa: E731
        pos, neg = [], []
        for r in range(1, WIN - 1):
            for c in range(1, WIN - 1):
                y = loss[r, c]
                if 18 <= y <= 24 and (loss[r - 1:r + 2, c - 1:c + 2] == y).all():
                    pos.append((r, c, 2000 + int(y)))
        h = NEG_HALF
        for r in range(h, WIN - h, 3):
            for c in range(h, WIN - h, 3):
                if (loss[r - h:r + h + 1, c - h:c + h + 1] == 0).all() and (tc[r - h:r + h + 1, c - h:c + h + 1] >= 50).all():
                    neg.append((r, c))
        rnd.shuffle(pos)
        rnd.shuffle(neg)
        took: list[tuple[float, float]] = []

        def pick(cands, n, kind):
            k = 0
            for cand in cands:
                ll = to_ll(cand[0], cand[1])
                if any(km(ll, t) < MIN_KM for t in took):
                    continue
                took.append(ll)
                cid = f"{kind}-{name}-{ll[0]:.5f},{ll[1]:.5f}"
                split = "dev" if int(hashlib.sha256(cid.encode()).hexdigest(), 16) % 2 == 0 else "test"
                cases.append({"id": cid, "kind": kind, "region": name, "lat": ll[0], "lon": ll[1],
                              "loss_year": cand[2] if kind == "pos" else None, "split": split})
                k += 1
                if k >= n:
                    break
            return k

        np_ = 0 if neg_only else pick(pos, POS_PER_REGION, "pos")
        nn = pick(neg, NEG_PER_REGION, "neg")
        print(f"{name}: {len(pos)} khối mất cây, {len(neg)} khối rừng ổn định → chọn {np_} + {nn}", flush=True)
    body = {"source": hg.NAME, "seed": SEED, "window_px": WIN, "min_km": MIN_KM, "neg_block_px": 2 * NEG_HALF + 1,
            "regions": [r[0] for r in REGIONS], "neg_regions": [r[0] for r in NEG_REGIONS], "cases": cases}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=1)
    raw = open(OUT, "rb").read()
    print(len(cases), "ca;", "sha256", hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
