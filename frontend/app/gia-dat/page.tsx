"use client";

/**
 * BẢN ĐỒ GIÁ RAO ĐẤT × NGẬP — /gia-dat (v1.31.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có", bản 3/3).
 *
 * Trang rao bán cho xem giá; bản đồ lũ cho xem nước. Đây là chỗ DUY NHẤT đặt hai thứ cạnh nhau cho cả nước: huyện tô theo giá
 * rao đất trung vị (153 291 tin thật 6–9/2025), chấm xanh = nơi radar Sentinel-1 đã thấy nước 2017→2025. Danh sách "giá trên
 * trung vị cả nước mà radar thấy nước" là nơi người mua nên hỏi kỹ nhất. Bảng đầy đủ bên dưới (đọc được không cần bản đồ).
 * Không tính "điểm rủi ro giá" — chỉ đặt hai lớp số đo cạnh nhau; điểm radar thưa (1 098 điểm / 708 huyện).
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Tags } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { useLang } from "@/lib/i18n";
import { BREAKS, NODATA, RAMP, WET, type PriceFC, type PriceProps, type RadarPoint } from "@/components/PriceMap";

const PriceMap = dynamic(() => import("@/components/PriceMap"), { ssr: false });

type Data = PriceFC & { n_districts: number; n_priced: number; national_median: number; n_radar_points: number; n_radar_wet: number;
  high_and_wet: string[]; price_period: string };

export default function PriceMapPage() {
  const { t, lang } = useLang();
  const en = lang === "en";
  const [d, setD] = useState<Data | null>(null);
  const [pts, setPts] = useState<RadarPoint[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<PriceProps | null>(null);
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const [showDry, setShowDry] = useState(false);

  useEffect(() => {
    fetch("/data/gia-huyen.json").then((r) => r.json()).then(setD).catch((e) => setErr((e as Error).message));
    fetch("/data/ban-do-tuong-dong.json").then((r) => r.json()).then((j) => setPts(j.points as RadarPoint[])).catch(() => setPts([]));
  }, []);

  const nf = (v: number, dg = 1) => v.toLocaleString(en ? "en-GB" : "vi-VN", { maximumFractionDigits: dg });
  const money = (m: number) => (en ? `${nf(m)} million/m²` : `${nf(m)} triệu/m²`);
  const priced = useMemo(() => (d?.features ?? []).map((f) => f.properties).filter((p) => p.m != null)
    .sort((a, b) => (b.m ?? 0) - (a.m ?? 0)), [d]);
  const fold = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase();
  const rows = useMemo(() => {
    const f = fold(q.trim());
    const r = f ? priced.filter((p) => fold(`${p.d} ${p.p}`).includes(f)) : priced;
    return all || f ? r : r.slice(0, 25);
  }, [priced, q, all]);
  const hiWet = useMemo(() => {
    const by = new Map(priced.map((p) => [p.k, p]));
    return (d?.high_and_wet ?? []).map((k) => by.get(k)).filter(Boolean).slice(0, 12) as PriceProps[];
  }, [d, priced]);
  const onSelect = useCallback((p: PriceProps) => setSel(p), []);
  const legend = [`< ${BREAKS[0]}`, ...BREAKS.slice(0, -1).map((b, i) => `${b}–${BREAKS[i + 1]}`), `≥ ${BREAKS[BREAKS.length - 1]}`];

  return (
    <AppShell>
      <main className="mc-wrap fm-wrap">
        <p className="dos-eyebrow">{t("GIÁ RAO × NGẬP · BẢN ĐỒ TOÀN QUỐC", "ASKING PRICE × FLOODING · NATIONWIDE MAP")}</p>
        <h1><Tags size={24} aria-hidden="true" className="ui-ic" /> {t("Giá rao đất ở đâu cao, nơi nào radar thấy nước", "Where land asking prices are high, and where radar saw water")}</h1>
        <p className="cmp-lede">{t("Mỗi huyện tô theo giá rao đất trung vị (lô ≤ 1.000 m²) từ 153.291 tin đất thật; chấm xanh là nơi radar vệ tinh Sentinel-1 đã thấy nước từ 2017 đến 2025. Bấm một huyện để xem số và mở hồ sơ một thửa ở đó.",
                                   "Each district is shaded by the median land asking price (plots ≤ 1,000 m²) from 153,291 real listings; blue dots are where Sentinel-1 satellite radar saw water between 2017 and 2025. Tap a district to see the figures and open a plot record there.")}</p>
        <PageImage name="gia-dat-can-tho" />
        {err && <p className="bat-err">{err}</p>}
        {!d && !err && <p className="ws-hint">{t("Đang tải bản đồ giá…", "Loading the price map…")}</p>}
        {d && (
          <>
            <div className="fm-grid">
              <section>
                <PriceMap fc={d} points={pts} selected={sel?.k ?? null} onSelect={onSelect} showDry={showDry}
                          label={t(`Bản đồ giá rao đất trung vị của ${d.n_priced} huyện và ${d.n_radar_points} điểm đo nước radar`,
                                   `Map of median land asking prices in ${d.n_priced} districts and ${d.n_radar_points} radar water points`)} />
                <p className="pd-legend">
                  <span>{t("Giá trung vị (triệu/m²):", "Median price (million VND/m²):")}</span>
                  {legend.map((l, i) => <span key={l}><i className="pd-dot" style={{ background: RAMP[i] }} aria-hidden="true" />{l}</span>)}
                  <span><i className="pd-dot" style={{ background: NODATA }} aria-hidden="true" />{t("chưa đủ 20 tin", "under 20 listings")}</span>
                </p>
                <p className="pd-legend">
                  <span><i className="pd-dot" style={{ background: WET }} aria-hidden="true" />{t(`radar đã thấy nước (${d.n_radar_wet} điểm)`, `radar saw water (${d.n_radar_wet} points)`)}</span>
                  <span>{t("chấm to = nhiều đợt nước", "bigger dot = more water events")}</span>
                  <label className="gm-toggle"><input type="checkbox" checked={showDry} onChange={(e) => setShowDry(e.target.checked)} />
                    <i className="pd-dot gm-dry" aria-hidden="true" />{t(`hiện cả điểm đã đo mà không thấy nước (${d.n_radar_points - d.n_radar_wet})`, `also show measured points with no water (${d.n_radar_points - d.n_radar_wet})`)}</label>
                </p>
              </section>
              <section>
                {sel ? (
                  <div className="fm-card" aria-live="polite">
                    <p className="dos-eyebrow">{t(`${sel.p} · ranh 2020`, `${sel.p} · 2020 boundaries`)}</p>
                    <h2>{sel.d}</h2>
                    {sel.m != null ? (
                      <p>{t(`Giá rao trung vị ${money(sel.m)} (khoảng giữa ${nf(sel.lo!)}–${money(sel.hi!)}), ${nf(sel.n!, 0)} tin 6–9/2025.`,
                            `Median asking price ${money(sel.m)} (middle half ${nf(sel.lo!)}–${money(sel.hi!)}), ${nf(sel.n!, 0)} listings Jun–Sep 2025.`)}</p>
                    ) : <p className="doc-note">{t("Chưa đủ 20 tin rao đất để làm giá tham chiếu cho huyện này.", "Fewer than 20 land listings — no reference price for this district.")}</p>}
                    <p>{sel.rp > 0
                      ? t(`Radar: ${sel.rp} điểm đã đo trong huyện, ${sel.rw} điểm thấy nước (${sel.rn} đợt nước cộng lại, 2017→2025).`,
                          `Radar: ${sel.rp} measured point(s) in the district, ${sel.rw} saw water (${sel.rn} water events in total, 2017→2025).`)
                      : t("Radar: chưa có điểm đo sẵn trong huyện — mở một thửa để TerraTwin đọc lịch sử nước riêng cho thửa đó.",
                          "Radar: no pre-measured point in this district — open a plot and TerraTwin reads that plot's own water history.")}</p>
                    {/* hồ sơ thửa chỉ dựng được trong khung đất liền máy chủ nhận (8–24°B, 102–110,5°Đ) — không có ở Hoàng Sa, Trường Sa */}
                    {sel.cy >= 8 && sel.cy <= 24 && sel.cx >= 102 && sel.cx <= 110.5 && (
                      <Link className="bat-btn ghost" href={`/plot/${sel.cy},${sel.cx}`}>{t("Mở hồ sơ một thửa ở giữa huyện →", "Open a plot record in the middle of the district →")}</Link>)}
                  </div>
                ) : <p className="doc-note">{t("Bấm một huyện trên bản đồ hoặc một dòng trong bảng.", "Tap a district on the map or a row in the table.")}</p>}
                <h2>{t("Giá trên trung vị cả nước mà radar đã thấy nước", "Priced above the national median where radar saw water")}</h2>
                <p className="ws-hint">{t(`Trung vị cả nước: ${money(d.national_median)} (${d.n_priced} huyện có đủ tin). Mua ở đây nên hỏi kỹ mùa lũ.`,
                                          `National median: ${money(d.national_median)} (${d.n_priced} districts with enough listings). Ask carefully about the flood season here.`)}</p>
                <ul className="sys-list fm-list">
                  {hiWet.map((p) => (
                    <li key={p.k} className={sel?.k === p.k ? "on" : ""}>
                      <button type="button" className="fm-row" onClick={() => setSel(p)}>
                        <b>{p.d}, {p.p} — {money(p.m!)}</b>
                        <small>{t(`${p.rw}/${p.rp} điểm radar thấy nước · ${p.rn} đợt`, `${p.rw}/${p.rp} radar points saw water · ${p.rn} events`)}</small>
                      </button>
                    </li>))}
                </ul>
              </section>
            </div>
            <h2>{t("Bảng giá rao theo huyện", "Asking prices by district")}</h2>
            <div className="fm-filters">
              <label>{t("Tìm huyện / tỉnh", "Find district / province")}
                <input className="bat-input" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("vd Cẩm Giàng, Đà Nẵng", "e.g. Cam Giang, Da Nang")} /></label>
              {!q && <button type="button" className="bat-btn ghost" onClick={() => setAll((x) => !x)}>
                {all ? t("Chỉ 25 huyện đắt nhất", "Only the 25 most expensive") : t(`Xem cả ${priced.length} huyện`, `Show all ${priced.length} districts`)}</button>}
            </div>
            <div className="tw">
              <table className="pp-table gm-table">
                <thead><tr><th>{t("Huyện (ranh 2020)", "District (2020)")}</th><th>{t("Tỉnh", "Province")}</th>
                  <th>{t("Trung vị", "Median")}</th><th>{t("Khoảng giữa", "Middle half")}</th><th>{t("Số tin", "Listings")}</th>
                  <th>{t("Radar thấy nước", "Radar saw water")}</th></tr></thead>
                <tbody>
                  {rows.map((p) => (
                    <tr key={p.k} className={sel?.k === p.k ? "on" : ""}>
                      <td><button type="button" className="gm-link" onClick={() => setSel(p)}>{p.d}</button></td><td>{p.p}</td>
                      <td className="pp-num">{money(p.m!)}</td><td className="pp-num">{nf(p.lo!)}–{nf(p.hi!)}</td>
                      <td className="pp-num">{nf(p.n!, 0)}</td>
                      <td className="pp-num">{p.rp ? `${p.rw}/${p.rp}` : "—"}</td>
                    </tr>))}
                </tbody>
              </table>
            </div>
            <p className="doc-note">{t("Giá RAO (người bán tự đặt) trên tin 6–9/2025 — không phải giá giao dịch, không phải bảng giá Nhà nước; giá có thể đã đổi. Nguồn giá: bộ dữ liệu công khai tinixai/vietnam-real-estates (CC BY-NC 4.0). Điểm radar: 1.098 điểm TerraTwin đã đo nước bằng Sentinel-1 — thưa, không phủ hết huyện; huyện không có chấm xanh KHÔNG có nghĩa là không ngập. Ranh huyện cũ năm 2020, giản lược ~1 km để tô màu.",
                                       "ASKING prices (set by sellers) in listings from Jun–Sep 2025 — not transaction prices or the State price table; prices may have changed. Price source: public dataset tinixai/vietnam-real-estates (CC BY-NC 4.0). Radar points: 1,098 points TerraTwin measured with Sentinel-1 — sparse, not covering every district; a district with no blue dot does NOT mean it never floods. 2020 district boundaries, simplified ~1 km for shading.")}</p>
          </>
        )}
      </main>
    </AppShell>
  );
}
