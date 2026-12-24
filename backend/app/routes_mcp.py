"""MÁY CHỦ MCP (Model Context Protocol) — trợ lý AI của bên thứ ba gọi thẳng TerraTwin (2/12/2026, rà lại bản đồ công nghệ).

Vì sao: ngân hàng, bên mua nông sản, công ty bảo hiểm đang dựng trợ lý AI nội bộ (Claude, ChatGPT, Copilot…) để thẩm định.
MCP là chuẩn mở để trợ lý gọi công cụ bên ngoài — thêm một địa chỉ là trợ lý của họ tự kiểm được hồ sơ TerraTwin, kiểm
lời rao một thửa, xem lịch sử nước radar, KHÔNG cần ai viết mã tích hợp.

Phạm vi CỐ Ý hẹp:
  · CHỈ ĐỌC. Không phát hành hồ sơ, không lưu nội dung (kiểm tin rao qua MCP KHÔNG ghi dấu vân tay MinHash như trang web —
    trợ lý có thể dán hàng loạt văn bản không phải tin rao thật, ghi vào sẽ làm bẩn bộ phát hiện tin chép lại). Thứ duy nhất
    được ghi: một lượt đếm ẩn danh "hồ sơ đã được kiểm" (services/dossier_checks.py, 3/12/2026) khi trợ lý mở/kiểm hồ sơ.
  · Không cần đăng nhập — đúng như các trang công khai /h/…, /kiem; hồ sơ chỉ mở được khi biết mã (~60 bit).
  · Hạn mức như web: giới hạn tần suất theo IP (main.rate_limit) + lượt "screen" cho kiểm tin rao (enforce_quota).
  · Lịch sử nước chỉ đọc BỘ NHỚ ĐỆM (water_history.summary) — không khởi chạy việc đọc radar tốn hạn mức nguồn miễn phí.

Giao thức: Streamable HTTP, KHÔNG trạng thái (không phiên, không luồng SSE) — POST /mcp nhận một thông điệp JSON-RPC 2.0,
trả application/json; thông báo (không có id) → 202. GET /mcp → 405 (chuẩn cho phép khi máy chủ không mở luồng).
Origin: không có (máy chủ gọi máy chủ, như Claude.ai/ChatGPT) hoặc nằm trong danh sách cho phép — chặn trang lạ trong trình
duyệt gọi vào (chuẩn MCP yêu cầu kiểm Origin chống DNS rebinding).
"""
from __future__ import annotations

import json
import os
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session
from starlette.requests import ClientDisconnect

from app.services import reqlang
from app.db import get_session

router = APIRouter()

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
DEFAULT_VERSION = "2025-06-18"
from app.version import APP_VERSION  # noqa: E402

SERVER_INFO = {"name": "terratwin", "title": "TerraTwin — sự thật về một mảnh đất", "version": APP_VERSION}
INSTRUCTIONS = (
    "TerraTwin đo một thửa đất ở Việt Nam bằng vệ tinh (radar Sentinel-1 từ 2017, độ cao, khoảng cách sông/biển) và phát "
    "hành hồ sơ đất số có chữ ký Ed25519 trong sổ công khai. Dùng get_dossier khi người dùng đưa mã hồ sơ (12 ký tự) hoặc "
    "link /h/…; check_listing khi họ dán tin rao bán đất kèm toạ độ; water_history khi hỏi thửa từng ngập chưa; "
    "price_reference khi hỏi đất ở đâu đó thường rao bao nhiêu tiền. Kết quả có "
    "sai số và giới hạn ghi trong từng trường — hãy nêu lại giới hạn, đừng nói chắc hơn dữ liệu."
)
_RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}
_LAT = {"type": "number", "minimum": 8.0, "maximum": 24.0, "description": "Vĩ độ (WGS84), trong Việt Nam"}
_LON = {"type": "number", "minimum": 102.0, "maximum": 110.0, "description": "Kinh độ (WGS84), trong Việt Nam"}
TOOLS: list[dict] = [
    {"name": "get_dossier", "title": "Tra hồ sơ đất số theo mã",
     "description": "Mở một hồ sơ đất số TerraTwin theo mã 12 ký tự (hoặc link https://…/h/MÃ): nội dung đã ký, kết quả "
                    "bốn phép kiểm (mã băm, chữ ký Ed25519, vị trí trong chuỗi sổ, neo thời gian) và giám sát sau phát hành.",
     "inputSchema": {"type": "object", "properties": {"dossier_id": {"type": "string", "description": "Mã hồ sơ 12 ký tự (vd 7kq2m9xw4tja) hoặc link /h/…"}},
                     "required": ["dossier_id"], "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": False}},
    {"name": "verify_dossier_document", "title": "Kiểm một tệp hồ sơ (JSON)",
     "description": "Kiểm một tệp hồ sơ JSON ai đó gửi: nội dung có băm ra đúng mã băm của hồ sơ cùng mã trong SỔ ĐĂNG KÝ không "
                    "(không tin mã băm tự khai trong tệp), và hồ sơ trong sổ có qua đủ bốn phép kiểm không.",
     "inputSchema": {"type": "object", "properties": {"document": {"type": "object", "description": "Nội dung tệp hồ sơ .json"}},
                     "required": ["document"], "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": False}},
    {"name": "check_listing", "title": "Kiểm lời rao bán đất với số đo của thửa",
     "description": "Tách từng câu khẳng định trong tin rao (\"cao ráo\", \"không bao giờ ngập\", \"cách sông 2 km\"…) và đặt cạnh "
                    "số đo của đúng thửa: Khớp / Mâu thuẫn / Không đủ dữ liệu, kèm số đo, ngày và nguồn. Không lưu nội dung.",
     "inputSchema": {"type": "object", "properties": {
                        "text": {"type": "string", "minLength": 3, "maxLength": 5000, "description": "Nội dung tin rao"},
                        "lat": _LAT, "lon": _LON},
                     "required": ["text", "lat", "lon"], "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": True}},
    {"name": "water_history", "title": "Lịch sử nước radar của một thửa",
     "description": "Số đợt radar Sentinel-1 thấy nước trên thửa từ 2017, từng đợt (ngày, mức phủ thửa), trong hay ngoài mùa lũ. "
                    "Chỉ đọc kết quả đã có: cached=false nghĩa là chưa ai mở thửa này trên terratwin-web.vercel.app — "
                    "mở thửa ở đó để radar đọc (vài phút), không suy ra 'không ngập'.",
     "inputSchema": {"type": "object", "properties": {"lat": _LAT, "lon": _LON}, "required": ["lat", "lon"],
                     "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": False}},
    # 9/12/2026 (v1.1): hai công cụ mới cho ngân hàng / bảo hiểm / hợp tác xã — cùng nguyên tắc chỉ đọc bộ nhớ đệm.
    {"name": "rice_calendar", "title": "Lịch vụ lúa đo bằng radar",
     "description": "Các lần cho nước đầu vụ radar thấy trên một thửa ruộng mỗi năm từ 2017 (cho hồ sơ MRV đề án 1 triệu ha lúa). "
                    "CẬN DƯỚI: ảnh 6–12 ngày một lần nên có thể lọt đầu vụ; không kiểm được tưới ngập – khô xen kẽ giữa vụ. "
                    "Chỉ đọc kết quả đã có (cached=false: mở thửa trên terratwin-web.vercel.app để radar đọc).",
     "inputSchema": {"type": "object", "properties": {"lat": _LAT, "lon": _LON}, "required": ["lat", "lon"],
                     "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": False}},
    {"name": "price_reference", "title": "Giá rao đất quanh một điểm",
     "description": "Giá RAO đất (người bán tự đặt, tin đăng 6–9/2025) quanh một điểm: trung vị và khoảng giữa 25–75% giá/m² của "
                    "lô ≤ 1.000 m² và đất > 1.000 m² ở huyện (ranh 2020; chưa đủ 20 tin thì cả tỉnh). Có area_m2 thì trả thêm khoảng "
                    "giá tổng cho thửa cỡ đó. KHÔNG phải định giá hay giá giao dịch thật — nói rõ điều này khi trả lời.",
     "inputSchema": {"type": "object", "properties": {
                        "lat": _LAT, "lon": _LON,
                        "area_m2": {"type": "number", "minimum": 10, "maximum": 10_000_000, "description": "Diện tích thửa (m²), tuỳ chọn, từ 10 m²"}},
                     "required": ["lat", "lon"], "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": False}},
    {"name": "flood_index_backtest", "title": "Thử ngược chỉ số ngập viễn thám (bảo hiểm)",
     "description": "Với một ngưỡng (mức nước phủ thửa 10/25/50%, số lần chụp tối thiểu, tháng bảo hiểm): bao nhiêu năm từ 2017 "
                    "radar chạm ngưỡng, khoảng tin cậy 95%, từng năm, và cảnh báo rủi ro cơ sở khi năm chạm ngưỡng trùng lần cho "
                    "nước đầu vụ (Nghị định 346/2026 về bảo hiểm chỉ số viễn thám). Chỉ số radar, chỉ đọc kết quả đã có. "
                    "Không phải tư vấn định phí.",
     "inputSchema": {"type": "object", "properties": {
                        "lat": _LAT, "lon": _LON,
                        "cover": {"type": "string", "enum": ["10", "25", "50"], "description": "Mức nước phủ thửa tối thiểu (%)"},
                        "min_scenes": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Số lần chụp tối thiểu của đợt"},
                        "months": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 12},
                                   "description": "Tháng bảo hiểm; bỏ trống = mùa lũ của chính điểm"},
                        "exclude_crop_starts": {"type": "boolean", "description": "Bỏ đợt trùng lần cho nước đầu vụ (ruộng lúa)"}},
                     "required": ["lat", "lon"], "additionalProperties": False},
     "annotations": {**_RO, "openWorldHint": False}},
]


class ToolError(Exception):
    """Lỗi do đầu vào/ dữ liệu — trả về trong kết quả công cụ (isError) để trợ lý đọc được và tự sửa."""


def _allowed_origin(origin: str | None) -> bool:
    if not origin:
        return True
    from app.main import _ORIGINS
    extra = {o.strip() for o in os.environ.get("TERRATWIN_MCP_ORIGINS", "https://claude.ai,https://chatgpt.com").split(",") if o.strip()}
    return "*" in _ORIGINS or origin in _ORIGINS or origin in extra


def _rpc(id_: Any, result: dict | None = None, error: dict | None = None) -> dict:
    out: dict = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        out["error"] = error
    else:
        out["result"] = result
    return out


def _dossier_id(raw: str) -> str:
    s = (raw or "").strip().rstrip("/")
    if "/h/" in s:
        s = s.split("/h/", 1)[1].split("?", 1)[0].split("#", 1)[0]
    return s.strip().lower()          # mã dùng chữ thường (dossier._ID_ALPHABET); người đọc qua điện thoại hay gõ hoa


def _call(name: str, args: dict, request: Request, db: Session) -> dict:
    if name == "get_dossier":
        from app.db import Dossier
        from app.routes_dossier import _payload
        did = _dossier_id(str(args.get("dossier_id") or ""))
        row = db.get(Dossier, did) if did else None
        if row is None:
            raise ToolError(reqlang.tr(f"Không có hồ sơ nào mang mã {did or '(trống)'}.", f"No dossier with ID {did or '(empty)'}."))
        from app.services import dossier_checks
        dossier_checks.record(db, row.id, request, "ai", owner_id=row.user_id)   # trợ lý AI của bên mua/ngân hàng kiểm
        out = _payload(db, row, None)
        out.pop("qr", None)          # ảnh QR base64 ~10 KB — vô ích với trợ lý, tốn ngữ cảnh
        out["checks"] = dossier_checks.summary(db, row.id)
        return out
    if name == "verify_dossier_document":
        from app.services import dossier
        doc = args.get("document")
        if not isinstance(doc, dict):
            raise ToolError(reqlang.tr("document phải là một đối tượng JSON (nội dung tệp hồ sơ).",
                                       "document must be a JSON object (the dossier file contents)."))
        out = dossier.verify_document(db, doc)
        from app.db import Dossier
        from app.services import dossier_checks
        row = db.get(Dossier, str(doc.get("id") or ""))
        if row is not None:
            dossier_checks.record(db, row.id, request, "ai", owner_id=row.user_id)
        return out
    lat, lon = args.get("lat"), args.get("lon")
    if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and 8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        raise ToolError(reqlang.tr("lat/lon phải là số, trong Việt Nam (vĩ độ 8–24, kinh độ 102–110).",
                                   "lat/lon must be numbers within Vietnam (lat 8–24, lon 102–110)."))
    if name == "check_listing":
        from app.routes_eudr import enforce_quota
        from app.services import listing_check
        text = str(args.get("text") or "")
        if not 3 <= len(text) <= 5000:
            raise ToolError(reqlang.tr("text dài 3–5000 ký tự.", "text must be 3–5000 characters."))
        enforce_quota("screen", request, None)
        return listing_check.check(text, float(lat), float(lon))
    if name == "water_history":
        from app.routes_water import gate
        from app.services import water_history
        if not gate()["passed"]:
            return {"enabled": False, "note": reqlang.tr("Lịch sử nước radar chưa bật (chưa qua cổng kiểm chứng).",
                                                         "Radar water history is not enabled (verification gate not passed).")}
        return {"enabled": True, **water_history.summary(float(lat), float(lon))}
    if name == "price_reference":
        from app.services import price_ref
        a = args.get("area_m2")
        if a is None:
            return price_ref.at(float(lat), float(lon))
        if type(a) not in (int, float) or not 10 <= a <= 10_000_000:
            raise ToolError(reqlang.tr("area_m2 là số 10–10.000.000 (m²).", "area_m2 must be a number 10–10,000,000 (m²)."))
        return {**price_ref.at(float(lat), float(lon)), "estimate": price_ref.estimate(float(lat), float(lon), float(a))}
    if name in ("rice_calendar", "flood_index_backtest"):
        from app.routes_water import gate
        from app.services import cache_store, flood_index, water_history
        if not gate()["passed"]:
            return {"enabled": False, "note": reqlang.tr("Lịch sử nước radar chưa bật (chưa qua cổng kiểm chứng).",
                                                         "Radar water history is not enabled (verification gate not passed).")}
        hit = cache_store.get(water_history.cache_key(float(lat), float(lon)))
        if hit is None:
            return {"enabled": True, "cached": False,
                    "note": reqlang.tr("Chưa ai mở thửa này — mở trên terratwin-web.vercel.app để radar đọc (vài phút), rồi hỏi lại.",
                                       "Nobody has opened this plot yet — open it on terratwin-web.vercel.app so radar reads it "
                                       "(a few minutes), then ask again.")}
        r = water_history._annotate(hit, float(lat), float(lon))
        if name == "rice_calendar":
            rc = r.get("rice_calendar")
            return {"enabled": True, "cached": True, "rice_calendar": rc,
                    **({} if rc else {"note": reqlang.tr("Khung đo không phải ruộng (WorldCover < 50% trồng trọt), hoặc radar không "
                                                         "nhìn thấy mặt nước ở đây — không có lịch vụ.",
                                                         "The frame is not cropland (WorldCover < 50%), or radar cannot see water "
                                                         "here — no crop calendar.")})}
        cover = str(args.get("cover") or "25")
        ms = args.get("months")
        # type(...) is int: bool là lớp con của int trong Python — [true] không được thành tháng 1 (rà mã 9/12/2026)
        if ms is not None and not (isinstance(ms, list) and all(type(m) is int and 1 <= m <= 12 for m in ms)):
            raise ToolError(reqlang.tr("months là danh sách số tháng 1–12.", "months must be a list of month numbers 1–12."))
        n = args.get("min_scenes", 1)
        if not (type(n) is int and 1 <= n <= 10):
            raise ToolError(reqlang.tr("min_scenes là số nguyên 1–10.", "min_scenes must be an integer 1–10."))
        ex = args.get("exclude_crop_starts", False)
        if type(ex) is not bool:
            raise ToolError(reqlang.tr("exclude_crop_starts là true hoặc false.", "exclude_crop_starts must be true or false."))
        out = flood_index.backtest(r, cover=cover, min_scenes=n, months=ms or None,
                                   exclude_crop_starts=ex)
        if not out.get("ok") and out.get("message") and not out.get("blind"):
            raise ToolError(out["message"])
        return {"enabled": True, "cached": True, **out}
    raise KeyError(name)


@router.get("/mcp")
def mcp_get() -> Response:
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("/mcp")
async def mcp(request: Request, lang: str = "vi", db: Session = Depends(get_session)):
    if not _allowed_origin(request.headers.get("origin")):
        return JSONResponse(status_code=403, content=_rpc(None, error={"code": -32000, "message": "Origin không được phép."}))
    reqlang.set_lang(lang)
    try:
        msg = json.loads(await request.body())
    except ClientDisconnect:                 # máy khách ngắt giữa chừng — không có ai để trả lời
        return Response(status_code=400)
    except (ValueError, UnicodeDecodeError):
        return JSONResponse(status_code=400, content=_rpc(None, error={"code": -32700, "message": "Parse error"}))
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        # Lô (mảng) đã bỏ khỏi chuẩn từ 2025-06-18; phản hồi từ máy khách (không có method) không áp dụng — máy chủ này không hỏi ngược.
        return JSONResponse(status_code=400, content=_rpc(None, error={"code": -32600, "message": "Invalid Request"}))
    method, params, id_ = msg["method"], msg.get("params") or {}, msg.get("id")
    if "id" not in msg:                      # thông báo (notifications/initialized, cancelled…) — không trả lời
        return Response(status_code=202)
    if method == "initialize":
        asked = str(params.get("protocolVersion") or "")
        return _rpc(id_, {"protocolVersion": asked if asked in PROTOCOL_VERSIONS else DEFAULT_VERSION,
                          "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
    if method == "ping":
        return _rpc(id_, {})
    if method == "tools/list":
        return _rpc(id_, {"tools": TOOLS})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in {t["name"] for t in TOOLS}:
            return _rpc(id_, error={"code": -32602, "message": f"Unknown tool: {name}"})
        if not isinstance(args, dict):
            return _rpc(id_, error={"code": -32602, "message": "arguments must be an object"})
        from fastapi import HTTPException
        try:
            # _call là mã ĐỒNG BỘ (CSDL, kiểm tin rao gọi nguồn dữ liệu ngoài) — chạy ở luồng phụ, không chặn vòng sự kiện
            # của máy chủ một tiến trình (Render free) trong lúc chờ mạng.
            out = await run_in_threadpool(_call, name, args, request, db)
        except ToolError as e:
            return _rpc(id_, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        except HTTPException as e:           # hết hạn mức (429), dữ liệu nguồn lỗi… — trả cho trợ lý đọc, không làm hỏng phiên
            return _rpc(id_, {"content": [{"type": "text", "text": f"{e.status_code}: {e.detail}"}], "isError": True})
        text = json.dumps(out, ensure_ascii=False, default=str)
        return _rpc(id_, {"content": [{"type": "text", "text": text}], "structuredContent": json.loads(text), "isError": False})
    return _rpc(id_, error={"code": -32601, "message": f"Method not found: {method}"})
