"""DÒ NHIỀU CỤM TỪ TRONG MỘT VĂN BẢN (v1.25.0, 15/12/2026 — đợt G2 của file full upgrade).

Sản phẩm dùng Aho-Corasick: một lượt qua tin rao tìm đủ mọi cụm từ rủi ro giấy tờ (services/listing_risk.py), thời gian
tỉ lệ với độ dài tin + số chỗ khớp, không phụ thuộc số cụm từ. KMP, Boyer-Moore, thuật toán Z và Rabin-Karp dò MỘT mẫu mỗi
lượt — có ở đây để bảng đo ops/string_arena.py chạy cả năm trên tin rao thật và bài kiểm khẳng định cả năm ra ĐÚNG cùng
các chỗ khớp như str.find (cộng dồn mọi vị trí, kể cả chồng lấn). Thuần Python, không thư viện ngoài.

Mọi hàm trả danh sách (vị_trí_bắt_đầu, chỉ_số_mẫu) đã sắp xếp.
"""
from __future__ import annotations

from collections import deque


# ---------------------------------------------------------------- Aho-Corasick (sản phẩm)
class AhoCorasick:
    """Máy trạng thái trie + liên kết thất bại; `out[s]` = các mẫu kết thúc ở trạng thái s (gộp sẵn theo liên kết)."""

    def __init__(self, patterns: list[str]):
        if not patterns or any(not p for p in patterns):
            raise ValueError("cần ít nhất một mẫu, không mẫu rỗng")
        self.patterns = list(patterns)
        self.goto: list[dict[str, int]] = [{}]
        self.fail: list[int] = [0]
        self.out: list[list[int]] = [[]]
        for i, p in enumerate(self.patterns):
            s = 0
            for ch in p:
                nxt = self.goto[s].get(ch)
                if nxt is None:
                    nxt = len(self.goto)
                    self.goto[s][ch] = nxt
                    self.goto.append({}); self.fail.append(0); self.out.append([])
                s = nxt
            self.out[s].append(i)
        q: deque[int] = deque()
        for s in self.goto[0].values():
            q.append(s)                       # độ sâu 1: thất bại về gốc
        while q:
            r = q.popleft()
            for ch, s in self.goto[r].items():
                q.append(s)
                f = self.fail[r]
                while f and ch not in self.goto[f]:
                    f = self.fail[f]
                self.fail[s] = self.goto[f].get(ch, 0)
                self.out[s] = self.out[s] + self.out[self.fail[s]]

    def find_all(self, text: str) -> list[tuple[int, int]]:
        hits: list[tuple[int, int]] = []
        s = 0
        for j, ch in enumerate(text):
            while s and ch not in self.goto[s]:
                s = self.fail[s]
            s = self.goto[s].get(ch, 0)
            for i in self.out[s]:
                hits.append((j - len(self.patterns[i]) + 1, i))
        hits.sort()
        return hits


# ---------------------------------------------------------------- một mẫu mỗi lượt (bảng đo)
def kmp_find(text: str, pat: str) -> list[int]:
    """Knuth–Morris–Pratt: bảng tiền tố–hậu tố dài nhất, không lùi con trỏ văn bản."""
    lps = [0] * len(pat)
    k = 0
    for i in range(1, len(pat)):
        while k and pat[i] != pat[k]:
            k = lps[k - 1]
        if pat[i] == pat[k]:
            k += 1
        lps[i] = k
    out, k = [], 0
    for j, ch in enumerate(text):
        while k and ch != pat[k]:
            k = lps[k - 1]
        if ch == pat[k]:
            k += 1
        if k == len(pat):
            out.append(j - k + 1)
            k = lps[k - 1]
    return out


def boyer_moore_find(text: str, pat: str) -> list[int]:
    """Boyer–Moore đầy đủ: luật ký tự xấu + luật hậu tố tốt (bảng dịch mạnh), so từ phải sang trái."""
    m, n = len(pat), len(text)
    last = {ch: i for i, ch in enumerate(pat)}
    # bảng hậu tố tốt (dạng "strong good suffix")
    shift = [0] * (m + 1)
    border = [0] * (m + 1)
    i, j = m, m + 1
    border[i] = j
    while i > 0:
        while j <= m and pat[i - 1] != pat[j - 1]:
            if shift[j] == 0:
                shift[j] = j - i
            j = border[j]
        i -= 1; j -= 1
        border[i] = j
    j = border[0]
    for i in range(m + 1):
        if shift[i] == 0:
            shift[i] = j
        if i == j:
            j = border[j]
    out, s = [], 0
    while s <= n - m:
        j = m - 1
        while j >= 0 and pat[j] == text[s + j]:
            j -= 1
        if j < 0:
            out.append(s)
            s += shift[0]
        else:
            s += max(shift[j + 1], j - last.get(text[s + j], -1))
    return out


def z_find(text: str, pat: str, sep: str = "\x00") -> list[int]:
    """Thuật toán Z trên chuỗi mẫu + dấu ngăn + văn bản: Z[i] ≥ |mẫu| là một chỗ khớp."""
    s = pat + sep + text
    z = [0] * len(s)
    left = right = 0
    for i in range(1, len(s)):
        if i < right:
            z[i] = min(right - i, z[i - left])
        while i + z[i] < len(s) and s[z[i]] == s[i + z[i]]:
            z[i] += 1
        if i + z[i] > right:
            left, right = i, i + z[i]
    m = len(pat)
    return [i - m - 1 for i in range(m + 1, len(s)) if z[i] >= m]


_RK_BASE, _RK_MOD = 1_000_003, (1 << 61) - 1


def rabin_karp_find(text: str, pat: str) -> list[int]:
    """Rabin–Karp: băm cuộn đa thức modulo số nguyên tố Mersenne 2^61−1; trùng băm thì so chuỗi để loại va chạm."""
    m, n = len(pat), len(text)
    if m > n:
        return []
    hp = ht = 0
    for k in range(m):
        hp = (hp * _RK_BASE + ord(pat[k])) % _RK_MOD
        ht = (ht * _RK_BASE + ord(text[k])) % _RK_MOD
    top = pow(_RK_BASE, m - 1, _RK_MOD)
    out = []
    for s in range(n - m + 1):
        if ht == hp and text[s:s + m] == pat:
            out.append(s)
        if s < n - m:
            ht = ((ht - ord(text[s]) * top) * _RK_BASE + ord(text[s + m])) % _RK_MOD
    return out


def naive_find(text: str, pat: str) -> list[int]:
    """Chuẩn đối chiếu: str.find lặp, nhận cả chỗ khớp chồng lấn."""
    out, i = [], text.find(pat)
    while i >= 0:
        out.append(i)
        i = text.find(pat, i + 1)
    return out


SINGLE = {"kmp": kmp_find, "boyer_moore": boyer_moore_find, "z": z_find, "rabin_karp": rabin_karp_find, "naive": naive_find}


def find_all_single(text: str, patterns: list[str], algo: str) -> list[tuple[int, int]]:
    """Dò từng mẫu một bằng thuật toán một-mẫu `algo` → cùng định dạng với AhoCorasick.find_all."""
    f = SINGLE[algo]
    return sorted((pos, i) for i, p in enumerate(patterns) for pos in f(text, p))
