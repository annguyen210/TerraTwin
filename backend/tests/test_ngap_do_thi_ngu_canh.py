"""B5 (A–Z 26/12/2026): đất đô thị radar mù — kiểm tin rao vẫn "không đủ dữ liệu" nhưng kèm ngữ cảnh có nguồn: xếp hạng dễ ngập
theo độ cao + số bài báo ghi đúng huyện ngập. Không được đổi kết luận thành Khớp / Mâu thuẫn chỉ từ ngữ cảnh."""
from __future__ import annotations

from app.services import flood_reports, flood_susceptibility as fs, listing_check as lc, reqlang

URBAN = {"note": "Khu đô thị (ESA WorldCover: 97.9% khung đo là bề mặt xây dựng): radar KHÔNG nhìn thấy được ngập giữa nhà cửa."}


def test_ngu_canh_do_thi_kem_vao_cau_khong_ngap(monkeypatch):
    reqlang.set_lang("vi")
    monkeypatch.setattr(fs, "assess", lambda lat, lon: {"score": 0.8, "top_pct": 12, "auc_test": 0.71, "n_ref": 200, "elev_only": True})
    monkeypatch.setattr(flood_reports, "district_history", lambda lat, lon: {"n": 2, "province": "Bến Tre", "registry_size": 49,
                                                                            "dates": ["2024-10-20", "2020-11-02"], "reports": []})
    ctx, src = lc.urban_context_src(10.04, 106.59)
    assert "nhóm 12%" in ctx and "2 bài báo" in ctx and "20/10/2024" in ctx
    assert src == " · độ cao (mô hình) · báo chí"
    ev = {"urban": URBAN, "water": None, "urban_ctx": ctx, "urban_ctx_src": src}
    v, msg, src = lc.judge("no_flood", ev, "không bao giờ ngập")
    assert v == "insufficient"                         # ngữ cảnh không phải số đo ngập của chính thửa
    assert "nhóm 12%" in msg and "báo chí" in src


def test_ngu_canh_loi_nguon_thi_rong(monkeypatch):
    def _hong(*a, **k):
        raise RuntimeError("mất mạng")
    monkeypatch.setattr(fs, "assess", _hong)
    monkeypatch.setattr(flood_reports, "district_history", _hong)
    assert lc.urban_context(10.04, 106.59) == ""


def test_so_lu_theo_huyen_doc_dung_huyen(monkeypatch):
    monkeypatch.setattr(flood_reports, "locate", lambda lat, lon: {"district_key": "quangdien", "province": "Thừa Thiên Huế",
                                                                  "province_key": "thuathienhue"})
    h = flood_reports.district_history(16.5, 107.5)
    assert h and h["n"] >= 1 and h["dates"] == sorted(h["dates"], reverse=True)


def test_nguon_chi_ghi_phan_that_su_co(monkeypatch):
    """Rà mã PR #137: chỉ có câu độ cao → nguồn không được ghi "báo chí"."""
    reqlang.set_lang("vi")
    monkeypatch.setattr(fs, "assess", lambda lat, lon: {"score": 0.8, "top_pct": 12, "auc_test": 0.71, "n_ref": 200, "elev_only": True})
    monkeypatch.setattr(flood_reports, "district_history", lambda lat, lon: None)
    ctx, src = lc.urban_context_src(10.04, 106.59)
    assert ctx and src == " · độ cao (mô hình)"


def test_co_radar_van_chua_ket_luan_cung_kem_ngu_canh():
    reqlang.set_lang("vi")
    ev = {"urban": URBAN, "water": {"events": [], "water_surface": {"pct": 10, "note": "Mặt nước 10%."}},
          "urban_ctx": "Câu ngữ cảnh.", "urban_ctx_src": " · báo chí"}
    v, msg, src = lc.judge("high_ground", ev, "đất cao ráo")
    assert v == "insufficient" and "Câu ngữ cảnh." in msg and src.endswith(" · báo chí")
