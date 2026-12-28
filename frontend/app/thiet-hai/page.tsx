"use client";
/**
 * BẰNG CHỨNG THIỆT HẠI THIÊN TAI — /thiet-hai?lat=…&lon=…[&start=…] (v1.50.0, luồng 4).
 * Chọn một đợt nước radar của thửa → hồ sơ ký Ed25519 gồm radar (đợt, số cảnh, % khung đo bị phủ, diện tích ước), mưa ERA5, cây
 * trồng trước–sau (Sentinel-2 NDVI), báo chí đúng huyện. Tải JSON đã ký, in; bên nhận (UBND xã, bảo hiểm) dán JSON để kiểm chữ ký.
 */
import AppShell from "@/components/AppShell";
import Link from "next/link";
import { useEffect, useState } from "react";
import { CloudRain, Download, FileCheck2, Leaf, Newspaper, Printer, ShieldCheck, Waves } from "lucide-react";
import { createDamageReport, getDamageEvents, getToken, verifyDamageReport, type DamageEvent, type DamageReport } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { dmy } from "@/lib/vnTime";
import FeatureHero, { Skeleton } from "@/components/FeatureHero";

export default function DamagePage() {
  const { t, lang } = useLang();
  const [plot, setPlot] = useState<{ lat: number; lon: number } | null>(null);
  const [events, setEvents] = useState<DamageEvent[] | null>(null);
  const [read, setRead] = useState(true);
  const [evErr, setEvErr] = useState(false);
  const [start, setStart] = useState("");
  const [area, setArea] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [rep, setRep] = useState<DamageReport | null>(null);
  const [vText, setVText] = useState("");
  const [vRes, setVRes] = useState<{ valid: boolean; message: string } | null>(null);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const lat = parseFloat(q.get("lat") ?? ""), lon = parseFloat(q.get("lon") ?? "");
    if (Number.isFinite(lat) && Number.isFinite(lon)) setPlot({ lat, lon });
    setStart(q.get("start") ?? "");
  }, []);
  useEffect(() => {
    if (!plot) return;
    let live = true;
    setEvErr(false);
    getDamageEvents(plot.lat, plot.lon).then((d) => {
      if (!live) return;
      setRead(d.read); setEvents(d.events);
      setStart((s) => s || d.events[0]?.start || "");
    }).catch(() => { if (live) { setEvErr(true); setEvents(null); } });     // lỗi tải ≠ "không có đợt" (rà mã PR #145)
    return () => { live = false; };
  }, [plot, lang]);

  async function build() {
    if (!plot) return;
    setBusy(true); setErr(null); setRep(null);
    try {
      const a = parseFloat(area.replace(",", "."));
      setRep(await createDamageReport(plot.lat, plot.lon, start || null, Number.isFinite(a) && a > 0 ? a : null));
    } catch (e) { setErr(e instanceof Error ? e.message : t("Không lập được hồ sơ.", "Couldn't build the report.")); }
    finally { setBusy(false); }
  }
  function download() {
    if (!rep) return;
    const b = new Blob([JSON.stringify(rep, null, 2)], { type: "application/json" });
    const u = URL.createObjectURL(b);
    const a = document.createElement("a");
    a.href = u; a.download = `ho-so-thiet-hai-${rep.event?.start ?? "dot"}.json`; a.click();
    setTimeout(() => URL.revokeObjectURL(u), 1000);
  }
  async function verify() {
    setVRes(null);
    try { setVRes(await verifyDamageReport(JSON.parse(vText))); }
    catch { setVRes({ valid: false, message: t("Không đọc được JSON — dán nguyên nội dung tệp hồ sơ.", "Couldn't parse the JSON — paste the whole report file.") }); }
  }

  return (
    <AppShell>
      <main className="pd-page th-page">
        <FeatureHero tone="gold" icon={<FileCheck2 />} eyebrow={t("Sau lũ, ngập", "After a flood")} title={t("Hồ sơ thiệt hại thiên tai", "Disaster damage report")}
          lede={t("Số đo độc lập cho ĐÚNG đợt lũ — radar vệ tinh, mưa, cây trồng trước–sau, báo chí — ký số để không sửa được. Tài liệu kèm theo khi xin hỗ trợ thiệt hại hoặc đòi bảo hiểm.",
                  "Independent measurements for THAT flood — satellite radar, rainfall, crops before/after, news — digitally signed so they can't be altered. A supporting document for aid or insurance claims.")}
          steps={[
            { title: t("Chọn đợt lũ", "Pick the flood"), text: t("Từ lịch sử nước radar của thửa", "From the plot's radar water history") },
            { title: t("Gom bằng chứng", "Gather evidence"), text: t("Radar · mưa ERA5 · NDVI · báo chí", "Radar · ERA5 rain · NDVI · news") },
            { title: t("Ký số & nộp", "Sign & submit"), text: t("Tải JSON đã ký, in, xã / bảo hiểm tự kiểm", "Download signed JSON, print, verifiable") },
          ]} />

        {!plot ? (
          <p className="ws-hint">{t("Mở trang này từ một thửa (nút “Hồ sơ thiệt hại” ở lịch sử nước).", "Open this page from a plot (the “Damage report” button in the water history).")} <Link href="/">{t("Chọn thửa", "Pick a plot")}</Link></p>
        ) : (
          <section className="th-form dx-card">
            <p className="dx-meta">{plot.lat.toFixed(5)}, {plot.lon.toFixed(5)} · <Link href={`/plot/${plot.lat.toFixed(5)},${plot.lon.toFixed(5)}`}>{t("Trang thửa", "Plot page")}</Link></p>
            {evErr ? <p className="bat-err" role="alert">{t("Chưa tải được danh sách đợt nước (máy chủ đang ngủ hoặc lỗi mạng) — thử lại sau.", "Couldn't load the water events (server asleep or network error) — try again later.")}</p>
              : events === null ? <Skeleton lines={2} label={t("Đang đọc các đợt nước…", "Reading water events…")} />
              : !read ? <p className="dx-txt">{t("Chưa đọc lịch sử nước radar của thửa này — mở trang thửa, đọc lịch sử nước (1–2 phút) rồi quay lại.", "The plot's radar water history isn't read yet — open the plot page, read it (1–2 min), then come back.")}</p>
              : events.length === 0 ? <p className="dx-txt">{t("Radar chưa ghi đợt nước nào ở thửa này.", "The radar recorded no water event on this plot.")}</p>
              : (
                <div className="th-row">
                  <label>{t("Đợt nước", "Water event")}
                    <select value={start} onChange={(e) => setStart(e.target.value)}>
                      {events.map((e) => <option key={e.start} value={e.start}>{dmy(e.start)} → {dmy(e.end)}{e.flag_pct != null ? ` · ${Math.round(e.flag_pct)}%` : ""}</option>)}
                    </select>
                  </label>
                  <label>{t("Diện tích thửa (ha, không bắt buộc)", "Plot area (ha, optional)")}
                    <input inputMode="decimal" value={area} onChange={(e) => setArea(e.target.value)} placeholder="0,5" />
                  </label>
                  {getToken()
                    ? <button type="button" className="bat-btn" disabled={busy} onClick={build}>{busy ? t("Đang gom bằng chứng…", "Gathering evidence…") : t("Lập hồ sơ ký số", "Build signed report")}</button>
                    : <Link className="bat-btn" href="/tai-khoan">{t("Đăng nhập để lập hồ sơ", "Sign in to build")}</Link>}
                </div>
              )}
            {err && <p className="bat-err" role="alert">{err}</p>}
          </section>
        )}

        {rep && rep.available === false && <p className="doc-note">{rep.message}</p>}
        {rep && rep.available && (
          <article className="th-rep">
            <p className="th-loc">{t("Thửa tại", "Plot at")} {rep.location?.lat}, {rep.location?.lon}{rep.area_ha ? ` · ${rep.area_ha} ha` : ""}
              {" · "}{t("đợt", "event")} {dmy(rep.event.start)} → {dmy(rep.event.end)}</p>
            <div className="th-grid">
              {/* v1.58.0 — số to + thanh thay đoạn chữ; chữ đầy đủ vẫn ở chú thích và trong tệp ký số */}
              <section className="dx-card"><h2><Waves size={17} aria-hidden="true" /> {t("Radar Sentinel-1", "Sentinel-1 radar")}</h2>
                <div className="th-nums">
                  <span><b>{rep.event.n_scenes}</b><small>{t("ảnh radar trong đợt", "radar scenes")}</small></span>
                  {rep.event.flag_pct != null && <span className="bad"><b>≥ {rep.event.flag_pct}%</b><small>{t("ô ~100 m quanh điểm thấy nước (tối thiểu)", "of the ~100 m frame seen wet (lower bound)")}</small></span>}
                  {rep.event.affected_ha != null && <span><b>{rep.event.affected_ha} ha</b><small>{t("ước diện tích ngập", "flooded area")}</small></span>}
                </div>
                <p className="dx-src">{rep.event.text}</p>
                {rep.blind_note && <p className="dx-src">{rep.blind_note}</p>}</section>
              <section className="dx-card"><h2><CloudRain size={17} aria-hidden="true" /> {t("Mưa ERA5", "ERA5 rainfall")}</h2>
                {rep.rain.available && rep.rain.total_mm != null ? (
                  <div className="th-nums">
                    <span className="water"><b>{Math.round(rep.rain.total_mm)} mm</b><small>{t("tổng mưa quanh đợt", "total around the event")}</small></span>
                    {rep.rain.max_mm != null && <span><b>{Math.round(rep.rain.max_mm)} mm</b><small>{t("ngày mưa lớn nhất", "wettest day")}</small></span>}
                  </div>) : null}
                <p className={rep.rain.available && rep.rain.total_mm != null ? "dx-src" : "dx-txt"}>{rep.rain.text}</p></section>
              <section className="dx-card th-crop"><h2><Leaf size={17} aria-hidden="true" /> {t("Cây trồng trước – sau", "Crops before / after")}</h2>
                {rep.crop.available && rep.crop.before != null && rep.crop.after != null ? (<>
                  <div className="th-ndvi">
                    <span><small>{t("trước", "before")}</small><i style={{ width: `${Math.max(2, Math.min(100, rep.crop.before * 100))}%` }} /><b>{rep.crop.before.toFixed(2)}</b></span>
                    <span className="after"><small>{t("sau", "after")}</small><i style={{ width: `${Math.max(2, Math.min(100, rep.crop.after * 100))}%` }} /><b>{rep.crop.after.toFixed(2)}</b></span>
                  </div>
                  {rep.crop.drop_pct != null && <p className={`th-drop${rep.crop.drop_pct >= 20 ? " bad" : ""}`}><b>{rep.crop.drop_pct > 0 ? `−${rep.crop.drop_pct}%` : t("không giảm", "no drop")}</b> {t("chỉ số cây xanh NDVI", "NDVI")}</p>}
                  {rep.crop.validation?.passed && rep.crop.drop_pct != null && (
                    <div className="th-ruler"><div role="img" aria-label={t(`Mức sụt ${rep.crop.drop_pct}%; điểm ngập thường sụt ${rep.crop.validation.median_drop_flooded}%, điểm không ngập ${rep.crop.validation.median_drop_dry}%`, `Drop ${rep.crop.drop_pct}%; flooded points typically ${rep.crop.validation.median_drop_flooded}%, dry ${rep.crop.validation.median_drop_dry}%`)}>
                      <div className="th-ruler-bar">
                        <em className="dry" style={{ left: `${Math.max(0, Math.min(100, rep.crop.validation.median_drop_dry))}%` }}>{t("không ngập", "dry")} {rep.crop.validation.median_drop_dry}%</em>
                        <em className="wet" style={{ left: `${Math.max(0, Math.min(100, rep.crop.validation.median_drop_flooded))}%` }}>{t("ngập", "flooded")} {rep.crop.validation.median_drop_flooded}%</em>
                        <i style={{ left: `${Math.max(0, Math.min(100, rep.crop.drop_pct))}%` }} />
                      </div></div>
                    </div>
                  )}
                </>) : null}
                {/* nguồn đo kiểm hiện cả khi không tính được % sụt; NGOÀI role="img" để trình đọc màn hình đọc được (rà mã PR #151) */}
                {rep.crop.validation && (rep.crop.validation.passed
                  ? <p className="dx-src th-valid">{t(`Đo độc lập trên ${rep.crop.validation.n_flooded + rep.crop.validation.n_dry} điểm ${rep.crop.validation.labels}: điểm ngập sụt trung vị ${rep.crop.validation.median_drop_flooded}%, không ngập ${rep.crop.validation.median_drop_dry}% (AUC ${rep.crop.validation.auc.toLocaleString("vi-VN")}).`,
                                                      `Independently measured on ${rep.crop.validation.n_flooded + rep.crop.validation.n_dry} points, ${rep.crop.validation.labels}: flooded median drop ${rep.crop.validation.median_drop_flooded}%, dry ${rep.crop.validation.median_drop_dry}% (AUC ${rep.crop.validation.auc}).`)}</p>
                  : <p className="dx-src th-valid bad">{t(`Đo trên ${rep.crop.validation.labels}: CHƯA chứng minh tách được ngập với thu hoạch (đọc được ${rep.crop.validation.read_pct ?? "—"}% điểm) — chỉ là bối cảnh.`,
                                                          `Measured on ${rep.crop.validation.labels}: NOT shown to separate flooding from harvest (${rep.crop.validation.read_pct ?? "—"}% readable) — context only.`)}</p>)}
                <p className={rep.crop.available ? "dx-src" : "dx-txt"}>{rep.crop.text}</p></section>
              <section className="dx-card"><h2><Newspaper size={17} aria-hidden="true" /> {t("Báo chí", "News")}</h2>
                {rep.press?.reports?.length ? <ul className="th-press">{rep.press.reports.map((r, i) => (
                  <li key={i}>{r.url ? <a href={r.url} target="_blank" rel="noopener noreferrer">{r.title}</a> : r.title} <small>{r.source} · {r.date ? dmy(r.date) : ""}</small></li>))}</ul>
                  : <p className="dx-txt">{t("Sổ lũ công khai chưa có bài nêu đúng khu vực trong đợt này.", "The public flood register has no article naming this area for this event.")}</p>}</section>
            </div>
            <section className="dx-card th-sig">
              <h2><ShieldCheck size={17} aria-hidden="true" /> {t("Ký số", "Signature")}</h2>
              <p className="dx-meta">Ed25519 · key {rep.key_id} · SHA-256 {rep.sha256?.slice(0, 16)}… · {rep.issued_at}</p>
              <p className="dx-src">{rep.limits}</p>
              <div className="dx-add">
                <button type="button" className="bat-btn" onClick={download}><Download size={15} aria-hidden="true" /> {t("Tải hồ sơ đã ký (JSON)", "Download signed report (JSON)")}</button>
                <button type="button" className="bat-btn ghost" onClick={() => window.print()}><Printer size={15} aria-hidden="true" /> {t("In", "Print")}</button>
              </div>
            </section>
          </article>
        )}

        <section className="dx-card th-verify">
          <h2><ShieldCheck size={17} aria-hidden="true" /> {t("Kiểm một hồ sơ nhận được", "Verify a report you received")}</h2>
          <p className="dx-txt">{t("Cho UBND xã, công ty bảo hiểm: dán nội dung tệp JSON — sửa bất kỳ con số nào là chữ ký hỏng.", "For communes and insurers: paste the JSON file — changing any number breaks the signature.")}</p>
          <textarea className="th-ta" rows={4} value={vText} onChange={(e) => setVText(e.target.value)} aria-label={t("Nội dung hồ sơ JSON", "Report JSON")} />
          <button type="button" className="bat-btn ghost" disabled={!vText.trim()} onClick={verify}>{t("Kiểm chữ ký", "Verify signature")}</button>
          {vRes && <p className={vRes.valid ? "gf-ok" : "bat-err"} role="status">{vRes.message}</p>}
        </section>
      </main>
    </AppShell>
  );
}
