"""M4 — BẢN TIN SÁNG. Tin GỬI ĐI mỗi sáng, KỂ CẢ khi an toàn.

Khác thẻ tóm tắt trong app (chỉ thấy khi người ta tự mở): đây là tin CHỦ ĐỘNG
đẩy tới, để TerraTwin thành thói quen buổi sáng — "mở ra xem đất hôm nay thế
nào". Gửi cả khi an toàn có chủ đích: một sản phẩm chỉ lên tiếng khi có hoạ thì
người ta quên mất nó tồn tại, và cũng không tin nó đang thật sự canh.

Mặc định TẮT (người dùng tự bật, không spam). Gửi qua Web Push (M1). Dedup theo
NGÀY: mỗi tài khoản một tin mỗi sáng, dù cron gọi mấy lần.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import Alert, Plot, User
from app.services.reqlang import tr


def compose(db: Session, user: User) -> tuple[str, str] | None:
    """Soạn (tiêu đề, thân) bản tin sáng cho một người. None nếu không có thửa.

    v1.51.0: thân tin là VIỆC CẦN LÀM HÔM NAY theo từng thửa (services/brief_plan) — mỗi thửa mục quan trọng nhất. Hỏng thì rơi
    về bản đếm cũ ở dưới (bản tin vẫn phải đi)."""
    try:
        from app.services import brief_plan
        b = brief_plan.build(db, user)
        if b is not None:
            changed = _journal_lines(db, user)        # nhật ký thửa 24 giờ qua (thay đổi thật) — nêu TRƯỚC việc hôm nay
            body = ((tr("Từ hôm qua: ", "Since yesterday: ") + " · ".join(changed) + " — ") if changed else "") + b["push_body"]
            return b["title"], body[:300]
    except Exception:  # noqa: BLE001
        pass
    n_plots = db.execute(
        select(Plot.id).where(Plot.user_id == user.id)).scalars().all()
    if not n_plots:
        return None
    # Thửa đã TẮT gửi cảnh báo (sổ tay thửa, 23/12/2026) không được đếm vào bản tin đẩy ra điện thoại.
    unread = db.execute(
        select(Alert.id).outerjoin(Plot, Plot.id == Alert.plot_id)
        .where(Alert.user_id == user.id, Alert.retro == 0, Alert.acknowledged == 0,
               or_(Alert.plot_id.is_(None), Plot.alerts_on.is_(None), Plot.alerts_on != 0))).scalars().all()
    ngay = datetime.now(timezone.utc).strftime("%d/%m")
    title = f"☀️ TerraTwin — bản tin sáng {ngay}"
    changed = _journal_lines(db, user)
    if changed:
        return title, (f"Đang canh {len(n_plots)} thửa. Từ hôm qua: " + " · ".join(changed))[:300]
    if unread:
        body = (f"Đang canh {len(n_plots)} thửa. "
                f"⚠️ {len(unread)} cảnh báo cần xem hôm nay (tham khảo — bản tin "
                f"chính thức: nchmf.gov.vn).")
    else:
        body = (f"Đang canh {len(n_plots)} thửa. "
                f"Tất cả đang an toàn — không có gì bất thường sáng nay.")
    return title, body


def _email(db: Session, user: User, title: str) -> int:
    """Gửi bản tin ĐẦY ĐỦ (mọi thửa, từng mục) tới các kênh email đang bật của người dùng — chỉ khi email đã xác thực và đồng ý
    nhận cảnh báo (cùng điều kiện với cảnh báo, services/radar). Trả số email đã gửi; lỗi không làm hỏng lượt gửi."""
    from app.db import NotifyChannel
    from app.services import brief_plan, notify
    if not (getattr(user, "email_verified", 0) and getattr(user, "consent_alerts", 1)):
        return 0
    # rà mã PR #146: kênh email tạo không cần xác minh địa chỉ → chỉ gửi bản tin hằng ngày tới ĐÚNG email tài khoản (đã xác thực),
    # không gửi tới địa chỉ lạ người dùng tự gõ vào kênh.
    own = (user.email or "").strip().lower()
    chans = [c for c in db.execute(select(NotifyChannel).where(NotifyChannel.user_id == user.id, NotifyChannel.enabled == 1,
                                                               NotifyChannel.kind == "email")).scalars().all()
             if (c.target or "").strip().lower() == own]
    if not chans:
        return 0
    try:
        b = brief_plan.build(db, user, full=True)        # email: MỌI thửa, mọi mục
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger("terratwin.brief").exception("brief_plan.build hỏng khi soạn email")
        return 0
    if b is None:
        return 0
    body = b["text"] + "\n\n" + b["note"] + "\n— TerraTwin · https://terratwin-web.vercel.app/"
    sent = 0
    for c in chans[:1]:
        err = notify.send_email(c.target, title, body)
        if err is None:
            sent += 1
        else:
            import logging
            logging.getLogger("terratwin.brief").warning("gửi email bản tin hỏng: %s", err)
    return sent


def _journal_lines(db: Session, user: User, limit: int = 3) -> list[str]:
    """GĐ6 — bản tin sáng lấy từ NHẬT KÝ THỬA (24 giờ qua): chỉ thửa có thay đổi thật mới được kể."""
    import os
    from datetime import timedelta

    from app.services import plot_journal
    fast = os.environ.get("TERRATWIN_BRIEF_JOURNAL_EXT", "1") == "0"
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24)
    out = []
    for p in db.execute(select(Plot).where(Plot.user_id == user.id, or_(Plot.alerts_on.is_(None), Plot.alerts_on != 0))
                        .order_by(Plot.id).limit(limit)).scalars():
        try:
            j = plot_journal.journal(db, user.id, p, since=since, fast=fast)
        except Exception:  # noqa: BLE001 — bản tin vẫn đi dù một nguồn hỏng
            continue
        if j["changed"]:
            sig = [e["text"] for e in j["events"] if e["significant"]][:2]
            out.append(f"{p.name}: " + "; ".join(sig))
    return out


def run_all(db: Session, force: bool = False) -> dict:
    """Gửi bản tin sáng cho mọi người đã BẬT + có thửa + có đăng ký push. Dedup
    theo ngày (brief_last). force=True bỏ qua dedup (dùng khi test/gửi thử)."""
    from app.services import push

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    users = db.execute(
        select(User).where(User.morning_brief == 1)).scalars().all()
    sent = skipped = 0
    for u in users:
        if not force and u.brief_last == today:
            skipped += 1
            continue
        composed = compose(db, u)
        if composed is None:
            continue
        title, body = composed
        n = push.send_to_user(db, u.id, title, body, "/")
        n += _email(db, u, title)            # v1.51.0: cả email — kênh cảnh báo ngoài app đã chạy thật trên máy chủ
        if n > 0 or force:
            u.brief_last = today
            sent += 1
    db.commit()
    return {"sent": sent, "skipped_already_sent": skipped,
            "opted_in": len(users), "date": today}
