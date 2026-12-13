"""Đồng bộ phiếu thực địa ngoại tuyến (services/field_sync.py, 11/12/2026): đồng hồ vector, Lamport, xung đột đồng thời được
ghi lại (không ghi đè im lặng), bản cũ gửi lại bị bỏ, bản thắng ghi sang xác nhận đợt nước."""
from datetime import date

from fastapi.testclient import TestClient

from app.services import field_sync as fs


def test_so_sanh_dong_ho_vector():
    assert fs.vc_compare({"a": 1}, {"a": 1}) == "equal"
    assert fs.vc_compare({"a": 1}, {"a": 2}) == "before"
    assert fs.vc_compare({"a": 2, "b": 1}, {"a": 1}) == "after"
    assert fs.vc_compare({"a": 2}, {"b": 1}) == "concurrent"
    assert fs.vc_merge({"a": 2, "b": 1}, {"a": 1, "c": 3}) == {"a": 2, "b": 1, "c": 3}


def test_gia_tri_hop_le():
    assert fs.valid_value("ev:10.300,105.230:2024-10-05", "yes") and not fs.valid_value("ev:10.3,105.2:2024-10-05", "maybe")
    assert fs.valid_value("ctl:10.3,105.2", {"flooded": True, "date": "2024-10-01"})
    assert not fs.valid_value("ctl:10.3,105.2", {"flooded": True})


def _setup(monkeypatch):
    from app.main import app
    from app.services import cache_store, flood_season
    from app.services import water_history as wh
    from tests.test_bang_dieu_khien import _login
    monkeypatch.setattr(flood_season, "gate_passed", lambda: False)
    y = date.today().year - 1
    store = {wh.cache_key(10.30, 105.23): {"available": True, "events": [{"start": f"{y}-10-05"}]}}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    c = TestClient(app)
    return c, _login(c), f"ev:10.30,105.23:{y}-10-05", y


def test_dong_bo_ngoai_tuyen_va_xung_dot(monkeypatch):
    c, h, k, y = _setup(monkeypatch)
    # Máy A (ngoại tuyến) trả lời "có", rồi đồng bộ
    r = c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": k, "value": "yes", "lamport": 1, "vclock": {"mayA1": 1}}]}, headers=h).json()
    assert r["results"][0]["status"] == "applied" and r["state"][0]["value"] == "yes"
    from app.db import SessionLocal, WaterConfirm
    with SessionLocal() as s:
        assert s.query(WaterConfirm).filter(WaterConfirm.event_start == f"{y}-10-05").one().answer == "yes"   # ghi sang dữ liệu chung
    # Gửi lại bản cũ → bỏ
    r = c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": k, "value": "yes", "lamport": 1, "vclock": {"mayA1": 1}}]}, headers=h).json()
    assert r["results"][0]["status"] == "stale"
    # Máy B chưa thấy bản của A, trả lời "không" → ĐỒNG THỜI: (Lamport 1, mayB2) > (1, mayA1) → bản B thắng, xung đột được ghi
    r = c.post("/api/field/sync", json={"device": "mayB2", "entries": [{"key": k, "value": "no", "lamport": 1, "vclock": {"mayB2": 1}}]}, headers=h).json()
    assert r["results"][0]["status"] == "conflict_incoming_won"
    st = r["state"][0]
    assert st["value"] == "no" and st["conflict"]["stored"]["value"] == "yes" and st["vclock"] == {"mayA1": 1, "mayB2": 1}
    # A đã kéo trạng thái mới rồi sửa → nhân quả "sau" → thay, hết xung đột
    r = c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": k, "value": "unsure", "lamport": 3, "vclock": {"mayA1": 2, "mayB2": 1}}]}, headers=h).json()
    assert r["results"][0]["status"] == "applied" and r["state"][0]["conflict"] is None and r["lamport"] == 3


def test_tu_choi_muc_sai(monkeypatch):
    c, h, k, _ = _setup(monkeypatch)
    bad = [{"key": "x:1", "value": "yes", "lamport": 1, "vclock": {"mayA1": 1}},
           {"key": k, "value": "maybe", "lamport": 1, "vclock": {"mayA1": 1}},
           {"key": k, "value": "yes", "lamport": 1, "vclock": {"bad id!": 1}}]
    for e in bad:
        assert c.post("/api/field/sync", json={"device": "mayA1", "entries": [e]}, headers=h).status_code == 422
    assert c.post("/api/field/sync", json={"device": "mayA1", "entries": []}).status_code == 401
    assert c.post("/api/field/sync", json={"device": "mayA1", "entries": []}, headers=h).json()["state"] == []


def test_doi_chung_giu_dung_mot_quan_sat_va_cung_dong_ho_khac_gia_tri(monkeypatch):
    """Rà mã PR #89: sửa ngày ca đối chứng không đẻ thêm quan sát; đổi sang "không ngập" gỡ quan sát cũ; cùng đồng hồ mà khác giá
    trị (hai tab chung bộ nhớ) → ghi xung đột, không bỏ im lặng."""
    c, h, k, y = _setup(monkeypatch)
    from app.db import Observation, SessionLocal
    ck = "ctl:10.40000,105.40000"

    def n_obs():
        with SessionLocal() as s:
            return s.query(Observation).filter(Observation.lat == 10.4, Observation.lon == 105.4).count()
    base = n_obs()
    c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": ck, "value": {"flooded": True, "date": f"{y}-09-01"}, "lamport": 1, "vclock": {"mayA1": 1}}]}, headers=h)
    assert n_obs() == base + 1
    c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": ck, "value": {"flooded": True, "date": f"{y}-09-20"}, "lamport": 2, "vclock": {"mayA1": 2}}]}, headers=h)
    assert n_obs() == base + 1                                         # sửa ngày: vẫn một quan sát
    with SessionLocal() as s:
        assert s.query(Observation).filter(Observation.lat == 10.4).one().observed_on == f"{y}-09-20"
    c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": ck, "value": {"flooded": False}, "lamport": 3, "vclock": {"mayA1": 3}}]}, headers=h)
    assert n_obs() == base                                             # đổi sang "không ngập": gỡ quan sát cũ
    r = c.post("/api/field/sync", json={"device": "mayA1", "entries": [{"key": ck, "value": {"flooded": True, "date": f"{y}-10-01"}, "lamport": 3, "vclock": {"mayA1": 3}}]}, headers=h).json()
    assert r["results"][0]["status"] == "conflict_kept_stored" and r["state"][0]["conflict"]["incoming"]["value"]["flooded"] is True
