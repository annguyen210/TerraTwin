"use client";

/**
 * "Thửa của tôi" — trang chủ cho người ĐÃ đăng nhập.
 *
 * VÌ SAO CẦN CHO "PHỔ CẬP". Một công cụ người ta phải NHỚ mở thì mở vài lần rồi
 * quên. Một thứ TỰ CANH đất và báo trước khi có chuyện thì người ta mở mỗi ngày
 * — và không rời được. Backend đã có Radar quét nền + kho cảnh báo; màn này đưa
 * đúng thứ đó lên đầu: "TerraTwin đang canh N thửa của bạn, đây là việc sắp tới".
 *
 * Chỉ hiện khi đã đăng nhập VÀ có thửa đã lưu — nếu chưa, để màn "đất của bạn ở
 * đâu" dẫn người dùng phân tích + lưu trước.
 */

import { headOf, levelOf, observedFor, worstForecast } from "@/lib/terraBadge";
import { useCallback, useEffect, useState } from "react";
import {
  ackAlert,
  getContribution,
  getMyQuestions,
  getPlotJournal,
  listAlerts,
  listPlots,
  resendVerification,
  runRadar,
  sendTapAnswer,
  type AlertRow,
  type RadarProgress,
  type AuthUser,
  type Contribution,
  type PlotJournal as Journal,
  type ServerPlot,
  type TapQuestion,
  createChannel, getChannelStatus, listChannels,
} from "@/lib/api";
import { enablePush, pushState } from "@/lib/push";
import BriefToday from "@/components/BriefToday";
import { getBriefStatus, toggleBrief } from "@/lib/api";
import PlotHistory from "@/components/PlotHistory";
import PlotJournal from "@/components/PlotJournal";
import Link from "next/link";
import { useLang } from "@/lib/i18n";
import { floodKey, floodLine, useFloodSummaries } from "@/components/FloodCount";
import { Bell, CircleCheck, Inbox, ScrollText, ShieldCheck, Sprout, Sun, TriangleAlert, Waves, ArrowRight } from "lucide-react";

const GRADE_COLOR: Record<string, string> = {
  A: "#2E9E67", B: "#3aa0a0", C: "#B07A2E", D: "#C2412E",
};
const RISK_COLOR: Record<string, string> = {
  danger: "#C2412E", warning: "#B07A2E", safe: "#2E9E67",
};

// Giờ chấm hạng thửa (P1-6). Máy chủ trả giờ UTC không kèm múi giờ → thêm "Z" để trình duyệt không hiểu nhầm là giờ máy.
function scoredWhen(at: string | null | undefined, lang: string): string {
  if (!at) return lang === "en" ? "scored when saved (time unknown)" : "chấm lúc lưu (không rõ giờ)";
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(at) ? at : at + "Z");
  if (Number.isNaN(d.getTime())) return "";
  const s = d.toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  return lang === "en" ? `scored ${s}` : `chấm lúc ${s}`;
}

export default function MyLand({
  user,
  onOpen,
}: {
  user: AuthUser | null;
  onOpen: (lat: number, lon: number, label: string) => void;
}) {
  const { t, lang } = useLang();
  const [plots, setPlots] = useState<ServerPlot[]>([]);
  const floods = useFloodSummaries(plots);                 // lịch sử ngập cạnh hạng (kiểm 24/10/2026)
  const [alerts, setAlerts] = useState<AlertRow[]>([]);
  const [questions, setQuestions] = useState<TapQuestion[]>([]);   // H6
  const [answered, setAnswered] = useState<Record<number, string>>({});
  const [loaded, setLoaded] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [scanProg, setScanProg] = useState<RadarProgress | null>(null);
  const [push, setPush] = useState<string>("");   // M1 — trạng thái web push
  // Điểm chặn 3 (26/12/2026): đếm kênh ngoài app + máy chủ có gửi được email không → nút một chạm "gửi về email của tôi".
  const [nCh, setNCh] = useState<number | null>(null);
  const [nEmail, setNEmail] = useState(0);         // kênh email ĐÚNG email tài khoản — đường bản tin thật sự dùng (rà mã PR #146)
  const [emailReady, setEmailReady] = useState(false);
  const [chBusy, setChBusy] = useState(false);
  const [chMsg, setChMsg] = useState<string | null>(null);
  const [brief, setBrief] = useState<boolean | null>(null);   // M4
  const [openId, setOpenId] = useState<number | null>(null);   // Đ9 — thửa đang mở lịch sử
  const [verifyMsg, setVerifyMsg] = useState<string | null>(null);   // N1
  const [contribution, setContribution] = useState<Contribution | null>(null);   // M5
  const [journals, setJournals] = useState<Record<number, Journal>>({});   // GĐ6 — từ lần mở trước
  const [cmp, setCmp] = useState<number[]>([]);   // GĐ6 — thửa chọn để so sánh

  async function resend() {
    setVerifyMsg(t("Đang gửi…", "Sending…"));
    try {
      const r = await resendVerification();
      setVerifyMsg(r.message);
    } catch (e) {
      setVerifyMsg((e as Error).message);
    }
  }

  useEffect(() => { pushState().then(setPush).catch(() => {}); }, []);
  // rà mã PR #140: tải lại theo TÀI KHOẢN hiện tại — đăng nhập sau / đổi tài khoản thì đếm lại, khách thì không gọi.
  const uid = user?.id;
  useEffect(() => {
    setNCh(null); setChMsg(null);
    if (!uid) return;
    let live = true;
    listChannels().then((c) => {
      if (!live) return;
      const on = c.filter((x) => x.enabled !== false);
      setNCh(on.length);
      setNEmail(on.filter((x) => x.kind === "email" && x.target.trim().toLowerCase() === (user?.email ?? "").trim().toLowerCase()).length);
    }).catch(() => {});
    getChannelStatus().then((s) => { if (live) setEmailReady(!!s.ready.email); }).catch(() => {});
    return () => { live = false; };
  }, [uid]);
  async function emailMe() {
    if (!user) return;
    setChBusy(true); setChMsg(null);
    try {
      await createChannel("email", user.email, "warning");
      setNCh((n) => (n ?? 0) + 1);
      setNEmail((n) => n + 1);
      setChMsg(t(`Đã bật: cảnh báo mức Cảnh báo trở lên sẽ gửi về ${user.email}. Đổi / gửi thử ở trang Tài khoản.`,
                 `On: alerts at Warning level and above will be emailed to ${user.email}. Change / send a test on the Account page.`));
    } catch (e) {
      setChMsg(e instanceof Error ? e.message : t("Không bật được.", "Could not enable."));
    } finally { setChBusy(false); }
  }
  // Chỉ gọi khi ĐÃ đăng nhập — trước đây khách cũng gọi và nhận 401 (báo cáo 12/10/2026, mục 10).
  useEffect(() => { if (user) getBriefStatus().then((r) => setBrief(r.enabled)).catch(() => {}); }, [user]);
  useEffect(() => { if (user) getContribution().then(setContribution).catch(() => {}); }, [user]);   // M5
  async function turnOnPush() {
    setPush("...");
    try { setPush(await enablePush()); } catch { setPush("off"); }
  }
  async function flipBrief() {
    const next = !brief;
    setBrief(next);
    try { await toggleBrief(next); } catch { setBrief(!next); }
  }

  const refresh = useCallback(async () => {
    if (!user) return;
    try {
      const [p, a, q] = await Promise.all([
        listPlots().catch(() => []),
        listAlerts(true, true).catch(() => []),        // chỉ cảnh báo CÒN HIỆU LỰC (quét 23/11/2026) — bộ đếm đếm sau lọc
        getMyQuestions(5).then((r) => r.questions).catch(() => []),
      ]);
      setPlots(p);
      setAlerts(a);
      setQuestions(q);
    } finally {
      setLoaded(true);
    }
  }, [user, lang]);      // đổi ngôn ngữ → tải lại câu hỏi đúng ngôn ngữ (kiểm A–Z 24/11/2026)

  // H6 — trả lời câu hỏi chờ NGAY tại đây (đóng vòng lặp tin cậy trong app).
  async function answer(q: TapQuestion, value: "yes" | "no" | "unsure") {
    if (!q.token) return;
    setAnswered((m) => ({ ...m, [q.alert_id]: value }));
    try {
      await sendTapAnswer(q.token, value);
    } catch {
      setAnswered((m) => { const n = { ...m }; delete n[q.alert_id]; return n; });
    }
  }

  useEffect(() => {
    refresh();
  }, [refresh]);

  // GĐ6 — nhật ký 4 thửa đầu: chỉ thửa CÓ thay đổi thật mới hiện; không có thì một câu yên tâm.
  useEffect(() => {
    let live = true;
    Promise.allSettled(plots.slice(0, 4).map((p) => getPlotJournal(p.id))).then((rs) => {
      if (!live) return;
      const m: Record<number, Journal> = {};
      rs.forEach((r, i) => { if (r.status === "fulfilled") m[plots[i].id] = r.value; });
      setJournals(m);
    });
    return () => { live = false; };
  }, [plots, lang]);

  async function scanNow() {
    setScanning(true);
    setScanProg(null);
    try {
      await runRadar(setScanProg);
      await refresh();
    } catch {
      /* im lặng — nút này chỉ là tiện, hỏng không được chặn màn */
    } finally {
      setScanning(false);
      setScanProg(null);
    }
  }

  async function ack(id: number) {
    setAlerts((xs) => xs.filter((a) => a.id !== id));
    try {
      await ackAlert(id);
    } catch {
      refresh();
    }
  }

  // Chưa đăng nhập, hoặc đăng nhập nhưng chưa lưu thửa nào → nhường màn Start.
  if (!user || (loaded && plots.length === 0)) return null;
  if (!loaded) return null;

  const plotName = (id: number | null) =>
    plots.find((p) => p.id === id)?.name ?? t("một thửa", "a plot");
  const dateFmt = lang === "en" ? "en-US" : "vi-VN";

  return (
    <div className="myland">
      <div className="ml-head">
        <div>
          <b><ShieldCheck size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(`TerraTwin đang canh ${plots.length} thửa của bạn`, `TerraTwin is watching ${plots.length} of your plots`)}</b>
          <p className="ml-brief">
            <Sun size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" />{" "}
            {/* P1-7: chỉ viết hoa CHỮ ĐẦU của ngày — trước đây .ml-brief dùng text-transform:capitalize nên "50 cảnh báo mới
                cần xem" thành "50 Cảnh Báo Mới Cần Xem" (sai kiểu viết tiếng Việt). */}
            {((d) => d.charAt(0).toUpperCase() + d.slice(1))(new Date().toLocaleDateString(dateFmt, { weekday: "long", day: "numeric", month: "numeric" }))}
            {" · "}
            {alerts.length ? (
              <b style={{ color: "var(--warn)" }}>{t(`${alerts.length} cảnh báo mới cần xem`, `${alerts.length} new alert(s) to review`)}</b>
            ) : (
              <b style={{ color: "var(--ok)" }}>{t("tất cả thửa đang an toàn", "all plots are safe")}</b>
            )}
          </p>
          <p className="ml-brief-sub">{t("Tự quét nền và báo trước khi có rủi ro — bạn không cần nhớ mở.",
                                          "Scans in the background and warns before risk hits — no need to remember to open it.")}</p>
          {/* M5 — đóng góp CÓ ÍCH, không chỉ "cảm ơn" thoáng qua lúc trả lời một
              chạm (xem onetap._contribution). Chỉ hiện khi có gì để khoe — tài
              khoản mới toanh chưa góp gì thì một dòng "0 · 0" chỉ gây rối. */}
          {contribution && (contribution.observations_contributed > 0 || contribution.alerts_verified > 0) && (
            <p className="ml-brief-sub">
              <Sprout size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Bạn đã góp", "You've contributed")} <b>{contribution.observations_contributed}</b> {t("quan sát", "observations")}
              {contribution.alerts_verified > 0 && (
                <> · {t("cảnh báo của bạn đã được chấm lại bằng số đo", "your alerts have been re-checked against measurements")} <b>{contribution.alerts_verified}</b> {t("lần", "times")}
                  {contribution.alerts_hit > 0 && t(` (đúng ${contribution.alerts_hit} lần)`, ` (${contribution.alerts_hit} correct)`)}</>
              )}
            </p>
          )}
        </div>
        <button onClick={scanNow} disabled={scanning}>
          {!scanning ? t("Quét lại ngay", "Scan again now")
            : scanProg && scanProg.total > 0
              ? t(`Đang quét ${Math.min(scanProg.done + 1, scanProg.total)}/${scanProg.total}…`,
                  `Scanning ${Math.min(scanProg.done + 1, scanProg.total)}/${scanProg.total}…`)
              : t("Đang xếp hàng…", "Queued…")}
        </button>
      </div>

      {/* Điểm chặn 3: chưa có kênh ngoài app nào → nói thẳng và cho bật trong một chạm. */}
      {nCh === 0 && push !== "on" && (
        <div className="ml-reach" role="note">
          <p><b>{t("Cảnh báo chưa có đường tới bạn khi không mở TerraTwin.", "Alerts can't reach you when TerraTwin is closed.")}</b>{" "}
            {t("Bật ít nhất một đường dưới đây — mất vài giây.", "Turn on at least one route below — takes seconds.")}</p>
          <div className="ml-reach-btns">
            {emailReady && user.email_verified !== false && (
              <button type="button" className="bat-btn" disabled={chBusy} onClick={emailMe}>
                {chBusy ? t("Đang bật…", "Turning on…") : t(`Gửi về email ${user.email}`, `Email me at ${user.email}`)}</button>
            )}
            {push === "off" && <button type="button" className="bat-btn ghost" onClick={turnOnPush}>{t("Thông báo trên trình duyệt này", "Notify in this browser")}</button>}
            <a className="bat-btn ghost" href="/tai-khoan">{t("Kênh khác (ntfy, webhook…)", "Other routes (ntfy, webhook…)")}</a>
          </div>
        </div>
      )}
      {chMsg && <p className="ml-brief-sub" role="status">{chMsg}</p>}
      {/* M1 — bật Web Push. Kênh cảnh báo sống-được-ngay (không cần Zalo/Telegram).
          Chỉ hiện nút khi bật được mà CHƯA bật. */}
      {push === "off" && (
        <button onClick={turnOnPush} style={{
          margin: "0 0 10px", padding: "9px 14px", borderRadius: 8, cursor: "pointer",
          border: "1px solid var(--terra, #1f5137)", background: "var(--pine-soft, #dfede5)",
          color: "var(--pine, #1f5137)", fontWeight: 600, width: "100%" }}>
          <Bell size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Bật thông báo đẩy — nhận cảnh báo kể cả khi không mở app",
                "Enable push notifications — get alerts even when the app isn't open")}
        </button>
      )}
      {push === "..." && <p className="ml-brief-sub">{t("Đang bật thông báo…", "Enabling notifications…")}</p>}
      {push === "on" && <p className="ml-brief-sub" style={{ color: "var(--ok, #2E9E67)" }}><Bell size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Thông báo đẩy đang bật.", "Push notifications are on.")}</p>}
      {push === "denied" && <p className="ml-brief-sub">{t("Thông báo bị chặn trong trình duyệt — mở lại trong cài đặt trang để nhận cảnh báo.",
                                                             "Notifications are blocked in the browser — re-enable them in site settings to get alerts.")}</p>}

      {/* N1 — email chưa xác thực thì cảnh báo vẫn TẠO nhưng KHÔNG gửi ra kênh
          ngoài (email/Zalo/Telegram/webhook) — nói rõ ở đúng màn nói về cảnh
          báo, không phải chôn trong trang tài khoản không ai mở. */}
      {user.email_verified === false && (
        <p className="ml-brief-sub" style={{ color: "var(--warn, #B07A2E)" }}>
          <TriangleAlert size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(`Email ${user.email} chưa xác thực — cảnh báo vẫn hiện ở đây nhưng KHÔNG gửi ra kênh ngoài (email/Zalo/Telegram) cho tới khi xác thực.`,
                `Email ${user.email} is not verified — alerts still show up here but will NOT be sent to outside channels (email/Zalo/Telegram) until verified.`)}{" "}
          <button onClick={resend} style={{ border: "none", background: "none",
            color: "var(--terra, #1f5137)", textDecoration: "underline", cursor: "pointer",
            font: "inherit", padding: 0 }}>
            {t("Gửi lại liên kết xác thực", "Resend verification link")}
          </button>
          {verifyMsg && <span> — {verifyMsg}</span>}
        </p>
      )}

      {user && <BriefToday uid={user.id} version={plots.map((p) => p.id).join(",")} />}
      {/* M4 — bản tin sáng (opt-in). Hiện khi có đường gửi: thông báo đẩy HOẶC kênh email (v1.51.0 gửi cả email). */}
      {(push === "on" || (nEmail > 0 && user?.email_verified !== false)) && brief !== null && (
        <label style={{ display: "flex", alignItems: "center", gap: 8, margin: "0 0 10px",
          fontSize: 13, color: "var(--ink-2, #333d36)", cursor: "pointer" }}>
          <input type="checkbox" checked={brief} onChange={flipBrief} />
          <Sun size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Gửi bản tin sáng mỗi ngày (kể cả khi an toàn) — tạo thói quen theo dõi",
                "Send a morning brief every day (even when safe) — builds a monitoring habit")}
        </label>
      )}

      {/* H6 — CÂU HỎI CHỜ LÊN TRÊN CÙNG (trên cả cảnh báo). Đây là thứ đóng vòng
          lặp tin cậy; nằm dưới màn cuộn thì tỉ lệ trả lời ≈ 0. Đặt trên vì một
          câu trả lời của người vừa chấm điểm cảnh báo vừa hiệu chỉnh cả vùng. */}
      {questions.length > 0 && (
        <div className="ml-alerts" style={{ borderColor: "var(--terra, #1f5137)" }}>
          <span className="ml-cap"><Inbox size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(`${questions.length} câu cần bạn xác nhận — giúp TerraTwin chính xác hơn cho cả vùng`,
                                          `${questions.length} question(s) need your confirmation — helps TerraTwin be more accurate for the whole area`)}</span>
          {questions.map((q) => {
            const done = answered[q.alert_id];
            return (
              <div key={q.alert_id} className="ml-alert" style={{ borderLeftColor: "var(--terra, #1f5137)" }}>
                {done ? (
                  <p style={{ margin: 0, color: "var(--ok, #2E9E67)", fontWeight: 600 }}>
                    ✓ {t("Cảm ơn bạn đã trả lời!", "Thanks for answering!")}
                  </p>
                ) : (
                  <>
                    <p style={{ margin: "0 0 8px", fontWeight: 600 }}>{q.question}</p>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {([["yes", "Có", "Yes"], ["no", "Không", "No"], ["unsure", "Không rõ", "Not sure"]] as const).map(([v, labelVi, labelEn]) => (
                        <button key={v} onClick={() => answer(q, v as "yes" | "no" | "unsure")}
                          style={{ padding: "6px 16px", borderRadius: 6, cursor: "pointer",
                            border: "1px solid var(--line, #d7ddd8)", background: "transparent",
                            color: "var(--ink, #0f1411)", fontWeight: 600 }}>
                          {t(labelVi, labelEn)}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </div>
            );
          })}
        </div>
      )}

      {alerts.length > 0 && (
        <div className="ml-alerts">
          <span className="ml-cap"><TriangleAlert size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(`${alerts.length} việc sắp tới cần chú ý`, `${alerts.length} upcoming item(s) needing attention`)}</span>
          {alerts.map((a) => (
            <div
              key={a.id}
              className="ml-alert"
              style={{ borderLeftColor: RISK_COLOR[levelOf(a)] ?? "#5a6b73" }}
            >
              <div className="ml-alert-top">
                <span className="ml-alert-plot">{plotName(a.plot_id)}</span>
                <button className="ml-ack" onClick={() => ack(a.id)}>{t("đã xem", "seen")}</button>
              </div>
              <p className="ml-alert-head">{headOf(a)}</p>
              {a.recommendation && <p className="ml-alert-do">→ {a.recommendation}</p>}
            </div>
          ))}
          <p className="ml-disclaimer">
            <TriangleAlert size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Cảnh báo tham khảo, có sai số — không thay thế bản tin chính thức của Trung tâm Dự báo KTTV quốc gia (nchmf.gov.vn) và chỉ đạo của cơ quan phòng chống thiên tai địa phương.",
                  "Reference alerts with error margins — not a substitute for official bulletins from Vietnam's national forecasting centre (nchmf.gov.vn) or local disaster-prevention authorities.")}{" "}
            <a href="/about">{t("Xem tỉ lệ đúng/sai", "See the accuracy rate")}</a>.
          </p>
        </div>
      )}

      {alerts.length === 0 && (
        <p className="ml-calm"><CircleCheck size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Chưa có rủi ro mới ở các thửa đã lưu. Yên tâm — có gì TerraTwin sẽ báo.",
                                       "No new risk on your saved plots. Rest easy — TerraTwin will alert you if anything comes up.")}</p>
      )}

      {Object.keys(journals).length > 0 && (() => {
        const changed = plots.filter((p) => journals[p.id]?.changed);
        return (
          <div className="pj-digest">
            <span className="ml-cap">{t("Từ lần mở trước", "Since your last visit")}</span>
            {changed.length === 0 ? (
              <p className="ml-calm"><CircleCheck size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t(
                `Không có thay đổi đáng kể ở ${Object.keys(journals).length} thửa.`, `No significant change on ${Object.keys(journals).length} plot(s).`)}</p>
            ) : changed.map((p) => (
              <button key={p.id} type="button" className="pj-digest-item" onClick={() => setOpenId(p.id)}>
                <b>{p.name}</b><span>{journals[p.id].summary}</span>
              </button>
            ))}
          </div>
        );
      })()}

      {/* v1.43.0 (26/12/2026) — chủ dự án: mục "Thửa của bạn" bọc và phân bố xấu. Mỗi thửa một thẻ: vòng điểm TerraScore, tên,
          dòng cảnh báo 7 ngày (màu theo mức), chip thông tin (hạng · lịch sử nước · diện tích · toạ độ), chân thẻ có công tắc
          "So sánh", nút nhật ký, nút mở. Chọn thửa thì thanh so sánh nổi trượt lên ở đáy màn hình. Dữ liệu, chữ giữ nguyên. */}
      <div className="pc-head">
        <span className="ml-cap">{t("Thửa của bạn", "Your plots")} <i className="pc-count">{plots.length}</i></span>
        {plots.length >= 2 && <span className="pc-hint">{t("Bật “So sánh” ở 2–4 thửa để đặt cạnh nhau", "Toggle “Compare” on 2–4 plots to put them side by side")}</span>}
      </div>
      <div className="ml-plots pc-grid">
        {plots.map((p, i) => {
          const worst = worstForecast(alerts, p.id);
          const lv = worst ? levelOf(worst) : null;
          const ob = observedFor(alerts, p.id);
          const fl = floods?.get(floodKey(p.lat, p.lon));
          const sel = cmp.includes(p.id);
          const gradeColor = worst ? (lv === "danger" ? "var(--bad)" : "var(--warn)") : (GRADE_COLOR[p.grade ?? ""] ?? "var(--dim)");
          const pct = p.score != null ? Math.max(0, Math.min(100, p.score)) : 0;
          return (
            <div key={p.id} className={`pc${sel ? " sel" : ""}${lv ? ` lv-${lv}` : ""}`} style={{ animationDelay: `${Math.min(i, 10) * 0.04}s` }}>
              <button className="ml-plot pc-main" onClick={() => onOpen(p.lat, p.lon, p.name)}>
                {/* Kiểm A–Z lần 2: thửa đang có cảnh báo (vd lũ từ thượng nguồn NGUY HIỂM) thì ô hạng không được xanh "A". */}
                <span className="ml-grade pc-ring" style={{ ["--c" as string]: gradeColor, ["--p" as string]: `${worst ? 100 : pct}%` }}
                      title={worst ? headOf(worst) : t("Hạng TerraScore: hiểm hoạ 7 ngày tới, không phải lịch sử ngập", "TerraScore grade: next-7-day hazards, not flood history")}>
                  <b>{worst ? "!" : (p.grade ?? "—")}</b>
                </span>
                <span className="ml-plot-info">
                  <span className="ml-plot-name">{p.name}</span>
                  {worst && (
                    <span className={`pc-alert ${lv}`}>
                      {lv === "danger" ? t("7 ngày tới: có mối NGUY HIỂM — ", "Next 7 days: DANGER — ") : t("7 ngày tới: cần để ý — ", "Next 7 days: watch closely — ")}
                      {headOf(worst).replace(/^[^:]*:\s*/, "")}
                    </span>
                  )}
                  {/* Kiểm A–Z lần 3: sâu bệnh từ ảnh / mỏ gần thửa là QUAN SÁT, không phải "7 ngày tới". */}
                  {ob.length > 0 && <span className="ml-plot-meta">{t("Quan sát: ", "Observed: ")}{ob.join(" · ")}</span>}
                </span>
                <span className="ml-open pc-go" aria-hidden="true"><ArrowRight size={16} /></span>
              </button>
              <div className="pc-facts">
                {/* P1-6 (kiểm A–Z 21/11/2026): hạng là số CHẤM LÚC NÀO; chưa có điểm thì nói "chưa chấm". */}
                <span className="pc-chip" title={t("5 hiểm hoạ thời tiết · 7 ngày tới", "5 weather hazards · next 7 days")}>
                  {p.grade && p.grade !== "—"
                    ? t(`Hạng ${p.grade}${p.score != null ? ` · ${p.score}/100` : ""} · ${scoredWhen(p.scored_at, "vi")}`,
                        `Grade ${p.grade}${p.score != null ? ` · ${p.score}/100` : ""} · ${scoredWhen(p.scored_at, "en")}`)
                    : t("Chưa chấm — lượt rà soát kế tiếp sẽ chấm", "Not scored yet — next background check")}
                </span>
                {floods && (
                  <span className={`pc-chip fc-line${(fl?.n_events ?? 0) > 0 ? " has" : ""}`}>
                    <Waves size={14} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {floodLine(fl, t)}
                  </span>
                )}
                <span className="pc-chip mono">{p.lat.toFixed(3)}, {p.lon.toFixed(3)}{p.area_ha ? ` · ${p.area_ha} ha` : ""}</span>
              </div>
              <div className="pc-foot">
                {plots.length >= 2 && (
                  <label className={`pj-cmpchk pc-toggle${sel ? " on" : ""}`} title={t("Chọn để so sánh", "Select to compare")}>
                    <input type="checkbox" checked={sel} disabled={!sel && cmp.length >= 4}
                           aria-label={t(`So sánh ${p.name}`, `Compare ${p.name}`)}
                           onChange={(e) => setCmp((xs) => e.target.checked ? [...xs, p.id] : xs.filter((x) => x !== p.id))} />
                    <span className="pc-switch" aria-hidden="true" /> {t("So sánh", "Compare")}
                  </label>
                )}
                {/* Đ9 — dòng thời gian thửa ngay tại "Thửa của tôi" (gộp H4). */}
                <button type="button" className={`pc-btn${openId === p.id ? " on" : ""}`} onClick={() => setOpenId(openId === p.id ? null : p.id)}
                        aria-expanded={openId === p.id}
                        title={t("Lịch sử: đã báo gì, đúng/hụt", "History: what was reported, right/wrong")}>
                  <ScrollText size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {openId === p.id ? t("Ẩn nhật ký", "Hide journal") : t("Nhật ký", "Journal")}
                </button>
                <button type="button" className="pc-btn primary" onClick={() => onOpen(p.lat, p.lon, p.name)}>{t("Mở thửa", "Open")} <ArrowRight size={14} aria-hidden="true" /></button>
              </div>
              {openId === p.id && <div className="pc-journal"><PlotJournal plotId={p.id} /><PlotHistory plotId={p.id} /></div>}
            </div>
          );
        })}
      </div>
      {/* Thanh so sánh nổi: hiện khi đã chọn ≥ 1 thửa */}
      {plots.length >= 2 && cmp.length > 0 && (
        <div className="pj-cmpbar pc-dock" role="status">
          <span className="pc-dots" aria-hidden="true">{[0, 1, 2, 3].map((k) => <i key={k} className={k < cmp.length ? "on" : ""} />)}</span>
          <span>{cmp.length < 2 ? t(`Đã chọn ${cmp.length}/4 — chọn thêm ít nhất 1 thửa`, `${cmp.length}/4 selected — pick at least 1 more`)
            : t(`Đã chọn ${cmp.length}/4 thửa`, `${cmp.length}/4 plots selected`)}</span>
          <button type="button" className="pc-clear" onClick={() => setCmp([])}>{t("Bỏ chọn", "Clear")}</button>
          {cmp.length >= 2 && (
            <Link className="pj-cmpgo" href={`/so-sanh?p=${encodeURIComponent(plots.filter((p) => cmp.includes(p.id))
              .map((p) => `${p.lat.toFixed(5)},${p.lon.toFixed(5)},${p.name.replace(/[|,]/g, " ")}`).join("|"))}`}>
              {t("So sánh ngay", "Compare now")} <ArrowRight size={15} aria-hidden="true" /></Link>
          )}
        </div>
      )}

      <div className="ml-or"><span>{t("hoặc xem một thửa mới", "or view a new plot")}</span></div>
    </div>
  );
}
