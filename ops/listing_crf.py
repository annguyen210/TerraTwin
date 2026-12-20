"""HUẤN LUYỆN + CHẤM CRF ĐỌC TIN RAO (v1.32.0, 20/12/2026) — giao thức đăng ký trước: backend/data/eval/listing_crf_protocol.json
(commit 970bdfa, đẩy lên GitHub TRƯỚC khi chạy script này).

    backend/.venv/Scripts/python.exe ops/listing_crf.py D:/tt-scratch

Nhãn YẾU từ cột có cấu trúc của chính tin (area, frontage_width, house_depth, road_width, price, house_direction) — không gán
tay. Tập học / kiểm tách theo SHA-256 mô tả (mod 10 = 0 là KIỂM). Chấm MỘT lần trên tập KIỂM, so với luật đang chạy
(services/price_ref.parse) cho diện tích và giá. Ra: backend/data/ml/listing_crf.crfsuite + backend/data/eval/listing_crf_result.json
(chỉ số tổng hợp, không chép chữ tin).
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
PROTO = ROOT / "backend" / "data" / "eval" / "listing_crf_protocol.json"
OUT_MODEL = ROOT / "backend" / "data" / "ml" / "listing_crf.crfsuite"
OUT_RESULT = ROOT / "backend" / "data" / "eval" / "listing_crf_result.json"
SHARDS = {
    "shard_0000.parquet": "e3fe7e7af9b4b4d01f6a93a3d9ba9dde49f7fc828eaa785a653d35d9d6a42e13",
    "shard_0001.parquet": "5c5600cde592f6d13d81898204d67c1bed54523c147e8a65666f436fdaf9c33e",
    "shard_0002.parquet": "d731d5785f9d46316c280e1353814f2477e35cef97092ae926e493c29447b2c9",
}
COLS = {"AREA": "area", "FRONT": "frontage_width", "DEPTH": "house_depth", "ROAD": "road_width", "PRICE": "price", "DIR": "house_direction"}
TOL = 0.005


def _sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(folder: Path) -> list[dict]:
    import duckdb
    rows, seen = [], set()
    for name, sha in SHARDS.items():
        p = folder / name
        assert _sha_file(p) == sha, f"{name}: SHA-256 lệch"
        lit = p.as_posix().replace("'", "''")
        q = (f"SELECT description, area, frontage_width, house_depth, road_width, try_cast(price AS DOUBLE), house_direction "
             f"FROM read_parquet('{lit}') WHERE property_type_name = 'Đất' AND description IS NOT NULL")
        for d, a, fw, hd, rw, pr, hdir in duckdb.sql(q).fetchall():
            d = d.strip()
            k = hashlib.sha256(d.encode("utf-8")).hexdigest()
            if not d or k in seen:
                continue
            seen.add(k)
            rows.append({"text": d, "sha": k, "AREA": a, "FRONT": fw, "DEPTH": hd, "ROAD": rw, "PRICE": pr, "DIR": hdir})
    return rows


def _close(v: float, target: float) -> bool:
    return target is not None and target > 0 and abs(v - target) / target <= TOL


def weak_labels(row: dict, toks: list[str]) -> tuple[list[str], bool]:
    """(nhãn từng từ, mơ hồ?) — số khớp ≥ 2 trường → mơ hồ (bỏ khỏi tập học theo giao thức)."""
    from app.services.listing_fields import _TRIEU, _TY, fold, num_values, price_of
    labels = ["O"] * len(toks)
    f = [fold(t) for t in toks]
    ambiguous = False
    for i, t in enumerate(toks):
        vals = num_values(t)
        if not vals:
            continue
        nxt = f[i + 1] if i + 1 < len(f) else ""
        hits = set()
        for fld in ("AREA", "FRONT", "DEPTH", "ROAD"):
            target = row.get(fld)
            if target is None:
                continue
            cand = list(vals) + ([vals[0] * 10_000] if fld == "AREA" and nxt == "ha" else [])
            if any(_close(v, target) for v in cand):
                hits.add(fld)
        if nxt in _TY or nxt in _TRIEU:
            span = toks[i:i + 4]
            p = price_of(span)
            if p is not None and _close(p, row.get("PRICE")):
                n = 2
                if nxt in _TY and i + 2 < len(toks) and toks[i + 2].isdigit() and len(toks[i + 2]) <= 3:
                    n = 4 if i + 3 < len(toks) and f[i + 3] in _TRIEU else 3
                for k in range(i, min(i + n, len(toks))):
                    labels[k] = "PRICE"
                continue
        if len(hits) > 1:
            ambiguous = True
        elif hits and labels[i] == "O":
            labels[i] = hits.pop()
    if row.get("DIR"):
        want = [fold(x) for x in str(row["DIR"]).replace("-", " ").split()]
        for i in range(len(toks) - len(want)):
            if f[i] == "huong" and f[i + 1:i + 1 + len(want)] == want:
                for k in range(i + 1, i + 1 + len(want)):
                    labels[k] = "DIR"
                break
    return labels, ambiguous


def eligible(row: dict, toks: list[str], fld: str) -> bool:
    """Tin có cột trường này VÀ giá trị đó xuất hiện được trong chữ tin (theo đúng luật gắn nhãn)."""
    if row.get(fld) in (None, "") or (fld != "DIR" and not row.get(fld)):
        return False
    labels, _ = weak_labels({k: (row[k] if k == fld else None) for k in COLS}, toks)
    return fld in labels


def predict_value(toks: list[str], labels: list[str], fld: str):
    from app.services.listing_fields import _span_value
    return _span_value(toks, [i for i, x in enumerate(labels) if x == fld], fld)


def correct(fld: str, pred, target) -> bool:
    if pred is None or target is None:
        return False
    if fld == "DIR":
        from app.services.listing_fields import fold
        return fold(str(pred)) == fold(str(target).replace("-", " "))
    return _close(float(pred), float(target))


def main() -> None:
    import pycrfsuite

    from app.services import price_ref
    from app.services.listing_fields import features, tokenize
    proto = json.loads(PROTO.read_text(encoding="utf-8"))
    P = proto["data"]
    t0 = time.time()
    rows = load(Path(sys.argv[1] if len(sys.argv) > 1 else "D:/tt-scratch"))
    test_all = [r for r in rows if int(r["sha"], 16) % 10 == 0]
    train_all = [r for r in rows if int(r["sha"], 16) % 10 != 0]
    rng = random.Random(P["seed"])
    train = rng.sample(train_all, min(P["train_sample"], len(train_all)))
    test = rng.sample(test_all, min(P["test_sample"], len(test_all)))
    print(f"{len(rows)} tin sau bỏ trùng · học {len(train)}/{len(train_all)} · kiểm {len(test)}/{len(test_all)} · {time.time() - t0:.0f}s")

    trainer = pycrfsuite.Trainer(verbose=False)
    n_amb = n_used = 0
    lab_count: dict[str, int] = {}
    for r in train:
        toks = tokenize(r["text"])
        labels, amb = weak_labels(r, toks)
        if amb:
            n_amb += 1
            continue
        trainer.append(features(toks), labels)
        n_used += 1
        for x in labels:
            lab_count[x] = lab_count.get(x, 0) + 1
    print(f"tin học dùng {n_used}, bỏ vì mơ hồ {n_amb}; nhãn: {lab_count}")
    trainer.set_params({"c1": 0.1, "c2": 0.01, "max_iterations": 80, "feature.possible_transitions": True})
    OUT_MODEL.parent.mkdir(parents=True, exist_ok=True)
    t1 = time.time()
    trainer.train(str(OUT_MODEL))
    print(f"học xong {time.time() - t1:.0f}s, mô hình {OUT_MODEL.stat().st_size // 1024} KB")

    tagger = pycrfsuite.Tagger()
    tagger.open(str(OUT_MODEL))
    stats = {f: {"eligible": 0, "pred": 0, "correct": 0, "rule_pred": 0, "rule_correct": 0} for f in COLS}
    for r in test:
        toks = tokenize(r["text"])
        labels = tagger.tag(features(toks))
        rule = price_ref.parse(r["text"])
        for fld in COLS:
            if not eligible(r, toks, fld):
                continue
            s = stats[fld]
            s["eligible"] += 1
            pv = predict_value(toks, labels, fld)
            if pv is not None:
                s["pred"] += 1
                s["correct"] += correct(fld, pv, r[fld])
            if fld in ("AREA", "PRICE"):
                rv = rule["area_m2"] if fld == "AREA" else rule["price_vnd"]
                if rv is not None:
                    s["rule_pred"] += 1
                    s["rule_correct"] += correct(fld, rv, r[fld])
    gate = {}
    for fld, s in stats.items():
        e = max(1, s["eligible"])
        s["precision"] = round(s["correct"] / s["pred"], 4) if s["pred"] else None
        s["coverage"] = round(s["pred"] / e, 4)
        s["overall"] = round(s["correct"] / e, 4)
        if fld in ("AREA", "PRICE"):
            s["rule_overall"] = round(s["rule_correct"] / e, 4)
            s["rule_precision"] = round(s["rule_correct"] / s["rule_pred"], 4) if s["rule_pred"] else None
            passed = s["eligible"] > 0 and s["overall"] >= s["rule_overall"]
            why = f"đúng chung CRF {s['overall']:.3f} vs luật {s['rule_overall']:.3f}"
        else:
            passed = s["pred"] > 0 and (s["precision"] or 0) >= 0.85
            why = f"đúng trên tin đọc ra {s['precision']} (ngưỡng 0,85)"
        gate[fld] = {"passed": bool(passed), "why": why}
        print(fld, s, "→", "ĐẠT" if passed else "TRƯỢT")
    OUT_RESULT.write_text(json.dumps({
        "protocol": "listing_crf_v1", "protocol_commit": "970bdfa", "scored": time.strftime("%Y-%m-%d"),
        "n_train_used": n_used, "n_train_ambiguous": n_amb, "n_test": len(test), "label_counts": lab_count,
        "params": {"c1": 0.1, "c2": 0.01, "max_iterations": 80, "max_tokens": 200},
        "model_kb": OUT_MODEL.stat().st_size // 1024, "fields": stats, "gate": gate,
        "note": "Nhãn yếu từ cột có cấu trúc của chính tin (không gán tay); chấm một lần trên tập KIỂM tách theo SHA-256.",
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", OUT_RESULT)


if __name__ == "__main__":
    main()
