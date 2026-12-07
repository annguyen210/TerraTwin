"""RỦI RO TẬP TRUNG THEO VỊ TRÍ (7/12/2026) — cho ngân hàng, bảo hiểm thẩm định cả DANH MỤC.

Đếm mức rủi ro từng thửa chưa đủ: nếu 6/20 thửa thế chấp nằm sát nhau trong một vùng trũng, MỘT trận lũ đánh vào cả cụm
cùng lúc — đó là rủi ro tập trung (concentration risk). Ở đây gom thửa theo vị trí bằng DBSCAN (Ester, Kriegel, Sander, Xu
— KDD 1996): điểm LÕI là thửa có ≥ MIN_PTS thửa (kể cả chính nó) trong bán kính EPS_KM; các điểm lõi kề nhau nối thành một
cụm bằng Union-Find (hợp theo kích thước + nén đường đi); thửa không phải lõi nhưng nằm trong bán kính của một lõi thì
theo cụm của lõi GẦN NHẤT; còn lại là thửa lẻ. Khoảng cách là đường tròn lớn (haversine) trên cầu bán kính trung bình
WGS84 — danh mục tối đa 50 thửa nên so mọi cặp (O(n²)) là đủ, không cần cây không gian.

NÓI THẲNG giới hạn: gần nhau KHÔNG có nghĩa chắc chắn cùng gặp thiên tai (khác độ cao, khác lưu vực). Đây là chỉ báo để
xem lại hạn mức theo vùng, không phải kết luận. Bán kính 3 km chọn theo cỡ một xã đồng bằng; ghi rõ trong kết quả.
"""
from __future__ import annotations

import math

from app.services.reqlang import tr

R_EARTH_KM = 6371.0088                 # bán kính trung bình WGS84
EPS_KM = 3.0
MIN_PTS = 3
FLAG_SHARE_PCT = 30.0                  # một cụm chiếm ≥ 30% danh mục


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH_KM * math.asin(min(1.0, math.sqrt(h)))


class UnionFind:
    """Union-Find (disjoint set) — hợp theo kích thước + nén đường đi."""

    def __init__(self, n: int):
        self.parent = list(range(n))
        self.size = [1] * n

    def find(self, x: int) -> int:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]


def dbscan(points: list[tuple[float, float]], eps_km: float = EPS_KM, min_pts: int = MIN_PTS) -> list[int]:
    """Nhãn cụm cho từng điểm (0, 1, …), -1 = thửa lẻ. Cùng kết quả với DBSCAN gốc cho điểm lõi; điểm biên theo lõi gần nhất."""
    n = len(points)
    dist = [[haversine_km(points[i], points[j]) for j in range(n)] for i in range(n)]
    nb = [[j for j in range(n) if dist[i][j] <= eps_km] for i in range(n)]
    core = [len(nb[i]) >= min_pts for i in range(n)]
    uf = UnionFind(n)
    for i in range(n):
        if core[i]:
            for j in nb[i]:
                if core[j]:
                    uf.union(i, j)
    ids: dict[int, int] = {}
    labels = [-1] * n
    for i in range(n):
        if core[i]:
            labels[i] = ids.setdefault(uf.find(i), len(ids))
    for i in range(n):
        if not core[i]:
            cores = [j for j in nb[i] if core[j]]
            if cores:
                labels[i] = labels[min(cores, key=lambda j: dist[i][j])]
    return labels


def analyze(rows: list[dict]) -> dict:
    pts = [r for r in rows if not r.get("error") and r.get("lat") is not None and r.get("lon") is not None]
    method = tr(f"DBSCAN (Ester và cộng sự, 1996) trên khoảng cách haversine: cụm = ≥ {MIN_PTS} thửa trong bán kính {EPS_KM:g} km, "
                "điểm lõi nối bằng Union-Find.",
                f"DBSCAN (Ester et al., 1996) on haversine distance: a cluster = ≥ {MIN_PTS} plots within {EPS_KM:g} km, "
                "core points joined with Union-Find.")
    note = tr("Gần nhau không có nghĩa chắc chắn cùng gặp thiên tai (khác độ cao, khác lưu vực) — đây là chỉ báo để xem lại hạn "
              "mức theo vùng, không phải kết luận.",
              "Being close does not mean being hit together (different elevation, different catchment) — a signal to review "
              "exposure limits by area, not a conclusion.")
    if len(pts) < MIN_PTS:
        return {"available": False, "eps_km": EPS_KM, "min_pts": MIN_PTS, "clusters": [], "method": method, "note": note,
                "headline": tr(f"Cần ít nhất {MIN_PTS} thửa để xét rủi ro tập trung.", f"At least {MIN_PTS} plots are needed.")}
    labels = dbscan([(r["lat"], r["lon"]) for r in pts])
    total = len(pts)
    clusters = []
    for c in sorted(set(labels) - {-1}):
        mem = [r for r, lb in zip(pts, labels) if lb == c]
        clat = sum(r["lat"] for r in mem) / len(mem)
        clon = sum(r["lon"] for r in mem) / len(mem)
        at_risk = sum(1 for r in mem if r.get("risk_level") in ("danger", "warning"))
        flood = sum(1 for r in mem if (r.get("history_10y") or {}).get("flood"))
        share = round(100 * len(mem) / total, 1)
        clusters.append({
            "n": len(mem), "share_pct": share, "refs": [r.get("ref") for r in mem],
            "center": {"lat": round(clat, 5), "lon": round(clon, 5)},
            "radius_km": round(max(haversine_km((clat, clon), (r["lat"], r["lon"])) for r in mem), 2),
            "at_risk": at_risk, "flood_history": flood,
            "area_ha": round(sum(float(r.get("area_ha") or 0) for r in mem), 2) or None,
            "flagged": share >= FLAG_SHARE_PCT or at_risk >= 2 or flood * 2 >= len(mem),
        })
    clusters.sort(key=lambda c: (-c["flagged"], -c["n"]))
    lone = labels.count(-1)
    worst = next((c for c in clusters if c["flagged"]), None)
    if worst:
        vn = lambda x: f"{x:g}".replace(".", ",")                       # số thập phân kiểu Việt: 0,53
        headline = tr(f"Rủi ro tập trung: {worst['n']} thửa ({vn(worst['share_pct'])}% danh mục) nằm trong bán kính khoảng "
                      f"{vn(max(worst['radius_km'], 0.1))} km; {worst['at_risk']} thửa đang có mối đe doạ, {worst['flood_history']} thửa "
                      "từng có đợt mưa vượt ngưỡng lũ trong 10 năm — một trận thiên tai có thể đánh vào cả cụm.",
                      f"Concentration risk: {worst['n']} plots ({worst['share_pct']:g}% of the portfolio) lie within about "
                      f"{max(worst['radius_km'], 0.1):g} km; {worst['at_risk']} face a current threat, {worst['flood_history']} had "
                      "flood-threshold rain in 10 years — one event could hit the whole cluster.")
    elif clusters:
        headline = tr(f"{len(clusters)} cụm thửa gần nhau, chưa cụm nào đủ điều kiện cảnh báo tập trung; {lone} thửa đứng lẻ.",
                      f"{len(clusters)} cluster(s) of nearby plots, none meeting the concentration flag; {lone} isolated plot(s).")
    else:
        headline = tr(f"Không có cụm ≥ {MIN_PTS} thửa trong bán kính {EPS_KM:g} km — danh mục trải rộng về vị trí.",
                      f"No cluster of ≥ {MIN_PTS} plots within {EPS_KM:g} km — the portfolio is geographically spread.")
    return {"available": True, "eps_km": EPS_KM, "min_pts": MIN_PTS, "n_plots": total, "n_isolated": lone,
            "clusters": clusters, "flagged": worst is not None, "headline": headline, "method": method, "note": note}
