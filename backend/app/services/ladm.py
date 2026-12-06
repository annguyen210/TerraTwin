"""ÁNH XẠ HỒ SƠ ĐÃ KÝ SANG ISO 19152 — LADM (Land Administration Domain Model) — 6/12/2026.

LADM là mô hình khái niệm quốc tế của ngành quản lý đất đai: hệ thống địa chính, ngân hàng, tổ chức quốc tế dùng cùng một
bộ lớp để trao đổi dữ liệu thửa. Hàm này dựng một bản XEM theo các lớp lõi của LADM từ HỒ SƠ ĐÃ KÝ — không thêm dữ kiện nào
ngoài nội dung đã ký, không tự ký riêng (truy về chữ ký gốc qua "derived_from"):
  · LA_SpatialUnit  — ranh / điểm của thửa (GeoJSON, EPSG:4326) và diện tích kèm LOẠI diện tích của LADM
  · LA_BAUnit       — đơn vị quản lý cơ sở (một thửa) gom đơn vị không gian + quyền
  · LA_Party        — bên liên quan: CHỈ cam kết băm (tên thật không có trong hồ sơ công khai — dữ liệu cá nhân)
  · LA_RRR          — quyền / hạn chế / trách nhiệm: CHỈ khi người dùng tự khai giấy chứng nhận, ghi rõ "tự khai, chưa xác minh"
  · LA_Source       — nguồn hành chính (giấy tờ tự khai, chính hồ sơ ký số) và nguồn không gian (ảnh vệ tinh, DEM…)
TRUNG THỰC: TerraTwin không có dữ liệu sở hữu pháp lý; LADM ở đây là để HỆ THỐNG KHÁC đọc được phần đo đạc + phần tự khai,
không biến TerraTwin thành nguồn địa chính chính thức.
"""
from __future__ import annotations

from app.services.reqlang import tr

SCHEMA = "terratwin.ladm/1"
STANDARD = "ISO 19152 Land Administration Domain Model (LADM) — core classes LA_Party, LA_RRR, LA_BAUnit, LA_SpatialUnit, LA_Source"


def _area(value_m2: float | None, kind: str, note: str) -> dict | None:
    # LA_AreaType (LADM): calculatedArea | nonOfficialArea | officialArea | surveyedArea
    return {"areaSize": round(float(value_m2), 1), "type": kind, "unit": "m2", "note": note} if value_m2 else None


def from_document(doc: dict, verify_url: str | None = None) -> dict:
    facts, proof, did = doc["facts"], doc["proof"], doc["id"]
    kind = facts.get("kind") or "land_plot"
    su_id, ba_id, src_dossier = f"tt-su-{did}", f"tt-ba-{did}", f"tt-src-dossier-{did}"
    areas, parties, rrrs = [], [], []
    if kind == "eudr_plot":
        plot = facts.get("plot") or {}
        geometry = plot.get("geometry")
        ref_point = plot.get("centroid")
        name = plot.get("ref") or did
        if plot.get("area_ha"):
            areas.append(_area(plot["area_ha"] * 10000, "calculatedArea",
                               tr("Tính từ ranh đo trên ảnh vệ tinh / GPS (TerraTwin).", "Computed from the boundary drawn on imagery / GPS (TerraTwin).")))
    else:
        loc = facts.get("location") or {}
        geometry = {"type": "Point", "coordinates": [loc.get("lon"), loc.get("lat")]}
        ref_point = {"lat": loc.get("lat"), "lon": loc.get("lon")}
        name = f"{loc.get('lat')}, {loc.get('lon')}"
        if loc.get("area_ha"):
            areas.append(_area(loc["area_ha"] * 10000, "nonOfficialArea",
                               tr("Người phát hành khai khi lập hồ sơ — không phải diện tích địa chính.", "Declared by the issuer — not a cadastral area.")))
    commits = ((facts.get("disclosure") or {}).get("fields")) or {}
    for field, role in (("producer", "farmer"), ("land_owner", "owner_declared")):
        if commits.get(field):
            parties.append({"class": "LA_Party", "pID": f"tt-party-{field}-{did}", "role": role,
                            "name": None, "nameCommitment": commits[field],
                            "note": tr("Tên thật không công khai (dữ liệu cá nhân); chủ hồ sơ chứng minh bằng đường link đầy đủ.",
                                       "Real name is not public (personal data); the holder proves it with the full link.")})
    sources = [{"class": "LA_AdministrativeSource", "sID": src_dossier, "type": "terratwinSignedDossier",
                "availabilityStatus": "available", "acceptance": doc.get("issued_at"),
                "text": {"dossier_id": did, "seq": doc.get("seq"), "entry_hash": proof.get("entry_hash"),
                         "facts_hash": proof.get("facts_hash"), "signature_ed25519": proof.get("signature"),
                         "key_id": proof.get("key_id")}}]
    ld = facts.get("land_document")
    if ld and ld.get("fields"):
        f = ld["fields"]
        sources.append({"class": "LA_AdministrativeSource", "sID": f"tt-src-landcert-{did}", "type": "landCertificate",
                        "availabilityStatus": "declared",
                        "text": {"so_thua": f.get("so_thua"), "to_ban_do": f.get("to_ban_do"), "so_phat_hanh": f.get("so_phat_hanh"),
                                 "image_sha256": ld.get("image_sha256"), "check": ld.get("verdict")},
                        "note": tr("Người dùng tự khai từ giấy chứng nhận; TerraTwin chỉ đối chiếu diện tích với ranh đo, KHÔNG xác minh với cơ quan đăng ký.",
                                   "Declared by the user from the certificate; TerraTwin only cross-checks the area against the drawn boundary, it does NOT verify with the registry.")})
        if f.get("dien_tich_m2"):
            areas.append(_area(f["dien_tich_m2"], "nonOfficialArea",
                               tr("Theo giấy chứng nhận do người dùng khai — chưa xác minh với sổ địa chính.", "From the certificate as declared by the user — not verified against the register.")))
        rrrs.append({"class": "LA_Right", "rID": f"tt-rrr-{did}", "type": f.get("ma_muc_dich") or None,
                     "description": f.get("muc_dich"), "timeSpec": f.get("thoi_han"),
                     "party": next((p["pID"] for p in parties if p["role"] == "owner_declared"), None),
                     "unit": ba_id, "source": f"tt-src-landcert-{did}", "status": "declared_unverified"})
    for s in facts.get("sources") or []:
        sources.append({"class": "LA_SpatialSource", "sID": f"tt-src-sp-{len(sources)}-{did}", "type": "remoteSensing",
                        "description": s if isinstance(s, str) else str(s)})
    return {
        "schema": SCHEMA, "standard": STANDARD,
        "derived_from": {"dossier_id": did, "seq": doc.get("seq"), "issued_at": doc.get("issued_at"),
                         "entry_hash": proof.get("entry_hash"), "key_id": proof.get("key_id"), "verify_url": verify_url},
        "LA_BAUnit": [{"class": "LA_BAUnit", "uID": ba_id, "name": name, "type": "basicPropertyUnit",
                       "spatialUnits": [su_id], "rrr": [r["rID"] for r in rrrs]}],
        "LA_SpatialUnit": [{"class": "LA_SpatialUnit", "suID": su_id, "crs": "EPSG:4326", "dimension": "2D",
                            "geometry": geometry, "referencePoint": ref_point, "area": [a for a in areas if a]}],
        "LA_Party": parties,
        "LA_RRR": rrrs,
        "LA_Source": sources,
        "notes": [
            tr("Bản xem LADM dựng TỪ hồ sơ đã ký — không thêm dữ kiện, không ký riêng; kiểm tính toàn vẹn bằng hồ sơ gốc (derived_from).",
               "A LADM view built FROM the signed dossier — no added facts, not separately signed; verify integrity with the original dossier (derived_from)."),
            tr("TerraTwin không có dữ liệu sở hữu pháp lý: quyền (LA_RRR) chỉ có khi người dùng tự khai giấy chứng nhận và luôn ở trạng thái chưa xác minh.",
               "TerraTwin holds no legal ownership data: rights (LA_RRR) appear only when the user declares a certificate, always unverified."),
        ],
    }
