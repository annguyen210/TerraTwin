"""NHẬN GIỌNG NÓI DỰ PHÒNG bằng Whisper (2/12/2026, rà lại bản đồ công nghệ — mục "Whisper (ASR)").

Mặc định micro dùng nhận dạng NGAY TRONG TRÌNH DUYỆT (frontend/lib/speech.ts — không gửi âm thanh đi đâu). Nhưng trình duyệt
nhúng trong Zalo, Facebook, Messenger và Firefox KHÔNG có Web Speech API — mà nông hộ mở link TerraTwin chủ yếu từ Zalo. Ở đó nút
micro trước đây biến mất. Đường dự phòng: trình duyệt ghi một đoạn ngắn (≤ 20 s) → máy chủ chuyển cho Whisper của CÙNG nhà cung
cấp LLM đang dùng (Groq: whisper-large-v3-turbo, gói miễn phí) → trả chữ. Không lưu âm thanh, không lưu chữ.

Bật khi: nhà cung cấp LLM chuẩn OpenAI có endpoint /audio/transcriptions (Groq, OpenAI) hoặc đặt TERRATWIN_ASR_MODEL;
TERRATWIN_ASR=off tắt riêng phần này. Trang /privacy ghi rõ (nhà cung cấp lấy từ llm.vendor()).
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from urllib.parse import urlparse

from app.services import llm

MAX_BYTES = 2 * 1024 * 1024            # ~20 s opus chỉ ~100 KB; m4a của iPhone ~300 KB — 2 MB là trần an toàn
TIMEOUT = 30
# Groq miễn phí: 20 lượt/phút cho whisper. Giữ 18 cho cả máy chủ (mọi người dùng cộng lại) để không ăn vào hạn mức trợ lý.
GLOBAL_PER_MIN = int(os.environ.get("TERRATWIN_ASR_PER_MIN", "18"))
_DEFAULT = {"api.groq.com": "whisper-large-v3-turbo", "api.openai.com": "whisper-1"}
_recent: deque[float] = deque()
_lock = threading.Lock()


class AsrError(Exception):
    def __init__(self, status: int, vi: str, en: str):
        super().__init__(vi)
        self.status, self.vi, self.en = status, vi, en


def model() -> str | None:
    if (os.environ.get("TERRATWIN_ASR") or "on").strip().lower() in ("off", "0", "false", "no", "tat", "tắt"):
        return None
    provider, key, base, _ = llm._detect()
    if provider != "openai" or not key or not base:
        return None
    return (os.environ.get("TERRATWIN_ASR_MODEL") or "").strip() or _DEFAULT.get(urlparse(base).hostname or "")


def available() -> bool:
    return model() is not None


def _take_global() -> bool:
    now = time.monotonic()
    with _lock:
        while _recent and now - _recent[0] > 60:
            _recent.popleft()
        if len(_recent) >= GLOBAL_PER_MIN:
            return False
        _recent.append(now)
        return True


def _multipart(fields: dict[str, str], audio: bytes, mime: str) -> tuple[bytes, str]:
    b = "----tt" + secrets.token_hex(12)
    ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav",
           "audio/x-wav": "wav", "audio/aac": "aac"}.get(mime, "webm")
    out = bytearray()
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    out += f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="clip.{ext}"\r\nContent-Type: {mime}\r\n\r\n'.encode()
    out += audio + f"\r\n--{b}--\r\n".encode()
    return bytes(out), b


def transcribe(audio: bytes, mime: str, lang: str = "vi") -> str:
    m = model()
    if m is None:
        raise AsrError(503, "Máy chủ chưa bật nhận giọng nói dự phòng.", "Server-side speech recognition is not enabled.")
    mime = (mime or "").split(";")[0].strip().lower()
    if not mime.startswith("audio/") and mime != "video/webm":      # Chrome đôi khi gắn video/webm cho bản ghi chỉ có tiếng
        raise AsrError(415, "Chỉ nhận tệp âm thanh.", "Audio files only.")
    if not 200 <= len(audio) <= MAX_BYTES:
        raise AsrError(413, "Đoạn ghi quá ngắn hoặc quá dài (tối đa khoảng 20 giây).",
                       "Recording too short or too long (about 20 seconds max).")
    if not _take_global():
        raise AsrError(429, "Đang nhiều người dùng micro — thử lại sau ít giây, hoặc gõ câu hỏi.",
                       "Voice input is busy — try again in a few seconds, or type your question.")
    _, key, base, _ = llm._detect()
    body, boundary = _multipart({"model": m, "language": "en" if lang == "en" else "vi", "response_format": "json",
                                 "temperature": "0"}, audio, "audio/webm" if mime == "video/webm" else mime)
    req = urllib.request.Request(base.rstrip("/") + "/audio/transcriptions", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {key}", "User-Agent": llm.UA,
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            text = (json.loads(r.read().decode("utf-8")).get("text") or "").strip()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise AsrError(429, "Nhà cung cấp nhận giọng nói đang giới hạn lượt — thử lại sau ít giây.",
                           "The speech provider is rate-limiting — try again shortly.") from None
        raise AsrError(502, f"Không chuyển được giọng nói thành chữ (HTTP {e.code}).",
                       f"Could not transcribe (HTTP {e.code}).") from None
    except Exception as e:  # noqa: BLE001
        raise AsrError(502, "Không chuyển được giọng nói thành chữ — thử lại hoặc gõ câu hỏi.",
                       "Could not transcribe — try again or type your question.") from e
    return text[:1000]
