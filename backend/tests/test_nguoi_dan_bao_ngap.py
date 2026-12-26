"""Điểm chặn 1 (26/12/2026): đất đô thị radar mù → lời kể người ở đó. Chỉ công bố khi ≥ 3 người KHÁC NHAU báo trong 1 km."""
from __future__ import annotations

from types import SimpleNamespace as NS

from app.services import ground_flood as gf, reqlang

LAT, LON = 10.04, 106.59


class _Ses:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, _q):
        return NS(all=lambda: self.rows)


def _r(uid, dlat=0.0, on="2024-10-20", sev="vua"):
    return NS(user_id=uid, lat=LAT + dlat, lon=LON, observed_on=on, severity=sev)


def test_duoi_3_nguoi_khong_cong_bo_so():
    reqlang.set_lang("vi")
    g = gf.nearby(_Ses([_r(1), _r(1, on="2023-09-01"), _r(2)]), LAT, LON, user_id=2)
    assert not g["enough"] and g["n_users"] is None and g["mine"]       # 3 bản ghi nhưng chỉ 2 người
    assert "cần ít nhất 3" in g["text"]


def test_du_3_nguoi_trong_ban_kinh():
    reqlang.set_lang("vi")
    g = gf.nearby(_Ses([_r(1), _r(2, on="2025-11-03", sev="nang"), _r(3, sev="nhe"), _r(4, dlat=0.05)]), LAT, LON)
    assert g["enough"] and g["n_users"] == 3 and g["latest"] == "2025-11"   # người 4 cách ~5,5 km → ngoài 1 km
    assert "3 người dùng" in g["text"] and "11/2025" in g["text"] and "quá đầu gối" in g["text"]
    assert "không phải số đo" in g["text"]
