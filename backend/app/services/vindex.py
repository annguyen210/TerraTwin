"""CHỈ MỤC LÁNG GIỀNG GẦN NHẤT — tự cài bằng numpy (máy chủ không có scikit-learn / scipy / faiss). Đợt E, 14/12/2026.

Sản phẩm (Nơi giống thửa này, services/analogs.py):
  • KDTree    — toạ độ cầu 3 chiều (điểm đo GẦN thửa nhất); cắt theo chiều trải rộng nhất tại trung vị.
  • brute_knn — vectơ AlphaEarth 64 chiều. Bảng đo đăng ký trước (analog_v1): ở 64 chiều mọi cây chính xác đều CHẬM hơn vét
    cạn (lời nguyền số chiều) — trên 1 098 vectơ cây Ball 5,75 ms, vét cạn 0,65 ms, cùng kết quả.
BallTree chạy trong phần chấm đăng ký trước (k láng giềng, kiểm định chéo theo tỉnh); VPTree, HNSW, IVFFlat, IVFPQ trong bảng đo
chỉ mục (ops/analog_arena.py) trên 35 136 vectơ AlphaEarth thật — để biết nên dùng gì khi kho lên hàng triệu vectơ. Mọi hàm trả
(chỉ số, khoảng cách Euclid) xếp tăng dần.
"""
from __future__ import annotations

import heapq
import math

import numpy as np


def _f32(X) -> np.ndarray:
    return np.ascontiguousarray(np.asarray(X, dtype=np.float32))


def brute_knn(X: np.ndarray, q: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Vét cạn — chuẩn đúng để đối chiếu."""
    d = ((X - q) ** 2).sum(axis=1)
    k = min(k, len(d))
    idx = np.argpartition(d, k - 1)[:k] if k < len(d) else np.arange(len(d))
    idx = idx[np.lexsort((idx, d[idx]))]
    return idx, np.sqrt(d[idx])


class _Best:
    """k ứng viên tốt nhất (đống max theo khoảng cách bình phương)."""

    def __init__(self, k: int):
        self.k, self.h = k, []

    def worst(self) -> float:
        return -self.h[0][0] if len(self.h) == self.k else math.inf

    def push_many(self, idx: np.ndarray, d2: np.ndarray) -> None:
        for i, d in zip(idx.tolist(), d2.tolist()):
            if len(self.h) < self.k:
                heapq.heappush(self.h, (-d, -i))
            elif d < -self.h[0][0] or (d == -self.h[0][0] and i < -self.h[0][1]):
                heapq.heapreplace(self.h, (-d, -i))

    def result(self) -> tuple[np.ndarray, np.ndarray]:
        s = sorted((-d, -i) for d, i in self.h)
        return np.array([i for _, i in s], dtype=np.int64), np.sqrt(np.array([d for d, _ in s], dtype=np.float64))


class KDTree:
    def __init__(self, X, leaf: int = 32):
        self.X, self.leaf = _f32(X), leaf
        self.perm = np.arange(len(self.X))
        self.nodes: list[tuple] = []          # (lo, hi, chiều, ngưỡng, trái, phải) — lá: chiều = -1
        self.root = self._build(0, len(self.X))

    def _build(self, lo: int, hi: int) -> int:
        nid = len(self.nodes)
        self.nodes.append(None)
        pts = self.X[self.perm[lo:hi]]
        spread = pts.max(axis=0) - pts.min(axis=0) if hi > lo else np.zeros(self.X.shape[1])
        if hi - lo <= self.leaf or float(spread.max()) == 0.0:
            self.nodes[nid] = (lo, hi, -1, 0.0, -1, -1)
            return nid
        dim = int(spread.argmax())
        mid = (hi - lo) // 2
        order = np.argpartition(pts[:, dim], mid)
        self.perm[lo:hi] = self.perm[lo:hi][order]
        val = float(self.X[self.perm[lo + mid], dim])
        left = self._build(lo, lo + mid)
        right = self._build(lo + mid, hi)
        self.nodes[nid] = (lo, hi, dim, val, left, right)
        return nid

    def query(self, q, k: int) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(q, dtype=np.float32)
        best = _Best(min(k, len(self.X)))
        self._visit(self.root, q, best)
        return best.result()

    def nbytes(self) -> int:
        return self.X.nbytes + self.perm.nbytes + 6 * 8 * len(self.nodes)

    def _visit(self, nid: int, q: np.ndarray, best: _Best) -> None:
        lo, hi, dim, val, left, right = self.nodes[nid]
        if dim < 0:
            idx = self.perm[lo:hi]
            best.push_many(idx, ((self.X[idx] - q) ** 2).sum(axis=1))
            return
        diff = float(q[dim]) - val
        near, far = (left, right) if diff < 0 else (right, left)
        self._visit(near, q, best)
        if diff * diff <= best.worst():
            self._visit(far, q, best)


class BallTree:
    def __init__(self, X, leaf: int = 32):
        self.X, self.leaf = _f32(X), leaf
        self.perm = np.arange(len(self.X))
        self.nodes: list[tuple] = []          # (lo, hi, tâm, bán kính, trái, phải)
        self.root = self._build(0, len(self.X))

    def _build(self, lo: int, hi: int) -> int:
        nid = len(self.nodes)
        self.nodes.append(None)
        pts = self.X[self.perm[lo:hi]]
        c = pts.mean(axis=0)
        r = float(np.sqrt(((pts - c) ** 2).sum(axis=1).max()))
        if hi - lo <= self.leaf or r == 0.0:
            self.nodes[nid] = (lo, hi, c, r, -1, -1)
            return nid
        a = pts[((pts - c) ** 2).sum(axis=1).argmax()]          # hai điểm xa nhau → hướng cắt
        b = pts[((pts - a) ** 2).sum(axis=1).argmax()]
        proj = pts @ (b - a)
        mid = (hi - lo) // 2
        order = np.argpartition(proj, mid)
        self.perm[lo:hi] = self.perm[lo:hi][order]
        left = self._build(lo, lo + mid)
        right = self._build(lo + mid, hi)
        self.nodes[nid] = (lo, hi, c, r, left, right)
        return nid

    def nbytes(self) -> int:
        return self.X.nbytes + self.perm.nbytes + len(self.nodes) * (self.X.shape[1] * 4 + 5 * 8)

    def _lb(self, nid: int, q: np.ndarray) -> float:
        _, _, c, r, _, _ = self.nodes[nid]
        return max(0.0, float(np.sqrt(((q - c) ** 2).sum())) - r)

    def query(self, q, k: int) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(q, dtype=np.float32)
        best = _Best(min(k, len(self.X)))
        self._visit(self.root, q, best, self._lb(self.root, q))
        return best.result()

    def _visit(self, nid: int, q: np.ndarray, best: _Best, lb: float) -> None:
        if lb * lb > best.worst():
            return
        lo, hi, _, _, left, right = self.nodes[nid]
        if left < 0:
            idx = self.perm[lo:hi]
            best.push_many(idx, ((self.X[idx] - q) ** 2).sum(axis=1))
            return
        kids = sorted(((self._lb(left, q), left), (self._lb(right, q), right)))
        for b, ch in kids:
            self._visit(ch, q, best, b)


class VPTree:
    """Cây điểm nhìn (vantage point): mỗi nút chọn một điểm, chia phần còn lại theo trung vị khoảng cách tới nó."""

    def __init__(self, X, leaf: int = 32, seed: int = 0):
        self.X, self.leaf = _f32(X), leaf
        self.rng = np.random.default_rng(seed)
        self.nodes: list[tuple] = []          # (điểm nhìn, mu, trong, ngoài, chỉ số lá)
        self.root = self._build(np.arange(len(self.X)))

    def _build(self, idx: np.ndarray) -> int:
        nid = len(self.nodes)
        self.nodes.append(None)
        if len(idx) <= self.leaf:
            self.nodes[nid] = (-1, 0.0, -1, -1, idx)
            return nid
        j = int(self.rng.integers(len(idx)))
        vp, rest = int(idx[j]), np.delete(idx, j)
        d = np.sqrt(((self.X[rest] - self.X[vp]) ** 2).sum(axis=1))
        mu = float(np.median(d))
        inner, outer = rest[d <= mu], rest[d > mu]
        if len(inner) == 0 or len(outer) == 0:                 # mọi điểm cách đều — làm lá
            self.nodes[nid] = (-1, 0.0, -1, -1, idx)
            return nid
        a = self._build(inner)
        b = self._build(outer)
        self.nodes[nid] = (vp, mu, a, b, None)
        return nid

    def query(self, q, k: int) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(q, dtype=np.float32)
        best = _Best(min(k, len(self.X)))
        self._visit(self.root, q, best)
        return best.result()

    def nbytes(self) -> int:
        return self.X.nbytes + len(self.nodes) * 4 * 8 + 8 * len(self.X)

    def _visit(self, nid: int, q: np.ndarray, best: _Best) -> None:
        vp, mu, inner, outer, leaf = self.nodes[nid]
        if vp < 0:
            best.push_many(leaf, ((self.X[leaf] - q) ** 2).sum(axis=1))
            return
        d2 = float(((self.X[vp] - q) ** 2).sum())
        best.push_many(np.array([vp]), np.array([d2]))
        d = math.sqrt(d2)
        first, second = (inner, outer) if d <= mu else (outer, inner)
        self._visit(first, q, best)
        tau = math.sqrt(best.worst())
        if (second == outer and d + tau >= mu) or (second == inner and d - tau <= mu):
            self._visit(second, q, best)


class HNSW:
    """Đồ thị thế giới nhỏ phân tầng (Malkov & Yashunin 2018): tầng trên thưa để nhảy xa, tầng 0 dày để tìm kỹ.
    Chọn láng giềng bằng heuristic đa dạng hướng (giữ e nếu e gần q hơn mọi láng giềng đã chọn)."""

    def __init__(self, X, M: int = 16, ef_construction: int = 100, seed: int = 0):
        self.X = _f32(X)
        self.M, self.M0, self.efc = M, 2 * M, ef_construction
        rng = np.random.default_rng(seed)
        mL = 1.0 / math.log(M)
        self.level = np.floor(-np.log(rng.random(len(self.X)) + 1e-12) * mL).astype(int)
        self.graph: list[dict[int, list[int]]] = [dict() for _ in range(int(self.level.max()) + 1)]
        self.entry, self.top = -1, -1
        for i in range(len(self.X)):
            self._insert(i)

    def _d2(self, q: np.ndarray, ids: list[int]) -> np.ndarray:
        return ((self.X[ids] - q) ** 2).sum(axis=1)

    def _search(self, q: np.ndarray, eps: list[int], ef: int, layer: int) -> list[tuple[float, int]]:
        g = self.graph[layer]
        d0 = self._d2(q, eps)
        visited = set(eps)
        cand = [(float(d), e) for d, e in zip(d0, eps)]
        heapq.heapify(cand)
        res = [(-float(d), e) for d, e in zip(d0, eps)]
        heapq.heapify(res)
        while len(res) > ef:
            heapq.heappop(res)
        while cand:
            d, c = heapq.heappop(cand)
            if d > -res[0][0]:
                break
            nb = [n for n in g.get(c, ()) if n not in visited]
            if not nb:
                continue
            visited.update(nb)
            for dn, n in zip(self._d2(q, nb).tolist(), nb):
                if len(res) < ef or dn < -res[0][0]:
                    heapq.heappush(cand, (dn, n))
                    heapq.heappush(res, (-dn, n))
                    if len(res) > ef:
                        heapq.heappop(res)
        return sorted((-d, n) for d, n in res)

    def _select(self, cands: list[tuple[float, int]], m: int) -> list[int]:
        ids = [e for _, e in cands]           # cands xếp tăng theo khoảng cách tới q
        if len(ids) <= m:
            return ids
        dq = np.array([d for d, _ in cands])
        V = self.X[ids]
        nn = (V * V).sum(axis=1)
        P = nn[:, None] + nn[None, :] - 2.0 * (V @ V.T)       # khoảng cách bình phương giữa các ứng viên, tính một lần
        sel: list[int] = []
        for j in range(len(ids)):
            if len(sel) >= m:
                break
            if not sel or bool((P[j, sel] > dq[j]).all()):
                sel.append(j)
        if len(sel) < m:                      # thiếu thì bù bằng ứng viên gần nhất còn lại (giữ liên thông)
            chosen = set(sel)
            sel += [j for j in range(len(ids)) if j not in chosen][:m - len(sel)]
        return [ids[j] for j in sel]

    def _insert(self, i: int) -> None:
        q, lv = self.X[i], int(self.level[i])
        if self.entry < 0:
            self.entry, self.top = i, lv
            for layer in range(lv + 1):
                self.graph[layer][i] = []
            return
        ep = [self.entry]
        for layer in range(self.top, lv, -1):
            ep = [self._search(q, ep, 1, layer)[0][1]]
        for layer in range(min(self.top, lv), -1, -1):
            W = self._search(q, ep, self.efc, layer)
            mmax = self.M0 if layer == 0 else self.M
            nb = self._select(W, self.M)
            self.graph[layer][i] = nb
            for n in nb:
                lst = self.graph[layer][n]
                lst.append(i)
                if len(lst) > mmax:                       # tràn → giữ mmax láng giềng gần nhất (cắt đơn giản)
                    d = self._d2(self.X[n], lst)
                    self.graph[layer][n] = [lst[j] for j in np.argsort(d, kind="stable")[:mmax]]
            ep = [e for _, e in W]
        if lv > self.top:
            for layer in range(self.top + 1, lv + 1):
                self.graph[layer][i] = []
            self.entry, self.top = i, lv

    def query(self, q, k: int, ef: int = 64) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(q, dtype=np.float32)
        ep = [self.entry]
        for layer in range(self.top, 0, -1):
            ep = [self._search(q, ep, 1, layer)[0][1]]
        W = self._search(q, ep, max(ef, k), 0)[:k]
        return np.array([e for _, e in W], dtype=np.int64), np.sqrt(np.array([d for d, _ in W], dtype=np.float64))

    def nbytes(self) -> int:
        return self.X.nbytes + 4 * sum(len(v) for g in self.graph for v in g.values())


def kmeans(X: np.ndarray, k: int, iters: int = 20, seed: int = 0) -> np.ndarray:
    """Lloyd, khởi tạo bằng k điểm ngẫu nhiên; cụm rỗng lấy lại điểm xa tâm nhất."""
    X = _f32(X)
    rng = np.random.default_rng(seed)
    C = X[rng.choice(len(X), size=k, replace=False)].copy()
    for _ in range(iters):
        a = assign(X, C)
        for j in range(k):
            m = a == j
            if m.any():
                C[j] = X[m].mean(axis=0)
            else:
                C[j] = X[((X - C[a]) ** 2).sum(axis=1).argmax()]
    return C


def assign(X: np.ndarray, C: np.ndarray, batch: int = 8192) -> np.ndarray:
    cc = (C ** 2).sum(axis=1)
    out = np.empty(len(X), dtype=np.int64)
    for s in range(0, len(X), batch):
        B = X[s:s + batch]
        out[s:s + batch] = (cc[None, :] - 2.0 * B @ C.T).argmin(axis=1)
    return out


class IVFFlat:
    """Chia kho thành nlist cụm k-means; truy vấn chỉ quét nprobe cụm gần nhất, tính khoảng cách đầy đủ."""

    def __init__(self, X, nlist: int = 256, train_n: int = 20000, iters: int = 20, seed: int = 0):
        self.X = _f32(X)
        rng = np.random.default_rng(seed)
        sample = self.X[rng.choice(len(self.X), size=min(train_n, len(self.X)), replace=False)]
        self.C = kmeans(sample, min(nlist, len(sample)), iters=iters, seed=seed)
        self.a = assign(self.X, self.C)
        self.lists = [np.nonzero(self.a == j)[0] for j in range(len(self.C))]

    def _probe(self, q: np.ndarray, nprobe: int) -> np.ndarray:
        dc = ((self.C - q) ** 2).sum(axis=1)
        n = min(nprobe, len(self.C))
        return np.argpartition(dc, n - 1)[:n] if n < len(self.C) else np.arange(len(self.C))

    def query(self, q, k: int, nprobe: int = 8) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(q, dtype=np.float32)
        cand = np.concatenate([self.lists[j] for j in self._probe(q, nprobe)])
        idx, d = brute_knn(self.X[cand], q, k)
        return cand[idx], d

    def nbytes(self) -> int:
        return self.X.nbytes + self.C.nbytes + 8 * len(self.X)


class IVFPQ(IVFFlat):
    """IVF + lượng tử hoá tích (Jégou và cộng sự 2011): phần dư so với tâm cụm chia m khúc, mỗi khúc mã hoá bằng số hiệu
    1 trong 256 tâm → m byte / vectơ; khoảng cách xấp xỉ = tổng bảng tra (không xếp lại bằng vectơ gốc)."""

    def __init__(self, X, nlist: int = 256, m: int = 8, train_n: int = 20000, iters: int = 20, seed: int = 0):
        super().__init__(X, nlist=nlist, train_n=train_n, iters=iters, seed=seed)
        D = self.X.shape[1]
        assert D % m == 0, "số chiều phải chia hết cho m"
        self.m, self.ds = m, D // m
        R = self.X - self.C[self.a]
        rng = np.random.default_rng(seed + 1)
        tr = R[rng.choice(len(R), size=min(train_n, len(R)), replace=False)]
        self.books = np.stack([kmeans(tr[:, s * self.ds:(s + 1) * self.ds], min(256, len(tr)), iters=iters, seed=seed + 2 + s)
                               for s in range(m)])
        self.codes = np.stack([assign(R[:, s * self.ds:(s + 1) * self.ds], self.books[s]) for s in range(m)], axis=1).astype(np.uint8)
        self.X = None                          # chỉ giữ mã — đúng tinh thần PQ (đo bộ nhớ trung thực)

    def query(self, q, k: int, nprobe: int = 8) -> tuple[np.ndarray, np.ndarray]:
        q = np.asarray(q, dtype=np.float32)
        ids, ds = [], []
        for j in self._probe(q, nprobe):
            mem = self.lists[j]
            if len(mem) == 0:
                continue
            r = q - self.C[j]
            lut = np.stack([((self.books[s] - r[s * self.ds:(s + 1) * self.ds]) ** 2).sum(axis=1) for s in range(self.m)])
            c = self.codes[mem]
            ids.append(mem)
            ds.append(lut[np.arange(self.m)[None, :], c].sum(axis=1))
        if not ids:
            return np.zeros(0, dtype=np.int64), np.zeros(0)
        ids, ds = np.concatenate(ids), np.concatenate(ds)
        n = min(k, len(ds))
        o = np.argpartition(ds, n - 1)[:n] if n < len(ds) else np.arange(len(ds))
        o = o[np.argsort(ds[o], kind="stable")]
        return ids[o], np.sqrt(np.maximum(ds[o], 0.0))

    def nbytes(self) -> int:
        return self.codes.nbytes + self.C.nbytes + self.books.nbytes + 8 * len(self.codes)
