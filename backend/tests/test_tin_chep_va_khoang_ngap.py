"""v1.61.0 — bằng chứng tin chép (mảng hậu tố) + khoảng tin cậy khả năng ngập theo độ cao (Hessian + Jacobian)."""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

from app.services import copy_evidence as ce, flood_susceptibility as fs

ROOT = Path(__file__).resolve().parents[1]


def test_mang_hau_to_dung_thu_tu():
    rnd = random.Random(7)
    for _ in range(30):
        s = [rnd.randint(2, 4) for _ in range(rnd.randint(1, 40))] + [0]
        assert ce.suffix_array(s) == sorted(range(len(s)), key=lambda i: s[i:])


def test_lcp_kasai_khop_vet_can():
    rnd = random.Random(8)
    for _ in range(30):
        s = [rnd.randint(2, 3) for _ in range(rnd.randint(2, 30))] + [0]
        sa = ce.suffix_array(s)
        lcp = ce.lcp_array(s, sa)
        for j in range(1, len(s)):
            a, b = s[sa[j]:], s[sa[j - 1]:]
            k = 0
            while k < min(len(a), len(b)) and a[k] == b[k]:
                k += 1
            assert lcp[j] == k


A = ("Bán gấp lô đất thổ cư cao ráo không bao giờ ngập, sổ hồng riêng chính chủ, diện tích 120 m2, giá 1,2 tỷ thương lượng. "
     "Đường ô tô vào tận nơi, gần chợ, gần trường học, dân cư đông đúc. Liên hệ 0912345678.")
B = ("Bán gấp lô đất thổ cư cao ráo không bao giờ ngập, sổ hồng riêng chính chủ, diện tích 95 m2, giá 950 triệu thương lượng. "
     "Đường ô tô vào tận nơi, gần chợ, gần trường học, dân cư đông đúc. Liên hệ 0987654321.")


def test_tin_chep_doi_so():
    r = ce.compare(A, B)
    assert r["copied"] and r["share_a"] > 0.9
    shown = {(n["a"], n["b"]) for p in r["passages"] for n in p["numbers"]}
    assert ("120", "95") in shown and ("1,2", "950") in shown
    assert r["contact_changed"]                                         # hai số điện thoại khác nhau → báo ở mức cặp tin
    out = str(r)
    assert "0912345678" not in out and "0987654321" not in out          # không lộ số điện thoại ở đâu cả


def test_so_dien_thoai_cach_quang_va_dau_cau_khong_lo_khong_bao_nham():
    a = "Đất thổ cư sổ riêng đường ô tô vào tận nơi diện tích 120. Giá 1,2 tỷ. Gọi 0912 345 678 gặp chủ đất."
    b = "Đất thổ cư sổ riêng đường ô tô vào tận nơi diện tích 120, giá 1.2 tỷ, gọi 0912 345 678 gặp chủ đất."
    r = ce.compare(a, b)
    assert r["copied"] and r["changed_numbers"] == 0 and not r["contact_changed"]     # 120. = 120, ; 1,2 = 1.2
    assert "345" not in str(r)


def test_tin_khac_nhau_khong_chep():
    r = ce.compare(A, "Cần bán nhà phố mặt tiền đường Nguyễn Trãi, hai tầng, đã hoàn công, hướng đông nam, gần công viên lớn.")
    assert not r["copied"] and r["passages"] == []


def test_doan_lap_trong_mot_tin_khong_dem_hai_lan():
    x = "đất đẹp giá rẻ chính chủ bán nhanh trong tuần " * 3
    r = ce.compare(x, "đất đẹp giá rẻ chính chủ bán nhanh trong tuần")
    assert sum(p["words"] for p in r["passages"]) == 10


def test_khoang_tin_cay_kha_nang_ngap(monkeypatch):
    m = json.loads((ROOT / "data" / "ml" / "flood_susceptibility.json").read_text(encoding="utf-8"))
    assert m.get("cov") and len(m["cov"]) == 2 and m["n_train"] == 872
    u = json.loads((ROOT / "data" / "eval" / "flood_susceptibility_uncertainty.json").read_text(encoding="utf-8"))
    assert u["passed"] and all(abs(r - 1) <= 0.25 for r in u["ratio"])     # Laplace (Hessian) khớp bootstrap
    from app.services import realdata
    monkeypatch.setattr(fs, "_model", lambda: m)          # conftest tắt mô hình mặc định — nạp đúng tệp đã commit
    monkeypatch.setattr(realdata, "elevation_m", lambda lat, lon: 2.0)
    r = fs.assess(10.0, 106.0)
    assert r["score_lo"] < r["score"] < r["score_hi"] and r["top_lo"] <= r["top_pct"] <= r["top_hi"]
    assert "khoảng 95 %" in fs.sentence(r) or r["top_lo"] == r["top_hi"]
    # Jacobian: ở đúng trung bình độ cao huấn luyện, Var(z) = Σ[0][0]
    x = math.expm1(m["mu"][0]) - 5
    monkeypatch.setattr(realdata, "elevation_m", lambda lat, lon: x)
    r0 = fs.assess(10.0, 106.0)
    z = math.log(r0["score_hi"] / (1 - r0["score_hi"])) - math.log(r0["score"] / (1 - r0["score"]))
    assert abs(z - 1.96 * math.sqrt(m["cov"][0][0])) < 0.02
