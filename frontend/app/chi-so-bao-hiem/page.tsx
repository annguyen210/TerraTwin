"use client";

/**
 * CHỈ SỐ NGẬP VIỄN THÁM CHO BẢO HIỂM — /chi-so-bao-hiem?lat=&lon= (8/12/2026). Nghị định 346/2026/NĐ-CP (hiệu lực 20/10/2026)
 * thêm bảo hiểm nông nghiệp theo chỉ số viễn thám. Trang này thử ngược MỘT ngưỡng chi trả trên lịch sử radar Sentinel-1 từ
 * 2017 của đúng một thửa (backend services/flood_index.py): mấy năm sẽ phải chi, khoảng tin cậy 95%, mức chi kỳ vọng — và
 * nói thẳng khi chỉ số đang đo nước cho vào ruộng đầu vụ thay vì lũ (rủi ro cơ sở). Không phải tư vấn định phí.
 */
import { useEffect, useState } from "react";
import { Umbrella } from "lucide-react";
import AppShell from "@/components/AppShell";
import { indexBacktest, waterPoll, waterStart, waterStatus, type IndexBacktest, type IndexMode } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { dmy } from "@/lib/vnTime";
import IndexPortfolio from "@/components/IndexPortfolio";

// Ruộng lúa mẫu (= backend demo_plots.DEMO_PLOTS, hâm sẵn radar mỗi lượt cron): đo thật 8/12/2026 — mọi năm chạm ngưỡng trùng
// lần cho nước đầu vụ, đúng thứ khách bảo hiểm cần thấy trước khi thiết kế sản phẩm.
const SAMPLE = { lat: "10.29500", lon: "105.23000" };

// Chỉ số thứ hai — mưa ERA5 (9/12/2026): độc lập với radar; cho khách thấy hai chỉ số khớp nhau năm nào và tự chọn cách kết hợp.
const MODES: { v: IndexMode; vi: string; en: string }[] = [
  { v: "radar", vi: "Chỉ radar (nước phủ thửa)", en: "Radar only (water on plot)" },
  { v: "rain", vi: "Chỉ mưa (ERA5 tại điểm)", en: "Rainfall only (ERA5 at point)" },
  { v: "both", vi: "Cả hai cùng năm (ít chi sai hơn)", en: "Both in the same year (fewer false payouts)" },
  { v: "either", vi: "Một trong hai (ít bỏ sót hơn)", en: "Either one (fewer misses)" },
];

const COVERS = [{ v: "10", vi: "≥ 10% thửa", en: "≥ 10% of plot" }, { v: "25", vi: "≥ 25% thửa", en: "≥ 25% of plot" },
                { v: "50", vi: "≥ 50% thửa", en: "≥ 50% of plot" }];

// Rà mã 9/12/2026: parseFloat("10.29x") = 10.29 và "1e6".replace(/\D/g, "") = "16" — nhận đầu vào lỗi rồi tính trên số KHÁC số
// trên màn hình. Nay chỉ nhận đúng dạng số; sai thì báo.
const COORD = /^-?\d{1,3}(\.\d+)?$/;
const parseCoord = (s: string) => { const v = s.trim().replace(",", "."); return COORD.test(v) ? Number(v) : NaN; };
const parseMoney = (s: string): number | null | undefined => {      // null = để trống · undefined = sai dạng
  const v = s.trim();
  if (!v) return null;
  if (!/^\d[\d.,\s]*$/.test(v)) return undefined;
  const n = Number(v.replace(/[.,\s]/g, ""));
  return n > 0 ? n : undefined;
};
const parseMm = (s: string): number | null | undefined => {
  const v = s.trim().replace(",", ".");
  if (!v) return null;
  return /^\d+(\.\d+)?$/.test(v) && Number(v) >= 1 ? Number(v) : undefined;
};

export default function IndexPage() {
  const { t, lang } = useLang();
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [cover, setCover] = useState("50");
  const [minScenes, setMinScenes] = useState(1);
  const [months, setMonths] = useState<number[]>([]);
  // Tháng tự điền từ mùa lũ của thửa vừa chạy — đổi sang thửa khác thì bỏ, không thành lựa chọn tay (rà mã 9/12/2026)
  const [monthsAuto, setMonthsAuto] = useState(false);
  const [resFor, setResFor] = useState("");
  const [sum, setSum] = useState("");
  const [excludeCrop, setExcludeCrop] = useState(false);
  const [mode, setMode] = useState<IndexMode>("radar");
  const [rainMm, setRainMm] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [res, setRes] = useState<IndexBacktest | null>(null);
  const [enabled, setEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const a = q.get("lat"), b = q.get("lon");
    if (a && b) { setLat(a); setLon(b); }
    waterStatus().then((s) => setEnabled(s.enabled)).catch(() => setEnabled(null));
  }, []);

  const fmt = (v: number) => v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN");
  const pct = (v: number) => `${Math.round(v * 100)}%`;

  async function run(useMonths: number[] = months) {
    const la = parseCoord(lat), lo = parseCoord(lon);
    setRes(null);                       // không để kết quả của thửa trước nằm dưới ô nhập mới (rà mã 9/12/2026)
    if (!(la >= 8 && la <= 24 && lo >= 102 && lo <= 110)) {
      setErr(t("Toạ độ phải là số thập phân trong Việt Nam (vĩ độ 8–24, kinh độ 102–110), vd 10.29500.", "Coordinates must be decimal numbers within Vietnam (lat 8–24, lon 102–110), e.g. 10.29500."));
      return;
    }
    const money = parseMoney(sum), mm = parseMm(rainMm);
    if (money === undefined) { setErr(t("Số tiền bảo hiểm chỉ gồm chữ số (có thể có dấu chấm ngăn nghìn), vd 20.000.000.", "Sum insured must be digits (thousand separators allowed), e.g. 20,000,000.")); return; }
    if (mm === undefined) { setErr(t("Ngưỡng mưa là số mm ≥ 1, vd 100.", "Rainfall trigger must be a number of mm ≥ 1, e.g. 100.")); return; }
    setErr(null); setBusy(t("Đang thử ngược… (máy chủ có thể cần ~45 giây để thức)", "Backtesting… (the server may need ~45 s to wake)"));
    const opts = () => ({ cover, minScenes, months: useMonths, sumInsured: money, excludeCrop, mode, rainMm: mm });
    try {
      let r = await indexBacktest(la, lo, opts());
      if (!r.cached) {
        // Thửa chưa được đọc radar: chạy đúng luồng lịch sử nước (có hạn mức), xong thì thử ngược lại.
        const j = await waterStart(la, lo);
        let id = j.state === "done" ? null : j.job_id ?? null;
        while (id) {
          await new Promise((ok) => setTimeout(ok, 4000));
          const s = await waterPoll(id);
          if (s.state === "error") throw new Error(s.message || t("Đọc radar lỗi — thử lại sau.", "Radar read failed — try again later."));
          // Xong mà radar không dựng được lịch sử (quá ít cảnh) → nói lý do, không im lặng (rà mã 9/12/2026)
          if (s.state === "done" && s.result && s.result.available === false)
            throw new Error(s.result.message || t("Radar không dựng được lịch sử nước cho thửa này.", "Radar could not build a water history for this plot."));
          if (s.state === "done") id = null;
          else setBusy(s.progress ? t(`Đang đọc ảnh radar của thửa: ${s.progress.done}/${s.progress.total} cảnh (lần đầu mất vài phút)…`,
                                      `Reading the plot's radar images: ${s.progress.done}/${s.progress.total} (a few minutes the first time)…`)
                                  : t("Đang xếp hàng đọc ảnh radar…", "Queued to read radar images…"));
        }
        r = await indexBacktest(la, lo, opts());
        if (!r.cached) throw new Error(t("Đã đọc radar nhưng máy chủ chưa lưu kết quả — thử lại sau ít phút.", "Radar was read but the result is not stored yet — try again in a few minutes."));
      }
      if (r.ok && (r.mode ?? "radar") !== mode)
        throw new Error(t("Máy chủ chưa cập nhật bản có chỉ số mưa — thử lại sau ít phút.", "The server has not been updated with the rainfall index yet — try again in a few minutes."));
      setRes(r);
      setResFor(`${la}, ${lo}`);
      if (r.trigger && useMonths.length === 0) { setMonths(r.trigger.months); setMonthsAuto(true); }
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const toggleMonth = (m: number) => {
    setMonthsAuto(false);
    setMonths((cur) => (cur.includes(m) ? cur.filter((x) => x !== m) : [...cur, m].sort((a, b) => a - b)));
  };
  const setCoord = (which: "lat" | "lon", v: string) => {
    if (which === "lat") setLat(v); else setLon(v);
    if (monthsAuto) { setMonths([]); setMonthsAuto(false); }
  };

  return (
    <AppShell>
      <main className="doc-body">
        <p className="eu-eyebrow">{t("BẢO HIỂM CHỈ SỐ VIỄN THÁM · THỬ NGƯỢC TRÊN ẢNH RADAR THẬT", "REMOTE-SENSING INDEX INSURANCE · BACKTEST ON REAL RADAR")}</p>
        <h1><Umbrella size={22} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Chỉ số ngập cho từng thửa", "A flood index for each plot")}</h1>
        <p className="doc-lede">{t("Nghị định 346/2026/NĐ-CP (hiệu lực 20/10/2026) cho phép bảo hiểm nông nghiệp theo chỉ số viễn thám: chi trả khi chỉ số vượt ngưỡng, không chờ giám định. Chọn một ngưỡng — TerraTwin đếm trên ảnh radar Sentinel-1 từ 2017 của đúng thửa đó xem bao nhiêu năm sẽ phải chi trả.",
          "Decree 346/2026 (in force 20 Oct 2026) allows agricultural insurance on remote-sensing indices: pay when the index crosses a threshold, no loss adjustment. Pick a threshold — TerraTwin counts on the plot's own Sentinel-1 radar images since 2017 how many years would have paid out.")}</p>
        {/* kiểm 14/12/2026: trước đây nhắc nghị định mà không kèm nguồn — nay dẫn hai bài báo đã đọc (ký 5/9/2026, sửa NĐ 58/2018) */}
        <p className="doc-note">{t("Nguồn về Nghị định 346/2026/NĐ-CP (sửa Nghị định 58/2018 về bảo hiểm nông nghiệp): ", "Sources on Decree 346/2026/ND-CP (amending Decree 58/2018 on agricultural insurance): ")}
          <a href="https://vneconomy.vn/tang-muc-ho-tro-phi-bao-hiem-nong-nghiep-toi-95.htm" target="_blank" rel="noopener noreferrer">VnEconomy</a>{t(" — hiệu lực 20/10/2026, hỗ trợ phí tới 95%; ", " — in force 20 Oct 2026, premium support up to 95%; ")}
          <a href="https://www.vietnamplus.vn/thao-go-diem-nghen-de-bao-hiem-nong-nghiep-tro-thanh-cong-cu-quan-tri-rui-ro-post1137999.vnp" target="_blank" rel="noopener noreferrer">VietnamPlus</a>{t(" — chỉ số thời tiết và chỉ số viễn thám.", " — weather and remote-sensing indices.")}</p>
        {enabled === false && <p className="bat-err">{t("Lịch sử nước radar chưa bật trên máy chủ này.", "Radar water history is not enabled on this server.")}</p>}

        <section className="bat-card">
          <h2>{t("Thửa và ngưỡng chi trả", "Plot and trigger")}</h2>
          {/* khoá ô nhập khi đang chạy — kết quả luôn ứng với đúng toạ độ đã gửi (rà mã 9/12/2026) */}
          <fieldset className="idx-form" disabled={!!busy}>
          <div className="eu-fields">
            <label>{t("Vĩ độ", "Latitude")}<input className="bat-input" inputMode="decimal" value={lat} onChange={(e) => setCoord("lat", e.target.value)} placeholder="10.29500" /></label>
            <label>{t("Kinh độ", "Longitude")}<input className="bat-input" inputMode="decimal" value={lon} onChange={(e) => setCoord("lon", e.target.value)} placeholder="105.23000" /></label>
            <label>{t("Mức nước phủ tối thiểu", "Minimum water cover")}
              <select className="bat-input" value={cover} onChange={(e) => setCover(e.target.value)}>
                {COVERS.map((c) => <option key={c.v} value={c.v}>{lang === "en" ? c.en : c.vi}</option>)}</select></label>
            {/* Đếm SỐ LẦN radar thấy nước trong đợt, không đo được số ngày ngập liên tục (rà mã 9/12/2026: trước ghi "≈ n×6–12 ngày") */}
            <label>{t("Số lần radar thấy nước trong đợt (tối thiểu)", "Minimum radar detections in the event")}
              <select className="bat-input" value={minScenes} onChange={(e) => setMinScenes(Number(e.target.value))}>
                {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n === 1 ? t("1 lần (bất kỳ)", "1 (any)") : t(`${n} lần`, `${n}`)}</option>)}</select></label>
            <label>{t("Chỉ số dùng để chi trả", "Index used for payout")}
              <select className="bat-input" value={mode} onChange={(e) => setMode(e.target.value as IndexMode)}>
                {MODES.map((m) => <option key={m.v} value={m.v}>{lang === "en" ? m.en : m.vi}</option>)}</select></label>
            <label>{t("Ngưỡng mưa 3 ngày (mm, để trống = mức ~5 năm mới vượt một lần)", "3-day rainfall trigger (mm, empty = ~1-in-5-year level)")}
              <input className="bat-input" inputMode="decimal" value={rainMm} onChange={(e) => setRainMm(e.target.value)} placeholder="100" /></label>
            <label>{t("Số tiền bảo hiểm mỗi thửa (đồng, tuỳ chọn)", "Sum insured per plot (VND, optional)")}
              <input className="bat-input" inputMode="numeric" value={sum} onChange={(e) => setSum(e.target.value)} placeholder="20.000.000" /></label>
          </div>
          <fieldset className="idx-months">
            <legend>{t("Các tháng được bảo hiểm (để trống = mùa lũ của chính điểm)", "Insured months (empty = the point's own flood season)")}</legend>
            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
              <label key={m}><input type="checkbox" checked={months.includes(m)} onChange={() => toggleMonth(m)} /> {t(`T${m}`, `M${m}`)}</label>
            ))}
          </fieldset>
          <label className="idx-check"><input type="checkbox" checked={excludeCrop} onChange={(e) => setExcludeCrop(e.target.checked)} />
            {t(" Bỏ đợt nước trùng lần cho nước đầu vụ (ruộng lúa)", " Exclude water events that coincide with season-start field flooding (rice)")}</label>
          </fieldset>
          <div className="bat-row">
            {(lat !== SAMPLE.lat || lon !== SAMPLE.lon) && (
              <button className="bat-btn ghost" disabled={!!busy} onClick={() => { setLat(SAMPLE.lat); setLon(SAMPLE.lon); setMonths([]); setMonthsAuto(false); setRes(null); }}>
                {t("Dùng ruộng lúa mẫu (Thoại Sơn, An Giang)", "Use the sample rice field (Thoai Son, An Giang)")}</button>
            )}
            <button className="bat-btn" onClick={() => run()} disabled={!!busy || enabled === false}>{busy ? t("Đang chạy…", "Running…") : t("Thử ngược ngưỡng này", "Backtest this trigger")}</button>
            {months.length > 0 && !monthsAuto && <button className="bat-btn ghost" onClick={() => { setMonths([]); run([]); }} disabled={!!busy}>{t("Dùng mùa lũ của điểm", "Use the point's flood season")}</button>}
          </div>
          {busy && <p className="ws-hint" role="status">{busy}</p>}
          {err && <p className="bat-err">{err}</p>}
        </section>

        {res && res.cached && res.ok === false && <p className="bat-err">{res.message}</p>}
        {res && res.ok && res.rows && (
          <section className="bat-card" aria-live="polite">
            <h2>{t(`Kết quả cho ${resFor}: ${res.years_triggered}/${res.years_observed} ${res.season_wraps ? "mùa" : "năm"} chi trả`, `Result for ${resFor}: ${res.years_triggered}/${res.years_observed} ${res.season_wraps ? "seasons" : "years"} pay out`)}</h2>
            {/* "0 năm" sau khi bỏ đợt trùng đầu vụ KHÔNG có nghĩa là ít ngập — nói TRƯỚC các ô số */}
            {res.exclusion_note && <p className="wh-surface" role="alert"><b>{t("Đọc trước khi dùng con số:", "Read before using the numbers:")}</b> {res.exclusion_note}</p>}
            <div className="bat-tiles rp-tiles">
              <div><b>{pct(res.freq!)}</b><span>{t(`số năm chạm ngưỡng (khoảng tin cậy 95%: ${pct(res.freq_ci95![0])}–${pct(res.freq_ci95![1])})`, `of years triggered (95% CI ${pct(res.freq_ci95![0])}–${pct(res.freq_ci95![1])})`)}</span></div>
              <div><b>{res.return_period_years ? t(`${res.return_period_years} năm`, `${res.return_period_years} yrs`) : "—"}</b><span>{t("trung bình bao lâu chạm ngưỡng một lần", "average years between triggers")}</span></div>
              {res.expected_payout_per_year != null && (
                <div><b>{fmt(res.expected_payout_per_year)} đ</b><span>{t(`chi trả kỳ vọng mỗi năm (phí thuần, khoảng ${fmt(res.expected_payout_ci95![0])}–${fmt(res.expected_payout_ci95![1])} đ)`, `expected payout per year (pure premium, ${fmt(res.expected_payout_ci95![0])}–${fmt(res.expected_payout_ci95![1])} VND)`)}</span></div>
              )}
              <div><b>{t(`T${res.trigger!.months.join(", T")}`, `M${res.trigger!.months.join(", M")}`)}</b><span>{res.radar_available === false
                ? t(`các tháng bảo hiểm · số liệu mưa ${dmy(res.first)} → ${dmy(res.last)}`, `insured months · rainfall ${dmy(res.first, true)} → ${dmy(res.last, true)}`)
                : t(`các tháng bảo hiểm · radar ${dmy(res.first)} → ${dmy(res.last)}`, `insured months · radar ${dmy(res.first, true)} → ${dmy(res.last, true)}`)}</span></div>
            </div>
            {res.crop_warning && <p className="wh-surface" role="alert"><b>{t("Cảnh báo rủi ro cơ sở:", "Basis-risk warning:")}</b> {res.crop_warning}</p>}
            {res.irrigation_warning && <p className="wh-surface" role="note">{res.irrigation_warning}</p>}
            {res.exclude_crop_starts && !!res.events_excluded_crop_start && !res.exclusion_note && (
              <p className="ws-hint">{t(`Đã bỏ ${res.events_excluded_crop_start} đợt trùng lần cho nước đầu vụ.`, `${res.events_excluded_crop_start} event(s) coinciding with season-start flooding excluded.`)}</p>
            )}
            <table className="wh-rice-tbl">
              <caption className="sr-only">{t("Từng năm: có chạm ngưỡng không", "Each year: triggered or not")}</caption>
              <thead><tr><th scope="col">{t("Năm", "Year")}</th><th scope="col">{t("Chi trả", "Pays out")}</th>{res.radar_available !== false && <th scope="col">{t("Radar: đợt nước", "Radar: water event")}</th>}
                {res.rain && <th scope="col">{t(`Mưa 3 ngày lớn nhất (ngưỡng ${res.rain.threshold_mm} mm)`, `Max 3-day rain (trigger ${res.rain.threshold_mm} mm)`)}</th>}</tr></thead>
              <tbody>{res.rows.map((r) => (
                <tr key={r.year}>
                  <th scope="row">{r.label ?? r.year}</th>
                  <td>{r.triggered ? t("Có", "Yes") : t("Không", "No")}</td>
                  {res.radar_available !== false && <td>{r.event ? <>{dmy(r.event.start, lang === "en")}{r.event.end !== r.event.start ? ` → ${dmy(r.event.end, lang === "en")}` : ""} · {t(`phủ ${r.event.cover}`, `${r.event.cover} cover`)} · {t(`${r.event.n_scenes} lần chụp`, `${r.event.n_scenes} pass(es)`)}
                    {r.event.crop_start && <small> · {t("trùng lần cho nước đầu vụ", "on season-start flooding")}</small>}</> : "—"}</td>}
                  {res.rain && <td>{r.rain ? <>{fmt(r.rain.max3_mm)} mm · {dmy(r.rain.date, lang === "en")}{r.rain.triggered && <b> · {t("vượt", "over")}</b>}</> : "—"}</td>}
                </tr>))}</tbody>
            </table>
            {res.rain && (
              <p className="ws-hint">
                <b>{res.rain.agreement ? t("Hai chỉ số khớp nhau:", "Agreement between the two indices:") : t("Chỉ số mưa:", "Rainfall index:")}</b>{" "}
                {res.rain.agreement ? t(`cả hai ${res.rain.agreement.both} năm · chỉ radar ${res.rain.agreement.radar_only} · chỉ mưa ${res.rain.agreement.rain_only} · không cái nào ${res.rain.agreement.neither}`,
                   `both ${res.rain.agreement.both} yrs · radar only ${res.rain.agreement.radar_only} · rain only ${res.rain.agreement.rain_only} · neither ${res.rain.agreement.neither}`)
                  : t("chưa có radar để so — chỉ số mưa đứng một mình", "no radar to compare yet — rainfall index on its own")}
                {res.rain.auto && t(` · ngưỡng mưa tự đặt ${res.rain.threshold_mm} mm (~5 năm vượt một lần, ERA5 2016–2025)`, ` · auto rain trigger ${res.rain.threshold_mm} mm (~1-in-5-year, ERA5 2016–2025)`)}
                <br /><small>{res.rain.note} {res.rain.source}.{res.rain.in_sample_note ? ` ${res.rain.in_sample_note}` : ""}</small>
              </p>
            )}
            <p className="doc-note">{res.basis_risk}</p>
            <p className="doc-note">{res.note}</p>
          </section>
        )}

        {/* 10/12/2026 — cùng ngưỡng cho cả danh mục: năm tệ nhất, chi trả kỳ vọng (months rỗng = mùa lũ của từng thửa) */}
        <IndexPortfolio cover={cover} minScenes={minScenes} months={monthsAuto ? [] : months} mode={mode}
                        sumInsured={parseMoney(sum)} excludeCrop={excludeCrop} />
        <section className="bat-card">
          <h2>{t("Cách đếm", "How it counts")}</h2>
          <ul>
            <li>{t("Dùng đúng các đợt nước mà lịch sử radar của thửa đã phát hiện (bộ dò đã qua cổng kiểm chứng: lũ Huế 10/2020, miền Trung 10/2025; so bản đồ ngập UNOSAT 10 trận bắt 60/80 điểm ngập, 0/73 điểm khô báo nhầm).",
                   "Uses exactly the water events the plot's radar history detected (detector passed its verification gate; against UNOSAT flood maps for 10 events: 60/80 flooded points caught, 0/73 dry points false).")}</li>
            <li>{t("Một năm chạm ngưỡng khi có đợt bắt đầu trong tháng bảo hiểm, đạt mức phủ và số lần chụp tối thiểu. Chỉ đếm năm radar phủ đủ mọi tháng bảo hiểm.",
                   "A year triggers when an event starts in an insured month and meets both the cover and the minimum passes. Only years with radar over every insured month count.")}</li>
            <li>{t("Ở ruộng lúa, lần cho nước đầu vụ cũng là “nước phủ”: mỗi năm chạm ngưỡng được đối chiếu với lịch vụ đo bằng radar, và có thể bỏ hẳn các đợt trùng.",
                   "On rice fields, season-start flooding also reads as “water cover”: each triggered year is checked against the radar crop calendar, and coinciding events can be excluded.")}</li>
            <li>{t("Chỉ số thứ hai — mưa: tổng mưa 3 ngày lớn nhất trong tháng bảo hiểm (ERA5 tại điểm). Đặt cạnh radar để thấy năm nào hai nguồn cùng báo; chọn “cả hai cùng năm” để bớt chi sai, “một trong hai” để bớt bỏ sót. Mưa không dùng để kết luận đợt nước nào là lũ.",
                   "Second index — rainfall: the largest 3-day total in the insured months (ERA5 at the point). Shown next to radar so you see which years both sources agree; pick “both” to cut false payouts, “either” to cut misses. Rainfall is not used to decide which water event was a flood.")}</li>
          </ul>
        </section>
      </main>
    </AppShell>
  );
}
