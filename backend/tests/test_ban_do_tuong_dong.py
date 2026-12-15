"""Bản đồ tương đồng đất /kham-pha (v1.24.0, 15/12/2026 — đợt G1 của file full upgrade).

UMAP / HDBSCAN / OPTICS / LDA / FP-Growth / Apriori chạy lúc dựng (ops/similarity_map.py, thư viện không có trên máy chủ), nên bài
kiểm ở đây ghim DỮ LIỆU công khai: dựng từ đúng kho đóng băng analog_v1 (SHA-256), đủ 1 098 điểm khớp toạ độ + nhãn nước của kho,
số đếm cụm khớp từng điểm, và mỗi luật địa hình được ĐẾM LẠI từ kho bằng chính hàm chia khoảng của script — không tin số ghi sẵn.
"""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend" / "public" / "data" / "ban-do-tuong-dong.json"
CORPUS = ROOT / "backend" / "data" / "analog_corpus.npz"
PAGE = ROOT / "frontend" / "app" / "kham-pha" / "page.tsx"
D = json.loads(OUT.read_text(encoding="utf-8"))
with np.load(CORPUS, allow_pickle=False) as _npz:     # đóng tệp zip ngay (rà mã PR #103) — chép mảng ra dict
    Z = {k: _npz[k] for k in _npz.files}


def _script():
    spec = importlib.util.spec_from_file_location("similarity_map", ROOT / "ops" / "similarity_map.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # chỉ nạp hàm; umap / mlxtend / sklearn nhập TRONG main() nên CI không cần
    return mod


def test_dung_kho_dong_bang_va_du_diem():
    assert D["source_sha256"] == hashlib.sha256(CORPUS.read_bytes()).hexdigest()
    assert D["metrics"]["n"] == len(D["points"]) == len(Z["key"]) == 1098
    by = {p["k"]: p for p in D["points"]}
    assert len(by) == 1098
    for i, k in enumerate(Z["key"]):
        p = by[str(k)]
        assert p["la"] == pytest.approx(float(Z["lat"][i]), abs=1e-5) and p["lo"] == pytest.approx(float(Z["lon"][i]), abs=1e-5)
        assert p["w"] == int(Z["label"][i]) and p["n"] == int(Z["n_events"][i]) and p["p"] == str(Z["province"][i])
        assert (p["n"] > 0) == bool(p["w"])          # "từng có nước" đúng nghĩa: radar thấy ít nhất một đợt
    assert D["base_wet_pct"] == round(100 * float(Z["label"].mean()), 1)
    assert D["river_cap_km"] == pytest.approx(float(Z["terrain"][:, 4].max()))


def test_cum_khop_tung_diem():
    cl = D["clusters"]
    assert [c["id"] for c in cl] == list(range(1, D["metrics"]["hdbscan"]["clusters"] + 1))
    assert [c["size"] for c in cl] == sorted((c["size"] for c in cl), reverse=True)        # cụm 1 = lớn nhất
    for c in cl:
        m = [p for p in D["points"] if p["c"] == c["id"]]
        assert len(m) == c["size"] >= D["metrics"]["hdbscan"]["min_cluster_size"]
        assert c["flood_pct"] == round(100 * sum(p["w"] for p in m) / len(m), 1)
    noise = sum(1 for p in D["points"] if p["c"] == 0)
    assert noise + sum(c["size"] for c in cl) == 1098
    assert D["metrics"]["hdbscan"]["noise_pct"] == round(100 * noise / 1098, 1)
    # các cụm phải thật sự khác nhau về nước — nếu chia cụm không liên quan gì tới nước thì trang không có gì để nói
    assert max(c["flood_pct"] for c in cl) - min(c["flood_pct"] for c in cl) > 50


def test_luat_dem_lai_tu_kho():
    """Mỗi luật: đếm lại số điểm khớp điều kiện (n_if) và khớp cả kết quả (n) bằng _bins của script trên kho đóng băng."""
    bins = _script()._bins
    tx = [set(bins(Z["terrain"][i], float(Z["lat"][i]), -1)) for i in range(1098)]
    wet = Z["label"].astype(bool)
    rules = D["rules_wet"] + D["rules_dry"]
    assert len(D["rules_wet"]) >= 5 and len(D["rules_dry"]) >= 3
    for r in rules:
        assert not any(x.startswith("cụm ") for x in r["if"]) and 1 <= len(r["if"]) <= 3
        hit = np.array([set(r["if"]) <= t for t in tx])
        target = wet if r["then"] == "từng có nước" else ~wet
        assert int(hit.sum()) == r["n_if"] and int((hit & target).sum()) == r["n"], r
        assert r["n"] >= 20 and r["conf"] == pytest.approx(r["n"] / r["n_if"], abs=1e-3)
        base = wet.mean() if r["then"] == "từng có nước" else 1 - wet.mean()
        assert r["lift"] == pytest.approx(r["conf"] / base, abs=0.01)
    assert all(r["lift"] >= 1.6 for r in D["rules_wet"])
    assert D["metrics"]["rules"]["apriori_equals_fpgrowth"] is True


def test_lda_va_optics_ghi_trung_thuc():
    lda = D["metrics"]["lda"]
    assert len(lda["weights"]) == 5 and 0.5 < lda["cv_balanced_accuracy"] < 1 and lda["cv_sd"] < 0.1
    wet = [p["lda"] for p in D["points"] if p["w"]]
    dry = [p["lda"] for p in D["points"] if not p["w"]]
    assert np.mean(wet) > np.mean(dry)            # trục dương = phía từng có nước (trang vẽ "phải: thấp, phẳng")
    op = D["metrics"]["optics"]
    assert op["ari_vs_hdbscan"] is not None and -1 <= op["ari_vs_hdbscan"] <= 1
    assert "không phải mô hình dự báo" in D["kind"]


def test_trang_dich_du_dieu_kien_va_co_loi_vao():
    """Điều kiện luật sinh bằng tiếng Việt ở script — bản tiếng Anh dịch ở trang, phải đủ; và có đường vào trang."""
    page = PAGE.read_text(encoding="utf-8")
    items = {x for r in D["rules_wet"] + D["rules_dry"] for x in r["if"]}
    missing = [x for x in items if f'"{x}":' not in page]
    assert not missing, missing
    feats = {w["feature"] for w in D["metrics"]["lda"]["weights"]}
    assert all(f'"{f}":' in page for f in feats)
    sim = (ROOT / "frontend" / "components" / "SimilarPlaces.tsx").read_text(encoding="utf-8")
    assert "/kham-pha?lat=" in sim
    assert "/kham-pha" in (ROOT / "frontend" / "app" / "sitemap.ts").read_text(encoding="utf-8")
    assert re.search(r'"/kham-pha"', (ROOT / "ops" / "a11y_axe.py").read_text(encoding="utf-8"))


def test_ban_do_cong_nghe_ghi_6_muc_dang_dung():
    d = json.loads((ROOT / "backend" / "data" / "tech_map.json").read_text(encoding="utf-8"))
    by = {x["item"]: x for x in d["items"]}
    for name in ("UMAP", "HDBSCAN", "OPTICS", "Linear Discriminant Analysis (LDA)", "Apriori", "FP-Growth"):
        x = by[name]
        assert x["status"] == "used" and "/kham-pha" in x["note"] and "ops/similarity_map.py" in x["note"] and "roadmap" not in x
