"""v1.63.0 — toạ độ góc thửa trên sổ đỏ (VN-2000) → vị trí thật. Đối chiếu bộ điểm tạo bằng PROJ/EPSG:6960 (QĐ 05/2007)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.services import vn2000 as v

REF = json.loads((Path(__file__).parent / "data_vn2000_ref.json").read_text(encoding="utf-8"))


def test_khop_proj_duoi_1cm_ca_17_kinh_tuyen():
    worst = max(v._dist_m(p["lat"], p["lon"], *v.to_wgs84(p["X"], p["Y"], p["lon0"])) for p in REF["points"])
    assert worst < 0.01 and len({p["lon0"] for p in REF["points"]}) == 17


def test_bang_kinh_tuyen_du_63_tinh():
    assert len(v.MERIDIAN) == 63 and v.MERIDIAN["Hà Nội"] == 105.0 and v.MERIDIAN["TP Hồ Chí Minh"] == 105.75
    assert v.MERIDIAN["Lâm Đồng"] == 107.75 and v.MERIDIAN["Quảng Ngãi"] == 108.0


def test_chon_tinh_dung_vi_tri_va_khong_doan_khi_mo_ho():
    for pl in REF["plots"]:
        pts = [tuple(c) for c in pl["corners_XY"]]
        r = v.locate(pts, province=pl["province"], here=(pl["lat"], pl["lon"]))
        assert r["ok"] and v._dist_m(pl["lat"], pl["lon"], r["polygon"][0][1], r["polygon"][0][0]) < 0.05
        assert r["here"]["distance_to_centroid_m"] < 30 and not r.get("province_mismatch")
        g = v.locate(pts, here=(pl["lat"] + 0.001, pl["lon"]))          # không chọn tỉnh, có GPS gần thửa
        assert g["ok"] and v.MERIDIAN[g["province"]] == v.MERIDIAN[pl["province"]]
    hn = [tuple(c) for c in REF["plots"][0]["corners_XY"]]
    a = v.locate(hn)                                                   # Hà Nội không gợi ý: Sơn La cũng "nhất quán" → không đoán
    assert not a["ok"] and a["reason"] == "ambiguous" and {"Hà Nội", "Sơn La"} <= {c["province"] for c in a["candidates"]}


def test_dien_tich_va_doc_bang():
    sq = [(2_345_000.0, 560_000.0), (2_345_020.0, 560_000.0), (2_345_020.0, 560_030.0), (2_345_000.0, 560_030.0)]
    r = v.locate(sq, province="Hà Nội", area_m2=650)
    assert r["area_m2_from_coords"] == 600.0 and r["area_diff_pct"] == -7.7
    assert v.parse_points("1 2345678.90 567890.12\n2 2.345.700,10 567.910,55\n3 2345690,5 567930,0\n4 2345678.90 567890.12") == \
        [(2345678.9, 567890.12), (2345700.1, 567910.55), (2345690.5, 567930.0)]
    assert v.province_in_text("tỉnh Lâm Đồng") == "Lâm Đồng" and v.province_in_text("Lâm Đồng, TP Hồ Chí Minh") is None


def test_duong_api():
    from app.main import app
    pl = REF["plots"][1]
    text = "\n".join(f"{i + 1} {x} {y}" for i, (x, y) in enumerate(pl["corners_XY"])) + "\nĐịa chỉ: phường Bến Nghé, TP Hồ Chí Minh"
    with TestClient(app) as c:
        r = c.post("/api/so-do/toa-do", json={"text": text}).json()
    assert r["ok"] and r["province"] == "TP Hồ Chí Minh" and r["n_points"] == 4 and r["how"] == "unique"
    assert r["province_suggested"] == "TP Hồ Chí Minh" and r["skipped_lines"] == []
    with TestClient(app) as c:
        bad = c.post("/api/so-do/toa-do", json={"points": [[1e308, 5e5], [2e6, 5e5], [2e6, 5.1e5]]})
        miss = c.post("/api/so-do/toa-do", json={"text": text.replace(" 603824.54", "")}).json()
    assert bad.status_code == 422 and miss["skipped_lines"] == [3]       # một góc đọc sót → báo, không âm thầm bỏ
