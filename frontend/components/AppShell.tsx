"use client";

/**
 * KHUNG ỨNG DỤNG — một thanh điều hướng cho MỌI trang (thay cho mỗi trang một kiểu đầu
 * trang), và trên điện thoại một THANH TAB DƯỚI ĐÁY như ứng dụng dùng hằng ngày:
 * Hôm nay · Thửa đất · So sánh · Kiểm · Doanh nghiệp. Trang nào đang mở thì sáng lên.
 *
 * Trục chính là HỒ SƠ ĐẤT (báo cáo kiểm toàn bộ 12/10/2026, mục 9): trước đây 2/5 mục là EUDR + Lô hàng nên
 * người dùng đất tưởng đây là phần mềm xuất khẩu cà phê. EUDR, lô hàng, sàng lọc hàng loạt gom vào "Doanh nghiệp".
 */

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Building2, CalendarCheck, Columns2, Cpu, LayoutDashboard, Map as MapIcon, Search, ShieldCheck } from "lucide-react";
import CommandPalette, { openCommandPalette } from "@/components/CommandPalette";
import Account from "@/components/Account";
import InstallApp from "@/components/InstallApp";
import { fetchMeRetry, getToken, trackEvent, type AuthUser } from "@/lib/api";
import { returnViaAlert } from "@/lib/returnAlert";
import { LangToggle, useLang } from "@/lib/i18n";
import ThemeToggle from "@/components/ThemeToggle";
import SiteFooter from "@/components/SiteFooter";
import OrbitBackdrop from "@/components/OrbitBackdrop";

const NAV = [
  { href: "/hom-nay", vi: "Hôm nay", en: "Today", icon: CalendarCheck },
  { href: "/", vi: "Thửa đất", en: "Land", icon: MapIcon },
  { href: "/so-sanh", vi: "So sánh", en: "Compare", icon: Columns2 },
  { href: "/kiem", vi: "Kiểm", en: "Verify", icon: ShieldCheck },
  { href: "/eudr", vi: "Doanh nghiệp", en: "Business", icon: Building2 },
  // 9/12/2026: phần phía sau (API, mô hình AI, radar, ký số) hiện ra thành một mục — chỉ trên máy tính; điện thoại giữ 5 tab
  { href: "/he-thong", vi: "Hệ thống", en: "System", icon: Cpu, desktopOnly: true },
];
/** Các trang thuộc mục "Doanh nghiệp" (EUDR, lô hàng, sàng lọc hàng loạt, bên mua, thí điểm). */
export const BIZ_PATHS = ["/eudr", "/lo", "/batch", "/buyer", "/thi-diem", "/danh-muc", "/chi-so-bao-hiem", "/thuc-dia"];

function active(path: string, href: string) {
  if (href === "/") return path === "/" || path.startsWith("/plot");
  if (href === "/eudr") return BIZ_PATHS.some((p) => path.startsWith(p));
  return path.startsWith(href);
}

export default function AppShell({ children, user: userProp, onAuth, extra, wide = false }: {
  children: ReactNode;
  user?: AuthUser | null;
  onAuth?: (u: AuthUser | null) => void;
  extra?: ReactNode;
  wide?: boolean;
}) {
  const { t } = useLang();
  const path = usePathname() || "/";
  const [ownUser, setOwnUser] = useState<AuthUser | null>(null);
  const controlled = userProp !== undefined;
  // v1.70.0 — mở lại TerraTwin từ link trong tin cảnh báo (?src=alert&via=email|text|ntfy|push) → đếm ẩn danh MỘT lần mỗi link:
  // đo được cảnh báo có kéo người dùng quay lại thật không (trang quản trị: "quay lại nhờ cảnh báo")
  useEffect(() => {
    const via = returnViaAlert(window.location.search);
    if (!via) return;
    const key = `tt-ret-${window.location.pathname}${window.location.search}`;       // có &a=<id cảnh báo>: mỗi tin đếm riêng
    // bỏ src / via / a khỏi thanh địa chỉ ngay — nút "Chia sẻ" chép URL sạch, người được chia sẻ không bị đếm là "quay lại nhờ cảnh
    // báo" (rà mã PR #172)
    try {
      const u = new URL(window.location.href);
      ["src", "via", "a"].forEach((k) => u.searchParams.delete(k));
      window.history.replaceState(window.history.state, "", u.pathname + u.search + u.hash);
    } catch { /* bỏ qua */ }
    // chờ lượt tải tài khoản đặt cờ quản trị (tt_admin) rồi mới đếm — lượt mở của quản trị không vào số (rà mã PR #172)
    const tm = window.setTimeout(() => {
      try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, "1"); } catch { /* chế độ riêng tư */ }
      trackEvent("return_alert", { via });
    }, 3000);
    return () => window.clearTimeout(tm);
  }, []);

  useEffect(() => {
    if (controlled) return;
    const load = () => { if (getToken()) fetchMeRetry().then(setOwnUser).catch(() => setOwnUser(null)); else setOwnUser(null); };
    load();
    window.addEventListener("tt-auth", load);
    return () => window.removeEventListener("tt-auth", load);
  }, [controlled]);
  const user = controlled ? userProp : ownUser;
  const setUser = (u: AuthUser | null) => { if (onAuth) onAuth(u); if (!controlled) setOwnUser(u); };

  return (
    <div className="tt-app">
      <OrbitBackdrop />
      <header className="tt-top">
        <div className={`tt-top-in ${wide ? "wide" : ""}${extra ? " has-extra" : ""}`}>
          <Link href="/" className="tt-brand" aria-label="TerraTwin">
            <span className="tt-logo" aria-hidden="true"><span /></span>
            <b>TerraTwin</b>
          </Link>
          <nav className="tt-nav" aria-label={t("Điều hướng chính", "Main navigation")}>
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className={active(path, n.href) ? "on" : ""} aria-current={active(path, n.href) ? "page" : undefined}
                    aria-label={t(n.vi, n.en)} title={t(n.vi, n.en)}>
                <n.icon size={16} strokeWidth={2} aria-hidden="true" /> <span className="tt-nav-l">{t(n.vi, n.en)}</span>
              </Link>
            ))}
          </nav>
          <div className="tt-actions">
            {extra}
            {(user?.role === "admin" || user?.role === "coop") && (
              <Link href="/admin" className={`tt-admin ${path.startsWith("/admin") ? "on" : ""}`} title={t("Trang quản trị", "Admin page")} aria-label={t("Trang quản trị", "Admin page")}>
                <LayoutDashboard size={15} aria-hidden="true" /> <span>{t("Quản trị", "Admin")}</span>
              </Link>
            )}
            <button type="button" className="tt-cmdk" onClick={openCommandPalette}
                    aria-label={t("Tìm trang hoặc dán toạ độ (Ctrl+K)", "Find a page or paste coordinates (Ctrl+K)")} title="Ctrl+K">
              <Search size={15} aria-hidden="true" /><span className="tt-cmdk-ph">{t("Tìm trang hoặc dán toạ độ", "Find a page or paste coordinates")}</span><kbd>Ctrl K</kbd>
            </button>
            <ThemeToggle />
            <LangToggle />
            <Account user={user} onAuth={setUser} />
          </div>
        </div>
      </header>
      <div className="tt-page">{children}{!wide && <SiteFooter />}</div>
      <CommandPalette admin={user?.role === "admin"} />
      <InstallApp />
      <nav className="tt-tabbar" aria-label={t("Điều hướng", "Navigation")}>
        {NAV.filter((n) => !("desktopOnly" in n)).map((n) => (
          <Link key={n.href} href={n.href} className={active(path, n.href) ? "on" : ""} aria-current={active(path, n.href) ? "page" : undefined}>
            <n.icon size={20} strokeWidth={2} aria-hidden="true" />
            <span>{t(n.vi, n.en)}</span>
          </Link>
        ))}
      </nav>
    </div>
  );
}
