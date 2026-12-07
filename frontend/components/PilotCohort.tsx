"use client";

/**
 * ĐỢT THÍ ĐIỂM (7/12/2026). PilotCapture (gắn ở layout): mở link mời ?dot=MÃ → kiểm mã có thật trên máy chủ rồi mới lưu, và
 * gắn tài khoản vào đợt khi đã/vừa đăng nhập. PilotBanner: dòng chào trên /thi-diem và /dung-thu để người được mời biết
 * phiếu của mình tính vào đợt nào.
 */
import { useEffect, useState } from "react";
import { pilotCohortInfo, type PilotCohortInfo } from "@/lib/api";
import { currentCohort, joinIfNeeded, normCode, saveCohort } from "@/lib/pilot";
import { useLang } from "@/lib/i18n";

export function PilotCapture() {
  useEffect(() => {
    const fromUrl = normCode(new URLSearchParams(window.location.search).get("dot"));
    (async () => {
      if (fromUrl && fromUrl !== currentCohort()) {
        const info = await pilotCohortInfo(fromUrl).catch(() => null);
        if (info) saveCohort(info.code);
      }
      await joinIfNeeded();
    })();
    const on = () => { void joinIfNeeded(); };
    window.addEventListener("tt-auth", on);
    return () => window.removeEventListener("tt-auth", on);
  }, []);
  return null;
}

export function PilotBanner() {
  const { t } = useLang();
  const [info, setInfo] = useState<PilotCohortInfo | null>(null);
  useEffect(() => {
    const code = normCode(new URLSearchParams(window.location.search).get("dot")) || currentCohort();
    if (!code) return;
    let live = true;
    pilotCohortInfo(code).then((i) => { if (live) setInfo(i); }).catch(() => {});
    return () => { live = false; };
  }, []);
  if (!info) return null;
  return (
    <p className="doc-note pk-noprint" role="status">
      {t(`Bạn đang tham gia đợt thí điểm: ${info.name}${info.region ? ` (${info.region})` : ""}. Phiếu góp ý của bạn được tính vào đợt này — chỉ số tổng, không tên.`,
         `You are part of the pilot: ${info.name}${info.region ? ` (${info.region})` : ""}. Your feedback counts toward this pilot — totals only, no names.`)}
    </p>
  );
}
