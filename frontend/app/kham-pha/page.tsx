"use client";

/**
 * BẢN ĐỒ TƯƠNG ĐỒNG ĐẤT VIỆT NAM (v1.24.0, 15/12/2026 — đợt G1: áp tiếp các mục "no" của file full upgrade theo hướng mới).
 * Dữ liệu dựng sẵn bởi ops/similarity_map.py từ kho đóng băng analog_v1 (1 098 điểm đã đo nước phủ bằng radar Sentinel-1):
 * UMAP 2 chiều để vẽ, HDBSCAN chia cụm (OPTICS kiểm chéo), FP-Growth tìm luật địa hình (Apriori đối chiếu ra cùng tập mục),
 * LDA một trục địa hình. Là phân tích MÔ TẢ — không vào điểm rủi ro của thửa nào.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Compass, Layers, Waves } from "lucide-react";
import AppShell from "@/components/AppShell";
import { useLang } from "@/lib/i18n";
import { analogsNear } from "@/lib/api";

type Pt = { k: string; x: number; y: number; c: number; w: number; n: number; p: string; d: string; la: number; lo: number; lda: number };
type Cluster = { id: number; size: number; flood_pct: number; elev_med: number; slope_med: number; river_med_km: number;
  coast_med_km: number; top_provinces: string[] };
type Rule = { if: string[]; then: string; n: number; n_if: number; conf: number; lift: number };
type MapData = {
  built: string; builder: string; source_sha256: string; base_wet_pct: number; river_cap_km: number;
  metrics: {
    n: number;
    umap: { n_neighbors: number; min_dist: number; metric: string; seed: number };
    hdbscan: { min_cluster_size: number; min_samples: number; clusters: number; noise_pct: number };
    optics: { clusters: number; noise_pct: number; ari_vs_hdbscan: number | null; both_clustered: number };
    lda: { cv_balanced_accuracy: number; cv_sd: number; weights: { feature: string; w: number }[] };
    rules: { min_support: number; itemsets: number; apriori_equals_fpgrowth: boolean };
  };
  clusters: Cluster[]; rules_wet: Rule[]; rules_dry: Rule[]; points: Pt[];
};
type Near = { lat: number; lon: number; keys: Set<string>; top: { c: number; m: number } | null; total: number };

const W = 960, H = 600, PAD = 26, R = 4;
const GITHUB = "https://github.com/annguyen210/TerraTwin/blob/main/ops/similarity_map.py";

// Điều kiện của luật và tên đặc trưng sinh ở ops/similarity_map.py bằng tiếng Việt — bản tiếng Anh dịch tại đây
const ITEM_EN: Record<string, string> = {
  "độ cao dưới 2 m": "elevation below 2 m", "độ cao 2–5 m": "elevation 2–5 m", "độ cao 5–20 m": "elevation 5–20 m",
  "độ cao 20–100 m": "elevation 20–100 m", "độ cao trên 100 m": "elevation above 100 m",
  "dốc dưới 1°": "slope below 1°", "dốc 1–5°": "slope 1–5°", "dốc trên 5°": "slope above 5°",
  "cách sông dưới 1 km": "under 1 km from a river", "cách sông 1–3 km": "1–3 km from a river", "cách sông từ 3 km": "3 km or more from a river",
  "cách biển dưới 20 km": "under 20 km from the sea", "cách biển 20–100 km": "20–100 km from the sea", "cách biển trên 100 km": "over 100 km from the sea",
  "vĩ độ từ 19° (phía Bắc)": "latitude 19° or more (North)", "vĩ độ 11–19° (miền Trung)": "latitude 11–19° (Centre)",
  "vĩ độ dưới 11° (phía Nam)": "latitude below 11° (South)",
};
const FEAT_EN: Record<string, string> = {
  "độ cao": "elevation", "độ dốc": "slope", "chênh cao quanh điểm": "local relief", "khoảng cách tới biển": "distance to the sea",
  "khoảng cách tới sông": "distance to a river",
};

/** Kiểu địa hình đọc thẳng từ trung vị của cụm — không đặt tên tuỳ ý. */
function terrainKind(c: Cluster): [string, string] {
  if (c.elev_med < 10) return c.coast_med_km < 40 ? ["đồng bằng thấp ven biển", "low coastal plain"] : ["đồng bằng thấp", "low plain"];
  if (c.elev_med < 100) return ["trung du, đồi thấp", "midland, low hills"];
  return c.slope_med < 3 ? ["cao nguyên", "plateau"] : ["đồi núi", "uplands"];
}

const catVar = (c: number) => (c > 0 ? `var(--cat-${c})` : "var(--dim)");

export default function SimilarityMapPage() {
  const { t, lang } = useLang();
  const en = lang === "en";
  const [data, setData] = useState<MapData | null>(null);
  const [fail, setFail] = useState(false);
  const [mode, setMode] = useState<"cluster" | "water">("cluster");
  const [focus, setFocus] = useState<number | null>(null);
  const [hover, setHover] = useState<Pt | null>(null);
  const [pinned, setPinned] = useState<Pt | null>(null);
  const [near, setNear] = useState<Near | null>(null);
  const [nearState, setNearState] = useState<"none" | "loading" | "ok" | "error">("none");
  const [allOpen, setAllOpen] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const nf = (v: number, d = 1) => v.toLocaleString(en ? "en-GB" : "vi-VN", { maximumFractionDigits: d });
  const pct = (v: number) => `${nf(v)}%`;
  const item = (s: string) => (en ? ITEM_EN[s] ?? s : s);

  useEffect(() => {
    let live = true;
    fetch("/data/ban-do-tuong-dong.json")
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json() as Promise<MapData>; })
      .then((d) => { if (live) setData(d); })
      .catch(() => { if (live) setFail(true); });
    return () => { live = false; };
  }, []);

  // ?lat=&lon= (đến từ khối "Nơi giống thửa này"): khoanh các nơi giống thửa nhất — cùng kho 1 098 điểm nên khớp theo mã điểm
  useEffect(() => {
    if (!data) return;
    const q = new URLSearchParams(window.location.search);
    const lat = Number(q.get("lat")), lon = Number(q.get("lon"));
    if (!q.get("lat") || !q.get("lon") || !Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return;
    let live = true;
    setNearState("loading");
    analogsNear(lat, lon).then((a) => {
      if (!live) return;
      if (!a.available || !a.national?.length) { setNearState("error"); return; }
      const keys = new Set(a.national.map((x) => x.key));
      const byKey = new Map(data.points.map((p) => [p.k, p]));
      const tally = new Map<number, number>();
      for (const k of keys) { const c = byKey.get(k)?.c; if (c) tally.set(c, (tally.get(c) ?? 0) + 1); }
      const best = [...tally.entries()].sort((a1, b1) => b1[1] - a1[1])[0];
      setNear({ lat, lon, keys, top: best ? { c: best[0], m: best[1] } : null, total: keys.size });
      setNearState("ok");
    }).catch(() => { if (live) setNearState("error"); });
    return () => { live = false; };
  }, [data]);

  const geo = useMemo(() => {
    if (!data) return null;
    const xs = data.points.map((p) => p.x), ys = data.points.map((p) => p.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const sx = (x: number) => PAD + ((x - x0) / (x1 - x0)) * (W - 2 * PAD);
    const sy = (y: number) => H - PAD - ((y - y0) / (y1 - y0)) * (H - 2 * PAD);
    // cụm lớn vẽ trước, cụm nhỏ đè lên trên; điểm không vào cụm vẽ đầu tiên
    const pts = [...data.points].sort((a, b) => a.c - b.c).map((p) => ({ ...p, px: sx(p.x), py: sy(p.y) }));
    const labels = data.clusters.map((c) => {
      const m = pts.filter((p) => p.c === c.id);
      const med = (v: number[]) => { const s = [...v].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
      return { id: c.id, x: med(m.map((p) => p.px)), y: med(m.map((p) => p.py)) };
    });
    const wet = data.points.filter((p) => p.w).length;
    const noise = data.points.filter((p) => !p.c).length;
    return { pts, labels, wet, noise };
  }, [data]);

  // tỉ lệ từng có nước theo trục LDA — gộp hai đuôi thưa (|trục| > 2) vào cột ngoài cùng
  const ldaBins = useMemo(() => {
    if (!data) return [];
    const bins = new Map<number, { n: number; wet: number }>();
    for (const p of data.points) {
      const k = Math.floor(Math.max(-2, Math.min(2.49, p.lda)) * 2) / 2;
      const b = bins.get(k) ?? { n: 0, wet: 0 };
      b.n += 1; b.wet += p.w;
      bins.set(k, b);
    }
    return [...bins.entries()].sort((a, b) => a[0] - b[0]).map(([k, b]) => ({ k, n: b.n, share: (100 * b.wet) / b.n }));
  }, [data]);

  const focusPts = useMemo(() => {
    if (!data || focus == null) return [];
    return data.points.filter((p) => p.c === focus).sort((a, b) => b.n - a.n || a.p.localeCompare(b.p));
  }, [data, focus]);

  // danh sách đủ mọi điểm theo cụm — lối thay cho biểu đồ với bàn phím / trình đọc màn hình (rà mã PR #103)
  const allGroups = useMemo(() => {
    if (!data) return [];
    const ids = [...data.clusters.map((c) => c.id), 0];
    return ids.map((id) => ({ id, pts: data.points.filter((p) => p.c === id).sort((a, b) => b.n - a.n || a.p.localeCompare(b.p)) }));
  }, [data]);

  const nearestAt = (e: { clientX: number; clientY: number }) => {
    const svg = svgRef.current;
    if (!svg || !geo) return null;
    const ctm = svg.getScreenCTM();
    if (!ctm) return null;
    const pt = new DOMPoint(e.clientX, e.clientY).matrixTransform(ctm.inverse());
    const thr = 16 / ctm.a;   // vùng bấm ~16 px trên màn hình, to hơn chấm nhiều
    let best: (typeof geo.pts)[number] | null = null, bd = thr * thr;
    for (const p of geo.pts) {
      const dx = p.px - pt.x, dy = p.py - pt.y, d2 = dx * dx + dy * dy;
      if (d2 < bd) { bd = d2; best = p; }
    }
    return best;
  };

  const dimmed = (p: Pt) => (focus != null && p.c !== focus) || (near != null && focus == null && !near.keys.has(p.k));
  const shown = pinned ?? hover;
  const shownGeo = shown && geo ? geo.pts.find((p) => p.k === shown.k) : null;

  return (
    <AppShell wide>
      <main className="mc-wrap kp-wrap">
        <p className="dos-eyebrow">{t("KHÁM PHÁ · BẢN ĐỒ TƯƠNG ĐỒNG ĐẤT", "EXPLORE · LAND SIMILARITY MAP")}</p>
        <h1>{t("Đất Việt Nam xếp theo độ giống nhau — và nơi nào từng có nước", "Vietnam's land arranged by likeness — and where water has been seen")}</h1>
        <p className="cmp-lede">{t(
          "Mỗi chấm là một điểm có thật mà radar Sentinel-1 đã đo nước phủ từ 2017 đến 2025. Hai chấm càng gần nhau thì mặt đất nhìn từ vệ tinh càng giống nhau (64 đặc trưng AlphaEarth 2025). Máy tự chia các chấm thành nhóm, tự tìm luật địa hình đi cùng nước — bấm một chấm để mở thửa đó.",
          "Each dot is a real place where Sentinel-1 radar measured surface water from 2017 to 2025. The closer two dots, the more alike the ground looks from orbit (64 AlphaEarth 2025 features). The machine groups the dots on its own and finds terrain rules that go with water — tap a dot to open that plot.")}</p>

        {fail && <p className="bat-err">{t("Chưa tải được dữ liệu bản đồ — tải lại trang sau ít giây.", "Could not load the map data — reload in a few seconds.")}</p>}
        {!data && !fail && <p className="ws-hint" role="status">{t("Đang tải 1 098 điểm…", "Loading 1,098 points…")}</p>}

        {data && geo && (
          <>
            {nearState === "loading" && <p className="ws-hint" role="status">{t("Đang tìm nơi giống thửa của bạn (máy chủ có thể cần 30–60 giây để thức dậy)…", "Finding places like your plot (the server may need 30–60 s to wake)…")}</p>}
            {nearState === "error" && <p className="doc-note">{t("Chưa tìm được nơi giống thửa này — máy chủ đang ngủ hoặc điểm nằm ngoài vùng có dữ liệu AlphaEarth. Bản đồ vẫn xem được bình thường.", "Could not find places like this plot — the server is asleep or the point is outside AlphaEarth coverage. The map still works.")}</p>}
            {near && (
              <section className="kp-near" aria-live="polite">
                <Compass size={18} aria-hidden />
                <p>
                  {t(`Đang khoanh ${near.total} nơi giống thửa ${near.lat.toFixed(5)}, ${near.lon.toFixed(5)} nhất cả nước. `,
                     `Circled: the ${near.total} places most like plot ${near.lat.toFixed(5)}, ${near.lon.toFixed(5)} nationwide. `)}
                  {near.top && (() => {
                    const c = data.clusters.find((x) => x.id === near.top!.c)!;
                    const [kv, ke] = terrainKind(c);
                    return t(`${near.top.m}/${near.total} nơi thuộc cụm ${c.id} (${kv}) — ở cụm này ${pct(c.flood_pct)} điểm từng có nước, mức chung cả nước ${pct(data.base_wet_pct)}.`,
                             `${near.top.m}/${near.total} belong to cluster ${c.id} (${ke}) — ${pct(c.flood_pct)} of its points have had water, against ${pct(data.base_wet_pct)} nationwide.`);
                  })()}
                  {" "}<Link href={`/plot/${near.lat.toFixed(5)},${near.lon.toFixed(5)}`}>{t("← Về thửa này", "← Back to this plot")}</Link>
                  {" · "}<button type="button" className="kp-link" onClick={() => setNear(null)}>{t("Bỏ khoanh", "Clear")}</button>
                </p>
              </section>
            )}

            <div className="kp-bar" role="group" aria-label={t("Cách tô màu", "Colour by")}>
              <button type="button" className="dr-chip" aria-pressed={mode === "cluster"} onClick={() => setMode("cluster")}><Layers size={15} aria-hidden /> {t("Tô theo cụm", "Colour by cluster")}</button>
              <button type="button" className="dr-chip" aria-pressed={mode === "water"} onClick={() => setMode("water")}><Waves size={15} aria-hidden /> {t("Tô theo nước radar", "Colour by radar water")}</button>
              {focus != null && <button type="button" className="dr-chip" onClick={() => setFocus(null)}>{t(`Bỏ lọc cụm ${focus}`, `Clear cluster ${focus}`)}</button>}
            </div>

            <ul className="kp-legend" aria-label={t("Chú giải", "Legend")}>
              {mode === "cluster" ? (
                <>
                  {data.clusters.map((c) => (
                    <li key={c.id}><i style={{ background: catVar(c.id) }} aria-hidden />{t(`Cụm ${c.id}`, `Cluster ${c.id}`)} <span>{nf(c.size, 0)}</span></li>
                  ))}
                  <li><i className="kp-noise" aria-hidden />{t("Không vào cụm nào", "No cluster")} <span>{nf(geo.noise, 0)}</span></li>
                </>
              ) : (
                <>
                  <li><i style={{ background: "var(--cat-1)" }} aria-hidden />{t("Radar từng thấy nước", "Radar has seen water")} <span>{nf(geo.wet, 0)}</span></li>
                  <li><i className="kp-noise" aria-hidden />{t("Chưa thấy nước lần nào", "Never seen water")} <span>{nf(data.metrics.n - geo.wet, 0)}</span></li>
                </>
              )}
            </ul>

            <figure className="kp-fig">
              {/* khung chỉ chứa biểu đồ: toạ độ % của chú thích nổi tính đúng theo SVG, không lệch vì chú thích dưới (rà mã PR #103) */}
              <div className="kp-plot">
              <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="kp-svg" role="img"
                   aria-label={t(`Biểu đồ chấm ${nf(data.metrics.n, 0)} điểm chia ${data.metrics.hdbscan.clusters} cụm; bảng số liệu ngay bên dưới.`,
                                 `Scatter of ${nf(data.metrics.n, 0)} points in ${data.metrics.hdbscan.clusters} clusters; the data table is below.`)}
                   onPointerMove={(e) => { if (e.pointerType === "mouse") setHover(nearestAt(e)); }}
                   onPointerLeave={() => setHover(null)}
                   onClick={(e) => { const p = nearestAt(e); setPinned((cur) => (p && cur?.k !== p.k ? p : null)); }}>
                {geo.pts.map((p) => (
                  <circle key={p.k} cx={p.px} cy={p.py} r={R} className="kp-dot"
                          style={{ fill: mode === "cluster" ? catVar(p.c) : p.w ? "var(--cat-1)" : "var(--dim)",
                                   opacity: dimmed(p) ? 0.14 : mode === "water" && !p.w ? 0.4 : p.c ? 0.92 : 0.55 }} />
                ))}
                {near && geo.pts.filter((p) => near.keys.has(p.k)).map((p) => (
                  <circle key={`n-${p.k}`} cx={p.px} cy={p.py} r={R * 2.4} className="kp-ring" />
                ))}
                {mode === "cluster" && geo.labels.map((l) => (
                  <text key={l.id} x={l.x} y={l.y} className="kp-lbl" opacity={focus != null && focus !== l.id ? 0.3 : 1}>{t(`Cụm ${l.id}`, `Cluster ${l.id}`)}</text>
                ))}
                {shownGeo && <circle cx={shownGeo.px} cy={shownGeo.py} r={R * 1.9} className="kp-hit" />}
              </svg>
              {shown && shownGeo && (
                <div className={`kp-tip${pinned ? " is-pinned" : ""}`} role={pinned ? "dialog" : "tooltip"}
                     aria-label={`${shown.d ? `${shown.d}, ` : ""}${shown.p}`}
                     style={{ left: `${(shownGeo.px / W) * 100}%`, top: `${(shownGeo.py / H) * 100}%`,
                              transform: `translate(${shownGeo.px < W * 0.2 ? "-8%" : shownGeo.px > W * 0.8 ? "-92%" : "-50%"}, ${shownGeo.py < 150 ? "18px" : "calc(-100% - 14px)"})` }}>
                  <strong>{shown.d ? `${shown.d}, ` : ""}{shown.p}</strong>
                  <span>{shown.c ? t(`Cụm ${shown.c}`, `Cluster ${shown.c}`) : t("Không vào cụm nào", "No cluster")}
                    {" · "}{shown.n ? t(`radar thấy nước ${shown.n} đợt`, `radar saw water ${shown.n} times`) : t("radar chưa thấy nước", "radar never saw water")}</span>
                  {pinned
                    ? <Link href={`/plot/${shown.la.toFixed(5)},${shown.lo.toFixed(5)}`}>{t("Mở thửa này →", "Open this plot →")}</Link>
                    : <small>{t("Bấm để giữ và mở thửa", "Click to pin and open")}</small>}
                </div>
              )}
              </div>
              <figcaption>{t("Trục không có đơn vị — chỉ khoảng cách giữa các chấm có nghĩa. Tỉnh/huyện theo ranh 2020.",
                              "Axes have no units — only distances between dots mean something. Provinces/districts use 2020 boundaries.")}</figcaption>
            </figure>

            <section className="kp-sec" aria-labelledby="kp-cl">
              <h2 id="kp-cl">{t(`${data.metrics.hdbscan.clusters} nhóm đất máy tự chia`, `${data.metrics.hdbscan.clusters} land groups found by the machine`)}</h2>
              <p className="ws-hint">{t("Bấm tên cụm để lọc trên biểu đồ và xem danh sách điểm. Số là trung vị của cụm.", "Tap a cluster to filter the chart and list its points. Figures are cluster medians.")}</p>
              <div className="dr-grid-wrap">
                <table className="dr-grid kp-table">
                  <thead>
                    <tr>
                      <th scope="col">{t("Cụm", "Cluster")}</th><th scope="col">{t("Kiểu địa hình", "Terrain")}</th>
                      <th scope="col" className="num">{t("Số điểm", "Points")}</th><th scope="col">{t("Từng có nước", "Had water")}</th>
                      <th scope="col" className="num">{t("Độ cao", "Elevation")}</th><th scope="col" className="num">{t("Dốc", "Slope")}</th>
                      <th scope="col" className="num">{t("Cách sông", "To river")}</th><th scope="col" className="num">{t("Cách biển", "To sea")}</th>
                      <th scope="col">{t("Tỉnh nhiều nhất", "Top provinces")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.clusters.map((c) => {
                      const [kv, ke] = terrainKind(c);
                      return (
                        <tr key={c.id} className={focus === c.id ? "is-on" : undefined}>
                          <th scope="row">
                            <button type="button" className="kp-cbtn" aria-pressed={focus === c.id} onClick={() => setFocus(focus === c.id ? null : c.id)}>
                              <i style={{ background: catVar(c.id) }} aria-hidden />{t(`Cụm ${c.id}`, `Cluster ${c.id}`)}
                            </button>
                          </th>
                          <td>{en ? ke : kv}</td>
                          <td className="num">{nf(c.size, 0)}</td>
                          <td><span className="kp-meter"><span style={{ width: `${c.flood_pct}%` }} /></span> {pct(c.flood_pct)}</td>
                          <td className="num">{nf(c.elev_med, 0)} m</td>
                          <td className="num">{nf(c.slope_med, 1)}°</td>
                          <td className="num">{c.river_med_km >= data.river_cap_km ? t(`từ ${nf(data.river_cap_km, 0)} km`, `${nf(data.river_cap_km, 0)}+ km`) : `${nf(c.river_med_km, 1)} km`}</td>
                          <td className="num">{nf(c.coast_med_km, 0)} km</td>
                          <td>{c.top_provinces.join(", ")}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {focus != null && (
                <div className="kp-list">
                  <h3>{t(`Các điểm của cụm ${focus} — nhiều đợt nước trước`, `Points in cluster ${focus} — most water first`)}</h3>
                  <ul>
                    {focusPts.slice(0, 40).map((p) => (
                      <li key={p.k}>
                        <Link href={`/plot/${p.la.toFixed(5)},${p.lo.toFixed(5)}`}>{p.d ? `${p.d}, ` : ""}{p.p}</Link>
                        <span>{p.n ? t(`${p.n} đợt nước`, `${p.n} water events`) : t("chưa thấy nước", "no water seen")}</span>
                      </li>
                    ))}
                  </ul>
                  {focusPts.length > 40 && <p className="ws-hint">{t(`Và ${focusPts.length - 40} điểm nữa — xem đủ ở "Danh sách đủ mọi điểm" bên dưới hoặc trong `, `And ${focusPts.length - 40} more — see all under "Full list of points" below or in the `)}<Link href="/du-lieu">{t("Phòng dữ liệu", "Data room")}</Link>.</p>}
                </div>
              )}
              <details className="kp-all" onToggle={(e) => setAllOpen(e.currentTarget.open)}>
                <summary>{t(`Danh sách đủ mọi điểm (${nf(data.metrics.n, 0)}) theo cụm — mở thửa bằng bàn phím`, `Full list of points (${nf(data.metrics.n, 0)}) by cluster — open plots by keyboard`)}</summary>
                {allOpen && allGroups.map((g) => (
                  <div key={g.id} className="kp-list">
                    <h3>{g.id ? t(`Cụm ${g.id}`, `Cluster ${g.id}`) : t("Không vào cụm nào", "No cluster")} <span className="ws-hint">({nf(g.pts.length, 0)})</span></h3>
                    <ul>
                      {g.pts.map((p) => (
                        <li key={p.k}>
                          <Link href={`/plot/${p.la.toFixed(5)},${p.lo.toFixed(5)}`}>{p.d ? `${p.d}, ` : ""}{p.p}</Link>
                          <span>{p.n ? t(`${p.n} đợt nước`, `${p.n} water events`) : t("chưa thấy nước", "no water seen")}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </details>
              <p className="doc-note">{t(
                `Kiểm chéo bằng thuật toán thứ hai (OPTICS): ra ${data.metrics.optics.clusters} cụm nhỏ hơn và để ${pct(data.metrics.optics.noise_pct)} điểm ngoài cụm; trên ${nf(data.metrics.optics.both_clustered, 0)} điểm cả hai cùng xếp được, độ khớp ARI = ${nf(data.metrics.optics.ari_vs_hdbscan ?? 0, 2)} (1 là trùng hẳn, 0 là ngẫu nhiên). Nghĩa là: các nhóm lớn có thật, nhưng ranh giới giữa các cụm chỉ tương đối — đừng coi "cụm" như một vùng hành chính.`,
                `Cross-check with a second algorithm (OPTICS): it finds ${data.metrics.optics.clusters} smaller clusters and leaves ${pct(data.metrics.optics.noise_pct)} of points unclustered; on the ${nf(data.metrics.optics.both_clustered, 0)} points both place, agreement ARI = ${nf(data.metrics.optics.ari_vs_hdbscan ?? 0, 2)} (1 = identical, 0 = random). So the broad groups are real, but cluster borders are only approximate — don't read a "cluster" as an administrative area.`)}</p>
            </section>

            <section className="kp-sec" aria-labelledby="kp-rules">
              <h2 id="kp-rules">{t("Luật địa hình dữ liệu tự tìm ra", "Terrain rules the data found on its own")}</h2>
              <p className="ws-hint">{t(
                `Mức chung: ${pct(data.base_wet_pct)} trong ${nf(data.metrics.n, 0)} điểm từng có nước. Luật chỉ dùng thứ bạn tự đối chiếu được với thửa mình — độ cao, độ dốc, khoảng cách tới sông/biển, vĩ độ — mỗi luật đúng với ít nhất 20 điểm.`,
                `Baseline: ${pct(data.base_wet_pct)} of ${nf(data.metrics.n, 0)} points have had water. Rules use only things you can check for your own plot — elevation, slope, distance to river/sea, latitude — and each holds for at least 20 points.`)}</p>
              <div className="kp-rules">
                <div>
                  <h3><Waves size={16} aria-hidden /> {t("Hay có nước", "Often wet")}</h3>
                  <ol>
                    {data.rules_wet.map((r, i) => (
                      <li key={i}>
                        <span className="kp-if">{r.if.map(item).join(" · ")}</span>
                        <b>{t(`${r.n}/${r.n_if} điểm từng có nước (${pct(100 * r.conf)})`, `${r.n}/${r.n_if} points had water (${pct(100 * r.conf)})`)}</b>
                        <small>{t(`gấp ${nf(r.lift, 1)} lần mức chung`, `${nf(r.lift, 1)}× the baseline`)}</small>
                      </li>
                    ))}
                  </ol>
                </div>
                <div>
                  <h3>{t("Chưa thấy nước lần nào", "Never wet")}</h3>
                  <ol>
                    {data.rules_dry.map((r, i) => (
                      <li key={i}>
                        <span className="kp-if">{r.if.map(item).join(" · ")}</span>
                        <b>{t(`${r.n}/${r.n_if} điểm chưa thấy nước (${pct(100 * r.conf)})`, `${r.n}/${r.n_if} points never wet (${pct(100 * r.conf)})`)}</b>
                        <small>{t(`mức chung ${pct(100 - data.base_wet_pct)}`, `baseline ${pct(100 - data.base_wet_pct)}`)}</small>
                      </li>
                    ))}
                  </ol>
                </div>
              </div>
              <p className="doc-note">{t(
                `Luật mô tả ${nf(data.metrics.n, 0)} điểm đã đo, không phải lời hứa cho thửa của bạn — thửa cụ thể hãy xem radar đo thật trên trang thửa. "Chưa thấy nước" gồm cả nơi radar không nhìn rõ (giữa nhà cửa, dưới tán cây). Khai phá bằng FP-Growth (${nf(data.metrics.rules.itemsets, 0)} tập mục phổ biến, ngưỡng ${pct(100 * data.metrics.rules.min_support)}); chạy Apriori trên cùng dữ liệu ra đúng các tập mục đó${data.metrics.rules.apriori_equals_fpgrowth ? "" : " (LỆCH — xem lại)"}.`,
                `Rules describe the ${nf(data.metrics.n, 0)} measured points, not a promise for your plot — for a specific plot check the measured radar on its page. "Never wet" includes places radar cannot see well (among buildings, under canopy). Mined with FP-Growth (${nf(data.metrics.rules.itemsets, 0)} frequent itemsets, threshold ${pct(100 * data.metrics.rules.min_support)}); Apriori on the same data yields exactly the same itemsets${data.metrics.rules.apriori_equals_fpgrowth ? "" : " (MISMATCH — check)"}.`)}</p>
            </section>

            <section className="kp-sec" aria-labelledby="kp-lda">
              <h2 id="kp-lda">{t("Một trục địa hình tách nơi từng có nước", "One terrain axis that separates wet places")}</h2>
              <div className="kp-lda">
                <div className="kp-hero">
                  <b>{pct(100 * data.metrics.lda.cv_balanced_accuracy)}</b>
                  <span>{t(`độ chính xác cân bằng (± ${nf(100 * data.metrics.lda.cv_sd, 1)} qua 5 lần chia) — đoán mò được 50%`,
                           `balanced accuracy (± ${nf(100 * data.metrics.lda.cv_sd, 1)} across 5 folds) — guessing gets 50%`)}</span>
                </div>
                <figure className="kp-bars">
                  <figcaption>{t("Tỉ lệ điểm từng có nước theo vị trí trên trục (trái: địa hình cao, gồ ghề → phải: thấp, phẳng)",
                                  "Share of points that had water along the axis (left: high, rugged → right: low, flat)")}</figcaption>
                  <div className="kp-cols">
                    {ldaBins.map((b) => (
                      <div key={b.k} className="kp-col" title={t(`${b.n} điểm, ${pct(b.share)} từng có nước`, `${b.n} points, ${pct(b.share)} had water`)}>
                        <span className="kp-colv">{pct(b.share)}</span>
                        <span className="kp-colbar"><span style={{ height: `${Math.max(b.share, 1)}%` }} /></span>
                        <small>{nf(b.n, 0)}</small>
                      </div>
                    ))}
                  </div>
                  <p className="ws-hint">{t("Số dưới cột là số điểm trong khoảng đó.", "The number under each bar is how many points fall in that range.")}</p>
                </figure>
              </div>
              <ul className="kp-wts" aria-label={t("Trọng số của trục", "Axis weights")}>
                <li className="kp-wts-key" aria-hidden><span /><span><span>{t("← kéo về phía khô", "← pulls towards dry")}</span><span>{t("kéo về phía từng có nước →", "pulls towards wet →")}</span></span><span /></li>
                {[...data.metrics.lda.weights].sort((a, b) => Math.abs(b.w) - Math.abs(a.w)).map((w) => (
                  <li key={w.feature}>
                    <span>{en ? FEAT_EN[w.feature] ?? w.feature : w.feature}</span>
                    <span className="kp-div"><span className={w.w >= 0 ? "pos" : "neg"} style={{ width: `${(Math.abs(w.w) / 1.6) * 50}%` }} /></span>
                    <span className="num">{w.w > 0 ? "+" : ""}{nf(w.w, 2)}</span>
                  </li>
                ))}
              </ul>
              <p className="doc-note">{t(
                "Phân tích biệt thức tuyến tính (LDA) trên 5 số địa hình (thang log, chuẩn hoá). Trọng số âm kéo về phía khô, dương kéo về phía từng có nước. Độ dốc mang dấu dương vì nó đi cùng chênh cao (hai số gần như một) — hãy đọc trọng số theo nhóm, đừng đọc riêng từng cái. Trục này KHÔNG dùng để chấm thửa: TerraTwin chấm bằng radar đo thật; trục chỉ cho thấy riêng địa hình giải thích được bao nhiêu.",
                "Linear discriminant analysis (LDA) on 5 terrain numbers (log scale, standardised). Negative weights pull towards dry, positive towards wet. Slope comes out positive because it moves together with local relief (nearly the same number) — read the weights as a group, not one by one. This axis is NOT used to score plots: TerraTwin scores with measured radar; the axis only shows how much terrain alone explains.")}</p>
            </section>

            <section className="kp-sec kp-use" aria-labelledby="kp-use">
              <h2 id="kp-use">{t("Dùng bản đồ này thế nào", "How to use this map")}</h2>
              <ul>
                <li><b>{t("Người mua đất", "Land buyers")}</b>{t(": mở thửa định mua → khối “Nơi giống thửa này” → “Xem trên bản đồ tương đồng” để biết thửa thuộc nhóm đất nào và nhóm đó từng có nước bao nhiêu.", ": open the plot → “Places like this plot” → “See on the similarity map” to learn which land group it belongs to and how often that group has had water.")}</li>
                <li><b>{t("Ngân hàng, bảo hiểm", "Banks, insurers")}</b>{t(`: các cụm khác nhau rất xa — cụm ${data.clusters.reduce((a, b) => (b.flood_pct > a.flood_pct ? b : a)).id} có ${pct(Math.max(...data.clusters.map((c) => c.flood_pct)))} điểm từng có nước, cụm ${data.clusters.reduce((a, b) => (b.flood_pct < a.flood_pct ? b : a)).id} chỉ ${pct(Math.min(...data.clusters.map((c) => c.flood_pct)))}. Đặt danh mục thửa cạnh bảng cụm để thấy rủi ro dồn vào đâu.`,
                  `: clusters differ hugely — cluster ${data.clusters.reduce((a, b) => (b.flood_pct > a.flood_pct ? b : a)).id} has ${pct(Math.max(...data.clusters.map((c) => c.flood_pct)))} of points with water, cluster ${data.clusters.reduce((a, b) => (b.flood_pct < a.flood_pct ? b : a)).id} only ${pct(Math.min(...data.clusters.map((c) => c.flood_pct)))}. Put your portfolio next to the cluster table to see where risk concentrates.`)}</li>
                <li><b>{t("Nhà nghiên cứu", "Researchers")}</b>{t(": tải tệp dữ liệu, chạy lại script với cùng hạt giống sẽ ra đúng các con số này; tự truy vấn 1 098 điểm bằng SQL trong ", ": download the data, re-run the script with the same seed to get exactly these numbers; query the 1,098 points in SQL in the ")}<Link href="/du-lieu">{t("Phòng dữ liệu", "Data room")}</Link>.</li>
              </ul>
            </section>

            <details className="kp-method">
              <summary>{t("Cách dựng — để tự kiểm lại", "How it was built — to check it yourself")}</summary>
              <ol>
                <li>{t(`UMAP (n_neighbors ${data.metrics.umap.n_neighbors}, min_dist ${data.metrics.umap.min_dist}, khoảng cách ${data.metrics.umap.metric}, hạt giống ${data.metrics.umap.seed}) nén 64 đặc trưng AlphaEarth xuống 2 chiều để vẽ và 10 chiều để chia cụm.`,
                       `UMAP (n_neighbors ${data.metrics.umap.n_neighbors}, min_dist ${data.metrics.umap.min_dist}, ${data.metrics.umap.metric} distance, seed ${data.metrics.umap.seed}) compresses 64 AlphaEarth features to 2-D for drawing and 10-D for clustering.`)}</li>
                <li>{t(`HDBSCAN (cụm ít nhất ${data.metrics.hdbscan.min_cluster_size} điểm, min_samples ${data.metrics.hdbscan.min_samples}) trên 10 chiều: ${data.metrics.hdbscan.clusters} cụm, ${pct(data.metrics.hdbscan.noise_pct)} điểm không vào cụm. OPTICS kiểm chéo như trên.`,
                       `HDBSCAN (clusters of at least ${data.metrics.hdbscan.min_cluster_size}, min_samples ${data.metrics.hdbscan.min_samples}) on 10-D: ${data.metrics.hdbscan.clusters} clusters, ${pct(data.metrics.hdbscan.noise_pct)} unclustered. OPTICS cross-check as above.`)}</li>
                <li>{t("Màu cụm KHÔNG dùng số đợt nước — nước radar chỉ được đặt cạnh cụm sau khi chia, nên tỉ lệ nước khác nhau giữa các cụm là điều dữ liệu tự cho thấy.",
                       "Clustering does NOT use the water counts — radar water is set beside the clusters afterwards, so the differences in water share are something the data shows on its own.")}</li>
                <li>{t(`Khoảng cách tới sông dò trong bán kính ${nf(data.river_cap_km, 0)} km (OpenStreetMap) — xa hơn ghi ${nf(data.river_cap_km, 0)} km.`,
                       `Distance to a river is searched within ${nf(data.river_cap_km, 0)} km (OpenStreetMap) — anything farther is recorded as ${nf(data.river_cap_km, 0)} km.`)}</li>
                <li>{t("Nguồn: kho đóng băng analog_v1 (cùng kho với khối “Nơi giống thửa này”), SHA-256 ", "Source: the frozen analog_v1 corpus (the same one behind “Places like this plot”), SHA-256 ")}<code>{data.source_sha256}</code>.</li>
              </ol>
              <p>
                <a href="/data/ban-do-tuong-dong.json" target="_blank" rel="noopener noreferrer">ban-do-tuong-dong.json</a>
                {" · "}<a href={GITHUB} target="_blank" rel="noopener noreferrer">{data.builder}</a>
                {" · "}{t("dựng ngày ", "built ")}{en ? data.built : data.built.split("-").reverse().map((x, i) => (i < 2 ? String(Number(x)) : x)).join("/")}
              </p>
            </details>
          </>
        )}
      </main>
    </AppShell>
  );
}
