"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { getToken, googleConfig, login, loginGoogle, register, setToken, type AuthUser, type LoginError } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { useServerPaused } from "@/lib/serverPaused";
import { isCancel, loginWithPasskey, passkeySupported } from "@/lib/passkey";
import { ChevronDown, LayoutDashboard, LogIn, LogOut, UserRound, KeyRound } from "lucide-react";

const ROLE_VI: Record<string, string> = { admin: "Quản trị", coop: "Hợp tác xã", user: "Người dùng" };
const ROLE_EN: Record<string, string> = { admin: "Admin", coop: "Co-op", user: "User" };

export default function Account({
  user,
  onAuth,
}: {
  user: AuthUser | null;
  onAuth: (u: AuthUser | null) => void;
}) {
  const { t } = useLang();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [open, setOpen] = useState(false);
  const [checking, setChecking] = useState(false);
  const paused = useServerPaused();
  // máy chủ chạy lại sau khi bị đình chỉ: hồ sơ không tự nạp lại (lần tải đầu đã hết giờ) → mời tải lại thay vì rơi về "Đăng nhập" (rà mã PR #165)
  const [wasPaused, setWasPaused] = useState(false);
  useEffect(() => { if (paused) setWasPaused(true); }, [paused]);
  useEffect(() => {
    if (user || !getToken()) { setChecking(false); return; }
    setChecking(true);
    // 29/11/2026: 12 s → 95 s — khớp fetchMeRetry (máy chủ miễn phí thức dậy 30–60 s). Token bị xoá (401 = phiên hết hạn
    // thật) thì về nút đăng nhập NGAY, không chờ hết giờ.
    const tm = setTimeout(() => setChecking(false), 95_000);
    const onAuth = () => { if (!getToken()) setChecking(false); };
    window.addEventListener("tt-auth", onAuth);
    return () => { clearTimeout(tm); window.removeEventListener("tt-auth", onAuth); };
  }, [user]);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [otpNeeded, setOtpNeeded] = useState(false);   // GĐ7 — tài khoản bật hai lớp
  const [otp, setOtp] = useState("");
  const [gCred, setGCred] = useState<string | null>(null);   // 6/12/2026 — đăng nhập Google đang chờ mã hai lớp
  // 30/11/2026: nút "Tạo tài khoản / Đăng nhập" trong trang (components/GuestPreview) mở thẳng form này.
  useEffect(() => {
    const on = (e: Event) => {
      const m = (e as CustomEvent<string>).detail;
      setMode(m === "login" ? "login" : "register");
      setOpen(true);
    };
    window.addEventListener("tt-open-login", on);
    return () => window.removeEventListener("tt-open-login", on);
  }, []);
  const [pkOk, setPkOk] = useState(false);              // 29/11/2026 — đăng nhập bằng vân tay / khuôn mặt
  useEffect(() => { setPkOk(passkeySupported()); }, []);

  async function withPasskey() {
    setBusy(true);
    setErr(null);
    try {
      const r = await loginWithPasskey();
      setToken(r.access_token);
      onAuth(r.user);
      setOpen(false);
    } catch (e) {
      if (!isCancel(e)) setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function withGoogle(credential: string, code?: string) {
    setBusy(true);
    setErr(null);
    try {
      const r = await loginGoogle(credential, code);
      setToken(r.access_token);
      onAuth(r.user);
      setOpen(false);
      setGCred(null);
      setOtp("");
      setOtpNeeded(false);
    } catch (e) {
      if ((e as LoginError).otpRequired) { setGCred(credential); setMode("login"); setOtpNeeded(true); }
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (gCred) { await withGoogle(gCred, otp.trim()); return; }
    setBusy(true);
    setErr(null);
    try {
      const r =
        mode === "login"
          ? await login(email.trim(), password, otpNeeded ? otp.trim() : undefined)
          : await register(email.trim(), password, name.trim());
      setToken(r.access_token);
      onAuth(r.user);
      setOpen(false);
      setPassword("");
      setOtp("");
      setOtpNeeded(false);
    } catch (e) {
      if ((e as LoginError).otpRequired) setOtpNeeded(true);
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    setToken(null);
    onAuth(null);
  }

  if (user) return <AccountMenu user={user} onLogout={logout} />;

  // Kiểm A–Z 24/11/2026: có phiên đăng nhập (token) nhưng hồ sơ chưa tải xong → trước đây nháy nút "Đăng nhập" ở MỖI lần
  // chuyển trang (lâu hơn khi máy chủ đang thức dậy), người dùng tưởng bị đăng xuất. Hiện chỗ giữ chỗ trung tính; quá 12 giây
  // (phiên hết hạn / máy chủ không trả lời) mới về nút đăng nhập.
  // Máy chủ dữ liệu bị đình chỉ mà máy vẫn giữ phiên: KHÔNG đổi thành nút "Đăng nhập" (người dùng tưởng bị đăng xuất, đăng nhập lại
  // cũng không được) — nói rõ là đang chờ máy chủ (kiểm production 30/12/2026)
  // (phiên có thể đã hết hạn trong lúc ngừng — chưa hỏi được máy chủ nên KHÔNG khẳng định "đã đăng nhập", chỉ nói "tài khoản · chờ máy chủ")
  if (paused && getToken() && !open) {
    return (
      <div className="acct">
        <span className="acct-in acct-wait acct-paused" role="status" title={t("Phiên đăng nhập trên máy này được giữ; tài khoản hiện lại khi máy chủ dữ liệu chạy lại.",
                                                                  "The session on this device is kept; the account returns when the data server is back.")}>
          <UserRound size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Tài khoản · chờ máy chủ", "Account · server paused")}
        </span>
      </div>
    );
  }
  if (wasPaused && !paused && getToken() && !open) {
    return (
      <div className="acct">
        <button type="button" className="acct-in acct-paused" onClick={() => location.reload()}>
          <UserRound size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Máy chủ đã chạy lại · tải tài khoản", "Server back · reload account")}
        </button>
      </div>
    );
  }

  if (checking && !open) {
    return (
      <div className="acct">
        <span className="acct-in acct-wait" role="status" aria-busy="true">{t("Đang tải tài khoản…", "Loading account…")}</span>
      </div>
    );
  }

  if (!open) {
    return (
      <div className="acct">
        <button className="acct-in" onClick={() => setOpen(true)}>
          <LogIn size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Đăng nhập", "Log in")}
        </button>
        <p className="acct-hint">
          {t("Chưa đăng nhập vẫn phân tích được — chỉ không lưu được danh mục.",
             "You can analyze without logging in — you just can't save a portfolio.")}
        </p>
      </div>
    );
  }

  return (
    <form className="acct acct-form" onSubmit={submit}>
      <div className="acct-tabs">
        <button
          type="button"
          className={mode === "login" ? "on" : ""}
          onClick={() => setMode("login")}
        >
          {t("Đăng nhập", "Log in")}
        </button>
        <button
          type="button"
          className={mode === "register" ? "on" : ""}
          onClick={() => setMode("register")}
        >
          {t("Đăng ký", "Sign up")}
        </button>
      </div>

      {mode === "register" && (
        <input
          placeholder={t("Tên của bạn", "Your name")}
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={120}
        />
      )}
      {!gCred && <GoogleButton onCredential={withGoogle} />}
      {!gCred && <><input
        type="email"
        placeholder="Email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        required
      />
      <input
        type="password"
        placeholder={mode === "register"
          ? t("Mật khẩu (≥8 ký tự, có chữ và số)", "Password (≥8 chars, letters + digits)")
          : t("Mật khẩu", "Password")}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
        minLength={mode === "register" ? 8 : undefined}
      /></>}
      {mode === "login" && otpNeeded && (
        <input
          inputMode="numeric"
          autoComplete="one-time-code"
          aria-label={t("Mã xác thực hai lớp", "Two-factor code")}
          placeholder={t("Mã 6 số trong ứng dụng Authenticator (hoặc mã khôi phục)", "6-digit code from your Authenticator app (or a recovery code)")}
          value={otp}
          onChange={(e) => setOtp(e.target.value)}
          maxLength={32}
          required
          autoFocus
        />
      )}
      {mode === "login" && !gCred && (
        <a className="acct-forgot" href="/forgot">{t("Quên mật khẩu?", "Forgot password?")}</a>
      )}
      {err && <p className="acct-err">{err}</p>}
      {mode === "login" && pkOk && !gCred && (
        <button type="button" className="acct-passkey" onClick={withPasskey} disabled={busy}>
          <KeyRound size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Đăng nhập bằng vân tay / khuôn mặt", "Sign in with fingerprint / face")}
        </button>
      )}
      <div className="acct-actions">
        <button type="submit" disabled={busy}>
          {busy ? t("Đang xử lý…", "Working…")
                : mode === "login" ? t("Đăng nhập", "Log in") : t("Tạo tài khoản", "Create account")}
        </button>
        <button type="button" className="ghost" onClick={() => setOpen(false)}>
          {t("Đóng", "Close")}
        </button>
      </div>
    </form>
  );
}


/** Bấm tên tài khoản → menu: ai đang đăng nhập, vai trò (nói bằng lời), Tài khoản của tôi, Quản trị (nếu có quyền), Đăng xuất. */
function AccountMenu({ user, onLogout }: { user: AuthUser; onLogout: () => void }) {
  const { t, lang } = useLang();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close); document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);
  const role = user.role ?? "user";
  return (
    <div className="acct acct-menu-wrap" ref={box}>
      <button type="button" className="acct-who acct-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className={`acct-dot role-${role}`} />
        <span className="acct-mail" title={user.email}>{user.name || user.email}</span>
        {role !== "user" && <span className={`acct-role role-${role}`}>{(lang === "en" ? ROLE_EN : ROLE_VI)[role] ?? role}</span>}
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <div className="acct-menu" role="menu">
          <div className="acct-menu-head">
            <b>{user.name || t("(chưa đặt tên)", "(no name)")}</b>
            <span>{user.email}</span>
            <small>{t("Vai trò", "Role")}: {(lang === "en" ? ROLE_EN : ROLE_VI)[role] ?? role}
              {" · "}{user.email_verified ? t("email đã xác thực", "email verified") : t("email chưa xác thực", "email not verified")}
              {" · "}{user.totp_enabled ? t("hai lớp: bật", "2FA: on") : t("hai lớp: chưa bật", "2FA: off")}</small>
          </div>
          <Link href="/tai-khoan" role="menuitem" className="acct-menu-item" onClick={() => setOpen(false)}>
            <UserRound size={16} aria-hidden="true" /> {t("Tài khoản của tôi — thông tin, dữ liệu, lịch sử", "My account — details, data, history")}</Link>
          {(role === "admin" || role === "coop") && (
            <Link href="/admin" role="menuitem" className="acct-menu-item" onClick={() => setOpen(false)}>
              <LayoutDashboard size={16} aria-hidden="true" /> {role === "admin" ? t("Trang quản trị", "Admin page") : t("Hợp tác xã", "Co-op")}</Link>
          )}
          <button type="button" role="menuitem" className="acct-menu-item" onClick={() => { setOpen(false); onLogout(); }}>
            <LogOut size={16} aria-hidden="true" /> {t("Đăng xuất", "Log out")}</button>
        </div>
      )}
    </div>
  );
}

type GoogleId = {
  initialize: (o: { client_id: string; callback: (r: { credential: string }) => void; ux_mode?: string; use_fedcm_for_button?: boolean }) => void;
  renderButton: (el: HTMLElement, o: Record<string, string | number>) => void;
};

/** Nút "Tiếp tục với Google" (Google Identity Services). Chỉ tải script của Google khi máy chủ đã bật — chưa cấu hình thì
 *  không hiện gì, không gọi tới Google. Máy chủ tự kiểm ID token (backend/app/services/google_auth.py). */
function GoogleButton({ onCredential }: { onCredential: (credential: string) => void }) {
  const { lang } = useLang();
  const box = useRef<HTMLDivElement>(null);
  const cb = useRef(onCredential);
  cb.current = onCredential;
  const [cid, setCid] = useState<string | null>(null);
  useEffect(() => {
    let off = false;
    googleConfig().then((c) => { if (!off && c.enabled && c.client_id) setCid(c.client_id); }).catch(() => { /* máy chủ ngủ: bỏ qua */ });
    return () => { off = true; };
  }, []);
  useEffect(() => {
    if (!cid) return;
    const gid = () => (window as unknown as { google?: { accounts?: { id?: GoogleId } } }).google?.accounts?.id;
    const draw = () => {
      const g = gid();
      if (!g || !box.current) return;
      g.initialize({ client_id: cid, callback: (r) => cb.current(r.credential), ux_mode: "popup", use_fedcm_for_button: true });
      g.renderButton(box.current, { theme: "outline", size: "large", text: "continue_with", shape: "pill",
                                    locale: lang === "en" ? "en" : "vi", width: 280 });
    };
    if (gid()) { draw(); return; }
    let s = document.getElementById("gsi-client") as HTMLScriptElement | null;
    if (!s) {
      s = document.createElement("script");
      s.id = "gsi-client";
      s.src = "https://accounts.google.com/gsi/client";
      s.async = true;
      document.head.appendChild(s);
    }
    s.addEventListener("load", draw);
    return () => s?.removeEventListener("load", draw);
  }, [cid, lang]);
  if (!cid) return null;
  return <div className="acct-google" ref={box} />;
}
