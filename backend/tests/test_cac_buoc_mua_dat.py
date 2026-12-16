"""Các bước mua đất an toàn xếp theo kết quả kiểm tin (v1.27.0, 16/12/2026 — đợt G4): sắp xếp tô-pô (Kahn).

Ghim: mỗi bước đứng sau MỌI bước nó cần; bước chỉ thêm khi tin có dấu hiệu tương ứng; thứ tự tất định; đồ thị có vòng bị bắt;
kết quả kiểm tin mang danh sách bước (không vào hồ sơ ký số).
"""
import itertools
import random

import pytest

from app.services import buy_steps as B


def _ok(order, edges):
    pos = {n: i for i, n in enumerate(order)}
    return all(pos[a] < pos[b] for a, b in edges if a in pos and b in pos)


def test_kahn_dung_tren_do_thi_ngau_nhien():
    rng = random.Random(20261215)
    for _ in range(300):
        n = rng.randint(1, 8)
        nodes = [f"s{i}" for i in range(n)]
        # chỉ cạnh i→j với i<j theo một hoán vị ngẫu nhiên → chắc chắn không vòng
        perm = rng.sample(nodes, n)
        edges = [(perm[i], perm[j]) for i, j in itertools.combinations(range(n), 2) if rng.random() < 0.3]
        rank = {x: rng.randint(0, 5) for x in nodes}
        order = B.topo_order(nodes, edges, rank)
        assert sorted(order) == sorted(nodes) and _ok(order, edges)
        assert order == B.topo_order(nodes, edges, rank)                 # tất định


def test_bat_vong():
    with pytest.raises(B.CycleError):
        B.topo_order(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "a")], {"a": 0, "b": 1, "c": 2})


def test_buoc_nen_khi_tin_khong_co_dau_hieu():
    r = B.plan(set())
    assert [s["id"] for s in r["steps"]] == ["xem_so", "tra_quy_hoach", "hoi_vpdk", "xem_tai_cho", "dat_coc", "cong_chung", "sang_ten"]
    assert r["added"] == 0 and [s["n"] for s in r["steps"]] == list(range(1, 8))


@pytest.mark.parametrize("flags,flood,extra", [
    ({"the_chap"}, False, {"giai_chap"}),
    ({"so_chung", "vi_bang"}, False, {"tach_thua", "cho_so"}),
    ({"nong_nghiep"}, True, {"chuyen_muc_dich", "xem_mua_lu"}),
    ({"ep_coc"}, False, set()),
])
def test_buoc_them_theo_dau_hieu_va_dung_thu_tu(flags, flood, extra):
    r = B.plan(flags, flood)
    ids = [s["id"] for s in r["steps"]]
    assert extra <= set(ids) and r["added"] == len(extra)
    edges = [(a, s["id"]) for s in r["steps"] for a in s["after"]]
    assert _ok(ids, edges)
    pos = {x: i for i, x in enumerate(ids)}
    assert pos["xem_so"] == 0 and ids[-1] == "sang_ten" and pos["dat_coc"] < pos["cong_chung"]
    if "giai_chap" in pos:
        assert pos["dat_coc"] < pos["giai_chap"] < pos["cong_chung"]
    if "cho_so" in pos:
        assert pos["cho_so"] < pos["dat_coc"]
    if "ep_coc" in flags:
        assert "giục" in next(s for s in r["steps"] if s["id"] == "dat_coc")["why"]


def test_tranh_chap_khong_phai_giai_chap_ngan_hang():
    """Rà mã PR #106: tin chỉ nhắc tranh chấp / kê biên → bước "chờ giải quyết xong" (trước đặt cọc), KHÔNG phải ngân hàng giải chấp."""
    ids = [s["id"] for s in B.plan({"the_chap"}, the_chap_phrases={"tranh chap"})["steps"]]
    assert "xong_tranh_chap" in ids and "giai_chap" not in ids and ids.index("xong_tranh_chap") < ids.index("dat_coc")
    ids = [s["id"] for s in B.plan({"the_chap"}, the_chap_phrases={"dang the chap"})["steps"]]
    assert "giai_chap" in ids and "xong_tranh_chap" not in ids
    ids = [s["id"] for s in B.plan({"the_chap"}, the_chap_phrases={"dang the chap", "bi ke bien"})["steps"]]
    assert {"giai_chap", "xong_tranh_chap"} <= set(ids)


def test_kiem_tin_kem_cac_buoc(monkeypatch):
    from app.services import listing_check
    monkeypatch.setattr(listing_check, "evidence", lambda lat, lon, types: {})
    r = listing_check.check("Sổ đang thế chấp ngân hàng, bán gấp.", 21.1405, 105.8468)
    ids = [s["id"] for s in r["buy_steps"]["steps"]]
    assert "giai_chap" in ids and ids.index("giai_chap") < ids.index("cong_chung")
    r = listing_check.check("Đất đang tranh chấp với hàng xóm, bán rẻ.", 21.1405, 105.8468)
    ids = [s["id"] for s in r["buy_steps"]["steps"]]
    assert "xong_tranh_chap" in ids and "giai_chap" not in ids


def test_ban_do_cong_nghe_ghi_sap_xep_to_po():
    import json
    from pathlib import Path
    d = json.loads((Path(__file__).resolve().parents[2] / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
    x = next(i for i in d["items"] if i["item"] == "Topological Sort")
    assert x["status"] == "used" and "services/buy_steps.py" in x["note"] and "roadmap" not in x
