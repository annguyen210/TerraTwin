"""C05 Proactive Radar — quét thửa đất và sinh cảnh báo.

Tách khỏi route vì có HAI nơi gọi cùng một logic:
  1. Người dùng bấm "Rà soát ngay"      → sweep_user()
  2. Bộ hẹn giờ nội bộ chạy nền          → sweep_all()

VÌ SAO CÓ BỘ HẸN GIỜ NỘI BỘ: cảnh báo chủ động là điểm bán hàng số một của phần
mềm, nhưng nó chỉ chủ động nếu có thứ gì đó gọi nó khi người dùng đang ngủ. Gói
miễn phí của Render/Fly không có cron, nên nếu chỉ dựa vào cron ngoài thì deploy
xong tính năng này im lặng không chạy — người dùng tưởng có, thực tế không có.
Bộ hẹn giờ nằm trong tiến trình nên đi theo app tới bất kỳ chỗ nào deploy.

GIỚI HẠN PHẢI BIẾT: chạy trong tiến trình nghĩa là nếu chạy nhiều worker thì mỗi
worker quét một lần. Chống trùng 12 giờ ở dưới hấp thụ việc đó (cảnh báo trùng bị
bỏ), nhưng vẫn tốn lượt gọi Open-Meteo. Nhiều worker thì đặt
TERRATWIN_RADAR_INTERVAL_H=0 và dùng cron ngoài gọi /api/radar/run.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Alert, Job, NotifyChannel, Plot, User
from app.schemas import Location
from app.services import jobs_db, notify, terrascore, verify
from app.services.reqlang import tr

# Cùng (thửa, mô-đun) chỉ báo lại khi mức rủi ro TĂNG (warning → danger), hoặc
# khi đã quá DEDUP_HOURS kể từ lần báo gần nhất. Bản trước là 12h và so khớp
# ĐÚNG mức: một tình trạng không đổi (vd Bến Tre ngập ở cùng mức) bị báo lại
# 2 lần/ngày — mỗi lần là một tin đẩy/email cho cùng một sự việc cũ.
DEDUP_HOURS = 72
_RISK_RANK = {"warning": 1, "danger": 2}

# Kiểm A–Z 24/11/2026: (1) cùng một cảnh báo ghi HAI lần trong cùng một giây (17/11 20:59:24 Bảo Lộc, 20:58:10 Lai Châu) —
# hai lượt rà soát của CÙNG người dùng chạy chồng nhau (lịch nền + nút "Quét lại ngay"), cả hai hỏi "đã báo chưa" trước
# khi lượt kia ghi xong. Khoá theo người dùng: lượt sau chờ lượt trước xong rồi mới đọc. (2) Lai Châu báo lại đúng câu
# "NDVI 0.5857 …, ảnh ngày 2026-10-19" năm lần trong năm tuần — cùng MỘT ảnh vệ tinh. Câu y hệt trong SAME_TEXT_DAYS
# ngày thì không báo lại; quan sát mới (ảnh ngày khác, số khác) vẫn báo.
SAME_TEXT_DAYS = 30
_USER_LOCKS: dict[int, threading.Lock] = {}
_USER_LOCKS_GUARD = threading.Lock()



CHANGE_PER_SWEEP = 2
CHANGE_EVERY_DAYS = 30


def _p_cal(m) -> float | None:
    """Xác suất đã hiệu chuẩn của mối (nếu có) — lưu vào cảnh báo để giám sát trôi (calibration_drift)."""
    v = getattr(m, "p_calibrated", None)
    if v is None:
        v = (getattr(m, "metrics", None) or {}).get("xac_suat_hieu_chuan_pct")
        v = None if v is None else float(v) / 100.0
    return v

def _user_lock(user_id: int) -> threading.Lock:
    with _USER_LOCKS_GUARD:
        return _USER_LOCKS.setdefault(user_id, threading.Lock())


def _forecast_source(lat: float, lon: float) -> str | None:
    """Nguồn mưa dự báo của lượt quét vừa xong (open-meteo / open-meteo-blend / metno). Đọc lại weather_7d — kết quả
    lượt quét còn nằm trong cache nên không tốn lượt gọi mạng. Lỗi → None (không chặn phát cảnh báo)."""
    try:
        from app.services import realdata
        rows = realdata.weather_7d(lat, lon)
        return (rows[0].get("source") if rows else None) or None
    except Exception:
        return None


def sweep_user(user_id: int, db: Session, on_progress=None) -> dict:
    """Quét mọi thửa của MỘT người dùng. Trả về số liệu lượt quét.

    `on_progress(done, total, current_name)` — gọi trước mỗi thửa và khi xong,
    để việc chạy nền (radar_run) báo tiến độ ra giao diện."""
    # Cảnh báo lưu xuống luôn có câu TIẾNG VIỆT làm gốc + bản tiếng Anh tra từ sổ cặp (headline_en) — kể cả khi người dùng
    # đang chọn EN bấm "chạy rà soát" (rà mã PR #138: trước đây lượt EN lưu tiếng Anh vào cột gốc, mất bản tiếng Việt).
    from app.services import reqlang
    out_lang = reqlang.cur_lang()
    with _user_lock(user_id):
        reqlang.set_lang("vi")
        try:
            r = _sweep_user(user_id, db, on_progress, out_lang=out_lang)
        finally:
            reqlang.stop_pairs()
            reqlang.set_lang(out_lang)
        return r


def _sweep_user(user_id: int, db: Session, on_progress=None, out_lang: str = "vi") -> dict:
    from app.services import scan as scan_svc

    plots = db.execute(
        select(Plot).where(Plot.user_id == user_id)).scalars().all()
    if not plots:
        return {"plots_scanned": 0, "new_alerts": 0, "alerts": [],
                "message": ("No plot saved yet. Save a plot then run this again." if out_lang == "en"
                            else "Chưa có thửa nào được lưu. Lưu thửa rồi chạy lại.")}

    since = (datetime.now(timezone.utc).replace(tzinfo=None)
             - timedelta(hours=DEDUP_HOURS))
    same_since = (datetime.now(timezone.utc).replace(tzinfo=None)
                  - timedelta(days=SAME_TEXT_DAYS))

    # U01 — đưa cảnh báo ra khỏi phần mềm. Gửi hỏng không được làm hỏng lượt quét.
    #
    # N1 — email CHƯA XÁC THỰC thì KHÔNG gửi ra kênh ngoài nào (email/Zalo/
    # Telegram/webhook/ntfy): một địa chỉ gõ sai lúc đăng ký hoặc một tài khoản tạo
    # hàng loạt không được phép biến TerraTwin thành máy gửi thư rác hộ tới
    # một hộp thư không phải của người đăng ký.
    #
    # N8 — VÀ phải đồng ý "nhận cảnh báo" (consent_alerts, mặc định BẬT — tắt
    # là lựa chọn chủ động). Cảnh báo vẫn được TẠO VÀ LƯU — người dùng vẫn thấy
    # trong app/sổ điểm dù thiếu MỘT trong hai điều kiện, chỉ không phát ra kênh ngoài.
    user_row = db.get(User, user_id)
    can_dispatch = bool(user_row and getattr(user_row, "email_verified", 0)
                        and getattr(user_row, "consent_alerts", 1))
    channels = (db.execute(
        select(NotifyChannel).where(NotifyChannel.user_id == user_id,
                                    NotifyChannel.enabled == 1)).scalars().all()
               if can_dispatch else [])
    delivery = {"sent": 0, "failed": 0, "results": []}

    from app.services import reqlang
    pairs = reqlang.collect_pairs()      # câu tiếng Anh cho cảnh báo (xem reqlang._PAIRS)
    created: list[Alert] = []
    n_change = 0                     # v1.49.0: canh đất từ xa — tối đa CHANGE_PER_SWEEP thửa mỗi lượt (máy chủ miễn phí)
    for i, p in enumerate(plots):
        if on_progress:
            on_progress(i, len(plots), p.name)
        try:
            # include_heavy=True: rà soát nền là chỗ DUY NHẤT chạy được mô-đun
            # quét cả vùng. Lũ từ thượng nguồn ập tới lúc ba giờ sáng, không
            # phải lúc người dùng đang mở app — bỏ nó ở đây là bỏ đúng lúc nó
            # đáng giá nhất.
            result = scan_svc.scan(
                Location(lat=p.lat, lon=p.lon, area_ha=p.area_ha),
                include_heavy=True)
        except Exception:
            # Một thửa hỏng (mất mạng, nguồn dữ liệu lỗi) không được làm hỏng
            # cả lượt quét của những thửa còn lại.
            continue
        # P1-6 (kiểm A–Z 21/11/2026): hạng trong danh sách thửa là số CHẤM LẠI ở lượt rà soát này, kèm giờ chấm — trước
        # đây chỉ ghi một lần lúc lưu (2 thửa còn hạng ngày 08/11, 8/10 thửa luôn "—"). Chưa chấm được thì giữ số cũ
        # cùng giờ cũ của nó, không xoá.
        if result.terrascore.score is not None:
            p.score, p.grade = result.terrascore.score, result.terrascore.grade
            p.scored_at = datetime.now(timezone.utc)
        # Quét 23/11/2026: ghi mô-đun nào ĐANG báo (mức + tiêu đề) ở lượt này — danh sách thửa chỉ hiện cảnh báo còn
        # hiệu lực theo lượt rà soát gần nhất (services/alert_current.py), không phải mọi bản ghi chưa đọc.
        from app.services import alert_current
        alert_current.record_sweep(p, result.alerts, pairs=pairs)
        fsrc = _forecast_source(p.lat, p.lon) if result.alerts else None
        plot_new: list[Alert] = []
        plot_on = getattr(p, "alerts_on", 1) != 0
        # Thửa đang BẬT: chống trùng chỉ tính bản đã thực sự được phép gửi (muted == 0) — bản tạo lúc thửa còn tắt không chặn.
        sent_only = (Alert.muted == 0,) if plot_on else ()
        for m in result.alerts:            # scan.alerts đã lọc chỉ dữ liệu thật
            recent = db.execute(
                select(Alert.risk_level).where(
                    Alert.user_id == user_id, Alert.plot_id == p.id,
                    Alert.module_id == m.id, Alert.created_at >= since, *sent_only)
            ).scalars().all()
            # Đã báo trong cửa sổ ở mức BẰNG hoặc CAO HƠN → không báo lại.
            # Chỉ mức TĂNG mới đáng một tin mới trước khi hết cửa sổ.
            if recent and _RISK_RANK.get(m.risk_level, 0) <= max(
                    _RISK_RANK.get(lv, 0) for lv in recent):
                continue
            head = f"{p.name}: {m.headline}"
            # Chỉ mối QUAN SÁT / CỐ ĐỊNH (ảnh vệ tinh đã chụp, mỏ cách 2 km): cùng câu = cùng sự việc. Mối DỰ BÁO vẫn nhắc
            # lại sau DEDUP_HOURS dù chữ giống — rủi ro còn đó thì người dùng cần được nhắc.
            same = None if terrascore.threat_kind(m.id) in ("weather", "forecast") else db.execute(
                select(Alert.id).where(
                    Alert.user_id == user_id, Alert.plot_id == p.id, Alert.module_id == m.id,
                    Alert.headline == head, Alert.created_at >= same_since, *sent_only).limit(1)
            ).first()
            if same is not None:
                continue
            a = Alert(user_id=user_id, plot_id=p.id, module_id=m.id,
                      risk_level=m.risk_level,
                      headline=head,
                      recommendation=m.recommendation, forecast_source=fsrc,
                      headline_en=(f"{p.name}: {pairs[m.headline]}" if m.headline in pairs else None),
                      recommendation_en=pairs.get(m.recommendation) if m.recommendation else None,
                      p_calibrated=_p_cal(m), muted=0 if plot_on else 1)
            db.add(a)
            created.append(a)
            plot_new.append(a)
        db.commit()
        # GỬI NGAY khi quét xong TỪNG thửa (18/10/2026) — trước đây gom tới cuối lượt quét mọi thửa: người có 5 thửa
        # chờ ~3–4 phút cho cảnh báo của thửa đầu. Đo local: 1 thửa, quét 42,3 s → tin ntfy tới ngay sau đó.
        # Sổ tay thửa (23/12/2026): thửa người dùng TẮT "nhận cảnh báo" → cảnh báo vẫn lưu (hiện trong app), không gửi ra ngoài.
        # v1.49.0 — canh đất từ xa: ≤ 1 lần / CHANGE_EVERY_DAYS mỗi thửa (cả thửa TẮT chuông — cảnh báo vẫn lưu trong app, chỉ
        # không gửi ra ngoài, như mọi cảnh báo khác); đổi khác MỚI → một cảnh báo, cùng lý do thì không báo lại (rà mã PR #144).
        nowu = datetime.now(timezone.utc).replace(tzinfo=None)
        if n_change < CHANGE_PER_SWEEP and (p.change_checked_at is None or p.change_checked_at < nowu - timedelta(days=CHANGE_EVERY_DAYS)):
            n_change += 1
            try:
                from app.services import land_change
                ch = land_change.assess(p.lat, p.lon)
                if ch.get("measured"):               # thiếu ảnh / đọc hỏng → lượt sau thử lại, không khoá 30 ngày
                    p.change_checked_at = nowu
                head = f"{p.name}: {ch.get('headline', '')}"
                # chống lặp theo TIÊU ĐỀ (mang sẵn lý do: năm ảnh, hoặc tháng phát hiện) — không dùng verify_note vì verify.py
                # ghi đè cột đó sau 60 ngày
                dup = ch.get("alert") and db.execute(
                    select(Alert.id).where(Alert.user_id == user_id, Alert.plot_id == p.id, Alert.module_id == "land_change",
                                           Alert.headline == head).limit(1)).first() is not None
                if ch.get("alert") and not dup:
                    rec = ch.get("note", "")
                    a = Alert(user_id=user_id, plot_id=p.id, module_id="land_change", risk_level="warning", headline=head,
                              headline_en=(f"{p.name}: {pairs[ch['headline']]}" if ch.get("headline") in pairs else None),
                              recommendation=rec, recommendation_en=pairs.get(rec) if rec else None,
                              muted=0 if plot_on else 1)
                    db.add(a)
                    created.append(a)
                    plot_new.append(a)
                    # cảnh báo "còn hiệu lực" của lượt này phải có cả mô-đun canh đất (alert_current)
                    import json as _json
                    try:
                        st = _json.loads(p.alert_state or "{}")
                        st.setdefault("modules", {})["land_change"] = {"level": "warning", "headline": head,
                                                                       **({"headline_en": a.headline_en} if a.headline_en else {})}
                        p.alert_state = _json.dumps(st, ensure_ascii=False)
                    except (ValueError, TypeError):
                        pass
                db.commit()
            except Exception:  # noqa: BLE001 — canh đất hỏng không được làm hỏng lượt quét
                db.rollback()
        if plot_new and plot_on:
            _deliver(db, user_id, channels, plot_new, delivery)
    if on_progress:
        on_progress(len(plots), len(plots), "")

    en = out_lang == "en"
    payload = [{"plot_id": a.plot_id, "module_id": a.module_id,
                "risk_level": a.risk_level, "headline": (a.headline_en if en and a.headline_en else a.headline),
                "recommendation": (a.recommendation_en if en and a.recommendation_en else a.recommendation)} for a in created]

    # ĐÓNG VÒNG LẶP — hỏi lại về một cảnh báo cũ đã tới lúc biết kết quả.
    #
    # Đặt ở đây, ngay sau khi gửi cảnh báo mới, là có chủ đích: đây là thời điểm
    # DUY NHẤT trong cả phần mềm chắc chắn chạy đều đặn mà không cần ai nhớ ra.
    # Hỏi bằng một lượt gửi riêng chứ không kèm vào cảnh báo mới, vì trộn "sắp
    # có lũ" với "hôm trước có lũ thật không" trong cùng một tin là cách chắc
    # chắn để không nhận được câu trả lời nào.
    #
    # N8 — góp quan sát là một MỤC ĐÍCH riêng với "nhận cảnh báo": người đồng ý
    # nhận cảnh báo nhưng từ chối bị hỏi góp quan sát vẫn phải được tôn trọng,
    # kể cả khi kênh gửi (channels) đang mở vì consent_alerts đang bật.
    wants_asked = bool(user_row and getattr(user_row, "consent_observations", 1))
    asking = (_ask_one(user_id, channels, db) if wants_asked
              else {"asked": 0, "reason": tr("người dùng đã tắt góp quan sát",
                                             "user turned off observation sharing")})

    return {
        "plots_scanned": len(plots),
        "new_alerts": len(created),
        "dedup_window_hours": DEDUP_HOURS,
        "alerts": payload,
        "delivery": delivery,
        "asked": asking,
    }


def _plot_link(db: Session, plot_id: int | None, alert_id: int | None = None) -> str | None:
    """v1.70.0 — link mở ĐÚNG thửa trong tin cảnh báo (?src=alert để đo bao nhiêu người quay lại nhờ cảnh báo; &a=<id cảnh báo>
    để mỗi tin đếm riêng — rà mã PR #172). Chưa đặt gốc URL công khai thật → không gắn link (không gửi link localhost chết)."""
    from app.db import Plot
    from app.services import onetap
    base = onetap.public_base()
    p = db.get(Plot, plot_id) if plot_id else None
    if p is None or not base:
        return None
    return f"{base}/plot/{p.lat:.5f},{p.lon:.5f}?src=alert" + (f"&a={int(alert_id)}" if alert_id else "")


def _deliver(db: Session, user_id: int, channels: list, alerts: list, acc: dict) -> None:
    """Gửi cảnh báo của MỘT thửa ra mọi kênh + Web Push; cộng dồn kết quả vào `acc`. Không bao giờ ném lỗi."""
    payload = [{"plot_id": a.plot_id, "module_id": a.module_id, "risk_level": a.risk_level,
                "headline": a.headline, "recommendation": a.recommendation, "link": _plot_link(db, a.plot_id, a.id)}
               for a in alerts]
    d = notify.dispatch(channels, payload)
    acc["sent"] += d.get("sent", 0)
    acc["failed"] += d.get("failed", 0)
    acc["results"].extend(d.get("results", []))
    db.commit()
    # M1 — đẩy Web Push cho cảnh báo mới. Kênh cảnh báo sống-được-ngay: không cần
    # người dùng nối Zalo/Telegram, chỉ cần đã bật thông báo trên trình duyệt.
    # Best-effort: chưa cấu hình VAPID / chưa đăng ký thiết bị thì bỏ qua êm.
    try:
        from app.services import push
        worst = max(alerts, key=lambda a: {"danger": 2, "warning": 1}.get(a.risk_level, 0))
        n = len(alerts)
        title = "⚠️ TerraTwin — cảnh báo mới" if n == 1 else f"⚠️ TerraTwin — {n} cảnh báo mới"
        link = _plot_link(db, worst.plot_id, worst.id)
        path = "/" + link.split("://", 1)[-1].split("/", 1)[1] + "&via=push" if link else "/"   # đường dẫn trong cùng web
        push.send_to_user(db, user_id, title, worst.headline, path)
    except Exception:      # noqa: BLE001 — push hỏng không làm hỏng lượt quét
        pass


def _ask_one(user_id: int, channels: list, db: Session) -> dict:
    """Gửi đúng MỘT câu hỏi một chạm, nếu có câu nào đang chờ."""
    from app.services import onetap

    if not channels:
        return {"asked": 0, "reason": tr("người dùng chưa nối kênh nhận tin nào",
                                         "user hasn't connected any notification channel")}
    try:
        pend = onetap.pending_questions(db, user_id, limit=1, skip_muted=True)   # gửi ra ngoài: bỏ thửa đã tắt
        if not pend:
            return {"asked": 0, "reason": tr("không có câu hỏi nào tới hạn",
                                             "no question is due")}
        q = dict(pend[0])
        q["link"] = f"{onetap.base_url()}/tap/{q['token']}"
        return notify.ask(channels, [q])
    except Exception as e:
        # Hỏi hỏng tuyệt đối không được làm hỏng việc cảnh báo. Cảnh báo là thứ
        # cứu được mùa màng; câu hỏi chỉ làm mô hình tốt lên.
        return {"asked": 0, "error": type(e).__name__}


_LAST_SWEEP_KEY = "radar:last_sweep"
_LAST_MISS_SWEEP_KEY = "radar:last_miss_sweep"
# sweep_misses quét ngược 90 ngày × mọi thửa — nặng hơn hẳn lượt quét cảnh báo
# thường (7 ngày tới). Không nên chạy mỗi lần sweep_all được gọi (cron ngoài
# gọi mỗi 6h) — throttle về ~1 lần/ngày. 20h chứ không phải 24h để chừa biên
# cho lịch cron lệch giờ (xem ghi chú keepwarm.yml).
MISS_SWEEP_MIN_GAP_H = 20


def _drain_telegram(db: Session) -> None:
    """v1.72.0 — đọc tin bot Telegram trong lượt quét nền: ai bấm Start sau khi đã đóng trang vẫn được nối (rà mã PR #175)."""
    try:
        from app.services import notify as _n, telegram_link as _tg
        if _n.telegram_configured():
            _tg.process_updates(db)
    except Exception:  # noqa: BLE001 — phần phụ, không được làm hỏng lượt quét
        db.rollback()


def sweep_all(db: Session, on_progress=None) -> dict:
    """Quét cho MỌI người dùng có thửa đã lưu. Dùng cho lượt chạy nền.

    on_progress(done, total, phase) — tuỳ chọn, để cron hỏi tiến độ thấy lượt
    quét đang đi tới đâu (xem SWEEP_ALL_JOB_KIND)."""
    _drain_telegram(db)
    try:                                   # v1.73.0 — trước không ai dọn: 75 000 dòng / 101 MB, phần lớn đã hết hạn (đo 2/1/2027)
        from app.services import cache_store as _cs
        _cs.purge_expired()
    except Exception:  # noqa: BLE001 — phần phụ
        pass
    ids = db.execute(
        select(User.id).join(Plot, Plot.user_id == User.id).distinct()
    ).scalars().all()

    def _report(done: int, phase: str) -> None:
        if on_progress is not None:
            on_progress(done, len(ids), phase)

    users, plots, alerts, sent, failed, asked = 0, 0, 0, 0, 0, 0
    for i, uid in enumerate(ids):
        _report(i, "users")
        try:
            r = sweep_user(uid, db)
        except Exception:
            db.rollback()
            continue
        users += 1
        plots += r["plots_scanned"]
        alerts += r["new_alerts"]
        d = r.get("delivery") or {}
        sent += int(d.get("sent", 0) or 0)
        failed += int(d.get("failed", 0) or 0)
        asked += int((r.get("asked") or {}).get("asked", 0) or 0)

    # CHẤM ĐIỂM những cảnh báo cũ đã tới hạn. Gắn vào lượt quét nền thay vì làm
    # một bộ hẹn giờ thứ hai: gói miễn phí của Render/Fly không có cron, thêm
    # một tiến trình nữa là thêm một thứ im lặng không chạy sau khi deploy.
    _report(len(ids), "verify")
    try:
        scored = verify.sweep(db)
    except Exception as e:
        db.rollback()
        scored = {"error": type(e).__name__}

    # A — LẦN BỎ SÓT PHẢI ĐƯỢC QUÉT, KHÔNG CHỈ CHẤM CẢNH BÁO ĐÃ PHÁT.
    #
    # Trước đây sweep_all() không hề gọi verify.sweep_misses() ở đâu cả — nghĩa
    # là số "miss" trong sổ điểm luôn = 0 và POD tự động = 100%, bất kể phần
    # mềm thật sự bỏ sót bao nhiêu lần. Gọi ở đây, cùng chỗ với verify.sweep(),
    # vì lý do y hệt: không dựng thêm một tiến trình nền thứ hai.
    _report(len(ids), "misses")
    misses = _maybe_sweep_misses(db)

    result = {"notifications_asked": asked, "scored": scored, "misses": misses,
              "users_scanned": users, "plots_scanned": plots,
              "new_alerts": alerts, "notifications_sent": sent,
              "notifications_failed": failed}
    _log_sweep(result)
    return result


def _maybe_sweep_misses(db: Session) -> dict:
    from datetime import datetime, timedelta, timezone

    from app.services import cache_store, verify as verify_svc

    now = datetime.now(timezone.utc)
    last = cache_store.get(_LAST_MISS_SWEEP_KEY)
    if last:
        try:
            if now - datetime.fromisoformat(last) < timedelta(hours=MISS_SWEEP_MIN_GAP_H):
                return {"skipped": "đã quét trong ~24h qua"}
        except ValueError:
            pass
    try:
        r = verify_svc.sweep_misses(db)
    except Exception as e:
        db.rollback()
        return {"error": type(e).__name__}
    cache_store.put(_LAST_MISS_SWEEP_KEY, now.isoformat(), ttl_seconds=7 * 86400)
    return r


def _log_sweep(result: dict) -> None:
    """Ghi lại MỌI lượt quét (kể cả 0 cảnh báo) vào nơi bền (bảng kv_cache),
    để /api/health có thể báo lần quét gần nhất thật sự chạy khi nào — kể cả
    khi nó hoàn toàn im lặng vì không có gì để báo."""
    from datetime import datetime, timezone

    from app.services import cache_store

    misses = result.get("misses") or {}
    scored = result.get("scored") or {}
    cache_store.put(_LAST_SWEEP_KEY, {
        "at": datetime.now(timezone.utc).isoformat(),
        "users_scanned": result["users_scanned"],
        "plots_scanned": result["plots_scanned"],
        "plots_with_real_data": misses.get("plots_scanned"),
        "plots_skipped_429": misses.get("plots_failed"),
        "new_alerts": result["new_alerts"],
        "notifications_sent": result["notifications_sent"],
        "notifications_failed": result["notifications_failed"],
        "verified": scored.get("verified"),
        "misses_recorded": misses.get("misses_recorded"),
    }, ttl_seconds=7 * 86400)


def last_sweep() -> dict | None:
    """Bản ghi lượt quét nền gần nhất, cho /api/health. None nếu chưa quét lần nào."""
    from app.services import cache_store
    return cache_store.get(_LAST_SWEEP_KEY)


# ---------------------------------------------------------------- "Rà soát ngay"
#
# CHẠY NỀN qua hàng đợi BỀN (bảng jobs). Đo thật 27–28/9: 3 thửa mất 196–519
# giây vì lượt rà soát chạy đủ mô-đun nặng (ảnh vệ tinh). Giữ một kết nối HTTP
# ngần ấy thì 10 thửa chắc chắn vượt thời gian chờ của Render/proxy — người
# dùng thấy lỗi trong khi máy chủ vẫn đang quét đúng. Nay route trả job_id
# ngay, worker nền (main._jobs_poll_loop) chạy, giao diện hỏi tiến độ.

RADAR_JOB_KIND = "radar_run"


@jobs_db.register(RADAR_JOB_KIND)
def _radar_run_job(args: dict) -> dict:
    from app import db as _db          # tra lúc chạy — test đổi SessionLocal được
    from app.services import reqlang

    # Việc chạy trên luồng worker, không mang ngôn ngữ của request đã đẩy nó —
    # đặt lại để headline cảnh báo lưu xuống đúng ngữ người dùng đang dùng.
    reqlang.set_lang(args.get("lang"))
    job_id = args.get("_job_id")

    def _progress(done: int, total: int, current: str) -> None:
        jobs_db.report_progress(job_id, {"done": done, "total": total, "current": current})

    with _db.SessionLocal() as s:
        return sweep_user(int(args["user_id"]), s, on_progress=_progress)


# ------------------------------------------------------- Lượt quét nền của cron
#
# POST /api/radar/sweep-all từng quét ĐỒNG BỘ trong request. Hai lỗi thật khi
# api ở gói free (29/9/2026): (1) radar.yml đặt curl --max-time 180 kèm
# --retry-all-errors, mà 3 thửa đã mất 196–519 giây → curl hết giờ, gửi lại,
# máy chủ quét chồng tới 4 lượt, đốt hạn mức Open-Meteo; (2) curl bỏ đi thì
# không còn request nào vào, Render tắt máy sau 15 phút — giữa lượt quét.
# Nay route đẩy việc vào hàng đợi BỀN, trả job_id ngay; cron hỏi tiến độ mỗi
# phút ở GET /api/radar/sweep-all/{id} — chính các lượt hỏi đó giữ máy thức.

SWEEP_ALL_JOB_KIND = "radar_sweep_all"

# Máy bị tắt giữa chừng (đình chỉ, deploy, hết RAM) thì việc kẹt 'running' mãi
# vì không ai ghi 'done'. Quá ngần này mà chưa xong thì coi là chết, để lượt
# cron sau quét lại thay vì bị trả về một việc không bao giờ xong. 3 giờ: lượt
# quét dài nhất đo được là ~3 phút/thửa, dư cho vài chục thửa.
SWEEP_ALL_STALE_S = 3 * 3600


@jobs_db.register(SWEEP_ALL_JOB_KIND)
def _sweep_all_job(args: dict) -> dict:
    from app import db as _db          # tra lúc chạy — test đổi SessionLocal được

    job_id = args.get("_job_id")

    def _progress(done: int, total: int, phase: str) -> None:
        jobs_db.report_progress(job_id, {"done": done, "total": total, "phase": phase})

    with _db.SessionLocal() as s:
        return sweep_all(s, on_progress=_progress)


def active_sweep_all_job(db: Session) -> str | None:
    """Mã lượt quét nền đang chờ/đang chạy (còn sống), hoặc None.

    Để cron gọi lại (thử lại sau 503, hai lịch chồng nhau) nhận lại ĐÚNG việc
    đang chạy thay vì đẩy lượt thứ hai. Việc quá SWEEP_ALL_STALE_S mà chưa xong
    bị đánh dấu lỗi 'Stale' — máy đã chết giữa chừng, không chờ nó nữa."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    live: str | None = None
    for j in db.execute(select(Job).where(
            Job.kind == SWEEP_ALL_JOB_KIND,
            Job.state.in_(("queued", "running")))
            .order_by(Job.created_at.desc())).scalars().all():
        since = j.started_at or j.created_at
        if since is not None and (now - since).total_seconds() > SWEEP_ALL_STALE_S:
            j.state, j.error, j.finished_at = "error", "Stale", now
            continue
        live = live or j.id
    db.commit()
    return live
