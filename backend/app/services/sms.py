"""CẢNH BÁO QUA SMS (6/12/2026) — cho người vùng cao sóng yếu.

Zalo, Telegram, email, webhook đều cần mạng dữ liệu (3G/4G). SMS đi được khi sóng rất yếu, máy "cục gạch" cũng nhận được.
Cổng: eSMS.vn — POST https://rest.esms.vn/MainService.svc/json/SendMultipleMessage_V4_post_json/ (tài liệu
developers.esms.vn, đọc 6/12/2026): mọi trường là CHUỖI; thành công khi CodeResult == "100"; mã "99" trả {"error": …}
không có CodeResult. SmsType "8" = số cố định (không cần đăng ký thương hiệu); có TERRATWIN_ESMS_BRANDNAME thì dùng
SmsType "2" (CSKH) kèm Brandname đã đăng ký.

Biến môi trường (chủ dự án tự đặt trên Render — khoá KHÔNG nằm trong mã):
  TERRATWIN_ESMS_API_KEY, TERRATWIN_ESMS_SECRET_KEY   bắt buộc
  TERRATWIN_ESMS_BRANDNAME                            tuỳ chọn (có → SmsType 2)
  TERRATWIN_SMS_SANDBOX=1                             thử: eSMS kiểm yêu cầu, không tính tiền
  TERRATWIN_SMS_DAILY_CAP                             số tin cảnh báo tối đa mỗi kênh mỗi ngày (mặc định 3)
CỔNG THỨ HAI, 0 ĐỒNG PHÍ TRUNG GIAN (6/12/2026, chủ dự án chỉ có chiếc Android đang dùng + SIM): app mã nguồn mở
"SMS Gateway for Android" (Apache-2.0, docs.sms-gate.app + client-go domain_messages.go, đọc 6/12/2026) biến điện thoại thành
trạm gửi — tin đi bằng SIM của máy, tiền theo gói cước SIM. Chế độ Cloud: POST https://api.sms-gate.app/3rdparty/v1/messages,
Basic auth bằng tên/mật khẩu app tự sinh, thân {"textMessage": {"text"}, "phoneNumbers": ["+84…"], "ttl": giây (≥ 5)}, nhận
→ 202. 202 = máy chủ cloud NHẬN, chưa phải điện thoại đã gửi — "ttl" để tin cũ tự huỷ chứ không gửi muộn khi máy tắt
(mã xác nhận 10 phút, cảnh báo 3 giờ).
  TERRATWIN_SMSGATE_USER, TERRATWIN_SMSGATE_PASSWORD   tên + mật khẩu hiện trong app (mục Cloud Server)
  TERRATWIN_SMS_TOTAL_DAILY_CAP                       trần TỔNG tin/ngày cả máy chủ; điện thoại cá nhân mặc định 50 vì nhà
                                                      mạng chặn/khoá SIM gửi dồn (docs: "Most carriers allow 30-200 SMS/hour")
Có cả hai → dùng eSMS (cổng doanh nghiệp). Chống lạm dụng: số phải XÁC MINH bằng mã gửi qua SMS trước khi nhận cảnh báo (không ai gửi được tới số người khác);
tối đa 3 mã/ngày/tài khoản; tin không dấu ≤ 160 ký tự = đúng MỘT tin (rẻ nhất, máy nào cũng đọc được).
"""
from __future__ import annotations

import base64
import json
import os
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone

URL = "https://rest.esms.vn/MainService.svc/json/SendMultipleMessage_V4_post_json/"
SMSGATE_URL = "https://api.sms-gate.app/3rdparty/v1/messages"
MAX_LEN = 160
ALERT_TTL_S = 3 * 3600
CODE_TTL_S = 600


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def provider() -> str | None:
    """"esms" (cổng doanh nghiệp, ưu tiên) · "android" (điện thoại làm trạm) · None (chưa cấu hình gì)."""
    if _env("TERRATWIN_ESMS_API_KEY") and _env("TERRATWIN_ESMS_SECRET_KEY"):
        return "esms"
    if _env("TERRATWIN_SMSGATE_USER") and _env("TERRATWIN_SMSGATE_PASSWORD"):
        return "android"
    return None


def configured() -> bool:
    return provider() is not None


def total_cap() -> int | None:
    """Trần tổng số tin/ngày của cả máy chủ (None = không trần). "0" = tắt trần."""
    raw = _env("TERRATWIN_SMS_TOTAL_DAILY_CAP")
    if raw:
        try:
            n = int(raw)
            return n if n > 0 else None
        except ValueError:
            pass
    return 50 if provider() == "android" else None


def daily_cap() -> int:
    try:
        return max(1, int(os.environ.get("TERRATWIN_SMS_DAILY_CAP", "3")))
    except ValueError:
        return 3


def to_ascii(text: str) -> str:
    """Bỏ dấu tiếng Việt (đ → d) và gom khoảng trắng — tin không dấu 160 ký tự/tin, tin có dấu chỉ 70."""
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    for a, b in (("—", "-"), ("–", "-"), ("→", "->"), ("≥", ">="), ("≤", "<="), ("°", " do"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = "".join(c if 32 <= ord(c) < 127 else " " for c in s)
    return " ".join(s.split())


def fit(text: str) -> str:
    s = to_ascii(text)
    return s if len(s) <= MAX_LEN else s[:MAX_LEN - 1].rstrip() + "."


def local_phone(normalized_84: str) -> str:
    """84xxxxxxxxx (dạng lưu, chung với Zalo) → 0xxxxxxxxx."""
    d = "".join(c for c in normalized_84 if c.isdigit())
    return "0" + d[2:] if d.startswith("84") else d


def compose_alert(alerts: list[dict]) -> str:
    top = max(alerts, key=lambda a: 1 if a.get("risk_level") == "danger" else 0)
    lv = "NGUY HIEM" if top.get("risk_level") == "danger" else "CANH BAO"
    more = f" (+{len(alerts) - 1} canh bao khac)" if len(alerts) > 1 else ""
    return fit(f"TerraTwin {lv}: {top.get('headline', '')}{more}. Tranh chan doc, ven suoi; len cho cao. Khan cap goi 112.")


def compose_code(code: str) -> str:
    return fit(f"Ma xac nhan TerraTwin: {code}. Het han sau 10 phut. Khong dua ma nay cho ai.")


def send(phone_84: str, text: str, request_id: str | None = None, ttl_s: int = ALERT_TTL_S) -> str | None:
    """Gửi MỘT tin. None = cổng nhận; chuỗi = lỗi. Không bao giờ ném lỗi, không ghi khoá/mật khẩu ra log."""
    p = provider()
    if p is None:
        return ("Chưa cấu hình cổng SMS — đặt TERRATWIN_ESMS_API_KEY + TERRATWIN_ESMS_SECRET_KEY (eSMS.vn) hoặc "
                "TERRATWIN_SMSGATE_USER + TERRATWIN_SMSGATE_PASSWORD (điện thoại Android làm trạm).")
    cap = total_cap()
    if cap is not None and not take_quota("total", cap):
        return f"Đã gửi đủ {cap} tin SMS hôm nay trên toàn máy chủ — chặn để SIM không bị nhà mạng khoá vì nghi tin rác."
    if p == "android":
        return _send_android(phone_84, text, ttl_s)
    return _send_esms(phone_84, text, request_id)


def _send_esms(phone_84: str, text: str, request_id: str | None) -> str | None:
    brand = os.environ.get("TERRATWIN_ESMS_BRANDNAME", "").strip()
    body = {"ApiKey": os.environ["TERRATWIN_ESMS_API_KEY"].strip(), "SecretKey": os.environ["TERRATWIN_ESMS_SECRET_KEY"].strip(),
            "Phone": local_phone(phone_84), "Content": fit(text), "SmsType": "2" if brand else "8", "IsUnicode": "0",
            "Sandbox": "1" if os.environ.get("TERRATWIN_SMS_SANDBOX", "").strip() == "1" else "0"}
    if brand:
        body["Brandname"] = brand
    if request_id:
        body["RequestId"] = request_id[:50]
    try:
        req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "TerraTwin/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.loads(r.read().decode("utf-8") or "{}")
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        return f"Không gọi được cổng SMS: {type(e).__name__}"
    if str(res.get("CodeResult")) == "100":
        return None
    return f"Cổng SMS từ chối: {res.get('CodeResult') or '?'} {res.get('ErrorMessage') or res.get('error') or ''}".strip()


def _send_android(phone_84: str, text: str, ttl_s: int) -> str | None:
    digits = "".join(c for c in phone_84 if c.isdigit())
    auth = base64.b64encode(f"{_env('TERRATWIN_SMSGATE_USER')}:{_env('TERRATWIN_SMSGATE_PASSWORD')}".encode("utf-8")).decode("ascii")
    body = {"textMessage": {"text": fit(text)}, "phoneNumbers": ["+" + digits], "ttl": max(5, int(ttl_s))}
    try:
        req = urllib.request.Request(SMSGATE_URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Basic {auth}",
                                              "User-Agent": "TerraTwin/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            code = getattr(r, "status", 200)
            res = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read().decode("utf-8") or "{}")
            why = j.get("message") or j.get("error") or ""
        except (ValueError, OSError):
            why = ""
        hint = " — sai tên/mật khẩu trong app" if e.code == 401 else ""
        return f"Trạm SMS (điện thoại) từ chối: HTTP {e.code}{hint} {why}".strip()
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        return f"Không gọi được trạm SMS (điện thoại): {type(e).__name__}"
    if code not in (200, 201, 202):
        return f"Trạm SMS (điện thoại) trả HTTP {code}"
    if res.get("state") == "Failed":
        return f"Trạm SMS (điện thoại) báo gửi hỏng: {res.get('reason') or ''}".strip()
    return None


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def take_quota(bucket: str, limit: int) -> bool:
    """Đếm theo ngày trong bộ nhớ đệm bền: còn hạn mức thì trừ 1 và trả True."""
    from app.services import cache_store
    key = cache_store.make_key("sms-quota", bucket, _today())
    n = int((cache_store.get(key) or {}).get("n", 0))
    if n >= limit:
        return False
    cache_store.put(key, {"n": n + 1}, ttl_seconds=26 * 3600)
    return True


def send_alerts(channel_id: int, phone_84: str, alerts: list[dict]) -> str | None:
    if not take_quota(f"alert-{channel_id}", daily_cap()):
        return f"Đã gửi đủ {daily_cap()} tin SMS hôm nay cho kênh này — chặn để giữ chi phí; cảnh báo vẫn có trên ứng dụng."
    return send(phone_84, compose_alert(alerts), request_id=f"tt-{channel_id}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}")
