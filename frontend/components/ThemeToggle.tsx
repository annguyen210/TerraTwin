"use client";

/**
 * Nút ☀/🌙 (30/11/2026) — giao diện sáng cho người dùng ngoài trời nắng; mặc định vẫn tối. Lựa chọn lưu trên máy (tt-theme);
 * app/layout.tsx đặt data-theme TRƯỚC khi vẽ trang nên không nháy màu khi tải lại. Màu ở app/theme-light.css.
 */
import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { useLang } from "@/lib/i18n";

type Theme = "dark" | "light";
const KEY = "tt-theme";
const META_DARK = "#0e1720", META_LIGHT = "#f3f6f4";

function apply(th: Theme) {
  const root = document.documentElement;
  if (th === "light") root.dataset.theme = "light";
  else delete root.dataset.theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", th === "light" ? META_LIGHT : META_DARK);
}

export default function ThemeToggle() {
  const { t } = useLang();
  const [th, setTh] = useState<Theme>("dark");
  useEffect(() => { setTh(document.documentElement.dataset.theme === "light" ? "light" : "dark"); }, []);
  function flip() {
    const next: Theme = th === "light" ? "dark" : "light";
    setTh(next);
    apply(next);
    try { localStorage.setItem(KEY, next); } catch { /* chế độ riêng tư: chỉ đổi phiên này */ }
  }
  const label = th === "light" ? t("Chuyển sang giao diện tối", "Switch to dark theme") : t("Chuyển sang giao diện sáng (dễ đọc ngoài nắng)", "Switch to light theme (easier in sunlight)");
  return (
    <button type="button" className="tt-theme" onClick={flip} aria-label={label} title={label}>
      {th === "light" ? <Moon size={16} aria-hidden="true" /> : <Sun size={16} aria-hidden="true" />}
    </button>
  );
}
