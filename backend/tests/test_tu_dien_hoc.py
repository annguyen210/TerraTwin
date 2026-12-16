"""Từ điển rủi ro giấy tờ học thêm từ tin rao thật (v1.28.0, 16/12/2026 — đợt G5): PPMI + SVD gợi ý, duyệt tay.

Ghim: tệp gợi ý dựng từ đúng kho tin của bảng đo, không chép chữ tin; MỖI cụm thêm vào từ điển (LEARNED) có gốc trong danh sách
máy gợi ý (chứa một cụm máy đưa ra) — không có cụm "nghĩ ra" không qua máy; cụm học thêm bắt đúng nhóm, câu phủ định vẫn là lời cam
kết; bản đồ công nghệ ghi đúng.
"""
import json
from pathlib import Path

import pytest

from app.services import listing_risk as L

ROOT = Path(__file__).resolve().parents[2]
CAND = json.loads((ROOT / "backend" / "data" / "eval" / "risk_lexicon_candidates.json").read_text(encoding="utf-8"))
ARENA = json.loads((ROOT / "backend" / "data" / "eval" / "string_arena.json").read_text(encoding="utf-8"))


def test_goi_y_dung_kho_that_va_khong_chep_chu_tin():
    assert CAND["protocol"] == "terratwin.risk_lexicon/1" and CAND["n_listings"] == ARENA["n_listings"]
    assert CAND["sample"] == 60_000 and CAND["vocab"] > 5_000 and 0 < CAND["explained_variance"] < 1
    for g, v in CAND["groups"].items():
        assert g in {x[0] for x in L.GROUPS} and len(v["candidates"]) == 25
        for c in v["candidates"]:
            assert len(c["term"].split()) <= 2 and c["listings"] >= 1 and -1 <= c["cos"] <= 1   # chỉ cụm ≤ 2 âm tiết + số đếm


def test_moi_cum_hoc_them_co_goc_trong_goi_y_cua_may():
    terms = {c["term"] for v in CAND["groups"].values() for c in v["candidates"]}
    multi = {t for t in terms if " " in t} | {"qh"}
    for g, phrases in L.LEARNED.items():
        assert g in {x[0] for x in L.GROUPS}
        for p in phrases:
            assert any(t in p for t in multi & terms), p                 # không có cụm tự nghĩ ra mà không qua máy
            assert (g, p) in L._PATTERNS
    assert L.scan("x")["n_learned"] == sum(len(v) for v in L.LEARNED.values()) == 18


@pytest.mark.parametrize("text,group", [
    ("Đất dính qh mở đường 20m.", "quy_hoach"),
    ("Một phần nằm trong chỉ giới xây dựng.", "quy_hoach"),
    ("Khu này đang đền bù làm khu công nghiệp.", "quy_hoach"),
    ("Đất trồng cây lâu năm, chưa chuyển mục đích.", "nong_nghiep"),
    ("Bán đất rừng sản xuất 2ha.", "nong_nghiep"),
    ("Chủ ngộp bank cần bán.", "ep_coc"),
    ("Kẹt tiền bán rẻ.", "ep_coc"),
])
def test_cum_hoc_them_bat_dung_nhom(text, group):
    assert group in [i["id"] for i in L.scan(text)["items"]]


def test_phu_dinh_cum_hoc_them_van_la_cam_ket():
    r = L.scan("Đất không dính qh, không vướng qui hoạch.")
    assert r["items"] == [] and len(r["clean_claims"]) == 2
    r = L.scan("Đất không thuộc diện đền bù.")                         # rà mã PR #107
    assert r["items"] == [] and len(r["clean_claims"]) == 1


def test_diem_cosin_trong_khoang_va_giam_dan():
    for v in CAND["groups"].values():
        cs = [c["cos"] for c in v["candidates"]]
        assert all(-1.0 <= x <= 1.0 for x in cs) and cs == sorted(cs, reverse=True)


def test_ban_do_cong_nghe_ghi_svd_va_mo_rong_truy_van():
    d = json.loads((ROOT / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
    by = {x["item"]: x for x in d["items"]}
    for name in ("Matrix Factorization (SVD, ALS)", "Query Expansion"):
        assert by[name]["status"] == "used" and "ops/risk_lexicon.py" in by[name]["note"] and "roadmap" not in by[name]
    assert by["Word2Vec"]["status"] == "no"                              # dùng cách đếm + phân rã, không phải Word2Vec
