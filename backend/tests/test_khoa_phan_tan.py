"""Khoá phân tán cho việc định kỳ (services/leader_lock.py, 11/12/2026): một bản sao giữ khoá thì bản khác bỏ lượt; nhả khoá
xong lấy lại được; khoá 64 bit ổn định giữa các tiến trình. Trên CI PostgreSQL kiểm thật hai kết nối tranh một khoá tư vấn."""
import threading

import pytest

from app.services import leader_lock as ll


def test_khoa_on_dinh_va_khac_nhau():
    assert ll.key("radar-sweep") == ll.key("radar-sweep") != ll.key("radar-retry")
    assert -(2 ** 63) <= ll.key("x") < 2 ** 63


def test_ban_sao_thu_hai_bo_luot_roi_lay_lai_duoc():
    from app.db import engine
    with ll.lead("test-lock", engine) as a:
        assert a is True
        got = {}
        t = threading.Thread(target=lambda: got.setdefault("b", ll.lead("test-lock", engine).__enter__()))
        if engine.dialect.name == "postgresql":
            with ll.lead("test-lock", engine) as b:          # kết nối thứ hai, cùng khoá tư vấn
                assert b is False
        else:
            t.start()
            t.join()
            assert got["b"] is False
    with ll.lead("test-lock", engine) as c:                  # đã nhả → lấy lại được
        assert c is True


def test_khoa_khac_ten_khong_chan_nhau():
    with ll.lead("lock-a") as a, ll.lead("lock-b") as b:
        assert a and b


@pytest.mark.skipif("postgresql" not in __import__("app.db", fromlist=["engine"]).engine.dialect.name, reason="chỉ PostgreSQL")
def test_postgres_nha_khoa_khi_ket_noi_dong():
    from sqlalchemy import text
    from app.db import engine
    k = ll.key("test-orphan")
    conn = engine.connect()
    assert conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": k}).scalar()
    conn.close()                                              # trả về pool; khoá cấp phiên vẫn giữ cho tới khi phiên kết thúc
    conn.invalidate() if not conn.closed else None
    engine.dispose()                                          # đóng hẳn phiên → PostgreSQL nhả khoá
    with ll.lead("test-orphan", engine) as ok:
        assert ok
