"""API TerraTwin (lõi).

Chạy: uvicorn app.main:app --port 8000
Cấu hình qua biến môi trường (xem .env.example):
  TERRATWIN_CORS        : danh sách origin cho CORS, phân tách bằng dấu phẩy (mặc định *)
  TERRATWIN_RATE_LIMIT  : số request/phút cho mỗi IP (mặc định 240; 0 = tắt)
  TERRATWIN_RATE_LIMIT_LIGHT : số request NHẸ/phút cho mỗi IP (mặc định 600) — xem _is_light()
  ANTHROPIC_API_KEY     : bật Copilot LLM thật (tùy chọn)
"""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Depends, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.db import User, get_session, init_db
from sqlalchemy.orm import Session
from app.modules.registry import get_module, list_modules
from app.routes_account import router as account_router
from app.routes_data import router as data_router
from app.routes_batch import router as batch_router
from app.routes_dossier import router as dossier_router
from app.routes_eudr import router as eudr_router
from app.routes_lots import router as lots_router
from app.routes_iot import router as iot_router
from app.routes_pilot import router as pilot_router
from app.routes_label import router as label_router
from app.routes_water import router as water_router
from app.routes_verdict import router as verdict_router
from app.routes_deal import router as deal_router
from app.routes_journal import router as journal_router
from app.routes_ogc import router as ogc_router
from app.routes_admin import router as admin_router
from app.routes_today import router as today_router
from app.routes_learn import router as learn_router
from app.routes_trust import router as trust_router
from app.routes_mcp import router as mcp_router
from app.schemas import (
    Assessment, CopilotAnswer, Location, ModuleInfo, ScanResult,
    TerraScoreResult, WhatIfResult,
)
from app.services import (
    advisor,
    anomaly, anomaly_ml, backtest, calibration, copilot, design, explain,
    future, genome, goalseek,
    hazard, heatmap, imagery, jobs, jobs_db, landcover, llm, mrv, place, region,
    passport, reqlang, roadmap, scan, sentinel,
    terrascore, timelapse, timemachine, whatif, whatif_nlp,
)
from app.services import twin as twin_service
from app import auth
from app.safelog import log


# Bộ hẹn giờ nền cho C05 Proactive Radar.
# 0 = tắt (dùng khi chạy nhiều worker hoặc đã có cron ngoài gọi /api/radar/run).
_RADAR_INTERVAL_H = float(os.environ.get("TERRATWIN_RADAR_INTERVAL_H", "6") or 0)

# Bộ hẹn giờ THỬ LẠI riêng cho các thửa bị 429 trong lần quét bỏ sót gần nhất
# (xem verify.retry_due_misses). Tách khỏi _RADAR_INTERVAL_H (mặc định 6 giờ)
# vì "thử lại sau 20-30 phút" cần một nhịp mịn hơn hẳn — nhưng rẻ: không làm
# gì cả (chỉ một lượt đọc kv_cache) trừ khi có thửa nào tới hạn thử lại.
_RADAR_RETRY_INTERVAL_MIN = float(os.environ.get("TERRATWIN_RADAR_RETRY_INTERVAL_MIN", "10") or 0)

# Hâm nóng cache ngay sau khi dựng lại tiến trình. "0" = tắt; mặc định bật.
_STARTUP_WARMUP = os.environ.get("TERRATWIN_STARTUP_WARMUP", "1").strip() != "0"
_STARTED_AT = time.time()


def _process_stats() -> dict:
    """Bộ nhớ + CPU của CHÍNH tiến trình (26/10/2026): Render miễn phí không ghi biểu đồ bộ nhớ, nên API tự báo —
    rss/đỉnh rss (Linux /proc/self/status), trần cgroup, số CPU nhìn thấy, số luồng BLAS, thời gian đã chạy (uptime
    nhỏ ngay sau một lượt hỏng = vừa khởi động lại, nghi hết bộ nhớ)."""
    out: dict = {"cpu_count": os.cpu_count(), "blas_threads": os.environ.get("OPENBLAS_NUM_THREADS"),
                 "uptime_s": int(time.time() - _STARTED_AT), "rss_mb": None, "peak_rss_mb": None, "limit_mb": None}
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith(("VmRSS:", "VmHWM:")):
                    out["rss_mb" if line.startswith("VmRSS") else "peak_rss_mb"] = round(int(line.split()[1]) / 1024)
    except OSError:
        pass
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = open(path, encoding="utf-8").read().strip()
            if raw.isdigit() and int(raw) < 1 << 50:
                out["limit_mb"] = round(int(raw) / 2**20)
                break
        except OSError:
            continue
    return out
# Render free NGỦ sau 15 phút không ai gọi và DẬY lại nhiều lần mỗi ngày (cron, khách). Mỗi lần
# dậy mà hâm nóng đủ 8 điểm là ~60 lượt gọi Open-Meteo dồn một lúc — từ một IP dùng chung với
# khách Render khác — và chính nó làm /api/health báo "bị chặn hạn mức" khi CHƯA có người dùng.
# Hiệu chuẩn nằm trong cache BỀN (CSDL) nên sau khi dậy một lượt quét vẫn chỉ ~4 s: hâm nóng
# nhiều nhất mỗi N giờ là đủ (ghi mốc vào kv_cache — sống qua lần khởi động lại).
_WARMUP_EVERY_H = float(os.environ.get("TERRATWIN_WARMUP_EVERY_H", "6"))

# Đ10 — nhịp thăm dò hàng đợi việc dài BỀN (bảng jobs, xem services/jobs_db.py).
# 0 = tắt (test đặt biến này về 0 — không muốn một luồng nền tự chạy khi test
# đang thao túng database trực tiếp).
_JOBS_POLL_INTERVAL_S = float(os.environ.get("TERRATWIN_JOBS_POLL_INTERVAL_S", "2") or 0)
# v1.61.1 (rà mã PR #157): ≥ 2 vòng chạy việc nền — một lần đọc radar thửa mới (~4 phút) không bắt sàng lọc EUDR theo lô, thẩm định
# hàng loạt xếp hàng sau nó; radar đã có làn riêng (jobs._PC_BULK_LIMIT) nên chạy song song không tranh lượt của nhau.
_JOB_RUNNERS = max(1, int(os.environ.get("TERRATWIN_JOB_RUNNERS", "2") or 1))


async def _radar_loop() -> None:
    """Quét định kỳ cho mọi người dùng.

    Chờ TRƯỚC rồi mới quét: khi Render/Fly khởi động lại container (chuyện xảy
    ra thường xuyên trên gói miễn phí) ta không muốn mỗi lần restart lại nã một
    loạt request vào Open-Meteo.

    KHÔNG đếm mù từ lúc tiến trình khởi động: một bộ đếm `sleep(interval)` đơn
    thuần bắt đầu lại từ 0 mỗi lần restart — nếu khoảng cách giữa hai lần
    restart luôn NGẮN HƠN interval (6 giờ, chuyện bình thường trên gói free)
    thì vòng lặp này KHÔNG BAO GIỜ quét được dù tiến trình luôn "đang chạy".
    Đo được đúng chuyện đó: /api/health.radar.last_sweep_at đứng yên ở null
    nhiều ngày liền. Sửa: đọc lần quét gần nhất đã LƯU BỀN (kv_cache, sống qua
    restart — xem radar.last_sweep) và chỉ còn chờ phần thời gian CÒN LẠI.
    """
    import asyncio
    from datetime import datetime, timezone

    from app.db import SessionLocal
    from app.services import radar as radar_svc

    interval = _RADAR_INTERVAL_H * 3600.0
    while True:
        try:
            def _remaining_wait() -> float:
                last = radar_svc.last_sweep()
                if not last or not last.get("at"):
                    return 0.0      # chưa từng quét lần nào trong đời database — quét ngay
                try:
                    last_dt = datetime.fromisoformat(last["at"])
                except ValueError:
                    return 0.0
                elapsed = (datetime.now(timezone.utc) - last_dt).total_seconds()
                return max(0.0, interval - elapsed)

            wait = await asyncio.to_thread(_remaining_wait)
            if wait > 0:
                await asyncio.sleep(wait)
        except asyncio.CancelledError:
            return
        try:
            # Quét chạm mạng và database nên đẩy sang luồng phụ, không chặn
            # vòng lặp sự kiện đang phục vụ người dùng.
            def _sweep() -> dict | None:
                # Nhiều bản sao (Kubernetes HPA, gói tại chỗ): chỉ bản giữ khoá tư vấn PostgreSQL quét lượt này (11/12/2026).
                from app.services import leader_lock
                with leader_lock.lead("radar-sweep") as ok:
                    if not ok:
                        return None
                    db = SessionLocal()
                    try:
                        return radar_svc.sweep_all(db)
                    finally:
                        db.close()

            r = await asyncio.to_thread(_sweep)
            if r and r["new_alerts"]:
                log(f"[TerraTwin] Rà soát nền: {r['users_scanned']} tài khoản · "
                      f"{r['plots_scanned']} thửa · {r['new_alerts']} cảnh báo mới "
                      f"· gửi {r['notifications_sent']} (lỗi {r['notifications_failed']}).")
        except asyncio.CancelledError:
            return
        except Exception as e:      # nền hỏng không được kéo sập API
            log(f"[TerraTwin] Rà soát nền lỗi: {type(e).__name__}: {e}")


async def _radar_retry_loop() -> None:
    """Thử lại các thửa bị bỏ qua vì 429 ở lượt quét bỏ sót gần nhất.

    Tách khỏi _radar_loop vì nhịp khác hẳn: _radar_loop chạy mỗi
    TERRATWIN_RADAR_INTERVAL_H (mặc định 6 giờ, khớp cron ngoài); vòng này
    chạy dày hơn (mặc định 10 phút) NHƯNG hầu như mỗi lần thức dậy đều không
    làm gì — verify.retry_due_misses() tự bỏ qua nếu hàng đợi rỗng hoặc chưa
    tới hạn (xem verify.RETRY_DELAY_MIN).
    """
    import asyncio

    from app.db import SessionLocal
    from app.services import verify as verify_svc

    interval = _RADAR_RETRY_INTERVAL_MIN * 60.0
    while True:
        try:
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            return
        try:
            def _retry() -> dict:
                from app.services import leader_lock
                with leader_lock.lead("radar-retry") as ok:
                    if not ok:
                        return {}
                    db = SessionLocal()
                    try:
                        return verify_svc.retry_due_misses(db)
                    finally:
                        db.close()

            r = await asyncio.to_thread(_retry)
            if r.get("retried"):
                log(f"[TerraTwin] Thử lại bỏ sót sau 429: {r['retried']} thửa · "
                      f"phục hồi {r.get('recovered', 0)} · vẫn hỏng "
                      f"{r.get('still_failed', 0)} · ghi thêm {r.get('misses_recorded', 0)} bỏ sót.")
        except asyncio.CancelledError:
            return
        except Exception as e:      # nền hỏng không được kéo sập API
            log(f"[TerraTwin] Thử lại bỏ sót lỗi: {type(e).__name__}: {e}")


async def _jobs_poll_loop() -> None:
    """Đ10 — nhịp thăm dò hàng đợi việc dài BỀN (bảng jobs).

    Thức dậy mỗi TERRATWIN_JOBS_POLL_INTERVAL_S giây, giành lấy MỘT việc đang
    chờ (nếu có, an toàn với nhiều worker nhờ SKIP LOCKED — xem jobs_db.py) và
    chạy nó. Chạy LIÊN TỤC cho tới khi hàng đợi rỗng trước khi ngủ lại, để
    nhiều việc dồn lại không phải chờ hết interval từng cái một.
    """
    import asyncio

    from app.db import SessionLocal
    from app.services import jobs_db

    interval = _JOBS_POLL_INTERVAL_S
    while True:
        try:
            def _drain() -> int:
                db = SessionLocal()
                n = 0
                try:
                    while jobs_db.poll_and_run_one(db):
                        n += 1
                    jobs_db.prune(db)
                finally:
                    db.close()
                return n

            await asyncio.to_thread(_drain)
        except asyncio.CancelledError:
            return
        except Exception as e:      # nền hỏng không được kéo sập API
            log(f"[TerraTwin] Hàng đợi việc dài lỗi: {type(e).__name__}: {e}")
        try:
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            return


async def _startup_warmup() -> None:
    """Nạp trước 8 địa điểm mẫu (app.warm.DEMO) NGAY sau khi dựng lại tiến
    trình — demo trước giám khảo không được rơi vào mô hình mẫu chỉ vì Render
    vừa restart mất cache.

    `app.warm` vốn là script CLI chạy TAY trước buổi thi (`python -m app.warm
    --demo`) — đúng nhưng không tự động: quên chạy tay một lần là mất tác
    dụng. Ở đây chạy CHÍNH warm_one() (tức chạy đúng lượt quét thật, không
    phải mẹo nạp riêng phần hiệu chuẩn — xem chú thích trong app/warm.py) một
    cách tự động mỗi khi tiến trình khởi động, giãn cách vài giây một điểm để
    không tự trói mình bằng chính lượt hâm nóng.
    """
    import asyncio

    from app.services import cache_store
    from app.warm import DEMO, warm_one

    if _WARMUP_EVERY_H > 0:
        mark = "warmup:last-run"
        if await asyncio.to_thread(cache_store.get, mark) is not None:
            log(f"[TerraTwin] Bỏ hâm nóng: đã hâm trong {_WARMUP_EVERY_H:g} giờ qua (tránh dội Open-Meteo mỗi lần Render dậy).")
            return
        await asyncio.to_thread(cache_store.put, mark, {"at": time.time()}, int(_WARMUP_EVERY_H * 3600))

    for lat, lon, name in DEMO:
        try:
            ok, total = await asyncio.to_thread(warm_one, lat, lon)
            if ok < total:
                log(f"[TerraTwin] Hâm nóng {name}: {ok}/{total} mô-đun có dữ liệu thật.")
        except asyncio.CancelledError:
            return
        except Exception as e:      # một điểm hỏng không được chặn các điểm sau
            log(f"[TerraTwin] Hâm nóng {name} lỗi: {type(e).__name__}: {e}")
        await asyncio.sleep(3.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    import asyncio

    init_db()
    if not auth.SECRET_FROM_ENV:
        # Không hardcode secret. Cảnh báo rõ để production không quên đặt.
        log("[TerraTwin] CẢNH BÁO: chưa đặt TERRATWIN_SECRET — dùng secret ngẫu "
              "nhiên, mọi token sẽ mất hiệu lực khi restart. Đặt biến này trước "
              "khi triển khai thật.")

    task = None
    if _RADAR_INTERVAL_H > 0:
        task = asyncio.create_task(_radar_loop())
        log(f"[TerraTwin] Rà soát chủ động: tự chạy mỗi {_RADAR_INTERVAL_H} giờ.")
    else:
        log("[TerraTwin] Rà soát chủ động: bộ hẹn giờ nội bộ TẮT — cảnh báo chỉ "
              "sinh khi có người gọi /api/radar/run.")

    retry_task = None
    if _RADAR_RETRY_INTERVAL_MIN > 0:
        retry_task = asyncio.create_task(_radar_retry_loop())

    warmup_task = None
    if _STARTUP_WARMUP:
        warmup_task = asyncio.create_task(_startup_warmup())

    jobs_tasks: list = []
    if _JOBS_POLL_INTERVAL_S > 0:
        # Việc dài bị bỏ dở vì tiến trình cũ chết (Render free ngủ sau 15 phút không có request, deploy, hết RAM):
        # lô thẩm định/EUDR chạy tiếp từ thửa dở; lịch sử nước, radar một người, nạp gen đất làm lại an toàn (nhớ đệm +
        # cảnh báo có khử trùng); quét toàn bộ → báo lỗi "Restarted" (cron tự chạy lại) — không việc nào kẹt 'running'.
        try:
            from app.db import SessionLocal
            from app.services import batch as _batch, eudr as _eudr, jobs_db as _jobs_db
            from app.services import radar as _radar, water_history as _wh
            with SessionLocal() as _s:
                n = _jobs_db.recover_orphans(_s, (_batch.JOB_KIND, _eudr.JOB_KIND, _wh.JOB_KIND, _radar.RADAR_JOB_KIND,
                                                  "genome_warm"))
            if n["resumed"] or n["failed"]:
                log(f"[TerraTwin] Việc dở từ tiến trình cũ: chạy tiếp {n['resumed']}, báo lỗi {n['failed']}.")
        except Exception as e:      # không được chặn khởi động
            log(f"[TerraTwin] Không khôi phục được lô dở: {type(e).__name__}")
        jobs_tasks = [asyncio.create_task(_jobs_poll_loop()) for _ in range(_JOB_RUNNERS)]
    try:
        yield
    finally:
        for t in (task, retry_task, warmup_task, *jobs_tasks):
            if t is not None:
                t.cancel()
                try:
                    await t
                except (asyncio.CancelledError, Exception):
                    pass


_API_DESCRIPTION = """Dữ liệu ĐO về một thửa đất ở Việt Nam (radar Sentinel-1, ERA5, WorldCover, DEM) và hồ sơ ký số kiểm lại được.

* **Tệp hồ sơ ký số** — lược đồ JSON công khai `GET /api/dossiers/schema`
  ([bản gốc trong kho mã](https://github.com/annguyen210/TerraTwin/blob/main/backend/data/schema/terratwin-document-1.schema.json));
  khoá công khai `GET /api/dossiers/keys`; sổ minh bạch RFC 6962 `GET /api/log/sth`.
* **Kiểm không cần tin máy chủ** — [`ops/verify_dossier.py`](https://github.com/annguyen210/TerraTwin/blob/main/ops/verify_dossier.py).
* **Mô hình / quy tắc** — chỉ bật sau cổng kiểm định đăng ký trước; kể cả cái trượt đều công bố ở `GET /api/models/cards` và
  [REPRODUCE.md](https://github.com/annguyen210/TerraTwin/blob/main/REPRODUCE.md).
* Dự báo (rủi ro 7 ngày, cảnh báo) KHÔNG nằm trong hồ sơ ký."""

app = FastAPI(title="TerraTwin API", version="0.5.0", lifespan=lifespan, description=_API_DESCRIPTION)

_HAZARD_ONLY = f"Chỉ áp dụng cho module hiểm họa thời tiết: {', '.join(hazard.IDS)}"

_origins_env = os.environ.get("TERRATWIN_CORS", "*").strip()
_ORIGINS = ["*"] if _origins_env in ("", "*") else [o.strip() for o in _origins_env.split(",")]

# Đ3 — quên một biến BẢO MẬT thì phải ỒN ÀO, không được im. CORS='*' ngoài môi
# trường dev nghĩa là mọi trang web đều gọi được API này. render.yaml có nhắc
# đặt TERRATWIN_CORS, nhưng nhắc thì quên được — nên chặn/kêu ngay lúc khởi động.
_IS_DEV = os.environ.get("TERRATWIN_ENV", "prod").strip().lower() == "dev"
if _ORIGINS == ["*"] and not _IS_DEV:
    if os.environ.get("TERRATWIN_STRICT", "").strip().lower() in ("1", "true", "yes"):
        raise RuntimeError(
            "TERRATWIN_CORS đang là '*' ngoài môi trường dev — TERRATWIN_STRICT=1 "
            "từ chối khởi động. Đặt TERRATWIN_CORS = đúng URL frontend.")
    log("[TerraTwin] CẢNH BÁO BẢO MẬT: TERRATWIN_CORS='*' — MỌI origin gọi được "
        "API. Đặt TERRATWIN_CORS = URL frontend trước khi mở cho người dùng thật "
        "(hoặc TERRATWIN_ENV=dev nếu đang chạy cục bộ).")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    # GĐ7 — trình duyệt chỉ đọc được header tuỳ biến khi máy chủ cho phép: giao diện cần biết "cần mã
    # hai lớp" (X-OTP-Required) và còn phải chờ bao lâu (Retry-After).
    expose_headers=["X-OTP-Required", "Retry-After"],
)

# ---- Rate limit đơn giản theo IP (sliding window, in-memory) ----
# Bảo vệ nguồn Open-Meteo/NASA free khỏi bị lạm dụng → chặn IP.
# 25/10/2026 (E2E production + lo demo nhiều người chung Wi-Fi = chung MỘT IP công cộng): bản cũ đếm MỌI lời gọi vào
# một thùng 120/phút — mở khu làm việc ~20 lượt, chờ lịch sử nước hỏi tiến độ mỗi 3 giây (20 lượt/phút/người) → ~6
# người là chạm trần, kể cả khi phần lớn chỉ là đọc rẻ. Nay HAI thùng: nặng 240/phút (mọi thứ chạm nguồn dữ liệu hay
# tính toán) và NHẸ 600/phút cho đọc rẻ (xem _is_light) — nhẹ vẫn có trần, không bị lạm dụng vô hạn.
_RATE = int(os.environ.get("TERRATWIN_RATE_LIMIT", "240"))
_RATE_LIGHT = int(os.environ.get("TERRATWIN_RATE_LIMIT_LIGHT", "600"))
_HITS: dict[str, deque] = defaultdict(deque)
_HITS_LIGHT: dict[str, deque] = defaultdict(deque)
# GET chỉ đọc dữ liệu cố định trong bộ nhớ / một dòng CSDL theo khoá — không chạm nguồn ngoài, không tính toán.
_LIGHT_GET = frozenset({"/api/modules", "/api/water/status", "/api/push/key"})
_LIGHT_GET_PREFIX = ("/api/water/history/", "/api/radar/run/")     # hỏi tiến độ việc chạy nền theo job_id


def _is_light(request) -> bool:
    p = request.url.path
    return request.method == "GET" and (p in _LIGHT_GET or p.startswith(_LIGHT_GET_PREFIX))

# Sau reverse proxy (Render, nginx, Cloudflare), request.client.host là IP của
# PROXY — nghĩa là mọi người dùng dùng chung một hạn mức và app sập ngay khi có
# vài người vào cùng lúc. Đặt TERRATWIN_TRUST_PROXY=1 khi thực sự đứng sau proxy
# để đọc X-Forwarded-For. KHÔNG bật mặc định: nếu app phơi trực tiếp ra Internet,
# tin XFF cho phép client tự bịa IP và né hoàn toàn giới hạn.
_TRUST_PROXY = os.environ.get("TERRATWIN_TRUST_PROXY", "").strip() in ("1", "true", "yes")
# Số proxy TIN CẬY nối thêm vào CUỐI X-Forwarded-For (chỉ dùng khi không có CF-Connecting-IP).
_TRUSTED_HOPS = max(1, int(os.environ.get("TERRATWIN_TRUSTED_PROXY_HOPS", "1")))


def _client_ip_src(request: Request) -> tuple[str, str]:
    """(IP người gọi, header đã dùng). Kiểm 25/10/2026 trên production: bản cũ lấy phần tử ĐẦU của X-Forwarded-For —
    phần NGƯỜI GỬI tự đặt (Cloudflare trước Render chỉ NỐI THÊM IP thật vào cuối): bịa XFF khác mỗi lần là né được mọi
    giới hạn theo IP (240/phút, đăng nhập email+IP, hạn mức ẩn danh). Nay: CF-Connecting-IP (Cloudflare GHI ĐÈ bằng IP
    thật, không bịa được) → phần tử thứ _TRUSTED_HOPS tính từ PHẢI của X-Forwarded-For → X-Real-IP → socket."""
    if _TRUST_PROXY:
        cf = (request.headers.get("cf-connecting-ip") or "").strip()
        if cf:
            return cf, "cf-connecting-ip"
        parts = [p.strip() for p in (request.headers.get("x-forwarded-for") or "").split(",") if p.strip()]
        if parts:
            return parts[max(0, len(parts) - _TRUSTED_HOPS)], "x-forwarded-for"
        real = (request.headers.get("x-real-ip") or "").strip()
        if real:
            return real, "x-real-ip"
    return (request.client.host if request.client else "unknown"), "socket"


def _client_ip(request: Request) -> str:
    return _client_ip_src(request)[0]


@app.middleware("http")
async def set_request_lang(request: Request, call_next):
    """Đặt ngôn ngữ request TRƯỚC KHI Pydantic validate body.

    VÌ SAO CẦN Ở ĐÂY, KHÔNG PHẢI TRONG ENDPOINT: mỗi endpoint tự gọi
    `reqlang.set_lang(lang)` bằng một dependency/tham số — nhưng Pydantic
    validate body (field_validator trên Location, ví dụ toạ độ ngoài khung
    Việt Nam) chạy TRƯỚC KHI vào tới thân hàm endpoint. Kết quả: lỗi 422 từ
    validator luôn tiếng Việt dù có ?lang=en, vì contextvar còn giữ giá trị
    mặc định lúc đó. Đặt ở middleware — chạy sớm hơn cả routing — để tránh.
    """
    reqlang.set_lang(request.query_params.get("lang"))
    return await call_next(request)


@app.middleware("http")
async def prometheus_observe(request: Request, call_next):
    """Số đo Prometheus (26/11/2026, services/metrics.py) — theo MẪU route, không theo URL thật."""
    from app.services import metrics
    t0 = time.perf_counter()
    status_code = 500
    try:
        resp = await call_next(request)
        status_code = resp.status_code
        return resp
    finally:
        route = request.scope.get("route")
        metrics.observe(getattr(route, "path", "unmatched"), request.method, status_code, time.perf_counter() - t0)


# GIỚI HẠN KÍCH THƯỚC GÓI GỬI LÊN — đếm byte NGAY KHI NHẬN (tự kiểm thử xâm nhập 4/10/2026).
# FastAPI không có trần mặc định; max_length của Pydantic chỉ kiểm SAU khi đã đọc trọn gói vào
# RAM — một gói 500 MB làm máy chủ 512 MB của Render sập trước khi kịp từ chối. Thiếu
# Content-Length (chunked) vẫn bị đếm. Đường cần gói lớn được nới riêng.
_BODY_DEFAULT = 2 * 1024 * 1024
_BODY_CAPS = (("/api/eudr/validate", 30 * 1024 * 1024),      # tệp lô thửa: EU cho phép 25 MB
              ("/api/eudr/export", 30 * 1024 * 1024),
              ("/api/eudr/sets", 30 * 1024 * 1024),
              ("/api/landdoc/extract", 13 * 1024 * 1024),    # ảnh sổ đỏ (base64)
              ("/api/evidence", 13 * 1024 * 1024))          # ảnh thực địa (base64)


class BodyLimit:
    def __init__(self, app_):
        self.app = app_

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        cap = next((c for p, c in _BODY_CAPS if path.startswith(p)), _BODY_DEFAULT)
        hdrs = dict(scope.get("headers") or [])
        cl = hdrs.get(b"content-length", b"")
        if cl.isdigit() and int(cl) > cap:
            return await self._reject(scope, send, cap)
        # Không ném ngoại lệ khi vượt trần: FastAPI bắt mọi lỗi lúc đọc body và đổi thành 400
        # (đo được khi tự kiểm thử). Thay vào đó CẮT body tại đó, CHẶN mọi phản hồi của ứng
        # dụng, rồi tự trả 413 khi ứng dụng kết thúc.
        state = {"seen": 0, "over": False}

        async def limited():
            if state["over"]:
                return {"type": "http.disconnect"}
            msg = await receive()
            if msg["type"] == "http.request":
                state["seen"] += len(msg.get("body", b""))
                if state["seen"] > cap:
                    state["over"] = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return msg

        async def guarded_send(msg):
            if not state["over"]:
                await send(msg)

        try:
            await self.app(scope, limited, guarded_send)
        except Exception:
            if not state["over"]:
                raise
        if state["over"]:
            await self._reject(scope, send, cap)

    @staticmethod
    async def _reject(scope, send, cap):
        origin = dict(scope.get("headers") or []).get(b"origin", b"").decode()
        headers = [(b"content-type", b"application/json")]
        if origin and ("*" in _ORIGINS or origin in _ORIGINS):
            headers += [(b"access-control-allow-origin", (b"*" if "*" in _ORIGINS else origin.encode())),
                        (b"vary", b"Origin")]
        body = json.dumps({"detail": f"Dữ liệu gửi lên quá lớn (tối đa {cap // (1024 * 1024)} MB)."},
                          ensure_ascii=False).encode()
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})


class SecurityHeaders:
    """Header bảo mật cho MỌI phản hồi API (phía web đã có qua next.config). API trả JSON nên không cần CSP đầy đủ,
    nhưng nosniff/HSTS/không cho nhúng khung thì cần.

    Middleware ASGI NGOÀI CÙNG (đăng ký sau cùng, sau BodyLimit) — lỗi thật 18/10/2026: bản cũ là @app.middleware nằm
    BÊN TRONG giới hạn tốc độ và BodyLimit, nên phản hồi 429/413 (và CORS preflight) thiếu HSTS → OWASP ZAP baseline
    đỏ ngắt quãng ("Strict-Transport-Security Header Not Set" ×2 trên /api/health) khi trình dò chạm giới hạn tốc độ."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        hdrs = dict(scope.get("headers") or [])
        https = scope.get("scheme") == "https" or b"https" in hdrs.get(b"x-forwarded-proto", b"").lower()
        add = [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
               (b"referrer-policy", b"strict-origin-when-cross-origin")]
        # /docs, /redoc (tài liệu API cho đối tác) tải giao diện Swagger từ CDN — miễn CSP.
        if not path.startswith(("/docs", "/redoc")):
            add.append((b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"))
        if https:
            add.append((b"strict-transport-security", b"max-age=63072000; includeSubDomains"))

        async def send_with_headers(msg):
            if msg["type"] == "http.response.start":
                have = {k.lower() for k, _ in msg.get("headers") or []}
                msg = {**msg, "headers": list(msg.get("headers") or []) + [(k, v) for k, v in add if k not in have]}
            await send(msg)
        await self.app(scope, receive, send_with_headers)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    # Preflight (OPTIONS) không tính vào hạn mức — nó không chạm nguồn dữ liệu nào.
    light = _is_light(request)
    limit = (_RATE_LIGHT if light else _RATE) if _RATE > 0 else 0      # TERRATWIN_RATE_LIMIT=0 vẫn là TẮT hẳn
    if limit > 0 and request.url.path.startswith("/api/") and request.method != "OPTIONS":
        ip = _client_ip(request)
        now = time.time()
        dq = (_HITS_LIGHT if light else _HITS)[ip]
        while dq and now - dq[0] > 60.0:
            dq.popleft()
        if len(dq) >= limit:
            # Middleware này nằm NGOÀI CORSMiddleware (đăng ký sau) nên phải tự gắn header
            # CORS: thiếu nó, trình duyệt chỉ báo "lỗi CORS" mờ mịt thay vì đọc được 429
            # (đã gặp khi kiểm thử bằng trình duyệt thật 3/10/2026).
            origin = request.headers.get("origin")
            hdrs = {"Retry-After": "10"}
            if origin and ("*" in _ORIGINS or origin in _ORIGINS):
                hdrs["Access-Control-Allow-Origin"] = "*" if "*" in _ORIGINS else origin
                hdrs["Vary"] = "Origin"
            return JSONResponse(
                status_code=429,
                content={"detail": f"Quá {limit} request/phút. Thử lại sau ít giây."},
                headers=hdrs,
            )
        dq.append(now)
    return await call_next(request)


app.add_middleware(BodyLimit)      # chặn body quá lớn trước mọi thứ (chỉ trong SecurityHeaders)
app.add_middleware(SecurityHeaders)  # đăng ký SAU CÙNG = lớp NGOÀI CÙNG: mọi phản hồi, kể cả 413/429, đều có header bảo mật
app.include_router(account_router)
app.include_router(data_router)
app.include_router(dossier_router)
app.include_router(batch_router)
app.include_router(eudr_router)
app.include_router(lots_router)
app.include_router(iot_router)
app.include_router(pilot_router)
app.include_router(label_router)
app.include_router(water_router)
app.include_router(verdict_router)
app.include_router(deal_router)        # /api/deal — phòng giao dịch mua – bán (routes_deal.py, v1.68.0)
app.include_router(journal_router)
app.include_router(admin_router)
app.include_router(today_router)
app.include_router(learn_router)
app.include_router(trust_router)
app.include_router(ogc_router)        # /api/ogc — OGC API – Features (routes_ogc.py, 8/12/2026)
app.include_router(mcp_router)        # /mcp — trợ lý AI bên ngoài gọi công cụ chỉ đọc (routes_mcp.py)


class CopilotRequest(BaseModel):
    question: str
    location: Location


def _openmeteo_plan() -> dict:
    from app.services import openmeteo
    return openmeteo.plan()


@app.get("/api/live")
async def live() -> dict:
    """Kiểm SỐNG cho healthCheckPath của Render (8/11/2026). `async`, không CSDL, không gọi ra ngoài: chạy thẳng trên vòng
    lặp sự kiện, không chờ khe threadpool hay kết nối CSDL như /api/health. Render khởi động lại instance khi kiểm sống
    quá 5 s — dùng /api/health (nặng, đồng bộ) làm kiểm sống thì lúc máy chủ 0,1 CPU đang bận phân tích một thửa mới,
    nó tự làm sập dịch vụ. /api/health giữ nguyên cho người vận hành đọc."""
    return {"ok": True}


@app.get("/api/version")
async def version() -> dict:
    """Commit đang chạy (5/12/2026) — Render tự đặt RENDER_GIT_COMMIT. 4–5/12 Render bỏ sót 2 lượt tự triển khai dù CI đạt
    hết, backend kẹt bản cũ mà không ai biết; workflow deploy-api.yml đọc số này để phát hiện và gọi Deploy Hook. Repo
    công khai nên mã commit không phải bí mật."""
    from app.version import APP_VERSION
    return {"commit": os.environ.get("RENDER_GIT_COMMIT") or None, "version": APP_VERSION}


def _llm_status() -> dict:
    from app.services import asr, llm
    i = llm.info()
    return {"available": bool(i.get("available")), "provider": i.get("provider"), "vendor": i.get("vendor"), "model": i.get("model"),
            "vision": bool(i.get("vision")), "vision_model": i.get("vision_model"), "last_call": i.get("last_call"),
            "asr": asr.available(), "asr_model": asr.model()}


def _app_version() -> str:
    from app.version import APP_VERSION
    return APP_VERSION


@app.get("/api/health")
def health(request: Request) -> dict:
    """Sức khoẻ máy chủ VÀ tình trạng hạn mức nguồn dữ liệu.

    Hạn mức nằm ở đây có chủ đích: Open-Meteo giới hạn theo NGÀY, và khi cạn thì
    mọi mô-đun đồng loạt trả "chưa đủ dữ liệu" — nhìn hệt như phần mềm hỏng.
    Người vận hành phải phân biệt được ngay "hết quota, mai lại chạy" với "code
    hỏng", nếu không sẽ đi sửa nhầm chỗ.
    """
    from app.services import notify, radar as radar_svc
    from app.services import realdata

    q = realdata.quota_status()
    last = radar_svc.last_sweep()

    # N1 — SMTP chưa cấu hình thì "quên mật khẩu" và "xác thực email" đều lặng
    # lẽ không hoạt động (đăng ký/forgot vẫn trả 200 để không lộ email nào tồn
    # tại — xem routes_account.py), nên phải BÁO RÕ ở đây, đặc biệt khi đang
    # chạy prod, để người vận hành biết mà không phải đoán qua một ticket
    # "sao tôi không nhận được email đặt lại mật khẩu".
    # 27/10/2026: "đã đặt biến" KHÁC "gửi được" — SMTP_* đã đặt mà Render chặn cổng, health vẫn báo ✅. Nay lần gửi
    # gần nhất hỏng thì báo hỏng kèm lỗi thật; đi SMTP thì thử mở cổng (Render khởi động lại là mất lần gửi gần nhất).
    smtp_ok = notify.smtp_configured()
    transport = notify.email_transport()
    last_send = notify.email_last_send()
    send_err = last_send.get("error") if last_send.get("transport") == transport else None
    probe_err = notify.smtp_probe() if transport == "smtp" and not send_err else None
    works = smtp_ok and not send_err and not probe_err
    is_prod = os.environ.get("TERRATWIN_ENV", "prod").strip().lower() != "dev"
    email = {
        "smtp_configured": smtp_ok,
        "transport": transport,
        "last_send": last_send or None,
        "forgot_password_works": works,
        "email_verification_works": works,
        "message": (
            (f"CẢNH BÁO: lần gửi email gần nhất ({last_send['at']}) HỎNG — {send_err}" if send_err else
             f"CẢNH BÁO: email KHÔNG gửi được — {probe_err}" if probe_err else None) if smtp_ok else
            ("CẢNH BÁO: chưa đặt TERRATWIN_SMTP_* — \"quên mật khẩu\" và \"xác "
             "thực email\" KHÔNG hoạt động trên production. Người dùng bấm quên "
             "mật khẩu vẫn thấy thông báo đã gửi (cố ý, chống dò email) nhưng "
             "KHÔNG có gì tới hộp thư." if is_prod else
             "Chưa đặt TERRATWIN_SMTP_* — bình thường ở dev, trang /forgot trả "
             "kèm dev_link để thử không cần email thật.")),
    }

    # CSDL đang dùng — chỉ loại + nhà cung cấp, KHÔNG host/mật khẩu. Từ 29/9/2026
    # TERRATWIN_DATABASE_URL là biến đặt tay (URL Neon, render.yaml sync:false):
    # quên đặt hoặc Blueprint làm mất giá trị thì app lặng lẽ rơi về SQLite trên
    # đĩa tạm của Render — mất sạch dữ liệu mỗi lần khởi động lại. Phải thấy
    # được ngay ở đây, không đợi người dùng kêu mất thửa.
    from app.db import DATABASE_URL as _dburl
    db_kind = "sqlite" if _dburl.startswith("sqlite") else "postgresql"
    database = {
        "kind": db_kind,
        "provider": ("neon" if "neon.tech" in _dburl else
                     # URL nội bộ của Render là "@dpg-xxxx-a/..." — không chứa render.com.
                     "render" if ("render.com" in _dburl or "@dpg-" in _dburl) else
                     None if db_kind == "sqlite" else "other"),
        "message": (
            "CẢNH BÁO: đang chạy SQLite trên production — dữ liệu mất mỗi lần máy "
            "chủ khởi động lại. Đặt TERRATWIN_DATABASE_URL = URL Neon trên Render."
            if db_kind == "sqlite" and is_prod else None),
    }

    # Khoá ký Hồ sơ đất số + dung lượng ảnh thực địa (CSDL miễn phí có trần).
    signing_info, photos = None, None
    try:
        from app.db import SessionLocal
        from app.services import evidence, signing
        with SessionLocal() as _s:
            signing_info = signing.source_info(_s)
            photos = evidence.storage_stats(_s)
    except Exception:
        pass

    # Kiểm 25/10/2026: nguồn chính bị chặn mà dự phòng còn chạy → "fallback" (số liệu vẫn thật), KHÔNG phải "degraded".
    return {"status": "degraded" if q["degraded"] else ("fallback" if q["fallback"] else "ok"),
            "service": "terratwin", "version": _app_version(), "modules": len(list_modules()),
            "quota": q, "jobs": jobs.stats(), "email": email,
            "rate_limit": {"per_ip_per_min": _RATE, "light_per_ip_per_min": _RATE_LIGHT,
                           # header đã dùng để nhận IP của CHÍNH lượt gọi này (không trả IP) — kiểm được không bịa được
                           "client_ip_source": _client_ip_src(request)[1]},
            "database": database,
            "process": _process_stats(),
            "weather_data_plan": _openmeteo_plan(),
            "signing": signing_info,
            # Kiểm 18/11/2026 (chuẩn bị bật LLM): đặt khoá xong phải kiểm được ngay mà không cần đăng nhập — chỉ trạng thái,
            # nhà cung cấp, mô hình; KHÔNG bao giờ trả khoá.
            "llm": _llm_status(),
            "field_photos": photos,
            # Đếm lời gọi ra ngoài từ lúc tiến trình này khởi động + tỉ lệ
            # trúng cache — chẩn đoán "đang gọi thừa ở đâu" thay vì đoán. Có 6
            # nhóm URL Open-Meteo/MET Norway khác nhau; hit_rate_pct thấp là
            # dấu hiệu một mô-đun đang tự gọi riêng thay vì dùng chung cache.
            "calls": realdata.call_stats(),
            "radar": {
                "last_sweep_at": last.get("at") if last else None,
                "last_sweep": last,
            }}


@app.get("/api/roadmap")
def roadmap_status() -> dict:
    """Trạng thái thật của 26 luồng tính năng — sinh từ mã nguồn, không viết tay."""
    return roadmap.status()


@app.get("/api/modules", response_model=list[ModuleInfo])
def modules(lang: str = "vi") -> list[ModuleInfo]:
    reqlang.set_lang(lang)
    return list_modules()


@app.post("/api/twin")
def build_twin_endpoint(location: Location) -> dict:
    """C01 Twin Builder — dựng bản sao số đầy đủ (không lưu).

    Muốn lưu lại thì đăng nhập và dùng POST /api/twins.
    """
    return twin_service.build(location)


def _off_site_dict(lat: float, lon: float) -> dict | None:
    """Ngoài phạm vi phục vụ → dict giải thích; trong phạm vi → None.

    Bản dict này dành cho các endpoint KHÔNG trả về Assessment (đối chiếu
    ngưỡng, chấm bất thường). Trước đây tôi gọi thẳng _off_site() ở đó, nhưng
    hàm kia nhận (module, loc, reg) và trả Assessment — sai cả chữ ký lẫn kiểu
    trả về, và nó nổ 500 ngay lời gọi đầu tiên.

    Lỗi này lọt qua toàn bộ test vì test gọi hàm tính toán TRỰC TIẾP, không đi
    qua tầng HTTP. Đã bổ sung test gọi qua HTTP cho cả hai endpoint.
    """
    reg = region.classify(lat, lon)
    if reg.get("serviceable"):
        return None
    return {
        "available": False,
        "region": reg,
        "message": reg.get("note") or reqlang.tr("Ngoài phạm vi phục vụ.", "Out of service area."),
    }


def _off_site(module, loc: Location, reg: dict) -> Assessment:
    """Câu trả lời trung thực cho toạ độ ngoài phạm vi phục vụ.

    KHÔNG chạy mô-đun. Trước khi có hàm này, một điểm giữa Biển Đông nhận được
    "Điểm an toàn đất: 70/100" và "Thiếu nước NGHIÊM TRỌNG 96,7%" — con số đúng
    định dạng, sai hoàn toàn về ý nghĩa, và người dùng không có cách nào biết.
    """
    return Assessment(
        module_id=getattr(module, "id", "?"),
        module_name=module.disp_name() if hasattr(module, "disp_name") else getattr(module, "name", "?"),
        location=loc, status="out_of_scope", risk_level="unknown",
        is_real=False,
        headline=(reqlang.tr(
                      "Đây là mặt nước — TerraTwin phục vụ đất liền và đảo có dân cư",
                      "This is open water — TerraTwin serves mainland and inhabited islands")
                  if reg["kind"] == "sea" else
                  reqlang.tr("Điểm này nằm trên mặt nước thường xuyên (sông/kênh/ao) — dời ô ngắm vào đúng thửa",
                             "This point is on permanent water (river/canal/pond) — move the crosshair onto the plot")
                  if reg["kind"] == "inland_water" else
                  reqlang.tr(
                      f"Toạ độ ngoài phạm vi phục vụ ({(reg.get('country') or '?').upper()})",
                      f"Coordinate outside the service area ({(reg.get('country') or '?').upper()})")),
        detail=reg.get("note") or "",
        recommendation=(reqlang.tr("Bấm lại vào phần đất gần nhất.",
                                   "Click the nearest land instead.")
                        if reg["kind"] in ("sea", "inland_water") else
                        reqlang.tr("TerraTwin hiệu chuẩn theo khí hậu và địa hình Việt Nam.",
                                   "TerraTwin is calibrated to Vietnam's climate and terrain.")),
        confidence=None,
        data_sources=[reqlang.tr("Cao độ DEM Copernicus", "Copernicus DEM elevation")]
        + (["Nominatim / OpenStreetMap"] if reg.get("country") else []),
    )


@app.post("/api/assess/{module_id}", response_model=Assessment)
def assess(module_id: str, location: Location, lang: str = "vi") -> Assessment:
    reqlang.set_lang(lang)
    module = get_module(module_id)
    if module is None:
        raise HTTPException(status_code=404, detail=f"Không có mô-đun '{module_id}'")
    reg = region.classify(location.lat, location.lon)
    if not reg["serviceable"]:
        return _off_site(module, location, reg)
    return module.assess(location)


@app.post("/api/terrascore", response_model=TerraScoreResult)
def terra(location: Location, lang: str = "vi") -> TerraScoreResult:
    reqlang.set_lang(lang)
    reg = region.classify(location.lat, location.lon)
    if not reg["serviceable"]:
        return TerraScoreResult(
            location=location, score=None, grade="—",
            summary=reg.get("note") or reqlang.tr("Ngoài phạm vi phục vụ.", "Out of service area."),
            real_data_ratio=0.0, region=reg)
    r = terrascore.compute(location)
    r.region = reg
    return r


@app.post("/api/scan", response_model=ScanResult)
def scan_endpoint(location: Location, deep: bool = False, lang: str = "vi") -> ScanResult:
    """Quét toàn cảnh thửa đất: mọi mũi nhọn nhẹ + cảnh báo ưu tiên, một lần gọi.

    Chặn trước ở đây thay vì để từng mô-đun tự xoay xở: mặt biển và đất nước
    khác không phải chuyện của mười sáu mô-đun, mà là chuyện của toạ độ.
    """
    reqlang.set_lang(lang)
    reg = region.classify(location.lat, location.lon)
    if not reg["serviceable"]:
        from datetime import datetime, timezone
        return ScanResult(
            location=location,
            terrascore=TerraScoreResult(
                location=location, score=None, grade="—",
                summary=reg.get("note") or reqlang.tr("Ngoài phạm vi phục vụ.", "Out of service area."),
                # region đi KÈM TerraScore: thẻ thửa đọc terrascore.region để ẩn điểm + khoá "Phát hành hồ sơ"
                # (16/10/2026: thiếu trường này nên điểm giữa sông vẫn hiện huy hiệu và nút phát hành).
                real_data_ratio=0.0, region=reg),
            modules=[], alerts=[], real_data_ratio=0.0, region=reg,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))

    # deep=true chạy cả những mũi nhọn NẶNG (cần ảnh vệ tinh, 6–60 giây mỗi
    # cái). Giao diện gọi lượt nhanh trước để có câu trả lời trong vài giây,
    # rồi gọi lượt sâu ở nền và điền dần — thay vì để bảy ô treo ở "đang kiểm
    # tra" mãi mãi, thứ trông y hệt như thiếu dữ liệu.
    r = scan.scan(location, include_heavy=deep,
                  deadline=None if deep else scan.FAST_DEADLINE)
    r.region = reg
    if r.terrascore is not None:
        r.terrascore.region = reg
    return r


@app.post("/api/plan")
def plan_endpoint(location: Location, crop: str | None = None, lang: str = "vi") -> dict:
    """KẾ HOẠCH THỬA CỦA BẠN — gom cảnh báo thành việc-cần-làm-có-ngày, ngày an
    toàn, giá trị chịu rủi ro (ước lượng thô, khai báo rõ), và trạng thái tự canh.

    Cùng cửa chặn như /api/scan: mặt biển / nước khác không có kế hoạch mùa vụ.
    """
    reqlang.set_lang(lang)
    reg = region.classify(location.lat, location.lon)
    if not reg["serviceable"]:
        return {"serviceable": False, "region": reg,
                "message": reg.get("note") or reqlang.tr("Ngoài phạm vi phục vụ.", "Out of service area.")}
    out = advisor.build(location, crop=crop)
    out["region"] = reg
    out["serviceable"] = True
    return out


@app.get("/api/field-week")
def field_week_endpoint(lat: float = Query(ge=8.0, le=24.0), lon: float = Query(ge=102.0, le=110.0), lang: str = "vi") -> dict:
    """VIỆC ĐỒNG 7 NGÀY TỚI (24/12/2026) — phun thuốc / bón phân / gặt / tưới theo dự báo 7 ngày THẬT của thửa
    (services/field_week.py, ngưỡng ghi trong kết quả). Chỉ đọc."""
    from app.services import field_week, realdata
    reqlang.set_lang(lang)
    reg = region.classify(lat, lon)
    if not reg["serviceable"]:
        return {"available": False, "message": reg.get("note") or reqlang.tr("Ngoài phạm vi phục vụ.", "Out of service area.")}
    return field_week.plan(realdata.weather_7d(lat, lon))


@app.post("/api/whatif/{module_id}", response_model=WhatIfResult)
def whatif_endpoint(module_id: str, location: Location) -> WhatIfResult:
    """Parallel Futures: mô phỏng nhiều kịch bản thời tiết cho 1 module hiểm họa."""
    result = whatif.run(module_id, location)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"Module '{module_id}' chưa hỗ trợ what-if (chỉ: drought, flood, wildfire, landslide)",
        )
    return result


@app.post("/api/explain/{module_id}")
def explain_endpoint(module_id: str, location: Location, lang: str = "vi") -> dict:
    """S07 Causal Explain — VÌ SAO chỉ số cao: phân rã đóng góp từng yếu tố
    bằng leave-one-out chính xác trên chính mô hình cảnh báo."""
    reqlang.set_lang(lang)
    result = explain.explain(module_id, location.lat, location.lon)
    if result is None:
        raise HTTPException(status_code=404, detail=_HAZARD_ONLY)
    return result


@app.post("/api/goalseek/{module_id}")
def goalseek_endpoint(module_id: str, location: Location,
                      target: float | None = None, lang: str = "vi") -> dict:
    """S03 Goal-Seek — mô phỏng ngược: cần điều kiện gì để an toàn, hoặc
    hiện còn chịu được bao nhiêu trước khi vượt ngưỡng."""
    reqlang.set_lang(lang)
    result = goalseek.run(module_id, location.lat, location.lon, target)
    if result is None:
        raise HTTPException(status_code=404, detail=_HAZARD_ONLY)
    return result


@app.post("/api/timemachine/{module_id}")
def timemachine_endpoint(module_id: str, location: Location,
                         years: int = 10, lang: str = "vi") -> dict:
    """S02 Counterfactual Time Machine — xác suất vượt ngưỡng suy từ analog
    ensemble: cùng cửa sổ lịch của N năm THẬT (ERA5) tại chính toạ độ này."""
    reqlang.set_lang(lang)
    result = timemachine.run(module_id, location.lat, location.lon,
                             years=max(3, min(years, 30)))
    if result is None:
        raise HTTPException(status_code=404, detail=_HAZARD_ONLY)
    return result


@app.post("/api/heatmap/{module_id}")
def heatmap_endpoint(module_id: str, location: Location,
                     radius_km: float = 8.0, side: int = 7) -> dict:
    """C06 Risk Heatmap — lưới rủi ro quanh thửa đất, chạy đúng mô hình cảnh báo
    trên từng ô. Cả lưới chỉ tốn 1–2 lượt gọi nhờ truy vấn đa toạ độ."""
    result = heatmap.build(module_id, location.lat, location.lon,
                           radius_km=radius_km, side=side)
    if result is None:
        raise HTTPException(status_code=404, detail=_HAZARD_ONLY)
    return result


@app.post("/api/heatmap/{module_id}/timeline")
def heatmap_timeline(module_id: str, location: Location,
                     radius_km: float = 8.0, side: int = 7) -> dict:
    """C02 + C06 — diễn tiến rủi ro theo NGÀY trên lưới, cả 4 kịch bản.

    Tốn đúng bằng một lượt bản đồ nhiệt: dữ liệu 7 ngày vốn đã được tải cho mọi
    ô rồi bị bỏ đi chỉ giữ đỉnh. Trả đủ để giao diện phát lại tại chỗ, không
    gọi mạng thêm lần nào khi người dùng kéo trượt ngày hay đổi kịch bản.
    """
    reg = region.classify(location.lat, location.lon)
    if not reg["serviceable"]:
        return {"available": False, "region": reg,
                "message": reg.get("note") or "Ngoài phạm vi phục vụ."}
    r = heatmap.timeline(module_id, location.lat, location.lon,
                         radius_km=radius_km, side=side)
    if r is None:
        raise HTTPException(status_code=404, detail=_HAZARD_ONLY)
    r["available"] = True
    return r


@app.post("/api/probability/{module_id}")
def probability_endpoint(module_id: str, location: Location) -> dict:
    """A3 — XÁC SUẤT vượt ngưỡng trong 7 ngày tới, từ tổ hợp dự báo vật lý.

    Chạy đúng chỉ số hiểm hoạ trên từng thành viên rồi đếm phân vị — xác suất
    THẬT, không bịa từ một con số điểm. Trả P10/P50/P90 + % khả năng vượt ngưỡng.
    """
    from app.services import probabilistic

    off = _off_site_dict(location.lat, location.lon)
    if off:
        return off
    return probabilistic.forecast(module_id, location.lat, location.lon)


@app.post("/api/anomaly")
def anomaly_endpoint(location: Location, years: int = 10, lang: str = "vi") -> dict:
    """C10 Anomaly — tuần tới có bất thường so với khí hậu nền cùng kỳ không."""
    reqlang.set_lang(lang)
    return anomaly.run(location.lat, location.lon, years=max(3, min(years, 30)))


@app.post("/api/timelapse/{module_id}")
def timelapse_endpoint(module_id: str, location: Location,
                       years: int = 10) -> dict:
    """C04 Time-Lapse — rủi ro của thửa này đã đổi thế nào qua các năm.

    Đây là time-lapse của RỦI RO KHÍ HẬU từ ERA5, không phải phát hiện thay đổi
    bề mặt trên ảnh vệ tinh (cái đó cần Sentinel).
    """
    result = timelapse.build(module_id, location.lat, location.lon, years=years)
    if result is None:
        raise HTTPException(status_code=404, detail=_HAZARD_ONLY)
    return result


@app.post("/api/design")
def design_endpoint(location: Location) -> dict:
    """U03 Design Studio — sinh phương án canh tác cụ thể cho thửa đất."""
    return design.generate(location)


class ContrastRequest(BaseModel):
    location: Location


@app.post("/api/contrast")
def contrast_endpoint(req: ContrastRequest, lang: str = "vi") -> dict:
    """Đối chứng: ngưỡng chung cả nước vs hiệu chuẩn theo chính thửa này.

    LÝ DO TỒN TẠI. Điểm mạnh nhất của sản phẩm là thứ không nhìn thấy được:
    những lần báo động giả ĐÃ KHÔNG xảy ra. Người dùng mở app chỉ thấy "hôm nay
    an toàn" — y hệt mọi phần mềm khác, nên không có cơ sở nào để tin cái này
    hơn cái kia. Endpoint này biến cái vô hình thành con số tại chính toạ độ họ
    vừa bấm.

    Không tốn thêm lượt gọi mạng: dùng lại phân bố 10 năm mà bước hiệu chuẩn
    trong lượt quét vừa rồi đã tải và cache.
    """
    reqlang.set_lang(lang)
    off = _off_site_dict(req.location.lat, req.location.lon)
    if off:
        return off
    out = []
    for mid in ("flood", "landslide", "drought", "wildfire"):
        c = calibration.contrast(mid, req.location.lat, req.location.lon)
        if c:
            out.append(c)
    if not out:
        return {"available": False,
                "message": reqlang.tr("Chưa tải được lịch sử 10 năm cho điểm này.",
                                      "Couldn't load the 10-year history for this point.")}
    return {"available": True, "modules": out}


class ImageryRequest(BaseModel):
    location: Location
    buffer_m: float = 1200.0


@app.post("/api/imagery")
def imagery_endpoint(req: ImageryRequest, lang: str = "vi") -> dict:
    """Ảnh vệ tinh THẬT của thửa đất — màu thật, sức sống cây, và đối chiếu năm ngoái.

    Thứ TerraTwin thiếu suốt từ đầu: người dùng chưa bao giờ NHÌN THẤY mảnh đất
    của mình, chỉ đọc câu văn kể về nó. Chữ "Twin" hứa một bản sao của vật thật.

    Trả về ĐƯỜNG DẪN ảnh chứ không tải ảnh qua đây — mỗi tấm nửa megabyte, đẩy
    qua máy chủ gói free là tự bóp cổ mình mà chẳng lợi gì, vì nguồn vốn công khai.
    """
    reqlang.set_lang(lang)
    off = _off_site_dict(req.location.lat, req.location.lon)
    if off:
        return off
    return imagery.plot_view(req.location.lat, req.location.lon,
                             buffer_m=max(150.0, min(req.buffer_m, 3000.0)))


@app.post("/api/future/{module_id}")
def future_endpoint(module_id: str, location: Location) -> dict:
    """S10 ③ — Ảnh 'tương lai': ảnh vệ tinh THẬT + lớp phủ DỰ PHÓNG theo kịch bản.

    Nền là ảnh thật có ngày chụp; lớp phủ là mô phỏng kịch bản (đã hiệu chuẩn +
    backtest), vẽ tách khỏi ảnh và ghi rõ 'dự phóng' — không có điểm ảnh nào do
    model tưởng tượng.
    """
    off = _off_site_dict(location.lat, location.lon)
    if off:
        return off
    return future.build(module_id, location.lat, location.lon)


@app.post("/api/passport")
def passport_endpoint(req: ContrastRequest, lang: str = "vi") -> dict:
    """Hồ sơ riêng của một thửa: địa hình tương đối + mười năm hiểm hoạ.

    Đây là câu trả lời cho "phần mềm này hơn app thời tiết ở chỗ nào". App thời
    tiết biết trời sắp mưa bao nhiêu; nó không biết thửa của bạn nằm cao hay
    trũng so với đất xung quanh, và không biết mười năm qua đã có bao nhiêu lần
    nước lên tới đây.
    """
    reqlang.set_lang(lang)
    off = _off_site_dict(req.location.lat, req.location.lon)
    if off:
        return off
    return passport.build(req.location.lat, req.location.lon)


@app.get("/api/passport/at")
def passport_at(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), lang: str = "vi") -> dict:
    """Cùng hồ sơ thửa nhưng bằng GET (v1.23.0, 15/12/2026) — để lớp đệm /c của trang web giữ sẵn bản gần nhất: người mở thửa
    đã có ai xem gần đây thấy NGAY cả khi máy chủ miễn phí đang ngủ (30–60 giây), rồi tự làm mới ngầm. Hồ sơ không phụ thuộc
    tài khoản (passport.build chỉ theo toạ độ) nên dùng chung đệm được."""
    reqlang.set_lang(lang)
    off = _off_site_dict(lat, lon)
    if off:
        return off
    return passport.build(lat, lon)


@app.get("/api/landcover")
def landcover_status() -> dict:
    """Trạng thái mô hình học sâu phân đoạn lớp phủ.

    Nói rõ đang thiếu gì và các lệnh để tự chạy — vì việc còn lại nằm ở máy có
    GPU, không nằm trong tay máy chủ này.
    """
    return landcover.status()


@app.post("/api/landchange")
def landchange_endpoint(location: Location, lang: str = "vi") -> dict:
    """Đất đã đổi khác sau 2021? Mô hình học sâu TerraTwin đọc ảnh Sentinel-2
    mới nhất tại thửa, so với ESA WorldCover 2021 (services/landchange.py)."""
    from app.services import landchange

    reqlang.set_lang(lang)
    return landchange.detect(location.lat, location.lon)


@app.get("/api/place")
def place_search(q: str = "") -> dict:
    """Tìm xã/huyện/tỉnh theo tên → toạ độ.

    Có endpoint này thì màn hình đầu mới hỏi được "ruộng của bạn ở đâu" bằng
    tiếng Việt, thay vì bắt người dùng tự mò trên bản đồ cả nước.
    """
    return place.search(q)


@app.get("/api/place/at")
def place_at(lat: float, lon: float) -> dict:
    """Tên nơi gần toạ độ (xã/phường, tỉnh sau sáp nhập — OpenStreetMap qua Photon) cho đầu sổ tay thửa. Lưu đệm 30 ngày."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, "Ngoài phạm vi Việt Nam.")
    return place.reverse(lat, lon)


@app.get("/api/price/at")
def price_at(lat: float, lon: float) -> dict:
    """v1.29.0 — giá RAO đất tham chiếu ở huyện chứa toạ độ (trung vị + khoảng giữa, theo cỡ đất) từ 153 291 tin đất thật
    6–9/2025 (services/price_ref.py). Bảng tĩnh trong kho — không gọi dịch vụ ngoài."""
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5):
        raise HTTPException(422, "Ngoài phạm vi Việt Nam.")
    from app.services import price_ref
    return price_ref.at(lat, lon)


@app.get("/api/model")
def model_card() -> dict:
    """Thẻ mô hình đã huấn luyện — công bố cả chỗ nó KHÔNG thắng.

    Bảng `comparison` giữ nguyên mọi mức báo động đã thử, kể cả mức mô hình chỉ
    hoà với cách cũ. Đưa ra hết là cách duy nhất để người đọc tự kiểm tra thay
    vì phải tin.
    """
    return anomaly_ml.model_card()


class AnomalyMlRequest(BaseModel):
    location: Location


@app.post("/api/anomaly-ml")
def anomaly_ml_endpoint(req: AnomalyMlRequest, lang: str = "vi") -> dict:
    """Chấm độ hiếm của TỔ HỢP điều kiện hôm nay, bằng mô hình đã huấn luyện.

    Đây là chỉ số ĐỐI CHIẾU. Nó không được phép nâng hay hạ mức rủi ro của
    module nào — vì trên 5 năm kiểm tra nó chỉ hoà với cách xét từng biến ở mức
    vận hành 2%.
    """
    reqlang.set_lang(lang)
    off = _off_site_dict(req.location.lat, req.location.lon)
    if off:
        return off
    r = anomaly_ml.score(req.location.lat, req.location.lon)
    if r is None:
        return {"available": False,
                "message": reqlang.tr(
                    "Chưa có mô hình hoặc không đủ dữ liệu lịch sử cho "
                    "điểm này. Huấn luyện: python -m app.ml.train",
                    "No trained model or not enough historical data for this "
                    "point yet. Train with: python -m app.ml.train")}
    return r


@app.get("/api/satellite")
def satellite_status() -> dict:
    """Ảnh vệ tinh đã nối chưa — và nếu chưa thì thiếu chính xác thứ gì."""
    s = sentinel.status()
    s["unlocks"] = ["pest", "yield", "carbon", "storm_damage", "illegal_build"]
    return s


class MrvRequest(BaseModel):
    location: Location
    project_name: str = ""
    # Hệ số sinh khối địa phương (tấn chất khô/ha) từ khảo sát ô mẫu. Có thì báo
    # cáo lên Tier 2; không có thì dùng mặc định IPCC Tier 1.
    agb_t_ha: float | None = None


@app.post("/api/mrv")
def mrv_endpoint(req: MrvRequest, lang: str = "vi") -> dict:
    """C07 — Báo cáo MRV carbon/ESG, có mã băm chống sửa."""
    reqlang.set_lang(lang)
    return mrv.build(req.location.lat, req.location.lon,
                     agb_t_ha=req.agb_t_ha, project_name=req.project_name)


class ProvenanceRequest(BaseModel):
    location: Location
    start: str
    end: str
    product: str = ""
    grower: str = ""


@app.post("/api/provenance")
def provenance_endpoint(req: ProvenanceRequest) -> dict:
    """SUP-12 — hồ sơ truy xuất: điều kiện môi trường THẬT suốt vụ, có mã băm."""
    from app.modules.group_d import provenance

    return provenance(req.location, req.start, req.end,
                      product=req.product, grower=req.grower)


@app.post("/api/mrv/verify")
def mrv_verify(report: dict) -> dict:
    """Kiểm tra một báo cáo MRV còn nguyên vẹn hay đã bị sửa sau khi lập."""
    return mrv.verify(report)


@app.post("/api/change-detect")
def change_detect_endpoint(location: Location, months: int = 24, lang: str = "vi") -> dict:
    """A7 — phát hiện mất tán cây bền vững trên chuỗi NDVI (BFAST/CUSUM rút
    gọn) — phân biệt được với dao động mùa vụ (vd lúa ba vụ), khác mrv.build()
    vốn chỉ so hai lát cắt (năm nay vs năm ngoái)."""
    reqlang.set_lang(lang)
    from app.services import change_detect

    return change_detect.detect(location.lat, location.lon, months=max(6, min(months, 36)))


@app.post("/api/auto-boundary")
def auto_boundary_endpoint(location: Location, buffer_m: float = 500.0, lang: str = "vi") -> dict:
    """A8 — tự vẽ ranh thửa bằng watershed trên độ dốc NDVI quanh điểm bấm
    (khung ~1km, ảnh Sentinel-2 gần nhất qua Planetary Computer)."""
    reqlang.set_lang(lang)
    from app.services import watershed

    r = watershed.extract_boundary(location.lat, location.lon, buffer_m=max(100.0, min(buffer_m, 1500.0)))
    # Kiểm A–Z lần 2 (22/11/2026): vẫn hỏng 2/2 lần ở thửa demo → THỬ NGHIỆM, không phải tính năng chính. Giao diện đã tắt
    # nút (MapView.AUTO_BOUNDARY_READY = false); ai gọi thẳng API cũng phải thấy rõ điều đó.
    r["experimental"] = True
    r["message"] = reqlang.tr("Thử nghiệm — ", "Experimental — ") + (r.get("message") or "")
    if not r.get("available"):
        # Kiểm A–Z 21/11/2026, P1-3: thửa demo Tuệ Tĩnh → "hit_safety_cap". Ảnh Sentinel-2 có ô 10 m; bờ ruộng đồng bằng
        # thường hẹp hơn một ô ảnh nên máy KHÔNG thấy được ranh — không vá thuật toán cho qua (hướng "chạm là có ranh"
        # đã trượt cổng kiểm), mà nói rõ vì sao và chỉ bước tiếp theo. Nút trên giao diện vẫn tắt (MapView).
        r["why"] = reqlang.tr("Ảnh vệ tinh Sentinel-2 có ô 10 m; bờ ruộng ở đồng bằng thường hẹp hơn một ô ảnh, nên máy không thấy "
                      "được ranh thửa nhỏ.",
                      "Sentinel-2 imagery has 10 m pixels; field banks in the delta are usually narrower than one pixel, "
                      "so small plot edges can't be seen.")
        r["next_steps"] = [
            reqlang.tr("Vẽ tay: chạm lần lượt từng góc thửa trên bản đồ — từ 3 điểm trở lên là có diện tích.",
               "Draw by hand: tap each corner of the plot on the map — 3 or more points give an area."),
            reqlang.tr("Bấm \"Phân tích điểm/vùng đã chấm\" để phân tích đúng vùng vừa vẽ.",
               "Tap \"Analyze marked point/area\" to analyze exactly the area you drew."),
            reqlang.tr("Ở hiện trường: dùng \"Đi bộ quanh vườn (GPS)\" ở trang /eudr — đi quanh bờ thửa, điện thoại ghi toạ độ.",
               "On site: use \"Walk the boundary (GPS)\" on the /eudr page — walk the plot's edge while the phone records points."),
        ]
    return r


@app.post("/api/report/sign")
def report_sign(facts: dict) -> dict:
    """A9/G1 — ký tờ trình rủi ro (băm SHA-256 + dấu thời gian) để ngân hàng /
    bảo hiểm / người mua tự kiểm bản in không bị sửa."""
    from app.services import report

    return report.sign(facts)


@app.post("/api/report/verify")
def report_verify(signed: dict) -> dict:
    """Kiểm một tờ trình đã ký còn nguyên vẹn hay đã bị sửa sau khi lập."""
    from app.services import report

    return report.verify(signed)


@app.post("/api/genome")
def genome_endpoint(location: Location, k: int = 5, lang: str = "vi") -> dict:
    """S04 Twin Genome — tìm những vùng có 'bộ gen' đất đai giống thửa của bạn.

    Lần gọi đầu tiên phải dựng lưới tham chiếu toàn quốc (~1–2 phút); sau đó
    lấy từ cache 30 ngày. Gọi trước /api/genome/warm để dựng sẵn.
    """
    reqlang.set_lang(lang)
    return genome.find_twins(location.lat, location.lon, k=k)


@jobs_db.register("genome_warm")
def _genome_warm_handler(args: dict) -> dict:
    """Đ10 — hàm xử lý thật của việc 'genome_warm', tra được từ registry bằng
    kind lúc worker chạy (xem jobs_db.py) — KHÔNG lưu closure xuống database,
    chỉ lưu `args` (JSON), registry tra ra hàm này bằng chuỗi 'genome_warm'."""
    ref = genome.build_reference(force=bool(args.get("force", False)))
    return {k: v for k, v in ref.items() if k != "cells"}


@app.post("/api/genome/warm")
def genome_warm(force: bool = False, background: bool = True) -> dict:
    """Dựng sẵn lưới tham chiếu để lần hỏi đầu của người dùng không phải chờ.

    Mặc định chạy NỀN và trả ngay mã việc. Dựng lưới mất 1–2 phút, mà Render và
    phần lớn proxy cắt kết nối trước đó — người dùng thấy lỗi trong khi máy chủ
    vẫn đang chạy đúng. Đặt background=false nếu muốn chờ tại chỗ (dùng cho
    script triển khai, không dùng cho trình duyệt).

    Đ10 — hàng đợi BỀN (bảng jobs, không còn RAM): sống qua restart, và an
    toàn nếu sau này chạy nhiều worker cùng lúc (SELECT...FOR UPDATE SKIP
    LOCKED, xem services/jobs_db.py).
    """
    if not background:
        ref = genome.build_reference(force=force)
        return {k: v for k, v in ref.items() if k != "cells"}

    from app.db import SessionLocal
    db = SessionLocal()
    try:
        job_id = jobs_db.submit(db, "genome_warm", {"force": force},
                                "Dựng lưới bộ gen toàn quốc")
    finally:
        db.close()
    return {"job_id": job_id, "state": "queued",
            "poll": f"/api/jobs/{job_id}",
            "message": ("Đang dựng lưới ở chế độ nền (1–2 phút). Hỏi lại "
                        "/api/jobs/{id} để lấy kết quả.")}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    """Trạng thái một việc chạy nền — đọc từ bảng jobs BỀN (Đ10), sống qua
    restart máy chủ."""
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        st = jobs_db.status(db, job_id)
    finally:
        db.close()
    if st is None:
        raise HTTPException(
            status_code=404,
            detail="Không có việc nào mang mã này — có thể đã dọn quá 30 phút sau khi xong.")
    if st.get("kind") in ("radar_run", "radar_sweep_all"):
        # Kết quả rà soát chứa cảnh báo trên thửa CỦA MỘT NGƯỜI (hoặc tổng hợp
        # mọi người) — endpoint này không đăng nhập, nên chỉ lộ trạng thái.
        # Chi tiết ở GET /api/radar/run/{id} (kiểm chủ sở hữu) và
        # /api/radar/sweep-all/{id} (khoá cron hoặc admin).
        return {k: st[k] for k in ("id", "kind", "state") if k in st}
    return st


@app.get("/api/jobs")
def jobs_overview() -> dict:
    """Sức khoẻ hàng đợi và trần gọi ra ngoài.

    Gộp hai tầng: jobs.stats() (bể luồng/gộp việc trùng trong tiến trình,
    KHÔNG đổi ở Đ10) + jobs_db.stats() (hàng đợi việc dài BỀN, bảng jobs)."""
    from app.db import SessionLocal
    out = jobs.stats()
    db = SessionLocal()
    try:
        out["persistent_queue"] = jobs_db.stats(db)
        out["persistent_queue"]["poll_interval_s"] = _JOBS_POLL_INTERVAL_S
    finally:
        db.close()
    return out


class AskRequest(BaseModel):
    question: str
    location: Location
    module_id: str = "flood"


@app.post("/api/ask")
def ask_endpoint(req: AskRequest, lang: str = "vi") -> dict:
    """C03 What-If NLP — hỏi bằng lời, chạy mô phỏng thật.

    Câu hỏi chỉ dùng để CHỌN THAM SỐ; con số do mô hình vật lý tính.
    """
    reqlang.set_lang(lang)
    return whatif_nlp.ask(req.question, req.location.lat, req.location.lon,
                          req.module_id)


@app.post("/api/asr")
async def asr_transcribe(request: Request, lang: str = "vi", user: User | None = Depends(auth.optional_user)) -> dict:
    """Micro DỰ PHÒNG cho trình duyệt không có Web Speech API (trình duyệt trong Zalo/Facebook, Firefox): thân yêu cầu là
    đoạn âm thanh thô (audio/webm, audio/mp4…). Chuyển cho Whisper của nhà cung cấp LLM, trả chữ; không lưu gì (services/asr.py)."""
    from fastapi.concurrency import run_in_threadpool
    from app.routes_eudr import enforce_quota
    from app.services import asr
    from app.services.reqlang import set_lang, tr
    set_lang(lang)
    if not asr.available():
        raise HTTPException(503, tr("Máy chủ chưa bật nhận giọng nói dự phòng.", "Server-side speech recognition is not enabled."))
    enforce_quota("asr", request, user)
    audio = await request.body()
    try:
        text = await run_in_threadpool(asr.transcribe, audio, request.headers.get("content-type", ""), lang)
    except asr.AsrError as e:
        raise HTTPException(e.status, tr(e.vi, e.en)) from None
    return {"text": text, "model": asr.model()}


@app.get("/api/llm")
def llm_status() -> dict:
    """Cấu hình LLM hiện tại (không bao giờ trả về khóa). asr: micro dự phòng có bật không (services/asr.py) — trang gọi
    khi trình duyệt không tự nhận giọng nói, để quyết định có hiện nút micro hay không."""
    from app.services import asr
    return {**llm.info(), "asr": asr.available()}


@app.get("/api/guard/stats")
def guard_stats() -> dict:
    """A2 — rào chắn con số đã chặn bao nhiêu lần LLM bịa số.

    Công khai và công bố như sổ điểm: cơ chế chống bịa số CÓ chạy hay không thì
    đo được, không phải một dòng hứa trong prompt.
    """
    from app.services import ai_guard, guard

    return {**guard.stats(), "input_guard": ai_guard.stats()}   # 25/11/2026: rào chắn ĐẦU VÀO (dữ liệu cá nhân, chèn lệnh)


@app.post("/api/copilot", response_model=CopilotAnswer)
def copilot_endpoint(req: CopilotRequest, lang: str = "vi") -> CopilotAnswer:
    reqlang.set_lang(lang)
    return copilot.answer(req.question, req.location)


@app.get("/api/climate2050")
def climate2050_endpoint(lat: float, lon: float, request: Request, lang: str = "vi",
                         user: User | None = Depends(auth.optional_user)) -> dict:
    """Khí hậu 2050 của vùng quanh thửa (CMIP6 HighResMIP, 3 mô hình, delta so với 1995–2014) + nước biển dâng nếu ven
    biển và thấp. Xem services/climate_2050.py. Vùng chưa có trong nhớ đệm mới tính hạn mức (mỗi vùng mới ~450 lượt
    Open-Meteo)."""
    from app.services import cache_store, climate_2050, quota, plans
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, reqlang.tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Viet Nam."))
    key = cache_store.make_key("climate2050", climate_2050._CACHE_V, climate_2050.snap(lat), climate_2050.snap(lon))
    if cache_store.get(key) is None:
        who = f"u{user.id}" if user else f"ip{_client_ip(request)}"
        wait = quota.take("climate", who, user is not None, plans.mult_for(user))
        if wait is not None:
            raise HTTPException(429, reqlang.tr("Đã hết lượt tính khí hậu 2050 cho vùng mới trong giờ này — thử lại sau.",
                                                "The 2050-climate quota for new regions this hour is used up — try later."),
                                headers={"Retry-After": str(wait)})
    return climate_2050.assess(lat, lon)


@app.get("/api/system/inventory")
def system_inventory() -> dict:
    """Kiểm kê hệ thống (9/12/2026) — số liệu SỐNG cho trang /he-thong: số đường API, công cụ MCP, bài kiểm thử, cảnh radar
    đã đọc, hồ sơ ký số… Chỉ số tổng, không dữ liệu riêng. Lưu 10 phút (đếm bảng tốn truy vấn)."""
    from app.db import SessionLocal
    from app.services import cache_store, system_inventory as si

    def _compute() -> dict:
        # Phiên CSDL RIÊNG: swr có thể chạy lại ở luồng nền SAU khi request đóng phiên của nó (rà mã PR #80).
        with SessionLocal() as s:
            return si.build(s)
    # Kiểm Chrome 14/12/2026: /he-thong ghi "Phiên bản 1.19.0" gần một giờ sau khi 1.20.0 lên — bản lưu trong CSDL sống qua
    # các lần triển khai. Khoá kèm phiên bản + commit (bản mới → tính lại), và phiên bản / commit luôn lấy lúc chạy.
    from app.version import APP_VERSION
    commit = (os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or "")[:7] or None
    data, state = cache_store.swr(f"system-inventory:v3:{APP_VERSION}:{commit}", _compute, fresh_s=600, stale_s=3600)
    return {**(data or {}), "version": APP_VERSION, "commit": commit, "cache_state": state}


@app.get("/api/tech-map")
def tech_map() -> dict:
    """Bản đồ công nghệ (26/11/2026): đủ 413 mục trong danh sách nâng cấp của chủ dự án — mục nào đang dùng ở đâu trong
    TerraTwin, mục nào có sẵn trong nền tảng, mục nào không dùng và vì sao. Đọc thẳng data/tech_map.json."""
    import json as _json
    from pathlib import Path as _P
    return _json.loads((_P(__file__).resolve().parents[1] / "data" / "tech_map.json").read_text(encoding="utf-8"))


@app.get("/api/admin/ops-metrics")
def admin_ops_metrics(minutes: int = 180, user=Depends(auth.require_admin)) -> dict:
    """Bảng giám sát vận hành ở /admin (29/11/2026): lượt gọi, lỗi 5xx, độ trễ p50/p95 theo phút + route nhiều/chậm nhất.
    Thay Grafana (0 đồng); cùng nguồn số với /metrics Prometheus."""
    from app.services import metrics
    return metrics.ops_summary(minutes)


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics(authorization: str | None = Header(default=None), x_cron_key: str | None = Header(default=None),
                       db: Session = Depends(get_session)):
    """Số đo vận hành định dạng Prometheus (26/11/2026). Cần X-Cron-Key hoặc JWT admin — số đo vận hành không công khai."""
    from fastapi.responses import PlainTextResponse
    from app.routes_data import _require_cron_or_admin
    from app.services import metrics
    _require_cron_or_admin(authorization, x_cron_key, db)
    return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4; charset=utf-8")


@app.get("/api/high-ground")
def high_ground_endpoint(lat: float, lon: float, rise: float = 3.0, lang: str = "vi") -> dict:
    """Chỗ cao gần nhất quanh thửa (Dijkstra trên lưới độ cao 25×25, ±1,5 km; tránh vùng thấp hơn thửa) — xem
    services/high_ground.py. Địa hình không đổi nên nhớ đệm 90 ngày; mỗi thửa mới 7 lượt gọi độ cao."""
    from app.services import high_ground
    reqlang.set_lang(lang)
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise HTTPException(422, reqlang.tr("Toạ độ ngoài Việt Nam.", "Coordinates outside Viet Nam."))
    return high_ground.find(lat, lon, rise)


@app.get("/api/backtest")
def backtest_list(lang: str = "vi") -> list[dict]:
    """Danh sách sự kiện thiên tai lịch sử THẬT để kiểm chứng 'biết trước'."""
    reqlang.set_lang(lang)
    return backtest.list_events()


@app.get("/api/backtest/{event_id}")
def backtest_run(event_id: str, lang: str = "vi") -> dict:
    reqlang.set_lang(lang)
    result = backtest.run_event(event_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Không có sự kiện '{event_id}'")
    return result
