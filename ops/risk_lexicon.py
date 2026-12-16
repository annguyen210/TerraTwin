"""GỢI Ý CỤM TỪ RỦI RO GIẤY TỜ TỪ TIN RAO THẬT (v1.28.0, 16/12/2026 — đợt G5 của file full upgrade).

    backend/.venv/Scripts/python.exe ops/risk_lexicon.py D:/tt-scratch

Từ điển của services/listing_risk.py do người viết — chắc chắn sót cách nói. Script này học vectơ từ trên đúng kho tin đã dùng
cho bảng đo (3 shard tinixai/vietnam-real-estates, tin "Đất", bỏ trùng; mẫu cố định 60 000 tin, mỗi tin 200 âm tiết đầu): đếm
đồng xuất hiện trong cửa sổ ±3 vị trí, chuyển sang PPMI (thông tin tương hỗ dương, làm trơn ngữ cảnh mũ 0,75), rút gọn bằng SVD
(TruncatedSVD 200 chiều) — cách nhúng từ "đếm rồi phân rã ma trận", tương đương Word2Vec về toán học (Levy & Goldberg 2014).
Đơn vị là âm tiết đơn + cặp âm tiết liền nhau (đã bỏ dấu).

Với mỗi nhóm rủi ro, lấy trung bình vectơ các cụm hạt giống rồi in các cụm gần nhất theo cosin kèm số tin có cụm đó →
backend/data/eval/risk_lexicon_candidates.json. Máy CHỈ GỢI Ý; cụm nào được thêm vào từ điển do duyệt tay (16/12/2026: Claude
duyệt, chưa có chuyên gia pháp lý duyệt — ghi trong listing_risk.py, mục LEARNED, kèm lý do) — không tự thêm. Chữ tin không lưu
(CC BY-NC): tệp kết quả chỉ có cụm từ + số đếm.
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ops"))
OUT = ROOT / "backend" / "data" / "eval" / "risk_lexicon_candidates.json"
SAMPLE, MAX_SYL, WINDOW, MIN_COUNT, DIM, SEED, TOP, BATCH = 60_000, 200, 3, 25, 200, 20261216, 25, 2_000
SEEDS = {   # nhóm → cụm hạt giống (âm tiết nối bằng "_")
    "vi_bang": ["vi_bang"], "giay_tay": ["giay_tay"], "chua_so": ["dang_lam", "lam_so"], "gop_von": ["gop_von", "phan_lo"],
    "so_chung": ["so_chung", "dong_so"], "nong_nghiep": ["nong_nghiep", "cln"], "quy_hoach": ["quy_hoach", "lo_gioi"],
    "the_chap": ["the_chap", "tranh_chap", "giai_chap"], "ep_coc": ["ban_gap", "can_tien"],
}


def main() -> None:
    from scipy import sparse
    from sklearn.decomposition import TruncatedSVD
    from string_arena import load
    from app.services import listing_risk as L

    t0 = time.time()
    texts = load(Path(sys.argv[1] if len(sys.argv) > 1 else "D:/tt-scratch"))
    pick = random.Random(SEED).sample(range(len(texts)), min(SAMPLE, len(texts)))
    docs = [re.findall(r"[a-z0-9]+", L.fold_aligned(texts[i])[1])[:MAX_SYL] for i in sorted(pick)]
    cnt: Counter[str] = Counter()
    df: Counter[str] = Counter()
    for syl in docs:
        toks = syl + [f"{a}_{b}" for a, b in zip(syl, syl[1:])]
        cnt.update(toks)
        df.update(set(toks))
    vocab = sorted(w for w, c in cnt.items() if c >= MIN_COUNT and not w.isdigit())
    idx = {w: i for i, w in enumerate(vocab)}
    V = len(vocab)
    # mỗi tin → hai dãy cùng chỉ số vị trí: âm tiết tại i, cặp âm tiết (i, i+1) tại i; -1 = không có trong từ vựng
    C = sparse.csr_matrix((V, V), dtype=np.float64)
    for b0 in range(0, len(docs), BATCH):
        keys = []
        for syl in docs[b0:b0 + BATCH]:
            n = len(syl)
            if n < 2:
                continue
            uni = np.array([idx.get(s, -1) for s in syl], dtype=np.int64)
            bi = np.array([idx.get(f"{syl[i]}_{syl[i + 1]}", -1) for i in range(n - 1)] + [-1], dtype=np.int64)
            streams = (uni, bi)
            for a in streams:
                for b in streams:
                    for d in range(1, WINDOW + 1):
                        x, y = a[:-d], b[d:]
                        ok = (x >= 0) & (y >= 0)
                        keys.append(x[ok] * V + y[ok])
                        keys.append(y[ok] * V + x[ok])          # đối xứng
        if not keys:
            continue
        k, c = np.unique(np.concatenate(keys), return_counts=True)
        C = C + sparse.csr_matrix((c.astype(np.float64), (k // V, k % V)), shape=(V, V))
    total = C.sum()
    pw = np.asarray(C.sum(axis=1)).ravel() / total
    pc = (np.asarray(C.sum(axis=0)).ravel() / total) ** 0.75
    pc /= pc.sum()
    Co = C.tocoo()
    pmi = np.log((Co.data / total) / (pw[Co.row] * pc[Co.col]))
    keep = pmi > 0
    P = sparse.csr_matrix((pmi[keep], (Co.row[keep], Co.col[keep])), shape=(V, V))
    svd = TruncatedSVD(n_components=DIM, random_state=SEED, algorithm="randomized", n_iter=7)
    U = svd.fit_transform(P)
    E = U / np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9)
    known = {p.replace(" ", "_") for _g, p in L._PATTERNS}
    out_groups = {}
    for g, seeds in SEEDS.items():
        seeds = [s for s in seeds if s in idx]
        if not seeds:
            continue
        q = E[[idx[s] for s in seeds]].mean(axis=0)
        q = q / max(float(np.linalg.norm(q)), 1e-9)      # rà mã PR #107: chuẩn hoá để E @ q đúng là cosin
        sim = E @ q
        cand = []
        for i in np.argsort(-sim):
            w = vocab[i]
            if w in seeds:
                continue
            cand.append({"term": w.replace("_", " "), "cos": round(float(sim[i]), 3), "listings": int(df[w]),
                         "in_dictionary": w in known or any(k in w for k in known)})   # đã có (hoặc chứa một cụm đã có)
            if len(cand) >= TOP:
                break
        out_groups[g] = {"seeds": [s.replace("_", " ") for s in seeds], "candidates": cand}
    out = {
        "protocol": "terratwin.risk_lexicon/1", "built": "2026-12-16", "builder": "ops/risk_lexicon.py",
        "source": "tinixai/vietnam-real-estates (CC BY-NC 4.0) — cùng kho với ops/string_arena.py; chỉ lưu cụm từ + số đếm",
        "n_listings": len(texts), "sample": len(docs), "max_syllables": MAX_SYL, "vocab": V, "window": WINDOW,
        "min_count": MIN_COUNT, "dim": DIM, "seed": SEED, "explained_variance": round(float(svd.explained_variance_ratio_.sum()), 4),
        "method": "đồng xuất hiện ±3 vị trí (âm tiết + cặp âm tiết) → PPMI (ngữ cảnh mũ 0,75) → TruncatedSVD 200 chiều; láng giềng cosin quanh trung bình vectơ hạt giống",
        "groups": out_groups, "seconds": round(time.time() - t0, 1),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(texts)} tin · mẫu {len(docs)} · từ vựng {V} · {out['seconds']} s")
    for g, v in out_groups.items():
        print(g, "←", ", ".join(v["seeds"]))
        print("   ", " | ".join(f"{c['term']}({c['listings']}){'*' if c['in_dictionary'] else ''}" for c in v["candidates"]))


if __name__ == "__main__":
    main()
