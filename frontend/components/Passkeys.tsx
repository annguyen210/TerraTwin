"use client";
import { KeyRound } from "lucide-react";

/** Trang Tài khoản → Bảo mật: thêm / xoá passkey (vân tay, khuôn mặt, mã khoá màn hình). Lõi ở lib/passkey.ts. */
import { useEffect, useState } from "react";
import { BASE as API, getToken } from "@/lib/api";
import { addPasskey, isCancel, passkeySupported, type PasskeyInfo } from "@/lib/passkey";
import { useLang } from "@/lib/i18n";



export default function Passkeys() {
  const { t } = useLang();
  const [list, setList] = useState<PasskeyInfo[] | null>(null);
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const headers = () => ({ Authorization: `Bearer ${getToken() ?? ""}` });
  const load = () => fetch(`${API}/api/auth/passkeys`, { headers: headers() })
    .then((r) => (r.ok ? r.json() : { passkeys: [] })).then((d) => setList(d.passkeys)).catch(() => setList([]));
  useEffect(() => { setOk(passkeySupported()); load(); }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  async function add() {
    setBusy(true); setMsg(null);
    try {
      await addPasskey();
      setMsg(t("Đã thêm. Lần sau bấm \"Đăng nhập bằng vân tay / khuôn mặt\" — không cần mật khẩu.",
               "Added. Next time press \"Sign in with fingerprint / face\" — no password needed."));
      load();
    } catch (e) {
      setMsg(isCancel(e) ? t("Đã huỷ.", "Cancelled.") : `${(e as Error).message}`);
    } finally { setBusy(false); }
  }
  async function remove(k: PasskeyInfo) {
    setMsg(null);
    const r = await fetch(`${API}/api/auth/passkeys/${k.id}`, { method: "DELETE", headers: headers() }).catch(() => null);
    if (r?.ok) load(); else setMsg(t("Không xoá được — thử lại.", "Couldn't remove — try again."));
  }
  const when = (iso: string | null) => (iso ? new Date(iso + (iso.endsWith("Z") ? "" : "Z")).toLocaleDateString("vi-VN") : "—");

  return (
    <div className="pkey-box">
      <h3 className="ws-hint">{t("Passkey — đăng nhập bằng vân tay / khuôn mặt", "Passkeys — sign in with fingerprint / face")}</h3>
      <p className="ws-hint">{t("Không cần nhớ mật khẩu. Vân tay, khuôn mặt KHÔNG gửi lên TerraTwin — điện thoại chỉ gửi chữ ký số; trang giả mạo TerraTwin không dùng được passkey này.",
                                "No password to remember. Your fingerprint/face never leaves the phone — it only sends a digital signature; fake TerraTwin sites can't use it.")}</p>
      {list && list.length > 0 && (
        <ul className="pkey-list">{list.map((k) => (
          <li key={k.id}>
            <span><KeyRound size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {k.name}{k.backed_up ? t(" · đồng bộ đám mây", " · cloud-synced") : ""}
              <small> · {t("thêm", "added")} {when(k.created_at)} · {t("dùng gần nhất", "last used")} {when(k.last_used_at)}</small></span>
            <button type="button" className="ws-link" onClick={() => remove(k)}>{t("xoá", "remove")}</button>
          </li>))}</ul>
      )}
      {ok ? (
        <button type="button" className="bat-btn ghost" onClick={add} disabled={busy}>
          {busy ? t("Đang chờ thiết bị…", "Waiting for device…") : t("Thêm passkey cho thiết bị này", "Add a passkey for this device")}</button>
      ) : (
        <p className="ws-hint">{t("Trình duyệt này chưa hỗ trợ passkey — dùng Chrome, Safari hoặc Edge bản mới.", "This browser doesn't support passkeys — use a recent Chrome, Safari or Edge.")}</p>
      )}
      {msg && <p className="ws-hint" role="status">{msg}</p>}
    </div>
  );
}
