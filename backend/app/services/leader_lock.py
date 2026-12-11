"""KHOÁ PHÂN TÁN CHO VIỆC ĐỊNH KỲ (11/12/2026) — khi chạy nhiều bản sao máy chủ (Kubernetes tự giãn HPA, gói triển khai tại chỗ
deploy/helm), mỗi bản sao đều có vòng rà soát radar và vòng thử lại; không khoá thì N bản sao quét N lần, gọi nguồn ngoài N lần.

PostgreSQL: khoá tư vấn cấp phiên `pg_try_advisory_lock(k)` trên MỘT kết nối giữ suốt việc — bản sao nào lấy được thì chạy, bản
khác bỏ lượt này (không chờ). Tiến trình chết → kết nối đóng → PostgreSQL tự nhả khoá (không có khoá mồ côi như khoá ghi trong
bảng). Đây là bản "Redlock" dựa trên CSDL sẵn có — không cần Redis.
SQLite (một máy, một tiến trình — docker compose, máy phát triển): khoá trong tiến trình (threading.Lock) đủ.

Hàng đợi việc dài vẫn dùng SELECT … FOR UPDATE SKIP LOCKED (services/jobs_db.py) — khoá này chỉ cho việc định kỳ.
"""
from __future__ import annotations

import hashlib
import threading
from contextlib import contextmanager
from typing import Iterator

_local: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def key(name: str) -> int:
    """Khoá 64 bit có dấu, ổn định giữa các tiến trình (không dùng hash() của Python — đổi theo tiến trình)."""
    return int.from_bytes(hashlib.sha256(f"terratwin:{name}".encode()).digest()[:8], "big", signed=True)


@contextmanager
def lead(name: str, engine=None) -> Iterator[bool]:
    """`with lead("radar-sweep") as ok: if ok: …` — ok=False khi bản sao khác đang giữ khoá (bỏ lượt, không chờ)."""
    if engine is None:
        from app.db import engine as _e
        engine = _e
    if engine.dialect.name == "postgresql":
        from sqlalchemy import text
        conn = engine.connect()
        try:
            ok = bool(conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key(name)}).scalar())
            try:
                yield ok
            finally:
                if ok:
                    conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key(name)})
        finally:
            conn.close()
        return
    with _guard:
        lk = _local.setdefault(name, threading.Lock())
    ok = lk.acquire(blocking=False)
    try:
        yield ok
    finally:
        if ok:
            lk.release()
