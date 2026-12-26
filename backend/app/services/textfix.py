"""Làm sạch câu cảnh báo ĐÃ LƯU từ trước một bản sửa chữ — sửa LÚC ĐỌC RA, không ghi lại CSDL (cùng cách với tab GĐ3).

Kiểm 20/11/2026: cảnh báo cũ của ann953201 vẫn ghi "Có khu khai thác/công nghiệp cách 1.99 km ((không tên))" — câu được
ghép lúc tạo cảnh báo (trước PR #31) rồi lưu nguyên trong Alert.headline, nên sửa osm.py chỉ đúng cho cảnh báo MỚI.

v1.20 (14/12/2026) — CHUẨN HOÁ SỐ & NGÀY KIỂU VIỆT cho câu hiển thị. Kiểm Chrome 14/12: cùng một trang có "mưa tổng 24.1 mm",
"NDVI 0.3236 → 0.199", "cao 3.0 m" (dấu chấm thập phân) và "ảnh radar mới ngày 2026-12-10" lẫn "1/10/2025". `vi_text` đổi:
  • số thập phân ĐI KÈM ĐƠN VỊ (mm, m, km, ha, dB, °C, °, %) → dấu phẩy: "24.1 mm" → "24,1 mm";
  • số thập phân ngay sau một chỉ số đã biết (NDVI, NDMI, NDWI, EVI, chỉ số, AUC) trong cùng vế câu: "NDVI 0.3236 → 0.199";
  • ngày ISO đứng riêng "2026-12-10" → "10/12/2026".
KHÔNG đụng: toạ độ ("20.9716, 106.2834" — không có đơn vị), số phiên bản (1.18.0), ngày giờ ISO đầy đủ (2026-12-10T…), đường
dẫn. Chỉ dùng cho câu tiếng Việt (người gọi kiểm ngôn ngữ) — câu tiếng Anh giữ dấu chấm.
"""
from __future__ import annotations

import re

_KM_VI = re.compile(r"(cách )(\d+)\.(\d+)( km)")
_UNITS = r"(?:mm|km|ha|dB|°C|°|%|m|ngày|giờ|lần)"          # "lần": "gấp 2.1 lần" (kiểm Chrome 16/12/2026)
_DEC_UNIT = re.compile(r"(?<![\w.,/])(-?\d+)\.(\d+)(?=\s?" + _UNITS + r"(?!\w))")
# vế đầu của khoảng "1580.2–1700.4 mm" / "5.1–7.3%": đơn vị chỉ đứng sau vế cuối
_DEC_RANGE = re.compile(r"(?<![\w.,/])(-?\d+)\.(\d+)(?=\s?[–-]\s?[+-]?\d+(?:[.,]\d+)?\s?" + _UNITS + r"(?!\w))")
# cặp "125.7/125.2 mm" (v1.28.3): đơn vị chỉ đứng sau số thứ hai
_DEC_PAIR = re.compile(r"(?<![\w.,/])(-?\d+)\.(\d+)/(-?\d+)\.(\d+)(?=\s?" + _UNITS + r"(?!\w))")
# "2/69.6 mm" (v1.28.4): số nguyên trước dấu /, số thập phân sau
_INT_DEC_PAIR = re.compile(r"(?<![\w.,/])(-?\d+)/(\d+)\.(\d+)(?=\s?" + _UNITS + r"(?!\w))")
_KEYWORD = re.compile(r"\b(NDVI|NDMI|NDWI|EVI|AUC|chỉ số|mô hình:)(\s[^;:.\n]{0,60}?\d\.\d[^;:\n]{0,40})")
_DEC = re.compile(r"(?<![\w.,/])(-?\d+)\.(\d+)(?![\w.])")
_ISO_DAY = re.compile(r"(?<![\w/-])(\d{4})-(\d{2})-(\d{2})(?![\w-])")


def vi_text(s: str | None) -> str | None:
    """Số & ngày kiểu Việt trong MỘT câu hiển thị (xem đầu tệp). Gọi lại trên câu đã đổi không đổi thêm gì."""
    if not s:
        return s
    s = _DEC_PAIR.sub(r"\1,\2/\3,\4", s)
    s = _INT_DEC_PAIR.sub(r"\1/\2,\3", s)
    s = _DEC_RANGE.sub(r"\1,\2", s)
    s = _DEC_UNIT.sub(r"\1,\2", s)
    s = _KEYWORD.sub(lambda m: m.group(1) + _DEC.sub(r"\1,\2", m.group(2)), s)
    return _ISO_DAY.sub(lambda m: f"{int(m.group(3))}/{int(m.group(2))}/{m.group(1)}", s)


def vi_if(s: str | None) -> str | None:
    """vi_text khi yêu cầu đang ở tiếng Việt (reqlang), nguyên văn khi tiếng Anh."""
    from app.services import reqlang
    return vi_text(s) if reqlang.cur_lang() == "vi" else s


def alert_text(s: str | None) -> str | None:
    if not s:
        return s
    s = s.replace("((không tên))", "(chưa có tên)").replace("((unnamed))", "(unnamed)")
    return vi_if(_KM_VI.sub(r"\1\2,\3\4", s))


def alert_head(a) -> str | None:
    """Tiêu đề cảnh báo theo ngôn ngữ request: EN có bản tiếng Anh (headline_en) thì dùng, không thì tiếng Việt như cũ."""
    from app.services import reqlang
    en = getattr(a, "headline_en", None)
    return alert_text(en if en and reqlang.cur_lang() == "en" else a.headline)


def alert_rec(a) -> str:
    from app.services import reqlang
    en = getattr(a, "recommendation_en", None)
    return en if en and reqlang.cur_lang() == "en" else (a.recommendation or "")
