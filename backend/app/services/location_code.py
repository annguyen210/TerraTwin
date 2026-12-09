"""MÃ ĐỊNH DANH ĐỊA ĐIỂM — Nghị định 326/2026/NĐ-CP (hiệu lực 1/9/2026): mỗi thửa đất, công trình có một mã riêng.

ĐÃ ĐỐI CHIẾU 8/12/2026 hai nguồn độc lập dẫn văn bản: VTC News (1/9/2026) và Luật sư Việt Nam (4/9/2026) — mã là "dãy số
tự nhiên gồm 12 chữ số", do Cơ sở dữ liệu định danh địa điểm (Bộ Công an quản lý) xác lập tự động; người dân tra trên VNeID.
Một vài bài viết nói mã "mã hoá toạ độ bằng GeoHash, gồm cả chữ và số" — SAI so với văn bản, nên TerraTwin:
  · chỉ nhận đúng 12 chữ số (bỏ dấu cách, chấm, gạch người dùng gõ kèm);
  · KHÔNG suy toạ độ từ mã và KHÔNG tự tra mã (chưa có cổng tra cứu công khai cho bên thứ ba);
  · luôn ghi rõ mã do NGƯỜI DÙNG KHAI, chưa đối chiếu Cơ sở dữ liệu định danh địa điểm.
Lợi ích: hồ sơ, danh mục ngân hàng, tệp CSV và OGC API mang cùng một khoá với hệ thống quốc gia → ghép dữ liệu không cần
dò theo tên hay toạ độ.
"""
from __future__ import annotations

import re

from app.services.reqlang import tr

_STRIP = re.compile(r"[\s.\-_/]+")
_DIGITS12 = re.compile(r"[0-9]{12}")          # chỉ chữ số ASCII — \d của Python nhận cả chữ số Ả Rập, Devanagari… (rà mã 9/12/2026)
DECLARED_NOTE_VI = ("Mã định danh địa điểm (Nghị định 326/2026/NĐ-CP) do người dùng khai — TerraTwin chưa đối chiếu Cơ sở dữ "
                    "liệu định danh địa điểm; tra lại trên VNeID trước khi dùng cho giao dịch.")
DECLARED_NOTE_EN = ("Location identifier (Decree 326/2026) declared by the user — not yet checked against the national location "
                    "identifier database; verify on VNeID before relying on it in a transaction.")


def normalize(raw: str | None) -> str:
    """'' nếu trống; 12 chữ số nếu hợp lệ; ném ValueError (lời Việt/Anh theo ngôn ngữ yêu cầu) nếu sai."""
    s = _STRIP.sub("", raw or "")
    if not s:
        return ""
    if not _DIGITS12.fullmatch(s):
        raise ValueError(tr("Mã định danh địa điểm phải đúng 12 chữ số (Nghị định 326/2026/NĐ-CP).",
                            "The location identifier must be exactly 12 digits (Decree 326/2026)."))
    return s


def grouped(code: str) -> str:
    """'012345678901' → '0123 4567 8901' — để Excel giữ nguyên là chữ (không mất số 0 đầu, không thành 1.23E+11); normalize()
    bỏ dấu cách khi đọc lại."""
    return " ".join(code[i:i + 4] for i in range(0, len(code), 4)) if code else ""


SOURCE = "user_declared"   # OGC / CSV: nguồn của mã — người dùng tự khai, chưa đối chiếu Cơ sở dữ liệu định danh địa điểm


def note() -> str:
    return tr(DECLARED_NOTE_VI, DECLARED_NOTE_EN)
