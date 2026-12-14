"""NƠI GIỐNG THỬA NÀY — phương pháp so sánh của thẩm định đất, bằng vectơ vệ tinh AlphaEarth (đợt E, 14/12/2026).

Giao thức đăng ký trước data/eval/analog_v1_protocol.json (commit 499ce2c). Kho data/analog_corpus.npz: 1 098 điểm ngẫu nhiên
toàn quốc (bộ khả năng ngập v1–v3) với SỐ ĐO radar Sentinel-1 2017–2025 đã công bố + vectơ AlphaEarth 2025 (~110 m quanh điểm).

  • national — 8 nơi giống thửa nhất (tìm chính xác bằng vét cạn numpy — bảng đo chỉ mục đăng ký trước cho thấy ở 64 chiều cây
    Ball CHẬM hơn: 5,75 ms so với 0,65 ms trên 1 098 vectơ, kết quả như nhau) kèm số đợt nước phủ đã đo ở mỗi nơi.
  • nearest  — 8 điểm đo GẦN thửa nhất (cây KD trên toạ độ cầu 3 chiều — dây cung đơn điệu theo khoảng cách mặt cầu).
  • local    — ảnh độ giống quanh thửa ±1,2 km (cosine với từng điểm ảnh 10 m) — chỉ là hình ảnh, không phải nhãn.
  • indicator — câu "X trong k nơi giống nhất từng có nước phủ" CHỈ khi bảng chấm đăng ký trước ĐẠT; trượt thì không hiện
    con số tổng hợp nào (giao thức, mục product_regardless_of_gate / gate.note).
"""
from __future__ import annotations

import base64
import io
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.services import cache_store
from app.services.reqlang import tr

DATA = Path(__file__).resolve().parents[2] / "data"
CORPUS = DATA / "analog_corpus.npz"
RESULT = DATA / "eval" / "analog_v1_result.json"
YEAR = 2025
HALF_PX = 5
LOCAL_KM = 1.2
N_SHOW = 8
SAME_PLACE_KM = 0.5
LO = 0.7                       # mép dưới thang màu độ giống
_TTL = 30 * 24 * 3600
R_EARTH = 6371.0088
ATTRIBUTION = "The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind."


def _xyz(lat, lon) -> np.ndarray:
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1) * R_EARTH


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH * math.asin(min(1.0, math.sqrt(a)))


@lru_cache(maxsize=1)
def corpus() -> dict | None:
    from app.services import vindex
    try:
        z = np.load(CORPUS, allow_pickle=False)
    except (OSError, ValueError):
        return None
    c = {k: z[k] for k in z.files}
    c["kd"] = vindex.KDTree(_xyz(c["lat"], c["lon"]), leaf=16)
    return c


@lru_cache(maxsize=1)
def evaluation() -> dict | None:
    try:
        r = json.loads(RESULT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {"passed": bool(r.get("passed")), "k": r.get("k"), "auc": r.get("auc"), "brier_skill": r.get("brier_skill"),
            "auc_elevation": (r.get("supplementary") or {}).get("auc_elevation_model")}


def _province(name: str) -> str:
    """Tỉnh của điểm mẫu là tỉnh TRƯỚC sáp nhập 7/2025 (ranh 2020) — tỉnh đã nhập vào tỉnh khác ghi "… cũ" như các trang khác
    (kiểm 14/12/2026: bảng hiện "Hải Dương" như tỉnh còn tồn tại)."""
    from app.services.place import _OLD_PROVINCE, _fold
    return name + tr(" cũ", " (former)") if _fold(name) in _OLD_PROVINCE else name


def _row(c: dict, i: int, v: np.ndarray, lat: float, lon: float) -> dict:
    return {"key": str(c["key"][i]), "province": _province(str(c["province"][i])), "district": str(c["district"][i]),
            "lat": round(float(c["lat"][i]), 5), "lon": round(float(c["lon"][i]), 5),
            "similarity": round(float(c["emb"][i] @ v), 3),
            "km": round(haversine_km(lat, lon, float(c["lat"][i]), float(c["lon"][i])), 1),
            "n_events": int(c["n_events"][i]), "n_scenes": int(c["n_scenes"][i]), "water_seen": bool(c["label"][i])}


def _ramp(s: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """Độ giống → RGBA: < 0,7 trong suốt; 0,7 → 1 đậm dần một sắc lục lam (thang tuần tự, không bảng màu cầu vồng). Đo thử
    14/12: cosine AlphaEarth quanh một thửa có trung vị 0,77–0,91 — thang bắt đầu từ 0,5 sẽ tô gần như cả khung."""
    t = np.clip((s - LO) / (1.0 - LO), 0.0, 1.0)
    lo, hi = np.array([224, 243, 238]), np.array([0, 109, 119])
    rgb = (lo[None, None, :] * (1 - t[..., None]) + hi[None, None, :] * t[..., None]).astype(np.uint8)
    alpha = np.where(ok & (s >= LO), (60 + 170 * t).astype(np.uint8), 0).astype(np.uint8)
    return np.dstack([rgb, alpha])


def local_map(lat: float, lon: float, v: np.ndarray) -> dict | None:
    from PIL import Image

    from app.services import aef
    dlat = LOCAL_KM / 111.32
    dlon = LOCAL_KM / (111.32 * max(0.2, math.cos(math.radians(lat))))
    g, (w, s_, e, n) = aef.grid(lat - dlat, lon - dlon, lat + dlat, lon + dlon, YEAR)
    ok = ~(g == aef.NODATA).any(axis=0)
    if not ok.any():
        return None
    H, W = ok.shape
    sim = np.full((H, W), np.nan, dtype=np.float32)
    for r0 in range(0, H, 48):                  # theo dải 48 hàng: giải lượng tử cả lưới một lượt tốn ~50 MB (Render free 512 MB)
        blk = g[:, r0:r0 + 48, :]
        sim[r0:r0 + 48] = np.tensordot(v, aef.dequantize(blk), axes=(0, 0))
    sim = np.where(ok, sim, np.nan)
    buf = io.BytesIO()
    Image.fromarray(_ramp(np.nan_to_num(sim, nan=0.0), ok), "RGBA").save(buf, "PNG", optimize=True)
    vals = sim[ok]
    return {"png": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            "bounds": [round(w, 6), round(s_, 6), round(e, 6), round(n, 6)], "size": [W, H],
            "scale": [LO, 1.0], "share_ge_0_9": round(float((vals >= 0.9).mean()), 3), "share_ge_0_8": round(float((vals >= 0.8).mean()), 3),
            "valid_share": round(float(ok.mean()), 3)}


def cache_key(lat: float, lon: float) -> str | None:
    c = corpus()
    return None if c is None else cache_store.make_key("analogs", round(lat, 5), round(lon, 5), len(c["key"]),
                                                         (evaluation() or {}).get("passed"))


def similar(lat: float, lon: float) -> dict:
    c = corpus()
    if c is None:
        return {"available": False, "message": tr("Chưa có kho điểm so sánh.", "The comparison set is not available.")}
    key = cache_key(lat, lon)
    hit = cache_store.get(key)
    if hit is not None:
        return hit
    from app.services import aef, vindex
    v, n_px = aef.around(lat, lon, YEAR, half_px=HALF_PX)
    if v is None:
        return {"available": False, "message": tr("AlphaEarth không có dữ liệu năm 2025 ở vị trí này.",
                                                  "AlphaEarth has no 2025 data at this location.")}
    v = v.astype(np.float32)
    idx, _ = vindex.brute_knn(c["emb"], v, N_SHOW + 4)
    national = [r for r in (_row(c, int(i), v, lat, lon) for i in idx) if r["km"] >= SAME_PLACE_KM][:N_SHOW]
    jdx, _ = c["kd"].query(_xyz(lat, lon), N_SHOW)
    nearest = [_row(c, int(i), v, lat, lon) for i in jdx]
    ev = evaluation()
    indicator = None
    if ev and ev["passed"] and ev.get("k"):
        k = int(ev["k"])
        kidx, _ = vindex.brute_knn(c["emb"], v, k + 4)       # như lúc chấm: không đếm chính chỗ đang xét (< 0,5 km)
        kidx = [int(i) for i in kidx if haversine_km(lat, lon, float(c["lat"][i]), float(c["lon"][i])) >= SAME_PLACE_KM][:k]
        pos = int(sum(int(c["label"][i]) for i in kidx))
        indicator = {"k": k, "water_seen": pos, "auc": ev["auc"],
                     "sentence": tr(f"{pos} trong {k} nơi giống thửa nhất từng có nước phủ trên radar 2017–2025 — chỉ báo phụ "
                                    f"(AUC {str(ev['auc']).replace('.', ',')} trên các tỉnh giữ riêng); lịch sử radar của chính thửa đáng tin hơn.",
                                    f"{pos} of the {k} most similar places had water on radar in 2017–2025 — a secondary "
                                    f"indicator (AUC {ev['auc']} on held-out provinces); the plot's own radar history is more reliable.")}
    out = {
        "available": True, "year": YEAR, "n_corpus": int(len(c["key"])), "n_px": n_px,
        "national": national, "nearest": nearest, "local": local_map(lat, lon, v), "indicator": indicator,
        "evaluation": ev,
        "note": (tr("Danh sách để tự so sánh: mỗi nơi kèm số đợt nước phủ radar ĐÃ ĐO ở chính nơi đó. Bảng chấm đăng ký trước "
                    "cho thấy cách đếm 'bao nhiêu nơi giống từng ngập' chưa đủ tin để làm chỉ báo — nên không có con số tổng hợp.",
                    "A list for your own comparison: each place shows the radar water events MEASURED there. The pre-registered "
                    "test found 'how many similar places flooded' not reliable enough as an indicator — so no summary figure is shown.")
                 if ev and not ev["passed"] else
                 tr("Mỗi nơi kèm số đợt nước phủ radar ĐÃ ĐO ở chính nơi đó (2017–2025). 'Giống' = vectơ vệ tinh AlphaEarth cả năm "
                    "2025 gần nhau — cùng kiểu lớp phủ, mùa vụ, địa hình; không biết đê, kênh, san lấp.",
                    "Each place shows the radar water events MEASURED there (2017–2025). 'Similar' = close AlphaEarth satellite "
                    "vectors for the whole of 2025 — same cover, seasons, terrain; dykes, canals and fill are unknown.")),
        "attribution": ATTRIBUTION,
    }
    cache_store.put(key, out, _TTL)
    return out
