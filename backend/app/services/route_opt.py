"""TỐI ƯU LỘ TRÌNH ĐI THỰC ĐỊA (10/12/2026, trang /thuc-dia) — bài toán người giao hàng (TSP) trên các thửa cần kiểm tra.

Nhiều bộ giải chạy THẬT trên cùng một ma trận khoảng cách; trả lộ trình ngắn nhất + bảng so sánh (độ dài, thời gian):
  · branch_and_bound — CHÍNH XÁC khi ít điểm (≤ BNB_MAX): quay lui theo chiều sâu (DFS), cắt nhánh bằng cận dưới
    = quãng đã đi + cây khung nhỏ nhất (Prim) của {điểm cuối, các điểm còn lại, điểm xuất phát} — phần đường còn lại là một
    đường đi Hamilton qua đúng tập đó, nên không thể ngắn hơn cây khung nhỏ nhất của nó;
  · mst_2approx — duyệt trước (DFS) cây khung nhỏ nhất Prim → bảo đảm ≤ 2 × tối ưu (bất đẳng thức tam giác);
  · nn_2opt — láng giềng gần nhất + cải thiện 2-opt;
  · annealing — luyện kim mô phỏng (Simulated Annealing), bước 2-opt ngẫu nhiên, xuất phát từ và kết thúc bằng 2-opt;
  · genetic — thuật toán di truyền (lai OX, đột biến đảo đoạn, chọn giải đấu, giữ 2 cá thể tốt nhất) + 2-opt cuối (memetic);
  · ant_colony — hệ đàn kiến (Ant Colony System, Dorigo & Gambardella 1997) + 2-opt trên vòng tốt nhất.
Ngân sách vòng lặp cố định theo số điểm (không theo giờ) — 60 điểm chạy cả bộ ≈ 3 giây trên máy chủ nhỏ.
Cận dưới công bố cùng kết quả: trọng số cây khung nhỏ nhất của mọi điểm (bỏ một cạnh của vòng đi bất kỳ là được một cây khung)
→ trang ghi "lộ trình tốt nhất dài hơn cận dưới tối đa X %", không tự nhận là tối ưu khi chưa chứng minh.
Chia đội: Kruskal (hợp–tìm) dựng cây khung nhỏ nhất rồi cắt K−1 cạnh dài nhất → K cụm gần nhau (single-linkage).
Điểm tập kết mỗi đội: điểm có tổng quãng đường đến các thửa nhỏ nhất (bài toán Weber) — giải bằng Weiszfeld, kiểm chéo bằng
bầy đàn PSO; trả cả hai và độ lệch giữa chúng.
Khoảng cách là ĐƯỜNG CHIM BAY (haversine), không phải đường bộ — đường thật dài hơn; trang ghi rõ.
Mọi bộ giải ngẫu nhiên nhận `seed` → chạy lại ra đúng kết quả.
"""
from __future__ import annotations

import math
import random
import time

R_KM = 6371.0088
BNB_MAX = 10           # quá số điểm này thì branch & bound bùng nổ — chỉ chạy các bộ giải gần đúng
MAX_POINTS = 60


def haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_KM * math.asin(min(1.0, math.sqrt(h)))


def dist_matrix(pts: list[tuple[float, float]]) -> list[list[float]]:
    n = len(pts)
    D = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            D[i][j] = D[j][i] = haversine(pts[i], pts[j])
    return D


def tour_len(D: list[list[float]], t: list[int]) -> float:
    return sum(D[t[i]][t[(i + 1) % len(t)]] for i in range(len(t))) if len(t) > 1 else 0.0


# ---------------------------------------------------------------- cây khung nhỏ nhất
def prim_mst(D: list[list[float]], nodes: list[int]) -> list[tuple[int, int, float]]:
    """Prim O(n²) trên ma trận đầy — cạnh (u, v, trọng số)."""
    if len(nodes) < 2:
        return []
    root, rest = nodes[0], nodes[1:]
    best = {v: (D[root][v], root) for v in rest}
    edges = []
    while best:
        v = min(best, key=lambda x: best[x][0])
        w, u = best.pop(v)
        edges.append((u, v, w))
        for x in best:
            if D[v][x] < best[x][0]:
                best[x] = (D[v][x], v)
    return edges


def mst_weight(D: list[list[float]], nodes: list[int]) -> float:
    return sum(w for _, _, w in prim_mst(D, nodes))


class _DSU:
    """Hợp–tìm (union–find) có nén đường và hợp theo hạng — cho Kruskal."""
    def __init__(self, n: int):
        self.p, self.r = list(range(n)), [0] * n

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> bool:
        a, b = self.find(a), self.find(b)
        if a == b:
            return False
        if self.r[a] < self.r[b]:
            a, b = b, a
        self.p[b] = a
        self.r[a] += self.r[a] == self.r[b]
        return True


def kruskal(D: list[list[float]]) -> list[tuple[int, int, float]]:
    n = len(D)
    dsu, out = _DSU(n), []
    for w, i, j in sorted((D[i][j], i, j) for i in range(n) for j in range(i + 1, n)):
        if dsu.union(i, j):
            out.append((i, j, w))
    return out


def split_teams(D: list[list[float]], k: int) -> list[list[int]]:
    """K cụm: cây khung Kruskal bỏ K−1 cạnh dài nhất (single-linkage). Cụm xếp theo phần tử nhỏ nhất (ổn định)."""
    n = len(D)
    k = max(1, min(k, n))
    keep = sorted(kruskal(D), key=lambda e: e[2])[: n - k]
    dsu = _DSU(n)
    for i, j, _ in keep:
        dsu.union(i, j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(dsu.find(i), []).append(i)
    return sorted(groups.values(), key=lambda g: g[0])


# ---------------------------------------------------------------- bộ giải TSP (vòng kín, giữ điểm xuất phát ở đầu)
def _rotate(t: list[int], start: int) -> list[int]:
    i = t.index(start)
    return t[i:] + t[:i]


def mst_2approx(D: list[list[float]], start: int = 0) -> list[int]:
    nodes = [start] + [i for i in range(len(D)) if i != start]
    adj: dict[int, list[int]] = {i: [] for i in nodes}
    for u, v, _ in prim_mst(D, nodes):
        adj[u].append(v)
        adj[v].append(u)
    seen, order, stack = set(), [], [start]
    while stack:                               # DFS duyệt trước, con gần trước
        u = stack.pop()
        if u in seen:
            continue
        seen.add(u)
        order.append(u)
        stack.extend(sorted((v for v in adj[u] if v not in seen), key=lambda v: -D[u][v]))
    return order


def nearest_neighbor(D: list[list[float]], start: int = 0) -> list[int]:
    left, t = set(range(len(D))) - {start}, [start]
    while left:
        nxt = min(left, key=lambda j: D[t[-1]][j])
        t.append(nxt)
        left.remove(nxt)
    return t


def two_opt(D: list[list[float]], t: list[int]) -> list[int]:
    t, n, improved = list(t), len(t), True
    while improved and n > 3:
        improved = False
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                a, b, c, d = t[i - 1], t[i], t[j], t[(j + 1) % n]
                if D[a][c] + D[b][d] - D[a][b] - D[c][d] < -1e-12:
                    t[i:j + 1] = reversed(t[i:j + 1])
                    improved = True
    return t


def annealing(D: list[list[float]], start: int = 0, seed: int = 0, iters: int | None = None) -> list[int]:
    n = len(D)
    if n < 4:
        return nearest_neighbor(D, start)
    rng = random.Random(seed)
    cur = two_opt(D, nearest_neighbor(D, start))     # xuất phát từ cực tiểu địa phương 2-opt, luyện để thoát khỏi nó
    cur_len = tour_len(D, cur)
    best, best_len = list(cur), cur_len
    iters = iters or min(50000, 1500 * n)        # ngân sách theo VÒNG (không theo giờ) — cùng seed, cùng kết quả trên mọi máy
    T = max(1e-6, cur_len / n)                  # nhiệt độ đầu ≈ một cạnh trung bình
    alpha = (1e-4 / T) ** (1 / iters) if T > 1e-4 else 0.999
    for _ in range(iters):
        i = rng.randint(1, n - 2)
        j = rng.randint(i + 1, n - 1)
        a, b, c, d = cur[i - 1], cur[i], cur[j], cur[(j + 1) % n]
        delta = D[a][c] + D[b][d] - D[a][b] - D[c][d]
        if delta < 0 or rng.random() < math.exp(-delta / T):
            cur[i:j + 1] = reversed(cur[i:j + 1])
            cur_len += delta
            if cur_len < best_len - 1e-12:
                best, best_len = list(cur), cur_len
        T *= alpha
    return two_opt(D, best)


def genetic(D: list[list[float]], start: int = 0, seed: int = 0, pop: int = 40, gens: int | None = None) -> list[int]:
    n = len(D)
    if n < 4:
        return nearest_neighbor(D, start)
    rng = random.Random(seed)
    genes = [i for i in range(n) if i != start]
    fit = lambda g: tour_len(D, [start] + g)               # noqa: E731
    P = [nearest_neighbor(D, start)[1:]] + [rng.sample(genes, len(genes)) for _ in range(pop - 1)]
    gens = gens or min(120, 30 + 2 * n)

    def ox(p1: list[int], p2: list[int]) -> list[int]:     # lai thứ tự (Order Crossover)
        m = len(p1)
        i, j = sorted(rng.sample(range(m), 2))
        mid = p1[i:j + 1]
        taken = set(mid)
        rest = [g for g in p2 if g not in taken]
        return rest[:i] + mid + rest[i:]

    def pick(scored):                                       # chọn giải đấu k = 3
        return min(rng.sample(scored, 3), key=lambda s: s[0])[1]

    for _ in range(gens):
        scored = sorted(((fit(g), g) for g in P), key=lambda s: s[0])
        nxt = [scored[0][1], scored[1][1]]                  # giữ 2 cá thể tốt nhất
        while len(nxt) < pop:
            child = ox(pick(scored), pick(scored))
            if rng.random() < 0.3:                          # đột biến đảo đoạn
                i, j = sorted(rng.sample(range(len(child)), 2))
                child[i:j + 1] = reversed(child[i:j + 1])
            nxt.append(child)
        P = nxt
    return two_opt(D, [start] + min(P, key=fit))       # tìm kiếm cục bộ cuối (thuật toán memetic)


def ant_colony(D: list[list[float]], start: int = 0, seed: int = 0, ants: int = 10, iters: int | None = None,
               beta: float = 3.0, rho: float = 0.1, q0: float = 0.9) -> list[int]:
    n = len(D)
    if n < 4:
        return nearest_neighbor(D, start)
    rng = random.Random(seed)
    L_nn = tour_len(D, nearest_neighbor(D, start))
    tau0 = 1.0 / (n * max(L_nn, 1e-9))
    tau = [[tau0] * n for _ in range(n)]
    eta_b = [[((1.0 / D[i][j]) if D[i][j] > 0 else 1e9) ** beta for j in range(n)] for i in range(n)]   # tính sẵn η^β
    best, best_len = nearest_neighbor(D, start), L_nn
    iters = iters or min(30, 10 + n // 3)
    for _ in range(iters):
        for _a in range(ants):
            t, left = [start], set(range(n)) - {start}
            while left:
                u = t[-1]
                cand = list(left)
                score = [tau[u][v] * eta_b[u][v] for v in cand]
                if rng.random() < q0:                       # luật tỉ lệ giả ngẫu nhiên: khai thác
                    v = cand[max(range(len(cand)), key=score.__getitem__)]
                else:                                       # khám phá theo bánh xe roulette
                    s, r, acc, v = sum(score), rng.random(), 0.0, cand[-1]
                    for c, sc in zip(cand, score):
                        acc += sc / s
                        if acc >= r:
                            v = c
                            break
                tau[u][v] = tau[v][u] = (1 - rho) * tau[u][v] + rho * tau0     # cập nhật cục bộ
                t.append(v)
                left.remove(v)
            L = tour_len(D, t)
            if L < best_len - 1e-12:
                best, best_len = t, L
        for i in range(n):                                  # cập nhật toàn cục trên vòng tốt nhất
            a, b = best[i], best[(i + 1) % n]
            tau[a][b] = tau[b][a] = (1 - rho) * tau[a][b] + rho / best_len
    return two_opt(D, best)                             # ACS + tìm kiếm cục bộ 2-opt (Dorigo & Gambardella 1997)


def branch_and_bound(D: list[list[float]], start: int = 0, time_limit: float = 2.0) -> tuple[list[int], bool, int]:
    """(vòng tốt nhất, đã chứng minh tối ưu?, số nút đã duyệt). Quay lui DFS + cận dưới cây khung Prim."""
    n = len(D)
    if n < 4:
        return nearest_neighbor(D, start), True, 1
    seed_tour = two_opt(D, nearest_neighbor(D, start))
    best, best_len = seed_tour, tour_len(D, seed_tour)
    t0, explored, timed_out = time.perf_counter(), 0, False

    def dfs(path: list[int], left: set[int], cost: float) -> None:
        nonlocal best, best_len, explored, timed_out
        explored += 1
        if timed_out or time.perf_counter() - t0 > time_limit:
            timed_out = True
            return
        last = path[-1]
        if not left:
            total = cost + D[last][start]
            if total < best_len - 1e-12:
                best, best_len = list(path), total
            return
        if cost + mst_weight(D, [last] + sorted(left) + [start]) >= best_len - 1e-12:
            return                                          # cắt nhánh
        for v in sorted(left, key=lambda v: D[last][v]):
            path.append(v)
            left.remove(v)
            dfs(path, left, cost + D[last][v])
            left.add(v)
            path.pop()

    dfs([start], set(range(n)) - {start}, 0.0)
    return best, not timed_out, explored


def solve_all(pts: list[tuple[float, float]], start: int = 0, seed: int = 0) -> dict:
    """Chạy mọi bộ giải trên cùng ma trận; trả vòng ngắn nhất (bắt đầu ở `start`) + bảng so sánh + cận dưới."""
    n = len(pts)
    if n > MAX_POINTS:
        raise ValueError(f"tối đa {MAX_POINTS} điểm một đội")
    D = dist_matrix(pts)
    if n <= 3:
        t = list(range(n))
        t = _rotate(t, start) if n else t
        L = tour_len(D, t)
        return {"tour": t, "length_km": round(L, 3), "best_solver": "trivial", "optimal": True,
                "lower_bound_km": round(L, 3), "gap_pct": None, "solvers": [{"solver": "trivial", "length_km": round(L, 3), "ms": 0.0, "optimal": True}]}
    runs = []

    def run(name: str, fn) -> None:
        t0 = time.perf_counter()
        out = fn()
        tour, opt = (out[0], out[1]) if isinstance(out, tuple) else (out, False)
        tour = _rotate(tour, start)
        assert sorted(tour) == list(range(n)), name           # mọi bộ giải phải thăm đủ mỗi điểm đúng một lần
        runs.append({"solver": name, "tour": tour, "length_km": tour_len(D, tour),
                     "ms": round(1000 * (time.perf_counter() - t0), 1), "optimal": opt})

    if n <= BNB_MAX:
        run("branch_and_bound", lambda: branch_and_bound(D, start)[:2])
    run("mst_2approx", lambda: mst_2approx(D, start))
    run("nn_2opt", lambda: two_opt(D, nearest_neighbor(D, start)))
    run("annealing", lambda: annealing(D, start, seed))
    run("genetic", lambda: genetic(D, start, seed))
    run("ant_colony", lambda: ant_colony(D, start, seed))
    best = min(runs, key=lambda r: (r["length_km"], r["solver"] != "branch_and_bound"))
    lb = mst_weight(D, list(range(n)))
    proven = any(r["optimal"] and abs(r["length_km"] - best["length_km"]) < 1e-9 for r in runs)
    return {
        "tour": best["tour"], "length_km": round(best["length_km"], 3), "best_solver": best["solver"], "optimal": proven,
        "lower_bound_km": round(lb, 3),
        "gap_pct": None if proven or lb <= 0 else round(100 * (best["length_km"] - lb) / lb, 1),
        "solvers": [{"solver": r["solver"], "length_km": round(r["length_km"], 3), "ms": r["ms"], "optimal": r["optimal"]}
                    for r in runs],
    }


# ---------------------------------------------------------------- điểm tập kết (bài toán Weber)
def _local(pts: list[tuple[float, float]]) -> tuple[list[tuple[float, float]], float, float]:
    la0 = sum(p[0] for p in pts) / len(pts)
    lo0 = sum(p[1] for p in pts) / len(pts)
    k = math.cos(math.radians(la0))
    return [((p[1] - lo0) * k * 111.32, (p[0] - la0) * 110.57) for p in pts], la0, lo0


def _unlocal(x: float, y: float, la0: float, lo0: float) -> tuple[float, float]:
    return la0 + y / 110.57, lo0 + x / (111.32 * math.cos(math.radians(la0)))


def _weber_cost(xy: list[tuple[float, float]], x: float, y: float) -> float:
    return sum(math.hypot(x - a, y - b) for a, b in xy)


def weiszfeld(pts: list[tuple[float, float]], iters: int = 300) -> tuple[float, float]:
    xy, la0, lo0 = _local(pts)
    x = sum(a for a, _ in xy) / len(xy)
    y = sum(b for _, b in xy) / len(xy)
    for _ in range(iters):
        num_x = num_y = den = 0.0
        for a, b in xy:
            d = math.hypot(x - a, y - b)
            if d < 1e-9:                                    # trùng một điểm: điểm đó là nghiệm khi đủ điều kiện — dừng tại đây
                return _unlocal(a, b, la0, lo0)
            num_x += a / d
            num_y += b / d
            den += 1 / d
        nx, ny = num_x / den, num_y / den
        if math.hypot(nx - x, ny - y) < 1e-7:
            x, y = nx, ny
            break
        x, y = nx, ny
    return _unlocal(x, y, la0, lo0)


def pso(pts: list[tuple[float, float]], seed: int = 0, particles: int = 30, iters: int = 120) -> tuple[float, float]:
    """Bầy đàn (Particle Swarm Optimization): quán tính 0,72, hệ số nhận thức = xã hội = 1,49 (Clerc & Kennedy 2002)."""
    xy, la0, lo0 = _local(pts)
    rng = random.Random(seed)
    xs, ys = [a for a, _ in xy], [b for _, b in xy]
    lo_x, hi_x, lo_y, hi_y = min(xs), max(xs), min(ys), max(ys)
    if hi_x - lo_x < 1e-9 and hi_y - lo_y < 1e-9:
        return pts[0]
    P = [[rng.uniform(lo_x, hi_x), rng.uniform(lo_y, hi_y)] for _ in range(particles)]
    V = [[0.0, 0.0] for _ in range(particles)]
    pb = [list(p) for p in P]
    pbc = [_weber_cost(xy, *p) for p in P]
    g = min(range(particles), key=pbc.__getitem__)
    gb, gbc = list(pb[g]), pbc[g]
    for _ in range(iters):
        for i in range(particles):
            for d in range(2):
                V[i][d] = (0.72 * V[i][d] + 1.49 * rng.random() * (pb[i][d] - P[i][d])
                           + 1.49 * rng.random() * (gb[d] - P[i][d]))
                P[i][d] += V[i][d]
            c = _weber_cost(xy, *P[i])
            if c < pbc[i]:
                pb[i], pbc[i] = list(P[i]), c
                if c < gbc:
                    gb, gbc = list(P[i]), c
    return _unlocal(gb[0], gb[1], la0, lo0)


def depot(pts: list[tuple[float, float]], seed: int = 0) -> dict:
    """Điểm tập kết: Weiszfeld + PSO; lấy nghiệm có tổng quãng đường (haversine) nhỏ hơn; báo độ lệch hai nghiệm."""
    if len(pts) == 1:
        return {"lat": pts[0][0], "lon": pts[0][1], "method": "single", "sum_km": 0.0, "agree_m": 0.0}
    if len(pts) == 2:
        # 16/12/2026 (kiểm production v1.28): với 2 thửa, MỌI điểm trên đoạn nối có cùng tổng quãng — bài toán Weber không có nghiệm
        # duy nhất, Weiszfeld và PSO dừng ở hai chỗ khác nhau trên đoạn và trang in "lệch nhau 63.034,9 m" như một lỗi. Lấy điểm giữa.
        # điểm giữa trên CUNG TRÒN LỚN (cùng hình học với haversine) — trung bình vĩ/kinh độ lệch khỏi đoạn khi hai thửa xa (rà mã PR #108)
        a, b = pts
        p1, l1, p2, l2 = map(math.radians, (a[0], a[1], b[0], b[1]))
        bx, by = math.cos(p2) * math.cos(l2 - l1), math.cos(p2) * math.sin(l2 - l1)
        pm = math.atan2(math.sin(p1) + math.sin(p2), math.hypot(math.cos(p1) + bx, by))
        lm = l1 + math.atan2(by, math.cos(p1) + bx)
        mid = (math.degrees(pm), math.degrees(lm))
        return {"lat": round(mid[0], 6), "lon": round(mid[1], 6), "method": "pair",
                "sum_km": round(haversine(mid, a) + haversine(mid, b), 3), "agree_m": 0.0}
    w, p = weiszfeld(pts), pso(pts, seed)
    cost = lambda c: sum(haversine(c, q) for q in pts)       # noqa: E731
    cw, cp = cost(w), cost(p)
    best, method = (w, "weiszfeld") if cw <= cp else (p, "pso")
    return {"lat": round(best[0], 6), "lon": round(best[1], 6), "method": method, "sum_km": round(min(cw, cp), 3),
            "weiszfeld_km": round(cw, 3), "pso_km": round(cp, 3), "agree_m": round(1000 * haversine(w, p), 1)}


# ---------------------------------------------------------------- chia đều tải (v1.26.0, đợt G3)
def balance_teams(pts: list[tuple[float, float]], k: int, seed: int = 0, base: tuple[float, float] | None = None,
                  max_km: float | None = None, iters: int = 3, balanced: bool = True) -> dict:
    """Chia thửa cho K đội ĐỀU TẢI: mỗi đội tối đa ⌈n/K⌉ thửa, tổng quãng thửa→điểm tập kết nhỏ nhất (luồng chi phí nhỏ nhất,
    services/flow.py); `max_km` = đội chỉ nhận thửa trong bán kính đó (Dinic báo thửa ngoài tầm mọi đội). Điểm tập kết khởi
    đầu từ cách cắt cây khung (Kruskal), rồi lặp: giao thửa ↔ tính lại điểm tập kết (Weiszfeld/PSO) tới khi cách giao không đổi
    (kiểu K-trung vị có sức chứa). Có `base` thì mọi đội xuất phát từ đó, không lặp. Trả kèm số liệu của cách Kruskal để so.
    `balanced=False` (người dùng chọn "theo cụm gần" kèm bán kính): giữ điểm tập kết của cách Kruskal, không giới hạn số thửa mỗi
    đội, không lặp — mỗi thửa về đội gần nhất trong bán kính (rà mã PR #105: trước đây tự đổi sang chia đều)."""
    from app.services import flow
    n = len(pts)
    D = dist_matrix(pts)
    near = split_teams(D, k)
    k = len(near)
    dep = [{"lat": base[0], "lon": base[1], "method": "base"} if base else depot([pts[i] for i in g], seed) for g in near]
    sum_near = sum(haversine(pts[i], (dep[j]["lat"], dep[j]["lon"])) for j, g in enumerate(near) for i in g)
    cap = -(-n // k) if balanced else n
    max_m = int(round(max_km * 1000)) if max_km else None
    groups: list[list[int]] = near
    res: dict = {}
    for it in range(1, iters + 1):
        cost = [[int(round(1000 * haversine(p, (d["lat"], d["lon"])))) for d in dep] for p in pts]
        res = flow.assign(cost, [cap] * k, max_m)
        new = [[i for i in range(n) if res["team"][i] == j] for j in range(k)]
        # dừng TRƯỚC khi tính lại điểm tập kết ở lượt cuối: điểm tập kết trả về phải đúng là cái đã dùng để giao thửa và kiểm bán
        # kính (rà mã PR #105)
        if base or not balanced or new == groups or it == iters:
            groups = new
            break
        groups = new
        dep = [depot([pts[i] for i in g], seed) if g else dep[j] for j, g in enumerate(groups)]
    sum_bal = sum(haversine(pts[i], (dep[j]["lat"], dep[j]["lon"])) for j, g in enumerate(groups) for i in g)
    return {"groups": groups, "depots": dep, "cap": cap, "iterations": it,
            "out_of_reach": res.get("out_of_reach", []), "over_capacity": res.get("over_capacity", []),
            "sizes": [len(g) for g in groups], "sum_km": round(sum_bal, 2),
            "sizes_nearest": [len(g) for g in near], "sum_km_nearest": round(sum_near, 2)}
