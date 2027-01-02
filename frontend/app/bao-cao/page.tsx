"use client";

/**
 * BÁO CÁO THẨM ĐỊNH — bản in A4 (lưu PDF bằng nút In của trình duyệt) cho ngân hàng, bảo hiểm (6/12/2026).
 *   /bao-cao?lat=…&lon=…   một thửa — backend GET /api/report/plot (ghép dịch vụ đã kiểm định, mỗi số ghi nguồn)
 *   /bao-cao?batch=<mã>    một danh mục đã thẩm định (cần đăng nhập — danh mục là của tổ chức bạn)
 *   /bao-cao?mau=1         danh mục MẪU 8 thửa có thật (frontend/data/batch_sample.json) cho khách xem trước
 * Báo cáo KHÔNG ký số (bản ký số = Hồ sơ đất số); mã vân tay SHA-256 để đối chiếu bản in với bản trên web.
 */
import { useEffect, useState } from "react";
import BuyReportSection from "@/components/BuyReportSection";
import LegalCheck from "@/components/LegalCheck";
import { takeBuyReport, type BuyReport } from "@/lib/buyReport";
import Link from "next/link";
import { FileDown, MapPinned, FileSignature } from "lucide-react";
import AppShell from "@/components/AppShell";
import { ResultView, sortRows } from "@/components/BatchResult";
import { getBatch, getPlotReport, placeAt, type BatchRow, type BatchSummary, type PlotReport } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { dmy, vnStamp } from "@/lib/vnTime";
import { badgeBg, levelOf } from "@/lib/riskScale";
import batchSample from "@/data/batch_sample.json";

type Mode = { kind: "plot"; lat: number; lon: number; buy: boolean } | { kind: "batch"; id: string } | { kind: "sample" } | { kind: "none" };

function readMode(): Mode {
  const q = new URLSearchParams(window.location.search);
  const lat = Number(q.get("lat")), lon = Number(q.get("lon"));
  if (q.get("lat") && q.get("lon") && Number.isFinite(lat) && Number.isFinite(lon)) return { kind: "plot", lat, lon, buy: q.get("mua") === "1" };
  if (q.get("batch")) return { kind: "batch", id: q.get("batch")! };
  if (q.get("mau")) return { kind: "sample" };
  return { kind: "none" };
}

function when(iso: string, lang: string) {
  return vnStamp(iso, lang === "en");
}

export default function ReportPage() {
  const { t, lang } = useLang();
  const [mode, setMode] = useState<Mode | null>(null);
  const [plot, setPlot] = useState<PlotReport | null>(null);
  const [port, setPort] = useState<{ title: string; at: string; s: BatchSummary; rows: BatchRow[]; sample: boolean } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  // Báo cáo mua đất (?mua=1): kết quả kiểm tin rao chuyển từ trang thửa qua sessionStorage (lib/buyReport.ts)
  const [buy, setBuy] = useState<BuyReport | null>(null);

  useEffect(() => {
    const m = readMode();
    setMode(m);
    if (m.kind === "plot" && m.buy) setBuy(takeBuyReport(m.lat, m.lon));
  }, []);
  // Tiêu đề tab = tên tệp khi "Lưu thành PDF" (kiểm Chrome 24/12/2026). Đặt lại KHI BÁO CÁO ĐÃ VỀ: đặt lúc trang vừa gắn thì
  // Next ghi đè bằng tiêu đề của layout ngay sau đó (đo trên trang thật 1.35.1: vẫn hiện tiêu đề layout).
  useEffect(() => {
    if (mode?.kind === "plot" && plot) {
      document.title = `${buy ? t("Báo cáo mua đất", "Buyer's land report") : t("Báo cáo thẩm định thửa", "Plot appraisal report")} · TerraTwin`;
    } else if (port) {
      document.title = `${t("Báo cáo thẩm định danh mục", "Portfolio appraisal report")} · TerraTwin`;
    }
  }, [mode, buy, plot, port, t]);
  useEffect(() => {
    if (!mode) return;
    setErr(null); setPlot(null); setPort(null);
    if (mode.kind === "plot") getPlotReport(mode.lat, mode.lon).then(setPlot).catch((e) => setErr(e.message));
    if (mode.kind === "batch") {
      getBatch(mode.id).then((b) => {
        if (b.state !== "done" || !b.summary) throw new Error(t("Lượt thẩm định chưa xong.", "The appraisal has not finished."));
        setPort({ title: b.title || t("Danh mục", "Portfolio"), at: b.created_at ?? new Date().toISOString(), s: b.summary, rows: b.rows ?? [], sample: false });
      }).catch((e) => setErr(e.message));
    }
    if (mode.kind === "sample") {
      const d = (lang === "en" ? batchSample.en : batchSample.vi) as unknown as { rows: BatchRow[]; summary: BatchSummary };
      setPort({ title: t(`Danh mục mẫu — ${batchSample.plots} thửa có thật`, `Sample portfolio — ${batchSample.plots} real plots`),
                at: batchSample.computed_at, s: d.summary, rows: d.rows, sample: true });
    }
  }, [mode, lang, t]);

  return (
    <AppShell>
      <div className="dos">
        <main className="dos-wrap">
          <div className="dos-noprint rp-actions">
            <button className="bat-btn" onClick={() => window.print()} disabled={!plot && !port}>
              <FileDown size={15} aria-hidden="true" className="ui-ic" /> {t("Tải PDF / In báo cáo", "Download PDF / Print")}</button>
            {mode?.kind === "plot" && <>
              <Link prefetch={false} className="bat-btn ghost" href={`/plot/${mode.lat.toFixed(5)},${mode.lon.toFixed(5)}`}>
                <MapPinned size={15} aria-hidden="true" className="ui-ic" /> {t("Mở thửa trên bản đồ", "Open the plot on the map")}</Link>
              <Link prefetch={false} className="bat-btn ghost" href={`/plot/${mode.lat.toFixed(5)},${mode.lon.toFixed(5)}`}>
                <FileSignature size={15} aria-hidden="true" className="ui-ic" /> {t("Phát hành bản ký số (Hồ sơ đất số)", "Issue a signed version (Land Dossier)")}</Link>
              <Link prefetch={false} className="bat-btn ghost" href="/vay-von">{t("Dùng để vay vốn? Giấy tờ cần chuẩn bị →", "For a loan? Papers to prepare →")}</Link>
            </>}
          </div>
          {err && <p className="bat-err">{err}</p>}
          {mode?.kind === "none" && (
            <p className="doc-note">{t("Mở báo cáo từ một thửa (nút \"Báo cáo thẩm định\" trong khu thửa đất) hoặc từ kết quả Thẩm định hàng loạt. Xem trước: ",
                                       "Open a report from a plot (\"Appraisal report\" in the plot workspace) or from a Batch appraisal result. Preview: ")}
              <Link prefetch={false} href="/bao-cao?mau=1">{t("báo cáo danh mục mẫu", "sample portfolio report")}</Link>.</p>
          )}
          {mode?.kind === "plot" && !plot && !err && (
            <p className="doc-note">{t("Đang lập báo cáo — ghép số đo radar, địa hình, loại đất, mười năm hiểm hoạ… (thửa mới có thể mất tới 1–2 phút)",
                                       "Building the report — radar, terrain, land cover, ten years of hazards… (a new plot can take 1–2 minutes)")}</p>
          )}
          {plot && !plot.available && <p className="bat-err">{plot.message}</p>}
          {mode?.kind === "plot" && mode.buy && !buy && (
            <p className="doc-note">{t("Không thấy kết quả kiểm tin rao trong phiên này (mở báo cáo từ tab khác hoặc đã đóng trang) — báo cáo dưới đây chỉ có phần thẩm định thửa. Kiểm lại tin ở trang thửa rồi bấm \"In báo cáo mua đất\".",
                                       "No listing check found in this session (opened in another tab or the page was closed) — the report below has the plot appraisal only. Re-check the listing on the plot page, then press \"Print a buyer's report\".")}</p>
          )}
          {plot?.available && <PlotDoc r={plot} buy={buy} />}
          {/* v1.73.0 — báo cáo MUA ĐẤT có luôn bước quy hoạch & pháp lý (TerraTwin không có dữ liệu này) + câu hỏi để in mang theo */}
          {plot?.available && mode?.kind === "plot" && mode.buy && !buy?.areaPick && <LegalCheck lat={mode.lat} lon={mode.lon} />}
          {port && <PortfolioDoc p={port} />}
        </main>
      </div>
    </AppShell>
  );
}

function PlotDoc({ r, buy }: { r: PlotReport; buy: BuyReport | null }) {
  const { t, lang } = useLang();
  const a = r.appraisal, lv = levelOf(a.risk_level);
  // salinity_zone: None = NGOÀI vùng mặn (như trang So sánh), không phải "không lấy được".
  // số kiểu Việt (kiểm Chrome 15/12/2026: báo cáo in "0.1°", "54.4 km" giữa trang tiếng Việt)
  const fmt = (v: number | string | null, unit: string, key = "") => v == null ? (key === "salinity_zone" ? t("ngoài vùng", "outside") : t("không lấy được", "not available"))
    : typeof v === "number" ? `${v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { maximumFractionDigits: 1 })}${unit}` : v;
  const ann = r.water?.annual;
  // tên xã/phường + tỉnh (OpenStreetMap) trên đầu báo cáo — chỉ toạ độ thì cán bộ tín dụng không biết thửa ở đâu
  const [place, setPlace] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    placeAt(r.lat, r.lon).then((x) => { if (live && x.available && x.label) setPlace(x.label); }).catch(() => undefined);
    return () => { live = false; };
  }, [r.lat, r.lon]);
  return (
    <article className="dos-paper rp-paper">
      <div className="dos-head">
        <div>
          <p className="dos-eyebrow">{buy ? t("BÁO CÁO MUA ĐẤT · TERRATWIN", "BUYER'S LAND REPORT · TERRATWIN")
                                          : t("BÁO CÁO THẨM ĐỊNH THỬA ĐẤT · TERRATWIN", "PLOT APPRAISAL REPORT · TERRATWIN")}</p>
          <h1>{place ? place : <>{t("Thửa", "Plot")} {r.lat.toFixed(5)}, {r.lon.toFixed(5)}</>}</h1>
          {place && <p className="dos-meta">{t("Toạ độ", "Coordinates")} {r.lat.toFixed(5)}, {r.lon.toFixed(5)} · {t("tên nơi gần nhất theo OpenStreetMap", "nearest place name, OpenStreetMap")}</p>}
          <p className="dos-meta">{t("Lập lúc", "Generated")} {when(r.generated_at, lang)} · {t("Mã vân tay", "Fingerprint")} <code>{r.fingerprint.slice(0, 16)}</code></p>
        </div>
        {r.qr && (
          <figure className="dos-qr">
            <img src={r.qr} alt={t("Mã QR tới bản báo cáo trên web", "QR code to the web version of this report")} width={112} height={112} />
            <figcaption>{t("Quét để mở bản trên web", "Scan for the web version")}</figcaption>
          </figure>
        )}
      </div>

      {buy && <BuyReportSection b={buy} />}

      <section>
        <h2>{t("1 · Tóm tắt", "1 · Summary")}</h2>
        <div className="bat-tiles rp-tiles">
          <div><b>{a.land_label ?? "—"}</b><span>{t("loại đất (ESA WorldCover)", "land cover (ESA WorldCover)")}</span></div>
          <div><b><span className="bat-badge" style={{ background: badgeBg(lv.color), color: "#fff" }}>{lang === "en" ? lv.en : lv.vi}</span></b>
            <span>{t("mức rủi ro hiện tại", "current risk level")}{a.drivers.length ? ` · ${a.drivers.join(", ")}` : ""}</span></div>
          <div><b>{a.score ?? "—"}{a.grade ? ` · ${a.grade}` : ""}</b><span>{t("điểm 7 ngày tới (thời tiết sắp tới)", "score, next 7 days (coming weather)")}</span></div>
          <div><b>{ann ? `${ann.years_with_water}/${ann.years_observed}` : "—"}</b>
            <span>{ann ? t(`mùa lũ có nước phủ thửa (${ann.first_year}–${ann.last_year})`, `flood seasons with water on the plot (${ann.first_year}–${ann.last_year})`)
                       : t("chỉ số ngập đo thật: chưa tính được", "measured flood index: not available")}</span></div>
        </div>
        {a.error && <p className="bat-err">{a.error}</p>}
      </section>

      <section>
        <h2>{t("2 · Số đo chi tiết", "2 · Detailed measurements")}</h2>
        <div className="bat-table-wrap">
          <table className="bat-table rp-table">
            <thead><tr><th>{t("Tiêu chí", "Criterion")}</th><th>{t("Giá trị", "Value")}</th><th>{t("Nguồn", "Source")}</th></tr></thead>
            <tbody>
              {r.measurements.map((m) => (
                <tr key={m.key}><td>{m.label}</td><td><b>{fmt(m.value, m.unit, m.key)}</b></td><td><small>{m.source}</small></td></tr>
              ))}
              {/* lũ / sạt lở / hạn đã có ở hàng trên (cùng nguồn) — chỉ thêm hiểm hoạ chưa có, tên dịch sẵn */}
              {Object.entries(a.history_10y).filter(([k]) => !r.measurements.some((m) => m.key === `${k}_10y`)).map(([k, n]) => (
                <tr key={`h-${k}`}><td>{k === "wildfire" ? t("Đợt nguy cơ cháy vượt ngưỡng (10 năm)", "Fire-danger episodes over threshold (10 y)") : k}</td>
                  <td><b>{n}</b></td><td><small>ERA5</small></td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>{t("3 · Lịch sử nước radar Sentinel-1", "3 · Sentinel-1 radar water history")}</h2>
        {r.water ? (
          <>
            <p>{t(`${r.water.scenes ?? "?"} cảnh radar, từ ${r.water.first ? dmy(r.water.first) : "?"} đến ${r.water.last ? dmy(r.water.last) : "?"}.`,
                  `${r.water.scenes ?? "?"} radar scenes, ${r.water.first ? dmy(r.water.first, true) : "?"} to ${r.water.last ? dmy(r.water.last, true) : "?"}.`)}
              {ann && t(` Giữ nhịp này, 10 năm tới khả năng gặp ít nhất một năm có nước ${Math.round(ann.p_10y * 100)}% (khoảng tin cậy 95%: ${Math.round(ann.p_10y_ci95[0] * 100)}–${Math.round(ann.p_10y_ci95[1] * 100)}%).`,
                        ` At this rate, chance of at least one wet year in the next 10: ${Math.round(ann.p_10y * 100)}% (95% CI ${Math.round(ann.p_10y_ci95[0] * 100)}–${Math.round(ann.p_10y_ci95[1] * 100)}%).`)}</p>
            {r.water.events.length > 0 ? (
              <ul className="rp-events">
                {r.water.events.map((e, i) => (
                  <li key={i}>{dmy(e.start, lang === "en")}{e.end && e.end !== e.start ? ` → ${dmy(e.end, lang === "en")}` : ""} · {e.season === "in" ? t("trong mùa lũ", "flood season") : e.season === "out" ? t("ngoài mùa lũ (thường là nước tưới)", "out of season (usually irrigation)") : "—"}</li>
                ))}
              </ul>
            ) : <p className="doc-note">{t("Radar chưa thấy đợt nước nào phủ thửa — nhưng radar 6–12 ngày mới chụp một lần, chưa đủ để nói \"không bao giờ ngập\".",
                                           "Radar has seen no water event on the plot — but it revisits every 6–12 days, not enough to say \"never floods\".")}</p>}
          </>
        ) : <p className="doc-note">{t("Chưa đọc lịch sử nước radar cho thửa này. Mở thửa trên bản đồ (tab Hồ sơ) để đọc — thường 1–3 phút — rồi lập lại báo cáo.",
                                       "The radar water history has not been read for this plot yet. Open the plot on the map (Dossier tab) to read it — usually 1–3 minutes — then regenerate the report.")}</p>}
      </section>

      <section>
        <h2>{t("4 · Phương pháp và giới hạn", "4 · Method and limits")}</h2>
        <p>{r.method}</p>
        <ul className="rp-caveats">{r.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
        <p className="eu-src">{t("Mã vân tay SHA-256 của nội dung:", "SHA-256 fingerprint of the content:")} <code className="eu-hash">{r.fingerprint}</code></p>
      </section>
    </article>
  );
}

function PortfolioDoc({ p }: { p: { title: string; at: string; s: BatchSummary; rows: BatchRow[]; sample: boolean } }) {
  const { t, lang } = useLang();
  return (
    <article className="dos-paper rp-paper">
      <div className="dos-head">
        <div>
          <p className="dos-eyebrow">{t("BÁO CÁO THẨM ĐỊNH DANH MỤC · TERRATWIN", "PORTFOLIO APPRAISAL REPORT · TERRATWIN")}</p>
          <h1>{p.title}</h1>
          <p className="dos-meta">{t("Thẩm định lúc", "Appraised")} {when(p.at, lang)} · {p.s.n_ok} {t("thửa", "plots")}</p>
        </div>
      </div>
      {p.sample && (
        <p className="doc-note">{t("BÁO CÁO MẪU: 8 thửa mẫu mà trang Hôm nay canh mỗi ngày, chạy đúng bộ thẩm định của TerraTwin bằng dữ liệu thật. Không có diện tích thật nên cột diện tích để trống.",
                                   "SAMPLE REPORT: the 8 sample plots the Today page watches daily, run through TerraTwin's own appraisal with real data. No real areas, so the area column is empty.")}</p>
      )}
      <section>
        <ResultView s={p.s} rows={sortRows(p.rows)} />
      </section>
      <section>
        <h2>{t("Phương pháp và giới hạn", "Method and limits")}</h2>
        <ul className="rp-caveats">
          <li>{t("Mỗi thửa: loại đất thật (ESA WorldCover), mức rủi ro hiện tại từ dữ liệu thật, TerraScore 7 ngày tới, số đợt vượt ngưỡng 10 năm (ERA5).",
                 "Each plot: real land cover (ESA WorldCover), current risk from real data, TerraScore for the next 7 days, 10-year threshold episodes (ERA5).")}</li>
          <li>{t("Không chấm điểm tổng, không định giá, không xác nhận pháp lý thửa đất; \"Điểm 7 ngày tới\" là thời tiết sắp tới, không phải lịch sử.",
                 "No overall score, no valuation, no legal confirmation of the plots; \"Score, next 7 days\" is the coming weather, not history.")}</li>
          <li>{t("Báo cáo chi tiết từng thửa (lịch sử nước radar, cao độ, khoảng cách sông biển): mở \"Sổ tay\" ở từng dòng rồi \"Báo cáo thẩm định\".",
                 "Per-plot detail (radar water history, elevation, distance to rivers and the sea): open \"Passport\" on a row, then \"Appraisal report\".")}</li>
        </ul>
      </section>
    </article>
  );
}
