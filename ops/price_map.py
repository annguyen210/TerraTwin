"""BẢN ĐỒ GIÁ RAO ĐẤT × NGẬP THEO HUYỆN (v1.31.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có", bản 3/3).

    backend/.venv/Scripts/python.exe ops/price_map.py

Ghép hai thứ TerraTwin đã có thành MỘT bản đồ cả nước cho người mua đất:
  · giá RAO đất trung vị theo huyện (lô ≤ 1.000 m²) — backend/data/price_reference.json (ops/price_reference.py, 153 291 tin
    đất thật 6–9/2025, CC BY-NC 4.0);
  · 1 098 điểm đã đo nước bằng radar Sentinel-1 2017→2025 — frontend/public/data/ban-do-tuong-dong.json (kho analog_v1).
Ranh huyện 2020 (geoBoundaries VNM ADM2, CC BY 3.0 IGO) giản lược thêm ~1 km cho nhẹ trang (chỉ để TÔ MÀU, không dùng để
xác định thửa thuộc huyện nào — việc đó vẫn là flood_reports.locate trên ranh ~100 m).

Không suy diễn: huyện không có tin rao đủ 20 tin thì để xám ("chưa đủ tin"); điểm radar thưa (1 098 điểm / 708 huyện) — bản đồ
chỉ đặt hai lớp số đo cạnh nhau, KHÔNG tính "điểm rủi ro giá".
Kết quả: frontend/public/data/gia-huyen.json (GeoJSON + danh sách tóm tắt).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "frontend" / "public" / "data" / "gia-huyen.json"
BACK = ROOT / "backend" / "data" / "district_profile.json"
TOL_DEG = 0.01            # ~1 km — đủ để tô màu cả nước
NDIG = 3


def _round(geom):
    from shapely.geometry import mapping
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], NDIG), round(c[1], NDIG)]
    m = mapping(geom)
    return {"type": m["type"], "coordinates": r(m["coordinates"])}


def main() -> None:
    from shapely.geometry import shape

    from app.services.flood_reports import fold
    adm = json.loads((ROOT / "backend" / "data" / "admin" / "vnm_adm2_2020.json").read_text(encoding="utf-8"))
    price = json.loads((ROOT / "backend" / "data" / "price_reference.json").read_text(encoding="utf-8"))
    pts = json.loads((ROOT / "frontend" / "public" / "data" / "ban-do-tuong-dong.json").read_text(encoding="utf-8"))["points"]
    radar: dict[str, dict] = {}
    for p in pts:
        k = f"{fold(p['p'])}|{fold(p['d'])}"
        r = radar.setdefault(k, {"rp": 0, "rw": 0, "rn": 0})
        r["rp"] += 1
        r["rw"] += 1 if p.get("w") else 0
        r["rn"] += int(p.get("n") or 0)
    feats, rows = [], []
    for u in adm["units"]:
        k = f"{fold(u['province'])}|{fold(u['name'])}"
        d = price["districts"].get(k)
        s = (d or {}).get("bands", {}).get("nho")
        rd = radar.get(k, {"rp": 0, "rw": 0, "rn": 0})
        geom = shape({"type": u["type"], "coordinates": u["coordinates"]}).simplify(TOL_DEG, preserve_topology=True)
        if geom.is_empty:
            continue
        props = {"k": k, "d": (d or {}).get("district") or u["name"], "p": u["province"], **rd}
        if s:
            props.update(n=s["n"], m=round(s["q"][3] / 1e6, 2), lo=round(s["q"][2] / 1e6, 2), hi=round(s["q"][4] / 1e6, 2))
        c = geom.representative_point()
        props.update(cy=round(c.y, 4), cx=round(c.x, 4))
        feats.append({"type": "Feature", "geometry": _round(geom), "properties": props})
        if s:
            rows.append(props)
    priced = sorted(r["m"] for r in rows)
    national = priced[len(priced) // 2] if priced else None
    hi_wet = sorted((r for r in rows if r["m"] >= (national or 0) and r["rw"] > 0), key=lambda r: (-r["rw"], -r["m"]))
    out = {
        "title": "Bản đồ giá rao đất × ngập theo huyện",
        "builder": "ops/price_map.py",
        "price_source": price["meta"]["source"], "price_period": price["meta"]["period"], "price_kind": price["meta"]["kind"],
        "radar_source": "1 098 điểm đo nước radar Sentinel-1 2017→2025 (kho analog_v1, frontend/public/data/ban-do-tuong-dong.json)",
        "boundaries": "geoBoundaries VNM ADM2 2020 (Chính phủ Việt Nam qua HDX, CC BY 3.0 IGO), giản lược ~1 km để tô màu",
        "n_districts": len(feats), "n_priced": len(rows), "national_median": national,
        "n_radar_points": len(pts), "n_radar_wet": sum(1 for p in pts if p.get("w")),
        "high_and_wet": [r["k"] for r in hi_wet],
        "type": "FeatureCollection", "features": feats,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # v1.32.0: hồ sơ gọn từng huyện cho máy chủ (gợi ý khu vực thay thế — services/alternatives.py): không hình học
    prof = {f["properties"]["k"]: {k: f["properties"][k] for k in ("d", "p", "cy", "cx", "rp", "rw", "rn", "m", "lo", "hi", "n")
                                   if k in f["properties"]} for f in feats}
    BACK.write_text(json.dumps({"source": "ops/price_map.py", "national_median": national, "districts": prof},
                               ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(feats)} huyện, {len(rows)} có giá, trung vị cả nước {national} triệu/m², {len(hi_wet)} huyện giá ≥ trung vị mà radar "
          f"thấy nước → {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
