"""KIỂM KÊ HỆ THỐNG — số liệu SỐNG của phần phía sau cho trang /he-thong (9/12/2026).

Vì sao: chủ dự án thấy giao diện "trống, như trang tin" dù phía sau có hàng trăm đường API, mô hình đã kiểm định, radar vệ
tinh, sổ ký số. Trang /he-thong cho người xem (giám khảo, ngân hàng) thấy phần đó bằng SỐ ĐẾM THẬT lúc mở trang.

Chỉ số TỔNG, không lộ dữ liệu riêng: không email, không toạ độ, không tên thửa; không đếm số tài khoản. Mọi con số đếm từ
CSDL / bộ nhớ đệm / danh sách đường đi của ứng dụng — không ghi tay. Lưu 10 phút (cache_store.swr) vì đếm bảng tốn truy vấn.
"""
from __future__ import annotations

import logging
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

_TESTS = Path(__file__).resolve().parents[2] / "tests"


_METHODS = ("get", "post", "put", "patch", "delete")


def api_routes() -> dict:
    """Đường API thật của ứng dụng, đếm từ tài liệu OpenAPI của CHÍNH ứng dụng (cùng nguồn với /docs), nhóm theo đoạn đầu sau
    /api/. Không đếm app.routes: bản FastAPI này gói router con thành _IncludedRouter nên đếm trực tiếp sót ~4/5 số đường."""
    from app.main import app
    groups: Counter = Counter()
    n = 0
    for p, ops in app.openapi().get("paths", {}).items():
        if not (p.startswith("/api/") or p == "/mcp"):
            continue
        k = sum(1 for m in ops if m in _METHODS)
        n += k
        groups["mcp" if p == "/mcp" else p.split("/")[2]] += k
    return {"endpoints": n, "groups": len(groups), "top_groups": groups.most_common(12)}


def test_count() -> int | None:
    """Số hàm kiểm thử tự động của backend (đếm `def test_` trong tests/). None nếu bản chạy không mang thư mục tests."""
    if not _TESTS.is_dir():
        return None
    n = 0
    for f in _TESTS.glob("test_*.py"):
        try:
            n += len(re.findall(r"^\s*(?:async\s+)?def test_", f.read_text(encoding="utf-8"), re.M))
        except OSError:
            continue
    return n


_log = logging.getLogger("terratwin.inventory")


def _count(db: Session, model, *where) -> int | None:
    """Số dòng; None (không phải 0) khi truy vấn lỗi — trang hiện "—" thay vì một số 0 giả (rà mã PR #80)."""
    try:
        q = select(func.count()).select_from(model)
        for w in where:
            q = q.where(w)
        return int(db.execute(q).scalar() or 0)
    except Exception:  # noqa: BLE001
        _log.warning("kiểm kê: đếm %s lỗi", getattr(model, "__tablename__", model), exc_info=True)
        db.rollback()
        return None


def _cache_prefix(db: Session, prefix: str) -> int | None:
    """Mục bộ nhớ đệm CÒN HẠN theo nhóm (rà mã PR #80: mục hết hạn chưa bị xoá không được tính)."""
    from app.db import KVCache
    return _count(db, KVCache, KVCache.key.like(f"{prefix}:%"), KVCache.expires_at > datetime.utcnow())


def build(db: Session) -> dict:
    """Chỉ những số trang /he-thong HIỂN THỊ (rà mã PR #80: không trả số đếm nội bộ khác như lô hàng nháp, bộ sàng lọc)."""
    from app.db import Dossier, KVCache
    from app.routes_mcp import TOOLS
    from app.services import flood_reports
    from app.version import APP_VERSION
    try:
        n_reports = len(flood_reports.registry())
    except Exception:  # noqa: BLE001
        n_reports = None
    return {
        "version": APP_VERSION,
        "commit": (os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or "")[:7] or None,
        "api": api_routes(),
        "mcp_tools": len(TOOLS),
        "tests_backend": test_count(),
        "radar": {
            "scenes_read": _cache_prefix(db, "s1vv"),        # lượt đọc số đo cảnh Sentinel-1 cho một khung đo, còn hạn (400 ngày)
            "histories": _cache_prefix(db, "water"),         # lịch sử nước theo VỊ TRÍ đã dựng, còn hạn (không chỉ thửa đã lưu)
        },
        "cache_entries": _count(db, KVCache, KVCache.expires_at > datetime.utcnow()),
        "records": {
            "dossiers": _count(db, Dossier),                 # hồ sơ ký số — sổ minh bạch vốn công khai
            "flood_reports": n_reports,
        },
    }
