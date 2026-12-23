"""Hồ sơ đất số — phát hành, xem công khai, kiểm tệp, sổ đăng ký công khai.

Xem services/dossier.py cho lý do và ba lớp kiểm chứng.
"""
from __future__ import annotations

import base64
import binascii
import json
import os

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth
from app.db import Dossier, FieldPhoto, User, get_session
from app.schemas import Location
from app.services import anchor, disclosure, dossier, dossier_checks, evidence, narrative, onetap, region, reqlang, signing, translog

router = APIRouter(tags=["dossier"])


def _qr_data_uri(url: str) -> str | None:
    """QR trỏ tới trang kiểm chứng công khai — quét bằng điện thoại là thấy bản gốc."""
    try:
        import segno
        return segno.make(url, error="m").svg_data_uri(scale=4, border=2,
                                                      dark="#0b1218", light="#ffffff")
    except Exception:
        return None


def _frozen(db: Session, row: Dossier) -> dict:
    """PHẦN ĐÓNG BĂNG của hồ sơ: nội dung đã ký + bằng chứng + QR + chỉ số ngập tính lại TỪ PHẦN ĐÃ KÝ — mọi thứ không đổi
    sau lúc phát hành. Phần SỐNG (bốn phép kiểm, cây Merkle, neo Bitcoin, giám sát, lời kể, lượt kiểm) nằm ở _payload."""
    url = f"{onetap.base_url()}/h/{row.id}"
    out = {**dossier.document(row, db), "url": url, "qr": _qr_data_uri(url)}
    # 3/12/2026: chỉ số ngập đo thật TÍNH LẠI TỪ PHẦN ĐÃ KÝ (không phải nội dung ký) — ai có tệp hồ sơ cũng ra cùng con số
    # bằng water_history.annual_index trên facts.water_history_radar.
    wsec = (out.get("facts") or {}).get("water_history_radar")
    if wsec:
        from app.services import water_history
        out["water_annual"] = water_history.annual_index({"available": True, **wsec})
    return out


def _payload(db: Session, row: Dossier, token: str | None = None) -> dict:
    """Bản công khai + bốn phép kiểm + (nếu có) trường được tiết lộ chọn lọc + giám
    sát sau phát hành (kết quả SỐNG, không phải nội dung đã ký)."""
    out = {**_frozen(db, row), "verification": dossier.verify_row(db, row)}
    facts = out["facts"]
    commits = (facts.get("disclosure") or {}).get("fields") or {}
    if token and commits:
        try:
            out["revealed"] = disclosure.reveal(commits, disclosure.decode_token(token))
        except (ValueError, KeyError, TypeError):
            out["revealed"] = {}
    try:
        tl = translog.inclusion(db, row.seq)
        out["transparency"] = {**tl, "head": translog.head(db)}
    except (ValueError, IndexError):
        out["transparency"] = None
    try:
        out["anchor"] = anchor.for_seq(db, row.seq)
    except (ValueError, IndexError, KeyError, TypeError):
        out["anchor"] = None
    out["narrative"] = narrative.build(facts, row.id)
    if facts.get("kind") == "eudr_plot":
        from app.db import DossierMonitor
        m = db.execute(select(DossierMonitor).where(DossierMonitor.dossier_id == row.id)
                       .order_by(DossierMonitor.checked_at.desc()).limit(1)).scalars().first()
        out["monitor"] = ({"checked_at": m.checked_at.isoformat(timespec="seconds") + "Z", "level": m.level,
                           "issued_level": m.issued_level, "changed": bool(m.changed),
                           **json.loads(m.summary_json or "{}")} if m else None)
    return out


class DossierIn(Location):
    # Ảnh thực địa ĐÃ KIỂM (POST /api/evidence) muốn đóng băng vào hồ sơ.
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)
    # GĐ3 — nội dung tin đăng người dùng muốn đối chiếu VÀO hồ sơ. Máy chủ tự chạy lại phép đối chiếu (không
    # tin kết quả gửi lên) và chỉ đóng băng LOẠI câu khẳng định + kết quả + số đo — không lưu nội dung tin.
    listing_text: str | None = Field(default=None, min_length=3, max_length=5000)


@router.post("/api/dossier")
def issue_dossier(body: DossierIn, request: Request, lang: str = "vi",
                  user: User | None = Depends(auth.optional_user),
                  db: Session = Depends(get_session)) -> dict:
    """Phát hành Hồ sơ đất số cho một thửa. Không cần đăng nhập (người mua đất
    thường chưa có tài khoản); đăng nhập thì hồ sơ gắn với tài khoản. Có hạn mức."""
    reqlang.set_lang(lang)
    from app.routes_eudr import enforce_quota
    enforce_quota("dossier", request, user)
    reg = region.classify(body.lat, body.lon)
    if not reg.get("serviceable", True):
        raise HTTPException(422, reg.get("note") or reqlang.tr(
            "Ngoài phạm vi phục vụ.", "Out of service area."))

    photos = []
    for pid in dict.fromkeys(body.evidence_ids):          # bỏ trùng, giữ thứ tự
        ph = db.get(FieldPhoto, pid)
        if ph is None:
            raise HTTPException(422, reqlang.tr(f"Không có ảnh mã {pid}.", f"No photo with ID {pid}."))
        # Ảnh kiểm cho thửa KHÁC không được gắn vào hồ sơ này.
        if evidence.haversine_m(ph.plot_lat, ph.plot_lon, body.lat, body.lon) > evidence.SAME_PLOT_M:
            raise HTTPException(422, reqlang.tr(f"Ảnh {pid} được kiểm cho một thửa khác.",
                                                f"Photo {pid} was checked for a different plot."))
        photos.append(ph)

    facts = dossier.build_facts(body.lat, body.lon, body.area_ha, db)
    if body.listing_text:
        facts["listing_check"] = dossier.listing_section(body.listing_text, body.lat, body.lon)
    if photos:
        # Đóng băng vào nội dung đã ký: SHA-256 bản gốc + mã băm ảnh thu nhỏ —
        # thay ảnh trong CSDL là lệch mã băm (phép kiểm "evidence").
        facts["field_evidence"] = [evidence.public(p) for p in photos]
    try:
        row = dossier.issue(db, facts, body.lat, body.lon, user_id=user.id if user else None)
    except signing.SigningKeyMissing as e:
        raise HTTPException(503, str(e))
    for p in photos:
        p.dossier_id = p.dossier_id or row.id
    from app.db import Event
    db.add(Event(name="dossier", meta_json=""))       # GĐ7 — bước "phát hành hồ sơ" của phễu, ẩn danh
    db.commit()
    return _payload(db, row)


class PhotoIn(Location):
    name: str = Field(default="", max_length=200)
    # Ảnh GỐC (còn EXIF), base64. Không nén/thu nhỏ ở trình duyệt: canvas xoá EXIF.
    data_b64: str = Field(min_length=16, max_length=12_000_000)


@router.post("/api/evidence")
def upload_evidence(body: PhotoIn, lang: str = "vi",
                    user: User = Depends(auth.current_user),
                    db: Session = Depends(get_session)) -> dict:
    """Kiểm MỘT ảnh thực địa cho một thửa (GPS, khoảng cách, thời điểm, dấu chỉnh
    sửa, dùng lại) và lưu ảnh thu nhỏ đã xoá EXIF. Trả mã để gắn vào hồ sơ.

    CẦN ĐĂNG NHẬP: ảnh nằm trong CSDL có trần dung lượng (Neon miễn phí 0,5 GB),
    nên phải có trần mỗi tài khoản — ẩn danh thì không đặt trần được. Hồ sơ đất
    số KHÔNG kèm ảnh vẫn phát hành được khi chưa đăng nhập."""
    reqlang.set_lang(lang)
    why = evidence.check_quota(db, user.id)
    if why:
        raise HTTPException(429, why)
    try:
        data = base64.b64decode(body.data_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, reqlang.tr("Dữ liệu ảnh không phải base64 hợp lệ.",
                                            "Photo data is not valid base64."))
    try:
        res = evidence.analyze(db, data, body.lat, body.lon, body.area_ha)
    except evidence.PhotoError as e:
        raise HTTPException(422, str(e))
    row = evidence.store(db, res, body.lat, body.lon, user_id=user.id)
    return {**evidence.public(row), "name": body.name}


@router.get("/api/evidence/{photo_id}/thumb")
def evidence_thumb(photo_id: str, db: Session = Depends(get_session)) -> Response:
    """Ảnh thu nhỏ đã xoá EXIF — công khai theo mã (mã ngẫu nhiên 12 ký tự)."""
    row = db.get(FieldPhoto, photo_id)
    if row is None:
        raise HTTPException(404, "Không có ảnh này.")
    return Response(row.thumb, media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/api/dossier/{dossier_id}")
def get_dossier(dossier_id: str, request: Request, lang: str = "vi", d: str | None = None,
                viewer: User | None = Depends(auth.optional_user),
                db: Session = Depends(get_session)) -> dict:
    """Công khai theo mã — chia sẻ mã (hoặc QR) là chia sẻ quyền xem. Mã 12 ký
    tự ngẫu nhiên (~60 bit) nên không dò ra được hồ sơ của người khác. `d` = chuỗi
    tiết lộ chọn lọc chủ hồ sơ đưa (vd họ tên) — kiểm với cam kết trong nội dung ký."""
    reqlang.set_lang(lang)
    row = db.get(Dossier, dossier_id)
    if row is None:
        raise HTTPException(404, reqlang.tr("Không có hồ sơ nào mang mã này.",
                                            "No dossier with this ID."))
    # 3/12/2026: đếm lượt BÊN KHÁC mở để kiểm (services/dossier_checks.py) — chủ hồ sơ thấy người mua thật sự kiểm.
    dossier_checks.record(db, row.id, request, "web", owner_id=row.user_id, viewer_id=viewer.id if viewer else None,
                          viewer_role=viewer.role if viewer else None)
    out = _payload(db, row, d)
    out["checks"] = dossier_checks.summary(db, row.id)
    return out


@router.get("/api/dossier/{dossier_id}/anchor")
def get_dossier_anchor(dossier_id: str, db: Session = Depends(get_session)) -> dict:
    """CHỈ trạng thái neo Bitcoin + đường kiểm toán (23/12/2026) — cho /kiem kiểm độc lập. KHÔNG đếm là một lượt xem hồ sơ
    (dossier_checks): người kiểm tệp ở /kiem chưa mở trang hồ sơ, và đây là đường chỉ đọc mã băm, không có nội dung hồ sơ."""
    row = db.get(Dossier, dossier_id)
    if row is None:
        raise HTTPException(404, "Không có hồ sơ nào mang mã này.")
    try:
        return {"id": row.id, "seq": row.seq, "anchor": anchor.for_seq(db, row.seq)}
    except (ValueError, IndexError, KeyError, TypeError):
        return {"id": row.id, "seq": row.seq, "anchor": None}


@router.get("/api/dossier/{dossier_id}/snapshot")
def dossier_snapshot(dossier_id: str, db: Session = Depends(get_session)) -> dict:
    """CHỈ PHẦN ĐÓNG BĂNG (5/12/2026) — cho bộ đệm của trang web (Vercel): người mua quét QR lúc máy chủ miễn phí đang ngủ
    vẫn thấy hồ sơ ngay và trình duyệt tự kiểm chữ ký số; bốn phép kiểm của máy chủ đến sau qua GET /api/dossier/{id}.
    KHÔNG đếm lượt kiểm (bộ đệm gọi, không phải người), KHÔNG chạy kiểm, KHÔNG có trường tiết lộ chọn lọc."""
    row = db.get(Dossier, dossier_id)
    if row is None:
        raise HTTPException(404, reqlang.tr("Không có hồ sơ nào mang mã này.", "No dossier with this ID."))
    return _frozen(db, row)


@router.get("/api/dossier/{dossier_id}/vc")
def dossier_vc(dossier_id: str, lang: str = "vi", db: Session = Depends(get_session)) -> Response:
    """Hồ sơ dạng W3C Verifiable Credential 2.0 (eddsa-jcs-2022, người ký did:key) — services/vc.py. Chỉ xuất khi hồ sơ qua
    đủ bốn phép kiểm. Ký bằng khoá hiện hành lúc xuất; bên trong giữ mã băm + chữ ký gốc trong sổ để đối chiếu chéo."""
    from cryptography.hazmat.primitives import serialization

    from app.services import vc
    reqlang.set_lang(lang)
    row = db.get(Dossier, dossier_id)
    if row is None:
        raise HTTPException(404, reqlang.tr("Không có hồ sơ nào mang mã này.", "No dossier with this ID."))
    if not dossier.verify_row(db, row).get("valid"):
        raise HTTPException(409, reqlang.tr("Hồ sơ không qua kiểm chứng — không xuất dạng VC.",
                                            "The dossier failed verification — no VC export."))
    priv, _kid, _src = signing.current_key(db)
    pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    cred = vc.dossier_credential(dossier.document(row, db), f"{onetap.base_url()}/h/{row.id}")
    cred = vc.add_proof({**cred, "issuer": vc.did_key(pub)}, priv)
    return Response(content=json.dumps(cred, ensure_ascii=False, indent=1), media_type="application/vc",
                    headers={"Content-Disposition": f'attachment; filename="terratwin-{row.id}.vc.json"'})


@router.get("/api/dossier/{dossier_id}/ladm")
def dossier_ladm(dossier_id: str, lang: str = "vi", db: Session = Depends(get_session)) -> Response:
    """Hồ sơ dạng ISO 19152 LADM (6/12/2026) — services/ladm.py: bản xem theo lớp lõi LADM dựng TỪ nội dung đã ký, truy
    về chữ ký gốc. Chỉ xuất khi hồ sơ qua đủ bốn phép kiểm. Không đếm lượt kiểm (tải tệp, không phải mở để kiểm)."""
    from app.services import ladm
    reqlang.set_lang(lang)
    row = db.get(Dossier, dossier_id)
    if row is None:
        raise HTTPException(404, reqlang.tr("Không có hồ sơ nào mang mã này.", "No dossier with this ID."))
    if not dossier.verify_row(db, row).get("valid"):
        raise HTTPException(409, reqlang.tr("Hồ sơ không qua kiểm chứng — không xuất dạng LADM.",
                                            "The dossier failed verification — no LADM export."))
    doc = dossier.document(row, db)
    if (doc["facts"] or {}).get("kind") == "lot_certificate":
        raise HTTPException(422, reqlang.tr("Chứng thư lô hàng không phải một thửa đất — không có đơn vị không gian để xuất LADM.",
                                            "A lot certificate is not a land parcel — there is no spatial unit to export as LADM."))
    out = ladm.from_document(doc, f"{onetap.base_url()}/h/{row.id}")
    return Response(content=json.dumps(out, ensure_ascii=False, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="terratwin-{row.id}.ladm.json"'})


@router.get("/api/dossier/{dossier_id}/disclosure")
def dossier_disclosure(dossier_id: str, user: User = Depends(auth.current_user),
                       db: Session = Depends(get_session)) -> dict:
    """Chuỗi tiết lộ chọn lọc — CHỈ chủ hồ sơ (người phát hành, đã đăng nhập)."""
    row = db.get(Dossier, dossier_id)
    if row is None or row.user_id != user.id or not row.private_json:
        raise HTTPException(404, reqlang.tr("Không có phần riêng của hồ sơ này.", "No private part for this dossier."))
    token = disclosure.encode_token(json.loads(row.private_json))
    return {"token": token, "url": f"{onetap.base_url()}/h/{row.id}?d={token}"}


# ------------------------------------------------------------------ sổ minh bạch (RFC 6962)

@router.get("/api/log/sth")
def log_head(db: Session = Depends(get_session)) -> dict:
    """Đầu cây đã ký: kích thước sổ + gốc Merkle + chữ ký. Bên thứ ba lưu lại."""
    return translog.head(db)


@router.get("/api/log/inclusion")
def log_inclusion(seq: int, tree_size: int | None = None, db: Session = Depends(get_session)) -> dict:
    try:
        return translog.inclusion(db, seq, tree_size)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/api/log/consistency")
def log_consistency(first: int, second: int | None = None, db: Session = Depends(get_session)) -> dict:
    """Bằng chứng cây kích thước `second` chứa NGUYÊN VẸN cây kích thước `first`."""
    try:
        return translog.consistency(db, first, second)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/api/dossier/verify")
def verify_dossier_file(doc: dict, request: Request, lang: str = "vi",
                        viewer: User | None = Depends(auth.optional_user),
                        db: Session = Depends(get_session)) -> dict:
    """Kiểm một TỆP hồ sơ (bản JSON đã tải về) với sổ đăng ký."""
    reqlang.set_lang(lang)
    out = dossier.verify_document(db, doc)
    row = db.get(Dossier, str(doc.get("id") or "")) if isinstance(doc, dict) else None
    if row is not None:
        dossier_checks.record(db, row.id, request, "file", owner_id=row.user_id, viewer_id=viewer.id if viewer else None,
                          viewer_role=viewer.role if viewer else None)
    return out


@router.get("/api/dossiers/mine")
def my_dossiers(lang: str = "vi", user: User = Depends(auth.current_user), db: Session = Depends(get_session)) -> dict:
    """HỒ SƠ CỦA TÔI (4/12/2026) — trước đây phát hành xong mà mất link là không tìm lại được, và người bán không có chỗ quay
    lại xem "đã được người khác kiểm mấy lần" (vòng lan truyền đứt). Chỉ hồ sơ của CHÍNH tài khoản, mới nhất trước, ≤ 200."""
    reqlang.set_lang(lang)
    rows = db.execute(select(Dossier).where(Dossier.user_id == user.id).order_by(Dossier.seq.desc()).limit(200)).scalars().all()
    counts = dossier_checks.counts(db, [r.id for r in rows])
    base = onetap.base_url()
    items = []
    for r in rows:
        try:
            f = json.loads(r.facts_json or "{}")
        except ValueError:
            f = {}
        kind = f.get("kind") or "land"
        title = ((f.get("plot") or {}).get("ref") if kind == "eudr_plot" else
                 (f.get("lot") or {}).get("ref") if kind == "lot_certificate" else None) or f"{r.lat:.5f}, {r.lon:.5f}"
        items.append({"id": r.id, "seq": r.seq, "issued_at": r.created_at.isoformat(timespec="seconds") + "Z", "kind": kind,
                      "title": title, "checks": counts.get(r.id, 0), "url": f"{base}/h/{r.id}"})
    return {"items": items, "total_checks": sum(counts.values())}


@router.get("/api/dossiers/log")
def dossier_log(limit: int = 100, db: Session = Depends(get_session)) -> dict:
    """Sổ đăng ký công khai: mã băm + chữ ký + thời điểm, KHÔNG nội dung/toạ độ."""
    return dossier.public_log(db, limit=max(1, min(limit, 1000)))


@router.get("/api/dossiers/keys")
def dossier_keys(db: Session = Depends(get_session)) -> dict:
    """Khoá công khai để tự kiểm chữ ký — không bao giờ kèm phần bí mật."""
    signing.current_key(db)          # bảo đảm khoá hiện hành đã được đăng ký
    return {"algorithm": signing.ALGORITHM, "keys": signing.public_keys(db),
            "how_to_verify": reqlang.tr(
                "Chữ ký Ed25519 ký lên chuỗi ASCII entry_hash (64 ký tự hex). Kiểm "
                "bằng khoá công khai (32 byte, base64) có key_id tương ứng.",
                "The Ed25519 signature covers the ASCII entry_hash (64 hex chars). "
                "Verify it with the public key (32 bytes, base64) of the matching key_id.")}


SCHEMA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "schema", "terratwin-document-1.schema.json")


@router.get("/api/dossiers/schema")
def dossier_schema() -> Response:
    """Lược đồ JSON (draft 2020-12) của tệp hồ sơ tải về — ba loại nội dung chung một phong bì. Bản gốc nằm trong kho mã
    (đường $id trên GitHub); máy chủ chỉ phát lại đúng tệp đó. Lược đồ kiểm ĐỊNH DẠNG; toàn vẹn kiểm bằng ops/verify_dossier.py."""
    with open(SCHEMA_FILE, "rb") as f:
        body = f.read()
    return Response(body, media_type="application/schema+json",
                    headers={"Cache-Control": "public, max-age=3600"})
