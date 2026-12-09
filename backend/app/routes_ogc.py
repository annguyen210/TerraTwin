"""OGC API – FEATURES (8/12/2026) — chuẩn mở của Open Geospatial Consortium (OGC 17-069r4, Part 1: Core) để QGIS, ArcGIS,
GDAL/OGR và hệ thống GIS của ngân hàng, cơ quan đọc thẳng dữ liệu TerraTwin mà không cần viết mã riêng cho API của chúng tôi.

Phần lõi của chuẩn: trang gốc (/api/ogc), các lớp tuân thủ (/conformance), danh sách bộ sưu tập (/collections), một bộ sưu
tập, danh sách đối tượng (/items — GeoJSON, phân trang limit/offset, lọc khung bbox, numberMatched/numberReturned, liên kết
next/prev), một đối tượng (/items/{featureId}). Toạ độ WGS84 kinh độ–vĩ độ (CRS84) — mặc định của chuẩn.

CHỈ công bố thứ được phép công bố:
  · flood-reports — SỔ LŨ CÔNG KHAI (data/flood_reports.json, mỗi bài đã mở kiểm ngày và địa danh); hình học = ranh các
    huyện bài báo ghi ngập (geoBoundaries VNM ADM2 2020, CC BY 3.0 IGO — ghi nguồn trong bộ sưu tập). Bài chỉ nêu tỉnh →
    hình học null (chuẩn GeoJSON cho phép) — không vẽ cả tỉnh cho một bài chỉ nói chung chung.
  · plots — thửa đất của CHÍNH người đăng nhập (Bearer). Không đăng nhập → 401; không ai đọc được thửa của người khác.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.db import Plot, User, get_session

router = APIRouter(tags=["ogc"])

CONFORMANCE = [
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/oas30",
]
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
GEOJSON = "application/geo+json"
LIMIT_DEFAULT, LIMIT_MAX = 10, 1000
VN_BBOX = [102.14, 8.18, 109.47, 23.39]

COLLECTIONS = {
    "flood-reports": {
        "title": "Sổ lũ công khai — bài báo, tài liệu ghi ngập theo huyện",
        "description": "Mỗi đối tượng là một bài báo/tài liệu đã được mở kiểm ngày đăng và địa danh, ghi ngập ở huyện/tỉnh nào, "
                       "khoảng ngày ngập. Hình học: ranh huyện geoBoundaries VNM ADM2 2020 (Chính phủ Việt Nam qua HDX, "
                       "CC BY 3.0 IGO), giản lược ~100 m; bài chỉ nêu tỉnh thì hình học null. Không phải số liệu ngập chính thức.",
        "public": True,
    },
    "plots": {
        "title": "Thửa đất của tôi",
        "description": "Thửa đất bạn đã lưu trong TerraTwin (cần đăng nhập — chỉ thấy thửa của chính bạn): tên, diện tích, "
                       "điểm và hạng 7 ngày tới, thời điểm chấm.",
        "public": False,
    },
}


def _base(request: Request) -> str:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme).split(",")[0].strip()
    return f"{proto}://{request.headers.get('host') or request.url.netloc}/api/ogc"


def _json(body: dict, media: str = "application/json") -> JSONResponse:
    return JSONResponse(body, media_type=media)


def _bbox(raw: str | None) -> list[float] | None:
    if raw is None:
        return None
    try:
        b = [float(x) for x in raw.split(",")]
    except ValueError:
        raise HTTPException(400, "bbox phải là 4 số: minLon,minLat,maxLon,maxLat")
    if len(b) != 4 or b[0] > b[2] or b[1] > b[3] or not (-180 <= b[0] <= 180 and -90 <= b[1] <= 90):
        raise HTTPException(400, "bbox phải là 4 số: minLon,minLat,maxLon,maxLat")
    return b


def _hit(fb: list[float] | None, q: list[float] | None) -> bool:
    if q is None:
        return True
    if fb is None:
        return False
    return not (fb[2] < q[0] or fb[0] > q[2] or fb[3] < q[1] or fb[1] > q[3])


def _flood_features() -> list[dict]:
    from app.services import flood_reports, gazetteer
    import json
    import os
    path = os.path.join(flood_reports.DATA, "admin", "vnm_adm2_2020.json")
    with open(path, encoding="utf-8") as f:
        units = json.load(f).get("units") or []
    by_name: dict[tuple[str, str], dict] = {}
    for u in units:
        by_name[(gazetteer.fold(u["name"]), gazetteer.fold(u["province"]))] = u
    feats = []
    for rep in flood_reports.registry():
        polys, bbs = [], []
        for a in rep.get("areas") or []:
            if a.get("level") != "district":
                continue
            u = by_name.get((gazetteer.fold(a.get("name", "")), gazetteer.fold(a.get("province", ""))))
            if not u:
                continue
            polys.extend([u["coordinates"]] if u["type"] == "Polygon" else u["coordinates"])
            bbs.append(u["bbox"])
        bbox = ([min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs)] if bbs else None)
        summ = rep.get("summary") or {}
        feats.append({
            "type": "Feature", "id": rep["id"],
            "geometry": {"type": "MultiPolygon", "coordinates": polys} if polys else None,
            "bbox": bbox,
            "properties": {"publisher": rep.get("publisher"), "published": rep.get("published"), "url": rep.get("url"),
                           "flood_from": rep.get("flood_from"), "flood_to": rep.get("flood_to"),
                           "provinces": rep.get("provinces") or [],
                           "districts": [a.get("name") for a in rep.get("areas") or [] if a.get("level") == "district"],
                           "summary_vi": summ.get("vi"), "summary_en": summ.get("en")},
        })
    return feats


def _plot_features(db: Session, user: User) -> list[dict]:
    rows = db.execute(select(Plot).where(Plot.user_id == user.id).order_by(Plot.id)).scalars().all()
    return [{"type": "Feature", "id": str(p.id),
             "geometry": {"type": "Point", "coordinates": [round(p.lon, 6), round(p.lat, 6)]},
             "bbox": [p.lon, p.lat, p.lon, p.lat],
             "properties": {"name": p.name, "area_ha": p.area_ha, "score_7d": p.score, "grade_7d": p.grade,
                            # Mã định danh địa điểm 12 chữ số (Nghị định 326/2026) — người dùng khai, chưa đối chiếu
                            "location_code": getattr(p, "location_code", "") or None,
                            "location_code_source": "user_declared" if getattr(p, "location_code", "") else None,
                            "scored_at": p.scored_at.isoformat(timespec="seconds") + "Z" if p.scored_at else None,
                            "created_at": p.created_at.isoformat(timespec="seconds") + "Z" if p.created_at else None}}
            for p in rows]


def _collection(base: str, cid: str) -> dict:
    meta = COLLECTIONS[cid]
    return {"id": cid, "title": meta["title"], "description": meta["description"], "itemType": "feature",
            "crs": [CRS84], "extent": {"spatial": {"bbox": [VN_BBOX], "crs": CRS84}},
            "links": [{"href": f"{base}/collections/{cid}", "rel": "self", "type": "application/json", "title": meta["title"]},
                      {"href": f"{base}/collections/{cid}/items", "rel": "items", "type": GEOJSON, "title": "Đối tượng"}]}


def _features(cid: str, db: Session, user: User | None) -> list[dict]:
    if cid not in COLLECTIONS:
        raise HTTPException(404, "Không có bộ sưu tập này.")
    if cid == "flood-reports":
        return _flood_features()
    if user is None:
        raise HTTPException(401, "Bộ sưu tập này cần đăng nhập (Bearer).")
    return _plot_features(db, user)


@router.get("/api/ogc")
def landing(request: Request) -> JSONResponse:
    base = _base(request)
    return _json({
        "title": "TerraTwin — OGC API – Features",
        "description": "Dữ liệu TerraTwin theo chuẩn OGC API – Features (Part 1: Core): sổ lũ công khai và thửa đất của bạn.",
        "links": [{"href": base, "rel": "self", "type": "application/json", "title": "Trang gốc"},
                  {"href": base.rsplit("/api/ogc", 1)[0] + "/openapi.json", "rel": "service-desc",
                   "type": "application/vnd.oai.openapi+json;version=3.0", "title": "Mô tả API (OpenAPI)"},
                  {"href": f"{base}/conformance", "rel": "conformance", "type": "application/json", "title": "Lớp tuân thủ"},
                  {"href": f"{base}/collections", "rel": "data", "type": "application/json", "title": "Bộ sưu tập"}]})


@router.get("/api/ogc/conformance")
def conformance() -> JSONResponse:
    return _json({"conformsTo": CONFORMANCE})


@router.get("/api/ogc/collections")
def collections(request: Request) -> JSONResponse:
    base = _base(request)
    return _json({"links": [{"href": f"{base}/collections", "rel": "self", "type": "application/json"}],
                  "collections": [_collection(base, c) for c in COLLECTIONS]})


@router.get("/api/ogc/collections/{cid}")
def collection(cid: str, request: Request) -> JSONResponse:
    if cid not in COLLECTIONS:
        raise HTTPException(404, "Không có bộ sưu tập này.")
    return _json(_collection(_base(request), cid))


@router.get("/api/ogc/collections/{cid}/items")
def items(cid: str, request: Request, limit: int = LIMIT_DEFAULT, offset: int = 0, bbox: str | None = None,
          user: User | None = Depends(auth.optional_user), db: Session = Depends(get_session)) -> JSONResponse:
    if limit < 1 or offset < 0:
        raise HTTPException(400, "limit ≥ 1, offset ≥ 0")
    limit = min(limit, LIMIT_MAX)
    q = _bbox(bbox)
    feats = [f for f in _features(cid, db, user) if _hit(f.get("bbox"), q)]
    page = feats[offset:offset + limit]
    base = _base(request)
    extra = f"&bbox={bbox}" if bbox else ""
    links = [{"href": f"{base}/collections/{cid}/items?limit={limit}&offset={offset}{extra}", "rel": "self", "type": GEOJSON},
             {"href": f"{base}/collections/{cid}", "rel": "collection", "type": "application/json"}]
    if offset + limit < len(feats):
        links.append({"href": f"{base}/collections/{cid}/items?limit={limit}&offset={offset + limit}{extra}", "rel": "next", "type": GEOJSON})
    if offset > 0:
        links.append({"href": f"{base}/collections/{cid}/items?limit={limit}&offset={max(0, offset - limit)}{extra}", "rel": "prev", "type": GEOJSON})
    return _json({"type": "FeatureCollection", "features": page, "numberMatched": len(feats), "numberReturned": len(page),
                  "timeStamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                  "links": links}, GEOJSON)


@router.get("/api/ogc/collections/{cid}/items/{fid}")
def item(cid: str, fid: str, request: Request, user: User | None = Depends(auth.optional_user),
         db: Session = Depends(get_session)) -> JSONResponse:
    f = next((x for x in _features(cid, db, user) if str(x["id"]) == fid), None)
    if f is None:
        raise HTTPException(404, "Không có đối tượng này.")
    base = _base(request)
    return _json({**f, "links": [{"href": f"{base}/collections/{cid}/items/{fid}", "rel": "self", "type": GEOJSON},
                                 {"href": f"{base}/collections/{cid}", "rel": "collection", "type": "application/json"}]}, GEOJSON)
