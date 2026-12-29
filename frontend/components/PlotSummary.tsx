"use client";

/**
 * BỨC TRANH NHANH (29/11/2026) — đầu tab Hồ sơ: 4 ô nhìn là hiểu, bấm ô nào nhảy tới phần chi tiết của ô đó.
 * Thứ tự CỐ Ý: lịch sử nước radar (bằng chứng đã xảy ra) đứng đầu và to nhất; điểm 7 ngày chỉ là một ô — kiểm 7/11/2026:
 * "TerraScore 100 · Hạng A" to nhất bị đọc là "đất tốt" dù thửa ngập 5 lần. Không tự bịa câu kết luận: câu đầu thẻ là câu
 * lời thường máy chủ đã viết cho lịch sử nước (water_history.plain). Số liệu nghe từ lib/plotFacts — không gọi mạng thêm.
 */
import { CloudSun, FileSearch, ThermometerSun, Waves } from "lucide-react";
import type { CSSProperties } from "react";
import type { Climate2050, FloodAnnualIndex, TerraScore, WaterHistoryResult } from "@/lib/api";
import { usePlotFact } from "@/lib/plotFacts";
import { badgeHead } from "@/lib/terraBadge";
import { useLang } from "@/lib/i18n";

/** Cuộn tới phần chi tiết đầu tiên ĐANG HIỆN trong danh sách (vd. ô 7 ngày ở thẻ đầu bị ẩn trên điện thoại → sang Kế hoạch thửa). */
function go(...sels: string[]) {
  for (const sel of sels) {
    const el = document.querySelector<HTMLElement>(sel);
    if (el && el.offsetParent !== null) { el.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
  }
}

/** "2026-09-16" → "16/9/2026" (vi) — ngày đọc như người, không như máy. */
export const dmy = (iso: string, en: boolean) => {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return en ? `${d} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]} ${y}` : `${d}/${m}/${y}`;
};

/** Dải năm từ ảnh radar đầu tiên tới nay. Kiểm trên Chrome 29/11/2026: tô MỌI đợt thì năm chỉ có nước tưới/nuôi trồng
 *  ngoài mùa lũ cũng đỏ, lệch với số "3 đợt trong mùa lũ" ngay trên — nay đợt trong mùa lũ tô màu đậm, ngoài mùa tô nhạt. */
export function YearStrip({ r }: { r: WaterHistoryResult }) {
  const { t } = useLang();
  const y0 = Number((r.first || "2017").slice(0, 4));
  const y1 = Number((r.last || "").slice(0, 4)) || new Date().getFullYear();
  const seasonal = r.n_in != null;
  const inY = new Map<number, number>(), outY = new Map<number, number>();
  for (const e of r.events) {
    const y = Number(e.start.slice(0, 4));
    const m = seasonal && e.season === "out" ? outY : inY;
    m.set(y, (m.get(y) ?? 0) + 1);
  }
  const years = Array.from({ length: Math.max(1, y1 - y0 + 1) }, (_, i) => y0 + i);
  return (
    <span className="qp-years-wrap">
      <span className="qp-years" aria-hidden="true">
        {years.map((y) => (
          <span key={y} className={inY.get(y) ? "on" : outY.get(y) ? "out" : ""}
                title={`${y}: ${inY.get(y) ?? 0}${seasonal ? ` + ${outY.get(y) ?? 0}` : ""}`}><i />{String(y).slice(2)}</span>
        ))}
      </span>
      {seasonal && (
        <span className="qp-legend"><i className="on" />{t("trong mùa lũ", "flood season")}<i className="out" />{t("ngoài mùa (tưới, nuôi trồng…)", "off-season (irrigation, ponds…)")}</span>
      )}
    </span>
  );
}

/** CHỈ SỐ NGẬP ĐO THẬT (3/12/2026) — "mấy năm ngập một lần" từ ảnh radar, kèm khoảng tin cậy và cận dưới. Con số kiểu
 *  First Street Flood Factor nhưng từ ẢNH ĐO, không từ mô hình; lời thường trước, số kỹ thuật trong title. */
export function AnnualIndex({ a }: { a: FloodAnnualIndex }) {
  const { t } = useLang();
  const pc = (x: number) => `${Math.round(x * 100)}%`;
  const seasonTxt = a.basis === "season" ? t("mùa lũ", "flood seasons") : t("năm", "years");
  return (
    <span className="qp-annual" title={t(`Khoảng tin cậy 95%: mỗi năm ${pc(a.p_year_ci95[0])}–${pc(a.p_year_ci95[1])}; 10 năm ${pc(a.p_10y_ci95[0])}–${pc(a.p_10y_ci95[1])}. ${a.note}`,
                                            `95% interval: per year ${pc(a.p_year_ci95[0])}–${pc(a.p_year_ci95[1])}; 10 years ${pc(a.p_10y_ci95[0])}–${pc(a.p_10y_ci95[1])}. ${a.note}`)}>
      <b>{a.years_with_water}/{a.years_observed}</b>
      {t(` ${seasonTxt} có nước (${a.first_year}–${a.last_year})`, ` ${seasonTxt} with water (${a.first_year}–${a.last_year})`)}
      {a.years_with_water > 0
        ? t(` · giữ nhịp này thì 10 năm tới khả năng gặp ít nhất một năm có nước: ${pc(a.p_10y)} (khoảng ${pc(a.p_10y_ci95[0])}–${pc(a.p_10y_ci95[1])})`,
            ` · at this rate, chance of at least one wet year in the next 10: ${pc(a.p_10y)} (range ${pc(a.p_10y_ci95[0])}–${pc(a.p_10y_ci95[1])})`)
        : t(` · ${a.years_observed} năm chưa thấy, nhưng chưa đủ để nói "không bao giờ": mỗi năm vẫn có thể tới ${pc(a.p_year_ci95[1])}`,
            ` · none in ${a.years_observed} years, not enough to say "never": up to ${pc(a.p_year_ci95[1])} a year is still possible`)}
      <small>{t("Đo thật, cận dưới — radar 6–12 ngày chụp một lần.", "Measured, a lower bound — radar passes every 6–12 days.")}</small>
    </span>
  );
}

export default function PlotSummary({ lat, lon, terra, onVerify }: {
  lat: number; lon: number; terra: TerraScore | null; onVerify: () => void;
}) {
  const { t } = useLang();
  const water = usePlotFact<WaterHistoryResult>("water", lat, lon);
  const clim = usePlotFact<Climate2050>("climate", lat, lon);
  const w = water?.state === "ok" ? water.data : undefined;
  const lvl = w?.available ? (w.plain?.level ?? (w.n_events ? "water" : "dry")) : undefined;
  const nShown = w ? (w.n_in ?? w.n_events) : 0;
  const wTone = !w ? "load" : lvl === "water" ? (nShown >= 3 ? "bad" : "warn") : lvl === "dry" ? "ok" : lvl === "water_body" ? "info" : "muted";
  const head = w?.available ? (w.plain?.text ?? null) : null;

  const [c7raw, h7] = terra && terra.grade !== "—" ? badgeHead(terra, t) : [null, null];
  // badgeHead trả màu ghi cứng cho nền sáng của thẻ cũ (#B07A2E chỉ 4,26:1 trên nền thẻ tối — soát axe 30/11/2026) → biến trạng
  // thái theo giao diện đang dùng.
  const c7 = c7raw ? ({ "#C2412E": "var(--bad)", "#B07A2E": "var(--warn)", "#2E9E67": "var(--ok)" } as Record<string, string>)[c7raw] ?? c7raw : null;
  const ind = (id: string) => (clim?.state === "ok" ? clim.data?.indicators?.find((i) => i.id === id) : undefined);
  const hot = ind("tx35"), wet = ind("rx1day");
  const last = w && w.events.length ? w.events[w.events.length - 1].start : null;

  return (
    <section className="qp" aria-label={t("Bức tranh nhanh về thửa", "Quick picture of the plot")}>
      <div className="qp-head">
        <span className="qp-eyebrow">{t("Bức tranh nhanh", "Quick picture")}</span>
        {head ? <p className="qp-verdict">{head}</p> : (
          <p className="qp-verdict qp-wait">{water?.state === "error"
            ? t("Chưa đọc được lịch sử nước — máy chủ dữ liệu chưa trả lời; xem phần bên dưới.", "Couldn't read the water history — the data server isn't answering; see below.")
            : water?.state === "off" ? t("Lịch sử nước radar đang tắt trên máy chủ.", "Radar water history is off on the server.")
            : t("Đang đọc ảnh radar của đúng thửa này từ 2017…", "Reading this exact plot's radar images since 2017…")}</p>
        )}
      </div>

      <div className="qp-grid">
        <button type="button" className={`qp-tile qp-big tone-${wTone}`} onClick={() => go(".wh")}>
          <span className="qp-ic"><Waves size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Nước phủ thửa — radar, đo thật", "Water on the plot — radar, measured")}</span>
          {w?.available ? (
            <>
              <span className="qp-num">{nShown}<small>{w.n_in != null ? t(" đợt trong mùa lũ", " in flood season") : t(" đợt", " events")}</small></span>
              <span className="qp-sub">
                {t(`từ ${w.first.slice(0, 4)}`, `since ${w.first.slice(0, 4)}`)}
                {w.n_out ? t(` · thêm ${w.n_out} đợt ngoài mùa`, ` · +${w.n_out} off-season`) : ""}
                {last ? t(` · gần nhất ${dmy(last, false)}`, ` · latest ${dmy(last, true)}`) : ""}
              </span>
              <YearStrip r={w} />
              {w.annual && <AnnualIndex a={w.annual} />}
            </>
          ) : w ? <span className="qp-sub">{w.message ?? t("Không có ảnh radar cho điểm này.", "No radar imagery here.")}</span>
            : water?.state ? <span className="qp-sub">{t("Xem phần Lịch sử nước bên dưới.", "See Water history below.")}</span>
            : <span className="tt-skel qp-skel" />}
        </button>

        <button type="button" className="qp-tile" onClick={() => go(".terra-7d", ".plan-head")}
                style={c7 ? ({ "--tone": c7 } as CSSProperties) : undefined}>
          <span className="qp-ic"><CloudSun size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("7 ngày tới — dự báo thời tiết", "Next 7 days — weather forecast")}</span>
          {h7 ? <span className="qp-txt qp-tone">{h7.replace(/^7 ngày tới: |^Next 7 days: /, "")}</span> : <span className="tt-skel qp-skel" />}
        </button>

        <button type="button" className="qp-tile" onClick={() => go(".cl50")}>
          <span className="qp-ic"><ThermometerSun size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Khí hậu 2041–2050 — 3 mô hình", "Climate 2041–2050 — 3 models")}</span>
          {hot ? (
            <>
              <span className="qp-txt">{t(`Ngày ≥ 35 °C: ${Math.round(hot.base)} → ${Math.round(hot.future)} ngày/năm`,
                                          `Days ≥ 35 °C: ${Math.round(hot.base)} → ${Math.round(hot.future)} per year`)}</span>
              {wet && <span className="qp-sub">{t(`Mưa ngày lớn nhất ${wet.delta > 0 ? "+" : ""}${wet.delta}%${wet.agree ? "" : " — mô hình chưa thống nhất"}`,
                                                   `Wettest day ${wet.delta > 0 ? "+" : ""}${wet.delta}%${wet.agree ? "" : " — models disagree"}`)}</span>}
            </>
          ) : clim ? <span className="qp-sub">{t("Chưa có số khí hậu cho điểm này.", "No climate figures for this point.")}</span>
            : <span className="tt-skel qp-skel" />}
        </button>

        <button type="button" className="qp-tile qp-cta qp-wide" onClick={onVerify}>
          <span className="qp-ic"><FileSearch size={18} aria-hidden="true" /></span>
          <span className="qp-lab">{t("Định mua thửa này?", "Buying this plot?")}</span>
          <span className="qp-txt">{t("Dán tin rao — từng câu được đặt cạnh số đo →", "Paste the listing — each claim set against data →")}</span>
        </button>
      </div>
    </section>
  );
}
