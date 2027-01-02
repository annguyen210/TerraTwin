"use client";

/**
 * LỊCH SỬ NƯỚC NHÌN XUYÊN MÂY (GĐ2 kế hoạch tổng) — dải thời gian 2017 → nay cho đúng thửa, từ ảnh radar
 * Sentinel-1: mỗi chấm là một ĐỢT nước phủ đã ĐO (không phải dự báo). Chỉ hiện khi cổng kiểm chứng đạt.
 * TỰ ĐỌC khi mở thửa (báo cáo kiểm toàn bộ 12/10/2026, mục 4): đã có trong cache thì hiện ngay; chưa có thì xếp
 * hàng chạy nền với thanh tiến độ — người dùng xem phần khác trong lúc chờ, không phải bấm rồi ngồi đợi.
 */
import dynamic from "next/dynamic";
import { comparePair } from "@/lib/radarCompare";
import MonthCalendar from "@/components/MonthCalendar";
import { clearFact, publishFact } from "@/lib/plotFacts";
import { dmy } from "@/lib/vnTime";
import VerdictCheck from "@/components/VerdictCheck";
import GroundFlood from "@/components/GroundFlood";
import WaterQuick from "@/components/WaterQuick";
import { useEffect, useMemo, useRef, useState } from "react";
import { Waves, Newspaper, Sprout } from "lucide-react";
import { getToken, login, register, riceCalendarCsvUrl, setToken, waterConfirm, waterConfirmations, waterPoll, waterScene, waterStart, waterStatus, waterUnet, type WaterUnet,
         type LoginError, type PressMatch, type RiceCalendar, type WaterAnswer, type WaterConfirmCount, type WaterHistoryResult, type WaterScene } from "@/lib/api";
import { useLang } from "@/lib/i18n";

// So sánh radar trước – sau (10/12/2026): maplibre chỉ nạp khi người dùng bấm, không làm nặng trang thửa
const RadarCompare = dynamic(() => import("@/components/RadarCompare"), { ssr: false });

const COVER_COLOR: Record<string, string> = { "≥50%": "#1d5e87", "25–50%": "#3d8fc4", "10–25%": "#8cc3e6" };
const OUT_COLOR = "#9aa86b";      // đợt NGOÀI mùa lũ (thường nước tưới / nuôi trồng) — tô khác màu đợt trong mùa lũ

// Sổ lũ công khai (14/11/2026): bài báo ghi ngập đúng huyện cũ / tỉnh trùng đợt radar — bằng chứng độc lập, không phải xác nhận thực địa
function PressLine({ m }: { m?: PressMatch | null }) {
  const { t, lang } = useLang();
  if (!m || !m.reports.length) return null;
  const rp = m.reports[0];
  const where = rp.via || rp.area;
  return (
    <span className={`wh-press ${m.level}`}>
      <Newspaper size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {m.level === "district"
        ? t(`Báo ghi ngập cùng huyện cũ${where ? ` (${where})` : ""}:`, `News reports flooding in the same former district${where ? ` (${where})` : ""}:`)
        : t("Báo ghi ngập trong tỉnh, chưa nêu đúng huyện của thửa:", "News reports flooding in the province, not in the plot's district:")}{" "}
      <a href={rp.url} target="_blank" rel="noopener noreferrer">{rp.publisher} {dmy(rp.published, lang === "en")}</a>{" — "}{rp.summary}
      {m.n_reports > 1 && t(` · thêm ${m.n_reports - 1} bài`, ` · ${m.n_reports - 1} more`)}
    </span>
  );
}

const vnDay = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

/** Lịch vụ lúa đo bằng radar (8/12/2026): lần cho nước đầu vụ mỗi năm — bằng chứng độc lập cho hồ sơ MRV đề án 1 triệu ha
 *  lúa, hợp tác xã, ngân hàng, bảo hiểm. Cùng chuỗi radar, không đọc thêm ảnh. Luôn nói rõ là CẬN DƯỚI. */
function RiceCalendarView({ rc, lat, lon }: { rc: RiceCalendar; lat: number; lon: number }) {
  const { t } = useLang();
  return (
    <details className="wh-rice">
      <summary><Sprout size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> <b>{t("Lịch vụ lúa đo bằng radar", "Radar crop calendar")}</b> — {rc.text}</summary>
      <table className="wh-rice-tbl">
        <caption className="sr-only">{t("Số lần cho nước đầu vụ radar thấy mỗi năm", "Season-start floodings seen by radar per year")}</caption>
        <thead><tr><th scope="col">{t("Năm", "Year")}</th><th scope="col">{t("Đầu vụ thấy được", "Season starts seen")}</th><th scope="col">{t("Ngày (ngày/tháng)", "Date (day/month)")}</th></tr></thead>
        <tbody>{rc.years.map((y) => (
          <tr key={y.year}>
            <th scope="row">{y.year}</th>
            <td>{y.n_starts}{y.sparse && <small> · {t("ảnh thưa (12 ngày)", "sparse (12-day)")}</small>}{y.partial && <small> · {t("năm dở", "partial year")}</small>}</td>
            <td>{y.starts.length ? y.starts.map(vnDay).join(" · ") : "—"}</td>
          </tr>))}</tbody>
      </table>
      <p className="doc-note"><b>{t("Tưới ngập – khô xen kẽ:", "Alternate wetting & drying:")}</b> {rc.awd_note}</p>
      <VerdictCheck lat={lat} lon={lon} kind="crop" what={["Lịch vụ lúa radar đo", "The radar crop calendar"]} />
      <p className="doc-note">{rc.limits}</p>
      <p className="wh-rice-actions">
        <a className="bat-btn ghost" href={riceCalendarCsvUrl(lat, lon)} download>{t("Tải CSV cho hồ sơ MRV", "Download CSV for MRV records")}</a>
        <a className="bat-btn ghost" href={`/chi-so-bao-hiem?lat=${lat}&lon=${lon}`}>{t("Thử chỉ số bảo hiểm ngập cho thửa này", "Backtest a flood index for this plot")}</a>
      </p>
    </details>
  );
}

function Chart({ r }: { r: WaterHistoryResult }) {
  const { t } = useLang();
  const W = 640, H = 120, pad = 6;
  const t0 = Date.parse(r.first), t1 = Date.parse(r.last);
  const x = (d: string) => pad + ((Date.parse(d) - t0) / Math.max(1, t1 - t0)) * (W - 2 * pad);
  const y = (db: number) => pad + ((-3 - Math.max(-27, Math.min(-3, db))) / 24) * (H - 2 * pad);
  const line = r.series.map(([d, p50]) => `${x(d).toFixed(1)},${y(p50).toFixed(1)}`).join(" ");
  const years = [];
  for (let yr = new Date(t0).getFullYear(); yr <= new Date(t1).getFullYear(); yr++) years.push(yr);
  return (
    <svg viewBox={`0 0 ${W} ${H + 18}`} className="wh-chart" role="img"
         aria-label={t(`Tán xạ radar VV theo thời gian, ${r.n_events} đợt nước phủ`, `Radar VV backscatter over time, ${r.n_events} water events`)}>
      <rect x={pad} y={y(-18)} width={W - 2 * pad} height={H - pad - y(-18)} fill="currentColor" opacity=".06" />
      <line x1={pad} x2={W - pad} y1={y(-18)} y2={y(-18)} stroke="currentColor" strokeDasharray="4 4" opacity=".45" />
      <polyline points={line} fill="none" stroke="currentColor" strokeWidth="1.2" opacity=".75" />
      {r.events.map((e) => (
        <rect key={e.start} x={x(e.start) - 3} width={Math.max(6, x(e.end) - x(e.start) + 6)} y={pad} height={H - 2 * pad}
              fill={e.season === "out" ? OUT_COLOR : COVER_COLOR[e.peak_cover] || "#3d8fc4"} opacity={e.season === "out" ? ".45" : ".35"} rx="2" />
      ))}
      {years.map((yr) => {
        const d = `${yr}-01-01`;
        if (Date.parse(d) < t0) return null;
        return <text key={yr} x={x(d)} y={H + 14} fontSize="10" textAnchor="middle" fill="currentColor" opacity=".7">{yr}</text>;
      })}
    </svg>
  );
}

/** Mỗi năm: cảnh "ướt nhất" của chính thửa (trung vị VV thấp nhất) — thanh kéo 2017 → nay trên bản đồ. */
function wettestByYear(r: WaterHistoryResult): { year: number; date: string; p50: number }[] {
  const by = new Map<number, { year: number; date: string; p50: number }>();
  for (const [d, p50] of r.series) {
    const y = Number(d.slice(0, 4));
    const cur = by.get(y);
    if (!cur || p50 < cur.p50) by.set(y, { year: y, date: d, p50 });
  }
  return [...by.values()].sort((a, b) => a.year - b.year);
}

/** Cảnh ướt nhất (trung vị VV thấp nhất) TRONG một đợt nước — ảnh đáng xem nhất của đợt đó. */
export function wettestOfEvent(r: WaterHistoryResult, dates: string[]): string {
  const p50 = new Map(r.series.map(([d, v]) => [d, v] as [string, number]));
  return dates.reduce((best, d) => ((p50.get(d) ?? 0) < (p50.get(best) ?? 0) ? d : best), dates[0]);
}

function MapScrubber({ r, lat, lon, onScene, focus }: { r: WaterHistoryResult; lat: number; lon: number;
                                                         onScene: (s: WaterScene | null) => void; focus?: { date: string; n: number } | null }) {
  const { t } = useLang();
  const years = useMemo(() => wettestByYear(r), [r]);
  const [i, setI] = useState<number | null>(null);
  const [day, setDay] = useState<string | null>(null);        // ngày đang hiện: theo năm (thanh kéo) hoặc theo đợt (bấm)
  const [scene, setScene] = useState<WaterScene | null>(null);
  const [unet, setUnet] = useState<WaterUnet | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const wet = new Set(r.events.flatMap((e) => (e.dates ?? [e.start])));

  useEffect(() => () => onScene(null), [onScene]);
  useEffect(() => { if (i != null) setDay(years[i].date); }, [i, years]);
  useEffect(() => {                                            // bấm một đợt trong danh sách → đúng ngày đó
    if (!focus) return;
    setI(null);                                                // thanh kéo nhả ra; ngày do đợt quyết định
    setDay(focus.date);
  }, [focus]);
  useEffect(() => {
    if (day == null) return;
    let live = true;
    setBusy(true); setErr(null);
    waterScene(lat, lon, day)
      .then((s) => { if (live) { setScene(s); onScene(s); } })
      .catch((e) => live && setErr((e as Error).message))
      .finally(() => live && setBusy(false));
    return () => { live = false; };
  }, [day, lat, lon, onScene]);
  useEffect(() => {                                            // U-Net chỉ hỏi cho ngày nằm trong một đợt nước
    setUnet(null);
    if (day == null || !wet.has(day)) return;
    let live = true, tries = 0, timer: ReturnType<typeof setTimeout> | undefined;
    // Bản 3 đọc 7 cảnh radar + 7 lượt U-Net: lần đầu máy chủ chạy NỀN (đo ~21 s, lâu hơn khi bận) và trả pending → hỏi lại, tối đa ~4 phút.
    const ask = () => waterUnet(lat, lon, day).then((u) => {
      if (!live) return;
      if (u.pending && ++tries < 24) { setUnet(u); timer = setTimeout(ask, (u.retry_after_s ?? 10) * 1000); }
      else setUnet(u.pending ? null : u);
    }).catch(() => live && setUnet(null));
    ask();
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [day, lat, lon]);  // eslint-disable-line react-hooks/exhaustive-deps

  if (!years.length) return null;
  const cur = day == null ? null : { date: day };
  const yearIdx = day == null ? years.length - 1 : Math.max(0, years.findIndex((y) => y.year === Number(day.slice(0, 4))));
  return (
    <div className="wh-scrub">
      <label htmlFor="wh-year"><b>{t("Xem trên bản đồ", "Show on the map")}</b> — {t("kéo theo năm: mỗi năm lấy cảnh radar ướt nhất của thửa",
        "drag by year: each year shows the plot's wettest radar scene")}</label>
      <input id="wh-year" type="range" min={0} max={years.length - 1} step={1} value={i ?? yearIdx}
             aria-valuetext={cur ? cur.date : undefined}
             onChange={(e) => setI(Number(e.target.value))} onPointerDown={() => i == null && setI(years.length - 1)} />
      <div className="wh-years" aria-hidden="true">{years.map((y) => <span key={y.year}>{String(y.year).slice(2)}</span>)}</div>
      {cur && <p className="wh-scene">{busy ? t("Đang tải ảnh radar…", "Loading radar image…")
        : scene ? <>{t(`Ảnh radar ngày ${dmy(scene.date)}`, `Radar image of ${dmy(scene.date, true)}`)}{wet.has(cur.date) ? t(" — nằm trong một đợt nước phủ của thửa", " — inside one of the plot's water events") : ""}.{" "}
          <button type="button" className="wh-off" onClick={() => { setI(null); setDay(null); setScene(null); onScene(null); }}>{t("Tắt lớp radar", "Hide radar layer")}</button></> : null}</p>}
      {day == null && <button type="button" className="bat-btn ghost" onClick={() => setI(years.length - 1)}>{t("Hiện lớp radar", "Show radar layer")}</button>}
      {unet?.pending && <p className="wh-scene" role="status">{t("Học sâu (U-Net radar, tham khảo): đang đọc 7 cảnh radar của thửa — lần đầu mất vài chục giây…",
        "Deep learning (radar U-Net, reference): reading 7 radar scenes of the plot — the first time takes a few tens of seconds…")}</p>}
      {unet?.available && unet.share != null && (
        <p className="wh-scene">{t(`Học sâu (U-Net radar, tham khảo): ~${Math.round(unet.share * 100)}% khung thửa là nước`,
          `Deep learning (radar U-Net, reference): ~${Math.round(unet.share * 100)}% of the plot window is water`)}
          {unet.baseline != null && t(` (mùa khô thường ~${Math.round(unet.baseline * 100)}%)`, ` (dry season usually ~${Math.round(unet.baseline * 100)}%)`)}
          {" — "}
          <b>{unet.confirmed ? t("xác nhận đợt này", "confirms this event") : t("không xác nhận", "does not confirm")}</b>.</p>
      )}
      {scene && <p className="eu-src">{scene.legend} {scene.attribution}.</p>}
      {err && <p className="bat-err">{err}</p>}
    </div>
  );
}

/** "Ruộng bạn có ngập đợt này không?" — sự thật mặt đất cho TỪNG đợt radar. Chỉ người đăng nhập trả lời (một người một
 *  câu mỗi đợt, bấm lại là sửa); ai cũng thấy SỐ ĐẾM. Câu "Có" ở đợt ngoài mùa lũ thành ca kiểm thật cho lớp mùa lũ sau. */
// Người được mời (link ?xac-nhan=1) thường bỏ cuộc ở bước "tìm nút đăng nhập ở góc trên" (14/11/2026). Ô này hiện NGAY dưới đợt
// vừa bấm: tạo tài khoản miễn phí (hoặc đăng nhập) rồi gửi luôn câu trả lời đang chờ. Vẫn là tài khoản thật, mỗi người một
// tài khoản — luật đếm của cổng thực địa không đổi.
function InlineAuth({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const { t } = useLang();
  const [mode, setMode] = useState<"register" | "login">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [otpNeeded, setOtpNeeded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = mode === "login"
        ? await login(email.trim(), password, otpNeeded ? otp.trim() : undefined)
        : await register(email.trim(), password, email.trim().split("@")[0]);
      setToken(r.access_token);
      onDone();
    } catch (x) {
      if ((x as LoginError).otpRequired) setOtpNeeded(true);
      setErr((x as Error).message);
    } finally { setBusy(false); }
  }
  return (
    <form className="wh-auth" onSubmit={submit}>
      <small>{mode === "register"
        ? t("Lần đầu trả lời: tạo tài khoản miễn phí bằng email (mỗi người một tài khoản). Câu trả lời của bạn được gửi ngay sau đó.",
            "First answer: create a free account with your email (one account per person). Your answer is sent right after.")
        : t("Đăng nhập để gửi câu trả lời.", "Log in to send your answer.")}</small>
      <input type="email" required autoComplete="email" placeholder="email@vidu.vn" value={email} onChange={(e) => setEmail(e.target.value)}
             aria-label={t("Email", "Email")} />
      <input type="password" required minLength={mode === "register" ? 8 : 1} autoComplete={mode === "register" ? "new-password" : "current-password"}
             placeholder={mode === "register" ? t("Mật khẩu (ít nhất 8 ký tự)", "Password (8+ characters)") : t("Mật khẩu", "Password")}
             value={password} onChange={(e) => setPassword(e.target.value)} aria-label={t("Mật khẩu", "Password")} />
      {otpNeeded && <input inputMode="numeric" placeholder={t("Mã 6 số", "6-digit code")} value={otp} onChange={(e) => setOtp(e.target.value)}
                           aria-label={t("Mã hai lớp", "Two-factor code")} />}
      <span className="wh-auth-row">
        <button type="submit" className="bat-btn" disabled={busy}>
          {mode === "register" ? t("Tạo tài khoản và gửi", "Create account and send") : t("Đăng nhập và gửi", "Log in and send")}</button>
        <button type="button" className="bat-btn ghost" onClick={() => { setMode(mode === "register" ? "login" : "register"); setErr(null); }}>
          {mode === "register" ? t("Đã có tài khoản? Đăng nhập", "Have an account? Log in") : t("Chưa có tài khoản? Tạo mới", "No account? Create one")}</button>
        <button type="button" className="bat-btn ghost" onClick={onCancel}>{t("Thôi", "Cancel")}</button>
      </span>
      {err && <small className="bat-err">{err}</small>}
    </form>
  );
}

function ConfirmEvent({ lat, lon, start, count, onSaved }: { lat: number; lon: number; start: string;
  count?: WaterConfirmCount; onSaved: (start: string, a: WaterAnswer, msg: string) => void }) {
  const { t } = useLang();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState<WaterAnswer | null>(null);   // đã bấm khi chưa đăng nhập → chờ tạo tài khoản
  const logged = typeof window !== "undefined" && !!getToken();
  const n = count ? count.yes + count.no + count.unsure : 0;
  const tally = n > 0 ? t(`${n} người đã trả lời: ${count!.yes} có ngập · ${count!.no} không`, `${n} answered: ${count!.yes} flooded · ${count!.no} not`)
                      : null;
  async function send(a: WaterAnswer) {
    if (!getToken()) { setPending(a); return; }
    setBusy(true); setErr(null);
    try { const r = await waterConfirm(lat, lon, start, a); setPending(null); onSaved(start, a, r.message); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  const opts: [WaterAnswer, string][] = [["yes", t("Có ngập", "Flooded")], ["no", t("Không", "No")], ["unsure", t("Không rõ", "Not sure")]];
  return (
    <div className="wh-confirm">
      <span>{t("Ruộng có ngập đợt này không?", "Was the field flooded this time?")}</span>
      {opts.map(([a, label]) => (
        <button key={a} type="button" disabled={busy} aria-pressed={count?.mine === a || pending === a}
                className={`wh-cf${count?.mine === a || pending === a ? " on" : ""}`} onClick={() => send(a)}>{label}</button>
      ))}
      {tally && <small>{tally}</small>}
      {err && <small className="bat-err">{err}</small>}
      {pending && !logged && <InlineAuth onDone={() => send(pending)} onCancel={() => setPending(null)} />}
    </div>
  );
}

export default function WaterHistory({ lat, lon, onScene, active = true }: { lat: number; lon: number; onScene?: (s: WaterScene | null) => void; active?: boolean }) {
  const { t, lang } = useLang();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [r, setR] = useState<WaterHistoryResult | null>(null);
  // P2-1 (kiểm A–Z 21/11/2026): phần kỹ thuật (dB, phân vị VV, ngưỡng −18, phương pháp) thu gọn, bấm mới mở.
  const [tech, setTech] = useState(false);
  const [prog, setProg] = useState<{ done: number; total: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [focus, setFocus] = useState<{ date: string; n: number } | null>(null);   // đợt nước đang xem trên bản đồ
  const [compare, setCompare] = useState<string | null>(null);   // ngày bắt đầu của đợt đang so sánh trước – sau

  const gen = useRef(0);                                        // đổi thửa giữa chừng → bỏ kết quả của thửa cũ
  const started = useRef<number>(0);                            // lúc bắt đầu đọc — hiện thời gian thật, không hứa suông
  // Thời gian chạy của CHÍNH lượt đọc trên máy chủ (elapsed_s) — mở trang khi lượt đọc đã chạy dở (người khác / tab
  // khác đã bắt đầu) thì đồng hồ của trang này sẽ sai nếu chỉ đếm từ lúc mở.
  const jobEl = useRef<{ el: number; at: number } | null>(null);
  // Quét 23/11/2026 (P2): thửa ĐÃ CÓ lịch sử vẫn chớp ~2 giây câu "Đang xếp hàng… thửa mới thường mất khoảng 2 phút" khi
  // quay lại tab. Chỉ hiện câu đó khi việc nền THẬT SỰ chạy (máy chủ trả job chưa xong) hoặc chờ > 3 giây.
  const [slow, setSlow] = useState(false);
  const slowTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [, setTick] = useState(0);
  useEffect(() => {
    if (!busy) return;
    const id = window.setInterval(() => setTick((n) => n + 1), 1000);
    return () => window.clearInterval(id);
  }, [busy]);

  // v1.62.0 — gọi máy chủ HỎNG ≠ tính năng TẮT: trước đây lỗi mạng (máy chủ ngủ / bị đình chỉ) hiện "đang tắt trên máy chủ" — sai.
  const [statusErr, setStatusErr] = useState<string | null>(null);
  // v1.71.0 — đo 1/1/2027: máy chủ miễn phí đang thức dậy / mạng chập chờn → lượt hỏi đầu lỗi và radar DỪNG HẲN chờ người dùng
  // bấm "Thử lại" (nút nằm ở tab Hồ sơ mà người mới không mở). Nay tự thử lại mỗi 10 giây, tới ~4 phút; vẫn giữ nút bấm tay.
  const statusTries = useRef(0);
  const statusRetry = useRef<ReturnType<typeof setTimeout> | null>(null);
  const checkStatus = () => {
    setStatusErr(null);
    if (statusRetry.current) clearTimeout(statusRetry.current);
    waterStatus().then((s) => { statusTries.current = 0; clearFact("water", lat, lon); setEnabled(s.enabled); })
      .catch((e) => {
        setEnabled(null); setStatusErr((e as Error).message); publishFact("water", lat, lon, { state: "error" });
        if (++statusTries.current <= 24) statusRetry.current = setTimeout(checkStatus, 10_000);
      });
  };
  useEffect(() => { checkStatus(); return () => { if (statusRetry.current) clearTimeout(statusRetry.current); }; }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  // Phát cho thẻ "Bức tranh nhanh" (lib/plotFacts) — r chỉ được đặt bởi lượt chạy của ĐÚNG toạ độ hiện tại (gen).
  useEffect(() => { if (r) publishFact("water", lat, lon, { state: "ok", data: r }); }, [r]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (err) publishFact("water", lat, lon, { state: "error" }); }, [err]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (enabled === false) publishFact("water", lat, lon, { state: "off" }); }, [enabled, lat, lon]);
  useEffect(() => {                                           // dòng dưới tên thửa: tiến độ + đồng hồ của CHÍNH lượt đọc trên máy chủ
    publishFact("water_prog", lat, lon, { state: "ok", data: prog ? { ...prog, el: jobEl.current?.el, at: jobEl.current?.at } : null });
  }, [prog, lat, lon]);  // eslint-disable-line react-hooks/exhaustive-deps

  const runTries = useRef(0);                                  // v1.71.0 — lỗi MẠNG khi bắt đầu / hỏi tiến độ → tự thử lại (≤ 6 lần)
  const netRetry = (my: number, e: unknown) => {
    if (my !== gen.current) return;
    if (++runTries.current <= 6) {
      publishFact("water", lat, lon, { state: "error" });   // dòng dưới tên thửa báo "máy chủ chưa trả lời — tự thử lại"
      timer.current = setTimeout(() => { if (my === gen.current) run(true); }, 10_000); return;
    }
    setErr((e as Error).message); setBusy(false);
  };

  async function run(retry = false) {
    if (!retry) runTries.current = 0;
    const my = ++gen.current;
    if (retry) clearFact("water", lat, lon);
    if (timer.current) clearTimeout(timer.current);
    started.current = Date.now();
    jobEl.current = null;
    setBusy(true); setErr(null); setProg(null); setSlow(false);
    if (slowTimer.current) clearTimeout(slowTimer.current);
    slowTimer.current = setTimeout(() => { if (my === gen.current) setSlow(true); }, 3000);
    try {
      const j = await waterStart(lat, lon);
      if (my !== gen.current) return;
      if (j.state === "done" && j.result) {
        if (slowTimer.current) clearTimeout(slowTimer.current);
        setR(j.result); setBusy(false); return;
      }
      setSlow(true);                                             // việc nền thật sự xếp hàng / chạy
      const id = j.job_id!;
      const tick = async () => {
        try {
          const s = await waterPoll(id);
          if (my !== gen.current) return;
          if (s.state === "running" && s.elapsed_s != null) jobEl.current = { el: s.elapsed_s, at: Date.now() };
          if (s.progress) setProg(s.progress);
          if (s.state === "done" && s.result) { setR(s.result); setBusy(false); return; }
          if (s.state === "error") { setErr(s.message || t("Việc chạy nền lỗi.", "Background job failed.")); setBusy(false); return; }
          timer.current = setTimeout(tick, 3000);
        } catch (e) { netRetry(my, e); }
      };
      timer.current = setTimeout(tick, 2500);
    } catch (e) { netRetry(my, e); }
  }

  const [counts, setCounts] = useState<Record<string, WaterConfirmCount>>({});
  const [, setAuthTick] = useState(0);
  const [invite, setInvite] = useState(false);                 // mở bằng link mời ?xac-nhan=1
  useEffect(() => {
    setInvite(new URLSearchParams(window.location.search).has("xac-nhan"));
    const f = () => setAuthTick((n) => n + 1);
    window.addEventListener("tt-auth", f);
    return () => window.removeEventListener("tt-auth", f);
  }, []);
  const [thanks, setThanks] = useState<string | null>(null);
  useEffect(() => {                                            // có lịch sử (≥ 1 đợt) → đọc số xác nhận của thửa
    setCounts({}); setThanks(null);
    if (!r || !r.available || r.events.length === 0) return;
    let live = true;
    waterConfirmations(lat, lon).then((x) => live && setCounts(x.events)).catch(() => {});
    return () => { live = false; };
  }, [r, lat, lon]);
  function saved(start: string, a: WaterAnswer, msg: string) {
    setThanks(msg);
    waterConfirmations(lat, lon).then((x) => setCounts(x.events))
      .catch(() => setCounts((c) => ({ ...c, [start]: { ...(c[start] ?? { yes: 0, no: 0, unsure: 0 }), mine: a } })));
  }

  useEffect(() => {                                            // mở thửa (hoặc đổi thửa) → tự đọc
    setR(null); setErr(null); setProg(null); setFocus(null);
    if (enabled) run();
    return () => { gen.current++; if (timer.current) clearTimeout(timer.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lat, lon, enabled]);

  const summary = useMemo(() => {
    if (!r || !r.available) return null;
    const last = r.events[r.events.length - 1];
    if (r.flood_season && r.n_events > 0) {
      const fs = r.flood_season;
      return t(`${r.n_in} đợt nước TRONG mùa lũ (tháng ${fs.text}) · ${r.n_out} đợt ngoài mùa lũ${r.n_out ? ` (${r.out_note})` : ""} — từ ${r.first.slice(0, 4)}, ${r.n_scenes} cảnh radar.`,
               `${r.n_in} water event(s) IN the flood season (months ${fs.text}) · ${r.n_out} outside${r.n_out ? ` (${r.out_note})` : ""} — since ${r.first.slice(0, 4)}, ${r.n_scenes} radar scenes.`);
    }
    return r.n_events === 0
      ? t(`Không thấy đợt nước phủ nào trong ${r.n_scenes} cảnh radar từ ${r.first.slice(0, 4)}.`,
          `No water events in ${r.n_scenes} radar scenes since ${r.first.slice(0, 4)}.`)
      : t(`Nước đã phủ ${r.n_events} đợt từ ${r.first.slice(0, 4)} (${r.n_scenes} cảnh radar), gần nhất ${dmy(last.start)}.`,
          `Water covered the plot ${r.n_events} times since ${r.first.slice(0, 4)} (${r.n_scenes} radar scenes), most recently ${dmy(last.start, true)}.`);
  }, [r, t]);

  if (statusErr) return (
    <section className="wh">
      <div className="wh-head">
        <Waves size={18} aria-hidden="true" />
        <h3>{t("Lịch sử nước nhìn xuyên mây", "Water history through clouds")}</h3>
      </div>
      <p className="ws-hint" role="status">{statusErr}</p>
      <button type="button" className="bat-btn ghost" onClick={checkStatus}>{t("Thử lại", "Try again")}</button>
    </section>
  );
  if (!enabled) return null;
  return (
    <section className="wh">
      <div className="wh-head">
        <Waves size={18} aria-hidden="true" />
        <h3>{t("Lịch sử nước nhìn xuyên mây", "Water history through clouds")}</h3>
        <span className="wh-badge">{t("radar · đo thật", "radar · measured")}</span>
      </div>
      {!r && busy && !slow && (
        <div className="wh-start" aria-live="polite"><p>{t("Đang mở lịch sử nước của thửa…", "Opening this plot's water history…")}</p></div>
      )}
      {/* chỉ khi việc đọc radar thật sự lâu (thửa mới) — thửa đã có bộ đệm không gọi thêm (rà mã PR #140) */}
      {!r && busy && slow && active && <WaterQuick lat={lat} lon={lon} />}
      {!r && busy && slow && (
        <div className="wh-start" aria-live="polite">
          <p>{t("Đang đọc mọi ảnh radar Sentinel-1 từ 2017 của thửa này — thửa mới mất khoảng 2 phút (461 cảnh). Cứ xem phần khác, xong sẽ tự hiện.",
                "Reading every Sentinel-1 radar image since 2017 for this plot — a new plot takes about 2 minutes (461 scenes). Keep browsing; it appears by itself.")}</p>
          <div className="wh-prog" role="progressbar" aria-valuemin={0} aria-valuemax={prog?.total ?? 100}
               aria-valuenow={prog?.done ?? 0} aria-label={t("Tiến độ đọc ảnh radar", "Radar read progress")}>
            <span style={{ width: `${prog && prog.total ? Math.max(4, Math.round((prog.done / prog.total) * 100)) : 4}%` }} />
          </div>
          <small>{(() => {
            const el = Math.max(0, Math.round(jobEl.current ? jobEl.current.el + (Date.now() - jobEl.current.at) / 1000
                                                           : (Date.now() - started.current) / 1000));
            const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
            // Ước lượng phần còn lại theo TỐC ĐỘ THẬT của lượt này (sau ≥ 40 cảnh mới đủ tin), không theo con số cố định.
            const left = prog && prog.done >= 40 && el > 0 ? Math.round(((prog.total - prog.done) * el) / prog.done) : null;
            return (prog ? t(`Đã đọc ${prog.done}/${prog.total} cảnh radar`, `Read ${prog.done}/${prog.total} radar scenes`)
                         : t("Đang xếp hàng / tìm cảnh radar…", "Queued / finding radar scenes…"))
              + t(` · đã chạy ${mmss(el)}`, ` · ${mmss(el)} elapsed`)
              + (left != null ? t(` · còn khoảng ${mmss(left)}`, ` · about ${mmss(left)} left`) : "");
          })()}</small>
        </div>
      )}
      {err && <p className="bat-err">{err}</p>}
      {!r && !busy && err && (
        <button className="bat-btn ghost" onClick={() => { clearFact("water", lat, lon); run(); }}>{t("Thử đọc lại lịch sử nước", "Retry the water history")}</button>
      )}
      {r && !r.available && <p className="doc-note">{r.message}</p>}
      {r && r.available && (
        <>
          {r.plain && <p className={`wh-plain wh-plain-${r.plain.level}`}>{r.plain.text}</p>}
          {/* P2-1: ba gạch đầu dòng lời thường cho người mua — đã từng có nước mấy lần, lần nặng nhất, nên hỏi ai. */}
          {r.plain_points && r.plain_points.length > 0 && (
            <ul className="wh-points">{r.plain_points.map((x, k) => <li key={k}>{x}</li>)}</ul>
          )}
          {r.events.length > 0 && (
            <p className="wh-dmg"><a href={`/thiet-hai?lat=${lat}&lon=${lon}&start=${r.events[r.events.length - 1].start}`}>
              {t("Bị thiệt hại trong một đợt lũ? Lập hồ sơ ký số làm bằng chứng →", "Damaged in a flood? Build a signed evidence report →")}</a></p>
          )}
          {r.press && r.events.length > 0 && !invite && (
            <p className={`wh-press-sum${r.press.n_district ? " has" : ""}`}><Newspaper size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {r.press.text} <small>{r.press.limits}</small></p>
          )}
          {/* câu lời thường đã nói "không kết luận được vì nhà cửa/tán cây" thì không lặp lại ô ghi chú cùng ý */}
          {r.urban && r.plain?.level !== "blind" && <p className="wh-surface" role="note"><b>{t("Khu đô thị — radar không thấy được ngập giữa nhà cửa.", "Urban area — radar can't see flooding between buildings.")}</b> {r.urban.note}</p>}
          {r.canopy && r.plain?.level !== "blind" && <p className="wh-surface" role="note"><b>{t("Tán cây dày — radar không thấy được nước dưới tán.", "Dense canopy — radar can't see water beneath it.")}</b> {r.canopy.note}</p>}
          {/* điểm chặn 1: radar mù (nhà cửa / tán cây) → hỏi người ở đó */}
          {(r.urban || r.canopy || r.plain?.level === "blind") && <GroundFlood lat={lat} lon={lon} />}
          {r.cropland && <p className="wh-surface wh-crop" role="note"><b>{t("Ruộng — có thể lẫn nước tưới theo vụ.", "Cropland — may include seasonal irrigation.")}</b> {r.cropland.note}</p>}
          {r.water_surface && <p className="wh-surface" role="note"><b>{t("Khung đo có mặt nước thường xuyên.", "The frame contains permanent water.")}</b> {r.water_surface.note}</p>}
          {!!r.n_failed && <p className="wh-surface" role="note"><b>{t("Chưa đọc đủ ảnh radar.", "Not every radar image was read.")}</b> {r.failed_note}</p>}
          {/* có câu lời thường ở trên thì dòng số liệu kỹ thuật lùi xuống cỡ chữ thường */}
          {(!r.plain || tech) && <p className={r.plain ? "wh-sum wh-sum-tech" : "wh-sum"}>{r.plain ? summary : <b>{summary}</b>}</p>}
          <Chart r={r} />
          {onScene && <MapScrubber r={r} lat={lat} lon={lon} onScene={onScene} focus={focus} />}
          <button type="button" className="wh-off wh-tech-toggle" aria-expanded={tech} onClick={() => setTech((v) => !v)}>
            {tech ? t("Ẩn chi tiết kỹ thuật", "Hide technical details")
                  : t("Chi tiết kỹ thuật (dB, ngưỡng, phương pháp)", "Technical details (dB, threshold, method)")}</button>
          {tech && <p className="eu-src">{r.flood_season
            ? t(`Đường: trung vị tán xạ VV (dB); vạch đứt: ngưỡng nước −18 dB; khối xanh lam: đợt trong mùa lũ; khối xanh rêu: đợt ngoài mùa lũ. Mùa lũ của điểm: tháng ${r.flood_season.text} — các tháng mưa nhiều nhất (ERA5 ${r.flood_season.window}) cộng tháng liền sau.`,
                `Line: median VV backscatter (dB); dashed: −18 dB water threshold; blue blocks: flood-season events; olive blocks: out-of-season events. Flood season here: months ${r.flood_season.text} — the wettest months (ERA5 ${r.flood_season.window}) plus the following month.`)
            : t("Đường: trung vị tán xạ VV (dB); vạch đứt: ngưỡng nước −18 dB; khối xanh: đợt nước phủ.",
                "Line: median VV backscatter (dB); dashed: −18 dB water threshold; blue blocks: water events.")}</p>}
          {r.events.length > 0 && (
            <p className="wh-cf-note">{getToken()
              ? t("Bạn biết ruộng này? Bấm trả lời từng đợt bên dưới — mỗi câu là sự thật mặt đất để kiểm radar và lớp mùa lũ.",
                  "Know this field? Answer each event below — every answer is ground truth for checking the radar and the flood-season layer.")
              : t("Bạn biết ruộng này? Bấm Có ngập / Không / Không rõ ở từng đợt bên dưới. Lần đầu chỉ cần email và mật khẩu để tạo tài khoản miễn phí, ngay tại chỗ.",
                  "Know this field? Tap Flooded / No / Not sure on each event below. The first time, just an email and password to create a free account, right here.")}</p>
          )}
          {r.events.length > 0 && <InviteConfirm lat={lat} lon={lon} />}
          {r.events.length > 0 && (
            <ol className="wh-list">
              {r.events.slice().reverse().map((e) => (
                <li key={e.start}>
                  <b>{e.start === e.end ? dmy(e.start, lang === "en") : `${dmy(e.start, lang === "en")} → ${dmy(e.end, lang === "en")}`}</b>
                  {e.season && <span className={`wh-season ${e.season}`}>{e.season === "in" ? t("trong mùa lũ", "flood season") : t("ngoài mùa lũ", "out of season")}</span>}
                  <span>{t(`phủ ${e.peak_cover} thửa`, `${e.peak_cover} of plot covered`)} · {t(`${e.n_scenes} ảnh radar`, `${e.n_scenes} radar images`)}{tech && <> · {e.min_flag_db != null && e.flag_pct != null
                    ? t(`VV phân vị ${e.flag_pct} thấp nhất ${e.min_flag_db} dB (ngưỡng −18; trung vị ${e.min_p50_db})`,
                        `lowest VV p${e.flag_pct} ${e.min_flag_db} dB (threshold −18; median ${e.min_p50_db})`)
                    : t(`VV trung vị thấp nhất ${e.min_p50_db} dB`, `lowest median VV ${e.min_p50_db} dB`)}</>}</span>
                  {!invite && <PressLine m={e.press} />}
                  {onScene && <button type="button" className="wh-off" onClick={() => setFocus({ date: wettestOfEvent(r, e.dates ?? [e.start]), n: Date.now() })}>
                    {t("Xem ảnh radar trên bản đồ", "Show radar image on the map")}</button>}
                  {(() => {
                    const pair = comparePair(r.series, e, r.events);
                    return pair && (
                      <button type="button" className="wh-off" aria-expanded={compare === e.start}
                              onClick={() => setCompare(compare === e.start ? null : e.start)}>
                        {compare === e.start ? t("Ẩn so sánh trước – sau", "Hide before – after") : t("So sánh radar trước – sau", "Compare radar before – after")}</button>
                    );
                  })()}
                  {compare === e.start && (() => {
                    const pair = comparePair(r.series, e, r.events);
                    return pair && <RadarCompare lat={lat} lon={lon} before={pair.before} after={pair.after} onClose={() => setCompare(null)} />;
                  })()}
                  <ConfirmEvent lat={lat} lon={lon} start={e.start} count={counts[e.start]} onSaved={saved} />
                </li>
              ))}
            </ol>
          )}
          <MonthCalendar r={r} />
          {r.rice_calendar && <RiceCalendarView rc={r.rice_calendar} lat={lat} lon={lon} />}
          {thanks && <p className="wh-thanks" role="status">{thanks}</p>}
          {tech && <p className="eu-src">{r.method}</p>}
          <p className="doc-note">{r.limits}</p>
        </>
      )}
    </section>
  );
}


/** Mời NGƯỜI THẬT ở thửa xác nhận từng đợt (kiểm thực địa — water_field_protocol.json): điện thoại mở bảng chia sẻ (Zalo,
 *  Messenger…), máy tính chép link. Link mở trang thửa công khai, cuộn thẳng tới lịch sử nước. Không tự tạo tài khoản. */
function InviteConfirm({ lat, lon }: { lat: number; lon: number }) {
  const { t } = useLang();
  const [done, setDone] = useState<string | null>(null);
  async function invite() {
    const url = `${window.location.origin}/plot/${lat.toFixed(5)},${lon.toFixed(5)}?xac-nhan=1`;
    const text = t("Bạn biết thửa này? Radar ghi nhận các đợt nước dưới đây — bấm xác nhận đợt nào ngập thật giúp mình.",
                   "Know this plot? Radar recorded the water events below — please confirm which ones really flooded.");
    try {
      if (navigator.share) {
        await navigator.share({ title: "TerraTwin", text, url });
        setDone(t("Đã mở bảng chia sẻ.", "Share sheet opened."));
        return;
      }
      await navigator.clipboard.writeText(`${text} ${url}`);
      setDone(t("Đã chép link — dán vào Zalo hoặc tin nhắn.", "Link copied — paste it into Zalo or a message."));
    } catch {
      setDone(url);
    }
  }
  return (
    <p className="wh-invite">
      <button type="button" className="bat-btn ghost" onClick={invite}>
        {t("Mời người ở đó xác nhận (gửi qua Zalo…)", "Invite people there to confirm (send via Zalo…)")}
      </button>
      {done && <small role="status"> {done}</small>}
    </p>
  );
}
