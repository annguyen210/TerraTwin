"""ĐIỀU PHỐI KIỂM TẢI (29/11/2026) — giao thức backend/data/eval/load_test_protocol.json, kết quả backend/data/eval/load_test_result.json.

    backend/.venv/Scripts/python.exe ops/load_test.py run --locust-python D:/tt-scratch/locust-venv/Scripts/python.exe

Mỗi cấu hình CPU: chép CSDL cục bộ sang thư mục tạm, dựng API (tiến trình con `serve`, tự giới hạn CPU bằng Windows Job
Object như Render miễn phí 0,1 lõi), nhớ đệm câu tìm địa danh, rồi chạy Locust không giao diện ở từng mức người dùng.
Gãy = p95 gộp > 2000 ms hoặc lỗi > 1% (ghi trước trong giao thức). Không bao giờ trỏ vào production.
"""
from __future__ import annotations

import csv
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PROTO = BACKEND / "data" / "eval" / "load_test_protocol.json"
OUT = BACKEND / "data" / "eval" / "load_test_result.json"
PLACES = ["Hải Dương", "Quảng Điền", "Cần Thơ", "Bến Tre", "Tuệ Tĩnh", "Đà Nẵng"]


def _cap_self(cores: float, port: int) -> None:
    """Gán CHÍNH tiến trình vào Job Object rồi mới đặt trần CPU (đặt trước khi gán thì không ăn) — chờ API lên đã."""
    import ctypes.wintypes as wt
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wt.HANDLE
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
    k32.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]

    class CpuRate(ctypes.Structure):
        _fields_ = [("ControlFlags", wt.DWORD), ("CpuRate", wt.DWORD)]

    while True:
        try:
            if urllib.request.urlopen(f"http://127.0.0.1:{port}/api/live", timeout=5).status == 200:
                break
        except Exception:  # noqa: BLE001
            time.sleep(1)
    job = k32.CreateJobObjectW(None, None)
    assert k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()), ctypes.get_last_error()
    rate = CpuRate(0x1 | 0x4, max(1, int(round(cores / os.cpu_count() * 10000))))   # ENABLE | HARD_CAP
    assert k32.SetInformationJobObject(job, 15, ctypes.byref(rate), ctypes.sizeof(rate)), ctypes.get_last_error()
    print(f"CAPPED {cores} CPU", flush=True)


def serve(cores: float, port: int) -> None:
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    if cores > 0:
        if os.name != "nt":
            raise SystemExit("Giới hạn CPU bằng Job Object chỉ có trên Windows — trên Linux dùng cgroup/docker --cpus.")
        threading.Thread(target=_cap_self, args=(cores, port), daemon=True).start()
    import uvicorn
    # TT_KEEPALIVE: thời gian giữ kết nối nhàn rỗi của uvicorn (mặc định uvicorn 5 s) — chẩn đoán lỗi "đóng kết nối không trả lời".
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning",
                timeout_keep_alive=int(os.environ.get("TT_KEEPALIVE", "5")))


def _get(url: str, timeout: float = 30) -> dict:
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "tt-load"}),
                                             timeout=timeout).read())


def _kill_tree(p: subprocess.Popen) -> None:
    if os.name == "nt":       # python.exe của venv là trình khởi chạy — phải giết cả cây, không thì cổng còn bị giữ
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        p.kill()


def _aggregated(prefix: Path) -> dict:
    rows = list(csv.DictReader(open(f"{prefix}_stats.csv", encoding="utf-8")))
    def one(r: dict) -> dict:
        n = int(r["Request Count"])
        f = int(r["Failure Count"])
        return {"requests": n, "failures": f, "fail_pct": round(100 * f / n, 2) if n else None,
                "p50_ms": float(r["50%"]) if r["50%"] != "N/A" else None,
                "p95_ms": float(r["95%"]) if r["95%"] != "N/A" else None,
                "max_ms": round(float(r["Max Response Time"])), "rps": round(float(r["Requests/s"]), 2)}
    agg = next(r for r in rows if r["Name"] == "Aggregated")
    return {**one(agg), "by_endpoint": {r["Name"]: one(r) for r in rows if r["Name"] != "Aggregated"}}


def run(locust_py: str, steps: list[int], duration: int, configs: list[float], tmp: Path, keepalive: int = 5) -> dict:
    proto = json.loads(PROTO.read_text(encoding="utf-8"))
    tmp.mkdir(parents=True, exist_ok=True)
    out = {"protocol": str(PROTO.relative_to(ROOT)).replace("\\", "/"), "ran_at": time.strftime("%Y-%m-%d %H:%M"),
           "machine": {"os": platform.platform(), "cpu_count": os.cpu_count(), "processor": platform.processor()},
           "break_criterion": proto["break_criterion"], "configs": []}
    for i, cores in enumerate(configs):
        port = 8020 + i
        db = tmp / f"load_{i}.db"
        shutil.copyfile(BACKEND / "terratwin.db", db)
        env = dict(os.environ, TERRATWIN_DATABASE_URL=f"sqlite:///{db.as_posix()}", TERRATWIN_ENV="dev",
                   TERRATWIN_RADAR_INTERVAL_H="0", TERRATWIN_RADAR_RETRY_INTERVAL_MIN="0", TERRATWIN_STARTUP_WARMUP="0",
                   TERRATWIN_RATE_LIMIT="0", PYTHONUTF8="1", TT_KEEPALIVE=str(keepalive))
        srv = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "serve", str(cores), str(port)], env=env,
                               stdout=open(tmp / f"serve_{i}.log", "w"), stderr=subprocess.STDOUT)
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(120):
                try:
                    _get(base + "/api/live", 5)
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(1)
            time.sleep(8 if cores > 0 else 1)          # chờ trần CPU ăn
            places = []
            for q in PLACES:                            # nhớ đệm trước; câu nào lần hai KHÔNG cached thì bỏ
                try:
                    _get(f"{base}/api/place?q={urllib.parse.quote(q)}", 60)
                    if _get(f"{base}/api/place?q={urllib.parse.quote(q)}", 60).get("cached"):
                        places.append(q)
                except Exception:  # noqa: BLE001
                    pass
            for path in ("/api/modules", "/api/scorecard", "/api/models", "/api/tech-map", "/api/backtest", "/api/health"):
                try:
                    _get(base + path, 120)              # lượt đầu dựng bộ nhớ đệm trong tiến trình — không tính
                except Exception:  # noqa: BLE001
                    pass
            cfg = {"cpu": cores if cores > 0 else "không giới hạn", "keepalive_s": keepalive, "place_queries_cached": places,
                   "steps": []}
            print(f"== CPU {cfg['cpu']} · địa danh nhớ đệm {places}", flush=True)
            for n in steps:
                prefix = tmp / f"cpu{i}_u{n}"
                subprocess.run([locust_py, "-m", "locust", "-f", str(ROOT / "ops" / "locustfile.py"), "--headless",
                                "-u", str(n), "-r", str(n), "-t", f"{duration}s", "--host", base, "--csv", str(prefix),
                                "--only-summary", "--stop-timeout", "10"],
                               env=dict(os.environ, TT_PLACE_QUERIES="|".join(places), PYTHONUTF8="1"),
                               capture_output=True, timeout=duration + 120)
                a = _aggregated(prefix)
                a["users"] = n
                a["broken"] = bool((a["p95_ms"] or 0) > 2000 or (a["fail_pct"] or 0) > 1)
                cfg["steps"].append(a)
                print(f"   {n:>4} người: {a['requests']} lượt · {a['rps']} lượt/s · p50 {a['p50_ms']} ms · p95 {a['p95_ms']} ms"
                      f" · lỗi {a['fail_pct']}%{'  ← GÃY' if a['broken'] else ''}", flush=True)
            ok = [s["users"] for s in cfg["steps"] if not s["broken"]]
            first_break = next((s["users"] for s in cfg["steps"] if s["broken"]), None)
            cfg["max_users_ok"] = max((u for u in ok if first_break is None or u < first_break), default=None)
            cfg["first_broken_at"] = first_break
            out["configs"].append(cfg)
        finally:
            _kill_tree(srv)
            time.sleep(2)
    out["scope_excluded"] = proto["scope_excluded"]
    out["limits"] = ("Đo trên máy phát triển, không phải Render: CPU khác dòng, CSDL SQLite cục bộ thay Neon Postgres qua mạng "
                     "(production chậm hơn mỗi lượt có truy vấn CSDL), Locust chạy cùng máy. Bộ giới hạn theo IP tắt.")
    return out


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "serve":
        serve(float(sys.argv[2]), int(sys.argv[3]))
    elif len(sys.argv) >= 2 and sys.argv[1] == "run":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("cmd")
        ap.add_argument("--locust-python", default=sys.executable)
        ap.add_argument("--steps", default="5,10,25,50,100")
        ap.add_argument("--duration", type=int, default=60)
        ap.add_argument("--cpu", default="0.1,0")
        ap.add_argument("--tmp", default="D:/tt-scratch/load/locust")
        ap.add_argument("--out", default=str(OUT))
        ap.add_argument("--keepalive", type=int, default=5)
        a = ap.parse_args()
        res = run(a.locust_python, [int(x) for x in a.steps.split(",")], a.duration,
                  [float(x) for x in a.cpu.split(",")], Path(a.tmp), a.keepalive)
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print("ĐÃ GHI", a.out)
    else:
        print(__doc__)
