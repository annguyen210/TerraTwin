"""PHÒNG GIAO DỊCH MUA – BÁN ĐẤT (v1.68.0).

Nỗi lo lớn nhất khi mua đất ở Việt Nam là mất cọc, bị dẫn đi xem một mảnh nhưng sổ là mảnh khác, hoặc giấy tờ đưa ra lúc đầu khác
giấy tờ lúc công chứng. Phòng giao dịch là MỘT link chung cho hai bên: cùng xem bằng chứng của thửa, người mua hỏi – người bán trả
lời, mỗi bước (xem đất → hỏi văn phòng đăng ký → đặt cọc → công chứng → sang tên) mỗi bên tự đánh dấu, có giờ.

Ba nguyên tắc:
  · KHÔNG cần tài khoản — mỗi bên một KHOÁ bí mật trong link (đặt sau dấu # nên không vào nhật ký máy chủ); chỉ lưu SHA-256 của khoá.
  · KHÔNG lưu giấy tờ — trình duyệt tự tính SHA-256 của tệp (ảnh sổ, hợp đồng cọc); máy chủ chỉ giữ mã băm + tên. Về sau hai bên
    kiểm "có đúng tệp đã đưa lúc đầu không" mà tệp không rời máy.
  · NHẬT KÝ NỐI CHUỖI BĂM — sửa / xoá một mục là lộ ngay; biên bản xuất ra ký Ed25519 (khoá ký của Hồ sơ đất số).
Đây là nhật ký hai bên tự ghi, KHÔNG thay hợp đồng công chứng hay thủ tục ở cơ quan đăng ký đất đai.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timezone

from app.services.reqlang import tr

MAX_EVENTS = 400
ROLES = ("buyer", "seller")
KINDS = ("step", "question", "answer", "doc", "note")

# (mã, tiêu đề vi/en, vì sao vi/en) — căn cứ ghi để hai bên biết bước nào bắt buộc theo luật
STEPS = [
    ("xem_dat", ("Xem đất tận nơi, đúng thửa trên sổ", "Visit the land — the exact plot on the certificate"),
     ("Đối chiếu bảng toạ độ trên sổ với chỗ đang đứng (TerraTwin: “Sổ ghi thửa này ở đâu?”).",
      "Match the certificate's coordinate table with where you stand (TerraTwin: “Where does the certificate put this plot?”).")),
    ("hoi_vpdk", ("Hỏi Văn phòng đăng ký đất đai", "Ask the land registration office"),
     ("Thế chấp, kê biên, tranh chấp, quy hoạch, sổ còn hiệu lực — chỉ cơ quan đăng ký trả lời được (phiếu Mẫu 14, Nghị định 151/2025).",
      "Mortgage, seizure, disputes, zoning, certificate validity — only the registry can answer (Form 14, Decree 151/2025).")),
    ("dat_coc", ("Đặt cọc bằng văn bản", "Pay the deposit in writing"),
     ("Đặt cọc theo Điều 328 Bộ luật Dân sự 2015 — ghi rõ số tiền, hạn công chứng, trường hợp hoàn cọc / mất cọc.",
      "Deposit under Article 328 of the 2015 Civil Code — state the amount, the notarisation deadline, refund / forfeit cases.")),
    ("cong_chung", ("Công chứng hợp đồng chuyển nhượng", "Notarise the transfer contract"),
     ("Hợp đồng chuyển nhượng quyền sử dụng đất phải công chứng hoặc chứng thực (Luật Đất đai 2024).",
      "A land-use-right transfer contract must be notarised or certified (Land Law 2024).")),
    ("sang_ten", ("Đăng ký biến động — sang tên", "Register the change — transfer of title"),
     ("Nộp hồ sơ đăng ký biến động trong 30 ngày kể từ ngày ký hợp đồng (Luật Đất đai 2024).",
      "File the change registration within 30 days of signing (Land Law 2024).")),
]
STEP_CODES = tuple(c for c, *_ in STEPS)


def _iso(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def genesis(room) -> str:
    return _sha(f"terratwin-deal|{room.id}|{_iso(room.created_at)}|{room.lat:.6f},{room.lon:.6f}")


def event_hash(prev: str, at: datetime, role: str, kind: str, body: dict) -> str:
    return _sha(prev + _canon({"at": _iso(at), "role": role, "kind": kind, "body": body}))


def create(db, lat: float, lon: float, title: str = "", user_id: int | None = None):
    from app.db import DealRoom
    buyer_key, seller_key = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
    room = DealRoom(id=secrets.token_hex(8), lat=round(lat, 6), lon=round(lon, 6), title=(title or "").strip()[:160],
                    buyer_key_hash=_sha(buyer_key), seller_key_hash=_sha(seller_key), user_id=user_id,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0))
    db.add(room)
    db.commit()
    return room, buyer_key, seller_key


def role_for(room, key: str | None) -> str | None:
    if not key:
        return None
    h = _sha(key)
    if hmac.compare_digest(h, room.buyer_key_hash):
        return "buyer"
    if hmac.compare_digest(h, room.seller_key_hash):
        return "seller"
    return None


def _events(db, room_id: str):
    from app.db import DealEvent
    return db.query(DealEvent).filter(DealEvent.room_id == room_id).order_by(DealEvent.id).all()


class BadEvent(ValueError):
    pass


def _clean(kind: str, body: dict, role: str, events) -> dict:
    def text(key: str, lo: int, hi: int) -> str:
        v = str(body.get(key) or "").strip()
        if not lo <= len(v) <= hi:
            raise BadEvent(tr(f"Nội dung cần {lo}–{hi} ký tự.", f"Text must be {lo}–{hi} characters."))
        return v
    if kind == "step":
        step = str(body.get("step") or "")
        if step not in STEP_CODES:
            raise BadEvent(tr("Bước không hợp lệ.", "Unknown step."))
        return {"step": step, "done": bool(body.get("done", True)), "note": str(body.get("note") or "").strip()[:280]}
    if kind == "question":
        return {"text": text("text", 3, 500)}
    if kind == "answer":
        try:
            qid = int(body.get("qid"))
        except (TypeError, ValueError):
            raise BadEvent(tr("Thiếu câu hỏi được trả lời.", "Missing the question being answered.")) from None
        q = next((e for e in events if e.id == qid and e.kind == "question"), None)
        if q is None:
            raise BadEvent(tr("Không thấy câu hỏi này trong phòng.", "That question isn't in this room."))
        if q.role == role:
            raise BadEvent(tr("Câu hỏi của bên kia mới trả lời được.", "Only the other party's questions can be answered."))
        return {"qid": qid, "text": text("text", 1, 1000)}
    if kind == "doc":
        sha = str(body.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise BadEvent(tr("Mã băm SHA-256 không hợp lệ.", "Invalid SHA-256 hash."))
        return {"sha256": sha, "name": text("name", 1, 120), "note": str(body.get("note") or "").strip()[:200]}
    if kind == "note":
        return {"text": text("text", 1, 1000)}
    raise BadEvent(tr("Loại mục không hợp lệ.", "Unknown entry type."))


def add_event(db, room, role: str, kind: str, body: dict):
    from app.db import DealEvent
    if role not in ROLES:
        raise BadEvent("role")
    events = _events(db, room.id)
    if len(events) >= MAX_EVENTS:
        raise BadEvent(tr("Phòng đã đủ 400 mục — xuất biên bản rồi mở phòng mới.", "The room is full (400 entries) — export it and open a new one."))
    clean = _clean(kind, body or {}, role, events)
    prev = events[-1].hash if events else genesis(room)
    at = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    ev = DealEvent(room_id=room.id, at=at, role=role, kind=kind, body_json=_canon(clean), prev_hash=prev,
                   hash=event_hash(prev, at, role, kind, clean))
    db.add(ev)
    db.commit()
    return ev


def verify_chain(room, events) -> dict:
    """Tính lại từng mắt xích. bad = id mục đầu tiên không khớp (bị sửa / xoá / chèn) — None khi chuỗi nguyên vẹn."""
    prev = genesis(room)
    for e in events:
        body = json.loads(e.body_json or "{}")
        if e.prev_hash != prev or e.hash != event_hash(prev, e.at, e.role, e.kind, body):
            return {"ok": False, "bad": e.id, "n": len(events)}
        prev = e.hash
    return {"ok": True, "bad": None, "n": len(events), "head": prev}


def view(db, room, role: str) -> dict:
    events = _events(db, room.id)
    items = [{"id": e.id, "at": _iso(e.at), "role": e.role, "kind": e.kind, "body": json.loads(e.body_json or "{}"), "hash": e.hash}
             for e in events]
    steps = []
    for code, title, why in STEPS:
        mark = {r: None for r in ROLES}
        for it in items:
            if it["kind"] == "step" and it["body"]["step"] == code:
                mark[it["role"]] = {"at": it["at"], "note": it["body"].get("note") or ""} if it["body"]["done"] else None
        steps.append({"code": code, "title": tr(*title), "why": tr(*why), "buyer": mark["buyer"], "seller": mark["seller"],
                      "both": bool(mark["buyer"] and mark["seller"])})
    answers: dict[int, list] = {}
    for it in items:
        if it["kind"] == "answer":
            answers.setdefault(it["body"]["qid"], []).append({"at": it["at"], "role": it["role"], "text": it["body"]["text"]})
    questions = [{"id": it["id"], "at": it["at"], "role": it["role"], "text": it["body"]["text"], "answers": answers.get(it["id"], [])}
                 for it in items if it["kind"] == "question"]
    docs = [{"id": it["id"], "at": it["at"], "role": it["role"], **it["body"]} for it in items if it["kind"] == "doc"]
    notes = [{"id": it["id"], "at": it["at"], "role": it["role"], "text": it["body"]["text"]} for it in items if it["kind"] == "note"]
    return {"id": room.id, "role": role, "lat": room.lat, "lon": room.lon, "title": room.title, "created_at": _iso(room.created_at),
            "steps": steps, "questions": questions, "docs": docs, "notes": notes, "log": items,
            "chain": verify_chain(room, events), "max_events": MAX_EVENTS,
            "note": tr("Nhật ký hai bên tự ghi, nối chuỗi băm — KHÔNG thay hợp đồng công chứng hay thủ tục ở cơ quan đăng ký đất đai. "
                       "Giấy tờ không lưu ở đây: chỉ mã băm do máy bạn tự tính.",
                       "A log both parties write, hash-chained — it does NOT replace a notarised contract or the land registry's procedures. "
                       "Documents are not stored here: only hashes your own device computes.")}


def export(db, room) -> dict:
    """Biên bản: toàn bộ nhật ký + đầu chuỗi băm, ký Ed25519 bằng khoá ký của Hồ sơ đất số (services/signing)."""
    from app.services import signing
    events = _events(db, room.id)
    chain = verify_chain(room, events)
    payload = {"type": "terratwin-deal-room/v1", "room": room.id, "lat": room.lat, "lon": room.lon, "title": room.title,
               "created_at": _iso(room.created_at), "genesis": genesis(room),
               "events": [{"id": e.id, "at": _iso(e.at), "role": e.role, "kind": e.kind, "body": json.loads(e.body_json or "{}"),
                           "prev_hash": e.prev_hash, "hash": e.hash} for e in events],
               "head": chain.get("head"), "chain_ok": chain["ok"],
               "exported_at": _iso(datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0))}
    sig, kid = signing.sign(db, _canon(payload).encode("utf-8"))
    return {"payload": payload, "signature": sig, "key_id": kid, "alg": "Ed25519",
            "how_to_verify": tr("Gửi tệp này tới /api/deal/verify (hoặc kiểm chữ ký Ed25519 trên JSON chuẩn hoá của payload bằng khoá "
                                "công khai ở /api/dossiers/keys), rồi tính lại chuỗi băm từ genesis.",
                                "POST this file to /api/deal/verify (or check the Ed25519 signature over the canonical JSON of payload "
                                "with the public key at /api/dossiers/keys), then recompute the hash chain from genesis.")}


def verify_export(db, doc: dict) -> dict:
    from app.services import signing
    payload = doc.get("payload") or {}
    try:
        sig_ok = signing.verify(db, _canon(payload).encode("utf-8"), str(doc.get("signature") or ""), str(doc.get("key_id") or ""))
    except Exception:  # noqa: BLE001 — chữ ký hỏng / khoá lạ = không hợp lệ, không phải lỗi máy chủ
        sig_ok = False
    prev, chain_ok = payload.get("genesis"), True
    for e in payload.get("events") or []:
        if e.get("prev_hash") != prev or e.get("hash") != _sha(prev + _canon({"at": e.get("at"), "role": e.get("role"),
                                                                                "kind": e.get("kind"), "body": e.get("body")})):
            chain_ok = False
            break
        prev = e.get("hash")
    chain_ok = chain_ok and prev == payload.get("head")
    return {"signature_ok": sig_ok, "chain_ok": chain_ok, "valid": sig_ok and chain_ok, "events": len(payload.get("events") or [])}
