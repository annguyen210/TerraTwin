"""Ngôn ngữ theo TỪNG REQUEST cho nội dung máy chủ sinh (tên mô-đun, headline,
recommendation…).

VÌ SAO cần: frontend đã song ngữ phần vỏ, nhưng nội dung do máy chủ dựng động
(mỗi module tự ghép câu từ số liệu) thì frontend không chạm tới được. Bật EN mà
máy chủ vẫn trả tiếng Việt = quá nửa màn hình vẫn tiếng Việt.

CÁCH: một contextvar giữ ngôn ngữ của request hiện tại. Endpoint đọc ?lang= (hoặc
Accept-Language) rồi set_lang(); module gọi tr(vi, en) để chọn. scan chạy ĐA
LUỒNG nên jobs.gather phải copy context sang luồng con (xem jobs.py) — nếu không
luồng con mất ngôn ngữ và rơi về tiếng Việt.
"""
from __future__ import annotations

import contextvars

_LANG: contextvars.ContextVar[str] = contextvars.ContextVar("terratwin_lang", default="vi")


def set_lang(lang: str | None) -> None:
    _LANG.set("en" if (lang or "").lower().startswith("en") else "vi")


def cur_lang() -> str:
    return _LANG.get()


# A–Z 26/12/2026 — cảnh báo do radar quét NỀN (không có request, luôn tiếng Việt) vẫn hiện tiếng Anh khi người dùng chọn EN:
# trong lượt quét, mọi cặp tr(vi, en) được ghi vào một sổ tạm; lúc tạo cảnh báo tra câu tiếng Anh theo đúng câu tiếng Việt.
# Câu ghép từ nhiều mảnh (không qua MỘT lần tr) thì không tra được → giữ tiếng Việt, không dịch máy.
_PAIRS: contextvars.ContextVar[dict | None] = contextvars.ContextVar("terratwin_tr_pairs", default=None)


def collect_pairs() -> dict:
    """Bắt đầu ghi các cặp (vi → en) trong ngữ cảnh hiện tại; trả về sổ để tra. Luồng con của jobs.gather nhận cùng sổ
    (gather chép cả _PAIRS, không chỉ ngôn ngữ). Gọi stop_pairs() khi xong lượt quét."""
    d: dict = {}
    _PAIRS.set(d)
    return d


def stop_pairs() -> None:
    _PAIRS.set(None)


def cur_pairs() -> dict | None:
    return _PAIRS.get()


def set_pairs(d: dict | None) -> None:
    _PAIRS.set(d)


def tr(vi: str, en: str) -> str:
    """Chọn chuỗi theo ngôn ngữ request. Mặc định tiếng Việt."""
    d = _PAIRS.get()
    if d is not None and isinstance(vi, str) and isinstance(en, str) and len(d) < 50_000:
        d[vi] = en
    return en if _LANG.get() == "en" else vi


def from_accept_language(header: str | None) -> str:
    """Suy ngôn ngữ từ header Accept-Language khi không có ?lang=."""
    if header and "en" in header.lower().split(",")[0]:
        return "en"
    return "vi"
