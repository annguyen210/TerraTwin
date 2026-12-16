"""BẢNG ĐO DÒ CHUỖI trên tin rao đất THẬT (v1.25.0, 15/12/2026 — đợt G2 của file full upgrade).

    backend/.venv/Scripts/python.exe ops/string_arena.py D:/tt-scratch      # thư mục chứa shard_0000..0002.parquet

Nguồn: bộ công khai tinixai/vietnam-real-estates (CC BY-NC 4.0) — đúng 3 shard đã dùng cho cổng GĐ3 (ops/listing_gate_hf.py,
SHA-256 ghim ở đó). Lọc tin loại "Đất", mô tả ≥ 50 ký tự, bỏ trùng theo SHA-256 mô tả.

Đo trên mẫu cố định 2 000 tin (hạt giống 20261215): Aho-Corasick (một lượt cho mọi cụm từ — cái sản phẩm dùng) với KMP,
Boyer-Moore, thuật toán Z, Rabin-Karp (mỗi cụm một
lượt) và str.find; KHẲNG ĐỊNH cả sáu ra đúng cùng các chỗ khớp trên từng tin (dừng nếu lệch). Ghi thời gian và tỉ lệ tin
nhắc tới từng nhóm rủi ro giấy tờ (sau lọc ranh giới từ + phủ định, đúng như sản phẩm).

KHÔNG chép chữ tin vào repo: kết quả backend/data/eval/string_arena.json chỉ có số tổng hợp + mã băm shard.
Đọc Parquet bằng DuckDB (có trong .venv của đợt G1).
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "backend" / "data" / "eval" / "string_arena.json"
SHARDS = {   # trùng ops/listing_gate_hf.py RUNS
    "shard_0000.parquet": "e3fe7e7af9b4b4d01f6a93a3d9ba9dde49f7fc828eaa785a653d35d9d6a42e13",
    "shard_0001.parquet": "5c5600cde592f6d13d81898204d67c1bed54523c147e8a65666f436fdaf9c33e",
    "shard_0002.parquet": "d731d5785f9d46316c280e1353814f2477e35cef97092ae926e493c29447b2c9",
}
SEED, SAMPLE = 20261215, 2000
TIMING_NOTE = ("Thời gian đo MỘT lần mỗi lượt trên máy phát triển, dao động theo tải máy. Qua 4 lượt đo (15–16/12/2026): Aho-C"
               "orasick luôn nhanh nhất trong các cách Python thuần, Boyer-Moore luôn nhanh hơn KMP, Z và Rabin-Karp chậm nhất"
               " (thứ tự giữa hai cái đổi theo lượt); str.find (viết bằng C) lúc nhanh hơn, lúc chậm hơn Aho-Corasick.")


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(folder: Path) -> list[str]:
    import duckdb
    texts, seen = [], set()
    for name, sha in SHARDS.items():
        p = folder / name
        assert _sha(p) == sha, f"{name}: SHA-256 lệch — không phải shard đã ghim"
        lit = p.as_posix().replace("'", "''")          # rà mã PR #104: thư mục có dấu nháy đơn không làm hỏng câu SQL
        rows = duckdb.sql(f"SELECT description FROM read_parquet('{lit}') "
                          "WHERE property_type_name = 'Đất' AND description IS NOT NULL").fetchall()
        for (d,) in rows:
            d = d.strip()
            if len(d) < 50:
                continue
            k = hashlib.sha256(d.encode("utf-8")).hexdigest()
            if k not in seen:
                seen.add(k)
                texts.append(d[:5000])                 # sản phẩm cũng chỉ đọc 5 000 ký tự đầu
    return texts


def main() -> None:
    from app.services import listing_risk as L
    from app.services.textsearch import AhoCorasick, find_all_single

    texts = load(Path(sys.argv[1] if len(sys.argv) > 1 else "D:/tt-scratch"))
    pats = [p for _g, p in L._PATTERNS]
    ac = AhoCorasick(pats)
    # So khớp + đo giờ trên MẪU cố định (thuật toán một-mẫu bằng Python thuần chạy 87 lượt mỗi tin — cả kho mất hàng giờ);
    # tỉ lệ nhắc tới tính trên TOÀN BỘ kho bằng Aho-Corasick (đã khẳng định khớp str.find trên mẫu).
    import random
    sample = random.Random(SEED).sample(range(len(texts)), min(SAMPLE, len(texts)))
    folded = [L.fold_aligned(texts[i])[1] for i in sorted(sample)]

    methods = {"aho_corasick": lambda f: ac.find_all(f)}
    for a in ("kmp", "boyer_moore", "z", "rabin_karp", "naive"):
        methods[a] = (lambda algo: (lambda f: find_all_single(f, pats, algo)))(a)
    ref = [methods["naive"](f) for f in folded]
    res = {}
    for name, fn in methods.items():
        t0 = time.perf_counter()
        got = [fn(f) for f in folded]
        dt = time.perf_counter() - t0
        assert got == ref, f"{name} lệch str.find"
        res[name] = {"seconds": round(dt, 3), "ms_per_1000_listings": round(1000 * dt / len(folded) * 1000, 1),
                     "raw_hits": sum(len(g) for g in got)}

    groups = [g[0] for g in L.GROUPS]
    per = {g: 0 for g in groups}
    any_high = clean = 0
    for t in texts:
        hs = L.hits(t)
        live = {h["group"] for h in hs if h["group"] != "clean" and not h["negated"]}
        for g in live:
            per[g] += 1
        if live & {g[0] for g in L.GROUPS if g[1] == "high"}:
            any_high += 1
        if any(h["group"] == "clean" or h["negated"] for h in hs):
            clean += 1
    n = len(texts)
    out = {
        "protocol": "terratwin.string_arena/1",
        "built": "2026-12-15",
        "builder": "ops/string_arena.py",
        "source": "tinixai/vietnam-real-estates (Hugging Face, CC BY-NC 4.0) — 3 shard của cổng GĐ3, tin loại 'Đất', mô tả ≥ 50 ký tự, bỏ trùng",
        "shards": [{"name": k, "sha256": v} for k, v in SHARDS.items()],
        "n_listings": n,
        "n_patterns": len(pats),
        "arena_sample": {"n": len(folded), "seed": SEED},
        "identical_hits": True,
        "methods": res,
        "prevalence": {g: {"n": per[g], "pct": round(100 * per[g] / n, 2)} for g in groups},
        "any_high_pct": round(100 * any_high / n, 2),
        "clean_claim_pct": round(100 * clean / n, 2),
        "note": "Tỉ lệ tin NHẮC tới cụm từ (sau lọc ranh giới từ và phủ định) — không phải tỉ lệ tin có rủi ro thật; chữ tin không lưu.",
        "timing_note": TIMING_NOTE,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{n} tin · mẫu {len(folded)} · {len(pats)} cụm từ · cả 6 cách ra cùng {res['naive']['raw_hits']} chỗ khớp")
    for k, v in sorted(res.items(), key=lambda kv: kv[1]["seconds"]):
        print(f"  {k:13s} {v['seconds']:8.3f} s  ({v['ms_per_1000_listings']} ms / 1 000 tin)")
    for g in groups:
        print(f"  {g:12s} {out['prevalence'][g]['pct']:6.2f}%  ({per[g]})")
    print(f"  có ≥1 nhóm mức cao: {out['any_high_pct']}% · có lời cam kết sạch: {out['clean_claim_pct']}%")


if __name__ == "__main__":
    main()
