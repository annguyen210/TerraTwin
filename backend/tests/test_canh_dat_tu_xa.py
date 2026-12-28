"""v1.49.0 — Canh đất từ xa: đổi khác của thửa so PHÂN VỊ với đất quanh (AlphaEarth), Sentinel-2 cùng kỳ năm trước."""
from __future__ import annotations

from datetime import date

import numpy as np

from app.services import aef, land_change as lc, reqlang

_REAL_ASSESS = lc.assess          # lấy lúc nạp tệp — conftest thay lc.assess bằng bản giả cho mọi test
H = W = 41


def _grids(change_year=None, whole_area=False):
    rng = np.random.default_rng(0)
    base = rng.integers(-90, 90, size=(64, H, W)).astype("<i1")
    other = rng.integers(-90, 90, size=(64, H, W)).astype("<i1")

    def grid(lat0, lon0, lat1, lon1, year):
        g = base.copy()
        if change_year and year >= change_year:
            if whole_area:
                g = other.copy()
            else:
                g[:, 17:24, 17:24] = other[:, 17:24, 17:24]     # chỉ ô thửa ở giữa đổi
        g = g + (rng.integers(-2, 3, size=g.shape)).astype("<i1")   # nhiễu nhỏ mỗi năm
        return g, (0, 0, 0, 0)
    return grid


def test_bat_dung_nam_thua_doi_khac(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(aef, "grid", _grids(2023))
    y = lc.yearly(10.0, 106.0)
    assert y["top"]["year"] == 2023 and y["top"]["unusual"] and y["n_unusual"] == 1


def test_ca_vung_cung_doi_thi_khong_bao(monkeypatch):
    monkeypatch.setattr(aef, "grid", _grids(2023, whole_area=True))
    y = lc.yearly(10.0, 106.0)
    assert y["n_unusual"] == 0                    # cả vùng đổi (khác cảm biến / mùa vụ) → thửa không bị gọi bất thường


def _series(v):
    return [{"mean": v, "coverage_pct": 90}, {"mean": v, "coverage_pct": 80}]


def test_gan_day_xay_dung(monkeypatch):
    from app.services import mpc
    reqlang.set_lang("vi")
    today = date(2026, 12, 26)
    vals = {("NDVI", True): 0.25, ("NDVI", False): 0.55, ("NDBI", True): 0.10, ("NDBI", False): -0.05}
    monkeypatch.setattr(mpc, "index_series", lambda lat, lon, idx, days, buffer_m, end, max_scenes, **k: _series(vals[(idx, end == today)]))
    r = lc.recent(10.0, 106.0, today)
    assert r["label"] == "built" and "xây dựng" in r["text"]


def test_gan_day_thieu_anh(monkeypatch):
    from app.services import mpc
    monkeypatch.setattr(mpc, "index_series", lambda *a, **k: [{"mean": 0.3, "coverage_pct": 10}])
    r = lc.recent(10.0, 106.0, date(2026, 12, 26))
    assert r["label"] is None and "Chưa đủ ảnh" in r["text"]


def test_luot_quet_bao_dat_doi_khac_toi_da_mot_lan_moi_30_ngay(monkeypatch):
    """Thửa bật cảnh báo + đổi khác bất thường → một cảnh báo land_change; lượt quét sau trong 30 ngày không kiểm lại."""
    import uuid
    from types import SimpleNamespace

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db import Alert, Plot, SessionLocal
    from app.main import app
    from app.services import radar, scan as scan_svc

    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": f"cd-{uuid.uuid4().hex[:8]}@vd.vn", "password": "matkhau-thu-9x", "name": "Canh"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    p = c.post("/api/plots", json={"name": "Đất quê", "location": {"lat": 10.51, "lon": 105.41}}, headers=h).json()
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    monkeypatch.setattr(scan_svc, "scan", lambda loc, include_heavy=False: SimpleNamespace(
        terrascore=SimpleNamespace(score=None, grade=None), alerts=[]))
    monkeypatch.setattr(radar, "_deliver", lambda *a, **k: None)
    calls = []

    def fake(lat, lon, today=None):
        calls.append((lat, lon))
        return {"alert": True, "measured": True, "headline": "Năm 2025: thửa đổi khác nhiều hơn 96% đất trong vòng 0,6 km",
                "recent": {"text": "Bề mặt xây dựng TĂNG"}, "note": ""}
    monkeypatch.setattr(lc, "assess", fake)
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
        radar.sweep_user(uid, db)
        rows = db.execute(select(Alert).where(Alert.user_id == uid, Alert.module_id == "land_change")).scalars().all()
        assert len(calls) == 1 and len(rows) == 1
        assert rows[0].headline.startswith("Đất quê: Năm 2025") and db.get(Plot, p["id"]).change_checked_at is not None



def _sweep_env(monkeypatch, assess_fn, alerts_on=True):
    import uuid
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from app.main import app
    from app.services import radar, scan as scan_svc
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": f"cd-{uuid.uuid4().hex[:8]}@vd.vn", "password": "matkhau-thu-9x", "name": "Canh"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    p = c.post("/api/plots", json={"name": "Vườn", "location": {"lat": 10.61, "lon": 105.51}}, headers=h).json()
    if not alerts_on:
        c.patch(f"/api/plots/{p['id']}/alerts", json={"on": False}, headers=h)
    uid = c.get("/api/auth/me", headers=h).json()["id"]
    monkeypatch.setattr(scan_svc, "scan", lambda loc, include_heavy=False: SimpleNamespace(
        terrascore=SimpleNamespace(score=None, grade=None), alerts=[]))
    monkeypatch.setattr(radar, "_deliver", lambda *a, **k: None)
    monkeypatch.setattr(lc, "assess", assess_fn)
    return uid, p["id"], radar


def test_thua_tat_chuong_van_luu_canh_bao_tat_tieng(monkeypatch):
    from sqlalchemy import select

    from app.db import Alert, SessionLocal
    uid, pid, radar = _sweep_env(monkeypatch, lambda lat, lon, today=None: {"alert": True, "measured": True, "headline": "Năm 2025: x", "note": ""},
                                 alerts_on=False)
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
        a = db.execute(select(Alert).where(Alert.user_id == uid, Alert.module_id == "land_change")).scalars().one()
        assert a.muted == 1


def test_thieu_anh_thi_luot_sau_thu_lai_va_khong_bao_lap(monkeypatch):
    from sqlalchemy import select

    from app.db import Alert, Plot, SessionLocal
    calls = []

    def fake(lat, lon, today=None):
        calls.append(1)
        return {"alert": True, "measured": False, "headline": "Tháng 12/2026: Bề mặt xây dựng TĂNG", "note": ""}
    uid, pid, radar = _sweep_env(monkeypatch, fake)
    with SessionLocal() as db:
        radar.sweep_user(uid, db)
        radar.sweep_user(uid, db)
        rows = db.execute(select(Alert).where(Alert.user_id == uid, Alert.module_id == "land_change")).scalars().all()
        assert len(calls) == 2                               # chưa đo được → không khoá 30 ngày
        assert len(rows) == 1                                # cùng tiêu đề (cùng tháng, cùng lý do) → không báo lặp
        assert db.get(Plot, pid).change_checked_at is None


def test_tieu_de_dung_ly_do_bao(monkeypatch):
    """Rà mã PR #144: thay đổi gần đây là xây dựng → tiêu đề nói xây dựng. v1.56.0: lớp gần đây CHƯA đo độ chính xác → KHÔNG tự gửi."""
    reqlang.set_lang("vi")
    monkeypatch.setattr(lc, "yearly", lambda lat, lon: {"years": [{"year": 2025, "change": 0.1, "pct": 40.0, "area_median": 0.1, "unusual": False}],
                                                        "top": {"year": 2025, "pct": 40.0}, "n_unusual": 0})
    monkeypatch.setattr(lc, "recent", lambda lat, lon, today=None: {"label": "built", "text": "Bề mặt xây dựng TĂNG và cây xanh GIẢM"})
    from app.services import cache_store
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda *a, **k: None)
    out = _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))
    assert out["headline"].startswith("Tháng 12/2026") and "xây dựng" in out["headline"]
    assert out["alert"] is False and out["accuracy"]["recent"] is None


def _yearly(pct):
    return lambda lat, lon: {"years": [{"year": 2025, "change": 0.2, "pct": pct, "area_median": 0.1, "unusual": pct >= lc.UNUSUAL_PCT}],
                             "top": {"year": 2025, "pct": pct}, "n_unusual": int(pct >= lc.UNUSUAL_PCT)}


def test_canh_bao_theo_nam_chi_khi_cong_dat(monkeypatch):
    """v1.56.0: năm mới nhất bất thường → chỉ tự gửi khi cổng đo (Hansen GFC) ĐẠT ở đúng ngưỡng đang dùng."""
    reqlang.set_lang("vi")
    from app.services import cache_store
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda *a, **k: None)
    monkeypatch.setattr(lc, "yearly", _yearly(96.0))
    monkeypatch.setattr(lc, "recent", lambda lat, lon, today=None: None)
    monkeypatch.setattr(lc, "gate", lambda: {"passed": True, "T": 90, "recall": 0.72, "false_alarm_per_year": 0.046})
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: "tree")
    out = _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))
    assert out["alert"] and out["reason"] == "year-2025" and out["accuracy"]["yearly"]["recall"] == 0.72
    # v1.58.0: ruộng (báo nhầm 15 %) và loại đất không đọc được → KHÔNG tự gửi; khu dân cư (0/35) → gửi
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: "crop")
    out = _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))
    assert out["alert"] is False and out["alert_blocked"] == "crop"
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: None)
    put = []
    from app.services import cache_store as cs
    monkeypatch.setattr(cs, "put", lambda *a, **k: put.append(a))
    out = _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))
    # tra loại đất hỏng: không gửi, NHƯNG không lưu bộ đệm và không coi là đã đo → lượt quét thử lại sớm (rà mã PR #151)
    assert out["alert"] is False and out["alert_blocked"] == "unknown" and out["measured"] is False and put == []
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: "mixed")
    assert _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))["alert"] is False
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: "built")
    assert _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))["alert"] is True
    monkeypatch.setattr(lc, "gate", lambda: {"passed": False})
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: "tree")
    assert _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 27))["alert"] is False


def test_the_mo_hinh_canh_dat():
    from app.services import model_cards
    reqlang.set_lang("vi")
    c = next(x for x in model_cards.cards() if x["id"] == "land_change")
    assert c["status"] == "accepted" and c["metrics"][0]["passed"] and c["metrics"][1]["passed"]
    assert "chưa đo" in c["status_label"] and "ruộng tự gửi ở ngưỡng riêng P97" in c["status_label"] and "23/32" in c["metrics"][0]["value"]
    assert any("ngưỡng riêng P97" in m["label"] and m["passed"] and "2/60" in m["value"] for m in c["metrics"])
    by = {("ruộng" in m["label"]): m for m in c["metrics"][2:] if "WorldCover" in m["label"]}     # 2 dòng cổng v1.58 (P90)
    assert by[True]["passed"] is False and "9/60" in by[True]["value"] and by[False]["passed"] is True


def test_ruong_co_nguong_rieng(monkeypatch):
    """v1.59.0: ruộng có ngưỡng RIÊNG đạt cổng → chỉ gửi khi vượt ngưỡng đó; chưa có ngưỡng → không gửi (như 1.58)."""
    reqlang.set_lang("vi")
    from app.services import cache_store
    monkeypatch.setattr(cache_store, "get", lambda k: None)
    monkeypatch.setattr(cache_store, "put", lambda *a, **k: None)
    monkeypatch.setattr(lc, "recent", lambda lat, lon, today=None: None)
    monkeypatch.setattr(lc, "gate", lambda: {"passed": True, "T": 90})
    monkeypatch.setattr(lc, "plot_group", lambda lat, lon: "crop")
    monkeypatch.setattr(lc, "crop_gate", lambda: {"T": 97.0, "false_alarms": 2, "read": 63, "rate": 0.032, "passed": True})
    monkeypatch.setattr(lc, "yearly", _yearly(96.0))
    out = _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 29))
    assert out["alert"] is False and out["alert_blocked"] == "crop"           # 96 < 97
    monkeypatch.setattr(lc, "yearly", _yearly(98.5))
    out = _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 29))
    assert out["alert"] is True and out["accuracy"]["crop_threshold"]["T"] == 97.0
    monkeypatch.setattr(lc, "crop_gate", lambda: {})
    assert _REAL_ASSESS(10.0, 106.0, today=date(2026, 12, 29))["alert"] is False


def test_cong_nguong_ruong_da_commit():
    lc.crop_gate.cache_clear()
    cg = lc.crop_gate()
    assert cg["T"] == 97.0 and cg["passed"] and (cg["false_alarms"], cg["read"]) == (2, 60)


def test_cong_loai_dat_da_commit():
    lc.class_gate.cache_clear()
    cg = lc.class_gate()
    assert cg["built"]["passed"] and cg["built"]["false_alarms"] == 0
    assert not cg["crop"]["passed"] and (cg["crop"]["false_alarms"], cg["crop"]["read"]) == (9, 60)
    assert lc.alert_groups() == {"tree", "built"}


def test_ket_qua_cong_da_commit_khop_nguong():
    """Tệp kết quả cổng đã commit: ĐẠT, ngưỡng chọn = UNUSUAL_PCT, số đo đúng như ghi trong mô tả mô-đun."""
    lc.gate.cache_clear()
    g = lc.gate()
    assert g["passed"] and g["T"] == lc.UNUSUAL_PCT
    assert g["recall"] >= 0.60 and g["false_alarm_per_year"] <= 0.05
    assert (g["hits"], g["n_pos"], g["false_alarms"], g["neg_years"]) == (23, 32, 13, 280)


def test_nhom_dat_phai_thuan(monkeypatch):
    """Rà mã PR #153: ngưỡng / cổng đo trên ô ≥ 90 % một loại → ô 60 % ruộng là "mixed" (không tự gửi), 95 % ruộng là "crop"."""
    from app.services import landuse
    monkeypatch.setattr(landuse, "fetch_raw", lambda lat, lon, radius_m=35.0: {"hist": {"40": 60.0, "50": 40.0}})
    assert lc.plot_group(10.0, 106.0) == "mixed"
    monkeypatch.setattr(landuse, "fetch_raw", lambda lat, lon, radius_m=35.0: {"hist": {"40": 95.0, "50": 5.0}})
    assert lc.plot_group(10.0, 106.0) == "crop"


def test_do_nhay_ruong_xay_moi_da_commit():
    """v1.60.0 — cổng độ nhạy (đăng ký trước 30553a0): TRƯỢT, 14/64 ở P97 → vẫn trả số đo thật để giao diện nói thẳng."""
    from app.services import model_cards
    reqlang.set_lang("vi")
    lc.built_gate.cache_clear()
    b = lc.built_gate()
    assert b["passed"] is False and (b["hits"], b["n"]) == (14, 64) and b["p90"]["hits"] == 24
    c = next(x for x in model_cards.cards() if x["id"] == "land_change")
    rows = [m for m in c["metrics"] if "san lấp" in m["label"]]
    assert len(rows) == 2 and all(not m["passed"] for m in rows) and "14/64" in rows[0]["value"]
    assert "chỉ vượt ngưỡng 14/64" in c["status_label"]
