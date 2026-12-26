"""Điểm chặn 1 (ra thị trường, 26/12/2026) — ĐẤT ĐÔ THỊ: radar không nhìn thấy nước giữa nhà cửa, mà đây lại là loại đất người
mua hỏi nhiều nhất. Nguồn còn lại có thật là NGƯỜI Ở ĐÓ: "chỗ này ngập tháng 10/2024, nước tới đầu gối".

Dùng lại bảng `observations` (quan sát thực địa, module "flood", outcome "occurred"). Gom theo bán kính quanh điểm và chỉ công
bố khi có ít nhất MIN_USERS người KHÁC NHAU báo — dưới ngưỡng đó không nói số (một hai người báo là truy ngược được ai, và một
tài khoản không được tự mình tạo ra "bằng chứng"). Đây là lời kể, không phải số đo: luôn ghi rõ như vậy, không đổi kết luận
"không đủ dữ liệu" thành "ngập" hay "không ngập".
"""
from __future__ import annotations

import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Observation
from app.services.reqlang import tr

RADIUS_KM = 1.0
MIN_USERS = 3
_SEV = {"nhe": 1, "vua": 2, "nang": 3}
_SEV_TXT = {1: ("tới mắt cá", "ankle-deep"), 2: ("tới đầu gối", "knee-deep"), 3: ("quá đầu gối", "above the knee")}


def _km(la1: float, lo1: float, la2: float, lo2: float) -> float:
    p = math.pi / 180
    a = (math.sin((la2 - la1) * p / 2) ** 2
         + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def nearby(db: Session, lat: float, lon: float, user_id: int | None = None, radius_km: float = RADIUS_KM) -> dict:
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(0.2, math.cos(math.radians(lat))))
    rows = db.execute(select(Observation.user_id, Observation.lat, Observation.lon, Observation.observed_on, Observation.severity)
                      .where(Observation.module_id == "flood", Observation.outcome == "occurred",
                             Observation.lat.between(lat - dlat, lat + dlat), Observation.lon.between(lon - dlon, lon + dlon))
                      ).all()
    rows = [r for r in rows if _km(lat, lon, r.lat, r.lon) <= radius_km]
    users = {r.user_id for r in rows}
    mine = user_id is not None and user_id in users
    out = {"radius_km": radius_km, "min_users": MIN_USERS, "enough": len(users) >= MIN_USERS, "mine": mine,
           "n_users": None, "n_reports": None, "latest": None, "worst": None, "text": ""}
    if not out["enough"]:
        out["text"] = tr(f"Chưa đủ người báo ngập trong bán kính {radius_km:g} km (cần ít nhất {MIN_USERS} người khác nhau mới công bố).",
                         f"Not enough flood reports within {radius_km:g} km yet (at least {MIN_USERS} different people are needed before publishing).")
        return out
    latest = max(r.observed_on for r in rows)
    worst = max((_SEV.get(r.severity or "", 0) for r in rows), default=0)
    y, m = latest[:4], int(latest[5:7])
    sev = _SEV_TXT.get(worst)
    out.update(n_users=len(users), n_reports=len(rows), latest=latest[:7], worst=worst or None)
    out["text"] = tr(
        f"{len(users)} người dùng TerraTwin báo khu vực trong bán kính {radius_km:g} km từng ngập (gần nhất tháng {m}/{y}"
        + (f", nặng nhất nước {sev[0]}" if sev else "") + ") — lời kể của người ở đó, không phải số đo vệ tinh.",
        f"{len(users)} TerraTwin users report flooding within {radius_km:g} km (latest {m}/{y}"
        + (f", worst {sev[1]}" if sev else "") + ") — accounts from people there, not satellite measurements.")
    return out
