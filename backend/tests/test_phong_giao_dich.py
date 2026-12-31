"""v1.68.0 — Phòng giao dịch mua – bán: quyền theo khoá, hỏi – đáp, bước của từng bên, chuỗi băm lộ khi bị sửa, biên bản ký số."""
from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient


def _open(c):
    r = c.post("/api/deal", json={"lat": 20.9716, "lon": 106.2834, "title": "Thửa ven sông"})
    assert r.status_code == 200, r.text
    d = r.json()
    return d["id"], {"X-Deal-Key": d["buyer_key"]}, {"X-Deal-Key": d["seller_key"]}


def test_khoa_quyet_dinh_vai_tro_va_sai_khoa_khong_lo_phong():
    from app.main import app
    with TestClient(app) as c:
        rid, buyer, seller = _open(c)
        assert c.get(f"/api/deal/{rid}", headers=buyer).json()["role"] == "buyer"
        assert c.get(f"/api/deal/{rid}", headers=seller).json()["role"] == "seller"
        bad = c.get(f"/api/deal/{rid}", headers={"X-Deal-Key": "doan-bua"})
        none = c.get("/api/deal/khongcophong00", headers=buyer)
        assert bad.status_code == 404 and none.status_code == 404 and bad.json() == none.json()   # không dò được mã phòng
        assert c.get(f"/api/deal/{rid}").status_code == 404                                         # không khoá → không vào
        # máy chủ chỉ giữ mã băm của khoá, không giữ khoá
        from app.db import DealRoom, SessionLocal
        s = SessionLocal()
        room = s.get(DealRoom, rid)
        assert room.buyer_key_hash == hashlib.sha256(buyer["X-Deal-Key"].encode()).hexdigest()
        assert buyer["X-Deal-Key"] not in (room.buyer_key_hash, room.seller_key_hash)
        s.close()


def test_hoi_dap_buoc_va_tai_lieu_chi_ma_bam():
    from app.main import app
    with TestClient(app) as c:
        rid, buyer, seller = _open(c)
        v = c.post(f"/api/deal/{rid}/event", headers=buyer, json={"kind": "question", "body": {"text": "Sổ có đang thế chấp không?"}}).json()
        qid = v["questions"][0]["id"]
        # người hỏi không tự trả lời câu của mình
        assert c.post(f"/api/deal/{rid}/event", headers=buyer, json={"kind": "answer", "body": {"qid": qid, "text": "Không"}}).status_code == 422
        v = c.post(f"/api/deal/{rid}/event", headers=seller, json={"kind": "answer", "body": {"qid": qid, "text": "Không, đã giải chấp 3/2026"}}).json()
        assert v["questions"][0]["answers"][0]["role"] == "seller"
        # bước chỉ "xong cả hai bên" khi CẢ HAI cùng đánh dấu
        v = c.post(f"/api/deal/{rid}/event", headers=buyer, json={"kind": "step", "body": {"step": "xem_dat", "done": True}}).json()
        st = {s["code"]: s for s in v["steps"]}
        assert st["xem_dat"]["buyer"] and not st["xem_dat"]["seller"] and not st["xem_dat"]["both"]
        v = c.post(f"/api/deal/{rid}/event", headers=seller, json={"kind": "step", "body": {"step": "xem_dat", "done": True}}).json()
        assert {s["code"]: s for s in v["steps"]}["xem_dat"]["both"]
        assert c.post(f"/api/deal/{rid}/event", headers=buyer, json={"kind": "step", "body": {"step": "bua"}}).status_code == 422
        # tài liệu: chỉ nhận mã băm SHA-256 + tên, không nhận nội dung tệp
        sha = hashlib.sha256(b"anh so do").hexdigest()
        v = c.post(f"/api/deal/{rid}/event", headers=seller, json={"kind": "doc", "body": {"name": "so-do.jpg", "sha256": sha}}).json()
        assert v["docs"][0]["sha256"] == sha and "content" not in v["docs"][0]
        assert c.post(f"/api/deal/{rid}/event", headers=seller, json={"kind": "doc", "body": {"name": "x", "sha256": "abc"}}).status_code == 422
        assert v["chain"]["ok"] and v["chain"]["n"] == 5


def test_chuoi_bam_lo_khi_sua_va_bien_ban_ky_so():
    from app.db import DealEvent, SessionLocal
    from app.main import app
    with TestClient(app) as c:
        rid, buyer, seller = _open(c)
        c.post(f"/api/deal/{rid}/event", headers=buyer, json={"kind": "note", "body": {"text": "Hẹn xem đất sáng thứ Bảy"}})
        c.post(f"/api/deal/{rid}/event", headers=seller, json={"kind": "note", "body": {"text": "Đồng ý, 8 giờ"}})
        doc = c.get(f"/api/deal/{rid}/export", headers=buyer).json()
        assert doc["alg"] == "Ed25519" and doc["payload"]["chain_ok"]
        assert c.post("/api/deal/verify", json=doc).json()["valid"] is True
        # sửa một chữ trong biên bản → chữ ký hỏng
        doc["payload"]["events"][0]["body"]["text"] = "Hẹn xem đất chiều Chủ nhật"
        r = c.post("/api/deal/verify", json=doc).json()
        assert r["signature_ok"] is False and r["chain_ok"] is False and r["valid"] is False
        # sửa thẳng trong CSDL → chuỗi băm lộ đúng mục bị sửa
        s = SessionLocal()
        ev = s.query(DealEvent).filter(DealEvent.room_id == rid).order_by(DealEvent.id).first()
        ev.body_json = '{"text":"Hẹn xem đất chiều Chủ nhật"}'
        s.commit()
        bad_id = ev.id
        s.close()
        ch = c.get(f"/api/deal/{rid}", headers=seller).json()["chain"]
        assert ch["ok"] is False and ch["bad"] == bad_id
