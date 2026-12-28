"""CỔNG ĐỘ NHẠY trên RUỘNG bị san lấp / xây mới (v1.60.0) — đúng giao thức backend/data/eval/land_change_built_protocol.json.

    cd backend && python ../ops/land_change_built_gate.py     # ghi data/eval/land_change_built_rows.jsonl + land_change_built_result.json

Mỗi ca: land_change.yearly ở các năm Y−1, Y, Y+1 (nhãn Impact Observatory). BẮT ở ngưỡng T khi có năm pct ≥ T. Báo ở P90 và P97;
ĐẠT khi độ nhạy ở P97 ≥ 60 %. Đối chiếu nhãn với ESA WorldCover 2020 / 2021 (chỉ đếm, không loại ca).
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

from land_change_nonforest_cases import items, share  # noqa: E402
from land_change_nonforest_gate import wilson  # noqa: E402
from app.services import land_change as lc, mpc  # noqa: E402

EVAL = os.path.join(HERE, "..", "backend", "data", "eval")
PROTO = os.path.join(EVAL, "land_change_built_protocol.json")
CASES = os.path.join(EVAL, "land_change_built_cases.json")
ROWS = os.path.join(EVAL, "land_change_built_rows.jsonl")
OUT = os.path.join(EVAL, "land_change_built_result.json")
_lock = threading.Lock()


def worldcover_agrees(c: dict) -> bool | None:
    box = mpc.bbox_around(c["lat"], c["lon"], 35.0)
    its = items(box)
    ok = True
    for yr in (2020, 2021):
        it = next((i for i in its if str(yr) in i), None)
        if not it:
            return None
        if yr >= c["Y"]:
            s = share(it, box, 50)
            ok &= s is not None and s >= 0.5
        elif yr <= c["Y"] - 2:
            s = share(it, box, 40)
            ok &= s is not None and s >= 0.5
    return bool(ok)


def run_case(c: dict) -> dict:
    Y = c["Y"]
    try:
        y = lc.yearly(c["lat"], c["lon"], years=(Y - 1, Y, Y + 1))
        err = None
    except Exception as e:  # noqa: BLE001
        y, err = None, str(e)[:200]
    try:
        wc = worldcover_agrees(c)
    except Exception:  # noqa: BLE001
        wc = None
    row = {"id": c["id"], "Y": Y, "years": (y or {}).get("years", []), "worldcover_agrees": wc, "error": err}
    with _lock:
        with open(ROWS, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def hit(r: dict, T: float) -> bool:
    return any(y["pct"] >= T for y in r.get("years") or [] if r["Y"] - 1 <= y["year"] <= r["Y"] + 1)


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
            if r.get("years"):
                done[r["id"]] = r
            if i % 10 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    n = len(cases)
    rows = [done.get(c["id"]) or {"id": c["id"], "Y": c["Y"], "years": []} for c in cases]     # không đọc được = BỎ SÓT
    by = {}
    for T in proto["thresholds_reported"]:
        k = sum(hit(r, T) for r in rows)
        by[str(T)] = {"hits": k, "n": n, "recall": round(k / n, 3), "wilson95": wilson(k, n)}
    by_year = {}
    for Y in sorted({c["Y"] for c in cases}):
        rs = [r for r in rows if r["Y"] == Y]
        by_year[str(Y)] = {"n": len(rs), "hits_p97": sum(hit(r, 97) for r in rs), "hits_p90": sum(hit(r, 90) for r in rs)}
    wc = [r.get("worldcover_agrees") for r in rows if r.get("worldcover_agrees") is not None]
    res = {"protocol_sha256": hashlib.sha256(open(PROTO, "rb").read()).hexdigest(),
           "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "n": n, "read": len(done), "by_threshold": by, "by_year": by_year,
           "worldcover_check": {"agree": sum(wc), "checked": len(wc)},
           "passed": by["97"]["recall"] >= 0.6}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
