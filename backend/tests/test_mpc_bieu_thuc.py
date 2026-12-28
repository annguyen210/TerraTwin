"""28/12/2026: Planetary Computer từ chối tham số `expression` dài hơn 384 ký tự (400 BadRequestError) — masked_stats từng gửi 851
ký tự nên mọi chuỗi chỉ số Sentinel-2 im lặng trả None. Khoá lại: mọi biểu thức gửi đi ≤ 384 ký tự, kết quả ghép đúng thứ tự."""
import urllib.parse

import pytest

from app.services import mpc


@pytest.mark.parametrize("index", sorted(mpc.EXPR))
@pytest.mark.parametrize("offset", [False, True])
def test_moi_luot_goi_duoi_gioi_han(monkeypatch, index, offset):
    sent = []

    def fake_call(url, payload=None, timeout=None):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        expr = q["expression"][0]
        sent.append(expr)
        n = len(expr.split(";"))
        # giả máy chủ: band i trả count/mean/min/max theo vị trí TOÀN CỤC của biểu thức
        base = sum(len(e.split(";")) for e in sent[:-1])
        vals = [(100.0, 0.36), (100.0, 0.9), (100.0, 0.16), (100.0, 0.1), (100.0, 0.8)]
        return {"properties": {"statistics": {f"b{base + i}": {"count": vals[base + i][0], "mean": vals[base + i][1],
                                                                  "min": 0.1, "max": 0.8} for i in range(n)}}}
    monkeypatch.setattr(mpc, "_call", fake_call)
    st = mpc.masked_stats("ITEM", [105.0, 21.0, 105.01, 21.01], index, offset)
    assert sent and all(len(e) <= mpc.EXPR_MAX for e in sent), [len(e) for e in sent]
    assert sum(len(e.split(";")) for e in sent) == 5
    assert len(sent) == 1, f"{len(sent)} lượt gọi mỗi cảnh — mỗi lượt tốn hạn mức Planetary Computer dùng chung (E2E #381–#382)"
    assert st is not None and abs(st["mean"] - 0.4) < 1e-9 and abs(st["clear_pct"] - 90.0) < 1e-9


def test_mat_na_gon_cung_tap_lop():
    import numpy as np            # cùng ngữ nghĩa toán tử & | > < == với numexpr của máy chủ titiler
    scl = np.arange(0, 12)
    got = np.asarray(eval(mpc._SCL_MASK.replace("SCL", "scl")))
    assert set(scl[got].tolist()) == set(mpc.SCL_CLEAR)


def test_bieu_thuc_qua_dai_bao_ngay():
    with pytest.raises(ValueError):
        mpc.pack_expressions(["x" * 400])
    assert mpc.pack_expressions(["a" * 200, "b" * 200, "c" * 100]) == [["a" * 200], ["b" * 200, "c" * 100]]


def test_thong_ke_quang_hoc_di_tran_con(monkeypatch):
    """28/12/2026 (E2E #381–#383): thống kê ảnh quang học giữ trần con trước trần chung — radar luôn còn lượt."""
    from app.services import jobs
    pools = []
    real = jobs.upstream

    class spy(real):
        __slots__ = ()

        def __init__(self, pool="default"):
            pools.append(pool)
            super().__init__(pool)
    monkeypatch.setattr(jobs, "upstream", spy)
    monkeypatch.setattr(mpc, "_pc_request", lambda url, payload, timeout: {"properties": {"statistics": {
        f"b{i}": {"count": 100.0, "mean": 0.5, "min": 0.1, "max": 0.9} for i in range(5)}}})
    assert mpc.masked_stats("ITEM", [105.0, 21.0, 105.01, 21.01], "NDVI", True) is not None
    assert pools == ["pc-opt", "pc"]
    assert jobs._PC_OPT_LIMIT < jobs._PC_LIMIT
