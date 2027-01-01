"""CANH MÁY CHỦ DỮ LIỆU (v1.69.0) — job riêng trong radar.yml, chạy NGAY SAU lượt quét radar 6 giờ/lần, lúc api đã thức sẵn: không
thêm lượt đánh thức nào, không tốn thêm giờ miễn phí của Render (hết 750 giờ/tháng chính là lý do bị đình chỉ 27/12/2026).

Hai chuyện từng xảy ra mà KHÔNG AI BIẾT:
  · 27/12/2026 – 1/1/2027: Render đình chỉ api (503, tiêu đề x-render-routing: suspend) — 5 ngày mọi phép đo chết.
  · 1/1/2027: api sống lại nhưng KẸT bản 1.46.0 (Deploy Hook trả 409 lúc bị đình chỉ) trong khi web đã là 1.68.0.
Script phân loại trạng thái, gọi lại workflow triển khai khi kẹt bản, và giữ MỘT issue GitHub nhãn `api-watch` cho mỗi sự cố (mở,
cập nhật tiêu đề + bình luận khi trạng thái đổi, đóng khi ĐÃ XÁC MINH bình thường) — giao cho chủ repo và nhắc tên để GitHub gửi email,
nên báo được cả khi chưa có khoá Telegram / Zalo. Lệnh GitHub hỏng thì in lỗi và thoát mã khác 0 (không im lặng).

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
from datetime import datetime

API = os.environ.get("API", "https://terratwin-api.onrender.com").rstrip("/")
REPO = os.environ.get("GITHUB_REPOSITORY", "annguyen210/TerraTwin")
OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER") or REPO.split("/")[0]
LABEL = "api-watch"
# Bản mới đủ điều kiện triển khai (CI + E2E trên main đều đạt) đã ≥ 1,5 giờ mà backend chưa lên → kẹt. deploy-api.yml tự chờ
# Render ≤ 6 phút rồi gọi Deploy Hook ≤ 10 phút — 1,5 giờ là dư (rà mã PR #170: đo từ lúc ĐỦ ĐIỀU KIỆN, không từ giờ commit).
STALE_AFTER_H = 1.5

TITLES = {
    "suspended": "Máy chủ dữ liệu BỊ ĐÌNH CHỈ (Render) — mọi phép đo đang chết",
    "down": "Máy chủ dữ liệu KHÔNG TRẢ LỜI",
    "stale": "Máy chủ dữ liệu KẸT BẢN CŨ — web đã mới hơn",
}
ADVICE = {
    "suspended": "Render hết giờ miễn phí (750 giờ/tháng chung cho mọi service free) hoặc tài khoản bị khoá. Vào dashboard Render: "
                 "tạm dừng service không dùng (terratwin-web), chuyển service dự án khác, hoặc trả phí cho terratwin-api.",
    "down": "Máy chủ không trả lời sau khi lượt quét radar vừa đánh thức. Xem nhật ký Render (Logs) và /api/health.",
    "stale": "Xem lượt \"Bảo đảm backend lên đúng bản (Render)\" (Deploy Hook trả lỗi gì) và tab Events của service trên Render.",
}


def classify(status: int | None, routing: str | None, deployed: str | None, head: str | None,
             backend_differs: bool | None, eligible_age_h: float | None) -> str:
    """Thuần — bài kiểm backend/tests/test_ops_watch_api.py. Trả một trong:
      suspended / down / stale  → sự cố (mở / cập nhật issue)
      ok       → ĐÃ XÁC MINH đúng bản (đóng issue nếu có)
      pending  → khác bản nhưng bản mới chưa đủ điều kiện / chưa hết thời gian chờ — không mở, KHÔNG đóng
      unknown  → trả lời được nhưng không xác minh được bản — không mở, KHÔNG đóng (rà mã PR #170)
    status/routing: mã HTTP + tiêu đề x-render-routing của GET /api/version (None = không kết nối được).
    deployed: commit backend đang chạy; head: đầu nhánh main; backend_differs: hai commit khác nhau ở backend/ + render.yaml
    (None = không so được); eligible_age_h: bản `head` đã ĐỦ ĐIỀU KIỆN triển khai (CI + E2E đạt) bao nhiêu giờ (None = chưa đủ)."""
    if status == 503 and (routing or "").lower().startswith("suspend"):
        return "suspended"
    if status == 404:
        return "stale"            # bản rất cũ chưa có /api/version — vẫn sống, giao cho workflow triển khai (rà mã PR #170)
    if status is None or status >= 500 or status != 200:
        return "down"
    if not deployed or not head or backend_differs is None:
        return "unknown"
    if deployed == head or backend_differs is False:
        return "ok"
    if eligible_age_h is None or eligible_age_h < STALE_AFTER_H:
        return "pending"
    return "stale"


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
            if e.code in (404, 503) and (e.code == 404 or (e.headers.get("x-render-routing") or "").lower().startswith("suspend")):
                return last                       # bị đình chỉ / bản quá cũ: chờ cũng không đổi
        except Exception:  # noqa: BLE001 — mạng / hết giờ chờ = không trả lời
            last = (None, None, None, None)
        if i < 2:
            time.sleep(20)
    return last


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


FAILED: list[str] = []


def _gh(*args: str, ok_codes: tuple[int, ...] = (0,)) -> str | None:
    """Gọi gh; hỏng thì GHI LẠI lỗi (không nuốt) — cuối lượt thoát mã khác 0 (rà mã PR #170)."""
    r = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if r.returncode not in ok_codes:
        FAILED.append(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:200]}")
        print(f"::warning::gh {' '.join(args[:3])} hỏng: {r.stderr.strip()[:200]}")
        return None
    return r.stdout.strip()


def _eligible_age_h(sha: str) -> float | None:
    """Bao nhiêu giờ kể từ khi commit `sha` trên main có CI + E2E (push) cùng ĐẠT — lúc đó mới đủ điều kiện triển khai."""
    done = []
    for wf in ("ci.yml", "e2e-local.yml"):
        out = _gh("api", f"repos/{REPO}/actions/workflows/{wf}/runs?head_sha={sha}&event=push&per_page=1",
                  "--jq", '.workflow_runs[0] | "\\(.status) \\(.conclusion) \\(.updated_at)"')
        if not out or not out.startswith("completed success "):
            return None
        done.append(datetime.fromisoformat(out.split(" ")[2].replace("Z", "+00:00")).timestamp())
    return (time.time() - max(done)) / 3600


def main() -> int:
    status, routing, deployed, version = _probe()
    _git("fetch", "-q", "origin", "main")
    head = _git("rev-parse", "origin/main") or None
    differs: bool | None = None
    if deployed and head:
        if deployed == head:
            differs = False
        elif _git("cat-file", "-t", deployed) == "commit":
            differs = subprocess.run(["git", "diff", "--quiet", deployed, head, "--", "backend", "render.yaml"]).returncode != 0
    age = _eligible_age_h(head) if (head and differs) else None
    state = classify(status, routing, deployed, head, differs, age)
    print(f"trạng thái: {state} · HTTP {status} · routing {routing} · đang chạy {deployed or '?'} ({version or '?'}) · "
          f"main {head or '?'} · đủ điều kiện từ {age and round(age, 1)} giờ")

    dispatched = None
    if state == "stale":      # tự chữa: gọi lại Deploy Hook qua workflow sẵn có
        dispatched = _gh("workflow", "run", "deploy-api.yml", "--ref", "main") is not None
    _gh("label", "create", LABEL, "--color", "d73a4a", "--description", "Canh máy chủ dữ liệu (ops/watch_api.py)", ok_codes=(0, 1))
    listed = _gh("issue", "list", "--label", LABEL, "--state", "open", "--json", "number,title")
    opened = json.loads(listed) if listed else []
    run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{REPO}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"

    if state == "ok":
        for i in opened:
            _gh("issue", "comment", str(i["number"]), "--body",
                f"Đã bình thường lại — ĐÃ XÁC MINH: HTTP {status}, đang chạy {version} ({(deployed or '?')[:7]}) đúng bản main. {run}")
            _gh("issue", "close", str(i["number"]))
    elif state in TITLES:
        lines = [f"@{OWNER} **{TITLES[state]}**", "", f"- HTTP {status} · x-render-routing: {routing}",
                 f"- Backend đang chạy: {version or '?'} ({(deployed or '?')[:7]}) · main: {(head or '?')[:7]}", f"- Lượt canh: {run}", ""]
        if state == "stale":
            lines.append("Đã tự chạy lại workflow \"Bảo đảm backend lên đúng bản (Render)\"." if dispatched
                         else "⚠️ KHÔNG chạy lại được workflow triển khai (xem nhật ký lượt canh) — chạy tay: Actions → deploy-api.yml.")
        lines.append(ADVICE[state])
        body = "\n".join(lines)
        if opened:     # MỘT issue cho một sự cố: trạng thái đổi (đình chỉ → kẹt bản) thì đổi tiêu đề + bình luận (rà mã PR #170)
            n = str(opened[0]["number"])
            if opened[0]["title"] != TITLES[state]:
                _gh("issue", "edit", n, "--title", TITLES[state])
            _gh("issue", "comment", n, "--body", body)
        else:
            _gh("issue", "create", "--title", TITLES[state], "--label", LABEL, "--assignee", OWNER, "--body", body)
        print(f"::error::{TITLES[state]}")
    else:
        print(f"::notice::{state} — không mở, không đóng issue (chưa xác minh được / bản mới chưa hết thời gian chờ)")

    if FAILED:
        print("::error::lệnh GitHub hỏng: " + " | ".join(FAILED))
        return 2
    return 1 if state in TITLES else 0


if __name__ == "__main__":
    sys.exit(main())
