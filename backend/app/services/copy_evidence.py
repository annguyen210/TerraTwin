"""BẰNG CHỨNG TIN CHÉP (v1.61.0) — hai tin rao người dùng dán: đoạn nào CHÉP NGUYÊN VĂN, và con số nào bị ĐỔI trong đoạn chép.

Chiêu quen của cò đất: lấy một bài "đất cao ráo, sổ riêng, giá 1,2 tỷ" rồi đăng lại cho mảnh khác, chỉ đổi giá, diện tích,
số điện thoại. MinHash (services/listing_print.py) chỉ nói hai tin GIỐNG BAO NHIÊU % mà không lưu chữ; ở đây cả hai tin đang ở
trên màn hình của người dùng → chỉ ra CHÍNH XÁC đoạn trùng làm bằng chứng. Không lưu chữ nào.

Cách làm — MẢNG HẬU TỐ (suffix array) TỔNG QUÁT trên chuỗi từ:
  · tách từ, bỏ dấu, chữ thường; MỌI con số thành cùng một ký hiệu <số> → hai đoạn chỉ khác số vẫn khớp nhau;
  · nối A · [ngăn] · B, dựng mảng hậu tố bằng nhân đôi tiền tố (O(n log² n)), mảng LCP bằng thuật toán Kasai (O(n));
  · hai hậu tố LIỀN NHAU trong mảng, một của A một của B, có LCP ≥ MIN_WORDS → một đoạn chung; chọn tham lam các đoạn dài nhất
    không chồng nhau → các đoạn chép;
  · trong mỗi đoạn, so GIÁ TRỊ từng ô <số> của A với B ("1,2" = "1.2", "1.200.000" = 1 200 000) → "giá 1,2 tỷ → 950 triệu".
  · Số điện thoại, email, số giấy tờ và mọi dãy ≥ 9 chữ số (kể cả viết cách quãng) được CHE TRƯỚC khi so (rà mã PR #155) —
    không xuất hiện trong đoạn trích; chỉ báo ở mức cặp tin là "thông tin liên hệ khác nhau".
"""
from __future__ import annotations

import re
import unicodedata

MIN_WORDS = 6            # đoạn trùng ngắn hơn coi như cụm từ thông thường ("đất thổ cư sổ hồng riêng")
MAX_WORDS = 1500         # mỗi tin — đủ cho tin rao dài nhất thường gặp
NUM = "<so>"
_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+", re.UNICODE)   # số không ăn dấu chấm / phẩy cuối câu (rà mã PR #155)
_LONG = re.compile(r"(?<!\d)\d(?:[\s.\-]?\d){8,}(?!\d)")
_THOUSANDS = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")


def _fold(w: str) -> str:
    w = unicodedata.normalize("NFD", w.lower().replace("đ", "d"))
    return "".join(c for c in w if unicodedata.category(c) != "Mn")


def tokens(text: str) -> list[tuple[str, int, int, str]]:
    """[(khoá so khớp, đầu, cuối, chữ gốc)] — số thành NUM."""
    out = []
    for m in _TOKEN.finditer(text or ""):
        w = m.group(0)
        out.append((NUM if w[0].isdigit() else _fold(w), m.start(), m.end(), w))
        if len(out) >= MAX_WORDS:
            break
    return out


def suffix_array(s: list[int]) -> list[int]:
    """Nhân đôi tiền tố: hạng theo 2^k ký tự đầu, sắp theo cặp (hạng[i], hạng[i + k])."""
    n = len(s)
    sa = list(range(n))
    rank = list(s)
    k = 1
    tmp = [0] * n
    while True:
        key = lambda i: (rank[i], rank[i + k] if i + k < n else -1)      # noqa: E731
        sa.sort(key=key)
        tmp[sa[0]] = 0
        for j in range(1, n):
            tmp[sa[j]] = tmp[sa[j - 1]] + (key(sa[j - 1]) < key(sa[j]))
        rank = tmp[:]
        if n == 0 or rank[sa[-1]] == n - 1:
            return sa
        k *= 2


def lcp_array(s: list[int], sa: list[int]) -> list[int]:
    """Kasai: lcp[j] = độ dài tiền tố chung của hậu tố sa[j] và sa[j − 1]."""
    n = len(s)
    rank = [0] * n
    for j, i in enumerate(sa):
        rank[i] = j
    lcp, h = [0] * n, 0
    for i in range(n):
        if rank[i] > 0:
            p = sa[rank[i] - 1]
            while i + h < n and p + h < n and s[i + h] == s[p + h]:
                h += 1
            lcp[rank[i]] = h
            if h:
                h -= 1
        else:
            h = 0
    return lcp


def _passages(ka: list[str], kb: list[str]) -> list[tuple[int, int, int]]:
    """Các đoạn chung (đầu ở A, đầu ở B, số từ), dài nhất trước, không chồng nhau ở cả hai tin."""
    vocab: dict[str, int] = {}
    ids = lambda ws: [vocab.setdefault(w, len(vocab) + 2) for w in ws]   # noqa: E731
    a, b = ids(ka), ids(kb)
    s = a + [1] + b + [0]                 # 1 = ngăn giữa hai tin, 0 = kết thúc — không khớp với từ nào
    na = len(a)
    sa = suffix_array(s)
    lcp = lcp_array(s, sa)
    cand = []
    for j in range(1, len(s)):
        # dò ngược trong khối hậu tố có LCP ≥ MIN_WORDS tới hậu tố GẦN NHẤT của tin kia (hai hậu tố A–B không nhất thiết liền nhau)
        i, m, q = sa[j], lcp[j], j - 1
        while q >= 0 and m >= MIN_WORDS and ((sa[q] < na) == (i < na)):
            m = min(m, lcp[q])
            q -= 1
        if q < 0 or m < MIN_WORDS:
            continue
        p = sa[q]
        ia, ib = (i, p - na - 1) if i < na else (p, i - na - 1)
        L = min(m, na - ia)
        if L >= MIN_WORDS and ib >= 0:
            cand.append((L, ia, ib))
    cand.sort(key=lambda c: (-c[0], c[1], c[2]))
    used_a, used_b, out = [False] * len(a), [False] * len(b), []
    for L, ia, ib in cand:
        # cắt phần đã dùng ở hai đầu; còn đủ dài mới nhận (đoạn lặp lại trong một tin không bị đếm hai lần)
        while L and (used_a[ia] or used_b[ib]):
            ia, ib, L = ia + 1, ib + 1, L - 1
        while L and (used_a[ia + L - 1] or used_b[ib + L - 1]):
            L -= 1
        if L < MIN_WORDS or any(used_a[ia:ia + L]) or any(used_b[ib:ib + L]):
            continue
        for t in range(L):
            used_a[ia + t] = used_b[ib + t] = True
        out.append((ia, ib, L))
    return sorted(out)


def _value(w: str) -> float | None:
    """Giá trị của một số viết kiểu Việt / Anh: nhóm nghìn "1.200.000" hoặc thập phân "1,2" = "1.2"."""
    try:
        if _THOUSANDS.match(w):                          # "1.200.000", "1.200" → nhóm nghìn
            return float(re.sub(r"[.,]", "", w))
        return float(w.replace(",", "."))
    except ValueError:
        return None


def _private(text: str) -> tuple[str, set[str]]:
    """Che liên hệ / giấy tờ trước khi so — trả (chữ đã che, tập dãy số đã che để biết hai tin có khác liên hệ không)."""
    from app.services.ai_guard import _EMAIL, _ID, _PHONE
    found: set[str] = set()

    def keep(label: str):
        def f(m: re.Match) -> str:
            found.add(re.sub(r"\D", "", m.group(0)) or m.group(0).lower())
            return label
        return f
    t = _EMAIL.sub(keep("[email]"), text or "")
    t = _PHONE.sub(keep("[số điện thoại]"), t)
    t = _ID.sub(keep("[số giấy tờ]"), t)
    t = _LONG.sub(keep("[mã số]"), t)
    return t, found


def compare(text_a: str, text_b: str) -> dict:
    text_a, pa = _private(text_a)
    text_b, pb = _private(text_b)
    contact_changed = bool(pa and pb and pa != pb)
    ta, tb = tokens(text_a), tokens(text_b)
    if not ta or not tb:
        return {"passages": [], "share_a": 0.0, "share_b": 0.0, "changed_numbers": 0, "copied": False, "words_a": len(ta), "words_b": len(tb),
                "contact_changed": contact_changed, "min_words": MIN_WORDS}
    ps = _passages([t[0] for t in ta], [t[0] for t in tb])
    passages, changed = [], 0
    for ia, ib, L in ps:
        nums = []
        for t in range(L):
            x, y = ta[ia + t], tb[ib + t]
            if x[0] == NUM and _value(x[3]) != _value(y[3]):
                ctx = " ".join(w[3] for w in ta[max(ia, ia + t - 3):ia + t] if w[0] != NUM)    # vài chữ trước số: giá hay diện tích
                nums.append({"before": ctx, "a": x[3], "b": y[3]})
        changed += len(nums)
        passages.append({"words": L, "a": text_a[ta[ia][1]:ta[ia + L - 1][2]], "b": text_b[tb[ib][1]:tb[ib + L - 1][2]],
                         "a_span": [ta[ia][1], ta[ia + L - 1][2]], "b_span": [tb[ib][1], tb[ib + L - 1][2]], "numbers": nums})
    ca, cb = sum(p["words"] for p in passages), sum(p["words"] for p in passages)
    share_a, share_b = round(ca / len(ta), 3), round(cb / len(tb), 3)
    return {"passages": passages, "share_a": share_a, "share_b": share_b, "changed_numbers": changed,
            # "chép" khi đoạn trùng chiếm ≥ 50 % tin ngắn hơn — ngưỡng chốt trước, ghi trên giao diện
            "copied": max(share_a, share_b) >= 0.5, "words_a": len(ta), "words_b": len(tb), "min_words": MIN_WORDS,
            "contact_changed": contact_changed}
