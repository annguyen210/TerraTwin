"use client";

// v1.62.2 (rà mã PR #160) — trạng thái "máy chủ dữ liệu bị đình chỉ" dạng HOOK: khối nào đã báo lỗi sẽ vẽ lại khi WakeBanner phát hiện
// đình chỉ (hoặc khi máy chủ hoạt động lại), thay vì giữ nguyên lời "đang thức dậy" lúc vẽ lần đầu.
import { useEffect, useState } from "react";
import { isSuspended, SUSPEND_EVENT } from "@/lib/retry";

export function useServerPaused(): boolean {
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    const on = () => setPaused(isSuspended());
    on();
    window.addEventListener(SUSPEND_EVENT, on);
    return () => window.removeEventListener(SUSPEND_EVENT, on);
  }, []);
  return paused;
}
