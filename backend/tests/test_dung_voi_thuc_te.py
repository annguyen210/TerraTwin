"""v1.23.0 (15/12/2026) — "Kết luận này có đúng với thực tế không?" + hồ sơ thửa bằng GET cho lớp đệm /c."""
import random

from fastapi.testclient import TestClient


def _client():
    from app.main import app
    from tests.test_bang_dieu_khien import _login
    c = TestClient(app)
    return c, _login(c)


def _spot() -> tuple[float, float]:
    # ô ~100 m riêng cho mỗi lần chạy — số đếm không lẫn với lần chạy trước
    return round(random.uniform(9.0, 22.0), 3), round(random.uniform(103.0, 109.0), 3)


def test_can_dang_nhap_va_chi_cong_khai_so_dem():
    c, h = _client()
    lat, lon = _spot()
    body = {"lat": lat, "lon": lon, "kind": "flood", "answer": "yes"}
    assert c.post("/api/verdict/check", json=body).status_code == 401            # khách không bấm được → không ai bơm số
    r = c.post("/api/verdict/check", json={**body, "note": "  "}, headers=h)
    assert r.status_code == 200 and r.json()["ok"]
    # bấm lại = sửa, không cộng thêm
    assert c.post("/api/verdict/check", json={**body, "answer": "no", "note": "ruộng nhà tôi không ngập năm đó"}, headers=h).status_code == 200
    mine = c.get("/api/verdict/checks", params={"lat": lat, "lon": lon}, headers=h).json()["kinds"]["flood"]
    assert (mine["yes"], mine["no"], mine["mine"]) == (0, 1, "no")
    pub = c.get("/api/verdict/checks", params={"lat": lat, "lon": lon}).json()["kinds"]["flood"]
    assert pub["mine"] is None and "note" not in pub                             # công khai: chỉ số đếm, không ghi chú
    # người thứ hai ở cùng thửa → cộng dồn, không ghi đè câu của người khác
    c2, h2 = _client()
    assert c2.post("/api/verdict/check", json=body, headers=h2).status_code == 200
    both = c.get("/api/verdict/checks", params={"lat": lat, "lon": lon}).json()["kinds"]["flood"]
    assert (both["yes"], both["no"]) == (1, 1)


def test_kiem_dau_vao():
    c, h = _client()
    ok = {"lat": 20.97, "lon": 106.28, "kind": "land", "answer": "yes"}
    assert c.post("/api/verdict/check", json={**ok, "kind": "bat_ky"}, headers=h).status_code == 422
    assert c.post("/api/verdict/check", json={**ok, "answer": "maybe"}, headers=h).status_code == 422
    assert c.post("/api/verdict/check", json={**ok, "lat": 40.0}, headers=h).status_code == 422   # ngoài Việt Nam
    assert c.post("/api/verdict/check", json={**ok, "note": "x" * 281}, headers=h).status_code == 422


def test_ti_le_chi_tinh_khi_du_10_cau():
    from app.routes_verdict import agree_rate
    assert agree_rate(9, 0) is None and agree_rate(2, 1) is None                 # ít hơn 10 câu: "chưa đủ", không khoe tỉ lệ
    assert agree_rate(9, 1) == 0.9 and agree_rate(0, 10) == 0.0


def test_thong_ke_cong_khai_du_loai():
    c, _ = _client()
    st = c.get("/api/verdict/stats").json()
    assert set(st["kinds"]) == {"flood", "land", "crop", "headline"} and st["min_for_rate"] == 10
    assert all({"yes", "no", "unsure", "users", "plots", "agree_rate"} <= set(v) for v in st["kinds"].values())


def test_xoa_tai_khoan_xoa_ca_cau_tra_loi():
    from app.db import VerdictCheck
    from app.routes_account import _OWNED
    assert ("verdict_checks", VerdictCheck) in _OWNED


def test_cau_radar_mu_giua_nha_so_kieu_viet():
    """Kiểm Chrome 15/12/2026, thửa Hội An: "nhà cửa chiếm 79.3% khung đo" giữa câu tiếng Việt → "79,3%"."""
    from app.services import reqlang, water_history as wh
    r = {"available": True, "events": [], "first": "2017-01-04", "n_scenes": 319, "urban": {"built_pct": 79.3}}
    reqlang.set_lang("vi")
    out = wh.plain(r)
    assert out and "79,3%" in str(out) and "79.3%" not in str(out)
    reqlang.set_lang("en")
    try:
        assert "79.3%" in str(wh.plain(r))
    finally:
        reqlang.set_lang("vi")


def test_tom_tat_danh_muc_bao_radar_mu(monkeypatch):
    """Kiểm Chrome 15/12/2026: danh mục ghi "0 đợt" cho thửa giữa nhà cửa (Bảo Lộc 84,7%) — tóm tắt phải mang cờ radar mù,
    đọc WorldCover CHỈ từ bộ nhớ đệm (không gọi mạng); chưa có WorldCover thì không đoán."""
    from app.services import cache_store, landuse
    from app.services import water_history as wh
    lat, lon = 11.548, 107.8077
    store = {wh.cache_key(lat, lon): {"available": True, "events": [], "first": "2017-01-04", "last": "2026-12-01"}}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    monkeypatch.setattr(landuse, "fetch_raw", lambda *a, **k: (_ for _ in ()).throw(AssertionError("không được gọi mạng")))
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=60.0: {"hist": {"50": 847, "40": 153}})
    s = wh.summary(lat, lon)
    assert s["n_events"] == 0 and s["blind"] == {"kind": "urban", "pct": 84.7}
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=60.0: {"hist": {"10": 700, "40": 300}})
    assert wh.summary(lat, lon)["blind"] == {"kind": "canopy", "pct": 70.0}
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=60.0: None)
    assert wh.summary(lat, lon)["blind"] is None                                  # chưa có WorldCover: không đoán


def test_ho_so_thua_get_bang_post(monkeypatch):
    from app import main
    from app.services import passport
    monkeypatch.setattr(passport, "build", lambda lat, lon: {"available": True, "lat": lat, "lon": lon, "headline": "x"})
    c = TestClient(main.app)
    g = c.get("/api/passport/at", params={"lat": 20.9716, "lon": 106.2834}).json()
    p = c.post("/api/passport", json={"location": {"lat": 20.9716, "lon": 106.2834}}).json()
    assert g == p and g["headline"] == "x"
    assert c.get("/api/passport/at", params={"lat": 95, "lon": 106}).status_code == 422


def test_tom_tat_mang_co_mat_nuoc_thuong_xuyen(monkeypatch):
    """v1.67.0 — thẻ chia sẻ: khung đo có ao / sông / kênh thì "0 đợt" KHÔNG có nghĩa là chưa từng có nước → tóm tắt phải mang cờ."""
    from app.services import cache_store, landuse
    from app.services import water_history as wh
    lat, lon = 10.0341, 105.7880
    store = {wh.cache_key(lat, lon): {"available": True, "events": [], "first": "2017-01-04", "last": "2026-12-01", "water_surface": True}}
    real_get = cache_store.get
    monkeypatch.setattr(cache_store, "get", lambda k: store.get(k) if k.startswith("water:") else real_get(k))
    monkeypatch.setattr(landuse, "cached_raw", lambda la, lo, r=60.0: None)
    assert wh.summary(lat, lon)["water_surface"] is True
    store[wh.cache_key(lat, lon)].pop("water_surface")
    assert wh.summary(lat, lon)["water_surface"] is False
