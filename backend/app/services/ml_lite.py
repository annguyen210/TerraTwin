"""HỌC MÁY NHẸ TỰ CÀI BẰNG NUMPY (11/12/2026) — cho phân tích rủi ro tương quan của danh mục (services/risk_network.py).

Máy chủ miễn phí 512 MB không gánh thêm scikit-learn + scipy (> 100 MB khi nạp), mà danh mục chỉ ≤ 100 thửa — nên các thuật
toán được cài trực tiếp theo bài báo gốc, mỗi hàm có bài kiểm tính chất (tests/test_rui_ro_tuong_quan.py):
  · pca — phân tích thành phần chính qua SVD (dấu cố định để chạy lại ra cùng hình);
  · tsne — t-SNE chính xác O(n²) (van der Maaten & Hinton 2008): tìm σ theo độ bối rối bằng chia đôi, khuếch đại sớm,
    quán tính, khởi tạo từ PCA (tất định);
  · minibatch_kmeans — K-Means lô nhỏ (Sculley 2010), khởi tạo k-means++;
  · gmm — hỗn hợp Gauss hiệp phương sai chéo, thuật toán EM;
  · agglomerative — phân cụm phân cấp gộp, liên kết trung bình (cập nhật Lance–Williams);
  · spectral — phân cụm phổ (Ng–Jordan–Weiss 2002): trị riêng / véc-tơ riêng của Laplace chuẩn hoá;
  · silhouette — điểm bóng (Rousseeuw 1987) để chọn thuật toán + số cụm;
  · nmf — phân rã ma trận không âm, cập nhật nhân (Lee & Seung 2001);
  · louvain — tìm cộng đồng tối đa hoá modularity (Blondel và cs. 2008), có gộp đồ thị nhiều tầng;
  · pagerank — lặp luỹ thừa có trọng số, hệ số tắt dần 0,85.
Mọi bước ngẫu nhiên nhận `seed`.
"""
from __future__ import annotations

import numpy as np


# ---------------------------------------------------------------- giảm chiều
def pca(X: np.ndarray, k: int = 2) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(toạ độ n×k, tỉ lệ phương sai giải thích k, thành phần k×d)."""
    X = np.asarray(X, float)
    Xc = X - X.mean(0)
    U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
    k = min(k, Vt.shape[0])
    comps = Vt[:k].copy()
    for i in range(k):                                         # dấu cố định: hệ số lớn nhất (trị tuyệt đối) dương
        if comps[i, np.argmax(np.abs(comps[i]))] < 0:
            comps[i] = -comps[i]
    var = S ** 2
    ratio = var / var.sum() if var.sum() > 0 else np.zeros_like(var)
    Z = Xc @ comps.T
    if Z.shape[1] < k:
        Z = np.pad(Z, ((0, 0), (0, k - Z.shape[1])))
    return Z, ratio[:k], comps


def _p_conditional(D2: np.ndarray, perplexity: float) -> np.ndarray:
    """P(j|i) theo độ bối rối mục tiêu — chia đôi β = 1/(2σ²) cho từng điểm."""
    n = D2.shape[0]
    P = np.zeros((n, n))
    target = np.log(perplexity)
    for i in range(n):
        d = np.delete(D2[i], i)
        lo, hi, beta = 0.0, np.inf, 1.0
        for _ in range(64):
            p = np.exp(-(d - d.min()) * beta)
            s = p.sum()
            H = np.log(s) + beta * np.sum((d - d.min()) * p) / s       # entropy Shannon (nats)
            if abs(H - target) < 1e-5:
                break
            if H > target:
                lo, beta = beta, beta * 2 if hi == np.inf else (beta + hi) / 2
            else:
                hi, beta = beta, (beta + lo) / 2
        P[i, np.arange(n) != i] = p / s
    return P


def tsne(X: np.ndarray, dims: int = 2, perplexity: float | None = None, iters: int = 500, seed: int = 0) -> np.ndarray:
    X = np.asarray(X, float)
    n = len(X)
    if n < 4:
        return pca(X, dims)[0]
    perplexity = perplexity or max(2.0, min(30.0, (n - 1) / 3))
    sq = np.sum(X ** 2, 1)
    D2 = np.maximum(sq[:, None] + sq[None, :] - 2 * X @ X.T, 0)
    P = _p_conditional(D2, perplexity)
    P = np.maximum((P + P.T) / (2 * n), 1e-12)
    Y = pca(X, dims)[0]
    sd = Y[:, 0].std() or 1.0
    Y = Y / sd * 1e-4 + np.random.default_rng(seed).normal(0, 1e-8, Y.shape)   # khởi tạo PCA (như sklearn "pca")
    V = np.zeros_like(Y)
    lr = max(n / 12 / 4, 50.0)
    for it in range(iters):
        exag = 12.0 if it < 125 else 1.0
        sy = np.sum(Y ** 2, 1)
        num = 1.0 / (1.0 + np.maximum(sy[:, None] + sy[None, :] - 2 * Y @ Y.T, 0))
        np.fill_diagonal(num, 0)
        Q = np.maximum(num / num.sum(), 1e-12)
        PQ = (exag * P - Q) * num
        grad = 4 * ((np.diag(PQ.sum(1)) - PQ) @ Y)
        V = (0.5 if it < 125 else 0.8) * V - lr * grad
        Y = Y + V
        Y = Y - Y.mean(0)
    return Y


# ---------------------------------------------------------------- phân cụm
def _kpp(X: np.ndarray, k: int, rng: np.random.Generator) -> np.ndarray:
    C = [X[rng.integers(len(X))]]
    for _ in range(1, k):
        d = np.min(((X[:, None, :] - np.array(C)[None]) ** 2).sum(-1), 1)
        C.append(X[rng.choice(len(X), p=d / d.sum())] if d.sum() > 0 else X[rng.integers(len(X))])
    return np.array(C, float)


def assign(X: np.ndarray, C: np.ndarray) -> np.ndarray:
    return np.argmin(((X[:, None, :] - C[None]) ** 2).sum(-1), 1)


def minibatch_kmeans(X: np.ndarray, k: int, seed: int = 0, iters: int = 150, batch: int = 32) -> tuple[np.ndarray, np.ndarray]:
    X = np.asarray(X, float)
    rng = np.random.default_rng(seed)
    C = _kpp(X, k, rng)
    v = np.zeros(k)
    for _ in range(iters):
        B = X[rng.choice(len(X), size=min(batch, len(X)), replace=False)]
        lab = assign(B, C)
        for x, c in zip(B, lab):
            v[c] += 1
            eta = 1.0 / v[c]
            C[c] = (1 - eta) * C[c] + eta * x
    return assign(X, C), C


def kmeans(X: np.ndarray, k: int, seed: int = 0, iters: int = 100) -> np.ndarray:
    """Lloyd đầy đủ — bước cuối của phân cụm phổ."""
    X = np.asarray(X, float)
    C = _kpp(X, k, np.random.default_rng(seed))
    lab = assign(X, C)
    for _ in range(iters):
        C = np.array([X[lab == j].mean(0) if np.any(lab == j) else C[j] for j in range(k)])
        new = assign(X, C)
        if np.array_equal(new, lab):
            break
        lab = new
    return lab


def gmm(X: np.ndarray, k: int, seed: int = 0, iters: int = 200, reg: float = 1e-4) -> tuple[np.ndarray, float]:
    """(nhãn, log-hợp lý trung bình). Hiệp phương sai chéo; khởi tạo từ K-Means lô nhỏ."""
    X = np.asarray(X, float)
    n, d = X.shape
    lab, mu = minibatch_kmeans(X, k, seed)
    var = np.array([X[lab == j].var(0) + reg if np.sum(lab == j) > 1 else X.var(0) + reg for j in range(k)])
    w = np.array([max(np.mean(lab == j), 1e-3) for j in range(k)])
    w /= w.sum()
    prev = -np.inf
    for _ in range(iters):
        logp = (-0.5 * (((X[:, None, :] - mu[None]) ** 2) / var[None]).sum(-1)
                - 0.5 * np.log(2 * np.pi * var).sum(-1)[None] + np.log(w)[None])
        m = logp.max(1, keepdims=True)
        ll = float(np.mean(m[:, 0] + np.log(np.exp(logp - m).sum(1))))
        R = np.exp(logp - m)
        R /= R.sum(1, keepdims=True)
        Nk = R.sum(0) + 1e-12
        w = Nk / n
        mu = (R.T @ X) / Nk[:, None]
        var = (R.T @ (X ** 2)) / Nk[:, None] - mu ** 2 + reg
        var = np.maximum(var, reg)
        if ll - prev < 1e-7:
            break
        prev = ll
    return np.argmax(R, 1), ll


def agglomerative(X: np.ndarray, k: int) -> np.ndarray:
    """Liên kết trung bình; khoảng cách cụm cập nhật theo Lance–Williams: d(c, a∪b) = (n_a d(c,a) + n_b d(c,b)) / (n_a + n_b)."""
    X = np.asarray(X, float)
    n = len(X)
    D = np.sqrt(np.maximum(((X[:, None, :] - X[None]) ** 2).sum(-1), 0))
    np.fill_diagonal(D, np.inf)
    members = {i: [i] for i in range(n)}
    active = list(range(n))
    while len(active) > k:
        sub = D[np.ix_(active, active)]
        i, j = np.unravel_index(np.argmin(sub), sub.shape)
        a, b = active[i], active[j]
        na, nb = len(members[a]), len(members[b])
        for c in active:
            if c not in (a, b):
                D[a, c] = D[c, a] = (na * D[a, c] + nb * D[b, c]) / (na + nb)
        members[a] += members.pop(b)
        active.remove(b)
        D[b, :] = D[:, b] = np.inf
    lab = np.zeros(n, int)
    for idx, c in enumerate(sorted(members, key=lambda c: min(members[c]))):
        lab[members[c]] = idx
    return lab


def rbf_affinity(X: np.ndarray) -> np.ndarray:
    X = np.asarray(X, float)
    D2 = np.maximum(((X[:, None, :] - X[None]) ** 2).sum(-1), 0)
    off = D2[~np.eye(len(X), dtype=bool)]
    s2 = np.median(off) if off.size and np.median(off) > 0 else 1.0
    W = np.exp(-D2 / s2)
    np.fill_diagonal(W, 0)
    return W


def laplacian_eig(W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Trị riêng tăng dần + véc-tơ riêng của Laplace chuẩn hoá đối xứng L = I − D^-½ W D^-½. Đỉnh cô lập (bậc 0) có hàng 0
    theo định nghĩa của Chung (1997) — mỗi thành phần liên thông, kể cả một thửa đứng riêng, cho đúng một trị riêng 0
    (rà mã PR #86: trước đây thửa lẻ cho trị riêng 1, khoảng trống trị riêng chọn thiếu nhóm)."""
    W = np.asarray(W, float)
    d = W.sum(1)
    inv = np.where(d > 0, 1 / np.sqrt(np.maximum(d, 1e-12)), 0)
    L = np.diag((d > 0).astype(float)) - inv[:, None] * W * inv[None, :]
    vals, vecs = np.linalg.eigh((L + L.T) / 2)
    return np.clip(vals, 0, None), vecs


def spectral(W: np.ndarray, k: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    vals, vecs = laplacian_eig(W)
    U = vecs[:, :k]
    U = U / np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-12)
    return kmeans(U, k, seed), vals


def eigengap_k(vals: np.ndarray, kmax: int) -> int:
    """Số cụm theo khoảng trống trị riêng lớn nhất giữa λ_k và λ_{k+1} (k ≥ 2)."""
    kmax = min(kmax, len(vals) - 1)
    if kmax < 2:
        return 1
    gaps = [vals[k] - vals[k - 1] for k in range(2, kmax + 1)]
    return int(np.argmax(gaps)) + 2


def silhouette(X: np.ndarray, lab: np.ndarray) -> float | None:
    X, lab = np.asarray(X, float), np.asarray(lab)
    ks = np.unique(lab)
    if len(ks) < 2 or len(ks) >= len(X):
        return None
    D = np.sqrt(np.maximum(((X[:, None, :] - X[None]) ** 2).sum(-1), 0))
    s = np.zeros(len(X))
    for i in range(len(X)):
        same = (lab == lab[i])
        if same.sum() <= 1:
            continue                                          # điểm đứng một mình: s = 0 (Rousseeuw)
        a = D[i, same].sum() / (same.sum() - 1)
        b = min(D[i, lab == c].mean() for c in ks if c != lab[i])
        s[i] = (b - a) / max(a, b) if max(a, b) > 0 else 0.0
    return float(s.mean())


# ---------------------------------------------------------------- phân rã ma trận không âm
def nmf(V: np.ndarray, k: int, seed: int = 0, iters: int = 600) -> tuple[np.ndarray, np.ndarray, float]:
    """V ≈ W H (không âm), cập nhật nhân Lee–Seung giảm ‖V − WH‖². Trả (W, H, sai số tương đối)."""
    V = np.maximum(np.asarray(V, float), 0)
    n, m = V.shape
    rng = np.random.default_rng(seed)
    scale = np.sqrt(max(V.mean(), 1e-6) / k)
    W = rng.random((n, k)) * scale + 1e-6
    H = rng.random((k, m)) * scale + 1e-6
    for _ in range(iters):
        H *= (W.T @ V) / (W.T @ W @ H + 1e-12)
        W *= (V @ H.T) / (W @ H @ H.T + 1e-12)
    norm = np.linalg.norm(V)
    err = float(np.linalg.norm(V - W @ H) / norm) if norm > 0 else 0.0
    order = np.argsort(-H.sum(1))                                # thành phần lớn trước (ổn định thứ tự)
    return W[:, order], H[order], err


# ---------------------------------------------------------------- đồ thị
def modularity(adj: dict[int, dict[int, float]], comm: dict[int, int]) -> float:
    m2 = sum(w for u in adj for w in adj[u].values())           # = 2m
    if m2 == 0:
        return 0.0
    k = {u: sum(adj[u].values()) for u in adj}
    q = 0.0
    for u in adj:
        for v, w in adj[u].items():
            if comm[u] == comm[v]:
                q += w
    tot: dict[int, float] = {}
    for u in adj:
        tot[comm[u]] = tot.get(comm[u], 0.0) + k[u]
    return q / m2 - sum((t / m2) ** 2 for t in tot.values())


def _one_level(adj: dict[int, dict[int, float]]) -> dict[int, int]:
    m2 = sum(w for u in adj for w in adj[u].values())
    k = {u: sum(adj[u].values()) for u in adj}
    comm = {u: u for u in adj}
    tot = dict(k)
    moved = True
    while moved:
        moved = False
        for u in sorted(adj):
            cu = comm[u]
            links: dict[int, float] = {}
            for v, w in adj[u].items():
                if v != u:
                    links[comm[v]] = links.get(comm[v], 0.0) + w
            tot[cu] -= k[u]
            best, gain = cu, links.get(cu, 0.0) - tot[cu] * k[u] / m2
            for c, kin in sorted(links.items()):
                g = kin - tot[c] * k[u] / m2
                if g > gain + 1e-12:
                    best, gain = c, g
            tot[best] += k[u]
            if best != cu:
                comm[u] = best
                moved = True
    return comm


def louvain(adj: dict[int, dict[int, float]]) -> tuple[dict[int, int], float]:
    """Cộng đồng (nút → nhãn 0..K−1 theo nút nhỏ nhất) + modularity. adj đối xứng, có thể có khuyên."""
    nodes = sorted(adj)
    if not nodes or sum(w for u in adj for w in adj[u].values()) == 0:
        return {u: i for i, u in enumerate(nodes)}, 0.0
    part = {u: u for u in nodes}
    g = {u: dict(adj[u]) for u in adj}
    while True:
        lvl = _one_level(g)
        if len(set(lvl.values())) == len(g):
            break
        part = {u: lvl[part[u]] for u in part}
        ng: dict[int, dict[int, float]] = {c: {} for c in set(lvl.values())}
        for u in g:
            for v, w in g[u].items():
                a, b = lvl[u], lvl[v]
                ng[a][b] = ng[a].get(b, 0.0) + w
        g = ng
    labels: dict[int, int] = {}
    for u in nodes:
        labels.setdefault(part[u], len(labels))
    out = {u: labels[part[u]] for u in nodes}
    return out, modularity(adj, out)


def pagerank(adj: dict[int, dict[int, float]], d: float = 0.85, tol: float = 1e-10, iters: int = 200) -> dict[int, float]:
    nodes = sorted(adj)
    n = len(nodes)
    if not n:
        return {}
    idx = {u: i for i, u in enumerate(nodes)}
    out_w = np.array([sum(w for v, w in adj[u].items() if v != u) for u in nodes])
    r = np.full(n, 1 / n)
    for _ in range(iters):
        nr = np.full(n, (1 - d) / n)
        dangling = r[out_w == 0].sum()
        nr += d * dangling / n
        for u in nodes:
            if out_w[idx[u]] == 0:
                continue
            for v, w in adj[u].items():
                if v != u:
                    nr[idx[v]] += d * r[idx[u]] * w / out_w[idx[u]]
        if np.abs(nr - r).sum() < tol:
            r = nr
            break
        r = nr
    return {u: float(r[idx[u]]) for u in nodes}
