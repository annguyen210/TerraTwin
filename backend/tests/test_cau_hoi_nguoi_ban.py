"""v1.30.0 (đợt G6) — câu nên hỏi người bán: mỗi câu sinh từ một dấu hiệu của chính tin (services/seller_questions.py)."""
from app.services import demo_plots, listing_check, reqlang, seller_questions

TUE_TINH = (20.9716, 106.2834)


def setup_function():
    reqlang.set_lang("vi")


def _row(t, verdict, sentence="x", evidence="ev"):
    return {"type": t, "verdict": verdict, "sentence": sentence, "evidence": evidence}


def test_moi_dau_hieu_ra_mot_cau_hoi_dung_thu_tu():
    rows = [_row("near_river", "contradicted", "gần sông"), _row("no_flood", "contradicted", "không bao giờ ngập", "radar 5 đợt"),
            _row("location", "contradicted", "huyện A", "khác huyện")]
    paper = {"items": [{"id": "vi_bang", "severity": "high", "why": "vb"}, {"id": "ep_coc", "severity": "low", "why": "gấp"}]}
    price = {"verdict": "very_low", "message": "thấp hơn khoảng 95%"}
    s = seller_questions.build(rows, paper, price)
    qs = [x["q"] for x in s["questions"]]
    assert qs[0].startswith("Tin ghi địa danh khác")                       # lệch vị trí: mọi câu khác đang kiểm sai chỗ
    assert "không bao giờ ngập" in qs[1] and s["questions"][1]["why"] == "radar 5 đợt"
    assert any("Vì sao giá thấp" in q for q in qs) and any("vi bằng" in q or "công chứng" in q for q in qs)
    assert any("bán gấp" in q for q in qs) and any("gần sông" in q for q in qs)
    assert len(qs) <= seller_questions.MAX_Q and len(set(qs)) == len(qs)
    assert s["text"].startswith("1. ") and "\n2. " in s["text"]


def test_nhieu_dau_hieu_van_giu_hai_cau_nen():
    # rà mã PR #112: tin có ≥ 7 dấu hiệu từng làm mất hai câu nền ở cuối
    ids = ["vi_bang", "giay_tay", "chua_so", "gop_von", "so_chung", "nong_nghiep", "quy_hoach", "ep_coc"]
    paper = {"items": [{"id": i, "severity": "high", "why": i} for i in ids]}
    qs = [x["q"] for x in seller_questions.build([], paper, {"verdict": "very_low", "message": "m"})["questions"]]
    assert len(qs) == seller_questions.MAX_Q
    assert "sổ gốc" in qs[-2] and "lối đi" in qs[-1]


def test_tin_khong_dau_hieu_chi_hai_cau_nen():
    s = seller_questions.build([_row("flat", "consistent")], {"items": []}, {"verdict": "typical"})
    assert len(s["questions"]) == 2 and "sổ gốc" in s["questions"][0]["q"] and "lối đi" in s["questions"][1]["q"]


def test_the_chap_tach_tranh_chap_voi_ngan_hang():
    paper = {"items": [{"id": "the_chap", "severity": "medium", "why": "w", "phrases": ["tranh chap"]}]}
    qs = [x["q"] for x in seller_questions.build([], paper, None)["questions"]]
    assert any("Tranh chấp" in q for q in qs) and not any("ngân hàng nào" in q for q in qs)


def test_tieng_anh():
    reqlang.set_lang("en")
    try:
        s = seller_questions.build([], {"items": []}, None)
        assert s["questions"][0]["q"].startswith("May I see the original certificate")
    finally:
        reqlang.set_lang("vi")


def test_kiem_tin_mau_co_cau_hoi_gia():
    r = listing_check.check(demo_plots.DEMO_LISTING, *TUE_TINH)
    qs = [x["q"] for x in r["questions"]["questions"]]
    assert any("Vì sao giá thấp" in q for q in qs)                         # 1,9 tỷ / 250 m² rẻ bất thường ở Cẩm Giàng
    assert qs[-1].startswith("Đất có lối đi riêng")
