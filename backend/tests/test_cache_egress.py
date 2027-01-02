"""Giảm lưu lượng ra khỏi Neon (17/11/2026): cache_store nén khối lớn khi ghi và nhớ đệm trong tiến trình khi đọc.
Tháng 11 dự án Neon hết 5 GB truyền dữ liệu miễn phí vào ngày 16 — mỗi lượt mở thửa kéo lại nguyên khối JSON từ CSDL."""
from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db as dbmod
from app.db import KVCache
from app.services import cache_store


def _db(monkeypatch):
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    KVCache.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, future=True)
    calls = {"n": 0}

    def counted():
        calls["n"] += 1
        return Session()

    monkeypatch.setattr(dbmod, "SessionLocal", counted)
    return Session, calls


def _raw(Session, key):
    with Session() as s:
        return s.get(KVCache, key).value


BIG = {"days": [{"date": f"2024-{m:02d}-{d:02d}", "precip": 1.5, "et0": 3.2, "ghi_chú": "mưa"}
                for m in range(1, 13) for d in range(1, 29)]}


def test_nen_khoi_lon_va_doc_lai_dung(monkeypatch):
    Session, _ = _db(monkeypatch)
    cache_store.put("realdata:a", BIG, ttl_seconds=100)
    raw = _raw(Session, "realdata:a")
    assert raw.startswith("z1:") and len(raw) * 2 < len(json.dumps(BIG, ensure_ascii=False))
    cache_store.memo_clear()                                   # buộc đọc lại từ CSDL, giải nén
    assert cache_store.get("realdata:a") == BIG


def test_khoi_nho_khong_nen_va_gia_tri_cu_van_doc_duoc(monkeypatch):
    Session, _ = _db(monkeypatch)
    cache_store.put("k:nho", [1, 2, 3], ttl_seconds=100)
    assert _raw(Session, "k:nho") == "[1, 2, 3]"
    with Session() as s:                                       # dòng ghi trước bản vá: JSON thường, không nén
        s.add(KVCache(key="k:cu", value=json.dumps(BIG), expires_at=cache_store._now() + timedelta(hours=1)))
        s.commit()
    assert cache_store.get("k:cu") == BIG


def test_doc_lai_khong_hoi_csdl_va_tra_ban_moi(monkeypatch):
    _, calls = _db(monkeypatch)
    cache_store.put("water:x", {"events": [1]}, ttl_seconds=100)
    n = calls["n"]
    a = cache_store.get("water:x")
    a["events"].append(99)                                     # nơi gọi sửa dict trả về…
    b = cache_store.get("water:x")
    assert calls["n"] == n and b == {"events": [1]}            # …không hỏi CSDL, không nhận bản đã bị sửa


def test_xoa_va_xoa_nhom_bo_ca_nho_dem(monkeypatch):
    _db(monkeypatch)
    cache_store.put("p:1", 1, ttl_seconds=100)
    cache_store.put("p:2", 2, ttl_seconds=100)
    cache_store.put("q:1", 3, ttl_seconds=100)
    cache_store.delete("p:1")
    assert cache_store.get("p:1") is None
    assert cache_store.clear_prefix("p") == 1
    assert cache_store.get("p:2") is None and cache_store.get("q:1") == 3


def test_het_han_thi_khong_tra_tu_nho_dem(monkeypatch):
    _db(monkeypatch)
    cache_store.put("t:1", "x", ttl_seconds=100)
    assert cache_store.get("t:1") == "x"
    later = cache_store._now() + timedelta(seconds=200)
    monkeypatch.setattr(cache_store, "_now", lambda: later)
    assert cache_store.get("t:1") is None


def test_doi_csdl_thi_bo_nho_dem(monkeypatch):
    _db(monkeypatch)
    cache_store.put("d:1", "csdl-1", ttl_seconds=100)
    assert cache_store.get("d:1") == "csdl-1"
    _db(monkeypatch)                                           # CSDL khác (test khác, hay đổi CSDL lúc chạy)
    assert cache_store.get("d:1") is None


def test_nho_dem_co_tran_byte(monkeypatch):
    _, calls = _db(monkeypatch)
    monkeypatch.setattr(cache_store, "_MEMO_MAX", 4000)
    for i in range(10):
        cache_store.put(f"b:{i}", "x" * 500, ttl_seconds=100)
    assert cache_store._memo_size <= 4000 and "b:0" not in cache_store._MEMO and "b:9" in cache_store._MEMO
    n = calls["n"]
    assert cache_store.get("b:0") == "x" * 500 and calls["n"] == n + 1   # bị đẩy khỏi nhớ đệm thì đọc lại CSDL


# ---- v1.73.0 — đo Neon 2/1/2027: 0,51 GB / ~1,5 ngày; khối osm 332 KB (tới 8,5 MB) bị kéo lại mỗi lần vì không nhớ trong RAM ----

def test_ghi_de_bang_upsert_khong_doc_gia_tri_cu(monkeypatch):
    Session, _ = _db(monkeypatch)
    cache_store.memo_clear()
    cache_store.put("k:1", {"v": 1}, ttl_seconds=60)
    cache_store.put("k:1", {"v": 2}, ttl_seconds=60)           # ghi đè — không lỗi trùng khoá
    cache_store.memo_clear()
    assert cache_store.get("k:1") == {"v": 2}
    assert cache_store.size() == 1                              # đếm bằng COUNT, không kéo mọi khoá về


def test_khoi_lon_van_duoc_nho_trong_ram(monkeypatch):
    Session, calls = _db(monkeypatch)
    monkeypatch.setattr(cache_store, "_MEMO_MAX", 1_000_000)
    cache_store.memo_clear()
    big = {"x": "a" * 400_000}                                  # 0,4 MB: > 1/4 (trước bị bỏ) nhưng < 1/2 bộ nhớ → nay được nhớ
    cache_store.put("big:1", big, ttl_seconds=60)
    cache_store.memo_clear()
    assert cache_store.get("big:1") == big                      # lần 1 đọc CSDL
    n = calls["n"]
    assert cache_store.get("big:1") == big                      # lần 2 từ RAM — không mở phiên CSDL
    assert calls["n"] == n


def test_osm_chi_luu_phan_dung_toi():
    from app.services import osm
    raw = {"version": 0.6, "generator": "Overpass", "osm3s": {"copyright": "x" * 200},
           "elements": [{"type": "way", "id": 123, "nodes": list(range(50)), "tags": {"highway": "primary"},
                         "bounds": {"minlat": 20.1234567, "minlon": 106.1, "maxlat": 20.2, "maxlon": 106.2},
                         "geometry": [{"lat": 20.123456789, "lon": 106.987654321}, {"lat": 20.2, "lon": 106.3}],
                         "timestamp": "2026-01-01", "version": 7},
                        {"type": "node", "id": 9, "lat": 20.5555555555, "lon": 106.1111111111, "tags": {"amenity": "school"}},
                        {"type": "way", "id": 5, "center": {"lat": 20.33333333, "lon": 106.44444444}, "tags": {"building": "yes"}}]}
    s = osm.slim(raw)
    assert set(s) == {"elements"}
    w = s["elements"][0]
    assert "id" not in w and "nodes" not in w and "timestamp" not in w and "version" not in w
    assert w["geometry"][0] == {"lat": 20.123457, "lon": 106.987654} and w["bounds"]["minlat"] == 20.123457
    assert s["elements"][1]["lat"] == 20.555556 and s["elements"][1]["tags"] == {"amenity": "school"}
    assert s["elements"][2]["center"] == {"lat": 20.333333, "lon": 106.444444}
    assert len(json.dumps(s)) < len(json.dumps(raw)) / 2
    assert osm.slim(None) is None
