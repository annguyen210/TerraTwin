"""PHÂN BỐ ĐỘ "NỔ" CỦA LỜI RAO trên tin đất THẬT (v1.32.0, 20/12/2026) — cho services/listing_hype.py.

    backend/.venv/Scripts/python.exe ops/hype_lexicon.py D:/tt-scratch

Mẫu cố định 60 000 tin "Đất" (bỏ trùng, hạt giống 20261220) từ 3 shard đã ghim của tinixai/vietnam-real-estates (CC BY-NC 4.0);
đo điểm của từng tin bằng đúng hàm sản phẩm dùng (listing_hype.measure) rồi ghi các phân vị. Không chép chữ tin vào repo —
chỉ phân vị + tỉ lệ tin có từng cụm.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ops"))
OUT = ROOT / "backend" / "data" / "eval" / "hype_lexicon.json"
QS = [0, 5, 10, 25, 50, 60, 75, 90, 95, 99, 100]


def main() -> None:
    import numpy as np

    from app.services.listing_hype import HYPE, URGE, measure
    from listing_crf import load
    rows = load(Path(sys.argv[1] if len(sys.argv) > 1 else "D:/tt-scratch"))
    texts = [r["text"] for r in rows if len(r["text"]) >= 50]
    sample = random.Random(20261220).sample(texts, min(60_000, len(texts)))
    ms = [measure(t) for t in sample]
    ms = [m for m in ms if m["words"] >= 15]
    scores = np.array([m["score"] for m in ms])
    q = [[p, round(float(np.percentile(scores, p)), 3)] for p in QS]
    freq = {}
    for m in ms:
        for w in set(m["hype"] + m["urge"]):
            freq[w] = freq.get(w, 0) + 1
    out = {"n": len(ms), "quantiles": q, "seed": 20261220,
           "phrase_pct": {w: round(100 * freq.get(w, 0) / len(ms), 2) for w in HYPE + URGE},
           "source": "tinixai/vietnam-real-estates (CC BY-NC 4.0) — 3 shard ghim ở ops/listing_gate_hf.py; tin 'Đất' bỏ trùng",
           "script": "ops/hype_lexicon.py"}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(ms)} tin · phân vị {q} → {OUT}")


if __name__ == "__main__":
    main()
