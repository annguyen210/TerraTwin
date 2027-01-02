"use client";

/**
 * TẮT EMAIL CẢNH BÁO (v1.70.0) — link ở cuối mỗi email cảnh báo. Trang có NÚT BẤM (POST), không tự tắt khi mở: bộ lọc thư của nhà
 * mạng / Gmail hay tự mở link trong thư để quét — GET mà tắt thì người dùng bị tắt nhầm mà không biết.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { BellOff } from "lucide-react";
import AppShell from "@/components/AppShell";
import { channelUnsubscribe } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function Unsubscribe() {
  const { t } = useLang();
  const [tok, setTok] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setTok(new URLSearchParams(window.location.search).get("t")); }, []);

  async function off() {
    if (!tok) return;
    setBusy(true); setErr(null);
    try { setDone((await channelUnsubscribe(tok)).message); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <AppShell>
      <main className="bat-wrap eu-wrap">
        <h1><BellOff size={24} aria-hidden="true" className="ui-ic" /> {t("Tắt email cảnh báo", "Turn off alert emails")}</h1>
        {!done && (
          <section className="bat-card">
            <p className="doc-lede">{t("Bấm nút dưới đây để TerraTwin ngừng gửi email cảnh báo về các thửa bạn đã lưu. Thửa vẫn được lưu; bạn bật lại được ở Danh mục thửa → Kênh nhận cảnh báo.",
                                       "Tap below to stop TerraTwin alert emails about your saved plots. Your plots stay saved; you can turn emails back on under Portfolio → Alert channels.")}</p>
            {tok
              ? <button type="button" className="bat-btn" onClick={() => void off()} disabled={busy}>
                  <BellOff size={16} aria-hidden="true" /> {busy ? t("Đang tắt…", "Turning off…") : t("Tắt email cảnh báo", "Turn off alert emails")}
                </button>
              : <p className="bat-err">{t("Link thiếu mã — mở đúng link ở cuối email cảnh báo.", "The link has no code — open the exact link at the bottom of the alert email.")}</p>}
            {err && <p className="bat-err" role="alert">{err}</p>}
          </section>
        )}
        {done && (
          <section className="bat-card" aria-live="polite">
            <p className="doc-lede">{done}</p>
            <p className="ws-hint">{t("Vẫn muốn biết khi thửa có nguy cơ? Nối Telegram bằng một lần bấm, hoặc bật lại email, ở phần Kênh nhận cảnh báo.", "Still want to know when a plot is at risk? Connect Telegram in one tap, or turn email back on, under Alert channels.")}{" "}
              <Link href="/danh-muc#kenh">{t("Kênh nhận cảnh báo →", "Alert channels →")}</Link></p>
          </section>
        )}
      </main>
    </AppShell>
  );
}
