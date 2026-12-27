"""CỔNG "Canh đất từ xa" (v1.56.0) — chấm services/land_change.yearly trên bộ ca Hansen đã chốt, đúng giao thức đăng ký trước.

    cd backend && python ../ops/land_change_gate.py        # ghi data/eval/land_change_rows.jsonl + land_change_result.json

Đọc giao thức backend/data/eval/land_change_protocol.json, kiểm mã băm tệp ca khớp, chạy yearly() cho từng ca (6 luồng — chờ
mạng là chính), lưu từng dòng (chạy lại thì bỏ qua ca đã có), rồi chọn ngưỡng trên dev và chấm trên test.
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
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from app.services import land_change as lc  # noqa: E402

EVAL = os.path.join(HERE, "..", "backend", "data", "eval")
PROTO = os.path.join(EVAL, "land_change_protocol.json")
CASES = os.path.join(EVAL, "land_change_cases.json")
ROWS = os.path.join(EVAL, "land_change_rows.jsonl")
OUT = os.path.join(EVAL, "land_change_result.json")
_lock = threading.Lock()


def run_case(c: dict) -> dict:
    try:
        y = lc.yearly(c["lat"], c["lon"])
    except Exception as e:  # noqa: BLE001
        y, err = None, str(e)[:200]
    else:
        err = None
    row = {"id": c["id"], "years": [{"year": r["year"], "pct": r["pct"], "change": r["change"]} for r in (y or {}).get("years", [])],
           "error": err}
    with _lock:
        with open(ROWS, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def score(cases: list[dict], rows: dict, T: float) -> dict:
    pos = [c for c in cases if c["kind"] == "pos"]
    neg = [c for c in cases if c["kind"] == "neg"]
    hit = 0
    by_year: dict[int, list[int]] = {}
    for c in pos:
        ys = rows.get(c["id"], {}).get("years", [])
        ok = any(r["pct"] >= T for r in ys if r["year"] in (c["loss_year"], c["loss_year"] + 1))
        hit += ok
        by_year.setdefault(c["loss_year"], [0, 0])
        by_year[c["loss_year"]][0] += ok
        by_year[c["loss_year"]][1] += 1
    fa = tot = unread = 0
    for c in neg:
        ys = rows.get(c["id"], {}).get("years", [])
        if not ys:
            unread += 1
            continue
        tot += len(ys)
        fa += sum(r["pct"] >= T for r in ys)
    return {"T": T, "n_pos": len(pos), "recall": round(hit / len(pos), 3) if pos else None, "hits": hit,
            "n_neg": len(neg), "neg_unread": unread, "neg_years": tot, "false_alarms": fa,
            "false_alarm_per_year": round(fa / tot, 3) if tot else None,
            "recall_by_loss_year": {str(k): f"{v[0]}/{v[1]}" for k, v in sorted(by_year.items())}}


def main() -> None:
    proto = json.load(open(PROTO, encoding="utf-8"))
    raw = open(CASES, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != proto["cases_sha256"]:
        sys.exit(f"Tệp ca đã đổi so với giao thức: {sha}")
    cases = json.loads(raw)["cases"]
    done = {}
    if os.path.exists(ROWS):
        for line in open(ROWS, encoding="utf-8"):
            r = json.loads(line)
            if r.get("years"):                    # rỗng (yearly() nuốt lỗi đọc ảnh rồi trả None) → chạy lại (rà mã PR #150)
                done[r["id"]] = r
    todo = [c for c in cases if c["id"] not in done]
    print(f"{len(cases)} ca, đã có {len(done)}, chạy {len(todo)}", flush=True)
    with ThreadPoolExecutor(6) as ex:
        for i, r in enumerate(ex.map(run_case, todo), 1):
            done[r["id"]] = r
            if i % 10 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    dev = [c for c in cases if c["split"] == "dev"]
    test = [c for c in cases if c["split"] == "test"]
    dev_scores = [score(dev, done, T) for T in proto["thresholds"]]
    chosen = next((s["T"] for s in dev_scores if s["false_alarm_per_year"] is not None and s["false_alarm_per_year"] <= 0.05), None)
    test_scores = [score(test, done, T) for T in proto["thresholds"]]
    t_at = next((s for s in test_scores if s["T"] == chosen), None)
    passed = bool(t_at and t_at["recall"] is not None and t_at["false_alarm_per_year"] is not None
                  and t_at["recall"] >= 0.60 and t_at["false_alarm_per_year"] <= 0.05)
    res = {"protocol_sha256": hashlib.sha256(open(PROTO, "rb").read()).hexdigest(), "cases_sha256": sha,
           "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "unread_cases": sum(1 for c in cases if not done.get(c["id"], {}).get("years")),
           "dev": dev_scores, "chosen_T": chosen, "test": test_scores, "test_at_chosen": t_at, "passed": passed}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps({"chosen_T": chosen, "test_at_chosen": t_at, "passed": passed}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
