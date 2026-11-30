"""Tập vàng cổng GĐ3 (18/10/2026): ẩn danh trước khi lưu, chỉ quản trị, chấm đúng như ops/listing_gate.py."""
from __future__ import annotations


def test_an_danh_so_dien_thoai_email_duong_dan():
    from app.services import listing_gold
    t = listing_gold.anonymize("Bán đất cao ráo LH 0905 123 456 hoặc +84912345678, a.b@gmail.com, xem https://batdongsan.com.vn/x")
    assert "0905" not in t and "0912" not in t and "gmail" not in t and "batdongsan" not in t
    assert t.count("[số điện thoại]") == 2 and "[email]" in t and "[đường dẫn]" in t and "cao ráo" in t


def test_cham_giong_listing_gate():
    from app.services import listing_gold
    gold = [{"text": "Bán đất thổ cư, cao ráo, không bao giờ ngập, gần sông Hương", "claims": ["residential", "high_ground", "no_flood", "near_river"]},
            {"text": "Lô góc mặt tiền đường nhựa, giá thương lượng", "claims": []}]
    s = listing_gold.score(gold)
    assert s["n"] == 2 and s["enough"] is False and s["macro_f1"] is not None
    assert {r["type"] for r in s["per_type"]} >= {"no_flood", "high_ground", "near_river"}


def test_chi_quan_tri_va_luu_da_an_danh():
    from fastapi.testclient import TestClient
    from app import auth
    from app.main import app
    with TestClient(app) as c:
        tok = c.post("/api/auth/register", json={"email": "lg-1@nong.vn", "password": "RuongLua#2026x", "name": "N"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        assert c.get("/api/admin/listing-gold", headers=h).status_code == 403
        app.dependency_overrides[auth.require_admin] = lambda: None
        try:
            assert c.post("/api/admin/listing-gold", json={"text": "Đất cao ráo, LH 0905123456", "claims": ["bay_lung_tung"]}).status_code == 422
            r = c.post("/api/admin/listing-gold", json={"text": "Đất cao ráo không ngập, LH 0905123456", "claims": ["high_ground", "no_flood"]})
            assert r.status_code == 201 and "0905" not in r.json()["text"]
            j = c.get("/api/admin/listing-gold").json()
            assert any(i["id"] == r.json()["id"] for i in j["items"]) and j["claim_types"]
            assert c.delete(f"/api/admin/listing-gold/{r.json()['id']}").status_code == 204
        finally:
            app.dependency_overrides.pop(auth.require_admin, None)


def test_the_mo_hinh_doc_lan_cham_moi_nhat(monkeypatch):
    """Cổng GĐ3: thẻ đọc lần chấm MỚI NHẤT, ghi rõ nhãn AI; trượt vẫn hiện độ chính xác từng loại."""
    from app.services import model_cards
    real = model_cards._load
    r1 = {"n": 40, "population": 9, "macro_f1": 0.58, "passed": False, "per_type": []}
    r2 = {"n": 40, "population": 9, "macro_f1": 0.85, "passed": True,
          "per_type": [{"type": "residential", "precision": 1.0, "recall": 1.0, "f1": 1.0, "tp": 8, "fp": 0, "fn": 0}]}
    files = {("eval", "listing_gate_result.json"): r1, ("eval", "listing_gate_v2_result.json"): r2,
             ("eval", "listing_gate_v3_result.json"): None, ("eval", "listing_gate_v4_result.json"): None,
             ("eval", "listing_gate_v5_result.json"): None, ("eval", "listing_gate_v6_result.json"): None, ("eval", "listing_gate_v7_result.json"): None, ("eval", "listing_gate_v8_result.json"): None,
             ("eval", "listing_gate_v9_result.json"): None, ("eval", "listing_gate_v10_result.json"): None, ("eval", "listing_gate_v11_result.json"): None, ("eval", "listing_gate_v12_result.json"): None}
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "accepted" and "lần 2" in c["status_label"] and "KHÔNG phải nhãn người" in c["split"]
    assert c["metrics"][-1]["value"] == 0.85 and c["metrics"][0]["passed"] is True


def test_the_mo_hinh_lan_4_tin_facebook_truot(monkeypatch):
    """Lần 4 (26/10/2026) đổi nguồn sang trang Facebook công khai: thẻ ghi đúng nguồn của lần đó, trượt thì ghi trượt
    dù lần 3 đạt, và vẫn liệt kê F1 của mọi lần."""
    from app.services import model_cards
    real = model_cards._load
    r3 = {"n": 40, "population": 9, "macro_f1": 0.99, "passed": True, "per_type": []}
    r4 = {"n": 20, "macro_f1": 0.5, "passed": False, "source": "facebook_public_pages", "data_note": "20 bài trên 4 trang Facebook",
          "per_type": [{"type": "near_sea", "precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 1}]}
    files = {("eval", "listing_gate_result.json"): None, ("eval", "listing_gate_v2_result.json"): None,
             ("eval", "listing_gate_v3_result.json"): r3, ("eval", "listing_gate_v4_result.json"): r4,
             ("eval", "listing_gate_v5_result.json"): None, ("eval", "listing_gate_v6_result.json"): None, ("eval", "listing_gate_v7_result.json"): None, ("eval", "listing_gate_v8_result.json"): None,
             ("eval", "listing_gate_v9_result.json"): None, ("eval", "listing_gate_v10_result.json"): None, ("eval", "listing_gate_v11_result.json"): None, ("eval", "listing_gate_v12_result.json"): None}
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "rejected" and "lần 4 trượt" in c["status_label"]
    assert c["data"] == "20 bài trên 4 trang Facebook" and "lần 3: F1 0.99" in c["split"] and "lần 4: F1 0.5" in c["split"]
    assert "Facebook" in c["limits"] and c["metrics"][0]["passed"] is False


def test_the_mo_hinh_lan_5_ghi_ro_luat_sua_va_loai_chua_thu(monkeypatch):
    """Lần 5 (26/10/2026): luật sửa theo lần 4, chấm trên tin MỚI — thẻ phải nói rõ việc lệch ghi chú cũ và các loại câu
    mẫu kiểm tra không có (đạt không được hiểu là đã kiểm mọi loại)."""
    from app.services import model_cards
    real = model_cards._load
    r4 = {"n": 20, "macro_f1": 0.5, "passed": False, "source": "facebook_public_pages", "data_note": "lần 4", "per_type": []}
    r5 = {"n": 20, "macro_f1": 0.95, "passed": True, "source": "facebook_public_pages", "data_note": "20 bài MỚI",
          "per_type": [{"type": "residential", "precision": 1.0, "recall": 0.83, "f1": 0.91, "tp": 5, "fp": 0, "fn": 1}]}
    files = {("eval", "listing_gate_result.json"): None, ("eval", "listing_gate_v2_result.json"): None,
             ("eval", "listing_gate_v3_result.json"): None, ("eval", "listing_gate_v4_result.json"): r4,
             ("eval", "listing_gate_v5_result.json"): r5, ("eval", "listing_gate_v6_result.json"): None, ("eval", "listing_gate_v7_result.json"): None, ("eval", "listing_gate_v8_result.json"): None,
             ("eval", "listing_gate_v9_result.json"): None, ("eval", "listing_gate_v10_result.json"): None, ("eval", "listing_gate_v11_result.json"): None, ("eval", "listing_gate_v12_result.json"): None}
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "accepted" and "lần 5 đạt" in c["status_label"]
    assert "lần 4: F1 0.5" in c["split"] and "lần 5: F1 0.95" in c["split"] and "KHÔNG phải nhãn người" in c["split"]
    assert "CHƯA được tập kiểm tra thử tới" in c["limits"] and "lệch ghi chú cũ" in c["limits"]


def test_the_mo_hinh_ghi_nguoi_duyet_khong_ghi_nhan_nguoi(monkeypatch):
    """Chủ dự án duyệt nhãn AI lần 5 (26/10/2026): thẻ ghi 'nhãn AI, người duyệt' + số nhãn sửa — vẫn giữ 'KHÔNG phải nhãn người'."""
    from app.services import model_cards
    real = model_cards._load
    r5 = {"n": 20, "macro_f1": 0.95, "passed": True, "source": "facebook_public_pages", "data_note": "20 bài MỚI", "per_type": []}
    rv = {"n_reviewed": 20, "n_changed": 0}
    files = {("eval", "listing_gate_result.json"): None, ("eval", "listing_gate_v2_result.json"): None,
             ("eval", "listing_gate_v3_result.json"): None, ("eval", "listing_gate_v4_result.json"): None,
             ("eval", "listing_gate_v5_result.json"): r5, ("eval", "listing_gate_v5_review.json"): rv,
             ("eval", "listing_gate_v6_result.json"): None, ("eval", "listing_gate_v7_result.json"): None, ("eval", "listing_gate_v8_result.json"): None,
             ("eval", "listing_gate_v9_result.json"): None, ("eval", "listing_gate_v10_result.json"): None, ("eval", "listing_gate_v11_result.json"): None, ("eval", "listing_gate_v12_result.json"): None}
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert "nhãn AI, người duyệt" in c["status_label"]
    assert "DUYỆT nhãn lần 5: 20 nhãn, sửa 0" in c["split"] and "KHÔNG phải nhãn người" in c["split"]


def test_the_mo_hinh_lan_6_nhan_nguoi(monkeypatch):
    """Lần 6 (26/10/2026): nhãn NGƯỜI — thẻ ghi 'trượt trên nhãn người', độ khớp AI–người, và lỗi 'quy hoạch đất ở'."""
    from app.services import model_cards
    real = model_cards._load
    r6 = {"n": 20, "macro_f1": 0.78, "passed": False, "source": "facebook_public_pages", "data_note": "nhãn người",
          "labeler_kind": "human", "ai_vs_human": {"listings_exact_match": 20, "n": 20},
          "per_type": [{"type": "residential", "precision": 0.64, "recall": 1.0, "f1": 0.78, "tp": 9, "fp": 5, "fn": 0}]}
    files = {("eval", "listing_gate_result.json"): None, ("eval", "listing_gate_v2_result.json"): None,
             ("eval", "listing_gate_v3_result.json"): None, ("eval", "listing_gate_v4_result.json"): None,
             ("eval", "listing_gate_v5_result.json"): None, ("eval", "listing_gate_v6_result.json"): r6, ("eval", "listing_gate_v7_result.json"): None,
             ("eval", "listing_gate_v6_review.json"): None, ("eval", "listing_gate_v7_result.json"): None, ("eval", "listing_gate_v8_result.json"): None,
             ("eval", "listing_gate_v9_result.json"): None, ("eval", "listing_gate_v10_result.json"): None, ("eval", "listing_gate_v11_result.json"): None, ("eval", "listing_gate_v12_result.json"): None}
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "rejected" and "lần 6 trượt trên nhãn người" in c["status_label"]
    assert c["split"].startswith("Lần 6: NHÃN NGƯỜI") and "20/20" in c["split"] and "lần 6: F1 0.78" in c["split"]
    assert "quy hoạch đất ở" in c["limits"]


def test_the_mo_hinh_lan_7_dat_tren_nhan_nguoi_va_noi_ro_chua_kiem_cho_sua(monkeypatch):
    """Lần 7 (27/10/2026): đạt trên nhãn người nhưng mẫu không có câu 'quy hoạch đất ở' — thẻ phải nói chỗ sửa chưa được kiểm,
    và nhãn AI phụ đã công khai trước khi người gán."""
    from app.services import model_cards
    real = model_cards._load
    r7 = {"n": 20, "macro_f1": 0.97, "passed": True, "source": "facebook_public_pages", "data_note": "lần 7",
          "labeler_kind": "human", "ai_vs_human": {"listings_exact_match": 20, "n": 20},
          "per_type": [{"type": "residential", "precision": 1.0, "recall": 0.89, "f1": 0.94, "tp": 8, "fp": 0, "fn": 1}]}
    files = {("eval", "listing_gate_result.json"): None, ("eval", "listing_gate_v2_result.json"): None,
             ("eval", "listing_gate_v3_result.json"): None, ("eval", "listing_gate_v4_result.json"): None,
             ("eval", "listing_gate_v5_result.json"): None, ("eval", "listing_gate_v6_result.json"): None,
             ("eval", "listing_gate_v7_result.json"): r7, ("eval", "listing_gate_v7_review.json"): None, ("eval", "listing_gate_v8_result.json"): None,
             ("eval", "listing_gate_v9_result.json"): None, ("eval", "listing_gate_v10_result.json"): None, ("eval", "listing_gate_v11_result.json"): None, ("eval", "listing_gate_v12_result.json"): None}
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "accepted" and "lần 7 đạt" in c["status_label"] and "nhãn người" in c["status_label"]
    assert c["split"].startswith("Lần 7: NHÃN NGƯỜI") and "CHƯA được kiểm" in c["limits"] and "công khai" in c["limits"]


def test_the_mo_hinh_lan_8_ghi_loai_dich_chua_do(monkeypatch):
    """Lần 8 (27/10/2026): F1 chính chỉ tính loại ĐÍCH có mặt trong mẫu — loại vắng mặt phải hiện 'CHƯA đo', F1 mọi loại
    hiện làm số phụ, và trạng thái ghi số loại đích đo được (đạt không được hiểu là đã kiểm đủ 6 loại)."""
    from app.services import model_cards
    real = model_cards._load
    r8 = {"n": 30, "macro_f1": 0.95, "macro_f1_all_types": 0.78, "passed": True, "source": "facebook_public_pages", "data_note": "lần 8",
          "labeler_kind": "human", "ai_vs_human": {"listings_exact_match": 30, "n": 30},
          "target_types": ["no_flood", "near_river", "near_sea", "flat", "no_landslide", "fresh_water"],
          "per_type": [{"type": "near_sea", "precision": 1.0, "recall": 0.92, "f1": 0.96, "tp": 11, "fp": 0, "fn": 1},
                       {"type": "high_ground", "precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 2}]}
    files = {("eval", f): None for f in ("listing_gate_result.json", "listing_gate_v2_result.json", "listing_gate_v3_result.json",
                                          "listing_gate_v4_result.json", "listing_gate_v5_result.json", "listing_gate_v6_result.json",
                                          "listing_gate_v7_result.json", "listing_gate_v8_review.json", "listing_gate_v9_result.json",
                                          "listing_gate_v10_result.json", "listing_gate_v11_result.json", "listing_gate_v12_result.json")}
    files[("eval", "listing_gate_v8_result.json")] = r8
    monkeypatch.setattr(model_cards, "_load", lambda *p: files[p] if p in files else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "accepted" and "lần 8 đạt" in c["status_label"] and "1/6 loại đích đo được" in c["status_label"]
    labels = [m["label"] for m in c["metrics"]]
    assert sum("CHƯA đo" in x for x in labels) == 5
    assert any("MỌI loại" in x for x in labels) and c["metrics"][-1]["value"] == 0.78 and c["metrics"][-1]["passed"] is None
    assert "VẪN CHƯA ĐO" in c["limits"] and "MÃ BĂM" in c["limits"] and "lần 6–9" in c["split"]


def test_the_mo_hinh_lan_9_noi_ro_cho_sua_chua_kiem_va_nhan_la_cua_claude(monkeypatch):
    """Lần 9 (29/10/2026): đạt 0,98 nhưng 0/5 kiểu câu đã sửa có trong mẫu mới — thẻ phải hiện '0/5' và nói chưa kiểm.
    Đính chính 8/11/2026: nhãn lần 6–9 do một phiên Claude khác gán — thẻ phải nói 'KHÔNG phải nhãn người', không ghi 'nhãn người'."""
    from app.services import model_cards
    real = model_cards._load
    monkeypatch.setattr(model_cards, "_load", lambda *p: None if p in (("eval", "listing_gate_v10_result.json"), ("eval", "listing_gate_v11_result.json"), ("eval", "listing_gate_v12_result.json")) else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert "lần 9 đạt" in c["status_label"] and "nhãn AI, không phải nhãn người" in c["status_label"]
    assert " · nhãn người" not in c["status_label"] and "chủ dự án tự gán 30" not in c["split"]
    assert c["split"].startswith("Lần 9: nhãn do AI gán") and "KHÔNG phải nhãn người" in c["split"] and "30/30" in c["split"]
    assert "lần 6–9" in c["split"] and "nhãn AI" in c["limits"]
    assert any(m["value"] == "0/5" for m in c["metrics"]) and "CHƯA được kiểm" in c["limits"]


def test_the_mo_hinh_lan_10_chua_ket_luan_va_nhan_nguoi_khong_doc_lap(monkeypatch):
    """Lần 10 (9/11/2026, tệp thật): nhãn người KHÔNG độc lập (đã xem nhãn Claude), 6 < 8 tin có câu đích → CHƯA KẾT LUẬN —
    thẻ không được ghi đạt hay trượt, không được ghi 'nhãn người' trơn, và phải công bố F1 'không ngập' = 0."""
    from app.services import model_cards
    real = model_cards._load
    monkeypatch.setattr(model_cards, "_load", lambda *p: None if p in (("eval", "listing_gate_v11_result.json"), ("eval", "listing_gate_v12_result.json")) else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "pending" and "lần 10 CHƯA KẾT LUẬN" in c["status_label"] and "KHÔNG độc lập" in c["status_label"]
    assert "đạt" not in c["status_label"] and "trượt" not in c["status_label"]
    assert c["split"].startswith("Lần 10: NHÃN NGƯỜI KHÔNG ĐỘC LẬP") and "28/29" in c["split"] and "lần 10: F1 0.46 (chưa kết luận)" in c["split"]
    gate = next(m for m in c["metrics"] if "F1 trung bình" in m["label"] and "MỌI" not in m["label"])
    assert gate["value"] == 0.46 and gate["passed"] is None
    assert any(m["value"] == 6 and m["threshold"] == "≥ 8" and m["passed"] is False for m in c["metrics"])
    assert "SÓT cả 2 câu 'không ngập'" in c["limits"] and "KHÔNG độc lập" in c["limits"]


def test_tep_nhan_lan_6_9_khai_dung_nguoi_gan():
    """Đính chính 8/11/2026: tệp nhãn và tệp kết quả lần 6–9 ghi labeler_kind 'claude'; mã nhãn không đổi."""
    import json, os
    ev = os.path.join(os.path.dirname(__file__), "..", "data", "eval")
    for v in (6, 7, 8, 9):
        for kind in ("labels", "result"):
            d = json.load(open(os.path.join(ev, f"listing_gate_v{v}_{kind}.json"), encoding="utf-8"))
            assert d["labeler_kind"] == "claude" and d["labeler"].startswith("Claude (AI)")
            assert "KHÔNG phải nhãn người" in d["provenance_correction"] and d["labeler_as_recorded"].startswith("Chủ dự án")


def test_the_mo_hinh_lan_11_nhan_nguoi_doc_lap_chua_ket_luan(monkeypatch):
    """Lần 11 (10/11/2026, tệp thật): nhãn người ĐỘC LẬP đầu tiên (không có nhãn AI), 3 < 8 tin có câu đích → CHƯA KẾT LUẬN; thẻ phải
    ghi 'nhãn người độc lập', khớp 24/25, và nói rõ 'không ngập' chưa có tin nào (bản sửa chưa được kiểm)."""
    from app.services import model_cards
    real = model_cards._load
    monkeypatch.setattr(model_cards, "_load", lambda *p: None if p == ("eval", "listing_gate_v12_result.json") else real(*p))
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "pending" and "lần 11 CHƯA KẾT LUẬN" in c["status_label"] and "nhãn người độc lập" in c["status_label"]
    assert c["split"].startswith("Lần 11: NHÃN NGƯỜI ĐỘC LẬP") and "24/25" in c["split"] and "lần 11: F1 1.0 (chưa kết luận)" in c["split"]
    assert any(m["value"] == 3 and m["threshold"] == "≥ 8" and m["passed"] is False for m in c["metrics"])
    assert "CHƯA được kiểm" in c["limits"] and "0 'không ngập'" in c["limits"]
    # 30/11/2026: lịch sử chỉ liệt kê lần nhãn người độc lập; lần trước gói thành "tập phát triển luật" — KHÔNG gọi là nhãn người.
    assert "Các lần 1–10 là tập phát triển luật" in c["split"] and "nhãn AI" not in c["split"]


def test_the_mo_hinh_lan_12_dat_tren_nhan_nguoi_doc_lap():
    """Lần 12 (13/11/2026, tệp thật): nhãn người ĐỘC LẬP, 30 ≥ 8 tin có câu đích và 15 ≥ 3 tin 'không ngập' → có kết luận: ĐẠT với
    F1 chính 0,88. Thẻ phải ghi 'nhãn người độc lập', hai số đếm của giao thức, và giới hạn 'tầng B chỉ đo câu có gốc chữ'."""
    from app.services import model_cards
    c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
    assert c["status"] == "accepted" and "lần 12 đạt" in c["status_label"] and "nhãn người độc lập" in c["status_label"]
    assert "2/2 loại đích đo được" in c["status_label"] and "CHƯA KẾT LUẬN" not in c["status_label"]
    assert c["split"].startswith("Lần 12: NHÃN NGƯỜI ĐỘC LẬP —") and "31/42" in c["split"] and "lần 12: F1 0.88" in c["split"]
    assert any(m["value"] == 30 and m["threshold"] == "≥ 8" and m["passed"] is True for m in c["metrics"])
    assert any(m["value"] == 15 and m["threshold"] == "≥ 3" and m["passed"] is True for m in c["metrics"])
    assert "lần 11: F1 1.0 (chưa kết luận) · lần 12: F1 0.88" in c["split"] and "chỉ đo câu CÓ những chữ đó" in c["limits"]
    assert "Các lần 1–10 là tập phát triển luật" in c["split"]


def test_the_mo_hinh_cong_khai_khong_ghi_ten_hang_ai():
    """Kiểm A–Z 21/11/2026, P0-3: trang công khai /mo-hinh không ghi tên hãng ("Claude") hay chữ của bài dự thi.
    30/11/2026 (theo chủ dự án): thẻ tin đăng chỉ hiển thị các lần chấm trên nhãn người độc lập — không còn hiển thị "nhãn AI";
    các lần trước ghi là "tập phát triển luật", không gọi là nhãn người."""
    import json
    from app.services import model_cards, reqlang
    try:
        for lang in ("vi", "en"):
            reqlang.set_lang(lang)
            txt = json.dumps(model_cards.cards(), ensure_ascii=False)
            # "cannot be judged" (tiếng Anh thường) là đúng — chỉ chặn chữ của bài dự thi
            for w in ("Claude", "giám khảo", "cuộc thi", "the judges", "competition"):
                assert w.lower() not in txt.lower(), (lang, w)
            c = next(x for x in model_cards.cards() if x["id"] == "listing_rules")
            sc = json.dumps(c, ensure_ascii=False)
            for w in ("nhãn AI", "AI gán", "KHÔNG phải nhãn người", "AI labels", "labels by AI", "NOT human labels"):
                assert w not in sc, (lang, w)
            assert ("tập phát triển luật" if lang == "vi" else "development set") in sc
    finally:
        reqlang.set_lang("vi")
