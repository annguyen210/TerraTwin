"""Dấu hiệu rủi ro giấy tờ trong tin rao (v1.25.0, 15/12/2026 — đợt G2): Aho-Corasick + bảng đo dò chuỗi trên tin thật.

Ghim: năm thuật toán dò chuỗi ra ĐÚNG cùng chỗ khớp với str.find (kể cả chồng lấn); bộ dò rủi ro bắt đúng nhóm, tách câu phủ
định / "sổ riêng" thành lời cam kết, không nhầm "kế biển" thành "kê biên" hay "lộ giới 13m" thành dính lộ giới; kết quả kiểm tin
có khối giấy tờ (không vào hồ sơ ký số); bảng đo đã chạy trên kho tin thật và ghi đúng thứ tự tốc độ.
"""
import json
import random
from pathlib import Path

import pytest

from app.services import listing_check, listing_risk
from app.services.textsearch import AhoCorasick, find_all_single

ROOT = Path(__file__).resolve().parents[2]


def test_ac_vi_du_kinh_dien():
    ac = AhoCorasick(["he", "she", "his", "hers"])
    assert ac.find_all("ushers") == [(1, 1), (2, 0), (2, 3)]        # she@1, he@2, hers@2


def test_nam_thuat_toan_khop_str_find():
    rng = random.Random(20261215)
    for t in range(800):
        alpha = "ab" if t % 2 else "abcd"
        text = "".join(rng.choice(alpha) for _ in range(rng.randint(0, 50)))
        pats = sorted({"".join(rng.choice(alpha) for _ in range(rng.randint(1, 5))) for _ in range(rng.randint(1, 6))})
        ref = find_all_single(text, pats, "naive")
        assert AhoCorasick(pats).find_all(text) == ref
        for algo in ("kmp", "boyer_moore", "z", "rabin_karp"):
            assert find_all_single(text, pats, algo) == ref, (algo, text, pats)
    with pytest.raises(ValueError):
        AhoCorasick(["a", ""])


def test_bo_dau_giu_vi_tri():
    src, f = listing_risk.fold_aligned("Đất CLN, sổ chung — Ổn định")
    assert len(src) == len(f) and f.startswith("dat cln, so chung")


TIN = ("Bán gấp lô đất 120m2 mua bán vi bằng, sổ chung 3 hộ. Đất không dính quy hoạch, không tranh chấp. Đất CLN chưa lên thổ."
       " Sổ đang thế chấp ngân hàng. Cách bãi kế biển 200m. Lộ giới 13m. Một phần nằm trong lộ giới. Sổ riêng, công chứng ngay.")


def test_bat_dung_nhom_va_tach_loi_cam_ket():
    r = listing_risk.scan(TIN)
    ids = [i["id"] for i in r["items"]]
    assert ids == ["vi_bang", "so_chung", "nong_nghiep", "quy_hoach", "the_chap", "ep_coc"]   # cao → thấp
    by = {i["id"]: i for i in r["items"]}
    assert by["vi_bang"]["severity"] == "high" and "vi bằng" in by["vi_bang"]["quotes"][0]   # trích chữ GỐC có dấu
    assert by["quy_hoach"]["phrases"] == ["trong lo gioi"]          # "Lộ giới 13m" trơn không tính; "không dính quy hoạch" là cam kết
    assert "tranh chap" not in by["the_chap"]["phrases"]           # "không tranh chấp" là lời cam kết, không phải rủi ro
    clean = " | ".join(r["clean_claims"])
    assert "không dính quy hoạch" in clean and "không tranh chấp" in clean
    assert all(i["why"] and i["check"] for i in r["items"])


def test_giai_chap_va_chua_khong_dao_nghia():
    """Rà mã PR #104: "chưa giải chấp" là ĐANG thế chấp (không phải cam kết sạch); "đã giải chấp" là cam kết; "chưa lên thổ được"
    không được tách nửa sau thành lời cam kết."""
    r = listing_risk.scan("Sổ chưa giải chấp, chủ cần tiền.")
    assert [i["id"] for i in r["items"]] == ["the_chap"] and r["clean_claims"] == []
    r = listing_risk.scan("Ngân hàng hỗ trợ giải chấp nhanh.")
    assert [i["id"] for i in r["items"]] == ["the_chap"]
    r = listing_risk.scan("Sổ hồng riêng, đã giải chấp.")
    assert r["items"] == [] and "đã giải chấp" in " | ".join(r["clean_claims"])
    r = listing_risk.scan("Đất vườn chưa lên thổ được.")
    assert [i["id"] for i in r["items"]] == ["nong_nghiep"] and r["clean_claims"] == []
    assert listing_risk.scan("Không phải đất nông nghiệp.")["items"] == []
    r = listing_risk.scan("Sổ hồng, không công chứng ngay được, chưa sổ riêng.")   # cam kết sạch bị phủ định ≠ lời trấn an
    assert r["clean_claims"] == [] and len(r["denied_clean"]) == 2


def test_khong_nham_chu_trung_khi_bo_dau():
    assert listing_risk.scan("Lô góc, cách đất kế biển 300m, đường lộ giới 16m, so sánh giá khu vực.")["items"] == []
    assert listing_risk.hits("xvi bằngx, ABCLN2, bángấp") == []       # cụm từ dính liền chữ/số khác: không tính (ranh giới từ)
    assert [h["phrase"] for h in listing_risk.hits("CLN, vi bằng.")] == ["cln", "vi bang"]


def test_kiem_tin_co_khoi_giay_to_va_khong_vao_ho_so(monkeypatch):
    monkeypatch.setattr(listing_check, "evidence", lambda lat, lon, types: {})
    r = listing_check.check("Đất góp vốn phân lô bán nền, chưa có sổ, đang làm sổ.", 21.1405, 105.8468)
    assert [i["id"] for i in r["paper"]["items"]] == ["chua_so", "gop_von"]
    assert r["zoning"] is not None                                 # góp vốn / phân lô → chỉ cổng tra quy hoạch chính thức
    from app.services import dossier
    monkeypatch.setattr(listing_check, "check", lambda text, lat, lon: r)
    sec = dossier.listing_section("x", 21.1405, 105.8468)
    assert "paper" not in sec and "Đất góp vốn" not in json.dumps(sec, ensure_ascii=False)


def test_bang_do_tren_tin_that():
    d = json.loads((ROOT / "backend" / "data" / "eval" / "string_arena.json").read_text(encoding="utf-8"))
    assert d["identical_hits"] is True and d["n_listings"] > 100_000 and d["arena_sample"]["n"] == 2000
    assert d["n_patterns"] == listing_risk.scan("x")["n_patterns"]
    m = d["methods"]
    assert set(m) == {"aho_corasick", "kmp", "boyer_moore", "z", "rabin_karp", "naive"}
    assert len({v["raw_hits"] for v in m.values()}) == 1
    # trong các cách viết bằng Python thuần, Aho-Corasick (một lượt cho mọi cụm) nhanh nhất — str.find viết bằng C thì ghi riêng
    py = {k: v["seconds"] for k, v in m.items() if k != "naive"}
    assert min(py, key=py.get) == "aho_corasick"
    assert set(d["prevalence"]) == {g[0] for g in listing_risk.GROUPS}
    assert "không lưu" in d["note"] and "text" not in json.dumps(d)   # không chép chữ tin (CC BY-NC)
    r = listing_risk.scan("mua bán vi bằng")
    assert r["corpus_n"] == d["n_listings"] and r["items"][0]["prevalence_pct"] == d["prevalence"]["vi_bang"]["pct"]


def test_ban_do_cong_nghe_ghi_5_muc_dang_dung():
    d = json.loads((ROOT / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
    by = {x["item"]: x for x in d["items"]}
    for name in ("Aho-Corasick", "KMP", "Boyer-Moore", "Z-Algorithm", "Rabin-Karp"):
        x = by[name]
        assert x["status"] == "used" and "ops/string_arena.py" in x["note"] and "roadmap" not in x
    assert "SẢN PHẨM" in by["Aho-Corasick"]["note"] and "str.find" in by["Aho-Corasick"]["note"]   # ghi thẳng cái nhanh hơn
