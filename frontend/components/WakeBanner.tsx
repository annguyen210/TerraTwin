"use client";

/**
 * "ĐANG ĐÁNH THỨC MÁY CHỦ" (kiểm A–Z 21/11/2026, P0-2). Render miễn phí ngủ sau 15 phút vắng, thức mất 30–60 giây; người
 * được mời gần như chắc chắn gặp lúc đó. Thay vì "Không kết nối được máy chủ", hiện một dòng nói rõ đang chờ và yêu cầu sẽ
 * tự chạy tiếp. Hai nguồn: (1) mở trang là gọi /api/live — quá 2,5 giây chưa xong thì coi như máy chủ đang thức;
 * (2) mọi yêu cầu đang trong lịch chờ của lib/retry.ts (sự kiện WAKE_EVENT).
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { wakeServer } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { markSuspended, WAKE_EVENT, wakingCount, wakingMessage } from "@/lib/retry";
import type { ServerState } from "@/lib/serverState";

const SLOW_MS = 2500;
const RECHECK_MS = 5 * 60_000;      // đang tạm ngưng: tự hỏi lại 5 phút một lần, thông được thì tắt khối
const PROBE_MS = 20_000;            // còn chậm mà lần dò trước chưa kết luận: dò lại (rà mã PR #158)

async function serverState(): Promise<ServerState> {
  try {
    const r = await fetch("/c/may-chu", { cache: "no-store" });
    return r.ok ? ((await r.json()).state as ServerState) : "waking";
  } catch {
    return "waking";
  }
}

export default function WakeBanner() {
  const { lang, t } = useLang();
  const [waiting, setWaiting] = useState(0);
  const [slowPing, setSlowPing] = useState(false);
  const [paused, setPaused] = useState(false);
  const [back, setBack] = useState(false);
  const [small, setSmallState] = useState(false); // người dùng đã đọc → thu thành một dòng, không che bản đồ
  // Đã thu gọn một lần thì GIỮ thu gọn suốt phiên — trước đây sang trang nào khối cũng bung lại giữa màn hình, trên điện thoại che
  // ~1/3 trang (kiểm production 30/12/2026)
  const OUT_KEY = "tt-outage-small";
  const setSmall = (v: boolean) => { setSmallState(v); try { if (v) sessionStorage.setItem(OUT_KEY, "1"); else sessionStorage.removeItem(OUT_KEY); } catch { /* chế độ riêng tư */ } };
  useEffect(() => { try { if (sessionStorage.getItem(OUT_KEY)) setSmallState(true); } catch { /* chế độ riêng tư */ } }, []);
  const slow = waiting > 0 || slowPing;

  useEffect(() => {
    const on = (e: Event) => setWaiting(Number((e as CustomEvent).detail) || 0);
    window.addEventListener(WAKE_EVENT, on);
    setWaiting(wakingCount());
    let done = false;
    const timer = setTimeout(() => { if (!done) setSlowPing(true); }, SLOW_MS);
    void wakeServer().finally(() => { done = true; clearTimeout(timer); setSlowPing(false); });
    return () => { window.removeEventListener(WAKE_EVENT, on); clearTimeout(timer); };
  }, []);

  // v1.62.0 — máy chủ chậm trả lời: hỏi máy chủ web xem là ĐANG NGỦ (chờ được) hay BỊ ĐÌNH CHỈ (chờ không được)
  useEffect(() => {
    if (!slow || paused) return;
    let live = true;
    const probe = () => void serverState().then((s) => { if (live && s === "suspended") { markSuspended(true); setPaused(true); } });
    probe();
    const id = setInterval(probe, PROBE_MS);
    return () => { live = false; clearInterval(id); };
  }, [slow, paused]);

  useEffect(() => {
    if (!paused) return;
    const id = setInterval(() => {
      void serverState().then((s) => {
        if (s === "suspended") return;
        markSuspended(false); setPaused(false);           // "waking" = máy chủ đang khởi động lại → để lịch đánh thức thường chạy
        if (s === "up") setBack(true);
      });
    }, RECHECK_MS);
    return () => clearInterval(id);
  }, [paused]);

  if (paused && small) return (
    <button type="button" className="tt-wake tt-outage-mini" onClick={() => setSmall(false)}>
      <span className="tt-wake-dot" aria-hidden="true" />{t("Máy chủ dữ liệu đang tạm ngưng — xem những gì vẫn dùng được", "Data server paused — see what still works")}
    </button>
  );
  if (paused) return (
    <aside className="tt-outage" role="alert" aria-labelledby="tt-outage-h">
      <button type="button" className="tt-outage-x" onClick={() => setSmall(true)} aria-label={t("Thu gọn thông báo", "Collapse notice")}>×</button>
      <b id="tt-outage-h">{t("Máy chủ dữ liệu đang tạm ngưng", "The data server is paused")}</b>
      <p>{t("Không phải đang khởi động — chờ hay tải lại trang chưa giúp được. Các phép đo mới (radar, kiểm tin rao, sàng lọc EUDR) sẽ chạy lại khi máy chủ hoạt động; trang tự kiểm lại 5 phút một lần.",
            "Not just waking up — waiting or reloading won't help yet. New measurements (radar, listing checks, EUDR screening) resume when the server is back; this page re-checks every 5 minutes.")}</p>
      <p className="tt-outage-ok">{t("Vẫn dùng được ngay:", "Still works right now:")}{" "}
        <Link href="/so-do">{t("đọc sổ đỏ trên điện thoại", "read a land certificate on your phone")}</Link> ·{" "}
        <Link href="/kiem">{t("kiểm hồ sơ ký số", "check a signed record")}</Link> ·{" "}
        {t("số liệu thửa bạn đã xem trên máy này", "plot figures you viewed before on this device")}</p>
    </aside>
  );
  if (back) return (
    <div className="tt-wake" role="status" aria-live="polite">
      <span className="tt-wake-dot tt-wake-dot-ok" aria-hidden="true" />
      {t("Máy chủ dữ liệu đã hoạt động lại — tải lại trang để lấy số đo mới.", "The data server is back — reload the page for fresh measurements.")}
      <button type="button" className="tt-wake-btn" onClick={() => location.reload()}>{t("Tải lại", "Reload")}</button>
    </div>
  );
  if (!slow) return null;
  return (
    <div className="tt-wake" role="status" aria-live="polite">
      <span className="tt-wake-dot" aria-hidden="true" />
      {wakingMessage(lang)}
    </div>
  );
}
