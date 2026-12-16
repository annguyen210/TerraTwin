"""LUỒNG TRÊN ĐỒ THỊ cho chia thửa thực địa (v1.26.0, 15/12/2026 — đợt G3 của file full upgrade).

  · Dinic — luồng cực đại: đồ thị phân tầng bằng BFS + luồng chặn bằng DFS có con trỏ cạnh. Trả lời "nhiều nhất bao nhiêu thửa
    được giao nếu mỗi đội chỉ nhận thửa trong bán kính R km và tối đa C thửa" — thửa còn lại nằm ngoài tầm MỌI đội.
  · Luồng chi phí nhỏ nhất (successive shortest path) — đường tăng luồng rẻ nhất tìm bằng Bellman-Ford (đồ thị dư có cạnh chi phí
    âm nên không dùng Dijkstra trơn): giao thửa cho đội sao cho TỔNG quãng từ điểm tập kết tới thửa nhỏ nhất mà không đội nào
    vượt sức chứa — chia đều tải, khác cách cắt cây khung (Kruskal) có thể dồn 10 thửa cho một đội và 1 thửa cho đội kia.
Số nguyên (mét) cho chi phí để kết quả tất định. Thuần Python; đồ thị nhỏ (≤ 60 thửa × 5 đội).
"""
from __future__ import annotations

from collections import deque


class Graph:
    def __init__(self, n: int):
        self.n = n
        self.adj: list[list[int]] = [[] for _ in range(n)]
        self.to: list[int] = []
        self.cap: list[int] = []
        self.cost: list[int] = []

    def add(self, u: int, v: int, cap: int, cost: int = 0) -> int:
        """Cạnh u→v (chỉ số chẵn) + cạnh ngược (lẻ, sức chứa 0, chi phí âm). Trả chỉ số cạnh xuôi."""
        e = len(self.to)
        for a, b, c, w in ((u, v, cap, cost), (v, u, 0, -cost)):
            self.adj[a].append(len(self.to))
            self.to.append(b); self.cap.append(c); self.cost.append(w)
        return e

    def flow_on(self, e: int) -> int:
        return self.cap[e ^ 1]                      # luồng đã đi qua cạnh xuôi = sức chứa còn lại của cạnh ngược


def dinic(g: Graph, s: int, t: int) -> int:
    total = 0
    while True:
        level = [-1] * g.n
        level[s] = 0
        q = deque([s])
        while q:
            u = q.popleft()
            for e in g.adj[u]:
                if g.cap[e] > 0 and level[g.to[e]] < 0:
                    level[g.to[e]] = level[u] + 1
                    q.append(g.to[e])
        if level[t] < 0:
            return total
        it = [0] * g.n

        def dfs(u: int, f: int) -> int:
            if u == t:
                return f
            while it[u] < len(g.adj[u]):
                e = g.adj[u][it[u]]
                v = g.to[e]
                if g.cap[e] > 0 and level[v] == level[u] + 1:
                    d = dfs(v, min(f, g.cap[e]))
                    if d:
                        g.cap[e] -= d; g.cap[e ^ 1] += d
                        return d
                it[u] += 1
            return 0

        while True:
            f = dfs(s, 1 << 60)
            if not f:
                break
            total += f


def min_cost_flow(g: Graph, s: int, t: int, want: int | None = None) -> tuple[int, int]:
    """Tăng luồng theo đường rẻ nhất (Bellman-Ford trên đồ thị dư) tới khi hết đường hoặc đủ `want`. Trả (luồng, chi phí)."""
    flow = cost = 0
    INF = 1 << 62
    while want is None or flow < want:
        dist = [INF] * g.n
        prev = [-1] * g.n
        dist[s] = 0
        for _ in range(g.n - 1):                    # Bellman-Ford: tối đa n−1 vòng nới lỏng, dừng sớm khi không đổi
            changed = False
            for u in range(g.n):
                if dist[u] == INF:
                    continue
                for e in g.adj[u]:
                    if g.cap[e] > 0 and dist[u] + g.cost[e] < dist[g.to[e]]:
                        dist[g.to[e]] = dist[u] + g.cost[e]
                        prev[g.to[e]] = e
                        changed = True
            if not changed:
                break
        if dist[t] == INF:
            break
        push, v = (want - flow) if want is not None else INF, t
        while v != s:
            e = prev[v]
            push = min(push, g.cap[e]); v = g.to[e ^ 1]
        v = t
        while v != s:
            e = prev[v]
            g.cap[e] -= push; g.cap[e ^ 1] += push; v = g.to[e ^ 1]
        flow += push
        cost += push * dist[t]
    return flow, cost


def assign(cost_m: list[list[int]], capacity: list[int], max_m: int | None = None) -> dict:
    """Giao n thửa cho k đội. cost_m[i][j] = mét từ thửa i tới điểm tập kết đội j; mỗi đội nhận tối đa capacity[j] thửa;
    chỉ được giao khi cost ≤ max_m (nếu có). Dinic cho số thửa giao được nhiều nhất; luồng chi phí nhỏ nhất cho cách giao rẻ nhất
    với ĐÚNG số đó. Trả {team: [đội của từng thửa hoặc None], assigned, cost_m, out_of_reach, over_capacity}."""
    n, k = len(cost_m), len(capacity)
    S, T = n + k, n + k + 1

    def build() -> tuple[Graph, list[list[tuple[int, int]]]]:
        g = Graph(n + k + 2)
        edges: list[list[tuple[int, int]]] = [[] for _ in range(n)]
        for i in range(n):
            g.add(S, i, 1)
            for j in range(k):
                if max_m is None or cost_m[i][j] <= max_m:
                    edges[i].append((j, g.add(i, n + j, 1, cost_m[i][j])))
        for j in range(k):
            g.add(n + j, T, capacity[j])
        return g, edges

    g, _ = build()
    most = dinic(g, S, T)
    g, edges = build()
    flow, cost = min_cost_flow(g, S, T, want=most)
    assert flow == most
    team: list[int | None] = [None] * n
    for i in range(n):
        for j, e in edges[i]:
            if g.flow_on(e):
                team[i] = j
    return {"team": team, "assigned": flow, "cost_m": cost,
            "out_of_reach": [i for i in range(n) if not edges[i]],                       # ngoài bán kính của MỌI đội
            "over_capacity": [i for i in range(n) if edges[i] and team[i] is None]}      # trong tầm nhưng các đội đã đầy
