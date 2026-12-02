"""Micro dự phòng (services/asr.py + POST /api/asr): chỉ bật với nhà cung cấp có Whisper, giới hạn kích thước/loại/lượt,
gửi đúng multipart, không lưu gì. Không gọi mạng thật — urlopen được thay bằng máy chủ giả."""
from __future__ import annotations

import io
import json

import pytest
from fastapi.testclient import TestClient

CLIP = b"\x1aE\xdf\xa3" + b"\x00" * 4000          # đầu tệp webm + thân giả


@pytest.fixture
def groq(monkeypatch):
    monkeypatch.setenv("TERRATWIN_LLM_PROVIDER", "openai")
    monkeypatch.setenv("TERRATWIN_LLM_API_KEY", "gsk_test")
    monkeypatch.setenv("TERRATWIN_LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("TERRATWIN_LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.delenv("TERRATWIN_ASR", raising=False)
    monkeypatch.delenv("TERRATWIN_ASR_MODEL", raising=False)
    from app.services import asr
    asr._recent.clear()
    sent = []

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        sent.append(req)
        return _Resp(json.dumps({"text": "  Ruộng tôi có bị mặn không?  "}).encode())

    monkeypatch.setattr(asr.urllib.request, "urlopen", fake_urlopen)
    return asr, sent


def test_chi_bat_khi_nha_cung_cap_co_whisper(monkeypatch, groq):
    asr, _ = groq
    assert asr.model() == "whisper-large-v3-turbo"
    monkeypatch.setenv("TERRATWIN_ASR", "off")
    assert asr.available() is False
    monkeypatch.delenv("TERRATWIN_ASR")
    monkeypatch.setenv("TERRATWIN_LLM_BASE_URL", "https://api.deepseek.com/v1")      # không có /audio/transcriptions
    assert asr.available() is False
    monkeypatch.setenv("TERRATWIN_ASR_MODEL", "whisper-x")                            # đặt rõ thì dùng
    assert asr.model() == "whisper-x"
    monkeypatch.setenv("TERRATWIN_LLM_PROVIDER", "gemini")
    assert asr.available() is False


def test_gui_dung_multipart_va_tra_chu(groq):
    asr, sent = groq
    assert asr.transcribe(CLIP, "audio/webm;codecs=opus", "vi") == "Ruộng tôi có bị mặn không?"
    req = sent[0]
    assert req.full_url == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert req.get_header("Authorization") == "Bearer gsk_test" and req.get_header("User-agent").startswith("TerraTwin/")
    body = req.data
    for part in (b'name="model"\r\n\r\nwhisper-large-v3-turbo', b'name="language"\r\n\r\nvi', b'filename="clip.webm"',
                 b"Content-Type: audio/webm"):
        assert part in body
    assert CLIP in body


@pytest.mark.parametrize("audio,mime,code", [(CLIP, "image/png", 415), (b"x" * 50, "audio/webm", 413),
                                             (b"x" * (2 * 1024 * 1024 + 1), "audio/webm", 413)],
                         ids=["sai-loai", "qua-ngan", "qua-dai"])
def test_tu_choi_sai_loai_kich_thuoc(groq, audio, mime, code):
    asr, sent = groq
    with pytest.raises(asr.AsrError) as e:
        asr.transcribe(audio, mime)
    assert e.value.status == code and not sent


def test_tran_chung_moi_phut(groq, monkeypatch):
    asr, _ = groq
    monkeypatch.setattr(asr, "GLOBAL_PER_MIN", 2)
    asr.transcribe(CLIP, "audio/mp4")
    asr.transcribe(CLIP, "audio/mp4")
    with pytest.raises(asr.AsrError) as e:
        asr.transcribe(CLIP, "audio/mp4")
    assert e.value.status == 429


def test_api_va_han_muc_theo_ip(groq, monkeypatch):
    from app.main import app
    from app.services import quota
    asr, sent = groq
    monkeypatch.setitem(quota.LIMITS, "asr", (2, 2, 3600))
    quota._HITS.pop("asr", None)
    with TestClient(app) as c:
        h = {"Content-Type": "audio/webm"}
        r = c.post("/api/asr?lang=vi", content=CLIP, headers=h)
        assert r.status_code == 200 and r.json()["text"] == "Ruộng tôi có bị mặn không?"
        assert c.post("/api/asr", content=CLIP, headers=h).status_code == 200
        r = c.post("/api/asr", content=CLIP, headers=h)
        assert r.status_code == 429 and "micro" in r.json()["detail"]        # hết lượt: chặn thật, không nuốt lỗi
        assert len(sent) == 2
        assert c.get("/api/health").json()["llm"]["asr"] is True


def test_api_tat_thi_503(monkeypatch):
    monkeypatch.setenv("TERRATWIN_LLM_PROVIDER", "off")
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/asr", content=CLIP, headers={"Content-Type": "audio/webm"}).status_code == 503
