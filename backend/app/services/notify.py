"""U01 Action & Automation — đưa cảnh báo RA KHỎI phần mềm.

Một hệ thống cảnh báo thiên tai chỉ có giá trị nếu người cần biết thực sự nhận
được. Radar (C05) sinh cảnh báo; module này gửi chúng đi.

Bốn kênh, cả bốn đều chạy thật:
  zalo     — Zalo ZNS, gửi theo SỐ ĐIỆN THOẠI. Kênh của người Việt.
  telegram — Bot API, gửi theo chat_id. Chạy được ngay, không cần xét duyệt.
  webhook  — POST JSON tới URL của bạn, để nối vào hệ thống nội bộ.
  email    — API HTTPS Brevo/Resend hoặc SMTP (đặt TERRATWIN_BREVO_API_KEY / _RESEND_API_KEY / _SMTP_*).

VÌ SAO THÊM ZALO VÀ TELEGRAM — một phép đo phơi ra lỗ hổng chí mạng: radar chạy
đều 6 giờ một lần và đã sinh hàng trăm cảnh báo, nhưng KHÔNG cảnh báo nào có
đường tới điện thoại một người làm ruộng. Webhook là thứ của lập trình viên;
email không phải kênh của nông dân Việt Nam. Cả một hệ thống cảnh báo sớm dừng
lại ở đúng bước cuối cùng.

  · Zalo là kênh thật của thị trường này, nhưng OA/ZNS đòi giấy phép kinh doanh
    và duyệt mẫu tin — mất thời gian LỊCH, không phải thời gian làm.
  · Telegram vì thế được thêm cùng lúc: nó chạy được ngay hôm nay với một bot
    token miễn phí, không xét duyệt gì, nên tính năng cảnh báo đến tay người
    dùng không phải nằm chờ một hồ sơ hành chính.

NGUYÊN TẮC: gửi hỏng KHÔNG được làm hỏng việc quét. Mọi lỗi đều bắt lại và ghi
vào `last_error` của kênh để người dùng tự xem, thay vì làm sập cả lượt rà soát.

KHÔNG BAO GIỜ IM LẶNG GIẢ VỜ THÀNH CÔNG: kênh chưa cấu hình trả về câu báo lỗi
nói rõ thiếu biến môi trường nào. Một hệ thống cảnh báo báo "đã gửi" trong khi
không gửi gì là thứ nguy hiểm hơn hẳn một hệ thống không có cảnh báo.

BẢO MẬT: webhook chỉ cho phép http/https và CHẶN địa chỉ nội bộ — nếu không,
người dùng có thể biến máy chủ thành công cụ quét mạng nội bộ (SSRF).
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import os
import smtplib
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage

TIMEOUT = 10.0
_LEVEL_ORDER = {"safe": 0, "unknown": 0, "warning": 1, "danger": 2}


def level_at_least(level: str, minimum: str) -> bool:
    return _LEVEL_ORDER.get(level, 0) >= _LEVEL_ORDER.get(minimum, 1)


# ---------- Webhook ----------

def validate_webhook(url: str) -> str | None:
    """Trả thông báo lỗi nếu URL không an toàn, None nếu hợp lệ.

    Chặn địa chỉ nội bộ (loopback, link-local, private, metadata cloud) để máy
    chủ TerraTwin không bị dùng làm bàn đạp quét mạng nội bộ.
    """
    return _resolve_public(url)[0]


def _resolve_public(url: str) -> tuple[str | None, str | None]:
    """(lỗi, IP công khai đã kiểm). Gửi đi PHẢI dùng đúng IP này — xem send_webhook."""
    try:
        u = urllib.parse.urlparse(url)
    except ValueError:
        return "URL không hợp lệ.", None
    if u.scheme not in ("http", "https"):
        return "Chỉ chấp nhận http hoặc https.", None
    if not u.hostname:
        return "URL thiếu tên máy chủ.", None
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except socket.gaierror:
        return f"Không phân giải được tên miền '{u.hostname}'.", None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            return ("Địa chỉ nội bộ không được phép (chống lạm dụng máy chủ để "
                    "quét mạng riêng)."), None
    return None, infos[0][4][0]


class _PinnedHTTP(http.client.HTTPConnection):
    """Kết nối tới ĐÚNG IP đã kiểm, giữ tên miền cho Host/SNI. Chặn DNS rebinding."""
    def __init__(self, host, ip, **kw):
        super().__init__(host, **kw)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, **kw):
        super().__init__(host, **kw)
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def send_webhook(url: str, payload: dict) -> str | None:
    """Trả None nếu gửi được, hoặc chuỗi mô tả lỗi."""
    # CHỐNG SSRF ĐƯỜNG VÒNG (tự kiểm thử xâm nhập 4/10/2026): urllib tự đi theo chuyển hướng
    # 30x — máy chủ của kẻ xấu trả 302 tới 169.254.169.254 (metadata đám mây) hay 127.0.0.1
    # là lọt qua lớp kiểm địa chỉ; và tên miền có thể phân giải ra IP khác giữa lúc kiểm và
    # lúc gửi (DNS rebinding). Nay: kết nối thẳng tới IP ĐÃ KIỂM và KHÔNG theo chuyển hướng.
    err, ip = _resolve_public(url)
    if err:
        return err
    u = urllib.parse.urlparse(url)
    path = (u.path or "/") + (f"?{u.query}" if u.query else "")
    cls = _PinnedHTTPS if u.scheme == "https" else _PinnedHTTP
    try:
        conn = cls(u.hostname, ip, port=u.port, timeout=TIMEOUT)
        conn.request("POST", path, body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                     headers={"content-type": "application/json", "user-agent": "TerraTwin/1.0"})
        r = conn.getresponse()
        conn.close()
        if 200 <= r.status < 300:
            return None
        if 300 <= r.status < 400:
            return f"Máy chủ trả chuyển hướng {r.status} — không đi theo (chống SSRF)."
        return f"Máy chủ trả mã {r.status}."
    except Exception as e:
        return f"Không gửi được: {type(e).__name__}."


# ---------- Email (API HTTPS hoặc SMTP) ----------
# 27/10/2026: gửi lại thư xác thực trên production trả "SMTP lỗi: OSError" — Render gói miễn phí CHẶN cổng SMTP
# 25/465/587 từ 26/9/2025 (render.com/changelog). Thư chưa từng rời máy chủ, kể cả thư "quên mật khẩu". Nên thêm
# đường gửi qua API HTTPS (cổng 443, không bị chặn): đặt khoá nào thì dùng đường đó, ưu tiên Brevo > Resend > SMTP.
BREVO_API = "https://api.brevo.com/v3/smtp/email"
RESEND_API = "https://api.resend.com/emails"
_LAST_SEND: dict = {}        # lần gửi gần nhất (trong tiến trình) — /api/health báo thật, không chỉ "đã đặt biến"


def email_transport() -> str | None:
    if os.environ.get("TERRATWIN_BREVO_API_KEY"):
        return "brevo"
    if os.environ.get("TERRATWIN_RESEND_API_KEY"):
        return "resend"
    if os.environ.get("TERRATWIN_SMTP_HOST"):
        return "smtp"
    return None


def smtp_configured() -> bool:
    """Có đường gửi email nào chưa (API HTTPS hoặc SMTP). Giữ tên cũ vì giao diện và /api/health đọc nó."""
    return email_transport() is not None


def email_last_send() -> dict:
    return dict(_LAST_SEND)


_SMTP_PROBE: dict = {}       # {"at": monotonic, "error": str|None} — thử mở cổng, KHÔNG gửi thư


def smtp_probe(max_age: float = 600.0) -> str | None:
    """Mở thử kết nối TCP tới máy chủ SMTP (không gửi gì). Render khởi động lại liên tục nên _LAST_SEND hay trống —
    không thử thì health báo "gửi được" tới tận lần gửi hỏng đầu tiên. Trả None nếu mở được, hoặc lỗi."""
    import time
    if _SMTP_PROBE and time.monotonic() - _SMTP_PROBE["at"] < max_age:
        return _SMTP_PROBE["error"]
    host = os.environ.get("TERRATWIN_SMTP_HOST")
    port = int(os.environ.get("TERRATWIN_SMTP_PORT", "587"))
    try:
        socket.create_connection((host, port), timeout=3).close()
        err = None
    except OSError as e:
        err = (f"không mở được kết nối tới {host}:{port} ({type(e).__name__}) — Render gói miễn phí chặn cổng SMTP; "
               f"đặt TERRATWIN_BREVO_API_KEY để gửi qua HTTPS.")
    _SMTP_PROBE.update(at=time.monotonic(), error=err)
    return err


def _sender(default: str | None = None) -> str:
    return (os.environ.get("TERRATWIN_EMAIL_FROM") or default
            or os.environ.get("TERRATWIN_SMTP_FROM") or os.environ.get("TERRATWIN_SMTP_USER")
            or "terratwin@localhost")


def _post_json(url: str, body: dict, headers: dict, name: str) -> str | None:
    try:
        req = urllib.request.Request(
            url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"content-type": "application/json", "accept": "application/json", **headers})
        with urllib.request.urlopen(req, timeout=TIMEOUT):
            return None
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8") or "{}").get("message") or ""
        except Exception:
            detail = ""
        return f"{name} trả mã {e.code}" + (f": {detail[:200]}" if detail else ".")
    except Exception as e:
        return f"Không gửi được tới {name}: {type(e).__name__}."


def _send_brevo(to: str, subject: str, body: str) -> str | None:
    from email.utils import parseaddr
    name, addr = parseaddr(_sender())
    return _post_json(BREVO_API, {
        "sender": {"email": addr, "name": name or "TerraTwin"}, "to": [{"email": to}],
        "subject": subject, "textContent": body,
    }, {"api-key": os.environ["TERRATWIN_BREVO_API_KEY"]}, "Brevo")


def _send_resend(to: str, subject: str, body: str) -> str | None:
    # Resend chỉ cho gửi TỪ tên miền đã xác minh; chưa có thì dùng onboarding@resend.dev (chỉ tới email chủ tài khoản).
    return _post_json(RESEND_API, {
        "from": _sender("TerraTwin <onboarding@resend.dev>"),
        "to": [to], "subject": subject, "text": body,
    }, {"authorization": f"Bearer {os.environ['TERRATWIN_RESEND_API_KEY']}"}, "Resend")


def send_email(to: str, subject: str, body: str) -> str | None:
    t = email_transport()
    if t == "brevo":
        err = _send_brevo(to, subject, body)
    elif t == "resend":
        err = _send_resend(to, subject, body)
    elif t == "smtp":
        err = _send_smtp(to, subject, body)
    else:
        err = "Chưa cấu hình gửi email (đặt TERRATWIN_BREVO_API_KEY, TERRATWIN_RESEND_API_KEY hoặc TERRATWIN_SMTP_HOST)."
    _LAST_SEND.clear()
    _LAST_SEND.update(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), transport=t, error=err)
    return err


def _send_smtp(to: str, subject: str, body: str) -> str | None:
    host = os.environ.get("TERRATWIN_SMTP_HOST")
    port = int(os.environ.get("TERRATWIN_SMTP_PORT", "587"))
    user = os.environ.get("TERRATWIN_SMTP_USER")
    pw = os.environ.get("TERRATWIN_SMTP_PASSWORD")
    sender = os.environ.get("TERRATWIN_SMTP_FROM", user or "terratwin@localhost")

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, port, timeout=TIMEOUT) as s:
            if port != 25:
                try:
                    s.starttls()
                except smtplib.SMTPException:
                    pass          # máy chủ không hỗ trợ TLS — vẫn thử gửi
            if user and pw:
                s.login(user, pw)
            s.send_message(msg)
        return None
    except smtplib.SMTPException as e:
        return f"SMTP lỗi: {type(e).__name__}."
    except OSError as e:
        # Không mở nổi kết nối (OSError/timeout) — trên Render gói miễn phí là do cổng SMTP bị chặn.
        return (f"SMTP lỗi: {type(e).__name__} — không kết nối được {host}:{port}; nếu chạy trên Render gói miễn "
                f"phí thì cổng SMTP bị chặn, đặt TERRATWIN_BREVO_API_KEY để gửi qua HTTPS.")
    except Exception as e:
        return f"SMTP lỗi: {type(e).__name__}."


# ---------- Zalo (ZNS — gửi theo số điện thoại) ----------

ZALO_ZNS = "https://business.openapi.zalo.me/message/template"
_ZNS_MAX = 400          # trần một tham số ZNS; cắt trước để Zalo khỏi từ chối


def zalo_configured() -> bool:
    return bool(os.environ.get("TERRATWIN_ZALO_TOKEN")
                and os.environ.get("TERRATWIN_ZALO_TEMPLATE_ID"))


def normalize_phone(raw: str) -> str | None:
    """Số điện thoại Việt Nam về dạng 84xxxxxxxxx mà ZNS đòi hỏi.

    Nhận mọi cách người ta thật sự gõ: "0912 345 678", "+84912345678",
    "84912345678". Trả None nếu không phải số di động Việt Nam hợp lệ — thà từ
    chối lúc tạo kênh còn hơn im lặng không gửi được về sau.
    """
    d = "".join(c for c in (raw or "") if c.isdigit())
    if d.startswith("84"):
        d = d[2:]
    elif d.startswith("0"):
        d = d[1:]
    # Di động Việt Nam sau khi bỏ số 0 đầu: 9 chữ số, bắt đầu bằng 3/5/7/8/9.
    if len(d) != 9 or d[0] not in "35789":
        return None
    return "84" + d


def send_zalo(phone: str, text: str) -> str | None:
    """Gửi một tin ZNS. Trả None nếu gửi được, hoặc chuỗi mô tả lỗi."""
    token = os.environ.get("TERRATWIN_ZALO_TOKEN")
    template = os.environ.get("TERRATWIN_ZALO_TEMPLATE_ID")
    if not token or not template:
        return ("Chưa cấu hình Zalo — đặt TERRATWIN_ZALO_TOKEN và "
                "TERRATWIN_ZALO_TEMPLATE_ID trong .env. "
                "(OA/ZNS cần giấy phép kinh doanh và duyệt mẫu tin.)")
    num = normalize_phone(phone)
    if not num:
        return f"Số điện thoại không hợp lệ: {phone!r}."

    # ZNS chỉ gửi được nội dung đã điền vào MẪU TIN đã duyệt trước; không thể
    # gửi văn bản tự do. Tên tham số phải khớp mẫu bạn đăng ký với Zalo —
    # TERRATWIN_ZALO_PARAM đổi được mà không phải sửa mã.
    key = os.environ.get("TERRATWIN_ZALO_PARAM", "content")
    body = {"phone": num, "template_id": template,
            "template_data": {key: text[:_ZNS_MAX]}}
    try:
        req = urllib.request.Request(
            ZALO_ZNS, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"content-type": "application/json", "access_token": token})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return f"Zalo trả mã {e.code}."
    except Exception as e:
        return f"Không gửi được tới Zalo: {type(e).__name__}."
    # Zalo trả HTTP 200 kèm mã lỗi TRONG thân tin. Không đọc `error` ở đây thì
    # mọi lần gửi hỏng đều bị ghi nhận là thành công.
    if int(data.get("error", 0) or 0) != 0:
        return f"Zalo báo lỗi {data.get('error')}: {data.get('message')}"
    return None


# ---------- Telegram (chạy được ngay, không cần xét duyệt) ----------

def telegram_configured() -> bool:
    return bool(os.environ.get("TERRATWIN_TELEGRAM_TOKEN"))


def send_telegram(chat_id: str, text: str) -> str | None:
    token = os.environ.get("TERRATWIN_TELEGRAM_TOKEN")
    if not token:
        return ("Chưa cấu hình Telegram — tạo bot với @BotFather rồi đặt "
                "TERRATWIN_TELEGRAM_TOKEN trong .env.")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = {"chat_id": str(chat_id).strip(), "text": text[:4000],
            "disable_web_page_preview": False}
    try:
        req = urllib.request.Request(
            url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return f"Telegram trả mã {e.code}."
    except Exception as e:
        return f"Không gửi được tới Telegram: {type(e).__name__}."
    if not data.get("ok"):
        return f"Telegram báo lỗi: {data.get('description')}"
    return None


# ---------- ntfy (18/10/2026) — đẩy thông báo về điện thoại MIỄN PHÍ, không cần tài khoản, không cần duyệt ----------
# Zalo ZNS đòi giấy phép kinh doanh; Telegram cần chủ máy chủ tạo bot. ntfy (mã nguồn mở, ntfy.sh) chỉ cần người dùng cài
# app ntfy và đăng ký một CHỦ ĐỀ. Chủ đề ntfy.sh là CÔNG KHAI — ai biết tên là đọc được — nên bắt tên dài, khó đoán.
NTFY_TOPIC_RE = r"^[A-Za-z0-9_-]{16,64}$"


def ntfy_url(target: str) -> tuple[str | None, str | None]:
    """(url, lỗi). Nhận tên chủ đề (gửi qua TERRATWIN_NTFY_SERVER, mặc định https://ntfy.sh) hoặc URL https đầy đủ tới
    chủ đề trên máy chủ ntfy tự dựng (kiểm như webhook để không gọi vào mạng nội bộ)."""
    import re
    t = (target or "").strip()
    if t.startswith("https://"):
        err = validate_webhook(t)
        if err:
            return None, err
        topic = t.rstrip("/").rsplit("/", 1)[-1]
        if not re.match(NTFY_TOPIC_RE, topic):
            return None, "Tên chủ đề ntfy phải dài 16–64 ký tự (chữ, số, - hoặc _) — chủ đề là công khai, tên ngắn dễ bị đoán."
        return t, None
    if not re.match(NTFY_TOPIC_RE, t):
        return None, "Tên chủ đề ntfy phải dài 16–64 ký tự (chữ, số, - hoặc _) — chủ đề là công khai, tên ngắn dễ bị đoán."
    server = os.environ.get("TERRATWIN_NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    return f"{server}/{t}", None


def send_ntfy(target: str, title: str, text: str, click: str | None = None, priority: int = 4) -> str | None:
    """POST nội dung tới chủ đề ntfy. Tiêu đề và đường dẫn bấm-vào gửi qua tham số URL (header HTTP không mang được
    tiếng Việt có dấu)."""
    import urllib.parse
    url, err = ntfy_url(target)
    if err:
        return err
    q = urllib.parse.urlencode({"title": title[:200], "priority": str(priority), "tags": "warning",
                                **({"click": click} if click else {})})
    try:
        req = urllib.request.Request(f"{url}?{q}", data=text[:4000].encode("utf-8"), method="POST",
                                     headers={"Content-Type": "text/plain; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            if r.status >= 300:
                return f"ntfy trả mã {r.status}."
    except urllib.error.HTTPError as e:
        return f"ntfy trả mã {e.code}."
    except Exception as e:
        return f"Không gửi được tới ntfy: {type(e).__name__}."
    return None


def channel_status() -> dict:
    """Kênh nào đã sẵn sàng gửi thật — để giao diện nói thẳng thay vì để người
    dùng tạo một kênh rồi mới phát hiện nó chưa bao giờ gửi được."""
    return {
        "zalo": zalo_configured(),
        "telegram": telegram_configured(),
        "email": smtp_configured(),
        "webhook": True,          # không cần cấu hình phía máy chủ
        "ntfy": True,             # dịch vụ công khai miễn phí, không cần cấu hình
        "sms": _sms_configured(),  # 6/12/2026: eSMS.vn hoặc điện thoại Android làm trạm (services/sms.py)
    }


def _sms_configured() -> bool:
    from app.services import sms
    return sms.configured()


# ---------- Gửi một loạt cảnh báo ----------

# Câu miễn trừ BẮT BUỘC dưới mọi cảnh báo (N7). Đây là phần mềm cảnh báo thiên
# tai; người dân sẽ dựa vào nó để quyết định. Sổ điểm đã CHỨNG MINH mô hình có
# lúc bỏ sót — nên câu này phải luôn đi kèm, và kèm LINK sổ điểm để nó là sự thật
# đo được chứ không phải một dòng chối bỏ trách nhiệm.
# Nghị định 38/2016/NĐ-CP: tổ chức ngoài hệ thống dự báo quốc gia làm dự báo, cảnh
# báo khí tượng thủy văn phải có giấy phép. Cảnh báo của TerraTwin chỉ là THAM KHẢO
# và luôn dẫn về nguồn chính thức.
DISCLAIMER = ("Cảnh báo THAM KHẢO, có sai số — không thay thế bản tin chính thức của Trung tâm "
              "Dự báo Khí tượng Thủy văn quốc gia (nchmf.gov.vn) và chỉ đạo của cơ quan phòng "
              "chống thiên tai địa phương.")


def _scorecard_url() -> str:
    from app.services import onetap
    return onetap.base_url() + "/"      # trang đón hiện sổ điểm tự chấm công khai


def _format_text(alerts: list[dict], via: str = "text") -> str:
    """Bản ngắn cho Zalo/Telegram. Điện thoại, không phải màn hình máy tính."""
    n = len(alerts)
    nguy = any(a["risk_level"] == "danger" for a in alerts)
    lines = [f"{'‼️ NGUY HIỂM' if nguy else '⚠️ Cảnh báo'} — TerraTwin phát hiện "
             f"{n} việc trên thửa của bác:"]
    # v1.70.0 — link về ĐÚNG thửa đặt NGAY SAU dòng đầu: Zalo cắt tin ở 400 ký tự, link cuối tin sẽ mất (rà mã PR #172)
    first = next((a["link"] for a in alerts if a.get("link")), None)
    if first:
        lines.append(f"Xem thửa: {first}&via={via}")
    lines.append("")
    for a in alerts[:5]:
        lines.append(f"• {a['headline']}")
        if a.get("recommendation"):
            lines.append(f"  → {a['recommendation']}")
    if n > 5:
        lines.append(f"…và {n - 5} cảnh báo nữa.")
    lines += ["", DISCLAIMER, f"Tỉ lệ đúng/sai công khai: {_scorecard_url()}"]
    return "\n".join(lines)


def _format_email(alerts: list[dict], channel=None) -> tuple[str, str]:
    n = len(alerts)
    worst = "NGUY HIỂM" if any(a["risk_level"] == "danger" for a in alerts) else "cảnh báo"
    subject = f"[TerraTwin] {n} {worst} mới trên thửa đất của bạn"
    lines = [f"TerraTwin phát hiện {n} cảnh báo mới:", ""]
    for a in alerts:
        mark = "‼️" if a["risk_level"] == "danger" else "⚠️"
        lines += [f"{mark} {a['headline']}", f"   → {a['recommendation']}"]
        if a.get("link"):                  # v1.70.0 — mở ĐÚNG thửa: radar, mưa, việc cần làm
            lines.append(f"   Xem thửa: {a['link']}&via=email")
        lines.append("")
    lines += ["—",
              DISCLAIMER,
              f"Tỉ lệ báo đúng / báo bừa / bỏ sót công khai tại: {_scorecard_url()}",
              "Không đảm bảo 100% — hãy đối chiếu với quan sát thực địa."]
    from app.services import onetap
    base = onetap.public_base()
    if channel is not None and getattr(channel, "id", None) and base:   # v1.70.0 — tắt một chạm (trang có nút bấm: bộ lọc thư mở link không tắt nhầm)
        tok = onetap.make_unsub_token(channel.id, getattr(channel, "user_id", None), getattr(channel, "target", ""))
        lines += ["", f"Không muốn nhận email cảnh báo nữa: {base}/tat-email?t={tok}"]
    return subject, "\n".join(lines)


def dispatch(channels: list, alerts: list[dict]) -> dict:
    """Gửi `alerts` tới mọi kênh đang bật. Trả tóm tắt; không bao giờ ném lỗi.

    `channels` là list NotifyChannel (ORM); hàm cập nhật last_sent_at/last_error
    nhưng KHÔNG commit — bên gọi commit.
    """
    if not alerts:
        return {"sent": 0, "failed": 0, "results": []}

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    results, sent, failed = [], 0, 0

    for ch in channels:
        if not ch.enabled:
            continue
        picked = [a for a in alerts if level_at_least(a["risk_level"], ch.min_level)]
        if not picked:
            results.append({"channel_id": ch.id, "kind": ch.kind,
                            "skipped": True,
                            "reason": f"không có cảnh báo đạt mức {ch.min_level}"})
            continue

        if ch.kind == "webhook":
            err = send_webhook(ch.target, {
                "source": "terratwin", "alert_count": len(picked),
                "alerts": picked,
                "sent_at": now.isoformat(timespec="seconds"),
            })
        elif ch.kind == "email":
            subject, body = _format_email(picked, ch)
            err = send_email(ch.target, subject, body)
        elif ch.kind == "zalo":
            err = send_zalo(ch.target, _format_text(picked, "zalo"))
        elif ch.kind == "telegram":
            err = send_telegram(ch.target, _format_text(picked, "telegram"))
        elif ch.kind == "sms":                 # 6/12/2026: sóng yếu vẫn nhận (services/sms.py) — có trần tin/ngày
            from app.services import sms
            err = sms.send_alerts(ch.id, ch.target, picked)
        elif ch.kind == "ntfy":
            top = max(picked, key=lambda a: 1 if a["risk_level"] == "danger" else 0)
            err = send_ntfy(ch.target, f"TerraTwin: {len(picked)} cảnh báo — {top['headline'][:80]}",
                            _format_text(picked, "ntfy"), click=(f"{top['link']}&via=ntfy" if top.get("link") else _scorecard_url()),
                            priority=5 if top["risk_level"] == "danger" else 4)
        else:
            err = f"Kênh không hỗ trợ: {ch.kind}"

        ch.last_error = err
        if err is None:
            ch.last_sent_at = now
            sent += 1
        else:
            failed += 1
        results.append({"channel_id": ch.id, "kind": ch.kind,
                        "alerts_sent": len(picked), "error": err})

    return {"sent": sent, "failed": failed, "results": results}


# ---------- Hỏi lại sau khi cảnh báo đã trôi qua ----------

def _format_question(q: dict, link: str) -> str:
    return (
        f"TerraTwin hỏi lại một câu thôi ạ:\n\n"
        f"{q['question']}\n\n"
        f"Bấm để trả lời (một chạm, không cần đăng nhập):\n{link}\n\n"
        f"Câu trả lời của bác dùng để chỉnh lại ngưỡng cảnh báo cho chính vùng "
        f"này. Không hiện tên bác ở đâu cả."
    )


def ask(channels: list, questions: list[dict]) -> dict:
    """Gửi câu hỏi một chạm ra các kênh của người dùng.

    Tách hẳn khỏi `dispatch()` vì đây là việc khác về bản chất và xảy ra vào lúc
    khác: dispatch báo trước khi chuyện xảy ra, ask hỏi lại sau khi nó đã qua.
    Gộp chung sẽ khiến câu hỏi bị lọc theo `min_level` của kênh — mà mức rủi ro
    của một cảnh báo đã trôi qua thì không còn liên quan gì tới việc có nên hỏi
    hay không. Cảnh báo mức nhẹ hoá ra lại là loại đáng hỏi nhất, vì đó chính
    là chỗ hay báo bừa.

    Mỗi lượt chỉ hỏi MỘT câu, kể cả khi có nhiều câu đang chờ. Nhồi ba câu vào
    một tin là cách chắc chắn nhất để không nhận được câu trả lời nào.
    """
    if not questions:
        return {"asked": 0, "failed": 0, "results": []}

    q = questions[0]
    link = q.get("link") or ""
    text = _format_question(q, link)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    results, asked, failed = [], 0, 0

    for ch in channels:
        if not ch.enabled:
            continue
        # Webhook nhận nguyên dạng máy đọc được; ba kênh còn lại nhận chữ.
        if ch.kind == "webhook":
            err = send_webhook(ch.target, {
                "source": "terratwin", "type": "question",
                "question": q, "link": link,
                "sent_at": now.isoformat(timespec="seconds")})
        elif ch.kind == "email":
            err = send_email(ch.target, "[TerraTwin] Một câu hỏi về thửa của bạn",
                             text)
        elif ch.kind == "zalo":
            err = send_zalo(ch.target, text)
        elif ch.kind == "telegram":
            err = send_telegram(ch.target, text)
        elif ch.kind == "ntfy":
            err = send_ntfy(ch.target, "TerraTwin hỏi lại: ruộng có ngập không?", text, priority=3)
        else:
            err = f"Kênh không hỗ trợ: {ch.kind}"

        ch.last_error = err
        if err is None:
            ch.last_sent_at = now
            asked += 1
        else:
            failed += 1
        results.append({"channel_id": ch.id, "kind": ch.kind,
                        "alert_id": q.get("alert_id"), "error": err})

    return {"asked": asked, "failed": failed, "alert_id": q.get("alert_id"),
            "results": results}
