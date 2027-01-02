"use client";

/**
 * CÂU TRẢ LỜI NGAY DƯỚI TÊN THỬA (v1.71.0) — đo production 1/1/2027, khung điện thoại 390×844: người mới gõ toạ độ thửa của mình
 * → thửa mở ở tab "Kiểm chứng" (ý định mặc định "Mua đất"), không một con số nào; radar chỉ bắt đầu đọc khi tự chuyển sang tab
 * "Hồ sơ", rồi chờ ~66 giây. Thửa mẫu thì câu trả lời nằm ở 836 px — dưới mép màn hình 844 px. Dòng này luôn ở thẻ thửa, MỌI tab:
 * đang đọc → tiến độ THẬT (số cảnh đã đọc, thời gian đã chạy); xong → câu lời thường máy chủ đã viết (water_history.plain), không
 * tự bịa. Số liệu nghe từ lib/plotFacts — không gọi mạng thêm lượt nào.
 */
import { useEffect, useState } from "react";
import { Waves } from "lucide-react";
import type { WaterHistoryResult } from "@/lib/api";
import { usePlotFact } from "@/lib/plotFacts";
import { useLang } from "@/lib/i18n";

export type WaterProg = { done: number; total: number; el?: number; at?: number } | null;

export default function PlotHeadline({ lat, lon, onOpen }: { lat: number; lon: number; onOpen: () => void }) {
  const { t } = useLang();
  const water = usePlotFact<WaterHistoryResult>("water", lat, lon);
  const prog = usePlotFact<WaterProg>("water_prog", lat, lon);
  const [t0, setT0] = useState(() => Date.now());
  const [, tick] = useState(0);
  useEffect(() => { setT0(Date.now()); }, [lat, lon]);
  const loading = water === undefined;
  useEffect(() => {
    if (!loading) return;
    const id = window.setInterval(() => tick((n) => n + 1), 1000);
    return () => window.clearInterval(id);
  }, [loading]);

  if (water?.state === "off") return null;                    // radar tắt trên máy chủ: khối chi tiết tự báo
  if (water?.state === "error") {                             // máy chủ chưa trả lời — khối Lịch sử nước TỰ thử lại mỗi 10 giây
    return (
      <p className="plot-ans plot-ans-muted" role="status" aria-live="polite">
        <Waves size={15} aria-hidden="true" className="ui-ic" />
        <span>{t("Máy chủ dữ liệu chưa trả lời — có thể đang thức dậy (bản miễn phí ngủ khi vắng). TerraTwin tự thử lại, thường 30–60 giây.",
                 "The data server has not answered — it may be waking up (the free tier sleeps when idle). TerraTwin retries by itself, usually 30–60 seconds.")}</span>
      </p>
    );
  }
  const w = water?.data;
  if (w && !w.available) {
    return w.message ? <p className="plot-ans plot-ans-muted" role="status"><Waves size={15} aria-hidden="true" className="ui-ic" /> <span>{w.message}</span></p> : null;
  }
  if (w) {
    const lvl = w.plain?.level ?? (w.n_events ? "water" : "dry");
    const n = w.n_in ?? w.n_events;
    const tone = lvl === "water" ? (n >= 3 ? "bad" : "warn") : lvl === "dry" ? "ok" : "muted";
    const text = w.plain?.text ?? (w.n_events
      ? t(`Vệ tinh thấy nước phủ thửa này ${w.n_events} đợt từ ${w.first.slice(0, 4)}.`, `Satellites saw water on this plot ${w.n_events} times since ${w.first.slice(0, 4)}.`)
      : t(`Vệ tinh chưa thấy nước phủ thửa này từ ${w.first.slice(0, 4)}.`, `No water seen on this plot since ${w.first.slice(0, 4)}.`));
    return (
      <button type="button" className={`plot-ans plot-ans-${tone}`} onClick={onOpen} aria-label={t(`${text} Xem chi tiết`, `${text} See details`)}>
        <Waves size={16} aria-hidden="true" className="ui-ic" />
        <span>{text}</span>
        <b className="plot-ans-go" aria-hidden="true">{t("Xem →", "See →")}</b>
      </button>
    );
  }
  const p = prog?.state === "ok" ? prog.data : null;
  const el = Math.max(0, Math.round(p?.el != null && p.at ? p.el + (Date.now() - p.at) / 1000 : (Date.now() - t0) / 1000));
  const mmss = `${Math.floor(el / 60)}:${String(el % 60).padStart(2, "0")}`;
  return (
    <p className="plot-ans plot-ans-load">
      <Waves size={15} aria-hidden="true" className="ui-ic" />
      <span>
        <span role="status">{t("Đang đọc radar của đúng thửa này từ 2017", "Reading radar for this plot since 2017")}</span>
        {/* số cảnh + đồng hồ đổi mỗi giây → KHÔNG nằm trong vùng đọc to (rà mã PR #173) */}
        <span aria-hidden="true">{p && p.total ? t(`: ${p.done}/${p.total} cảnh`, `: ${p.done}/${p.total} scenes`) : ""} · {mmss}</span>
        <small>{t("Thửa mới thường 1–2 phút; xong câu trả lời tự hiện ở đây, cứ xem phần khác.", "A new plot usually takes 1–2 minutes; the answer appears here by itself.")}</small>
      </span>
      {p && p.total ? <i className="plot-ans-bar" aria-hidden="true"><i style={{ width: `${Math.max(4, Math.round((p.done / p.total) * 100))}%` }} /></i> : null}
    </p>
  );
}
