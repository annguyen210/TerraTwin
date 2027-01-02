"""v1.72.0 — nối Telegram một chạm: mã nối có chữ ký đúng tài khoản, hết hạn, không giả được; "/start <mã>" tạo kênh
telegram đúng chat_id, không trùng, tin rác được trả lời hướng dẫn. Không gọi Telegram thật (thay _api)."""
import pytest

from tests.test_account import _hdr, _register, client  # noqa: F401 — dùng chung fixture CSDL tạm


def test_ma_noi_dung_tai_khoan_het_han_va_khong_gia_duoc():
    from app.services import telegram_link as tg
    c = tg.make_code(42, now=1_000_000)
    assert len(c) <= 64 and all(ch.isalnum() or ch in "_-" for ch in c)   # giới hạn tham số start của Telegram
    assert tg.read_code(c, now=1_000_000 + 60) == 42
    assert tg.read_code(c, now=1_000_000 + tg.TTL_S + 1) is None           # hết hạn
    head, exp, sig = c.split("_")
    assert tg.read_code(f"u43_{exp}_{sig}", now=1_000_000) is None          # đổi id tài khoản → chữ ký sai
    assert tg.read_code("rac", now=0) is None and tg.read_code("", now=0) is None


def test_start_tao_kenh_telegram_va_khong_trung(client, monkeypatch):  # noqa: F811
    from app.services import telegram_link as tg
    from app import db as dbmod
    sent = []
    monkeypatch.setattr(tg, "_api", lambda method, body=None: sent.append((method, body)) or {"ok": True, "result": []})
    monkeypatch.setenv("TERRATWIN_TELEGRAM_TOKEN", "123:abc")
    tok = _register(client)
    with dbmod.SessionLocal() as s:
        uid = s.query(dbmod.User).filter_by(email="a@x.com").first().id
        code = tg.make_code(uid)
        ups = [{"update_id": 1, "message": {"text": f"/start {code}", "chat": {"id": 555}}},
               {"update_id": 2, "message": {"text": "/start", "chat": {"id": 777}}},          # không mã → hướng dẫn
               {"update_id": 3, "message": {"text": f"/start {code}", "chat": {"id": 555}}}]  # bấm lại → không trùng
        assert tg.process_updates(s, ups) == [uid, uid]
    chans = [c for c in client.get("/api/channels", headers=_hdr(tok)).json() if c["kind"] == "telegram"]
    assert len(chans) == 1 and chans[0]["target"] == "555" and chans[0]["enabled"] is True
    replies = [b for m, b in sent if m == "sendMessage"]
    assert any(b["chat_id"] == 555 and "Đã nối" in b["text"] for b in replies)
    assert any(b["chat_id"] == 777 and "Nối Telegram" in b["text"] for b in replies)


def test_claim_va_link_qua_api(client, monkeypatch):  # noqa: F811
    from app.services import telegram_link as tg
    monkeypatch.setenv("TERRATWIN_TELEGRAM_TOKEN", "123:abc")
    tok = _register(client)
    state = {"ups": []}

    def fake(method, body=None):
        if method == "getMe":
            return {"ok": True, "result": {"username": "terratwin_test_bot"}}
        if method == "getUpdates":
            ups, state["ups"] = state["ups"], []
            return {"ok": True, "result": ups}
        return {"ok": True, "result": {}}
    monkeypatch.setattr(tg, "_api", fake)
    tg._bot_cache.clear()
    r = client.get("/api/channels/telegram/link", headers=_hdr(tok)).json()
    assert r["url"].startswith("https://t.me/terratwin_test_bot?start=u") and r["bot"] == "terratwin_test_bot"
    assert client.post("/api/channels/telegram/claim", headers=_hdr(tok)).json()["linked"] is False
    code = r["url"].split("start=", 1)[1]
    state["ups"] = [{"update_id": 9, "message": {"text": f"/start {code}", "chat": {"id": 999}}}]
    r = client.post("/api/channels/telegram/claim", headers=_hdr(tok)).json()
    assert r["linked"] is True and r["channels"][0]["target"] == "999"


def test_chua_bat_telegram_thi_503(client, monkeypatch):  # noqa: F811
    monkeypatch.delenv("TERRATWIN_TELEGRAM_TOKEN", raising=False)
    tok = _register(client)
    assert client.get("/api/channels/telegram/link", headers=_hdr(tok)).status_code == 503
    assert client.post("/api/channels/telegram/claim", headers=_hdr(tok)).status_code == 503
