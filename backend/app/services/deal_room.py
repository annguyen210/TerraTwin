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
DEAL_TYPE = "terratwin-deal-room/v1"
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


def event_hash(prev: str, seq: int, at: str, role: str, kind: str, body: dict) -> str:
    """Mã băm một mục — gồm cả SỐ THỨ TỰ (đổi thứ tự / số mục cũng lộ); `at` là chuỗi ISO đã chuẩn hoá."""
    return _sha(prev + _canon({"seq": seq, "at": at, "role": role, "kind": kind, "body": body}))


def _body(e) -> dict | None:
    """Nội dung một mục; hỏng (không phải JSON / không phải đối tượng) → None — phòng vẫn mở được, chuỗi báo đúng mục hỏng."""
    try:
        b = json.loads(e.body_json or "{}")
    except (TypeError, ValueError):
        return None
    return b if isinstance(b, dict) else None


def create(db, lat: float, lon: float, title: str = ""):
    from app.db import DealRoom
    buyer_key, seller_key = secrets.token_urlsafe(18), secrets.token_urlsafe(18)
    room = DealRoom(id=secrets.token_hex(8), lat=round(lat, 6), lon=round(lon, 6), title=(title or "").strip()[:160],
                    buyer_key_hash=_sha(buyer_key), seller_key_hash=_sha(seller_key),
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0))
    room.head_hash, room.n_events = genesis(room), 0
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
        done = body.get("done", True)
        if not isinstance(done, bool):        # "false" (chuỗi) không được hiểu thành ĐÃ XONG (rà mã PR #167)
            raise BadEvent(tr("“done” phải là true / false.", "“done” must be true / false."))
        return {"step": step, "done": done, "note": str(body.get("note") or "").strip()[:280]}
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
        # trỏ tới câu hỏi bằng MÃ BĂM của nó (nằm trong chuỗi) chứ không bằng id dòng CSDL — đổi id không làm câu trả lời "rơi" (rà mã PR #167)
        return {"q": q.hash, "text": text("text", 1, 1000)}
    if kind == "doc":
        sha = str(body.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise BadEvent(tr("Mã băm SHA-256 không hợp lệ.", "Invalid SHA-256 hash."))
        return {"sha256": sha, "name": text("name", 1, 120), "note": str(body.get("note") or "").strip()[:200]}
    if kind == "note":
        return {"text": text("text", 1, 1000)}
    raise BadEvent(tr("Loại mục không hợp lệ.", "Unknown entry type."))


def add_event(db, room, role: str, kind: str, body: dict):
    """Thêm một mục. Hai bên ghi cùng lúc → ràng buộc (room_id, prev_hash) / (room_id, seq) chặn mục thứ hai; mục đó THỬ LẠI trên đầu
    chuỗi mới (tối đa 4 lần) — chuỗi không bao giờ rẽ nhánh. Đầu chuỗi + số mục ghi vào phòng trong CÙNG giao dịch."""
    from sqlalchemy.exc import IntegrityError

    from app.db import DealEvent, DealRoom
    if role not in ROLES:
        raise BadEvent("role")
    for _attempt in range(4):
        db.expire_all()
        events = _events(db, room.id)
        if len(events) >= MAX_EVENTS:
            raise BadEvent(tr("Phòng đã đủ 400 mục — xuất biên bản rồi mở phòng mới.", "The room is full (400 entries) — export it and open a new one."))
        clean = _clean(kind, body or {}, role, events)
        prev = events[-1].hash if events else genesis(room)
        seq = (events[-1].seq if events else 0) + 1
        at = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        h = event_hash(prev, seq, _iso(at), role, kind, clean)
        ev = DealEvent(room_id=room.id, seq=seq, at=at, role=role, kind=kind, body_json=_canon(clean), prev_hash=prev, hash=h)
        db.add(ev)
        # đầu chuỗi chỉ tiến khi đúng là đầu cũ (so-và-đổi) — hai giao dịch song song không cùng ghi đè được
        n = db.query(DealRoom).filter(DealRoom.id == room.id, DealRoom.head_hash == prev).update(
            {DealRoom.head_hash: h, DealRoom.n_events: seq}, synchronize_session=False)
        try:
            if n != 1:
                raise IntegrityError("head moved", None, Exception("head moved"))
            db.commit()
            db.refresh(room)
            return ev
        except IntegrityError:
            db.rollback()
    raise BadEvent(tr("Bên kia vừa ghi cùng lúc — thử lại.", "The other side wrote at the same moment — try again."))


def verify_chain(room, events) -> dict:
    """Tính lại từng mắt xích + so với ĐẦU CHUỖI ghi riêng ở phòng. bad = số thứ tự mục đầu tiên không khớp (bị sửa / chèn / hỏng);
    0 = mục CUỐI bị xoá (chuỗi còn lại vẫn liền nhưng ngắn hơn đầu chuỗi đã ghi)."""
    prev = genesis(room)
    for i, e in enumerate(events, start=1):
        body = _body(e)
        if body is None or e.seq != i or e.prev_hash != prev or e.hash != event_hash(prev, e.seq, _iso(e.at), e.role, e.kind, body):
            return {"ok": False, "bad": i, "n": len(events)}
        prev = e.hash
    if prev != (room.head_hash or genesis(room)) or len(events) != (room.n_events or 0):
        return {"ok": False, "bad": 0, "n": len(events), "missing": max(0, (room.n_events or 0) - len(events))}
    return {"ok": True, "bad": None, "n": len(events), "head": prev}


def view(db, room, role: str) -> dict:
    events = _events(db, room.id)
    items = []
    for e in events:
        b = _body(e)
        if b is not None:           # mục hỏng không chiếu ra giao diện — chuỗi băm báo đúng số thứ tự của nó
            items.append({"id": e.id, "seq": e.seq, "at": _iso(e.at), "role": e.role, "kind": e.kind, "body": b, "hash": e.hash})
    steps = []
    for code, title, why in STEPS:
        mark = {r: None for r in ROLES}
        for it in items:
            if it["kind"] == "step" and it["body"].get("step") == code and it["role"] in mark:
                mark[it["role"]] = {"at": it["at"], "note": it["body"].get("note") or ""} if it["body"].get("done") is True else None
        steps.append({"code": code, "title": tr(*title), "why": tr(*why), "buyer": mark["buyer"], "seller": mark["seller"],
                      "both": bool(mark["buyer"] and mark["seller"])})
    answers: dict[str, list] = {}
    for it in items:
        if it["kind"] == "answer" and it["body"].get("q"):
            answers.setdefault(it["body"]["q"], []).append({"at": it["at"], "role": it["role"], "text": str(it["body"].get("text", ""))})
    questions = [{"id": it["id"], "at": it["at"], "role": it["role"], "text": str(it["body"].get("text", "")), "answers": answers.get(it["hash"], [])}
                 for it in items if it["kind"] == "question"]
    docs = [{"id": it["id"], "at": it["at"], "role": it["role"], "name": str(it["body"].get("name", "")),
             "sha256": str(it["body"].get("sha256", "")), "note": str(it["body"].get("note", ""))} for it in items if it["kind"] == "doc"]
    notes = [{"id": it["id"], "at": it["at"], "role": it["role"], "text": str(it["body"].get("text", ""))} for it in items if it["kind"] == "note"]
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
    # toạ độ ghi dạng CHUỖI: JSON của trình duyệt viết 20.0 thành 20 khi tải về — số thực làm hỏng chữ ký của bản chưa sửa (rà mã PR #167)
    payload = {"type": DEAL_TYPE, "room": room.id, "lat": f"{room.lat:.6f}", "lon": f"{room.lon:.6f}", "title": room.title,
               "created_at": _iso(room.created_at), "genesis": genesis(room),
               "events": [{"seq": e.seq, "at": _iso(e.at), "role": e.role, "kind": e.kind, "body": _body(e),
                           "prev_hash": e.prev_hash, "hash": e.hash} for e in events],
               "head": chain.get("head"), "chain_ok": chain["ok"],
               "exported_at": _iso(datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0))}
    sig, kid = signing.sign(db, _canon(payload).encode("utf-8"))
    return {"payload": payload, "signature": sig, "key_id": kid, "alg": "Ed25519",
            "how_to_verify": tr("Gửi tệp này tới /api/deal/verify (hoặc kiểm chữ ký Ed25519 trên JSON chuẩn hoá của payload bằng khoá "
                                "công khai ở /api/dossiers/keys), rồi tính lại chuỗi băm từ genesis.",
                                "POST this file to /api/deal/verify (or check the Ed25519 signature over the canonical JSON of payload "
                                "with the public key at /api/dossiers/keys), then recompute the hash chain from genesis.")}


def verify_export(db, doc) -> dict:
    """Kiểm biên bản: ĐÚNG LOẠI biên bản phòng giao dịch (cùng khoá ký với Hồ sơ đất số — không được nhận nhầm hồ sơ khác), chữ ký
    Ed25519, rồi tính lại chuỗi băm từ genesis tới head. Tệp sai dạng → không hợp lệ, không bao giờ lỗi 500 (rà mã PR #167)."""
    from app.services import signing
    bad = {"signature_ok": False, "chain_ok": False, "valid": False, "events": 0}
    if not isinstance(doc, dict) or not isinstance(doc.get("payload"), dict):
        return bad
    payload = doc["payload"]
    events = payload.get("events")
    if payload.get("type") != DEAL_TYPE or not isinstance(events, list) or not isinstance(payload.get("genesis"), str) \
            or not isinstance(payload.get("room"), str) or not all(isinstance(e, dict) for e in events):
        return {**bad, "reason": "not-a-deal-record"}
    try:
        sig_ok = signing.verify(db, _canon(payload).encode("utf-8"), str(doc.get("signature") or ""), str(doc.get("key_id") or ""))
    except Exception:  # noqa: BLE001 — chữ ký hỏng / khoá lạ = không hợp lệ, không phải lỗi máy chủ
        sig_ok = False
    prev, chain_ok = payload["genesis"], True
    for i, e in enumerate(events, start=1):
        if e.get("seq") != i or e.get("prev_hash") != prev or not isinstance(e.get("body"), dict) or e.get("hash") != event_hash(
                prev, i, str(e.get("at")), str(e.get("role")), str(e.get("kind")), e["body"]):
            chain_ok = False
            break
        prev = e["hash"]
    chain_ok = chain_ok and prev == payload.get("head") and payload.get("chain_ok") is True
    return {"signature_ok": sig_ok, "chain_ok": chain_ok, "valid": sig_ok and chain_ok, "events": len(events)}
