"use client";
/**
 * v1.51.0 — BẢN TIN SÁNG HÔM NAY (luồng 5). Mỗi thửa đang bật chuông một dòng: việc cần làm hôm nay, xếp theo ưu tiên công khai
 * (nguy hiểm > cảnh báo > mưa lớn 48 giờ > đừng phun > tưới > phun/bón được) — services/brief_plan.py. Có nút đọc to (giọng
 * tiếng Việt của máy). Cùng nội dung được gửi mỗi sáng qua thông báo đẩy + email nếu bật bản tin.
 */
import { useEffect, useState } from "react";
import { AlertTriangle, CircleHelp, CloudRain, Droplets, OctagonAlert, SprayCan, Sprout, Sun, type LucideIcon } from "lucide-react";
import { getBriefToday, type BriefToday as BT } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import SpeakButton from "@/components/SpeakButton";

const DOT: Record<string, string> = { danger: "bad", warning: "warn", heavy_rain: "warn", no_spray: "mid", irrigate: "mid" };
// v1.57.0 — biểu tượng theo LOẠI việc + thanh điểm ưu tiên (điểm công khai của services/brief_plan.py, 0–100) thay dòng chữ trơn
const IC: Record<string, LucideIcon> = { danger: OctagonAlert, warning: AlertTriangle, heavy_rain: CloudRain, no_spray: SprayCan, irrigate: Droplets,
  spray_ok: SprayCan, fert_ok: Sprout, no_forecast: CircleHelp, calm: Sun };

const LV: Record<string, [string, string]> = { danger: ["nguy hiểm", "danger"], warning: ["cảnh báo", "warning"], heavy_rain: ["cần để ý", "watch"],
  no_spray: ["lưu ý", "note"], irrigate: ["lưu ý", "note"], no_forecast: ["chưa rõ", "unknown"] };

export default function BriefToday({ uid, version = "" }: { uid: number; version?: string }) {
  const { t, lang } = useLang();
  const [b, setB] = useState<BT | null>(null);
  useEffect(() => {
    let live = true;
    setB(null);
    getBriefToday().then((x) => { if (live) setB(x); }).catch(() => {});
    return () => { live = false; };
  }, [uid, lang, version]);       // version = danh sách thửa — thêm / xoá thửa thì tải lại (rà mã PR #146)
  if (!b || b.empty || !b.lines.length) return null;
  return (
    <section className="bt" aria-label={t("Bản tin sáng hôm nay", "Today's morning brief")}>
      <header className="bt-head">
        <p><Sun size={17} strokeWidth={2} aria-hidden="true" className="ui-ic" /> <b>{b.title}</b></p>
        <SpeakButton lang={lang === "en" ? "en-GB" : "vi-VN"} text={`${b.title}. ${b.lines.map((ln) => {
          const lv = LV[ln.items[0]?.kind]; return `${ln.plot}${lv ? `, ${lv[lang === "en" ? 1 : 0]}` : ""}: ${ln.items.map((i) => i.text).join(" ")}`; }).join(". ")}`} />
      </header>
      <ul className="bt-list bt-rows" title={b.note}>{b.lines.map((ln, k) => {
        const kind = ln.items[0]?.kind, I = IC[kind] ?? Sun, lv = DOT[kind] ?? "ok";
        return (
          <li key={ln.plot_id} className={`bt-row ${lv}`} style={{ ["--s" as string]: `${Math.max(6, Math.min(100, ln.top))}%`, ["--i" as string]: k }}>
            <span className="bt-ic" aria-hidden="true"><I size={18} /></span>
            <div className="bt-body">
              <b>{ln.plot}{LV[kind] && <em className="bt-chip">{LV[kind][lang === "en" ? 1 : 0]}</em>}</b>
              <span>{ln.items.map((i) => i.text).join(" ")}</span>
            </div>
            <span className="bt-score" title={t("Điểm ưu tiên (0–100)", "Priority score (0–100)")}><b>{ln.top}</b><i aria-hidden="true" /></span>
          </li>
        );
      })}</ul>
    </section>
  );
}
