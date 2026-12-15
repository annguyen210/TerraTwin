"""Dựng tệp Parquet cho Phòng dữ liệu (/du-lieu, v1.22.0 — đợt D của file full upgrade, 14/12/2026).

Nguồn: backend/data/analog_corpus.npz — kho 1 098 điểm ngẫu nhiên toàn quốc đã đọc radar Sentinel-1 2017→2025 (bộ khả năng
ngập v1–v3, đóng băng ở giao thức analog_v1). Chỉ lấy các cột đã công bố; KHÔNG đọc lại radar, KHÔNG thêm số mới, bỏ vectơ
AlphaEarth 64 chiều (nặng, không đọc được bằng mắt).

Ghi:
  frontend/public/data/diem-radar-1098.parquet  — nén zstd, DuckDB-WASM đọc ngay trong trình duyệt
  frontend/public/data/diem-radar-1098.json     — mô tả cột + SHA-256 của kho nguồn và của tệp Parquet

Chạy (máy dev, cần duckdb trong backend/.venv — KHÔNG có trong requirements.txt của máy chủ):
  backend/.venv/Scripts/python.exe ops/build_radar_parquet.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "data" / "analog_corpus.npz"
OUT_DIR = ROOT / "frontend" / "public" / "data"
PARQUET = OUT_DIR / "diem-radar-1098.parquet"
MANIFEST = OUT_DIR / "diem-radar-1098.json"

TERRAIN = ("elev_m", "slope_deg", "relief_m", "dist_coast_km", "dist_river_km")   # thứ tự cột terrain trong kho (ops/analog_arena.py)

COLUMNS = [
    ("ma_diem", "VARCHAR", "Mã điểm trong kho (bộ v1/v2/v3 : số thứ tự)"),
    ("bo", "VARCHAR", "Bộ điểm gốc: v1, v2 hoặc v3 (ba lượt chấm khả năng ngập)"),
    ("tinh_cu", "VARCHAR", "Tỉnh theo ranh 2020 (63 tỉnh, trước sáp nhập 2025)"),
    ("huyen_cu", "VARCHAR", "Huyện theo ranh ADM2 2020, viết không dấu như nguồn"),
    ("vi_do", "DOUBLE", "Vĩ độ (WGS84)"),
    ("kinh_do", "DOUBLE", "Kinh độ (WGS84)"),
    ("cao_do_m", "DOUBLE", "Độ cao Copernicus DEM 30 m (m)"),
    ("do_doc_do", "DOUBLE", "Độ dốc (độ)"),
    ("chenh_cao_m", "DOUBLE", "Chênh cao quanh điểm (m)"),
    ("cach_bien_km", "DOUBLE", "Khoảng cách tới bờ biển (km)"),
    ("cach_song_km", "DOUBLE", "Khoảng cách tới sông lớn (km)"),
    ("so_dot_nuoc", "INTEGER", "Số đợt nước phủ radar Sentinel-1 thấy, 2017→2025"),
    ("so_canh_radar", "INTEGER", "Số cảnh radar đã đọc ở điểm này"),
    ("tung_co_nuoc", "BOOLEAN", "Radar từng thấy nước phủ (= so_dot_nuoc > 0)"),
]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rows() -> list[list]:
    z = np.load(SRC, allow_pickle=False)
    t = z["terrain"]
    out = []
    for i in range(len(z["key"])):
        n_ev = int(z["n_events"][i])
        assert bool(z["label"][i]) == (n_ev > 0), f"nhãn lệch số đợt ở {z['key'][i]}"
        out.append([str(z["key"][i]), str(z["src"][i]), str(z["province"][i]), str(z["district"][i]),
                    round(float(z["lat"][i]), 5), round(float(z["lon"][i]), 5),
                    *[round(float(v), 2) for v in t[i]], n_ev, int(z["n_scenes"][i]), "true" if n_ev > 0 else "false"])
    return out


def main() -> None:
    import duckdb  # chỉ có ở máy dev

    data = rows()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "rows.csv"
        with csv_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow([c for c, _, _ in COLUMNS])
            w.writerows(data)
        types = ", ".join(f"'{c}': '{t}'" for c, t, _ in COLUMNS)
        PARQUET.unlink(missing_ok=True)   # chạy lại thì ghi mới, không phụ thuộc COPY có ghi đè hay không (rà mã PR #101)
        con = duckdb.connect()
        con.execute(f"COPY (SELECT * FROM read_csv('{csv_path.as_posix()}', header = true, columns = {{{types}}}) "
                    f"ORDER BY ma_diem) TO '{PARQUET.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        n = con.execute(f"SELECT count(*) FROM read_parquet('{PARQUET.as_posix()}')").fetchone()[0]
    assert n == len(data) == 1098, n
    manifest = {
        "name": "diem_radar",
        "title": "1 098 điểm đã đo nước phủ bằng radar Sentinel-1 (2017→2025)",
        "source": "backend/data/analog_corpus.npz — kho đóng băng của giao thức analog_v1 (bộ khả năng ngập v1–v3); "
                  "không đọc lại radar, không thêm số mới.",
        "source_sha256": sha256(SRC),
        "parquet_sha256": sha256(PARQUET),
        "rows": n,
        "columns": [{"name": c, "type": t, "desc": d} for c, t, d in COLUMNS],
        "built": "2026-12-14",
        "builder": "ops/build_radar_parquet.py",
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{n} dòng → {PARQUET.relative_to(ROOT)} ({PARQUET.stat().st_size} byte)")


if __name__ == "__main__":
    main()
