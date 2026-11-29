"""SỐ ĐO VẬN HÀNH CHUẨN PROMETHEUS (26/11/2026) — /metrics, định dạng văn bản Prometheus 0.0.4, không thêm thư viện.

Grafana / Prometheus / Grafana Cloud kéo được trực tiếp (khoá cron hoặc admin). Đo:
  · terratwin_http_requests_total{route,method,status} — theo MẪU route (/api/assess/{module_id}), không theo URL thật
    (không phình nhãn, không lộ toạ độ người dùng).
  · terratwin_http_request_duration_seconds — histogram độ trễ theo route.
  · rào chắn AI (số bịa bị che, PII bị che, câu chèn lệnh bị bỏ), lượt 429 từ nguồn ngoài, nhớ đệm, hàng đợi, RAM tiến trình.
"""
from __future__ import annotations

import threading
import time

BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60)
_lock = threading.Lock()
_req: dict[tuple[str, str, str], int] = {}
_hist: dict[str, list] = {}            # route → [đếm theo bucket…, +Inf, tổng giây, số lần]
_START = time.time()

# CHUỖI THEO PHÚT cho bảng giám sát /admin (29/11/2026, thay Grafana — 0 đồng): 24 giờ gần nhất trong RAM. Phút đang chạy
# giữ tối đa _CAP mẫu độ trễ (lấy mẫu hồ chứa — Algorithm R) để tính p50/p95; hết phút chỉ còn 7 số → 1440 phút ~ vài trăm KB.
# Mất khi máy chủ khởi động lại (Render miễn phí ngủ sau 15 phút không ai dùng) — bảng ghi rõ "từ lần khởi động gần nhất".
_MINUTES = 24 * 60
_CAP = 400
_series: list[tuple[int, int, int, int, float, float, float]] = []   # (phút epoch, n, 4xx, 5xx, p50, p95, max) giây
_cur: dict = {"minute": None, "n": 0, "c4": 0, "c5": 0, "samples": [], "max": 0.0}
_SKIP = {"/metrics", "/api/admin/ops-metrics"}     # chính bảng giám sát không tự đếm mình


def _pct(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def _roll(minute: int) -> None:
    """Chốt phút cũ vào chuỗi (đã giữ _lock)."""
    c = _cur
    if c["minute"] is not None and c["n"]:
        v = sorted(c["samples"])
        _series.append((c["minute"], c["n"], c["c4"], c["c5"], round(_pct(v, .5), 4), round(_pct(v, .95), 4),
                        round(c["max"], 4)))
        cut = minute - _MINUTES
        while _series and _series[0][0] <= cut:
            _series.pop(0)
    c.update(minute=minute, n=0, c4=0, c5=0, samples=[], max=0.0)


def _tick(status: int, seconds: float, now: float | None = None) -> None:
    import random
    minute = int((now if now is not None else time.time()) // 60)
    if _cur["minute"] != minute:
        _roll(minute)
    c = _cur
    c["n"] += 1
    if 400 <= status < 500:
        c["c4"] += 1
    elif status >= 500:
        c["c5"] += 1
    c["max"] = max(c["max"], seconds)
    if len(c["samples"]) < _CAP:
        c["samples"].append(seconds)
    else:
        j = random.randrange(c["n"])
        if j < _CAP:
            c["samples"][j] = seconds


def _route_p95(h: list) -> float | None:
    """p95 xấp xỉ từ histogram (cận trên của bucket chứa phân vị 95) — đủ để xếp route chậm."""
    n = h[len(BUCKETS)]
    if not n:
        return None
    need = 0.95 * n
    for i, b in enumerate(BUCKETS):
        if h[i] >= need:
            return float(b)
    return float("inf")


def ops_summary(minutes: int = 180, now: float | None = None) -> dict:
    """Số liệu cho bảng giám sát: chuỗi theo phút (lấp phút không có request bằng 0) + route nhiều lượt/chậm nhất."""
    minutes = max(10, min(int(minutes), _MINUTES))
    t = now if now is not None else time.time()
    end = int(t // 60)
    with _lock:
        if _cur["minute"] is not None and _cur["minute"] != end:
            _roll(end)
        rows = {r[0]: r for r in _series}
        c = _cur
        if c["minute"] == end and c["n"]:
            v = sorted(c["samples"])
            rows[end] = (end, c["n"], c["c4"], c["c5"], round(_pct(v, .5), 4), round(_pct(v, .95), 4), round(c["max"], 4))
        req = dict(_req)
        hist = {k: list(v) for k, v in _hist.items()}
    start_min = max(end - minutes + 1, int(_START // 60))
    series = []
    for m in range(start_min, end + 1):
        r = rows.get(m)
        series.append({"t": m * 60, "n": r[1] if r else 0, "c4": r[2] if r else 0, "c5": r[3] if r else 0,
                       "p50_ms": round(r[4] * 1000) if r else None, "p95_ms": round(r[5] * 1000) if r else None})
    total = sum(x["n"] for x in series)
    c5 = sum(x["c5"] for x in series)
    lat = sorted(x["p95_ms"] for x in series if x["p95_ms"] is not None)
    by_route: dict[str, dict] = {}
    for (r, _m, st), n in req.items():
        if r in _SKIP:
            continue
        d = by_route.setdefault(r, {"route": r, "n": 0, "c5": 0})
        d["n"] += n
        if st.startswith("5"):
            d["c5"] += n
    for r, d in by_route.items():
        h = hist.get(r)
        d["mean_ms"] = round(1000 * h[-2] / h[-1]) if h and h[-1] else None
        p = _route_p95(h) if h else None
        d["p95_le_s"] = None if p is None or p == float("inf") else p
        d["p95_over_max"] = p == float("inf")
    top = sorted(by_route.values(), key=lambda d: -d["n"])[:12]
    slow = sorted((d for d in by_route.values() if d["mean_ms"] is not None and d["n"] >= 3),
                  key=lambda d: -d["mean_ms"])[:8]
    return {"since": int(_START), "uptime_s": int(t - _START), "minutes": minutes, "series": series,
            "totals": {"requests": total, "errors_5xx": c5,
                       "error_rate_pct": round(100 * c5 / total, 2) if total else None,
                       "p95_ms_median_minute": lat[len(lat) // 2] if lat else None},
            "top_routes": top, "slow_routes": slow,
            "note": "Số đo từ lần khởi động máy chủ gần nhất — Render miễn phí ngủ sau 15 phút không ai dùng nên chuỗi có "
                    "thể ngắn. Tính theo mẫu route, không lưu URL/toạ độ người dùng."}


def observe(route: str, method: str, status: int, seconds: float) -> None:
    with _lock:
        if route not in _SKIP:
            _tick(status, seconds)
        k = (route, method, str(status))
        _req[k] = _req.get(k, 0) + 1
        h = _hist.setdefault(route, [0] * (len(BUCKETS) + 1) + [0.0, 0])
        for i, b in enumerate(BUCKETS):
            if seconds <= b:
                h[i] += 1
        h[len(BUCKETS)] += 1             # +Inf
        h[-2] += seconds
        h[-1] += 1


def _esc(v: str) -> str:
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def render() -> str:
    out: list[str] = []

    def metric(name: str, typ: str, help_: str, rows: list[tuple[dict, float]]) -> None:
        out.append(f"# HELP {name} {help_}")
        out.append(f"# TYPE {name} {typ}")
        for labels, v in rows:
            lab = ",".join(f'{k}="{_esc(x)}"' for k, x in labels.items())
            out.append(f"{name}{{{lab}}} {v}" if lab else f"{name} {v}")

    with _lock:
        req = dict(_req)
        hist = {k: list(v) for k, v in _hist.items()}
    metric("terratwin_http_requests_total", "counter", "Số request theo mẫu route, phương thức, mã trạng thái.",
           [({"route": r, "method": m, "status": s}, n) for (r, m, s), n in sorted(req.items())])
    out.append("# HELP terratwin_http_request_duration_seconds Độ trễ request theo mẫu route.")
    out.append("# TYPE terratwin_http_request_duration_seconds histogram")
    for r, h in sorted(hist.items()):
        for i, b in enumerate(BUCKETS):
            out.append(f'terratwin_http_request_duration_seconds_bucket{{route="{_esc(r)}",le="{b}"}} {h[i]}')
        out.append(f'terratwin_http_request_duration_seconds_bucket{{route="{_esc(r)}",le="+Inf"}} {h[len(BUCKETS)]}')
        out.append(f'terratwin_http_request_duration_seconds_sum{{route="{_esc(r)}"}} {round(h[-2], 4)}')
        out.append(f'terratwin_http_request_duration_seconds_count{{route="{_esc(r)}"}} {h[-1]}')
    try:
        from app.services import ai_guard, guard
        g, ig = guard.stats(), ai_guard.stats()
        metric("terratwin_llm_numbers_redacted_total", "counter", "Số con số LLM bịa bị rào chắn đầu ra che.",
               [({}, g.get("numbers_removed", 0))])
        metric("terratwin_input_guard_total", "counter", "Rào chắn đầu vào: PII bị che, câu chèn lệnh bị bỏ.",
               [({"kind": "pii_masked"}, ig.get("pii_masked", 0)), ({"kind": "injection_removed"}, ig.get("injection_removed", 0))])
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.services import realdata
        q = realdata.quota_status()
        rows = [({"host": h}, n) for h, n in (q.get("count_429_24h") or {}).items()]
        if rows:
            metric("terratwin_upstream_429_24h", "gauge", "Lượt nguồn ngoài trả 429 trong 24 giờ.", rows)
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.services import jobs
        st = jobs.stats()
        metric("terratwin_jobs_tracked", "gauge", "Việc ngắn đang theo dõi trong bể luồng.", [({}, st.get("jobs_tracked", 0))])
    except Exception:  # noqa: BLE001
        pass
    try:
        with open("/proc/self/status") as f:
            rss = next((int(l.split()[1]) * 1024 for l in f if l.startswith("VmRSS:")), None)
        if rss:
            metric("terratwin_process_resident_memory_bytes", "gauge", "RAM tiến trình.", [({}, rss)])
    except OSError:
        pass
    metric("terratwin_process_uptime_seconds", "gauge", "Thời gian tiến trình đã chạy.", [({}, round(time.time() - _START))])
    return "\n".join(out) + "\n"
