"""BẢNG GIÁ RAO THAM CHIẾU THEO HUYỆN từ tin rao đất THẬT (v1.29.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có").

    backend/.venv/Scripts/python.exe ops/price_reference.py D:/tt-scratch      # thư mục chứa shard_0000..0002.parquet

Vì sao: người mua đọc tin "đất 2,5 tỷ, 120 m², không bao giờ ngập" không biết giá đó rẻ hay đắt so với quanh đó — và giá rẻ
bất thường thường đi kèm đúng những thứ TerraTwin đo được (ngập, giấy tờ chưa sạch, quy hoạch). Bảng này cho ô kiểm tin rao
đặt giá/m² của tin cạnh phân bố giá rao cùng huyện.

Nguồn: bộ công khai tinixai/vietnam-real-estates (Hugging Face, CC BY-NC 4.0) — đúng 3 shard đã ghim SHA-256 ở
ops/listing_gate_hf.py. Tin đăng 6–9/2025. Đây là GIÁ RAO (người bán tự đặt), không phải giá giao dịch, không phải bảng giá
Nhà nước. Giấy phép phi thương mại: dùng được khi TerraTwin miễn phí (TERRATWIN_BILLING tắt); trước khi thu tiền phải thay
nguồn có giấy phép thương mại.

Quy tắc làm sạch (ghi TRƯỚC khi xem kết quả, không chỉnh theo số ra):
  · loại "Đất"; giá đọc được thành số; 10 m² ≤ diện tích ≤ 100 ha;
  · giá ≥ 10 triệu đồng (bỏ tin ghi sai đơn vị kiểu "300000" cho 300 triệu); 1 000 ≤ giá/m² ≤ 2 tỷ đồng;
  · bỏ trùng theo (tỉnh, huyện, xã, giá, diện tích) — tin đăng lại nhiều lần chỉ tính một;
  · hai cỡ đất: "nho" ≤ 1 000 m² (lô đất ở/đất nền là chủ yếu), "lon" > 1 000 m² (vườn, rẫy, đất nông nghiệp lớn) — giá/m²
    hai cỡ chênh nhau hàng chục lần, trộn lại thì vô nghĩa;
  · một nhóm chỉ được dùng khi có ≥ 20 tin; huyện thiếu tin thì dùng cấp tỉnh.
Tên huyện của bộ tin (đơn vị 2025) được nối với ranh huyện 2020 (geoBoundaries, data/admin/vnm_adm2_2020.json — cái
flood_reports.locate dùng để biết thửa thuộc huyện nào): khớp tên đã gập dấu; quận số TP HCM → "Quan N"; huyện đổi tên/gộp
sau 2020 theo bảng ALIAS; tên còn mơ hồ (một tên ứng với cả huyện lẫn thị xã) thì KHÔNG đoán — chỉ vào số cấp tỉnh.

Kết quả backend/data/price_reference.json chỉ có SỐ TỔNG HỢP (phân vị giá/m²) — không chép chữ tin vào repo.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "backend" / "data" / "price_reference.json"
SHARDS = {   # trùng ops/listing_gate_hf.py RUNS
    "shard_0000.parquet": "e3fe7e7af9b4b4d01f6a93a3d9ba9dde49f7fc828eaa785a653d35d9d6a42e13",
    "shard_0001.parquet": "5c5600cde592f6d13d81898204d67c1bed54523c147e8a65666f436fdaf9c33e",
    "shard_0002.parquet": "d731d5785f9d46316c280e1353814f2477e35cef97092ae926e493c29447b2c9",
}
MIN_N = 20
SMALL_MAX_M2 = 1000.0
QS = (5, 10, 25, 50, 75, 90, 95)
PROVINCE_ALIAS = {"Huế": "Thừa Thiên Huế", "Hồ Chí Minh": "TP Hồ Chí Minh"}
# huyện đổi tên / gộp sau ranh 2020: (tỉnh 2020, tên trong bộ tin) → các huyện ranh 2020 cùng nhận số này
ALIAS = {
    ("TP Hồ Chí Minh", "Thủ Đức"): ("Thu Duc", "Quan 2", "Quan 9"),      # TP Thủ Đức (2021) = Thủ Đức + Q2 + Q9
    ("Bà Rịa – Vũng Tàu", "Phú Mỹ"): ("Tan Thanh",),                      # Tân Thành → thị xã Phú Mỹ (2018)
    ("Bà Rịa – Vũng Tàu", "Long Đất"): ("Long Dien", "Dat Do"),            # Long Điền + Đất Đỏ → Long Đất
    ("Thanh Hóa", "Nghi Sơn"): ("Tinh Gia",),                              # Tĩnh Gia → thị xã Nghi Sơn (2020)
}


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _sig(x: float) -> float:
    """3 chữ số có nghĩa — đủ cho giá rao, bảng gọn."""
    from math import floor, log10
    return float(round(x, 2 - int(floor(log10(abs(x)))))) if x else 0.0


def load(folder: Path) -> list[tuple[str, str | None, float, float]]:
    """[(tỉnh, huyện, giá đồng, diện tích m²)] sau lọc + bỏ trùng."""
    import duckdb
    rows, seen = [], set()
    for name, sha in SHARDS.items():
        p = folder / name
        assert _sha(p) == sha, f"{name}: SHA-256 lệch — không phải shard đã ghim"
        lit = p.as_posix().replace("'", "''")
        q = (f"SELECT province_name, district_name, ward_name, try_cast(price AS DOUBLE) AS v, area FROM read_parquet('{lit}') "
             "WHERE property_type_name = 'Đất' AND try_cast(price AS DOUBLE) IS NOT NULL AND area IS NOT NULL")
        for prov, dist, ward, v, a in duckdb.sql(q).fetchall():
            if not prov or not (10 <= a <= 1_000_000) or v < 10_000_000 or not (1_000 <= v / a <= 2_000_000_000):
                continue
            k = (prov, dist, ward, v, a)
            if k in seen:
                continue
            seen.add(k)
            rows.append((prov, dist, v, a))
    return rows


def _units() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """(tỉnh 2020 → {tên huyện đã gập → tên huyện ranh 2020}, tên tỉnh đã gập → tên tỉnh ranh 2020)."""
    from app.services.flood_reports import fold
    d = json.loads((ROOT / "backend" / "data" / "admin" / "vnm_adm2_2020.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, str]] = defaultdict(dict)
    names: dict[str, str] = {}
    for u in d["units"]:
        out[u["province"]][fold(u["name"])] = u["name"]
        names[fold(u["province"])] = u["province"]
    return out, names


def resolve(prov2020: str, dist: str | None, units: dict[str, dict[str, str]]) -> tuple[str, ...]:
    """Huyện ranh 2020 nhận số của (tỉnh, huyện trong bộ tin); () = không nối chắc được → chỉ tính cấp tỉnh."""
    from app.services.flood_reports import fold
    if not dist:
        return ()
    if (prov2020, dist) in ALIAS:
        return ALIAS[(prov2020, dist)]
    have = units.get(prov2020, {})
    f = fold(dist)
    if f in have:
        return (have[f],)
    if dist.strip().isdigit() and fold("Quan " + dist) in have:
        return (have[fold("Quan " + dist)],)
    cands = [have[k] for k in (fold("Huyen " + dist), fold("Thi xa " + dist), fold("Thanh pho " + dist)) if k in have]
    return (cands[0],) if len(cands) == 1 else ()


def _stats(vals: list[float]) -> dict | None:
    if len(vals) < MIN_N:
        return None
    import numpy as np
    q = np.percentile(np.asarray(vals), QS)
    return {"n": len(vals), "q": [_sig(float(x)) for x in q]}


def build(rows: list[tuple[str, str | None, float, float]]) -> dict:
    from app.services.flood_reports import fold
    units, prov_names = _units()
    by_d: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: {"nho": [], "lon": []})
    by_p: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"nho": [], "lon": []})
    shown: dict[tuple[str, str], str] = {}
    n_district = 0
    unresolved: dict[tuple[str, str], int] = defaultdict(int)
    for prov, dist, v, a in rows:
        p20 = PROVINCE_ALIAS.get(prov, prov)
        p20 = prov_names.get(fold(p20), p20)            # "Bà Rịa - Vũng Tàu" (gạch nối) = "Bà Rịa – Vũng Tàu" (gạch dài) ranh 2020
        band = "nho" if a <= SMALL_MAX_M2 else "lon"
        ppm2 = v / a
        by_p[p20][band].append(ppm2)
        targets = resolve(p20, dist, units)
        if targets:
            n_district += 1
        elif dist:
            unresolved[(p20, dist)] += 1
        for t in targets:
            by_d[(p20, t)][band].append(ppm2)
            shown[(p20, t)] = dist                       # tên trong bộ tin (đơn vị 2025) — người mua quen tên này
    districts, provinces = {}, {}
    for (p20, t), bands in sorted(by_d.items()):
        st = {b: s for b, vals in bands.items() if (s := _stats(vals))}
        if st:
            districts[f"{fold(p20)}|{fold(t)}"] = {"province": p20, "district": shown[(p20, t)], "bands": st}
    for p20, bands in sorted(by_p.items()):
        st = {b: s for b, vals in bands.items() if (s := _stats(vals))}
        if st:
            provinces[fold(p20)] = {"province": p20, "bands": st}
    top_unresolved = sorted(unresolved.items(), key=lambda kv: -kv[1])[:12]
    return {
        "meta": {
            "source": "tinixai/vietnam-real-estates (Hugging Face, CC BY-NC 4.0) — 3 shard ghim SHA-256 ở ops/listing_gate_hf.py",
            "period": "6–9/2025",
            "kind": "Giá RAO (người bán đặt) — không phải giá giao dịch, không phải bảng giá Nhà nước",
            "license_note": "Phi thương mại: dùng khi TerraTwin miễn phí; trước khi thu tiền phải thay nguồn có giấy phép thương mại.",
            "rules": "loại Đất; 10 m²–100 ha; giá ≥ 10 triệu; 1 nghìn–2 tỷ đồng/m²; bỏ trùng (tỉnh, huyện, xã, giá, diện tích); "
                     f"nhóm ≥ {MIN_N} tin; cỡ 'nho' ≤ {SMALL_MAX_M2:.0f} m², 'lon' > {SMALL_MAX_M2:.0f} m²",
            "quantiles": list(QS), "unit": "đồng/m²", "min_n": MIN_N, "small_max_m2": SMALL_MAX_M2,
            "n_listings": len(rows), "n_matched_district": n_district,
            "n_districts": len(districts), "n_provinces": len(provinces),
            "unresolved_top": [{"province": p, "district": d, "n": n} for (p, d), n in top_unresolved],
            "boundaries": "huyện ranh 2020 (geoBoundaries, data/admin/vnm_adm2_2020.json)",
            "script": "ops/price_reference.py",
        },
        "districts": districts,
        "provinces": provinces,
    }


def main() -> None:
    rows = load(Path(sys.argv[1] if len(sys.argv) > 1 else "D:/tt-scratch"))
    out = build(rows)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    m = out["meta"]
    print(f"{m['n_listings']} tin sau lọc · {m['n_matched_district']} nối được huyện · {m['n_districts']} huyện · "
          f"{m['n_provinces']} tỉnh → {OUT} ({OUT.stat().st_size // 1024} KB)")
    print("chưa nối được (nhiều tin nhất):", m["unresolved_top"])


if __name__ == "__main__":
    main()
