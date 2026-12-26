"use client";
/**
 * Điểm chặn 1 (ra thị trường, 26/12/2026) — đất đô thị / tán cây dày: radar không nhìn thấy nước, nên hỏi NGƯỜI Ở ĐÓ.
 * Hiện số người đã báo ngập trong 1 km (chỉ khi ≥ 3 người khác nhau — máy chủ tự giữ ngưỡng) và cho người biết chỗ này
 * báo một lần: tháng nào, nước tới đâu. Lời kể được ghi là lời kể, không bao giờ đổi thành "số đo".
 */
import Link from "next/link";
import { useEffect, useState } from "react";
import { Users } from "lucide-react";
import { addObservation, getGroundFlood, getToken, type GroundFlood as GF } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function GroundFlood({ lat, lon }: { lat: number; lon: number }) {
  const { t } = useLang();
  const [g, setG] = useState<GF | null>(null);
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState("");
  const [sev, setSev] = useState<"nhe" | "vua" | "nang">("vua");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setG(null); setOpen(false); setMsg(null); setErr(null);
    getGroundFlood(lat, lon).then((d) => { if (live) setG(d); }).catch(() => { /* máy chủ cũ chưa có API → ẩn khối */ });
    return () => { live = false; };
  }, [lat, lon]);

  if (!g) return null;
  const now = new Date();
  const maxMonth = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;

  async function send() {
    if (!/^\d{4}-\d{2}$/.test(month) || month > maxMonth) { setErr(t("Chọn tháng đã xảy ra ngập (không chọn tháng tương lai).", "Pick the month it flooded (not a future month).")); return; }
    setBusy(true); setErr(null);
    try {
      await addObservation(lat, lon, "flood", `${month}-01`, "occurred", sev,
        t("Báo từ khối \"Người ở đây biết\" (radar không nhìn thấy nước ở điểm này).", "Reported from \"Locals know\" (radar is blind here)."));
      setMsg(t("Đã ghi. Cảm ơn bạn — đủ 3 người báo trong 1 km thì con số sẽ hiện cho mọi người.", "Saved. Thank you — once 3 people report within 1 km the count is shown to everyone."));
      setOpen(false);
      setG(await getGroundFlood(lat, lon));
    } catch (e) {
      setErr(e instanceof Error ? e.message : t("Không gửi được.", "Could not send."));
    } finally { setBusy(false); }
  }

  return (
    <div className={`gf${g.enough ? " has" : ""}`} role="note">
      <p className="gf-head"><Users size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> <b>{t("Người ở đây biết", "Locals know")}</b></p>
      <p className="gf-text">{g.text}</p>
      {msg && <p className="gf-ok" role="status">{msg}</p>}
      {g.mine && !msg && <p className="gf-ok">{t("Bạn đã báo ngập quanh đây.", "You have reported flooding near here.")}</p>}
      {!open && !g.mine && !msg && (
        getToken()
          ? <button type="button" className="bat-btn ghost" onClick={() => setOpen(true)}>{t("Tôi biết chỗ này từng ngập", "I know this place has flooded")}</button>
          : <p className="gf-hint">{t("Bạn biết chỗ này từng ngập? ", "Know this place has flooded? ")}<Link href="/tai-khoan">{t("Đăng nhập", "Sign in")}</Link>{t(" để báo — một lần, 10 giây.", " to report — once, 10 seconds.")}</p>
      )}
      {open && (
        <div className="gf-form">
          <label>{t("Tháng ngập", "Month")}
            <input type="month" value={month} max={maxMonth} onChange={(e) => setMonth(e.target.value)} />
          </label>
          <label>{t("Nước tới", "Water reached")}
            <select value={sev} onChange={(e) => setSev(e.target.value as "nhe" | "vua" | "nang")}>
              <option value="nhe">{t("Mắt cá", "Ankle")}</option>
              <option value="vua">{t("Đầu gối", "Knee")}</option>
              <option value="nang">{t("Quá đầu gối", "Above the knee")}</option>
            </select>
          </label>
          <button type="button" className="bat-btn" disabled={busy} onClick={send}>{busy ? t("Đang gửi…", "Sending…") : t("Gửi", "Send")}</button>
          <button type="button" className="bat-btn ghost" onClick={() => setOpen(false)}>{t("Huỷ", "Cancel")}</button>
        </div>
      )}
      {err && <p className="bat-err" role="alert">{err}</p>}
    </div>
  );
}
