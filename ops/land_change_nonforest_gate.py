"""CỔNG "canh đất" trên RUỘNG / KHU DÂN CƯ ổn định (v1.58.0) — đúng giao thức backend/data/eval/land_change_nonforest_protocol.json.

    cd backend && python ../ops/land_change_nonforest_gate.py     # ghi data/eval/land_change_nonforest_rows.jsonl + _result.json
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from app.services import land_change as lc  # noqa: E402

EVAL = os.path.join(HERE, "..", "backend", "data", "eval")
PROTO = os.path.join(EVAL, "land_change_nonforest_protocol.json")
CASES = os.path.join(EVAL, "land_change_nonforest_cases.json")
ROWS = os.path.join(EVAL, "land_change_nonforest_rows.jsonl")
OUT = os.path.join(EVAL, "land_change_nonforest_result.json")
_lock = threading.Lock()


def wilson(k: int, n: int) -> list[float] | None:
    if not n:
        return None
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def run_case(c: dict) -> dict:
    try:
        y = lc.yearly(c["lat"], c["lon"], years=(2021,))
        err = None
    except Exception as e:  # noqa: BLE001
        y, err = None, str(e)[:200]
    row = {"id": c["id"], "kind": c["kind"], "years": (y or {}).get("years", []), "error": err}
    with _lock:
        with open(ROWS, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def main() -> None:
    proto = json.load(open(PROTO, encoding="utf-8"))
    raw = open(CASES, "rb").read()
    if hashlib.sha256(raw).hexdigest() != proto["cases_sha256"]:
        sys.exit("Tệp ca đã đổi so với giao thức")
    cases = json.loads(raw)["cases"]
    done = {}
    if os.path.exists(ROWS):
        for line in open(ROWS, encoding="utf-8"):
            r = json.loads(line)
            if r.get("years"):
                done[r["id"]] = r
    todo = [c for c in cases if c["id"] not in done]
    print(f"{len(cases)} ca, đã có {len(done)}, chạy {len(todo)}", flush=True)
    with ThreadPoolExecutor(6) as ex:
        for i, r in enumerate(ex.map(run_case, todo), 1):
            done[r["id"]] = r
            if i % 10 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    out = {}
    for kind in ("crop", "built"):
        ks = [c for c in cases if c["kind"] == kind]
        read = [done[c["id"]] for c in ks if done.get(c["id"], {}).get("years")]
        fa = sum(any(y["year"] == 2021 and y["pct"] >= lc.UNUSUAL_PCT for y in r["years"]) for r in read)
        rate = round(fa / len(read), 3) if read else None
        out[kind] = {"n": len(ks), "read": len(read), "false_alarms": fa, "rate": rate, "wilson95": wilson(fa, len(read)),
                     "passed": rate is not None and rate <= 0.05}
    res = {"protocol_sha256": hashlib.sha256(open(PROTO, "rb").read()).hexdigest(), "T": lc.UNUSUAL_PCT,
           "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **out}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
