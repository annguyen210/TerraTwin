"""OGC API – Features, Part 1: Core (routes_ogc.py) — 8/12/2026. Kiểm theo yêu cầu của chuẩn (OGC 17-069r4)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PW = "RuongLua#2026x"
BASE = "/api/ogc"


@pytest.fixture
def c(tmp_path, monkeypatch):
    from app import db as dbmod
    engine = create_engine(f"sqlite:///{tmp_path/'ogc.db'}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    dbmod.Base.metadata.create_all(engine)
    monkeypatch.setattr(dbmod, "engine", engine)
    monkeypatch.setattr(dbmod, "SessionLocal", Session)
    from app.main import app

    def _session():
        s = Session()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[dbmod.get_session] = _session
    with TestClient(app) as cl:
        cl.Session = Session
        yield cl
    app.dependency_overrides.clear()


def _user(c, email):
    r = c.post("/api/auth/register", json={"email": email, "password": PW, "name": "N"}).json()
    return r["user"]["id"], {"Authorization": f"Bearer {r['access_token']}"}


def test_trang_goc_tuan_thu_va_bo_suu_tap(c):
    land = c.get(BASE).json()
    rels = {l["rel"] for l in land["links"]}
    assert {"self", "service-desc", "conformance", "data"} <= rels                       # Req 2 /req/core/root-success
    conf = c.get(f"{BASE}/conformance").json()["conformsTo"]
    assert "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core" in conf
    assert "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson" in conf
    cols = c.get(f"{BASE}/collections").json()["collections"]
    assert {x["id"] for x in cols} == {"flood-reports", "plots"}
    for col in cols:
        assert col["itemType"] == "feature" and any(l["rel"] == "items" for l in col["links"])
        assert col["extent"]["spatial"]["bbox"][0][0] < col["extent"]["spatial"]["bbox"][0][2]
    assert c.get(f"{BASE}/collections/khong-co").status_code == 404


def test_so_lu_geojson_phan_trang_va_bbox(c):
    r = c.get(f"{BASE}/collections/flood-reports/items", params={"limit": 5})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    fc = r.json()
    assert fc["type"] == "FeatureCollection" and fc["numberReturned"] == 5 and fc["numberMatched"] == 49
    assert any(l["rel"] == "next" and "offset=5" in l["href"] for l in fc["links"])
    assert not any(l["rel"] == "prev" for l in fc["links"])
    f0 = fc["features"][0]
    assert f0["type"] == "Feature" and f0["properties"]["url"].startswith("http")
    # bài Huế 2017 ghi huyện Quảng Điền → có hình học ranh huyện, toạ độ kinh–vĩ (CRS84)
    hue = c.get(f"{BASE}/collections/flood-reports/items/vietnamnews-417032").json()
    assert hue["geometry"]["type"] == "MultiPolygon" and hue["properties"]["districts"] == ["Quảng Điền"]
    lon, lat = hue["geometry"]["coordinates"][0][0][0]
    assert 107 < lon < 108 and 16 < lat < 17
    # bbox quanh Huế: có bài Quảng Điền; bbox ở Cà Mau: không có bài đó
    near = c.get(f"{BASE}/collections/flood-reports/items", params={"bbox": "107.3,16.4,107.7,16.7", "limit": 100}).json()
    assert any(f["id"] == "vietnamnews-417032" for f in near["features"]) and near["numberMatched"] < 49
    far = c.get(f"{BASE}/collections/flood-reports/items", params={"bbox": "104.8,8.6,105.2,9.0", "limit": 100}).json()
    assert all(f["id"] != "vietnamnews-417032" for f in far["features"])
    # tham số sai → 400 (Req /req/core/query-param-invalid)
    assert c.get(f"{BASE}/collections/flood-reports/items", params={"bbox": "1,2,3"}).status_code == 400
    assert c.get(f"{BASE}/collections/flood-reports/items", params={"limit": 0}).status_code == 400
    assert c.get(f"{BASE}/collections/flood-reports/items/khong-co").status_code == 404


def test_thua_cua_toi_chi_chu_thua_xem_duoc(c):
    uid, h = _user(c, "ogc@vd.vn")
    uid2, h2 = _user(c, "ogc2@vd.vn")
    from app.db import Plot
    with c.Session() as s:
        s.add(Plot(user_id=uid, name="Ruộng Tuệ Tĩnh", lat=20.9716, lon=106.2834, area_ha=0.5, score=100, grade="A"))
        s.add(Plot(user_id=uid2, name="Vườn người khác", lat=12.7, lon=108.1))
        s.commit()
    assert c.get(f"{BASE}/collections/plots/items").status_code == 401
    fc = c.get(f"{BASE}/collections/plots/items", headers=h).json()
    assert fc["numberMatched"] == 1
    f = fc["features"][0]
    assert f["geometry"] == {"type": "Point", "coordinates": [106.2834, 20.9716]}                # kinh độ trước (CRS84)
    assert f["properties"]["name"] == "Ruộng Tuệ Tĩnh" and f["properties"]["grade_7d"] == "A"
    other = c.get(f"{BASE}/collections/plots/items", headers=h2).json()["features"]
    assert [x["properties"]["name"] for x in other] == ["Vườn người khác"]
    assert c.get(f"{BASE}/collections/plots/items/{f['id']}", headers=h2).status_code == 404   # không đọc được thửa người khác
