"use client";

/**
 * RỦI RO TƯƠNG QUAN CỦA DANH MỤC (11/12/2026, trong /danh-muc) — cho công ty bảo hiểm: thửa nào NGẬP CÙNG NHAU.
 *  · mạng ngập cùng nhau trên bản đồ: nhóm rủi ro (Louvain), thửa trung tâm (PageRank), đối chiếu phân cụm phổ (trị riêng);
 *  · năm sau có ngập tiếp không: chuỗi Markov 2 trạng thái + khoảng tin cậy Bayes;
 *  · chế độ nước: PCA / t-SNE, 4 thuật toán phân cụm so bằng silhouette, các kiểu mùa nước (hồ sơ 12 tháng) + NMF.
 * Backend services/risk_network.py + services/ml_lite.py (numpy tự cài). Màu: lib/riskColors.ts (bảng màu đã chạy bộ kiểm);
 * mọi màu đi kèm nhãn chữ và bảng số.
 */
import { useCallback, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { Network } from "lucide-react";
import { getRiskNetwork, type RiskNetwork as Res } from "@/lib/api";
import { CAT_DARK, catVar } from "@/lib/riskColors";
import { useLang } from "@/lib/i18n";
import type { NetNode } from "@/components/NetworkMap";

const NetworkMap = dynamic(() => import("@/components/NetworkMap"), { ssr: false });
const GRAY = "#8a96a0";
const METHOD: Record<string, [string, string]> = {
  minibatch_kmeans: ["K-Means lô nhỏ", "Mini-batch K-Means"], gmm: ["Hỗn hợp Gauss (EM)", "Gaussian mixture (EM)"],
  agglomerative: ["Phân cấp gộp (liên kết TB)", "Agglomerative (average)"], spectral: ["Phân cụm phổ", "Spectral clustering"],
};

function samePartition(a: number[], b: number[]): boolean {
  const m = new Map<number, number>(), r = new Map<number, number>();
  return a.every((x, i) => (m.get(x) ?? (m.set(x, b[i]), b[i])) === b[i] && (r.get(b[i]) ?? (r.set(b[i], x), x)) === x);
}

function MonthBars({ values, color, label, scaleMax }: { values: number[]; color: string; label: string; scaleMax: number }) {
  const W = 168, H = 56, bw = W / 12;
  return (
    <svg viewBox={`0 0 ${W} ${H + 12}`} className="rn-bars" role="img" aria-label={label}>
      <line x1={0} x2={W} y1={H} y2={H} className="rn-axis" />
      {values.map((v, m) => {
        const h = scaleMax > 0 ? Math.max(0, (v / scaleMax) * (H - 4)) : 0;
        return (
          <g key={m}>
            <rect x={m * bw + 2} y={H - h} width={bw - 4} height={h} rx={h > 4 ? 2 : 0} fill={color}><title>{`T${m + 1}: ${Math.round(v * 100)} %`}</title></rect>
            {(m === 0 || m === 5 || m === 11) && <text x={m * bw + bw / 2} y={H + 10} className="rn-tick" textAnchor="middle">{m + 1}</text>}
          </g>
        );
      })}
    </svg>
  );
}

export default function RiskNetwork() {
  const { t, lang } = useLang();
  const [d, setD] = useState<Res | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [proj, setProj] = useState<"pca" | "tsne">("pca");
  const [hover, setHover] = useState<number | null>(null);
  const pct = (v: number) => `${Math.round(v * 100)} %`;

  async function load() {
    setBusy(true); setErr(null);
    try { setD(await getRiskNetwork()); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  // 4 nhóm ĐÔNG nhất (≥ 2 thửa) có màu theo thứ tự cố định; còn lại + thửa không ngập cùng ai = xám (không lặp vòng màu)
  const slot = useMemo(() => {
    const m = new Map<number, number>();
    [...(d?.communities ?? [])].filter((c) => c.size >= 2).sort((a, b) => b.size - a.size || a.community - b.community)
      .slice(0, 4).forEach((c, i) => m.set(c.community, i));
    return m;
  }, [d]);
  const groupName = useCallback((c: number) => (slot.has(c) ? t(`Nhóm ${slot.get(c)! + 1}`, `Group ${slot.get(c)! + 1}`) : t("không thuộc nhóm lớn", "not in a main group")), [slot, t]);
  const colorOf = useCallback((n: NetNode) => (slot.has(n.community ?? -1) ? CAT_DARK[slot.get(n.community!)!] : GRAY), [slot]);
  const name = useMemo(() => new Map((d?.nodes ?? []).map((n) => [n.id, n.name])), [d]);

  const rg = d?.regimes;
  const pts = proj === "tsne" && rg?.tsne ? rg.tsne : rg?.pca?.xy;
  const best = rg?.best;
  const central = useMemo(() => [...(d?.nodes ?? [])].filter((n) => n.pagerank != null).sort((a, b) => b.pagerank! - a.pagerank!).slice(0, 3), [d]);
  const peak = (p: number[]) => p.map((v, m) => [v, m + 1] as const).filter(([v]) => v > 0).sort((a, b) => b[0] - a[0]).slice(0, 3).map(([, m]) => `T${m}`).join(", ") || "—";

  const scatter = useMemo(() => {
    if (!pts || pts.length < 3) return null;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const sx = (x: number) => 24 + (x1 > x0 ? ((x - x0) / (x1 - x0)) * 352 : 176);
    const sy = (y: number) => 236 - (y1 > y0 ? ((y - y0) / (y1 - y0)) * 212 : 106);
    return pts.map((p, i) => ({ i, x: sx(p[0]), y: sy(p[1]) }));
  }, [pts]);

  return (
    <section className="rb-box rn-box">
      <div className="pd-tablehead">
        <h2><Network size={20} aria-hidden="true" className="ui-ic" /> {t("Rủi ro tương quan — thửa nào ngập cùng nhau", "Correlated risk — which plots flood together")}</h2>
        <span className="pd-actions"><button className="bat-btn ghost" onClick={load} disabled={busy}>{busy ? t("Đang phân tích…", "Analysing…") : d ? t("Làm mới", "Refresh") : t("Phân tích rủi ro tương quan", "Analyse correlated risk")}</button></span>
      </div>
      {err && <p className="bat-err" role="alert">{err}</p>}
      {d && (d.evaluated < 3 ? (
        <p className="doc-note">{t(`Cần ít nhất 3 thửa có lịch sử radar đọc được — hiện có ${d.evaluated}. Mở lịch sử nước của các thửa đã lưu rồi bấm làm mới.`,
                                   `Needs at least 3 plots with a readable radar history — ${d.evaluated} so far. Open the water history of your saved plots, then refresh.`)}</p>
      ) : (
        <>
          {d.truncated && <p className="bat-err">{t(`Danh mục có ${d.n_plots} thửa — chỉ phân tích 100 thửa đầu; rủi ro tương quan với các thửa còn lại chưa được tính.`,
                                                     `The portfolio has ${d.n_plots} plots — only the first 100 are analysed; correlation with the rest is not counted.`)}</p>}
          <div className="bat-tiles rp-tiles">
            <div><b>{d.communities.filter((c) => c.size >= 2).length}</b><span>{t(`nhóm rủi ro (Louvain, modularity ${d.modularity ?? 0}) trên ${d.evaluated} thửa`, `risk groups (Louvain, modularity ${d.modularity ?? 0}) across ${d.evaluated} plots`)}</span></div>
            <div><b>{d.edges.length}</b><span>{t("cặp thửa từng có nước trong cùng năm", "plot pairs with water in the same year")}</span></div>
            {d.markov && <div><b>{pct(d.markov.p_wet_after_wet.mean)}</b><span>{t(`khả năng năm sau lại có nước sau một năm có nước (KTC 90 % ${pct(d.markov.p_wet_after_wet.ci90[0])}–${pct(d.markov.p_wet_after_wet.ci90[1])})`, `chance of water next year after a wet year (90 % CI ${pct(d.markov.p_wet_after_wet.ci90[0])}–${pct(d.markov.p_wet_after_wet.ci90[1])})`)}</span></div>}
            {d.markov && <div><b>{pct(d.markov.p_wet_after_dry.mean)}</b><span>{t(`sau một năm khô (KTC 90 % ${pct(d.markov.p_wet_after_dry.ci90[0])}–${pct(d.markov.p_wet_after_dry.ci90[1])}; ${d.markov.pairs} cặp năm liền nhau)`, `after a dry year (90 % CI ${pct(d.markov.p_wet_after_dry.ci90[0])}–${pct(d.markov.p_wet_after_dry.ci90[1])}; ${d.markov.pairs} consecutive-year pairs)`)}</span></div>}
          </div>

          <NetworkMap nodes={d.nodes} edges={d.edges} groupName={groupName} colorOf={colorOf}
                      label={t(`Bản đồ mạng ngập cùng nhau: ${d.evaluated} thửa, ${d.edges.length} cặp`, `Co-flooding network map: ${d.evaluated} plots, ${d.edges.length} pairs`)} />
          <p className="pd-legend">
            {[...slot.entries()].sort((a, b) => a[1] - b[1]).map(([c, i]) => <span key={c}><i className="pd-dot" style={{ background: CAT_DARK[i] }} aria-hidden="true" />{groupName(c)}</span>)}
            <span><i className="pd-dot" style={{ background: GRAY }} aria-hidden="true" />{t("không ngập cùng thửa nào / nhóm nhỏ", "no co-flooding / small group")}</span>
            <span>{t("Chấm to = PageRank cao (ngập cùng nhiều thửa); nét dày = cùng có nước nhiều năm.", "Bigger dot = higher PageRank; thicker line = water together in more years.")}</span>
          </p>

          <div className="pd-tablewrap"><table className="mc-table">
            <thead><tr><th scope="col">{t("Nhóm", "Group")}</th><th scope="col">{t("Thửa", "Plots")}</th><th scope="col">{t("Năm ≥ 2 thửa cùng có nước", "Years with ≥ 2 plots wet")}</th><th scope="col">{t("Năm tệ nhất của nhóm", "Group's worst year")}</th></tr></thead>
            <tbody>{[...d.communities].filter((c) => c.size >= 2).sort((a, b) => b.size - a.size).map((c) => (
              <tr key={c.community}><th scope="row"><i className="pd-dot" style={{ background: slot.has(c.community) ? CAT_DARK[slot.get(c.community)!] : GRAY }} aria-hidden="true" /> {groupName(c.community)}</th>
                <td>{c.members.map((id) => name.get(id)).join(", ")}</td><td>{c.shared_years.join(", ") || "—"}</td>
                <td>{c.worst ? t(`${c.worst.year}: ${c.worst.flooded}/${c.worst.observed} thửa`, `${c.worst.year}: ${c.worst.flooded}/${c.worst.observed} plots`) : "—"}</td></tr>))}</tbody>
          </table></div>
          {central.length > 0 && <p className="ws-hint">{t("Thửa trung tâm (PageRank cao nhất — ngập cùng nhiều thửa khác nhất): ", "Central plots (highest PageRank — co-flood with most others): ")}{central.map((n) => `${n.name} (${n.pagerank})`).join(" · ")}</p>}
          {d.spectral && (
            <p className="doc-note">{t(`Đối chiếu phân cụm phổ: trị riêng Laplace ${d.spectral.eigenvalues.join(", ")} — khoảng trống lớn nhất cho ${d.spectral.k} nhóm`, `Spectral cross-check: Laplacian eigenvalues ${d.spectral.eigenvalues.join(", ")} — the largest gap gives ${d.spectral.k} groups`)}
              {d.spectral.k >= 2 && (samePartition(d.nodes.map((n) => n.community ?? 0), d.spectral.labels) ? t(", trùng khớp với Louvain.", ", identical to Louvain.") : t(", khác Louvain ở một số thửa — ranh giới nhóm chưa chắc.", ", differs from Louvain on some plots — group boundaries are uncertain."))}</p>
          )}

          {scatter && rg && (
            <div className="rn-regime">
              <div className="pd-tablehead">
                <h3>{t("Chế độ nước theo tháng — các thửa giống nhau nằm gần nhau", "Monthly water regime — similar plots sit together")}</h3>
                <span className="pd-actions" role="group" aria-label={t("Phép chiếu", "Projection")}>
                  <button className={`bat-btn ghost fd-mini${proj === "pca" ? " on" : ""}`} aria-pressed={proj === "pca"} onClick={() => setProj("pca")}>PCA</button>
                  {rg.tsne && <button className={`bat-btn ghost fd-mini${proj === "tsne" ? " on" : ""}`} aria-pressed={proj === "tsne"} onClick={() => setProj("tsne")}>t-SNE</button>}
                </span>
              </div>
              <div className="rn-plot">
                <svg viewBox="0 0 400 260" role="img" aria-label={t("Biểu đồ chiếu chế độ nước của các thửa", "Projection of plots' water regimes")} onMouseLeave={() => setHover(null)}>
                  <rect x={0} y={0} width={400} height={260} className="rn-bg" />
                  {proj === "pca" && rg.pca && <><text x={200} y={256} className="rn-tick" textAnchor="middle">{t(`Thành phần 1 (${pct(rg.pca.explained[0])} phương sai)`, `Component 1 (${pct(rg.pca.explained[0])} variance)`)}</text>
                    <text x={10} y={130} className="rn-tick" textAnchor="middle" transform="rotate(-90 10 130)">{t(`Thành phần 2 (${pct(rg.pca.explained[1] ?? 0)})`, `Component 2 (${pct(rg.pca.explained[1] ?? 0)})`)}</text></>}
                  {scatter.map((p) => (
                    <g key={p.i} onMouseEnter={() => setHover(p.i)} onFocus={() => setHover(p.i)} tabIndex={0} aria-label={d.nodes[p.i].name}>
                      <circle cx={p.x} cy={p.y} r={14} fill="transparent" />
                      <circle cx={p.x} cy={p.y} r={hover === p.i ? 8 : 6} fill={best ? catVar(best.labels[p.i]) : GRAY} className="rn-dot" />
                    </g>
                  ))}
                </svg>
                {hover != null && scatter[hover] && (
                  <div className="rn-tip" style={{ left: `${(scatter[hover].x / 400) * 100}%`, top: `${(scatter[hover].y / 260) * 100}%` }}>
                    <b>{d.nodes[hover].name}</b>
                    <span>{best ? t(`Kiểu ${best.labels[hover] + 1}`, `Regime ${best.labels[hover] + 1}`) : ""} · {t("năm có nước: ", "wet years: ")}{d.nodes[hover].flood_years.join(", ") || "—"}</span>
                  </div>
                )}
              </div>
              {best && (
                <>
                  <p className="ws-hint">{t(`Cách chia tốt nhất: ${METHOD[best.method]?.[0] ?? best.method}, ${best.k} kiểu (silhouette ${best.silhouette}).`, `Best split: ${METHOD[best.method]?.[1] ?? best.method}, ${best.k} regimes (silhouette ${best.silhouette}).`)}</p>
                  <div className="rn-kinds">{best.profiles.map((p, k) => (
                    <figure key={k} className="rn-kind">
                      <figcaption><i className="pd-dot" style={{ background: catVar(k) }} aria-hidden="true" /> {t(`Kiểu ${k + 1}`, `Regime ${k + 1}`)} · {best.labels.filter((x) => x === k).length} {t("thửa", "plots")} · {t("đỉnh", "peak")} {peak(p)}</figcaption>
                      <MonthBars values={p} color={catVar(k)} scaleMax={1} label={t(`Kiểu ${k + 1}: tỉ lệ năm có nước theo tháng`, `Regime ${k + 1}: share of years wet by month`)} />
                    </figure>))}</div>
                </>
              )}
              {rg.clustering && (
                <details className="fd-solvers"><summary>{t(`So sánh ${rg.clustering.length} cách phân cụm (điểm silhouette, càng gần 1 càng tách rõ)`, `Compare ${rg.clustering.length} clusterings (silhouette, closer to 1 = clearer)`)}</summary>
                  <table className="mc-table"><thead><tr><th scope="col">{t("Thuật toán", "Algorithm")}</th>{[...new Set(rg.clustering.map((c) => c.k))].map((k) => <th key={k} scope="col">k = {k}</th>)}</tr></thead>
                    <tbody>{Object.keys(METHOD).map((m) => (
                      <tr key={m}><th scope="row">{t(...METHOD[m])}</th>{[...new Set(rg.clustering!.map((c) => c.k))].map((k) => {
                        const c = rg.clustering!.find((x) => x.method === m && x.k === k);
                        return <td key={k} className={best?.method === m && best.k === k ? "fd-best" : ""}>{c?.silhouette ?? "—"}</td>;
                      })}</tr>))}</tbody></table>
                </details>
              )}
              {rg.nmf && (
                <details className="fd-solvers"><summary>{t(`Phân rã NMF: ${rg.nmf.components.length} "mùa nước" mà mỗi thửa là một hỗn hợp (sai số tái tạo ${pct(rg.nmf.error)})`, `NMF: ${rg.nmf.components.length} "water seasons" each plot mixes (reconstruction error ${pct(rg.nmf.error)})`)}</summary>
                  <div className="rn-kinds">{rg.nmf.components.map((h, k) => (
                    <figure key={k} className="rn-kind"><figcaption>{t(`Thành phần ${k + 1}`, `Component ${k + 1}`)} · {t("đỉnh", "peak")} {peak(h)}</figcaption>
                      <MonthBars values={h} color="var(--text)" scaleMax={Math.max(...h, 1e-9)} label={t(`Thành phần NMF ${k + 1} theo tháng`, `NMF component ${k + 1} by month`)} /></figure>))}</div>
                </details>
              )}
            </div>
          )}
          {rg && !rg.best && d.evaluated < 6 && <p className="doc-note">{t("Phân cụm chế độ nước cần ít nhất 6 thửa.", "Water-regime clustering needs at least 6 plots.")}</p>}

          <details className="fd-solvers"><summary>{t("Bảng số từng thửa", "Per-plot table")}</summary>
            <table className="mc-table"><thead><tr><th scope="col">{t("Thửa", "Plot")}</th><th scope="col">{t("Nhóm rủi ro", "Risk group")}</th><th scope="col">PageRank</th><th scope="col">{t("Năm có nước", "Wet years")}</th><th scope="col">{t("Năm sau có nước (Markov)", "Next year wet (Markov)")}</th>{best && <th scope="col">{t("Kiểu nước", "Regime")}</th>}</tr></thead>
              <tbody>{d.nodes.map((n, i) => (
                <tr key={n.id}><th scope="row"><a href={`/plot/${n.lat.toFixed(5)},${n.lon.toFixed(5)}`}>{n.name}</a></th><td>{groupName(n.community ?? -1)}</td><td>{n.pagerank ?? "—"}</td>
                  <td>{n.flood_years.join(", ") || "—"}</td><td>{n.next_year_wet != null ? pct(n.next_year_wet) : "—"}</td>{best && <td>{best.labels[i] + 1}</td>}</tr>))}</tbody></table>
          </details>
          <p className="doc-note">{d.note} {t(`${d.skipped.unread} thửa chưa đọc radar, ${d.skipped.blind} thửa radar không nhìn thấy nước (đô thị, tán cây, mặt nước) không vào phân tích.`, `${d.skipped.unread} plots not read by radar and ${d.skipped.blind} radar-blind plots are left out.`)}</p>
        </>
      ))}
    </section>
  );
}
