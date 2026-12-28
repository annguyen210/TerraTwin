"""CỔNG ngưỡng RIÊNG cho RUỘNG (v1.59.0) — đúng giao thức backend/data/eval/land_change_crop_protocol.json.

    cd backend && python ../ops/land_change_crop_gate.py     # ghi data/eval/land_change_crop_rows.jsonl + land_change_crop_result.json

Dev = 60 ô ruộng đã chấm ở cổng v1.58.0 (land_change_nonforest_rows.jsonl): chọn ngưỡng NHỎ NHẤT trong {95, 97, 99} có báo nhầm ≤ 5 %.
Test = 63 ô ruộng MỚI (land_change_crop_test_cases.json): chấm một lần ở ngưỡng đã chọn — ĐẠT khi báo nhầm ≤ 5 %.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from land_change_nonforest_gate import wilson  # noqa: E402
from app.services import land_change as lc  # noqa: E402

EVAL = os.path.join(HERE, "..", "backend", "data", "eval")
PROTO = os.path.join(EVAL, "land_change_crop_protocol.json")
DEV_ROWS = os.path.join(EVAL, "land_change_nonforest_rows.jsonl")
CASES = os.path.join(EVAL, "land_change_crop_test_cases.json")
ROWS = os.path.join(EVAL, "land_change_crop_rows.jsonl")
OUT = os.path.join(EVAL, "land_change_crop_result.json")
_lock = threading.Lock()


def fa(rows: list[dict], T: float) -> tuple[int, int]:
    read = [r for r in rows if r.get("years")]
    return sum(any(y["year"] == 2021 and y["pct"] >= T for y in r["years"]) for r in read), len(read)


def run_case(c: dict) -> dict:
    try:
        y = lc.yearly(c["lat"], c["lon"], years=(2021,))
        err = None
    except Exception as e:  # noqa: BLE001
        y, err = None, str(e)[:200]
    row = {"id": c["id"], "years": (y or {}).get("years", []), "error": err}
    with _lock:
        with open(ROWS, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def main() -> None:
    proto = json.load(open(PROTO, encoding="utf-8"))
    raw = open(CASES, "rb").read()
    if hashlib.sha256(raw).hexdigest() != proto["cases_sha256"]:
        sys.exit("Tệp ca đã đổi so với giao thức")
    dev = [r for r in (json.loads(x) for x in open(DEV_ROWS, encoding="utf-8")) if r.get("kind") == "crop"]
    dev_scores = {T: fa(dev, T) for T in proto["thresholds"]}
    chosen = next((T for T in proto["thresholds"] if dev_scores[T][1] and dev_scores[T][0] / dev_scores[T][1] <= 0.05), None)
    cases = json.loads(raw)["cases"]
    done = {}
    if os.path.exists(ROWS):
        for line in open(ROWS, encoding="utf-8"):
            r = json.loads(line)
            if r.get("years"):
                done[r["id"]] = r
    todo = [c for c in cases if c["id"] not in done]
    print(f"dev: {dev_scores} → chọn P{chosen}; test {len(cases)} ca, đã có {len(done)}, chạy {len(todo)}", flush=True)
    with ThreadPoolExecutor(6) as ex:
        for i, r in enumerate(ex.map(run_case, todo), 1):
            if r.get("years"):
                done[r["id"]] = r
            if i % 10 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    test_rows = [done[c["id"]] for c in cases if c["id"] in done]
    k, n = fa(test_rows, chosen) if chosen else (None, len(test_rows))
    res = {"protocol_sha256": hashlib.sha256(open(PROTO, "rb").read()).hexdigest(), "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "dev": {str(T): {"false_alarms": a, "read": b} for T, (a, b) in dev_scores.items()}, "T": chosen,
           "test": {"n": len(cases), "read": n, "false_alarms": k, "rate": round(k / n, 3) if (chosen and n) else None,
                    "wilson95": wilson(k, n) if (chosen and n) else None},
           # rà mã PR #153: chỉ ĐẠT khi đọc được MỌI ca test — đọc thiếu thì tập con có thể đẹp hơn thật
           "passed": bool(chosen and n == len(cases) and k / n <= 0.05)}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
