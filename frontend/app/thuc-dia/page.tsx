"use client";

/**
 * THỰC ĐỊA THÔNG MINH — /thuc-dia (14/12/2026). Lập kế hoạch đi hỏi tận ruộng để có SỰ THẬT MẶT ĐẤT cho radar:
 *  1. chọn thửa cần hỏi — "ước lượng" (lấy mẫu phân tầng Neyman, số đo không thiên lệch) hoặc "săn lỗi" (Thompson Sampling
 *     trên hậu nghiệm Beta — dồn vào nhóm dễ sai), có cả ca đối chứng (thửa radar không thấy gì);
 *  2. lộ trình: chia đội (Kruskal), điểm tập kết (Weiszfeld + PSO), nhiều bộ giải TSP chạy thật, bảng so sánh + cận dưới;
 *  3. phiếu tại ruộng: mỗi điểm dừng một máy trạng thái (chưa tới → đã tới → đã hỏi / không tới được); câu trả lời ghi vào
 *     xác nhận đợt nước / quan sát thực địa sẵn có. Phiếu lưu trên máy (tiện ích, không thay dữ liệu máy chủ).
 * Backend: services/field_campaign.py, services/route_opt.py — POST /api/field/plan (chỉ đọc lịch sử nước đã có).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Download, Footprints, MapPinned, Route } from "lucide-react";
import AppShell from "@/components/AppShell";
import { addObservation, getToken, planField, waterConfirm, type FieldPlan } from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { useLang } from "@/lib/i18n";
import { TEAM_COLORS, type FieldRoute } from "@/components/FieldMap";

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
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [mode, setMode] = useState<"estimate" | "hunt">("estimate");
  const [stops, setStops] = useState("12");
  const [teams, setTeams] = useState("1");
  const [years, setYears] = useState("3");
  const [seed, setSeed] = useState("0");
  const [base, setBase] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [plan, setPlan] = useState<FieldPlan | null>(null);
  const [state, setState] = useState<Record<number, StopState>>({});
  const [said, setSaid] = useState<Record<string, string>>({});
  const [floodDate, setFloodDate] = useState<Record<number, string>>({});
  const key = plan ? `tt-field:${plan.mode}:${plan.seed}:${plan.stops.map((s) => s.plot_id).join(",")}` : "";

  useEffect(() => {
    const sync = () => { setAuthed(!!getToken()); if (!getToken()) setPlan(null); };
    sync();
    window.addEventListener("tt-auth", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("tt-auth", sync); window.removeEventListener("storage", sync); };
  }, []);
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
    setBusy(true); setErr(null); setPlan(null);
    try {
      setPlan(await planField({ mode, stops: n, teams: k, years: Number.isInteger(y) ? y : 3, seed: Number.isInteger(s) && s >= 0 ? s : 0, base: b }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  const byId = useMemo(() => new Map((plan?.stops ?? []).map((s) => [s.plot_id, s])), [plan]);
  const routes: FieldRoute[] = useMemo(() => (plan?.teams ?? []).map((tm) => ({
    team: tm.team, depot: tm.depot,
    stops: tm.order.map((id) => { const s = byId.get(id)!; return { id, name: s.name, lat: s.lat, lon: s.lon, done: state[id] === "answered" }; }),
  })), [plan, byId, state]);
  const move = useCallback((id: number, to: StopState) => setState((m) => {
    const cur = m[id] ?? "planned";
    return MOVES[cur].includes(to) ? { ...m, [id]: to } : m;
  }), []);

  async function answerEvent(stop: FieldPlan["stops"][number], ev: string, a: "yes" | "no" | "unsure") {
    try {
      await waterConfirm(stop.lat, stop.lon, ev, a);
      setSaid((m) => ({ ...m, [`${stop.plot_id}:${ev}`]: a }));
      move(stop.plot_id, "answered");
    } catch (e) { setErr((e as Error).message); }
  }
  async function answerControl(stop: FieldPlan["stops"][number], flooded: boolean) {
    try {
      if (flooded) {
        const d = floodDate[stop.plot_id];
        if (!d) return setErr(t("Chọn ngày (gần đúng) đợt ngập mà radar không thấy.", "Pick the (approximate) date of the flood radar missed."));
        await addObservation(stop.lat, stop.lon, "flood", d, "occurred", null, "Thực địa: ca đối chứng — radar không thấy đợt này");
      }
      // "Không ngập" chỉ ghi trong phiếu: bảng quan sát hiểu "none" là báo động giả của cảnh báo, không phải ca đối chứng
      setSaid((m) => ({ ...m, [`${stop.plot_id}:control`]: flooded ? "flooded" : "dry" }));
      move(stop.plot_id, "answered");
    } catch (e) { setErr((e as Error).message); }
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
  return (
    <AppShell>
      <main className="pd-page fd-page">
        <header className="pd-head">
          <p className="eu-eyebrow">{t("Sự thật mặt đất cho radar", "Ground truth for radar")}</p>
          <h1><Footprints size={26} aria-hidden="true" className="ui-ic" /> {t("Thực địa thông minh", "Smart field campaign")}</h1>
          <p className="ws-hint">{t("Chọn thửa nên đến hỏi, xếp lộ trình ngắn nhất cho từng đội, rồi ghi câu trả lời ngay tại ruộng — mỗi câu trả lời là một điểm sự thật mặt đất để chấm radar.",
                                    "Pick which plots to visit, get the shortest route per team, then record answers in the field — each answer is a ground-truth point for scoring radar.")}</p>
        </header>
        {authed === false ? (
          <section className="bat-card"><p>{t("Đăng nhập và lưu thửa (đã mở lịch sử nước) để lập kế hoạch đi thực địa.", "Sign in and save plots (with water history opened) to plan a field campaign.")} <Link href="/">{t("Về trang đầu →", "Home →")}</Link></p></section>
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

                <FieldMap routes={routes} label={t(`Bản đồ lộ trình ${plan.teams.length} đội, ${plan.stops.length} thửa`, `Route map: ${plan.teams.length} team(s), ${plan.stops.length} plots`)} />
                <p className="pd-actions">
                  <button className="bat-btn ghost" onClick={exportGpx}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Tải GPX (mở bằng ứng dụng bản đồ trên điện thoại)", "Download GPX (open in a phone map app)")}</button>
                  <button className="bat-btn ghost" onClick={exportCsv}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Phiếu CSV", "CSV sheet")}</button>
                </p>

                {plan.teams.map((tm, k) => (
                  <section key={tm.team} className="bat-card fd-team" style={{ borderTopColor: TEAM_COLORS[k % TEAM_COLORS.length] }}>
                    <h2><Route size={20} aria-hidden="true" className="ui-ic" /> {t(`Đội ${tm.team}: ${tm.order.length} thửa, ${tm.length_km} km`, `Team ${tm.team}: ${tm.order.length} plots, ${tm.length_km} km`)}</h2>
                    <p className="ws-hint">
                      {tm.optimal ? t("Lộ trình đã chứng minh là ngắn nhất (nhánh và cận).", "Route proven shortest (branch & bound).")
                                  : t(`Lộ trình tốt nhất dài hơn cận dưới (cây khung nhỏ nhất ${tm.lower_bound_km} km) tối đa ${tm.gap_pct} % — khoảng cách thật tới tối ưu nhỏ hơn con số này.`,
                                      `Best route is at most ${tm.gap_pct} % above the lower bound (minimum spanning tree ${tm.lower_bound_km} km) — the true gap to optimal is smaller.`)}
                      {" "}{tm.depot.method === "base" ? t("Xuất phát từ điểm bạn nhập.", "Starts at your start point.")
                        : tm.depot.method === "single" ? "" : t(`Điểm tập kết: tổng quãng đường tới các thửa nhỏ nhất (Weiszfeld và PSO lệch nhau ${tm.depot.agree_m} m).`, `Depot: minimum total distance to the plots (Weiszfeld and PSO differ by ${tm.depot.agree_m} m).`)}
                    </p>
                    <details className="fd-solvers"><summary>{t(`So sánh ${tm.solvers.length} thuật toán`, `Compare ${tm.solvers.length} algorithms`)}</summary>
                      <table className="mc-table"><thead><tr><th scope="col">{t("Thuật toán", "Algorithm")}</th><th scope="col">km</th><th scope="col">ms</th></tr></thead>
                        <tbody>{[...tm.solvers].sort((a, b) => a.length_km - b.length_km).map((s) => (
                          <tr key={s.solver} className={s.solver === tm.best_solver ? "fd-best" : ""}><th scope="row">{t(...(SOLVER[s.solver] ?? [s.solver, s.solver]))}{s.optimal ? t(" — tối ưu", " — optimal") : ""}</th><td>{s.length_km}</td><td>{s.ms}</td></tr>))}</tbody></table>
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
                <p className="doc-note">{plan.note} {t("Câu trả lời \"không ngập\" ở ca đối chứng chỉ ghi trong phiếu trên máy.", "\"No flood\" control answers are kept on this device's sheet only.")}</p>
              </>
            )}
          </>
        )}
      </main>
    </AppShell>
  );
}
