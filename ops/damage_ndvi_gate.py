"""CỔNG "cây trồng sụt sau lũ" của hồ sơ thiệt hại (v1.58.0) — đúng giao thức backend/data/eval/damage_ndvi_protocol.json.

    cd backend && python ../ops/damage_ndvi_gate.py      # ghi data/eval/damage_ndvi_rows.jsonl + damage_ndvi_result.json

Gọi CHÍNH hàm production damage_report._ndvi trên 160 điểm UNOSAT đã chốt (water_unosat_result.json). Lưu từng dòng (chạy lại
thì bỏ qua điểm đã có kết quả đọc được hoặc đã xác định là mây che), rồi tính tỉ lệ đọc được, AUC + khoảng tin cậy bootstrap.
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))

from app.services import damage_report as dr  # noqa: E402

EVAL = os.path.join(HERE, "..", "backend", "data", "eval")
SRC = os.path.join(EVAL, "water_unosat_result.json")
PROTO_U = os.path.join(EVAL, "water_unosat_protocol.json")
ROWS = os.path.join(EVAL, "damage_ndvi_rows.jsonl")
OUT = os.path.join(EVAL, "damage_ndvi_result.json")
TODAY = date(2026, 12, 28)
_lock = threading.Lock()


def event_dates() -> dict[str, date]:
    p = json.load(open(PROTO_U, encoding="utf-8"))
    out = {}
    for e in p["events"]:
        m = re.search(r"_(\d{8})_", e["flood"])
        out[e["id"]] = datetime.strptime(m.group(1), "%Y%m%d").date()
    return out


def run(pt: dict, D: date) -> dict:
    try:
        r = dr._ndvi(pt["lat"], pt["lon"], D - timedelta(days=5), D, TODAY)
        err = "image read failed" if r.get("reason") == "error" else None      # rà mã PR #151: lỗi mạng ≠ mây che
    except Exception as e:  # noqa: BLE001
        r, err = {"available": False}, str(e)[:200]
    row = {"id": f"{pt['event']}-{pt['kind']}-{pt['lat']},{pt['lon']}", "event": pt["event"], "kind": pt["kind"],
           "available": bool(r.get("available")), "reason": r.get("reason"), "before": r.get("before"), "after": r.get("after"),
           "drop_pct": r.get("drop_pct"), "error": err}
    with _lock:
        with open(ROWS, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def auc(pos: list[float], neg: list[float]) -> float | None:
    if not pos or not neg:
        return None
    s = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return s / (len(pos) * len(neg))


def main() -> None:
    pts = json.load(open(SRC, encoding="utf-8"))["points"]
    D = event_dates()
    done = {}
    if os.path.exists(ROWS):
        for line in open(ROWS, encoding="utf-8"):
            r = json.loads(line)
            # lỗi mạng → chạy lại; "mây che" chỉ là kết quả khi dòng có reason == "cloud" (dòng cũ trước khi tách lý do → chạy lại)
            if r.get("error") is None and (r.get("available") or r.get("reason") == "cloud"):
                done[r["id"]] = r
    todo = [p for p in pts if f"{p['event']}-{p['kind']}-{p['lat']},{p['lon']}" not in done]
    print(f"{len(pts)} điểm, đã có {len(done)}, chạy {len(todo)}", flush=True)
    with ThreadPoolExecutor(4) as ex:
        for i, r in enumerate(ex.map(lambda p: run(p, D[p["event"]]), todo), 1):
            if r.get("error") is None:
                done[r["id"]] = r
            if i % 20 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
    rows = list(done.values())
    errors = sum(1 for p in pts if f"{p['event']}-{p['kind']}-{p['lat']},{p['lon']}" not in done)
    kinds = {k: [r for r in rows if r["kind"] == k] for k in ("pos", "neg")}
    avail = {k: {"n": len(v), "read": sum(r["available"] for r in v)} for k, v in kinds.items()}
    veg = {k: [r["drop_pct"] for r in v if r["available"] and r["before"] is not None and r["before"] >= 0.3 and r["drop_pct"] is not None]
           for k, v in kinds.items()}
    a = auc(veg["pos"], veg["neg"])
    rnd = random.Random(20261228)
    boots = []
    if veg["pos"] and veg["neg"]:
        for _ in range(2000):
            bp = [rnd.choice(veg["pos"]) for _ in veg["pos"]]
            bn = [rnd.choice(veg["neg"]) for _ in veg["neg"]]
            boots.append(auc(bp, bn))
        boots.sort()
    ci = [round(boots[49], 3), round(boots[1949], 3)] if boots else None
    d20 = {k: (round(sum(x >= 20 for x in v) / len(v), 3) if v else None) for k, v in veg.items()}
    passed = bool(len(veg["pos"]) >= 15 and a is not None and a >= 0.65 and ci and ci[0] > 0.5)
    res = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "network_errors_left": errors, "available": avail,
           "n_veg": {k: len(v) for k, v in veg.items()}, "auc": round(a, 3) if a is not None else None, "auc_ci95": ci,
           "drop20_rate": d20, "median_drop": {k: (sorted(v)[len(v) // 2] if v else None) for k, v in veg.items()}, "passed": passed}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
