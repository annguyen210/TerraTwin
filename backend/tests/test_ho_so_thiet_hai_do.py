"""v1.58.0 — khối cây trồng của hồ sơ thiệt hại mang kết quả đo độc lập (cổng UNOSAT, ops/damage_ndvi_gate.py)."""
from app.services import damage_report as dr, model_cards, reqlang


def test_ket_qua_cong_da_commit():
    dr.crop_validation.cache_clear()
    v = dr.crop_validation()
    assert v and v["auc"] >= 0.65 and v["auc_ci95"][0] > 0.5
    assert v["n_flooded"] >= 15 and v["median_drop_flooded"] > v["median_drop_dry"]


def test_the_mo_hinh():
    reqlang.set_lang("vi")
    c = next(x for x in model_cards.cards() if x["id"] == "damage_crop_ndvi")
    assert c["status"] == "accepted" and c["metrics"][0]["passed"] is True
    assert "384" in c["limits"]
