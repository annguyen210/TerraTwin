"use client";
/**
 * v1.51.0 — BẢN TIN SÁNG HÔM NAY (luồng 5). Mỗi thửa đang bật chuông một dòng: việc cần làm hôm nay, xếp theo ưu tiên công khai
 * (nguy hiểm > cảnh báo > mưa lớn 48 giờ > đừng phun > tưới > phun/bón được) — services/brief_plan.py. Có nút đọc to (giọng
 * tiếng Việt của máy). Cùng nội dung được gửi mỗi sáng qua thông báo đẩy + email nếu bật bản tin.
 */
import { useEffect, useState } from "react";
import { Sun } from "lucide-react";
import { getBriefToday, type BriefToday as BT } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import SpeakButton from "@/components/SpeakButton";

const DOT: Record<string, string> = { danger: "bad", warning: "warn", heavy_rain: "warn", no_spray: "mid", irrigate: "mid" };

export default function BriefToday({ uid }: { uid: number }) {
  const { t, lang } = useLang();
  const [b, setB] = useState<BT | null>(null);
  useEffect(() => {
    let live = true;
    setB(null);
    getBriefToday().then((x) => { if (live) setB(x); }).catch(() => {});
    return () => { live = false; };
  }, [uid, lang]);
  if (!b || b.empty || !b.lines.length) return null;
  return (
    <section className="bt" aria-label={t("Bản tin sáng hôm nay", "Today's morning brief")}>
      <header className="bt-head">
        <p><Sun size={17} strokeWidth={2} aria-hidden="true" className="ui-ic" /> <b>{b.title}</b></p>
        <SpeakButton lang={lang === "en" ? "en-GB" : "vi-VN"} text={`${b.title}. ${b.text.replace(/•/g, "")}`} />
      </header>
      <ul className="bt-list">{b.lines.map((ln) => (
        <li key={ln.plot_id}>
          <span className={`bt-dot ${DOT[ln.items[0]?.kind] ?? "ok"}`} aria-hidden="true" />
          <b>{ln.plot}</b>
          <span>{ln.items.map((i) => i.text).join(" ")}</span>
        </li>))}</ul>
      <p className="bt-note">{b.note}</p>
    </section>
  );
}
