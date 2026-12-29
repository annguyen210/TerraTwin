"""v1.61.1 — đọc radar hàng loạt đi làn riêng: việc ngắn (EUDR, canh đất) luôn còn lượt Planetary Computer."""
from __future__ import annotations

import threading
import time

from app.services import jobs, mpc, water_history


def test_lan_hang_loat_chua_luot_cho_viec_ngan():
    assert jobs._PC_BULK_LIMIT + jobs._PC_OPT_LIMIT <= jobs._PC_LIMIT - 2      # luôn còn lượt CHẮC CHẮN cho lượt gọi trực tiếp
    assert water_history.S1_WORKERS <= jobs._PC_BULK_LIMIT        # luồng radar không xếp hàng chờ làn của chính nó
    held, release = [], threading.Event()

    def bulk_scene():                                             # một cảnh radar đang đọc: giữ làn hàng loạt + một lượt PC
        with jobs.upstream("pc-bulk") as a, jobs.upstream("pc") as b:
            held.append(a and b)
            release.wait(5)
    ts = [threading.Thread(target=bulk_scene) for _ in range(jobs._PC_BULK_LIMIT + 3)]   # nhiều hơn làn: phần thừa phải CHỜ
    for t in ts:
        t.start()
    time.sleep(0.3)
    try:
        assert len(held) == jobs._PC_BULK_LIMIT
        t0 = time.monotonic()
        with jobs.upstream("pc") as ok:                           # lượt gọi ngắn của EUDR vào ngay, không chờ 30 s
            assert ok and time.monotonic() - t0 < 0.5
    finally:
        release.set()
        for t in ts:
            t.join()
    assert all(held) and len(held) == jobs._PC_BULK_LIMIT + 3


def test_canh_radar_di_lan_hang_loat(monkeypatch):
    seen = []
    monkeypatch.setattr(water_history.cache_store, "get", lambda k: None)
    monkeypatch.setattr(water_history.cache_store, "put", lambda *a, **k: None)

    def fake_call(url, payload=None, timeout=60.0):
        seen.append(jobs._upstream_pc_bulk._value)               # đang giữ làn hàng loạt → còn ít hơn trần
        return None
    monkeypatch.setattr(mpc, "_call", fake_call)
    assert water_history._scene_status("S1A_X", [106.0, 10.0, 106.01, 10.01]) == ("error", None)
    assert seen == [jobs._PC_BULK_LIMIT - 1]


def test_luot_long_trong_lan_hang_loat_cho_lau_hon():
    assert jobs.upstream("pc")._wait == 30.0
    with jobs.upstream("pc-bulk"):
        assert jobs.upstream("pc")._wait == jobs._BULK_WAIT
    assert jobs.upstream("pc")._wait == 30.0                      # ra khỏi làn → trở về 30 s


def test_hai_vong_viec_nen_khong_gianh_trung(tmp_path):
    """SQLite, nhiều luồng cùng giành: mỗi việc đúng MỘT lần."""
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db import Base
    from app.services import jobs_db
    eng = create_engine(f"sqlite:///{tmp_path / 'j.db'}", connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(eng)
    S = sessionmaker(bind=eng)
    with S() as s:
        ids = [jobs_db.submit(s, "x", {}) for _ in range(40)]

    def grab(_):
        got = []
        with S() as s:
            while True:
                j = jobs_db.claim_next(s)
                if j is None:
                    break
                got.append(j.id)
        return got
    with ThreadPoolExecutor(4) as ex:
        out = [i for g in ex.map(grab, range(4)) for i in g]
    assert sorted(out) == sorted(ids)
