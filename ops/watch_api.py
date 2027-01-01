"""CANH MÁY CHỦ DỮ LIỆU (v1.69.0) — chạy NGAY SAU lượt quét radar 6 giờ/lần (radar.yml), lúc api đã thức sẵn: không thêm lượt
đánh thức nào, không tốn thêm giờ miễn phí của Render (hết 750 giờ/tháng chính là lý do bị đình chỉ 27/12/2026).

Hai chuyện từng xảy ra mà KHÔNG AI BIẾT:
  · 27/12/2026 – 1/1/2027: Render đình chỉ api (503, tiêu đề x-render-routing: suspend) — 5 ngày mọi phép đo chết.
  · 1/1/2027: api sống lại nhưng KẸT bản 1.46.0 (Deploy Hook trả 409 lúc bị đình chỉ) trong khi web đã là 1.68.0.
Script này phân loại trạng thái, gọi lại workflow triển khai khi kẹt bản, và MỞ / CẬP NHẬT / ĐÓNG một issue GitHub có nhãn
`api-watch` — GitHub gửi email cho chủ repo, nên báo được ngay cả khi chưa cài khoá Telegram / Zalo.

Chạy: python3 ops/watch_api.py   (cần GH_TOKEN có quyền issues + actions; API mặc định https://terratwin-api.onrender.com)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("API", "https://terratwin-api.onrender.com").rstrip("/")
LABEL = "api-watch"
STALE_AFTER_H = 3.0          # bản mới trên main đã qua ≥ 3 giờ (đủ cho CI + E2E + Render tự triển khai) mà backend chưa lên

TITLES = {
    "suspended": "Máy chủ dữ liệu BỊ ĐÌNH CHỈ (Render) — mọi phép đo đang chết",
    "down": "Máy chủ dữ liệu KHÔNG TRẢ LỜI",
    "stale": "Máy chủ dữ liệu KẸT BẢN CŨ — web đã mới hơn",
}
ADVICE = {
    "suspended": "Render hết giờ miễn phí (750 giờ/tháng chung cho mọi service free) hoặc tài khoản bị khoá. Vào dashboard Render: "
                 "tạm dừng service không dùng (terratwin-web), chuyển service dự án khác, hoặc trả phí cho terratwin-api.",
    "down": "Máy chủ không trả lời sau khi lượt quét radar vừa đánh thức. Xem nhật ký Render (Logs) và /api/health.",
    "stale": "Đã tự chạy lại workflow \"Bảo đảm backend lên đúng bản (Render)\". Nếu lần sau vẫn kẹt: xem lượt chạy đó "
             "(Deploy Hook trả lỗi gì) và tab Events của service trên Render.",
}


def classify(status: int | None, routing: str | None, deployed: str | None, latest: str | None,
             backend_differs: bool, latest_age_h: float | None) -> str:
    """Thuần — bài kiểm backend/tests/test_ops_watch_api.py.
    status/routing: mã HTTP + tiêu đề x-render-routing của GET /api/version (None = không kết nối được).
    deployed: commit backend đang chạy; latest: commit mới nhất của main có đổi backend/ hoặc render.yaml;
    backend_differs: hai commit đó khác nhau ở backend/ + render.yaml; latest_age_h: commit `latest` đã bao nhiêu giờ."""
    if status == 503 and (routing or "").lower().startswith("suspend"):
        return "suspended"
    if status is None or status >= 500:
        return "down"
    if status != 200:
        return "down"
    if deployed and latest and deployed != latest and backend_differs and (latest_age_h or 0) >= STALE_AFTER_H:
        return "stale"
    return "ok"


def _probe() -> tuple[int | None, str | None, str | None, str | None]:
    """(mã HTTP, x-render-routing, commit đang chạy, phiên bản). Thử lại 3 lần cách 20 giây — lượt quét vừa xong nên thường thức."""
    last: tuple[int | None, str | None, str | None, str | None] = (None, None, None, None)
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{API}/api/version"), timeout=60) as r:
                body = json.loads(r.read().decode("utf-8") or "{}")
                return r.status, r.headers.get("x-render-routing"), body.get("commit"), body.get("version")
        except urllib.error.HTTPError as e:
            last = (e.code, e.headers.get("x-render-routing"), None, None)
            if e.code == 503 and (e.headers.get("x-render-routing") or "").lower().startswith("suspend"):
                return last                       # bị đình chỉ: chờ cũng không lên
        except Exception:  # noqa: BLE001 — mạng / hết giờ chờ = không trả lời
            last = (None, None, None, None)
        if i < 2:
            time.sleep(20)
    return last


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False).stdout.strip()


def main() -> int:
    status, routing, deployed, version = _probe()
    _git("fetch", "-q", "origin", "main")
    latest = _git("log", "-1", "--format=%H", "origin/main", "--", "backend", "render.yaml") or None
    age = None
    if latest:
        ts = _git("log", "-1", "--format=%ct", latest)
        age = (time.time() - int(ts)) / 3600 if ts.isdigit() else None
    differs = bool(deployed and latest and deployed != latest and (
        _git("cat-file", "-t", deployed) != "commit"
        or subprocess.run(["git", "diff", "--quiet", deployed, latest, "--", "backend", "render.yaml"]).returncode != 0))
    state = classify(status, routing, deployed, latest, differs, age)
    print(f"trạng thái: {state} · HTTP {status} · routing {routing} · đang chạy {deployed or '?'} ({version or '?'}) · "
          f"main (backend) {latest or '?'} · {age and round(age, 1)} giờ")

    if state == "stale":
        _gh("workflow", "run", "deploy-api.yml", "--ref", "main")      # tự chữa: gọi lại Deploy Hook qua workflow sẵn có
    _gh("label", "create", LABEL, "--color", "d73a4a", "--description", "Canh máy chủ dữ liệu (ops/watch_api.py)")
    opened = json.loads(_gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number,title") or "[]")
    run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    if state == "ok":
        for i in opened:
            _gh("issue", "comment", str(i["number"]), "--body", f"Đã bình thường lại: HTTP {status}, đang chạy {version} ({(deployed or '?')[:7]}). {run}")
            _gh("issue", "close", str(i["number"]))
        return 0
    body = "\n".join([f"**{TITLES[state]}**", "", f"- HTTP {status} · x-render-routing: {routing}",
                      f"- Backend đang chạy: {version or '?'} ({(deployed or '?')[:7]}) · main có đổi backend: {(latest or '?')[:7]}",
                      f"- Lượt canh: {run}", "", ADVICE[state]])
    same = [i for i in opened if i["title"] == TITLES[state]]
    if same:
        _gh("issue", "comment", str(same[0]["number"]), "--body", body)
    else:
        _gh("issue", "create", "--title", TITLES[state], "--label", LABEL, "--body", body)
    print(f"::error::{TITLES[state]}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
