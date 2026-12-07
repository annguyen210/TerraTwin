"use client";

/**
 * KẾT QUẢ ĐỢT THÍ ĐIỂM — /thi-diem/ket-qua?dot=MÃ (7/12/2026). Số đếm thẳng từ cơ sở dữ liệu lúc mở trang
 * (backend/app/services/pilot_report.py): tài khoản, người quay lại, việc đã làm, phiếu góp ý, thời gian tiết kiệm.
 * Ai cũng mở được KHI quản trị đã bật công khai; quản trị luôn xem được. Chỉ số tổng — không tên, không email.
 */
import { useEffect, useState } from "react";
import { Printer } from "lucide-react";
import AppShell from "@/components/AppShell";
import { pilotReport, type PilotReport } from "@/lib/api";
import { normCode } from "@/lib/pilot";
import { useLang } from "@/lib/i18n";

export default function PilotResultPage() {
  const { t, lang } = useLang();
  const [r, setR] = useState<PilotReport | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const code = normCode(new URLSearchParams(window.location.search).get("dot"));
    if (!code) { setErr(t("Thiếu mã đợt thí điểm trong đường dẫn (?dot=MÃ).", "Missing pilot code in the link (?dot=CODE).")); return; }
    pilotReport(code).then(setR).catch((e) => setErr((e as Error).message));
  }, [t]);

  const num = (v: number | null | undefined, unit = "") => (v == null ? "—" : `${v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")}${unit}`);
  const ch = r ? Object.values(r.usage.alert_channels).reduce((a, b) => a + b, 0) : 0;

  return (
    <AppShell>
      <main className="doc-body">
        <p className="eu-eyebrow">{t("KẾT QUẢ THÍ ĐIỂM · SỐ ĐẾM THẬT", "PILOT RESULTS · REAL COUNTS")}</p>
        {err && <p className="bat-err">{err}</p>}
        {!r && !err && <p className="ws-hint">{t("Đang tải… (máy chủ có thể cần ~45 giây để thức)", "Loading… (the server may need ~45 s to wake)")}</p>}
        {r && (
          <>
            <h1>{r.cohort.name}</h1>
            <p className="doc-lede">{[r.cohort.region, r.cohort.since ? t(`bắt đầu ${new Date(r.cohort.since).toLocaleDateString("vi-VN")}`, `started ${r.cohort.since}`) : ""]
              .filter(Boolean).join(" · ")}</p>
            <h2>{t("Người tham gia và việc đã làm", "Participants and work done")}</h2>
            <div className="bat-tiles rp-tiles">
              <div><b>{num(r.usage.accounts)}</b><span>{t("tài khoản vào từ link mời", "accounts joined via the invite link")}</span></div>
              <div><b>{num(r.usage.returned)}</b><span>{t("người quay lại dùng (≥ 2 ngày khác nhau)", "came back (≥ 2 different days)")}</span></div>
              <div><b>{num(r.usage.dossiers)}</b><span>{t("hồ sơ đất số đã phát hành", "land dossiers issued")}</span></div>
              <div><b>{num(r.usage.plots_saved)}</b><span>{t("thửa đã lưu", "plots saved")}</span></div>
              <div><b>{num(r.usage.plots_batch)}</b><span>{t("thửa đã thẩm định hàng loạt", "plots batch-appraised")}</span></div>
              <div><b>{num(r.usage.lots)}</b><span>{t("lô hàng EUDR", "EUDR lots")}</span></div>
              <div><b>{num(ch)}</b><span>{t("kênh cảnh báo đã bật", "alert channels enabled")}{ch ? ` (${Object.entries(r.usage.alert_channels).map(([k, n]) => `${k} ${n}`).join(", ")})` : ""}</span></div>
            </div>
            <h2>{t("Góp ý và thời gian", "Feedback and time")}</h2>
            <div className="bat-tiles rp-tiles">
              <div><b>{num(r.feedback.n)}</b><span>{t("phiếu góp ý", "feedback forms")}</span></div>
              <div><b>{num(r.feedback.ease_mean, "/5")}</b><span>{t("dễ dùng (trung bình)", "ease of use (mean)")}</span></div>
              <div><b>{num(r.feedback.trust_mean, "/5")}</b><span>{t("tin kết quả (trung bình)", "trust in results (mean)")}</span></div>
              <div><b>{`${r.feedback.would_use.yes} / ${r.feedback.would_use.maybe} / ${r.feedback.would_use.no}`}</b>
                <span>{t("dùng tiếp: có / có thể / không", "keep using: yes / maybe / no")}</span></div>
              <div><b>{num(r.feedback.minutes_before_median, t(" phút", " min"))}</b><span>{t("trước đây mất (trung vị)", "time before (median)")}</span></div>
              <div><b>{num(r.feedback.minutes_median, t(" phút", " min"))}</b><span>{t("với TerraTwin (trung vị)", "with TerraTwin (median)")}</span></div>
              <div><b>{num(r.feedback.minutes_saved_median, t(" phút", " min"))}</b>
                <span>{t(`tiết kiệm (trung vị, trên ${r.feedback.minutes_saved_n} phiếu ghi cả hai số)`, `saved (median, over ${r.feedback.minutes_saved_n} forms giving both)`)}</span></div>
            </div>
            {r.notes.length > 0 && <ul className="ws-hint">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            <p className="eu-src">{r.method} {t(`Lập lúc ${new Date(r.generated_at).toLocaleString("vi-VN")}.`, `Generated ${r.generated_at}.`)}</p>
            <button className="bat-btn ghost no-print" onClick={() => window.print()}>
              <Printer size={15} aria-hidden="true" className="ui-ic" /> {t("In / lưu PDF", "Print / save PDF")}
            </button>
          </>
        )}
      </main>
    </AppShell>
  );
}
