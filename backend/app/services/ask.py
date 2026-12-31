"""HỎI TERRATWIN — cửa vào kiểu AI (v1.65.0). Một ô, dán / gõ gì cũng được; TerraTwin trả lời bằng SỐ ĐO của đúng thửa khi có thửa,
còn không thì đưa thẳng tới đúng công cụ đã đo được — không để mô hình ngôn ngữ đoán.

Vì sao không "hỏi AI cho nhanh": AI nói chung chung; thửa CỦA BẠN ngập mấy mùa, sổ ghi thửa nằm đâu, tin rao chép tin nào thì phải ĐO.
Thứ tự (tất định, giải thích được, có bài kiểm):
  1. bảng toạ độ sổ đỏ (VN-2000, ≥ 3 cặp X–Y)         → "Sổ ghi thửa này ở đâu?"
  2. có toạ độ / link bản đồ + câu hỏi                 → trợ lý theo thửa (services/copilot.py: số đo thật, rào chắn bịa số)
  3. câu hỏi EUDR                                       → trợ lý EUDR có trích dẫn văn bản (services/eudr_assistant.py)
  4. chủ đề khác (thế chấp, quy hoạch, đặt cọc, giá…)   → công cụ đúng việc + một câu vì sao
  5. hỏi về ngập / mặn / canh đất mà CHƯA có thửa        → mời chọn đúng thửa (không trả lời bằng một điểm giữa huyện)
Mọi câu đi qua rào chắn đầu vào (che số điện thoại / CCCD / email, bỏ câu chèn lệnh) trước khi tới bất cứ đâu.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from app.services.reqlang import tr

_COORD = re.compile(r"(-?\d{1,2}\.\d{3,})\s*[,;\s]\s*(-?\d{2,3}\.\d{3,})")
# Link Google Maps: GHIM (!3d…!4d…) đứng trước tham số q=/ll=/query=, rồi mới tới tâm khung nhìn (@lat,lon) — cùng thứ tự với bộ đọc
# link ở trang đầu; khung nhìn có thể cách chỗ ghim vài km (rà mã PR #163)
_PIN = re.compile(r"!3d(-?\d{1,2}\.\d+)!4d(-?\d{2,3}\.\d+)")
_PARAM = re.compile(r"[?&](?:q|ll|query|destination|center)=(?:loc:)?\s*(-?\d{1,2}\.\d+)\s*,\s*(-?\d{2,3}\.\d+)")
_VIEW = re.compile(r"@(-?\d{1,2}\.\d+),(-?\d{2,3}\.\d+)")


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def find_coord(text: str) -> tuple[float, float] | None:
    t = unquote(unquote(text or "")).replace("+", " ")
    for rx in (_PIN, _PARAM, _VIEW):
        for m in rx.finditer(t):
            lat, lon = float(m.group(1)), float(m.group(2))
            if 8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5:
                return lat, lon
    for m in _COORD.finditer(t):
        a, b = float(m.group(1)), float(m.group(2))
        for lat, lon in ((a, b), (b, a)):
            if 8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.5:
                return lat, lon
    return None


# Bảng chủ đề (mã, từ khoá đã bỏ dấu, đường dẫn, tiêu đề vi/en, vì sao vi/en) — thứ tự = ưu tiên khi nhiều chủ đề cùng khớp. Nằm ở
# data/ask_topics.json, DÙNG CHUNG với trình duyệt (frontend/lib/askTopics.json): máy chủ tạm ngừng thì trang đầu vẫn chỉ đúng công cụ.
# Từ khoá EUDR: chỉ chắc là EUDR khi nói thẳng (EUDR, phá rừng, DDS, TRACES) hoặc nông sản EUDR + xuất khẩu / EU — "giá cà phê hôm
# nay" không phải câu hỏi luật (rà mã PR #163).
_TABLE = json.loads((Path(__file__).resolve().parents[2] / "data" / "ask_topics.json").read_text(encoding="utf-8"))
TOPICS: list[tuple[str, tuple[str, ...], str, tuple[str, str], tuple[str, str]]] = [
    (t["code"], tuple(t["keys"]), t["href"], tuple(t["title"]), tuple(t["why"])) for t in _TABLE["topics"]]
_EUDR = tuple(_TABLE["eudr"])
_EUDR_CROP = tuple(_TABLE["eudr_crop"])
_EUDR_MARKET = tuple(_TABLE["eudr_market"])


def topics(text: str) -> list[str]:
    # khớp NGUYÊN TỪ (không khớp chuỗi con): "luật" gấp thành "luat" không được khớp "lua", "trung tâm" không khớp vùng trũng
    f = " " + re.sub(r"[^a-z0-9]+", " ", fold(text)) + " "
    return [code for code, keys, *_ in TOPICS if any(f" {k.strip()} " in f for k in keys)]


def ask(text: str, lat: float | None = None, lon: float | None = None, before_llm=None) -> dict:
    """before_llm: gọi ngay TRƯỚC khi trợ lý theo thửa / trợ lý EUDR chạy (route dùng để tính hạn mức — chỉ nhánh có thể gọi mô hình)."""
    from app.services import ai_guard, vn2000
    raw = (text or "")[:4000]
    if len(vn2000.parse_points(raw)) >= 3:
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        if len(vn2000.parse_points(raw)) >= len(lines) * 0.5:
            return {"kind": "so_do_coords", "next": "/so-do#toa-do",
                    "say": tr("Đây là bảng toạ độ góc thửa trên sổ đỏ — mở “Sổ ghi thửa này ở đâu?” để xem thửa thật sự nằm đâu.",
                              "This is a certificate corner-coordinate table — open “Where does the certificate put this plot?”.")}
    q, scr = ai_guard.screen(raw)
    if not q.strip():
        return {"kind": "refused", "say": tr("TerraTwin chỉ trả lời về đất đai và số đo của thửa — hỏi lại nhé.",
                                              "TerraTwin only answers about land and plot measurements — please ask again.")}
    where = (lat, lon) if lat is not None and lon is not None else find_coord(raw)
    tops = topics(q)
    tools = [{"code": c, "href": h, "title": tr(*ti), "why": tr(*wy)} for c, _k, h, ti, wy in TOPICS if c in tops][:3]
    if where:
        from app.schemas import Location
        from app.services import copilot
        if before_llm:
            before_llm()
        a = copilot.answer(q, Location(lat=where[0], lon=where[1]))
        return {"kind": "plot_answer", "lat": where[0], "lon": where[1], "answer": a.answer, "llm": a.llm,
                "used_modules": a.used_modules, "tools": tools, "pii_masked": scr.get("pii", 0) > 0}
    f = " " + re.sub(r"[^a-z0-9]+", " ", fold(q)) + " "          # khớp nguyên từ ("nhiều?" không chứa "eu")
    has = lambda keys: any(f" {k} " in f for k in keys)  # noqa: E731
    if has(_EUDR) or (has(_EUDR_CROP) and has(_EUDR_MARKET)):
        from app.services import eudr_assistant
        if before_llm:                                   # trợ lý EUDR cũng có thể gọi mô hình ngôn ngữ → cùng hạn mức
            before_llm()
        r = eudr_assistant.ask(q)
        return {"kind": "eudr_answer", "answer": r.get("answer"), "citations": r.get("citations") or r.get("sources") or [],
                "tools": [{"code": "eudr", "href": "/eudr", "title": tr("Hồ sơ vườn chuẩn EUDR", "EUDR garden record"),
                           "why": tr("Lấy ranh vườn, sàng lọc phá rừng sau 31/12/2020, phát hành hồ sơ ký số.",
                                     "Map the garden, screen deforestation after 31/12/2020, issue a signed record.")}] + tools}
    if tools:
        needs_plot = any(t["code"] in ("flood", "watch", "farm") for t in tools)
        return {"kind": "tools", "tools": tools, "needs_plot": needs_plot,
                "say": (tr("Câu này cần ĐÚNG thửa để trả lời bằng số đo — dán toạ độ hoặc link Google Maps cùng câu hỏi, hoặc chọn công cụ dưới đây.",
                           "This needs the EXACT plot to answer with measurements — paste coordinates or a maps link with the question, or pick a tool below.")
                        if needs_plot else
                        tr("Việc này TerraTwin làm bằng công cụ dưới đây:", "TerraTwin handles this with the tool below:"))}
    return {"kind": "unknown", "tools": [],
            "say": tr("TerraTwin trả lời bằng số đo của ĐÚNG mảnh đất: ngập mấy mùa, sổ ghi thửa nằm đâu, tin rao thật hay chép, đất có đổi khác "
                      "không, EUDR. Dán toạ độ / link Google Maps / tin rao / bảng toạ độ sổ đỏ, hoặc hỏi kèm vị trí thửa.",
                      "TerraTwin answers with measurements of the EXACT plot: flood seasons, where the certificate puts it, whether a listing "
                      "is true or copied, land change, EUDR. Paste coordinates / a maps link / a listing / the certificate's coordinates, or ask with the plot location.")}
