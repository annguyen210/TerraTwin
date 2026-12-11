"""LLM nội bộ (rà mã PR #88): TERRATWIN_LLM_PROVIDER=ollama dùng được không cần khoá, kể cả gốc URL là tên dịch vụ nội bộ;
nhà cung cấp openai-compatible khác (groq…) vẫn cần khoá."""
import pytest

from app.services import llm

ENV = ("TERRATWIN_LLM_PROVIDER", "TERRATWIN_LLM_API_KEY", "TERRATWIN_LLM_BASE_URL", "TERRATWIN_LLM_MODEL",
       "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_MODEL")


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)


def test_ollama_ten_dich_vu_noi_bo_khong_can_khoa(monkeypatch):
    monkeypatch.setenv("TERRATWIN_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("TERRATWIN_LLM_BASE_URL", "http://tt-terratwin-ollama:11434/v1/")
    monkeypatch.setenv("TERRATWIN_LLM_MODEL", "qwen2.5:7b-instruct")
    i = llm.info()
    assert i["available"] and i["provider"] == "openai" and i["base_url"] == "http://tt-terratwin-ollama:11434/v1"
    assert i["model"] == "qwen2.5:7b-instruct"


def test_ollama_mac_dinh_localhost(monkeypatch):
    monkeypatch.setenv("TERRATWIN_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("TERRATWIN_LLM_MODEL", "llama3.2")
    assert llm.info()["base_url"] == "http://localhost:11434/v1"


def test_groq_van_can_khoa(monkeypatch):
    monkeypatch.setenv("TERRATWIN_LLM_PROVIDER", "groq")
    monkeypatch.setenv("TERRATWIN_LLM_MODEL", "openai/gpt-oss-120b")
    assert not llm.info()["available"]
    monkeypatch.setenv("TERRATWIN_LLM_API_KEY", "gsk_test")
    i = llm.info()
    assert i["available"] and i["base_url"] == "https://api.groq.com/openai/v1"
