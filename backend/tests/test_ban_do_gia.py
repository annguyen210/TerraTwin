"""v1.31.0 (đợt G6) — bản đồ giá rao × ngập /gia-dat: dữ liệu tĩnh frontend/public/data/gia-huyen.json (ops/price_map.py) khớp
bảng giá máy chủ dùng (data/price_reference.json) và 1 098 điểm radar."""
import json
from pathlib import Path

from app.services import price_ref

ROOT = Path(__file__).resolve().parents[2]
GH = json.loads((ROOT / "frontend" / "public" / "data" / "gia-huyen.json").read_text(encoding="utf-8"))


def test_moi_huyen_co_gia_khop_bang_may_chu():
    tb = price_ref.table()["districts"]
    priced = [f["properties"] for f in GH["features"] if "m" in f["properties"]]
    assert len(GH["features"]) == 708 and len(priced) == GH["n_priced"] >= 300
    for p in priced:
        s = tb[p["k"]]["bands"]["nho"]
        assert p["n"] == s["n"] >= 20 and p["m"] == round(s["q"][3] / 1e6, 2) and p["lo"] <= p["m"] <= p["hi"]


def test_diem_radar_va_toa_do_trong_viet_nam():
    assert GH["n_radar_points"] == 1098 and 0 < GH["n_radar_wet"] < 1098
    assert sum(f["properties"]["rp"] for f in GH["features"]) <= 1098
    for f in GH["features"]:
        p = f["properties"]
        assert 6 <= p["cy"] <= 24 and 102 <= p["cx"] <= 118 and 0 <= p["rw"] <= p["rp"]   # gồm Hoàng Sa, Trường Sa


def test_gia_cao_ma_radar_thay_nuoc_dung_dinh_nghia():
    by = {f["properties"]["k"]: f["properties"] for f in GH["features"]}
    for k in GH["high_and_wet"]:
        assert by[k]["m"] >= GH["national_median"] and by[k]["rw"] > 0


def test_cam_giang_co_tren_ban_do():
    p = next(f["properties"] for f in GH["features"] if f["properties"]["k"] == "haiduong|camgiang")
    assert p["d"] == "Cẩm Giàng" and p["m"] == 18.5
