"use client";

/**
 * THỰC ĐỊA THÔNG MINH — /thuc-dia (10/12/2026). Lập kế hoạch đi hỏi tận ruộng để có SỰ THẬT MẶT ĐẤT cho radar:
 *  1. chọn thửa cần hỏi — "ước lượng" (lấy mẫu phân tầng Neyman, số đo không thiên lệch) hoặc "săn lỗi" (Thompson Sampling
 *     trên hậu nghiệm Beta — dồn vào nhóm dễ sai), có cả ca đối chứng (thửa radar không thấy gì);
 *  2. lộ trình: chia đội (Kruskal), điểm tập kết (Weiszfeld + PSO), nhiều bộ giải TSP chạy thật, bảng so sánh + cận dưới;
 *  3. phiếu tại ruộng: mỗi điểm dừng một máy trạng thái (chưa tới → đã tới → đã hỏi / không tới được). Câu trả lời vào HÀNG
 *     ĐỢI NGOẠI TUYẾN (lib/fieldOutbox.ts: Lamport + đồng hồ vector), có sóng thì đồng bộ POST /api/field/sync — máy chủ ghi
 *     sang xác nhận đợt nước / quan sát thực địa, báo xung đột khi hai máy trả lời khác nhau (13/12/2026).
 * Backend: services/field_campaign.py, services/route_opt.py — POST /api/field/plan (chỉ đọc lịch sử nước đã có).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Download, Footprints, MapPinned, Route } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import GuestPreview, { AuthWait } from "@/components/GuestPreview";
import { fieldSync, getToken, planField, type FieldPlan, type FieldSplitFull } from "@/lib/api";
import { accountOf, applyServer, conflicts, controlKey, emptyOutbox, eventKey, loadBox, record, saveBox, type Outbox } from "@/lib/fieldOutbox";
import { downloadCsv } from "@/lib/csv";
import { useLang } from "@/lib/i18n";
import { TEAM_COLORS, type FieldRoute } from "@/lib/fieldTeams";

const FieldMap = dynamic(() => import("@/components/FieldMap"), { ssr: false });

type StopState = "planned" | "visited" | "answered" | "skipped";
// cùng bảng chuyển với backend field_campaign.TRANSITIONS — không nhảy lùi, chưa tới thì chưa hỏi
const MOVES: Record<StopState, StopState[]> = { planned: ["visited", "skipped"], visited: ["answered", "skipped"], answered: ["answered"], skipped: ["planned"] };
const SOLVER: Record<string, [string, string]> = {
  branch_and_bound: ["Nhánh và cận (chính xác)", "Branch & bound (exact)"], mst_2approx: ["Cây khung Prim ×2", "Prim MST 2-approx"],
  nn_2opt: ["Láng giềng gần + 2-opt", "Nearest neighbour + 2-opt"], annealing: ["Luyện kim mô phỏng", "Simulated annealing"],
  genetic: ["Di truyền", "Genetic algorithm"], ant_colony: ["Đàn kiến", "Ant colony"], trivial: ["≤ 3 điểm", "≤ 3 points"],
};
const COVER_VI: Record<string, string> = { "≥50%": "phủ ≥ 50 %", "25–50%": "phủ 25–50 %", "10–25%": "phủ 10–25 %" };

export default function FieldPage() {
  const { t, lang } = useLang();
  // số kiểu Việt (kiểm production 16/12: tiêu đề đội in "636.547 km" — dấu chấm đọc như hàng nghìn)
  const nf = (v: number) => v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { maximumFractionDigits: 2 });
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [mode, setMode] = useState<"estimate" | "hunt">("estimate");
  const [stops, setStops] = useState("12");
  const [teams, setTeams] = useState("1");
  const [years, setYears] = useState("3");
  const [seed, setSeed] = useState("0");
  const [base, setBase] = useState("");
  const [split, setSplit] = useState<"balanced" | "nearest">("balanced");
  const [maxKm, setMaxKm] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [plan, setPlan] = useState<FieldPlan | null>(null);
  const [state, setState] = useState<Record<number, StopState>>({});
  const [said, setSaid] = useState<Record<string, string>>({});
  const [floodDate, setFloodDate] = useState<Record<number, string>>({});
  // Hàng đợi ngoại tuyến — TÁCH THEO TÀI KHOẢN (sub của token) và đọc/ghi thẳng localStorage mỗi lần, nên hai tab cùng máy thấy
  // chung một hàng đợi; mã máy = máy + tab (sessionStorage) để hai tab là hai "máy" trong đồng hồ vector (rà mã PR #89).
  const [acct, setAcct] = useState<string | null>(null);
  const [outbox, setOutbox] = useState<Outbox>(emptyOutbox);
  const [device, setDevice] = useState("");
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);
  const key = plan ? `tt-field:${plan.mode}:${plan.seed}:${plan.stops.map((s) => s.plot_id).join(",")}` : "";

  useEffect(() => {
    const sync = () => {
      const tok = getToken();
      setAuthed(!!tok);
      setAcct(accountOf(tok));
      if (!tok) setPlan(null);
    };
    sync();
    window.addEventListener("tt-auth", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("tt-auth", sync); window.removeEventListener("storage", sync); };
  }, []);
  useEffect(() => {
    let base = "may-local", tab = Math.random().toString(36).slice(2, 8);
    try {
      base = localStorage.getItem("tt-field-device") || `may-${crypto.randomUUID().slice(0, 13)}`;
      localStorage.setItem("tt-field-device", base);
      tab = sessionStorage.getItem("tt-field-tab") || tab;
      sessionStorage.setItem("tt-field-tab", tab);
    } catch { /* trình duyệt chặn bộ nhớ: mã máy chỉ sống trong phiên */ }
    setDevice(`${base}-${tab}`);
  }, []);
  // nạp hàng đợi của đúng tài khoản; tab khác ghi vào hàng đợi → cập nhật theo
  useEffect(() => {
    if (!acct) { setOutbox(emptyOutbox()); return; }
    setOutbox(loadBox(acct));
    const onStore = (e: StorageEvent) => { if (e.key === `tt-field-outbox:${acct}`) setOutbox(loadBox(acct)); };
    window.addEventListener("storage", onStore);
    return () => window.removeEventListener("storage", onStore);
  }, [acct]);
  const syncNow = useCallback(async () => {
    const who = accountOf(getToken());
    if (!device || !who) return;
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setSyncMsg(t("Đang ngoại tuyến — câu trả lời nằm trong hàng đợi, có sóng sẽ tự gửi.", "Offline — answers are queued and will be sent when back online."));
      return;
    }
    const sent = loadBox(who).queue;
    setSyncing(true);
    try {
      const r = await fieldSync(device, sent);
      if (accountOf(getToken()) !== who) return;              // đổi tài khoản giữa chừng: bỏ kết quả, không trộn hai người
      const next = applyServer(loadBox(who), sent, r);        // đọc lại bộ nhớ: giữ mục ghi thêm trong lúc lô đang gửi
      saveBox(who, next);
      setOutbox(next);
      const errs = r.results.filter((x) => x.error);
      setSyncMsg(errs.length ? t(`Đã đồng bộ; ${errs.length} câu không ghi được: ${errs[0].error}`, `Synced; ${errs.length} answer(s) could not be recorded: ${errs[0].error}`)
                             : t(`Đã đồng bộ ${sent.length} câu trả lời.`, `Synced ${sent.length} answer(s).`));
    } catch (e) {
      setSyncMsg(t(`Chưa gửi được (${(e as Error).message}) — câu trả lời vẫn trong hàng đợi.`, `Not sent yet (${(e as Error).message}) — answers stay queued.`));
    } finally { setSyncing(false); }
  }, [device, t]);
  useEffect(() => {
    if (!device || !acct) return;
    syncNow();                                       // kéo trạng thái + gửi phần còn đợi khi mở trang / đổi tài khoản
    window.addEventListener("online", syncNow);
    return () => window.removeEventListener("online", syncNow);
  }, [device, acct, syncNow]);
  // phiếu thực địa lưu trên máy theo kế hoạch (tiện ích; trình duyệt chặn lưu thì vẫn chạy bình thường)
  useEffect(() => {
    if (!key) return;
    try { const v = JSON.parse(localStorage.getItem(key) || "null"); setState(v?.state ?? {}); setSaid(v?.said ?? {}); } catch { setState({}); setSaid({}); }
  }, [key]);
  useEffect(() => {
    if (!key) return;
    try { localStorage.setItem(key, JSON.stringify({ state, said })); } catch { /* bỏ qua */ }
  }, [key, state, said]);

  async function run() {
    const n = Number(stops), k = Number(teams), y = Number(years), s = Number(seed);
    if (!Number.isInteger(n) || n < 1 || n > 50) return setErr(t("Số thửa từ 1 đến 50.", "Plots: 1 to 50."));
    if (!Number.isInteger(k) || k < 1 || k > 5) return setErr(t("Số đội từ 1 đến 5.", "Teams: 1 to 5."));
    let b: [number, number] | null = null;
    if (base.trim()) {
      const m = base.trim().match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
      if (!m) return setErr(t("Điểm xuất phát dạng: 10.30, 105.23", "Start point as: 10.30, 105.23"));
      b = [Number(m[1]), Number(m[2])];
    }
    const r = maxKm.trim() ? Number(maxKm.replace(",", ".")) : null;
    if (r != null && (!Number.isFinite(r) || r <= 0 || r > 200)) return setErr(t("Bán kính từ 0 đến 200 km.", "Radius: 0 to 200 km."));
    setBusy(true); setErr(null); setPlan(null);
    try {
      setPlan(await planField({ mode, stops: n, teams: k, years: Number.isInteger(y) ? y : 3, seed: Number.isInteger(s) && s >= 0 ? s : 0, base: b,
                                split, maxKm: r }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  const byId = useMemo(() => new Map((plan?.stops ?? []).map((s) => [s.plot_id, s])), [plan]);
  const routes: FieldRoute[] = useMemo(() => (plan?.teams ?? []).map((tm) => ({
    team: tm.team, depot: tm.depot,
    stops: tm.order.map((id) => { const s = byId.get(id)!; return { id, name: s.name, lat: s.lat, lon: s.lon, done: state[id] === "answered" }; }),
  })), [plan, byId, state]);
  // Đồng bộ kéo về câu trả lời từ máy / tab khác → phiếu đang mở hiện đúng câu trả lời và đánh dấu "đã hỏi" (rà mã PR #89)
  useEffect(() => {
    if (!plan) return;
    const said2: Record<string, string> = {}, done2: number[] = [];
    for (const s of plan.stops) {
      for (const q of s.questions) {
        const e = outbox.known[q.kind === "event" ? eventKey(s.lat, s.lon, q.event_start!) : controlKey(s.lat, s.lon)];
        if (!e) continue;
        said2[`${s.plot_id}:${q.event_start ?? "control"}`] = typeof e.value === "string" ? e.value : (e.value as { flooded?: boolean })?.flooded ? "flooded" : "dry";
        done2.push(s.plot_id);
      }
    }
    if (!done2.length) return;
    setSaid((m) => ({ ...m, ...said2 }));
    setState((m) => ({ ...m, ...Object.fromEntries(done2.map((id) => [id, "answered" as StopState])) }));
  }, [outbox.known, plan]);
  const move = useCallback((id: number, to: StopState) => setState((m) => {
    const cur = m[id] ?? "planned";
    return MOVES[cur].includes(to) ? { ...m, [id]: to } : m;
  }), []);

  // Trả lời = ghi vào hàng đợi ngoại tuyến (luôn được, kể cả mất sóng) rồi thử đồng bộ ngay.
  function enqueue(k: string, v: unknown) {
    if (!acct || !device) return;
    const next = record(loadBox(acct), device, k, v);
    saveBox(acct, next);
    setOutbox(next);
  }
  function answerEvent(stop: FieldPlan["stops"][number], ev: string, a: "yes" | "no" | "unsure") {
    enqueue(eventKey(stop.lat, stop.lon, ev), a);
    setSaid((m) => ({ ...m, [`${stop.plot_id}:${ev}`]: a }));
    move(stop.plot_id, "answered");
    void syncNow();
  }
  function answerControl(stop: FieldPlan["stops"][number], flooded: boolean) {
    const d = floodDate[stop.plot_id];
    if (flooded && !d) return setErr(t("Chọn ngày (gần đúng) đợt ngập mà radar không thấy.", "Pick the (approximate) date of the flood radar missed."));
    // "Không ngập" cũng lên máy chủ (phiếu đồng bộ) nhưng KHÔNG ghi vào bảng quan sát: bảng đó hiểu "none" là báo động giả
    enqueue(controlKey(stop.lat, stop.lon), flooded ? { flooded: true, date: d } : { flooded: false });
    setSaid((m) => ({ ...m, [`${stop.plot_id}:control`]: flooded ? "flooded" : "dry" }));
    move(stop.plot_id, "answered");
    void syncNow();
  }

  function exportGpx() {
    if (!plan) return;
    const esc = (s: string) => s.replace(/[<>&"']/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&apos;" }[c]!));
    const wpts = routes.flatMap((r) => [`<wpt lat="${r.depot.lat}" lon="${r.depot.lon}"><name>Doi ${r.team} - tap ket</name></wpt>`,
      ...r.stops.map((s, i) => `<wpt lat="${s.lat}" lon="${s.lon}"><name>${r.team}.${i + 1} ${esc(s.name)}</name></wpt>`)]);
    const rtes = routes.map((r) => `<rte><name>Doi ${r.team}</name>${[r.depot, ...r.stops, r.depot].map((p) => `<rtept lat="${p.lat}" lon="${p.lon}"/>`).join("")}</rte>`);
    const gpx = `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="TerraTwin" xmlns="http://www.topografix.com/GPX/1/1">\n${[...wpts, ...rtes].join("\n")}\n</gpx>`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([gpx], { type: "application/gpx+xml" }));
    a.download = "terratwin-lo-trinh-thuc-dia.gpx";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  function exportCsv() {
    if (!plan) return;
    downloadCsv("terratwin-phieu-thuc-dia.csv", ["doi", "thu_tu", "thua", "lat", "lon", "loai_cau_hoi", "tang", "dot_tu", "dot_den", "muc_phu", "trang_thai", "tra_loi"],
      routes.flatMap((r) => r.stops.flatMap((s, i) => byId.get(s.id)!.questions.map((q) => [r.team, i + 1, s.name, s.lat, s.lon, q.kind, q.stratum,
        q.event_start ?? q.since ?? "", q.event_end ?? "", q.cover ?? "", state[s.id] ?? "planned", said[`${s.id}:${q.event_start ?? "control"}`] ?? ""]))));
  }

  const done = Object.values(state).filter((s) => s === "answered").length;
  const clashes = conflicts(outbox);
  const showVal = (v: unknown) => (typeof v === "string" ? ({ yes: t("có ngập", "flooded"), no: t("không", "no"), unsure: t("không chắc", "unsure") } as Record<string, string>)[v] ?? v
    : (v as { flooded?: boolean })?.flooded ? t("có ngập (radar không thấy)", "flooded (radar missed)") : t("không ngập", "no flood"));
  return (
    <AppShell>
      <main className="pd-page fd-page">
        <header className="pd-head">
          <p className="eu-eyebrow">{t("Sự thật mặt đất cho radar", "Ground truth for radar")}</p>
          <h1><Footprints size={26} aria-hidden="true" className="ui-ic" /> {t("Thực địa thông minh", "Smart field campaign")}</h1>
          <p className="ws-hint">{t("Chọn thửa nên đến hỏi, xếp lộ trình ngắn nhất cho từng đội, rồi ghi câu trả lời ngay tại ruộng — mỗi câu trả lời là một điểm sự thật mặt đất để chấm radar.",
                                    "Pick which plots to visit, get the shortest route per team, then record answers in the field — each answer is a ground-truth point for scoring radar.")}</p>
        </header>
        <PageImage name="thuc-dia-sa-pa" />
        {authed === null ? <AuthWait /> : authed === false ? (
          <GuestPreview
            why={{ vi: "Cần tài khoản (miễn phí) vì kế hoạch đi thực địa gắn với các thửa bạn đã lưu — chỉ bạn xem được.",
                   en: "A free account is needed because the field plan is tied to the plots you saved — visible only to you." }}
            steps={[
              { vi: "Lưu các thửa cần kiểm chứng trên bản đồ (mỗi thửa nên đã mở lịch sử nước radar một lần).",
                en: "Save the plots to verify on the map (open each plot's radar water history once)." },
              { vi: "Chọn cách lấy mẫu — ước lượng độ chính xác (phân tầng Neyman) hoặc săn lỗi radar (Thompson Sampling) — rồi chia đội.",
                en: "Pick the sampling method — accuracy estimate (Neyman stratification) or radar-error hunting (Thompson Sampling) — then split into teams." },
              { vi: "TerraTwin xếp lộ trình ngắn nhất từng đội; tại ruộng ghi câu trả lời ngay cả khi mất sóng — đồng bộ khi có mạng.",
                en: "TerraTwin routes each team; record answers in the field even offline — they sync when back online." },
            ]}
            gets={[
              { vi: "Mỗi câu trả lời là một điểm sự thật mặt đất để chấm radar — con số độ chính xác không thiên lệch", en: "Every answer is a ground-truth point for scoring radar — an unbiased accuracy figure" },
              { vi: "Phiếu kiểm có máy trạng thái, hàng đợi ngoại tuyến Lamport + đồng hồ vector, báo xung đột khi hai máy trả lời khác nhau", en: "Stateful checklists, an offline Lamport/vector-clock queue, conflict flags when two devices disagree" },
            ]}
          />
        ) : (
          <section className="bat-card">
            <fieldset className="fd-form" disabled={busy}>
              <legend className="sr-only">{t("Cách chọn thửa", "How plots are chosen")}</legend>
              <label className={`fd-mode${mode === "estimate" ? " on" : ""}`}><input type="radio" name="mode" checked={mode === "estimate"} onChange={() => setMode("estimate")} />
                <b>{t("Ước lượng độ chính xác", "Estimate accuracy")}</b><span>{t("Lấy mẫu phân tầng (phân bổ Neyman) — con số độ chính xác không thiên lệch, đưa được vào báo cáo.", "Stratified sampling (Neyman allocation) — an unbiased accuracy figure fit for reports.")}</span></label>
              <label className={`fd-mode${mode === "hunt" ? " on" : ""}`}><input type="radio" name="mode" checked={mode === "hunt"} onChange={() => setMode("hunt")} />
                <b>{t("Săn lỗi radar", "Hunt radar errors")}</b><span>{t("Thompson Sampling trên hậu nghiệm Bayes — dồn vào nhóm radar hay sai để sửa mô hình. Không dùng để báo độ chính xác.", "Thompson Sampling on Bayesian posteriors — targets groups where radar errs, to fix the model. Not for reporting accuracy.")}</span></label>
              <div className="fd-row">
                <label>{t("Số thửa", "Plots")}<input inputMode="numeric" value={stops} onChange={(e) => setStops(e.target.value)} /></label>
                <label>{t("Số đội", "Teams")}<input inputMode="numeric" value={teams} onChange={(e) => setTeams(e.target.value)} /></label>
                <label>{t("Hỏi đợt trong (năm)", "Events within (years)")}<input inputMode="numeric" value={years} onChange={(e) => setYears(e.target.value)} /></label>
                <label>{t("Điểm xuất phát (tuỳ chọn)", "Start point (optional)")}<input placeholder="10.30, 105.23" value={base} onChange={(e) => setBase(e.target.value)} /></label>
                <label>{t("Hạt giống ngẫu nhiên", "Random seed")}<input inputMode="numeric" value={seed} onChange={(e) => setSeed(e.target.value)} /></label>
                <label>{t("Chia đội", "Split teams")}
                  <select value={split} onChange={(e) => setSplit(e.target.value as "balanced" | "nearest")}>
                    <option value="balanced">{t("Đều tải — mỗi đội số thửa ngang nhau", "Balanced — equal plots per team")}</option>
                    <option value="nearest">{t("Theo cụm gần nhau — có thể lệch tải", "By nearby clusters — may be unequal")}</option>
                  </select></label>
                <label>{t("Bán kính tối đa mỗi đội (km, tuỳ chọn)", "Max radius per team (km, optional)")}<input inputMode="decimal" placeholder="15" value={maxKm} onChange={(e) => setMaxKm(e.target.value)} /></label>
              </div>
              <button className="bat-btn" onClick={run}>{busy ? t("Đang chọn thửa và giải lộ trình…", "Choosing plots and solving routes…") : t("Lập kế hoạch", "Plan the campaign")}</button>
            </fieldset>
            {err && <p className="bat-err" role="alert">{err}</p>}
          </section>
        )}

        {plan && (
          <>
            <div className="bat-tiles rp-tiles">
              <div><b>{plan.stops.length}</b><span>{t(`thửa được chọn / ${plan.n_candidates} câu hỏi ứng viên`, `plots chosen / ${plan.n_candidates} candidate questions`)}</span></div>
              <div><b>{plan.total_km.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")} km</b><span>{t(`tổng quãng đường chim bay, ${plan.teams.length} đội`, `total straight-line distance, ${plan.teams.length} team(s)`)}</span></div>
              <div><b>{done}/{plan.stops.length}</b><span>{t("điểm đã hỏi xong (phiếu trên máy này)", "stops answered (sheet on this device)")}</span></div>
              <div><b>{Object.values(plan.skipped).reduce((a, b) => a + b, 0)}</b><span>{t(`thửa không vào kế hoạch: ${plan.skipped.unread} chưa đọc radar · ${plan.skipped.blind} radar không nhìn thấy · ${plan.skipped.answered} đã trả lời`, `plots left out: ${plan.skipped.unread} radar not read · ${plan.skipped.blind} radar-blind · ${plan.skipped.answered} answered`)}</span></div>
            </div>
            {plan.stops.length === 0 ? (
              <p className="doc-note">{t("Chưa có thửa nào đủ điều kiện — mở lịch sử nước của các thửa đã lưu để radar đọc, rồi lập lại.", "No eligible plot yet — open the water history of your saved plots so radar reads them, then plan again.")}</p>
            ) : (
              <>
                <section className="bat-card">
                  <h2><MapPinned size={20} aria-hidden="true" className="ui-ic" /> {t("Tầng và hậu nghiệm Bayes", "Strata and Bayesian posteriors")}</h2>
                  <div className="pd-tablewrap"><table className="mc-table">
                    <thead><tr><th scope="col">{t("Tầng", "Stratum")}</th><th scope="col">{t("Ứng viên", "Candidates")}</th><th scope="col">{t("Câu hỏi đã chọn", "Chosen")}</th><th scope="col">{t("Radar sai / đúng (đã xác nhận)", "Radar wrong / right (confirmed)")}</th><th scope="col">{t("Tỉ lệ sai hậu nghiệm", "Posterior error rate")}</th></tr></thead>
                    <tbody>{plan.strata.map((s) => <tr key={s.key}><th scope="row">{s.label}</th><td>{s.candidates}</td><td>{s.chosen_questions}</td><td>{s.radar_wrong} / {s.radar_right}</td><td>{Math.round(100 * s.posterior_error_mean)} %</td></tr>)}</tbody>
                  </table></div>
                  <p className="doc-note">{t("Hậu nghiệm Beta(1 + số lần sai, 1 + số lần đúng) — chưa có xác nhận nào thì là 50 % (chưa biết gì). Mỗi câu trả lời ở dưới cập nhật con số này cho lần lập sau.", "Beta(1 + wrong, 1 + right) posterior — with no confirmations it is 50 % (nothing known). Each answer below updates it for the next plan.")}</p>
                </section>

                <div className={`fd-sync${outbox.queue.length ? " pending" : ""}`} role="status" aria-live="polite">
                  <b>{outbox.queue.length ? t(`${outbox.queue.length} câu trả lời chờ đồng bộ`, `${outbox.queue.length} answer(s) waiting to sync`) : t("Phiếu đã đồng bộ với máy chủ", "Sheet synced with the server")}</b>
                  <span>{syncMsg ?? t("Mất sóng ngoài ruộng vẫn trả lời được: câu trả lời nằm trên máy, có sóng tự gửi (đồng hồ Lamport + đồng hồ vector — hai người trả lời khác nhau thì báo xung đột, không ghi đè).",
                                      "No signal in the field? Keep answering: answers stay on this device and are sent when back online (Lamport + vector clocks — two people answering differently raise a conflict, never a silent overwrite).")}</span>
                  <button className="bat-btn ghost fd-mini" onClick={() => void syncNow()} disabled={syncing}>{syncing ? t("Đang đồng bộ…", "Syncing…") : t("Đồng bộ ngay", "Sync now")}</button>
                </div>
                {clashes.length > 0 && (
                  <div className="fd-clash" role="alert">
                    <b>{t(`${clashes.length} câu có hai câu trả lời khác nhau từ hai máy`, `${clashes.length} question(s) got different answers from two devices`)}</b>
                    <ul>{clashes.map((c) => <li key={c.key}>{c.key.replace(/^ev:|^ctl:/, "")}: {showVal(c.conflict!.stored.value)} ({c.conflict!.stored.device}) ↔ {showVal(c.conflict!.incoming.value)} ({c.conflict!.incoming.device}) — {t("đang giữ", "keeping")} <b>{showVal(c.value)}</b>. {t("Trả lời lại để chốt.", "Answer again to settle it.")}</li>)}</ul>
                  </div>
                )}
                {/* rà mã PR #105: có bán kính thì luôn hiện (kể cả 1 đội) — thửa bị bỏ phải có lời giải thích */}
                {plan.split && plan.split.cap !== undefined && (plan.split.max_km != null || (plan.split.method === "balanced" && plan.split.sizes.length > 1)) &&
                  <SplitCard split={plan.split} />}
                <FieldMap routes={routes} label={t(`Bản đồ lộ trình ${plan.teams.length} đội, ${plan.stops.length} thửa`, `Route map: ${plan.teams.length} team(s), ${plan.stops.length} plots`)} />
                <p className="pd-actions">
                  <button className="bat-btn ghost" onClick={exportGpx}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Tải GPX (mở bằng ứng dụng bản đồ trên điện thoại)", "Download GPX (open in a phone map app)")}</button>
                  <button className="bat-btn ghost" onClick={exportCsv}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Phiếu CSV", "CSV sheet")}</button>
                </p>

                {plan.teams.map((tm, k) => (
                  <section key={tm.team} className="bat-card fd-team" style={{ borderTopColor: TEAM_COLORS[k % TEAM_COLORS.length] }}>
                    <h2><Route size={20} aria-hidden="true" className="ui-ic" /> {t(`Đội ${tm.team}: ${tm.order.length} thửa, ${nf(tm.length_km)} km`, `Team ${tm.team}: ${tm.order.length} plots, ${nf(tm.length_km)} km`)}</h2>
                    <p className="ws-hint">
                      {tm.optimal ? t("Lộ trình đã chứng minh là ngắn nhất (nhánh và cận).", "Route proven shortest (branch & bound).")
                                  : t(`Lộ trình tốt nhất dài hơn cận dưới (cây khung nhỏ nhất ${nf(tm.lower_bound_km)} km) tối đa ${nf(tm.gap_pct ?? 0)}% — khoảng cách thật tới tối ưu nhỏ hơn con số này.`,
                                      `Best route is at most ${nf(tm.gap_pct ?? 0)}% above the lower bound (minimum spanning tree ${nf(tm.lower_bound_km)} km) — the true gap to optimal is smaller.`)}
                      {" "}{tm.depot.method === "base" ? t("Xuất phát từ điểm bạn nhập.", "Starts at your start point.")
                        : tm.depot.method === "single" ? ""
                        : tm.depot.method === "pair" ? t("Điểm tập kết: điểm giữa hai thửa — với 2 thửa, mọi điểm trên đoạn nối đều có cùng tổng quãng đường.",
                                                         "Depot: midpoint of the two plots — with 2 plots every point on the segment has the same total distance.")
                        : t(`Điểm tập kết: tổng quãng đường tới các thửa nhỏ nhất (Weiszfeld và PSO lệch nhau ${nf(tm.depot.agree_m ?? 0)} m).`, `Depot: minimum total distance to the plots (Weiszfeld and PSO differ by ${nf(tm.depot.agree_m ?? 0)} m).`)}
                    </p>
                    <details className="fd-solvers"><summary>{t(`So sánh ${tm.solvers.length} thuật toán`, `Compare ${tm.solvers.length} algorithms`)}</summary>
                      <table className="mc-table"><thead><tr><th scope="col">{t("Thuật toán", "Algorithm")}</th><th scope="col">km</th><th scope="col">ms</th></tr></thead>
                        <tbody>{[...tm.solvers].sort((a, b) => a.length_km - b.length_km).map((s) => (
                          <tr key={s.solver} className={s.solver === tm.best_solver ? "fd-best" : ""}><th scope="row">{t(...(SOLVER[s.solver] ?? [s.solver, s.solver]))}{s.optimal ? t(" — tối ưu", " — optimal") : ""}</th><td>{nf(s.length_km)}</td><td>{nf(s.ms)}</td></tr>))}</tbody></table>
                    </details>
                    <ol className="fd-stops">
                      {tm.order.map((id) => {
                        const s = byId.get(id)!, st = state[id] ?? "planned";
                        return (
                          <li key={id} className={`fd-stop fd-${st}`}>
                            <div className="fd-stop-head"><a href={`/plot/${s.lat.toFixed(5)},${s.lon.toFixed(5)}`}>{s.name}</a>
                              <span className="fd-state">{({ planned: t("chưa tới", "planned"), visited: t("đã tới", "on site"), answered: t("đã hỏi", "answered"), skipped: t("không tới được", "skipped") } as const)[st]}</span>
                              {MOVES[st].filter((x) => x !== "answered").map((x) => <button key={x} className="bat-btn ghost fd-mini" onClick={() => move(id, x)}>{({ visited: t("Đã tới", "Arrived"), skipped: t("Không tới được", "Can't reach"), planned: t("Đưa lại vào lộ trình", "Back to plan") } as Record<string, string>)[x]}</button>)}
                              <a className="fd-nav" href={`https://www.google.com/maps/dir/?api=1&destination=${s.lat},${s.lon}`} target="_blank" rel="noopener noreferrer">{t("Chỉ đường", "Directions")}</a>
                            </div>
                            <ul className="fd-qs">{s.questions.map((q) => {
                              const k2 = `${id}:${q.event_start ?? "control"}`, ans = said[k2];
                              const can = st === "visited" || st === "answered";
                              return q.kind === "event" ? (
                                <li key={k2}>{t(`Đợt ${q.event_start}${q.event_end && q.event_end !== q.event_start ? ` → ${q.event_end}` : ""} (${COVER_VI[q.cover ?? ""] ?? q.cover}): ruộng có ngập không?`, `Event ${q.event_start}${q.event_end && q.event_end !== q.event_start ? ` → ${q.event_end}` : ""} (${q.cover}): was the field flooded?`)}
                                  <span className="fd-ans">{(["yes", "no", "unsure"] as const).map((a) => <button key={a} disabled={!can} aria-pressed={ans === a} className={`bat-btn ghost fd-mini${ans === a ? " on" : ""}`} onClick={() => answerEvent(s, q.event_start!, a)}>{({ yes: t("Có ngập", "Flooded"), no: t("Không", "No"), unsure: t("Không chắc", "Unsure") })[a]}</button>)}</span></li>
                              ) : (
                                <li key={k2}>{t(`Đối chứng: từ ${q.since} tới nay ruộng có ngập mà radar không thấy không?`, `Control: since ${q.since}, was there a flood radar did not see?`)}
                                  <span className="fd-ans"><input type="date" aria-label={t("Ngày ngập (gần đúng)", "Flood date (approx.)")} disabled={!can} value={floodDate[id] ?? ""} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setFloodDate((m) => ({ ...m, [id]: e.target.value }))} />
                                    <button disabled={!can} className={`bat-btn ghost fd-mini${ans === "flooded" ? " on" : ""}`} onClick={() => answerControl(s, true)}>{t("Có ngập", "Flooded")}</button>
                                    <button disabled={!can} className={`bat-btn ghost fd-mini${ans === "dry" ? " on" : ""}`} onClick={() => answerControl(s, false)}>{t("Không ngập", "No flood")}</button></span></li>
                              );
                            })}</ul>
                          </li>
                        );
                      })}
                    </ol>
                  </section>
                ))}
                <p className="doc-note">{plan.note} {t("Câu trả lời \"không ngập\" ở ca đối chứng lưu trong phiếu đồng bộ trên máy chủ, không ghi vào bảng quan sát (bảng đó hiểu \"không\" là báo động giả của cảnh báo).", "\"No flood\" control answers are kept in the synced sheet on the server, not in the observations table (which reads \"none\" as an alert false alarm).")}</p>
              </>
            )}
          </>
        )}
      </main>
    </AppShell>
  );
}

/** v1.26.0 (đợt G3): so cách chia đều tải (luồng chi phí nhỏ nhất + Dinic) với cách theo cụm gần nhau (Kruskal). */
function SplitCard({ split }: { split: FieldSplitFull }) {
  const { t, lang } = useLang();
  const km = (v: number) => `${v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")} km`;
  const missing = split.out_of_reach.length + split.over_capacity.length;
  const bal = split.method === "balanced";
  return (
    <section className="bat-card fd-split" aria-labelledby="fd-split-h">
      <h2 id="fd-split-h">{bal ? t("Chia đội đều tải", "Balanced team split") : t(`Bán kính tối đa ${split.max_km} km mỗi đội`, `Max radius ${split.max_km} km per team`)}</h2>
      {!bal && <p className="ws-hint">{t(`Chia theo cụm gần nhau (như bạn chọn): mỗi thửa về đội gần nhất trong bán kính, không giới hạn số thửa mỗi đội — ${split.sizes.join(" / ")} thửa.`,
                                          `By nearby clusters (as chosen): each plot goes to the nearest team within the radius, no per-team limit — ${split.sizes.join(" / ")} plots.`)}</p>}
      {bal && <div className="pd-tablewrap"><table className="mc-table">
        <thead><tr><th scope="col">{t("Cách chia", "Method")}</th><th scope="col">{t("Số thửa mỗi đội", "Plots per team")}</th>
          <th scope="col">{t("Tổng quãng thửa → điểm tập kết", "Total plot → depot distance")}</th></tr></thead>
        <tbody>
          <tr><th scope="row">{t("Đều tải (đang dùng)", "Balanced (in use)")}</th><td>{split.sizes.join(" / ")}</td><td>{km(split.sum_km)}</td></tr>
          <tr><th scope="row">{t("Theo cụm gần nhau", "Nearby clusters")}</th><td>{split.sizes_nearest.join(" / ")}</td><td>{km(split.sum_km_nearest)}</td></tr>
        </tbody>
      </table></div>}
      {bal && <p className="ws-hint">{t(`Mỗi đội tối đa ${split.cap} thửa; giao thửa sao cho tổng quãng từ điểm tập kết tới thửa nhỏ nhất (luồng chi phí nhỏ nhất, đường tăng luồng tìm bằng Bellman-Ford), lặp ${split.iterations} lượt giao thửa ↔ tính lại điểm tập kết. Chia đều thường làm tổng quãng dài hơn cách theo cụm — đổi lại không đội nào ôm hết việc.`,
                              `Each team takes at most ${split.cap} plots; plots are assigned to minimise total depot-to-plot distance (min-cost flow, augmenting paths by Bellman-Ford), ${split.iterations} round(s) of assign ↔ re-place depots. Balancing usually costs more total distance than clustering — in exchange no team carries all the work.`)}</p>}
      {split.max_km != null && missing > 0 && (
        <p className="bat-err" role="status">
          {split.out_of_reach.length > 0 && t(`${split.out_of_reach.length} thửa ngoài bán kính ${split.max_km} km của mọi đội (luồng cực đại Dinic): ${split.out_of_reach.join(", ")}. `,
                                              `${split.out_of_reach.length} plot(s) beyond ${split.max_km} km of every team (Dinic max flow): ${split.out_of_reach.join(", ")}. `)}
          {split.over_capacity.length > 0 && t(`${split.over_capacity.length} thửa trong tầm nhưng các đội gần đã đủ ${split.cap} thửa: ${split.over_capacity.join(", ")} — thêm đội hoặc nới bán kính.`,
                                               `${split.over_capacity.length} plot(s) in reach but nearby teams are full at ${split.cap}: ${split.over_capacity.join(", ")} — add a team or widen the radius.`)}
        </p>
      )}
      {split.max_km != null && missing === 0 && (
        <p className="doc-note">{t(`Mọi thửa đều trong bán kính ${split.max_km} km của ít nhất một đội (luồng cực đại Dinic).`,
                                   `Every plot is within ${split.max_km} km of at least one team (Dinic max flow).`)}</p>
      )}
    </section>
  );
}
