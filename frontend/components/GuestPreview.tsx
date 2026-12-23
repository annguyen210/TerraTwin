"use client";

/**
 * Khối cho khách CHƯA đăng nhập ở các công cụ cần tài khoản (30/11/2026) — trước đây chỉ một dòng "Cần đăng nhập" giữa trang trống,
 * khách (và giám khảo) không biết công cụ làm ra cái gì. Nay: 3 bước bằng lời thường, những gì nhận được, nút mở thẳng form đăng nhập
 * trên thanh đầu trang (sự kiện tt-open-login — components/Account.tsx nghe), và việc làm được ngay không cần tài khoản (nếu có).
 */
import type { ReactNode } from "react";
import { LogIn } from "lucide-react";
import { useLang } from "@/lib/i18n";

export type GuestStep = { vi: string; en: string };

export function openLogin(mode: "login" | "register" = "register") {
  window.scrollTo({ top: 0, behavior: "smooth" });
  window.dispatchEvent(new CustomEvent("tt-open-login", { detail: mode }));
}

export default function GuestPreview({ why, steps, gets, extra }: {
  why: GuestStep; steps: GuestStep[]; gets: GuestStep[]; extra?: ReactNode;
}) {
  const { t } = useLang();
  return (
    <section className="gp" aria-label={t("Công cụ này làm gì", "What this tool does")}>
      <ol className="gp-steps">
        {steps.map((s, i) => (
          <li key={i}><span className="gp-n">{i + 1}</span><span>{t(s.vi, s.en)}</span></li>
        ))}
      </ol>
      <div className="gp-gets">
        <b>{t("Bạn nhận được", "You get")}</b>
        <ul>{gets.map((g, i) => <li key={i}>{t(g.vi, g.en)}</li>)}</ul>
      </div>
      <div className="gp-cta">
        <button type="button" className="bat-btn" onClick={() => openLogin("register")}>
          <LogIn size={16} aria-hidden="true" /> {t("Tạo tài khoản miễn phí", "Create a free account")}
        </button>
        <button type="button" className="bat-btn ghost" onClick={() => openLogin("login")}>{t("Đã có tài khoản — đăng nhập", "I have an account — sign in")}</button>
        {extra}
      </div>
      <p className="gp-why">{t(why.vi, why.en)}</p>
    </section>
  );
}

/** Khung chờ lúc còn đang hỏi máy chủ "đã đăng nhập chưa" (23/12/2026). Trước đây trang vẽ ngay phần mời khách ("Tạo tài khoản
 *  miễn phí") rồi 1–2 giây sau mới đổi sang giao diện người đã đăng nhập — người dùng thấy chớp, tưởng bị đăng xuất. */
export function AuthWait() {
  const { t } = useLang();
  return (
    <div className="pg-wait" role="status" aria-live="polite">
      <span aria-hidden="true" /><span aria-hidden="true" /><span aria-hidden="true" />
      <small>{t("Đang kiểm tài khoản…", "Checking your account…")}</small>
    </div>
  );
}
