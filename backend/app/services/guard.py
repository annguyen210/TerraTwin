"""A2 — RÀO CHẮN CON SỐ cho đầu ra LLM.

Nguyên tắc của cả sản phẩm: "LLM chỉ được DỊCH/diễn giải, KHÔNG được SINH số."
Nguyên tắc đó đã viết trong prompt nhưng prompt không cưỡng chế được gì — một
model đủ tự tin vẫn bịa ra "độ mặn 8,5‰" hay "nguy cơ 73%". Một con số bịa lọt
tới người dùng phá huỷ toàn bộ giá trị của sổ điểm (thứ cả sản phẩm lấy làm bằng
chứng cho sự trung thực). Đây là lớp CƯỠNG CHẾ ở tầng mã: quét mọi số trong văn
bản LLM, số nào KHÔNG có trong tập số thật đã đưa cho model thì ẩn đi.

Rẻ nhất mà bảo vệ được nhiều nhất. Bọc mọi lối ra của LLM: copilot, whatif_nlp,
và bất cứ chỗ nào sau này nối LLM vào báo cáo.
"""
from __future__ import annotations

import re
import threading

# Đếm số lần đã chặn — thêm một con số nữa để CÔNG BỐ, đúng tinh thần sổ điểm:
# rào chắn có tác dụng thật hay không thì đo được, không phải lời hứa.
_lock = threading.Lock()
_stats = {"checked": 0, "redacted_answers": 0, "numbers_removed": 0}

REDACT = "[số đã ẩn]"

# Bắt số: nguyên/thập phân, có dấu phân cách nghìn (1.000.000 hoặc 1,000,000),
# dấu thập phân là "." hoặc "," (kiểu Việt: 4,2). Không nuốt số điện thoại dài
# hay mã — chỉ số thường trong câu văn.
_NUM = re.compile(r"-?\d[\d.,]*\d|-?\d")


def _parse(tok: str) -> float | None:
    t = tok.strip().rstrip(".,")
    # 1.000.000 / 1,234,567 → bỏ dấu phân cách nghìn.
    if re.fullmatch(r"-?\d{1,3}([.,]\d{3})+", t):
        return float(re.sub(r"[.,]", "", t))
    try:
        return float(t.replace(",", "."))   # 4,2 → 4.2
    except ValueError:
        return None


def _benign(v: float) -> bool:
    """Số gần như không bao giờ là 'số liệu bịa' và hay xuất hiện tự nhiên trong
    câu: số nguyên nhỏ 0–31 (ngày, đếm bước) và năm 1900–2100. Cho qua để không
    nuốt 'trong 7 ngày tới' hay 'mùa lũ 2020' — vốn không phải tuyên bố số liệu."""
    if v.is_integer():
        n = int(v)
        return 0 <= n <= 31 or 1900 <= n <= 2100
    return False


_MINUS = "-‐‑‒–−"


def _value(m: re.Match) -> float | None:
    """Giá trị của một số khớp _NUM. Dấu "-" đứng NGAY sau chữ/số là gạch nối, không phải dấu âm: "SSP5-8.5",
    "2041-2050" (bộ chấm trợ lý v4 25/11/2026: rào chắn che nhầm "8.5" trong "SSP5‑8.5" vì nguồn đọc ra -8.5)."""
    tok = m.group(0)
    if tok.startswith("-") and m.start() > 0 and m.string[m.start() - 1].isalnum():
        tok = tok[1:]
    v = _parse(tok)
    if v is not None and not tok.startswith("-"):
        # Kiểm trên Chrome 29/11/2026: LLM viết dấu âm bằng ký tự Unicode ("‑ 43.1 %", "− 2", "– 0.4") hoặc tách bằng dấu
        # cách ("- 2.5") → từng đọc thành số DƯƠNG rồi che nhầm. Dấu gạch (có thể cách một dấu cách) đứng trước số mà
        # trước nó KHÔNG phải chữ/số (tức không phải gạch nối "SSP5-8.5") thì là dấu âm.
        i = m.start() - 1
        if i >= 0 and m.string[i] == " ":
            i -= 1
        if i >= 0 and m.string[i] in _MINUS and (i == 0 or not m.string[i - 1].isalnum()):
            # Kiểm production 1/1/2027: câu trả lời dạng danh sách "- 12 / 7 / 2017, phủ 25–50 %" → gạch ĐẦU DÒNG bị đọc là dấu
            # âm (-12), ngày thật bị che thành "[số đã ẩn]". Dấu gạch đứng đầu dòng (trước nó chỉ có khoảng trắng) và theo sau là
            # dấu cách là gạch đầu dòng markdown, không phải dấu âm.
            line_start = m.string.rfind("\n", 0, i) + 1
            spaced_after = i + 1 < len(m.string) and m.string[i + 1] == " "
            # chỉ gạch ASCII "-" mới là gạch đầu dòng markdown; dấu trừ toán học "−" đầu dòng vẫn là dấu âm (rà mã PR #168)
            bullet = m.string[i] == "-" and m.string[line_start:i].strip() == "" and spaced_after
            # gạch nối KHOẢNG giữa hai số ("2017 – 13 / 9 / 2017", "25 - 50 %"): CÓ dấu cách cả hai bên và trước đó là CHỮ SỐ —
            # "năm 2050 −2,5 ngày" (dấu dính vào số) vẫn là số âm (rà mã PR #168)
            span = i >= 2 and m.string[i - 1] == " " and m.string[i - 2].isdigit() and spaced_after
            if not bullet and not span:
                v = -v
    return v


def numbers_in(text: str) -> set[float]:
    """Tập mọi số xuất hiện trong text (những số model ĐƯỢC PHÉP nhắc lại)."""
    out: set[float] = set()
    for m in _NUM.finditer(text or ""):
        v = _value(m)
        if v is not None:
            out.add(v)
    return out


_DECREASE = re.compile(r"(giam|it hon|xuong|thap hon|bot|hut|decrease|decline|fewer|less|lower|drop|down)\W*(?:\w+\W+){0,3}$")


def _fold(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()


def strip_invented_numbers(
    text: str, allowed: set[float], tol: float = 0.005,
) -> tuple[str, list[str]]:
    """Ẩn mọi số trong `text` KHÔNG khớp (trong dung sai) với `allowed`.

    Trả về (văn bản đã lọc, danh sách số bị ẩn). Số benign (ngày/năm nhỏ) luôn
    qua. Khớp theo dung sai tương đối `tol` để không ẩn nhầm 72 vs 72,0.
    """
    if not text:
        return text, []
    removed: list[str] = []

    def ok(v: float) -> bool:
        if _benign(v):
            return True
        for a in allowed:
            if abs(v - a) <= max(tol * abs(a), 1e-9):
                return True
        return False

    def repl(m: re.Match) -> str:
        raw = m.group(0)
        v = _value(m)
        if v is None or ok(v):
            return raw
        # Kiểm trên production 29/11/2026: nguồn ghi "-2.5 ngày", LLM viết đúng nghĩa "giảm 2,5 ngày" → bị che nhầm.
        # Số dương được nhận nếu nguồn có ĐÚNG số đó mang dấu âm VÀ ngay trước có từ chỉ chiều giảm (dấu nói bằng chữ).
        if v > 0 and ok(-v) and _DECREASE.search(_fold(m.string[max(0, m.start() - 32):m.start()])):
            return raw
        removed.append(raw)
        return REDACT

    out = _NUM.sub(repl, text)
    with _lock:
        _stats["checked"] += 1
        if removed:
            _stats["redacted_answers"] += 1
            _stats["numbers_removed"] += len(removed)
    return out, removed


def guard_llm(text: str, source_text: str) -> tuple[str, list[str]]:
    """Tiện ích: ẩn số bịa trong `text`, lấy tập số cho phép từ `source_text`
    (chính là prompt + system mà model đã được đưa)."""
    return strip_invented_numbers(text, numbers_in(source_text))


def stats() -> dict:
    with _lock:
        s = dict(_stats)
    s["note"] = ("Số lần rào chắn ẩn một con số mà LLM bịa ra ngoài dữ liệu thật. "
                 "Công bố như sổ điểm: cơ chế chống bịa số có chạy hay không thì "
                 "đo được, không phải lời hứa trong prompt.")
    return s
