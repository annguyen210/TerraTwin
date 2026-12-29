"""GỌI WMS CỦA JRC (bản đồ rừng EU 2020 — jrc_gfc, rừng ẩm nhiệt đới — jrc_tmf) qua MỘT CẦU DAO chung (v1.62.0, 29/12/2026).

Lỗi thật: máy chủ của JRC tạm ngưng (mọi đường dẫn chuyển sang trang "temporary-unavailability-services"). Mỗi lượt sàng lọc EUDR
vẫn gọi hai bản đồ này, thử lại, chờ tới 45–60 s mỗi lần — E2E #397 và #403 trượt 2 bước EUDR (quá 180–240 s), người dùng chờ
lâu cho một nguồn chắc chắn hỏng. Nay:
  · bị CHUYỂN HƯỚNG khỏi máy chủ WMS (trang báo tạm ngưng) → nhận ra ngay, không thử lại;
  · hỏng (chuyển hướng / hết giờ / lỗi mạng) → cầu dao MỞ trong OPEN_S giây: mọi lượt gọi trả None tức thì; hết hạn thì thử lại;
  · WMS trả lỗi XML (vd ngoài vùng phủ) KHÔNG mở cầu dao — dịch vụ vẫn sống.
Bản đồ JRC chỉ là THAM CHIẾU trong sàng lọc (không phải phiếu của quy tắc) — thiếu thì giao diện ghi "chưa đọc được".
"""
from __future__ import annotations

import time
import urllib.parse
import urllib.request

HOST = "ies-ows.jrc.ec.europa.eu"
OPEN_S = 600.0
TIMEOUT = 25.0
_down_until = 0.0


def available() -> bool:
    return time.monotonic() >= _down_until


def trip() -> None:
    global _down_until
    _down_until = time.monotonic() + OPEN_S


def get_png(url: str, headers: dict, timeout: float = TIMEOUT, tries: int = 1) -> bytes | None:
    if not available():
        return None
    for _ in range(max(1, tries)):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                if (urllib.parse.urlsplit(r.geturl()).hostname or "") != HOST:
                    trip()                      # bị chuyển sang trang "tạm ngưng" của JRC — thử lại cũng vậy
                    return None
                if "image/png" not in (r.headers.get("Content-Type") or ""):
                    return None                 # lỗi WMS dạng XML: dịch vụ vẫn sống, không mở cầu dao
                return r.read()
        except Exception:  # noqa: BLE001 — hết giờ / lỗi mạng: thử lượt sau
            continue
    trip()
    return None
