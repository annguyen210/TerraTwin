"""ĐỒNG BỘ PHIẾU THỰC ĐỊA NGOẠI TUYẾN (11/12/2026, trang /thuc-dia) — ngoài ruộng hay mất sóng: câu trả lời ghi vào hàng đợi trên
máy, có sóng thì gửi một lô. Mỗi mục phiếu (một câu hỏi ở một thửa) mang:
  · dấu thời gian Lamport (Lamport 1978) — thứ tự nhân quả toàn cục giữa các máy, không cần đồng hồ đồng bộ;
  · đồng hồ vector {máy: số lần sửa} (Fidge / Mattern 1988) — biết hai bản sửa có quan hệ trước–sau hay ĐỒNG THỜI.
Gộp ở máy chủ:
  · bản tới "sau" bản đang lưu (đồng hồ vector trội) → thay; bản tới "trước" (cũ, gửi lại) → bỏ;
  · ĐỒNG THỜI (hai người cùng đội trả lời cùng câu, không ai thấy bản kia) → giữ bản có (Lamport, máy) lớn hơn để mọi máy hội tụ
    cùng một kết quả, NHƯNG ghi xung đột kèm cả hai câu trả lời — trang báo để người xem quyết, không im lặng ghi đè.
Bản thắng mới ghi sang dữ liệu dùng chung: câu hỏi đợt nước → xác nhận đợt nước (/api/water/confirm), ca đối chứng "có ngập" →
quan sát thực địa (/api/observations). Mọi bước tất định (cùng lô → cùng kết quả).
"""
from __future__ import annotations

import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

KEY_RE = re.compile(r"^(ev:-?\d+\.\d+,-?\d+\.\d+:\d{4}-\d{2}-\d{2}|ctl:-?\d+\.\d+,-?\d+\.\d+)$")
EVENT_VALUES = {"yes", "no", "unsure"}
MAX_ENTRIES = 200


def vc_compare(a: dict[str, int], b: dict[str, int]) -> str:
    """'equal' | 'before' (a xảy ra trước b) | 'after' | 'concurrent'."""
    ks = set(a) | set(b)
    le = all(a.get(k, 0) <= b.get(k, 0) for k in ks)
    ge = all(a.get(k, 0) >= b.get(k, 0) for k in ks)
    if le and ge:
        return "equal"
    if le:
        return "before"
    if ge:
        return "after"
    return "concurrent"


def vc_merge(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    return {k: max(a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b)}


def valid_value(key: str, value) -> bool:
    if key.startswith("ev:"):
        return value in EVENT_VALUES
    return isinstance(value, dict) and (value.get("flooded") is False or
                                        (value.get("flooded") is True and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value.get("date", "")))))


def _side_effect(db: Session, user, entry, value) -> str | None:
    """Ghi bản thắng sang dữ liệu dùng chung qua đúng hàm của endpoint sẵn có. Trả lỗi (chuỗi) nếu không ghi được.
    Ca đối chứng giữ ĐÚNG MỘT quan sát cho mỗi mục phiếu (rà mã PR #89): sửa ngày hay đổi sang "không ngập" thì gỡ quan sát cũ
    (và ca kiểm mùa lũ gắn với nó) trước — không để sự thật mặt đất cũ còn hiệu lực."""
    from fastapi import HTTPException
    key = entry.key
    lat, lon = (float(x) for x in key.split(":")[1].split(","))
    try:
        if key.startswith("ev:"):
            from app.routes_water import ConfirmIn, water_confirm
            water_confirm(ConfirmIn(lat=lat, lon=lon, event_start=key.split(":")[2], answer=value), user, db)
            return None
        from app.db import Observation, SeasonCase
        if entry.obs_id is not None:
            db.query(SeasonCase).filter(SeasonCase.observation_id == entry.obs_id).delete()
            db.query(Observation).filter(Observation.id == entry.obs_id, Observation.user_id == user.id).delete()
            entry.obs_id = None
            db.flush()
        if value.get("flooded"):
            from app.routes_learn import ObservationIn, add_observation
            o = add_observation(ObservationIn(location={"lat": lat, "lon": lon}, module_id="flood", observed_on=value["date"],
                                              outcome="occurred", note="Thực địa (đồng bộ ngoại tuyến): ca đối chứng — radar không thấy đợt này"),
                                user, db)
            entry.obs_id = o.id
        db.commit()
    except HTTPException as e:
        return str(e.detail)
    return None


def sync(db: Session, user, device: str, entries: list[dict]) -> dict:
    from app.db import FieldEntry
    rows = {r.key: r for r in db.execute(select(FieldEntry).where(FieldEntry.user_id == user.id)).scalars()}
    results = []
    # Áp theo thứ tự Lamport (rồi máy, rồi khoá) — cùng lô luôn ra cùng kết quả
    for e in sorted(entries, key=lambda e: (e["lamport"], device, e["key"])):
        k, v, lam, vc = e["key"], e["value"], int(e["lamport"]), {str(a): int(b) for a, b in e["vclock"].items()}
        cur = rows.get(k)
        status, conflict = "applied", None
        if cur is not None:
            rel = vc_compare(vc, json.loads(cur.vclock))
            if rel == "before" or (rel == "equal" and json.loads(cur.value) == v):
                results.append({"key": k, "status": "stale"})
                continue
            if rel == "equal":
                # Cùng đồng hồ mà khác giá trị: hai bản sửa không biết nhau (vd hai tab dùng chung bộ nhớ) — không bỏ im lặng,
                # giữ bản đang lưu và ghi xung đột để người dùng chốt (rà mã PR #89).
                cur.conflict = json.dumps({"stored": {"value": json.loads(cur.value), "device": cur.device, "lamport": cur.lamport},
                                           "incoming": {"value": v, "device": device, "lamport": lam}}, ensure_ascii=False)
                results.append({"key": k, "status": "conflict_kept_stored"})
                continue
            if rel == "concurrent":
                conflict = {"stored": {"value": json.loads(cur.value), "device": cur.device, "lamport": cur.lamport},
                            "incoming": {"value": v, "device": device, "lamport": lam}}
                if (lam, device) < (cur.lamport, cur.device):          # LWW theo (Lamport, máy): bản đang lưu thắng
                    cur.vclock = json.dumps(vc_merge(vc, json.loads(cur.vclock)), sort_keys=True)
                    cur.conflict = json.dumps(conflict, ensure_ascii=False)
                    results.append({"key": k, "status": "conflict_kept_stored"})
                    continue
                status = "conflict_incoming_won"
            merged = vc_merge(vc, json.loads(cur.vclock))
        else:
            merged = vc
            cur = FieldEntry(user_id=user.id, key=k)
            db.add(cur)
            rows[k] = cur
        cur.value, cur.lamport, cur.device = json.dumps(v, ensure_ascii=False), lam, device
        cur.vclock = json.dumps(merged, sort_keys=True)
        cur.conflict = json.dumps(conflict, ensure_ascii=False) if conflict else None
        db.flush()
        err = _side_effect(db, user, cur, v)
        results.append({"key": k, "status": status, **({"error": err} if err else {})})
    db.commit()
    state = [{"key": r.key, "value": json.loads(r.value), "lamport": r.lamport, "device": r.device,
              "vclock": json.loads(r.vclock), "conflict": json.loads(r.conflict) if r.conflict else None}
             for r in sorted(rows.values(), key=lambda r: r.key)]
    return {"results": results, "state": state, "lamport": max([r.lamport for r in rows.values()] or [0])}
