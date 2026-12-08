"""CHỖ CAO GẦN NHẤT — khi nước lên, đi hướng nào để tới chỗ cao hơn mà ít phải lội qua vùng trũng (nâng cấp 25/11/2026).

Lưới độ cao 25 × 25 ô, cách nhau 125 m quanh thửa (±1,5 km). Độ cao đọc từ ô AWS Terrain Tiles (cùng nguồn bản đồ 3D,
1–4 ô PNG mỗi thửa); hỏng thì lùi về API độ cao Open-Meteo. Thuật
toán Dijkstra trên đồ thị 8 hướng: chi phí một bước = quãng đường × (1 + 3 nếu ô đến THẤP HƠN thửa) — vùng trũng hơn thửa
ngập trước, nên đường đi tránh nó khi có thể. Đích = ô gần nhất (theo chi phí) cao hơn thửa ≥ `rise` mét.

GIỚI HẠN — NÓI RA: không có đường sá, cầu, kênh, nhà cửa; DEM sai số vài mét ở đồng bằng; không phải chỉ dẫn sơ tán chính
thức. Dùng để biết TRƯỚC hướng có đất cao gần nhà — khi có lệnh sơ tán, làm theo chính quyền địa phương.

ĐỘ CHẮC CHẮN — MONTE CARLO (8/12/2026). "Sai số vài mét" trước chỉ được NÓI; nay được ĐO cho từng kết quả: mô phỏng
MC_SIMS lần, mỗi lần cộng vào MỌI ô (kể cả ô nhà) một sai số ngẫu nhiên N(0, MC_SIGMA_M), độc lập giữa các ô, rồi đếm tỉ lệ
lần (1) chỗ cao đã chọn VẪN cao hơn nhà ≥ rise, (2) đường đi đã chọn VẪN không qua ô nào thấp hơn nhà, (3) VẪN có ít nhất một
ô trong bán kính cao hơn nhà ≥ rise. σ = 2 m là GIẢ ĐỊNH cho sai số tương đối giữa các ô của Terrain Tiles (~30 m, ghép
SRTM và nguồn khác) — ghi rõ trong câu trả lời; sai số độc lập giữa các ô là giả định BI QUAN cho tiêu chí (2) ở vùng phẳng
(ở đó mô hình độ cao vốn không đủ chính xác để khẳng định "không qua chỗ trũng" — và câu trả lời nói đúng như vậy).
Tính véc-tơ bằng numpy (không chạy lại tìm đường) — vài mili-giây, hạt giống cố định nên kết quả lặp lại được.
"""
from __future__ import annotations

import heapq
import math

from app.services import cache_store
from app.services.reqlang import tr

N = 25                  # ô mỗi cạnh
STEP_M = 125.0
LOW_PENALTY = 3.0
MC_SIMS = 1000
MC_SIGMA_M = 2.0
MC_SEED = 20261208
_TTL = 90 * 86400       # địa hình không đổi
_DIRS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
_HUONG = ["Bắc", "Đông Bắc", "Đông", "Đông Nam", "Nam", "Tây Nam", "Tây", "Tây Bắc"]
_DIR_EN = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]


def grid(lat: float, lon: float) -> list[tuple[float, float]]:
    """Toạ độ tâm các ô, hàng 0 ở phía BẮC; ô giữa (N//2, N//2) là thửa."""
    dlat = STEP_M / 111_320.0
    dlon = STEP_M / (111_320.0 * max(0.1, math.cos(math.radians(lat))))
    h = N // 2
    return [(lat + (h - r) * dlat, lon + (c - h) * dlon) for r in range(N) for c in range(N)]


def route(elev: list[float | None], rise: float, astar: bool = True) -> dict | None:
    """Tìm đường (thuần, không mạng). → {path: [(r,c)…], dist_m, cost_m, target_elev, low_steps, expanded} hoặc None.

    A* (26/11/2026) với heuristic = khoảng cách đường chim bay tới ô đích GẦN NHẤT — chấp nhận được vì mỗi bước tốn ít nhất
    bằng quãng đường (hệ số phạt vùng trũng ≥ 1) → cho ĐÚNG đường tối ưu như Dijkstra (astar=False) nhưng duyệt ít ô hơn."""
    h = N // 2
    e0 = elev[h * N + h]
    if e0 is None:
        return None
    goal = e0 + rise
    goals = [(i // N, i % N) for i, v in enumerate(elev) if v is not None and v >= goal and i != h * N + h]
    if not goals:
        return None

    def hval(r: int, c: int) -> float:
        return STEP_M * min(math.hypot(r - gr, c - gc) for gr, gc in goals) if astar else 0.0

    best = {(h, h): 0.0}
    prev: dict[tuple[int, int], tuple[int, int]] = {}
    pq = [(hval(h, h), 0.0, h, h)]
    expanded = 0
    while pq:
        _, cost, r, c = heapq.heappop(pq)
        if cost > best.get((r, c), math.inf):
            continue
        expanded += 1
        e = elev[r * N + c]
        if (r, c) != (h, h) and e is not None and e >= goal:
            path = [(r, c)]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            path.reverse()
            dist = sum(STEP_M * math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(path, path[1:]))
            low = sum(1 for (pr, pc) in path[1:] if (elev[pr * N + pc] or e0) < e0)
            return {"path": path, "dist_m": round(dist), "cost_m": round(cost), "target_elev": e, "plot_elev": e0,
                    "low_steps": low, "expanded": expanded}
        for dr, dc in _DIRS:
            rr, cc = r + dr, c + dc
            if not (0 <= rr < N and 0 <= cc < N):
                continue
            en = elev[rr * N + cc]
            if en is None:
                continue
            step = STEP_M * math.hypot(dr, dc) * (1 + (LOW_PENALTY if en < e0 else 0.0))
            nc = cost + step
            if nc < best.get((rr, cc), math.inf):
                best[(rr, cc)] = nc
                prev[(rr, cc)] = (r, c)
                heapq.heappush(pq, (nc + hval(rr, cc), nc, rr, cc))
    return None


def confidence(elev: list[float | None], path: list[tuple[int, int]], rise: float,
               sims: int = MC_SIMS, sigma: float = MC_SIGMA_M, seed: int = MC_SEED) -> dict:
    """Monte Carlo độ chắc chắn của MỘT kết quả tìm đường (xem đầu tệp). Thuần, không mạng."""
    import numpy as np
    h = (N // 2) * N + N // 2
    arr = np.array([np.nan if v is None else float(v) for v in elev])
    noisy = arr[None, :] + np.random.default_rng(seed).normal(0.0, sigma, size=(sims, arr.size))
    base = noisy[:, h]
    t = path[-1][0] * N + path[-1][1]
    idx = [a * N + b for a, b in path[1:]]
    p_target = float(np.mean(noisy[:, t] - base >= rise))
    p_dry = float(np.mean(np.all(noisy[:, idx] >= base[:, None], axis=1))) if idx else 1.0
    others = np.delete(noisy, h, axis=1)
    with np.errstate(invalid="ignore"):
        p_any = float(np.mean(np.nanmax(others, axis=1) - base >= rise))
    return {"sims": sims, "sigma_m": sigma, "p_target": round(p_target, 3), "p_dry_path": round(p_dry, 3),
            "p_any": round(p_any, 3)}


TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
TILE_Z = 13               # ~19 m/điểm ảnh ở xích đạo — mịn hơn lưới 125 m


def terrarium_elev(points: list[tuple[float, float]], z: int = TILE_Z) -> list[float | None]:
    """Độ cao từ ô AWS Terrain Tiles (terrarium PNG: h = R·256 + G + B/256 − 32768) — CÙNG nguồn với bản đồ 3D, miễn phí,
    không giới hạn lượt (25/11/2026: API độ cao Open-Meteo chặn IP máy chủ theo hạn mức → nút "chỗ cao" báo lỗi)."""
    import io
    import urllib.request
    from PIL import Image
    n = 2 ** z
    tiles: dict[tuple[int, int], object] = {}
    out: list[float | None] = []
    for lat, lon in points:
        fx = (lon + 180.0) / 360.0 * n * 256
        lr = math.radians(lat)
        fy = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * n * 256
        tx, ty = int(fx // 256), int(fy // 256)
        if (tx, ty) not in tiles:
            try:
                req = urllib.request.Request(TERRARIUM.format(z=z, x=tx, y=ty), headers={"User-Agent": "TerraTwin/1.0"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    tiles[(tx, ty)] = Image.open(io.BytesIO(r.read())).convert("RGB")
            except Exception:  # noqa: BLE001
                tiles[(tx, ty)] = None
        im = tiles[(tx, ty)]
        if im is None:
            out.append(None)
            continue
        R, G, B = im.getpixel((min(255, int(fx) - tx * 256), min(255, int(fy) - ty * 256)))
        out.append(round(R * 256 + G + B / 256 - 32768, 1))
    return out


def _bearing_idx(r: int, c: int) -> int:
    h = N // 2
    ang = (math.degrees(math.atan2(c - h, h - r)) + 360) % 360      # 0 = Bắc, theo chiều kim đồng hồ
    return int((ang + 22.5) // 45) % 8


def find(lat: float, lon: float, rise: float = 3.0) -> dict:
    rise = max(1.0, min(15.0, float(rise)))
    key = cache_store.make_key("high-ground", 3, round(lat, 4), round(lon, 4), rise)     # 3: thêm độ chắc chắn Monte Carlo
    hit = cache_store.get(key)
    if hit is not None:
        return _texts(hit)
    pts = grid(lat, lon)
    elev = terrarium_elev(pts)
    if sum(v is not None for v in elev) < 0.8 * len(elev):      # ô địa hình hỏng → Open-Meteo dự phòng
        from app.services import realdata
        elev = realdata.elevation_multi(pts)
    if sum(v is not None for v in elev) < 0.8 * len(elev):
        return {"available": False, "message": tr("Chưa lấy được độ cao quanh thửa (dịch vụ độ cao không phản hồi) — thử lại sau.",
                                                  "Could not read elevations around the plot (elevation service did not respond) — try later.")}
    r = route(elev, rise)
    if r is None:
        out = {"available": True, "found": False, "rise_m": rise, "radius_m": round(STEP_M * (N // 2)),
               "plot_elev": elev[(N // 2) * N + N // 2]}
    else:
        tr_, tc = r["path"][-1]
        out = {"available": True, "found": True, "rise_m": rise, "radius_m": round(STEP_M * (N // 2)),
               "plot_elev": r["plot_elev"], "target_elev": r["target_elev"], "dist_m": r["dist_m"], "low_steps": r["low_steps"],
               "target": {"lat": round(pts[tr_ * N + tc][0], 5), "lon": round(pts[tr_ * N + tc][1], 5)},
               "path": [[round(pts[a * N + b][1], 5), round(pts[a * N + b][0], 5)] for a, b in r["path"]],
               "dir_idx": _bearing_idx(tr_, tc), "mc": confidence(elev, r["path"], rise)}
    cache_store.put(key, out, ttl_seconds=_TTL)
    return _texts(out)


def _texts(o: dict) -> dict:
    if not o.get("available"):
        return o
    caveat = tr("Tính từ mô hình độ cao ~30 m (sai số vài mét ở đồng bằng), KHÔNG biết đường sá, cầu, kênh — chỉ để biết trước "
                "hướng có đất cao; khi có lệnh sơ tán hãy làm theo chính quyền địa phương.",
                "From a ~30 m elevation model (a few metres of error on plains), WITHOUT roads, bridges or canals — only to know "
                "in advance where higher ground lies; when evacuation is ordered, follow local authorities.")
    if not o.get("found"):
        return {**o, "text": tr(f"Trong bán kính {o['radius_m']} m không có chỗ nào cao hơn thửa ≥ {o['rise_m']:g} m theo mô hình độ cao.",
                                f"No place within {o['radius_m']} m is ≥ {o['rise_m']:g} m higher than the plot per the elevation model."),
                "caveat": caveat}
    mc = o.get("mc")
    if mc:
        pct = lambda x: f"{round(100 * x)}%"
        sims_vi = f"{mc['sims']:,}".replace(",", ".")
        dry_vi = (f"; đường đi không qua chỗ thấp hơn thửa trong {pct(mc['p_dry_path'])} số lần" if not o["low_steps"] else "")
        dry_en = (f"; the route avoids ground lower than the plot in {pct(mc['p_dry_path'])} of runs" if not o["low_steps"] else "")
        caveat += tr(f" Độ chắc chắn ({sims_vi} lần mô phỏng sai số độ cao ±{mc['sigma_m']:g} m mỗi ô): chỗ cao này vẫn cao hơn "
                     f"thửa ≥ {o['rise_m']:g} m trong {pct(mc['p_target'])} số lần{dry_vi}.",
                     f" Confidence ({mc['sims']:,} simulations of ±{mc['sigma_m']:g} m elevation error per cell): this spot stays "
                     f"≥ {o['rise_m']:g} m above the plot in {pct(mc['p_target'])} of runs{dry_en}.")
        if mc["p_target"] < 0.8:
            caveat += tr(" Mức chắc chắn THẤP: ở vùng phẳng mô hình độ cao không đủ chính xác để chỉ chỗ cao — hỏi trưởng thôn, "
                         "người địa phương nơi tránh trú an toàn.",
                         " LOW confidence: on flat ground the elevation model is not precise enough to point to higher ground — ask "
                         "the village head or locals for a safe shelter.")
    i = o["dir_idx"]
    low = (tr(f", đi qua {o['low_steps']} đoạn thấp hơn thửa", f", crossing {o['low_steps']} segment(s) lower than the plot")
           if o["low_steps"] else tr(", không phải đi qua chỗ thấp hơn thửa", ", without crossing ground lower than the plot"))
    return {**o, "caveat": caveat,
            # Kiểm trên production 29/11/2026: in độ cao tuyệt đối (~4 m, ô AWS) cạnh module lũ (1,9 m, Copernicus) làm người
            # dùng thấy hai số khác nhau. Chỉ nói CHÊNH LỆCH — tính trên cùng một nguồn nên đúng; số tuyệt đối vẫn có trong dữ liệu.
            "text": tr(f"Chỗ cao gần nhất (cao hơn thửa ≥ {o['rise_m']:g} m): khoảng {o['dist_m']} m về hướng {_HUONG[i]} — cao "
                       f"hơn thửa khoảng {round(o['target_elev'] - o['plot_elev']):g} m{low}.",
                       f"Nearest higher ground (≥ {o['rise_m']:g} m above the plot): about {o['dist_m']} m to the {_DIR_EN[i]} — "
                       f"about {round(o['target_elev'] - o['plot_elev']):g} m higher than the plot{low}.")}
