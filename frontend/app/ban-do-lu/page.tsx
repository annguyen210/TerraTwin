"use client";

/**
 * BẢN ĐỒ SỔ LŨ CÔNG KHAI — /ban-do-lu (10/12/2026). Mọi bài báo trong sổ lũ của TerraTwin (backend services/flood_reports.py,
 * mỗi bài: nơi đăng, ngày, huyện cũ, tóm tắt, đường dẫn gốc) trên bản đồ Việt Nam: ranh huyện ADM2 2020 tô theo năm, lọc theo
 * năm / tỉnh, bấm để đọc tóm tắt và mở bài gốc. Dữ liệu từ OGC API – Features của chính TerraTwin (cùng nguồn QGIS đọc).
 * Đây là bằng chứng CÔNG KHAI đã kiểm, không phải bản đồ ngập đo được — nói rõ ở cuối trang.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Newspaper } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { getFloodRegistry } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { yearColor, type FloodFeature } from "@/components/FloodRegistryMap";

const FloodRegistryMap = dynamic(() => import("@/components/FloodRegistryMap"), { ssr: false });

export default function FloodMapPage() {
  const { t, lang } = useLang();
  const [all, setAll] = useState<FloodFeature[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [year, setYear] = useState<string>("all");
  const [prov, setProv] = useState<string>("all");
  const [sel, setSel] = useState<string[]>([]);

  useEffect(() => { getFloodRegistry().then((fc) => setAll(fc.features as FloodFeature[])).catch((e) => setErr((e as Error).message)); }, []);

  const years = useMemo(() => [...new Set((all ?? []).map((f) => f.properties.published.slice(0, 4)))].sort(), [all]);
  const provinces = useMemo(() => [...new Set((all ?? []).flatMap((f) => f.properties.provinces ?? []))].sort((a, b) => a.localeCompare(b, "vi")), [all]);
  const shown = useMemo(() => (all ?? []).filter((f) => (year === "all" || f.properties.published.startsWith(year)) &&
    (prov === "all" || (f.properties.provinces ?? []).includes(prov)))
    .sort((a, b) => b.properties.published.localeCompare(a.properties.published)), [all, year, prov]);
  const byYear = useMemo(() => {
    const m = new Map<string, number>();
    for (const f of all ?? []) m.set(f.properties.published.slice(0, 4), (m.get(f.properties.published.slice(0, 4)) ?? 0) + 1);
    return [...m.entries()].sort();
  }, [all]);
  const maxY = Math.max(1, ...byYear.map(([, k]) => k));
  const cards = shown.filter((f) => sel.includes(String(f.id)));
  const onSelect = useCallback((ids: string[]) => setSel(ids), []);
  // Bài chỉ nêu tỉnh không có hình học (null) — đếm riêng, không gọi là "huyện" (rà mã PR #81)
  const withShape = shown.filter((f) => f.geometry != null).length;
  const summary = (f: FloodFeature) => (lang === "en" ? f.properties.summary_en : f.properties.summary_vi) ?? f.properties.summary_vi ?? "";
  const vn = (iso?: string) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");

  return (
    <AppShell>
      <main className="mc-wrap fm-wrap">
        <p className="dos-eyebrow">{t("SỔ LŨ CÔNG KHAI · BẢN ĐỒ TOÀN QUỐC", "PUBLIC FLOOD LOG · NATIONWIDE MAP")}</p>
        <h1><Newspaper size={24} aria-hidden="true" className="ui-ic" /> {t("Báo chí ghi ngập ở đâu, khi nào", "Where and when the press reported flooding")}</h1>
        <p className="cmp-lede">{t("Mỗi vùng tô màu là một huyện mà một bài báo đã ghi ngập — TerraTwin đối chiếu với đợt nước radar của từng thửa. Bấm một vùng để đọc tóm tắt và mở bài gốc.",
                                   "Each shaded area is a district a news article reported flooded — TerraTwin cross-checks it with each plot's radar water events. Tap an area to read the summary and open the original.")}</p>
        <PageImage name="ban-do-lu-hue" />
        {err && <p className="bat-err">{err}</p>}
        {!all && !err && <p className="ws-hint">{t("Đang tải sổ lũ… (máy chủ có thể cần ~45 giây để thức)", "Loading the flood log… (the server may need ~45 s to wake)")}</p>}
        {all && (
          <>
            <div className="fm-filters">
              <label>{t("Năm", "Year")}
                <select className="bat-input" value={year} onChange={(e) => { setYear(e.target.value); setSel([]); }}>
                  <option value="all">{t(`Tất cả (${all.length} bài)`, `All (${all.length} articles)`)}</option>
                  {years.map((y) => <option key={y} value={y}>{y}</option>)}</select></label>
              <label>{t("Tỉnh", "Province")}
                <select className="bat-input" value={prov} onChange={(e) => { setProv(e.target.value); setSel([]); }}>
                  <option value="all">{t("Tất cả tỉnh", "All provinces")}</option>
                  {provinces.map((p) => <option key={p} value={p}>{p}</option>)}</select></label>
              <span className="fm-count">{t(`${shown.length} bài đang hiện · ${withShape} bài có ranh huyện trên bản đồ`, `${shown.length} articles shown · ${withShape} with district shapes on the map`)}</span>
            </div>
            <div className="fm-grid">
              <section>
                <FloodRegistryMap features={shown} selected={sel} onSelect={onSelect}
                                  label={t(`Bản đồ ${withShape} bài báo có ranh huyện ghi ngập`, `Map of ${withShape} articles with flooded district shapes`)} />
                {prov !== "all" && <p className="ws-hint">{t("Bài nêu nhiều tỉnh thì bản đồ tô cả các huyện trong bài, kể cả ở tỉnh khác — ranh gộp theo bài, chưa tách theo tỉnh.",
                                                             "Articles naming several provinces shade all their districts, including in other provinces — shapes are grouped per article, not split by province.")}</p>}
                <p className="pd-legend">{years.map((y) => <span key={y}><i className="pd-dot" style={{ background: yearColor(Number(y)) }} aria-hidden="true" />{y}</span>)}</p>
              </section>
              <section>
                {cards.length ? cards.map((cur) => (
                  <div key={String(cur.id)} className="fm-card" aria-live="polite">
                    <p className="dos-eyebrow">{cur.properties.publisher} · {vn(cur.properties.published)}</p>
                    <h2>{(cur.properties.districts ?? []).join(", ")}{cur.properties.provinces?.length ? ` — ${cur.properties.provinces.join(", ")}` : ""}</h2>
                    <p>{summary(cur)}</p>
                    {cur.properties.flood_from && <p className="ws-hint">{t(`Đợt ngập theo bài: ${vn(cur.properties.flood_from)} → ${vn(cur.properties.flood_to)}`, `Flood per article: ${vn(cur.properties.flood_from)} → ${vn(cur.properties.flood_to)}`)}</p>}
                    <a className="bat-btn ghost" href={cur.properties.url} target="_blank" rel="noopener noreferrer">{t("Mở bài báo gốc ↗", "Open the original article ↗")}</a>
                  </div>
                )) : <p className="doc-note">{t("Bấm một vùng trên bản đồ hoặc một dòng bên dưới để xem bài.", "Tap an area on the map or a row below to see the article.")}</p>}
                <h2>{t("Số bài theo năm", "Articles per year")}</h2>
                <ul className="sys-bars">
                  {byYear.map(([y, k]) => (
                    <li key={y}><span className="sys-bar-name">{y}</span><span className="sys-bar"><span style={{ width: `${(100 * k) / maxY}%`, background: yearColor(Number(y)) }} /></span><b>{k}</b></li>))}
                </ul>
              </section>
            </div>
            <h2>{t("Danh sách bài", "Article list")}</h2>
            <ul className="sys-list fm-list">
              {shown.map((f) => (
                <li key={String(f.id)} className={sel.includes(String(f.id)) ? "on" : ""}>
                  <button type="button" className="fm-row" onClick={() => setSel([String(f.id)])}>
                    <b>{vn(f.properties.published)} · {(f.properties.districts ?? []).join(", ")}{f.properties.provinces?.length ? `, ${f.properties.provinces.join(", ")}` : ""}</b>
                    <small>{f.properties.publisher} — {summary(f)}</small>
                  </button>
                </li>))}
            </ul>
            <p className="doc-note">{t("Sổ lũ là bằng chứng công khai từ báo chí, đã đối chiếu huyện và ngày — không phải bản đồ vùng ngập đo được, và không phủ hết mọi trận lũ. Ranh huyện là ranh cũ năm 2020 (trước sáp nhập). Cùng dữ liệu mở được trong QGIS/ArcGIS qua OGC API – Features.",
                                       "The flood log is public evidence from the press, checked for district and date — not a measured flood extent map, and it does not cover every flood. District boundaries are the 2020 ones (before mergers). The same data opens in QGIS/ArcGIS via OGC API – Features.")}{" "}
              <Link href="/nha-phat-trien">{t("Hướng dẫn →", "Guide →")}</Link></p>
          </>
        )}
      </main>
    </AppShell>
  );
}
