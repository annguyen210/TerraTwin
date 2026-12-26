"use client";
import DataMark from "@/components/DataMark";

/**
 * KẾ HOẠCH THỬA CỦA BẠN — tầng "vậy tôi PHẢI LÀM GÌ" mà trước đây thiếu.
 *
 * Trước: chọn chỗ → đọc lưới rủi ro → hết. Rất mông lung. Panel này gom bốn thứ
 * người dùng thật sự cần, ngay dưới lưới rủi ro, thành một câu trả lời hành động:
 *
 *   1. VIỆC CẦN LÀM   — mỗi cảnh báo → việc cụ thể, có NGÀY, nguy hiểm trước.
 *   2. NGÀY AN TOÀN   — 7 ngày tới ngày nào trống để làm đồng.
 *   3. GIÁ TRỊ RỦI RO — quy ra tiền (ƯỚC LƯỢNG, khai báo rõ, đổi theo cây trồng).
 *   4. TRÍ TUỆ VÙNG   — vùng cùng "bộ gen" đất để học kinh nghiệm (genome, gọi riêng).
 *   5. TỰ CANH        — trạng thái nền + năng lực rà soát tự động.
 *
 * Không mô hình mới: /api/plan compose từ scan; goalseek/genome là service đã có.
 * Mọi con số tiền đều gắn cờ 🧪 ước lượng, kèm giả định — không bịa số chính xác.
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Brain, CalendarDays, Camera, Coins, Compass, FileSignature, FileText, Printer, Satellite, ShieldCheck, Info, AlertTriangle, CheckCircle2, FlaskConical, Wheat, ListChecks } from "lucide-react";
import {
  getMyQuestions,
  issueDossier,
  uploadEvidence,
  getPlan,
  getToken,
  runAnomalyMl,
  runGenome,
  runGoalSeek,
  sendTapAnswer,
  waterPoll,
  waterStart,
  type AnomalyMl,
  type GenomeResult,
  type GoalSeekResult,
  type PlotPlan as Plan,
  type TapQuestion,
} from "@/lib/api";
import { useLang } from "@/lib/i18n";
import ModuleIcon from "@/components/ModuleIcon";
import FieldWeek from "@/components/FieldWeek";

type T = (vi: string, en: string) => string;

// "2026-10-05" → "05/10": cách người Việt đọc ngày (không phải "10-05").
const ddmm = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

// Tên đặc trưng cho phần "độ hiếm tổ hợp" — đọc được cho người thường.
// Phải phủ ĐỦ biến của backend/app/ml/dataset.py FEATURES — kiểm A–Z 24/11/2026: hiện thô "drange, rain_3d, wb_60d".
// Biến lạ chưa có nhãn thì ẩn, không in tên biến (xem chỗ dùng bên dưới).
const DRIVER_L: Record<string, [string, string]> = {
  rain_1d: ["Mưa trong ngày", "Rain today"],
  rain_3d: ["Mưa dồn 3 ngày", "3-day rain"],
  rain_15d: ["Mưa dồn 15 ngày", "15-day rain"],
  wb_7d: ["Cân bằng nước 7 ngày (mưa trừ bốc hơi)", "7-day water balance (rain minus evaporation)"],
  wb_60d: ["Cân bằng nước 60 ngày", "60-day water balance"],
  drange: ["Chênh nhiệt ngày–đêm", "Day–night temperature range"],
  wind_max: ["Gió mạnh nhất", "Strongest wind"],
  tmax: ["Nhiệt tối đa", "Max temp"],
  tmin: ["Nhiệt tối thiểu", "Min temp"],
  rain_7d: ["Mưa 7 ngày", "7-day rain"],
  rain_30d: ["Mưa 30 ngày", "30-day rain"],
  rain_60d: ["Mưa 60 ngày", "60-day rain"],
  dry_streak: ["Chuỗi ngày khô", "Dry streak"],
  wet_streak: ["Chuỗi ngày mưa", "Wet streak"],
  humidity: ["Độ ẩm", "Humidity"],
  wind: ["Gió", "Wind"],
};

const RISK_HEX: Record<string, string> = {
  danger: "#e5705a",
  warning: "#e0a44a",
  safe: "#3ecb83",
};

function leadBadge(n: number | null, t: T): string {
  if (n == null) return "";
  if (n <= 0) return t("hôm nay", "today");
  if (n === 1) return t("ngày mai", "tomorrow");
  return t(`còn ${n} ngày`, `in ${n} days`);
}

export default function PlotPlan({
  lat,
  lon,
  area,
  onSelectModule,
  areaPick = false,
}: {
  lat: number;
  lon: number;
  area?: number | null;
  onSelectModule?: (id: string) => void;
  /** Điểm giữa một ĐỊA DANH (chưa phải thửa) — không phát hành hồ sơ ký số cho nó (kiểm như người dùng 26/12/2026). */
  areaPick?: boolean;
}) {
  const { t, lang } = useLang();
  const router = useRouter();
  const [issuing, setIssuing] = useState<string | null>(null);   // null = rảnh; chuỗi = đang làm gì
  const [issueErr, setIssueErr] = useState<string | null>(null);
  // Lịch sử nước radar chưa đọc xong lúc bấm phát hành → hỏi: chờ xong hay phát hành ngay (hồ sơ ghi mục đó là THIẾU).
  const [waterPending, setWaterPending] = useState<string | null>(null);   // job_id đang chạy
  async function issueNow() {
    setIssueErr(null);
    try {
      const ids: string[] = [];
      for (let i = 0; i < photos.length; i++) {
        setIssuing(t(`Đang kiểm ảnh ${i + 1}/${photos.length}…`, `Checking photo ${i + 1}/${photos.length}…`));
        ids.push((await uploadEvidence(lat, lon, area, photos[i])).id);
      }
      setIssuing(t("Đang phát hành…", "Issuing…"));
      const d = await issueDossier(lat, lon, area, ids);
      router.push(`/h/${d.id}?moi=1`);
    } catch (e) {
      setIssueErr((e as Error).message);
      setIssuing(null);
    }
  }
  const [photos, setPhotos] = useState<File[]>([]);
  // null = để máy chủ tự chọn theo loại đất THẬT (ESA WorldCover); chỉ khi người
  // dùng bấm một loại cây thì mới gửi lên. Không còn mặc định "lúa" cho mọi nơi.
  const [crop, setCrop] = useState<string | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [genome, setGenome] = useState<GenomeResult | null>(null);
  const [genErr, setGenErr] = useState(false);
  const [ask, setAsk] = useState<Record<string, GoalSeekResult | "loading">>({});
  // Câu hỏi chờ CHÍNH người này xác nhận (đóng vòng khép kín ngay trong app).
  // getMyQuestions cần đăng nhập; chưa đăng nhập → 401 → nuốt lỗi, không hiện gì.
  const [questions, setQuestions] = useState<TapQuestion[]>([]);
  const [qDone, setQDone] = useState<Record<number, string>>({});
  // Độ hiếm TỔ HỢP (anomaly-ml) — mô hình đã huấn luyện, vai trò ĐỐI CHIẾU.
  const [aml, setAml] = useState<AnomalyMl | null>(null);

  // Đổi thửa → quay về tự nhận loại đất, không mang lựa chọn cây của thửa trước.
  useEffect(() => setCrop(null), [lat, lon]);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setErr(null);
    // Kiểm A–Z 24/11/2026 (Ba Tri): kế hoạch tải lúc nguồn thời tiết đang bị chặn (429) → "Chưa nói được ngày nào an
    // toàn — 4 hiểm hoạ chưa kết luận" KẸT nguyên trang, trong khi lưới mũi nhọn quét lại đã có đủ số và thẻ đầu ghi "yên".
    // Còn ngày "chưa kết luận" thì tự hỏi lại, tối đa 3 lần, cách 45 giây.
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = (first: boolean) =>
      getPlan(lat, lon, area ?? undefined, crop)
        .then((p) => {
          if (!live) return;
          setPlan(p);
          setLoading(false);
          if (p.safe_window?.days.some((d) => d.unknown) && ++tries <= 3) timer = setTimeout(() => load(false), 45_000);
        })
        .catch((e) => live && first && (setErr(e.message), setLoading(false)));
    load(true);
    return () => {
      live = false;
      if (timer) clearTimeout(timer);
    };
  }, [lat, lon, area, crop, lang]);

  // Vùng tương đồng gọi RIÊNG: lần đầu phải dựng lưới cả nước nên chậm, không
  // được để nó chặn kế hoạch chính hiện ra.
  useEffect(() => {
    let live = true;
    setGenome(null);
    setGenErr(false);
    runGenome(lat, lon, 3)
      .then((g) => live && setGenome(g))
      .catch(() => live && setGenErr(true));
    return () => {
      live = false;
    };
  }, [lat, lon, lang]);

  async function doAsk(id: string) {
    setAsk((a) => ({ ...a, [id]: "loading" }));
    try {
      const r = await runGoalSeek(id, lat, lon);
      setAsk((a) => ({ ...a, [id]: r }));
    } catch {
      setAsk((a) => {
        const n = { ...a };
        delete n[id];
        return n;
      });
    }
  }

  useEffect(() => {
    // getMyQuestions cần đăng nhập. Trước đây vẫn gọi khi chưa đăng nhập rồi
    // .catch nuốt lỗi — nhưng request 401 vẫn bị gửi, để lại một dòng đỏ trong
    // console. Chưa có token thì ĐỪNG gọi: không câu hỏi để hỏi, cũng không 401.
    if (!getToken()) {
      setQuestions([]);
      return;
    }
    let live = true;
    // Chỉ câu hỏi của ĐÚNG thửa đang xem (cách ≤ 300 m) — kiểm A–Z 24/11/2026: đang xem Ba Tri mà hỏi "thửa Hội An … Bạn ở
    // trên thửa". Câu của mọi thửa đã có ở trang đầu / Hôm nay.
    const near = (q: TapQuestion) => q.plot_lat != null && q.plot_lon != null
      && Math.hypot(q.plot_lat - lat, (q.plot_lon - lon) * Math.cos((lat * Math.PI) / 180)) * 111_320 <= 300;
    getMyQuestions(20)
      .then((r) => live && setQuestions(r.questions.filter(near).slice(0, 5)))
      .catch(() => {});          // token hết hạn giữa chừng → im lặng bỏ qua
    return () => {
      live = false;
    };
  }, [lat, lon, lang]);

  useEffect(() => {
    let live = true;
    setAml(null);
    runAnomalyMl(lat, lon)
      .then((d) => live && setAml(d))
      .catch(() => {});          // mô hình đối chiếu là bổ sung, hỏng thì bỏ qua
    return () => {
      live = false;
    };
  }, [lat, lon, lang]);

  async function answerQ(q: TapQuestion, value: "yes" | "no" | "unsure") {
    if (!q.token || qDone[q.alert_id]) return;
    setQDone((d) => ({ ...d, [q.alert_id]: "sending" }));
    try {
      const r = await sendTapAnswer(q.token, value);
      setQDone((d) => ({ ...d, [q.alert_id]: r.message }));
    } catch {
      setQDone((d) => {
        const n = { ...d };
        delete n[q.alert_id];
        return n;
      });
    }
  }

  if (loading && !plan) {
    return (
      <div className="plan plan-skel">
        <div className="plan-head"><Compass size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Đang lập kế hoạch cho thửa…", "Building the plot's plan…")}</div>
      </div>
    );
  }
  if (err || !plan || plan.serviceable === false) return null;

  const actions = plan.actions ?? [];
  const sw = plan.safe_window;
  const value = plan.value;
  const watch = plan.watch;
  const crops = plan.crops ?? [];
  const twin = genome?.available ? genome.twins?.[0] : null;

  return (
    <div className="plan">
      <div className="plan-head">
        <div className="plan-head-main">
          <Compass size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Kế hoạch cho thửa của bạn", "Your plot's plan")}
          <span className="plan-sub">
            {plan.n_alerts
              ? t(`${plan.n_alerts} việc cần lưu ý · sắp theo mức nguy hiểm`,
                  `${plan.n_alerts} thing${plan.n_alerts === 1 ? "" : "s"} to note · sorted by severity`)
              : t("Không có cảnh báo — nhưng vẫn có kế hoạch canh nền",
                  "No alerts — but there's still a background watch plan")}
          </span>
        </div>
        <div className="plan-head-btns">
          <Link prefetch={false}
            className="plan-print"
            href={`/plot/${lat.toFixed(5)},${lon.toFixed(5)}`}
            title={t("Sổ tay thửa — hồ sơ dữ liệu chia sẻ được (ngân hàng, bảo hiểm, người mua)",
                     "Land Passport — shareable data record (bank, insurer, buyer)")}
          >
            <FileText size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Sổ tay thửa", "Land Passport")}
          </Link>
          <button
            className="plan-print"
            onClick={() => window.print()}
            title={t("In hoặc lưu PDF để đưa hợp tác xã / cán bộ xã", "Print or save PDF for the co-op / commune officer")}
          >
            <Printer size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("In / lưu", "Print / save")}
          </button>
          {getToken() ? (
          <label
            className="plan-print plan-photo-pick"
            title={t("Ảnh GỐC chụp tại thửa (còn GPS) — TerraTwin kiểm vị trí, thời điểm, dấu chỉnh sửa và ảnh dùng lại",
                     "ORIGINAL photos taken at the plot (with GPS) — TerraTwin checks location, time, edits and reuse")}
          >
            <Camera size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {photos.length ? t(`${photos.length} ảnh thực địa`, `${photos.length} field photo(s)`)
                              : t("Kèm ảnh thực địa", "Add field photos")}
            <input
              id="plan-field-photos"
              type="file"
              accept="image/jpeg,image/png"
              multiple
              hidden
              onChange={(e) => setPhotos(Array.from(e.target.files ?? []).slice(0, 6))}
            />
          </label>
          ) : (
            <span className="plan-print plan-photo-pick" aria-disabled="true"
                  title={t("Đăng nhập để kèm ảnh thực địa (mỗi tài khoản có trần số ảnh). Hồ sơ không kèm ảnh vẫn phát hành được.",
                           "Sign in to attach field photos (each account has a photo limit). Dossiers without photos can still be issued.")}>
              <Camera size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Đăng nhập để kèm ảnh", "Sign in to add photos")}
            </span>
          )}
          <button
            className="plan-print plan-issue-btn"
            disabled={issuing !== null || areaPick}
            onClick={async () => {
              setIssueErr(null);
              // Nối vào việc đọc radar đang chạy (không trừ hạn mức lần hai). Lỗi / tính năng tắt → phát hành như cũ.
              try {
                const w = await waterStart(lat, lon);
                if (w.state !== "done" && w.job_id) { setWaterPending(w.job_id); return; }
              } catch { /* không chặn phát hành */ }
              await issueNow();
            }}
            title={areaPick ? t("Đây mới là điểm giữa khu vực — kéo bản đồ cho đúng thửa vào ô ngắm ✛ rồi bấm “Phân tích đúng thửa ở giữa”.",
                                "This is only the centre of the area — move your plot into the ✛ crosshair and tap “Analyze the plot at center”.")
                   : t("Phát hành Hồ sơ đất số: ký số Ed25519, có QR để ngân hàng / người mua tự kiểm bản gốc",
                     "Issue a Digital Land Dossier: Ed25519-signed, with a QR so banks / buyers can verify the original")}
          >
            <FileSignature size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {issuing ?? t("Phát hành hồ sơ đất số", "Issue land dossier")}
          </button>
        </div>
      </div>
      {waterPending && (
        <div className="plan-assume plan-wait" role="group" aria-label={t("Lịch sử nước chưa đọc xong", "Water history not finished")}>
          <p role="alert">{t("Lịch sử nước radar của thửa này đang được đọc (thửa mới thường khoảng 2 phút). Phát hành NGAY thì hồ sơ ký sẽ ghi mục này là THIẾU — không thể bổ sung sau, vì nội dung đã ký không sửa được.",
                "This plot's radar water history is still being read (a new plot usually takes about 2 minutes). Issuing NOW records that section as MISSING in the signed dossier — it can't be added later, since signed content can't change.")}</p>
          <div className="plan-wait-btns">
            <button className="bat-btn" disabled={issuing !== null} onClick={async () => {
              const id = waterPending;
              setIssueErr(null);
              try {
                for (;;) {
                  const s = await waterPoll(id);
                  if (s.state === "done") break;
                  if (s.state === "error") throw new Error(s.message || t("Đọc radar lỗi — có thể phát hành không kèm mục này.", "Radar read failed — you can issue without this section."));
                  setIssuing(s.progress ? t(`Chờ radar: ${s.progress.done}/${s.progress.total} cảnh…`, `Waiting for radar: ${s.progress.done}/${s.progress.total} scenes…`)
                                        : t("Chờ radar…", "Waiting for radar…"));
                  await new Promise((r) => setTimeout(r, 3000));
                }
                setWaterPending(null);
                await issueNow();
              } catch (e) { setIssueErr((e as Error).message); setIssuing(null); }
            }}>{t("Chờ đọc xong rồi phát hành", "Wait, then issue")}</button>
            <button className="bat-btn ghost" disabled={issuing !== null} onClick={async () => { setWaterPending(null); await issueNow(); }}>
              {t("Phát hành ngay (thiếu lịch sử nước)", "Issue now (without water history)")}</button>
          </div>
        </div>
      )}
      {issueErr && <p className="plan-assume"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {issueErr}</p>}

      {/* CÂU HỎI CHO BẠN — đóng vòng khép kín. Chỉ hiện khi đã đăng nhập và có
          cảnh báo cũ tới hạn kiểm chứng. Trả lời ngay tại đây → /api/tap → quan sát. */}
      {questions.length > 0 && (
        <section className="plan-sec plan-ask">
          <h4 className="plan-h"><Wheat size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(`Giúp chỉnh mô hình — ${questions.length} câu hỏi cho bạn`,
                                       `Help tune the model — ${questions.length} question(s) for you`)}</h4>
          <p className="plan-note" style={{ marginTop: 0 }}>
            {t("Cảnh báo cũ đã tới lúc kiểm chứng. Bạn ở trên thửa — câu trả lời của bạn được ưu tiên hơn số liệu vệ tinh, và giúp chỉnh ngưỡng cho cả vùng.",
               "Past alerts are due for verification. You're on the plot — your answer outranks satellite data, and helps tune thresholds for the whole region.")}
          </p>
          <ul className="plan-qs">
            {questions.map((q) => {
              const done = qDone[q.alert_id];
              return (
                <li key={q.alert_id}>
                  <p className="pq-q">{q.question}</p>
                  {done && done !== "sending" ? (
                    <p className="pq-done"><CheckCircle2 size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {done}</p>
                  ) : (
                    <div className="pq-btns">
                      {q.options.map((o) => (
                        <button
                          key={o.value}
                          disabled={done === "sending"}
                          className={`pq-btn pq-${o.value}`}
                          onClick={() => answerQ(q, o.value)}
                        >
                          {done === "sending" ? "…" : o.label}
                        </button>
                      ))}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {/* 1. VIỆC CẦN LÀM */}
      <section className="plan-sec">
        <h4 className="plan-h"><ListChecks size={16} aria-hidden="true" className="ui-ic" /> {t("Việc cần làm", "To do")}{actions.length ? ` (${actions.length})` : ""}</h4>
        {actions.length === 0 ? (
          <p className="plan-clear">
            {t("7 ngày tới không có mối đe doạ nào dùng dữ liệu thật. Không phải làm gì gấp — TerraTwin vẫn canh nền cho bạn (xem mục Tự canh bên dưới).",
               "No real-data threats in the next 7 days. Nothing urgent — TerraTwin keeps watching in the background (see Auto-watch below).")}
          </p>
        ) : (
          <ul className="plan-actions">
            {actions.map((a) => {
              const r = ask[a.id];
              return (
                <li key={a.id} style={{ borderLeftColor: RISK_HEX[a.risk_level] }}>
                  <div className="pa-top">
                    <b
                      className="pa-name"
                      onClick={() => onSelectModule?.(a.id)}
                      title={t("Xem chi tiết mũi nhọn này", "See this spearhead in detail")}
                    >
                      <ModuleIcon id={a.id} fallback={a.icon} /> {a.name}
                    </b>
                    {a.when && (
                      <span
                        className="pa-when"
                        style={{ color: RISK_HEX[a.risk_level] }}
                      >
                        {a.when_weekday} {ddmm(a.when)} · {leadBadge(a.lead_days, t)}
                      </span>
                    )}
                  </div>
                  <p className="pa-head">{a.headline}</p>
                  <p className="pa-do">
                    <span>{t("Nên làm:", "Do:")}</span> {a.do}
                  </p>
                  {a.can_ask &&
                    (r === "loading" ? (
                      <p className="pa-ask-load">{t("Đang mô phỏng ngược…", "Running inverse simulation…")}</p>
                    ) : r ? (
                      <div className="pa-ask">
                        <b><Compass size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {r.headline}</b>
                        <ul>
                          {r.levers.map((l, i) => (
                            <li key={i} className={l.feasible ? "" : "infeasible"}>
                              <span>{l.lever}:</span> {l.answer}
                            </li>
                          ))}
                        </ul>
                        {r.combined && <p className="pa-comb">{r.combined.answer}</p>}
                        <small>{r.method}</small>
                      </div>
                    ) : (
                      <button className="pa-askbtn" onClick={() => doAsk(a.id)}>
                        <Compass size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Cần điều kiện gì mới an toàn?", "What conditions make it safe?")}
                      </button>
                    ))}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* 2. NGÀY AN TOÀN */}
      {sw && (
        <section className="plan-sec">
          <h4 className="plan-h"><CalendarDays size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Ngày an toàn (7 ngày tới)", "Safe days (next 7 days)")}</h4>
          <div className="plan-week">
            {sw.days.map((d) => (
              <div
                key={d.date}
                className={`pw-day ${d.safe ? "safe" : d.unknown ? "unknown" : "risky"}`}
                title={d.safe ? t("Không cảnh báo", "No alerts")
                  : d.unknown ? t("Chưa kết luận được — thiếu dữ liệu", "Not concluded — missing data")
                  : d.hazards.join(", ")}
              >
                <span className="pw-wd">{d.weekday}</span>
                <span className="pw-dt">{ddmm(d.date)}</span>
                <span className="pw-dot">{d.safe ? "✓" : d.unknown ? "?" : d.hazards.length}</span>
              </div>
            ))}
          </div>
          <p className="plan-note">{sw.headline}</p>
        </section>
      )}

      {/* 2b. VIỆC ĐỒNG 7 NGÀY (24/12/2026) — phun / bón / gặt / tưới theo dự báo của đúng thửa */}
      <FieldWeek lat={lat} lon={lon} />

      {/* 3. GIÁ TRỊ ĐANG CHỊU RỦI RO */}
      {value && (
        <section className="plan-sec">
          <h4 className="plan-h"><Coins size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Giá trị đang chịu rủi ro", "Value at risk")}</h4>
          {value.land_use && (
            <div className="plan-landuse" title={value.land_use.source}>
              <span className="lu-k">{t("Loại đất tại thửa", "Land type at plot")}</span>
              <div className="lu-bar" aria-hidden="true">
                {value.land_use.classes.map((c) => (
                  <span key={c.code} className={`lu-${c.group}`} style={{ width: `${c.pct}%` }} />
                ))}
              </div>
              <span className="lu-v">
                {value.land_use.classes.slice(0, 3).map((c) => `${c.name} ${c.pct.toFixed(0)}%`).join(" · ")}
              </span>
              <small className="lu-src">{value.land_use.source}</small>
            </div>
          )}
          <div className="plan-crops">
            <span>{t("Loại canh tác:", "Crop type:")}</span>
            {crops.map((c) => (
              <button
                key={c.id}
                className={(crop ?? value.crop) === c.id ? "on" : ""}
                aria-pressed={(crop ?? value.crop) === c.id}
                onClick={() => setCrop(c.id)}
              >
                {c.label}
              </button>
            ))}
          </div>
          <p className={`plan-value-head${value.applicable === false ? " na" : value.at_risk ? "" : " safe"}`}>
            {value.headline}
          </p>
          {value.land_use_note && <p className="plan-assume"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {value.land_use_note}</p>}
          {value.items.length > 0 && (
            <ul className="plan-value">
              {value.items.map((it) => (
                <li key={it.id}>
                  <span className="pv-name">
                    <ModuleIcon id={it.id} fallback={it.icon} /> {it.name}
                  </span>
                  <span className="pv-stake">{it.stake_text}</span>
                  <span className="pv-pct">
                    {t("thiệt hại", "loss")} {it.loss_pct[0]}–{it.loss_pct[1]}%
                  </span>
                </li>
              ))}
            </ul>
          )}
          {/* Info = lý do từ dữ liệu thật (loại đất); bình thí nghiệm = con số ước lượng theo giả định */}
          <p className="plan-assume">{value.applicable === false ? <Info size={14} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> : <DataMark kind="est" />} {value.assumption}</p>
        </section>
      )}

      {/* 4. TRÍ TUỆ VÙNG (genome) */}
      <section className="plan-sec">
        <h4 className="plan-h"><Satellite size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Vùng giống thửa bạn — học từ nơi cùng “bộ gen” đất",
                                     "Regions like yours — learn from places with the same land “genome”")}</h4>
        {genErr ? (
          <p className="plan-note">{t("Chưa dựng được vùng tương đồng (kiểm tra mạng).", "Couldn't build similar regions (check network).")}</p>
        ) : !genome ? (
          <p className="plan-note">{t("Đang tìm vùng cùng địa hình & khí hậu…", "Finding regions with the same terrain & climate…")}</p>
        ) : twin ? (
          <>
            <p className="plan-value-head">{genome.headline}</p>
            <div className="plan-twins">
              {genome.twins!.slice(0, 3).map((tw, i) => (
                <div key={i} className="pt-cell">
                  <b>{tw.similarity_pct}%</b>
                  <span>{t("giống", "similar")}</span>
                  <small>{t("cách", "away")} {tw.distance_km.toFixed(0)} km</small>
                </div>
              ))}
            </div>
            <p className="plan-note">{genome.why_useful}</p>
            {genome.caveat && <p className="plan-assume"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {genome.caveat}</p>}
          </>
        ) : (
          <p className="plan-note">{genome.message || t("Không tìm được vùng tương đồng.", "No similar region found.")}</p>
        )}
      </section>

      {/* 6. ĐỘ HIẾM TỔ HỢP — mô hình AI đã huấn luyện, vai trò ĐỐI CHIẾU */}
      {aml?.available && (
        <section className="plan-sec">
          <h4 className="plan-h"><Brain size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Độ hiếm tổ hợp thời tiết (mô hình AI đối chiếu)", "Weather-combination rarity (AI cross-check model)")}</h4>
          <div className="plan-aml">
            <div className="aml-meter">
              <div className="aml-bar">
                <span style={{ width: `${Math.min(100, Math.max(0, aml.percentile ?? 0))}%` }} />
              </div>
              <b>{(aml.percentile ?? 0).toFixed(0)}%</b>
            </div>
            <p className="plan-value-head" style={{ margin: 0 }}>{aml.verdict}</p>
          </div>
          {aml.top_drivers && aml.top_drivers.length > 0 && (
            <div className="aml-drivers">
              <span>{t("Yếu tố đóng góp:", "Contributing factors:")}</span>
              {aml.top_drivers.filter((d) => DRIVER_L[d.feature]).slice(0, 3).map((d) => (
                <span key={d.feature} className="aml-chip">{t(DRIVER_L[d.feature][0], DRIVER_L[d.feature][1])}</span>
              ))}
            </div>
          )}
          <p className="plan-assume"><FlaskConical size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {aml.role}{aml.caveat ? ` ${aml.caveat}` : ""}</p>
        </section>
      )}

      {/* 5. TỰ CANH */}
      {watch && (
        <section className="plan-sec plan-watch">
          <h4 className="plan-h"><ShieldCheck size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("TerraTwin tự canh thửa này", "TerraTwin watches this plot for you")}</h4>
          <p className="plan-value-head">{watch.headline}</p>
          <p className="plan-note">{watch.capability}</p>
        </section>
      )}

      {/* N7 — câu miễn trừ luôn đi kèm cảnh báo, kèm link sổ điểm để nó là sự
          thật đo được chứ không phải một dòng chối bỏ trách nhiệm. */}
      <p className="plan-disclaimer">
        <AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Dự báo tham khảo, có sai số — không thay thế bản tin chính thức của Trung tâm Dự báo KTTV quốc gia (nchmf.gov.vn) và chỉ đạo của cơ quan phòng chống thiên tai địa phương.",
               "A reference forecast with error margins — not a substitute for official bulletins from Vietnam's national forecasting centre (nchmf.gov.vn) or local disaster-authority guidance.")}{" "}
        <a href="/about">{t("Xem tỉ lệ đúng/sai của chúng tôi", "See our accuracy record")}</a>.
      </p>
    </div>
  );
}
