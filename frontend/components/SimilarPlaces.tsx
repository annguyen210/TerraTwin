"use client";

/**
 * ĐỢT E — NƠI GIỐNG THỬA NÀY (14/12/2026): phương pháp so sánh của thẩm định đất, bằng vectơ vệ tinh AlphaEarth 2025.
 * Giao thức đăng ký trước analog_v1 (commit 499ce2c). Hiện: bản đồ độ giống quanh thửa, 8 nơi giống nhất trong 1 098 điểm
 * đã đo radar (tìm chính xác) với SỐ ĐO nước phủ của từng nơi, 8 điểm đo gần nhất (cây KD) để đối chiếu "gần" với "giống".
 * Câu tổng hợp "X trong k nơi giống nhất từng có nước phủ" chỉ hiện khi bảng chấm ĐẠT — máy chủ quyết định (indicator).
 * Chỉ gọi API khi khối sắp hiện (lần đầu tải vài MB vectơ, tính một lượt hạn mức sàng lọc).
 */
import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { ScanSearch } from "lucide-react";
import { analogsNear, type Analogs, type AnalogPlace } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { publishFact } from "@/lib/plotFacts";
import { WATER, DRY } from "@/lib/analogColors";

const AnalogMap = dynamic(() => import("@/components/AnalogMap"), { ssr: false });

export default function SimilarPlaces({ lat, lon }: { lat: number; lon: number }) {
  const { t, lang } = useLang();
  const [r, setR] = useState<Analogs | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [view, setView] = useState<"local" | "national">("local");
  const [seen, setSeen] = useState(false);
  const box = useRef<HTMLElement>(null);
  const gen = useRef(0);
  const nf = (x: number, d = 0) => x.toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: d, minimumFractionDigits: d });

  async function run() {
    const my = ++gen.current;
    setBusy(true); setErr(null);
    try {
      const x = await analogsNear(lat, lon);
      if (my === gen.current) { setR(x); publishFact("analogs", lat, lon, { state: "ok", data: x }); }   // ô "Nơi giống" ở bảng điều khiển
    } catch (e) {
      if (my === gen.current) setErr((e as Error).message);
    } finally {
      if (my === gen.current) setBusy(false);
    }
  }

  useEffect(() => {                                            // chỉ gọi khi khối sắp hiện trên màn hình
    if (seen || !box.current) return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } },
                                        { rootMargin: "300px" });
    io.observe(box.current);
    return () => io.disconnect();
  }, [seen]);

  useEffect(() => {                                            // đổi thửa → bỏ kết quả cũ, chạy lại
    setR(null); setErr(null); setView("local");
    if (seen) run();
    return () => { gen.current++; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lat, lon, seen]);

  const table = (rows: AnalogPlace[], caption: string) => (
    <div className="pd-tablewrap" tabIndex={0} role="region" aria-label={caption}>
      <table className="mc-table an-table">
        <caption>{caption}</caption>
        <thead><tr>
          <th scope="col">#</th><th scope="col">{t("Nơi (huyện theo ranh 2020)", "Place (2020 district)")}</th><th scope="col">{t("Độ giống", "Similarity")}</th>
          <th scope="col">{t("Cách thửa", "Distance")}</th><th scope="col">{t("Radar 2017–2025: đợt nước phủ / số cảnh", "Radar 2017–2025: water events / scenes")}</th>
        </tr></thead>
        <tbody>{rows.map((p, i) => (
          <tr key={p.key}>
            <td>{i + 1}</td>
            <th scope="row"><a href={`/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`}>{p.district}, {p.province}</a></th>
            <td><span className="an-sim"><i style={{ width: `${Math.max(0, Math.min(1, p.similarity)) * 100}%` }} /></span>{nf(p.similarity * 100)} %</td>
            <td>{nf(p.km, p.km < 10 ? 1 : 0)} km</td>
            <td><i className="an-dot" style={{ background: p.water_seen ? WATER : DRY }} aria-hidden="true" />
              {p.water_seen ? t(`${p.n_events} đợt`, `${p.n_events} events`) : t("chưa thấy", "none seen")}
              <small> / {p.n_scenes}</small></td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );

  return (
    <section className="lc2 an" ref={box}>
      <div className="wh-head">
        <ScanSearch size={18} aria-hidden="true" />
        <h3>{t("Nơi giống thửa này", "Places like this plot")}</h3>
        <span className="wh-badge an-badge">{t("AI · so sánh", "AI · comparison")}</span>
      </div>
      {!r && (busy || !seen) && !err && (
        <div className="wh-start" aria-live="polite">
          <p>{t("Tìm trong 1 098 điểm ngẫu nhiên toàn quốc đã đo nước phủ bằng radar những nơi có vectơ vệ tinh AlphaEarth (cả năm 2025) giống thửa nhất — như cách thẩm định viên tìm 'tài sản so sánh'. Lần đầu ~10–20 giây.",
                "Searching 1,098 random nationwide points with radar-measured water history for the places whose AlphaEarth satellite vectors (whole of 2025) are closest to this plot — like an appraiser's comparables. ~10–20 s the first time.")}</p>
          {busy && <div className="wh-prog ind" role="progressbar" aria-label={t("Đang so vectơ AlphaEarth", "Comparing AlphaEarth vectors")}><span /></div>}
        </div>
      )}
      {!r && !busy && err && (
        <div className="wh-start">
          <p className="bat-err">{err}</p>
          <button className="bat-btn ghost" onClick={run}>{t("Thử lại", "Retry")}</button>
        </div>
      )}
      {r && !r.available && <p className="doc-note">{r.message}</p>}
      {r && r.available && (
        <>
          {r.indicator && <p className="wh-sum"><b>{r.indicator.sentence}</b></p>}
          <div className="an-tabs" role="group" aria-label={t("Khung bản đồ", "Map view")}>
            <button type="button" className={view === "local" ? "on" : ""} aria-pressed={view === "local"} onClick={() => setView("local")}>
              {t("Quanh thửa (±1,2 km)", "Around the plot (±1.2 km)")}</button>
            <button type="button" className={view === "national" ? "on" : ""} aria-pressed={view === "national"} onClick={() => setView("national")}>
              {t("Cả nước — 8 nơi giống nhất", "Nationwide — 8 most similar")}</button>
          </div>
          <AnalogMap lat={lat} lon={lon} local={r.local} places={r.national} view={view}
                     label={view === "local"
                       ? t("Bản đồ độ giống quanh thửa: càng đậm càng giống thửa", "Similarity around the plot: darker = more like the plot")
                       : t("Bản đồ 8 nơi giống thửa nhất trên cả nước", "Map of the 8 most similar places nationwide")} />
          {view === "local" && r.local && (
            <p className="an-legend">
              <span className="an-ramp" aria-hidden="true" />
              <span>{t(`Độ giống ${nf(r.local.scale[0] * 100)} % → 100 %. ${nf(r.local.share_ge_0_9 * 100)} % vùng quanh thửa rất giống thửa (≥ 90 %) — cùng kiểu lớp phủ và nhịp mùa vụ cả năm ${r.year}.`,
                         `Similarity ${nf(r.local.scale[0] * 100)} % → 100 %. ${nf(r.local.share_ge_0_9 * 100)} % of the surroundings are very similar (≥ 90 %) — same cover and seasonal rhythm through ${r.year}.`)}</span>
            </p>
          )}
          {view === "national" && (
            <p className="an-legend">
              <span><i className="an-dot" style={{ background: WATER }} aria-hidden="true" />{t("radar từng thấy nước phủ", "radar saw water")}</span>
              <span><i className="an-dot" style={{ background: DRY }} aria-hidden="true" />{t("chưa thấy", "none seen")}</span>
              <span><i className="an-dot an-plot" aria-hidden="true" />{t("thửa đang xem", "this plot")}</span>
            </p>
          )}
          {table(r.national, t(`8 nơi giống thửa nhất trong ${nf(r.n_corpus)} điểm đã đo radar (vectơ AlphaEarth ${r.year}, tìm chính xác)`,
                               `8 most similar of ${nf(r.n_corpus)} radar-measured points (AlphaEarth ${r.year} vectors, exact search)`))}
          <p className="an-more">
            <a href={`/kham-pha?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}`}>{t("Xem những nơi này trên bản đồ tương đồng đất — thửa thuộc nhóm đất nào, nhóm đó từng có nước bao nhiêu →",
                                                                             "See these places on the land similarity map — which land group the plot belongs to and how often that group had water →")}</a>
          </p>
          <details className="an-near">
            <summary>{t("Đối chiếu: 8 điểm đo GẦN thửa nhất (cây KD) — gần chưa chắc đã giống", "Compare: the 8 NEAREST measured points (k-d tree) — near is not always similar")}</summary>
            {table(r.nearest, t("8 điểm đo gần thửa nhất", "8 nearest measured points"))}
          </details>
          <p className="eu-src">{r.note} {r.attribution} <a href="/mo-hinh">{t("Thẻ mô hình", "Model card")}</a></p>
        </>
      )}
    </section>
  );
}
