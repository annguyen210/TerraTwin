"use client";
/**
 * ĐI XEM ĐẤT — /di-xem?lat=…&lon=… (v1.48.0, luồng 2). Người mua đứng ngoài thực địa:
 *  · GPS liên tục → khoảng cách + mũi tên tới đúng mảnh đất (la bàn điện thoại xoay mũi tên), "đã tới / gần / còn xa / GPS chưa chắc".
 *  · Máy chủ (/api/site-brief): đường mặt trời NOAA (mọc/lặn hôm nay, hạ chí, đông chí, nắng chiều), tiện ích gần nhất (OSM),
 *    địa hình (DEM), nước radar (chỉ bộ đệm).
 *  · Nhật ký xem đất: ảnh + ghi chú gắn toạ độ lúc chụp, lưu TRONG MÁY (IndexedDB, chạy khi mất sóng), in thành báo cáo.
 */
import AppShell from "@/components/AppShell";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Camera, Compass, Footprints, MapPin, Navigation, Printer, Sun, Trash2, Waves, Mountain, School, ShoppingBasket, HeartPulse, Route } from "lucide-react";
import { getSiteBrief, type SiteBrief } from "@/lib/api";
import FeatureHero, { Skeleton } from "@/components/FeatureHero";
import { useLang } from "@/lib/i18n";
import { arrival, bearingDeg, compassName, distanceM } from "@/lib/sphere";
import { addEntry, deleteEntry, listEntries, type VisitEntry } from "@/lib/visitJournal";
import { downNote } from "@/lib/retry";
import { useServerPaused } from "@/lib/serverPaused";

type Fix = { lat: number; lon: number; acc: number; at: number };
const KIND_ICON = { road: Route, school: School, market: ShoppingBasket, health: HeartPulse } as const;

function fmtDist(m: number, en: boolean) {
  return m >= 1000 ? `${(m / 1000).toLocaleString(en ? "en-GB" : "vi-VN", { maximumFractionDigits: 1 })} km` : `${Math.round(m)} m`;
}

/** Vòng hướng nắng: tâm = mảnh đất; cung mọc→lặn hôm nay, vạch hạ chí / đông chí, mũi tên nắng chiều 15 giờ. */
function SunDial({ b }: { b: NonNullable<SiteBrief["sun"]> }) {
  const { t } = useLang();
  const p = (az: number, r: number) => {
    const a = ((az - 90) * Math.PI) / 180;
    return [100 + r * Math.cos(a), 100 + r * Math.sin(a)];
  };
  const arc = (from: number, to: number, r: number) => {
    const [x1, y1] = p(from, r), [x2, y2] = p(to, r);
    const sweep = ((to - from + 360) % 360) > 180 ? 1 : 0;
    return `M ${x1} ${y1} A ${r} ${r} 0 ${sweep} 1 ${x2} ${y2}`;
  };
  const day = b.today, jun = b.june, dec = b.december;
  const [px, py] = p(day.pm_az, 78);
  return (
    <svg viewBox="0 0 200 200" className="dx-dial" role="img"
         aria-label={t(`Mặt trời mọc hướng ${day.rise_az}°, lặn ${day.set_az}°`, `Sun rises at ${day.rise_az}°, sets at ${day.set_az}°`)}>
      <circle cx="100" cy="100" r="88" className="dx-ring" />
      <circle cx="100" cy="100" r="60" className="dx-ring faint" />
      {["B", "Đ", "N", "T"].map((l, i) => {
        const [x, y] = p(i * 90, 96);
        return <text key={l} x={x} y={y + 4} className="dx-cd">{t(l, ["N", "E", "S", "W"][i])}</text>;
      })}
      <path d={arc(jun.rise_az, jun.set_az, 74)} className="dx-arc jun" />
      <path d={arc(dec.rise_az, dec.set_az, 66)} className="dx-arc dec" />
      <path d={arc(day.rise_az, day.set_az, 82)} className="dx-arc day" />
      <line x1="100" y1="100" x2={px} y2={py} className="dx-pm" />
      <circle cx={px} cy={py} r="7" className="dx-sun" />
      <circle cx="100" cy="100" r="5" className="dx-me" />
    </svg>
  );
}

export default function SiteVisitPage() {
  const { t, lang } = useLang();
  const paused = useServerPaused();      // vẽ lại khi phát hiện máy chủ bị đình chỉ / hoạt động lại
  const en = lang === "en";
  const [plot, setPlot] = useState<{ lat: number; lon: number } | null>(null);
  const [fix, setFix] = useState<Fix | null>(null);
  const [gpsErr, setGpsErr] = useState<string | null>(null);
  const [heading, setHeading] = useState<number | null>(null);
  const [brief, setBrief] = useState<SiteBrief | null>(null);
  const [briefErr, setBriefErr] = useState(false);
  const [entries, setEntries] = useState<VisitEntry[]>([]);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const fileIn = useRef<HTMLInputElement>(null);
  const key = plot ? `${plot.lat.toFixed(5)},${plot.lon.toFixed(5)}` : "";

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const lat = parseFloat(q.get("lat") ?? ""), lon = parseFloat(q.get("lon") ?? "");
    if (Number.isFinite(lat) && Number.isFinite(lon)) setPlot({ lat, lon });
  }, []);

  // GPS liên tục (độ chính xác cao) — chỉ chạy trên trang này.
  useEffect(() => {
    if (!plot || !("geolocation" in navigator)) { if (plot) setGpsErr(t("Máy không có GPS.", "This device has no GPS.")); return; }
    const id = navigator.geolocation.watchPosition(
      (p) => { setFix({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, at: p.timestamp }); setGpsErr(null); },
      (e) => { setFix(null); setGpsErr(e.code === 1 ? t("Bạn chưa cho phép định vị — bật quyền vị trí cho trang này.", "Location permission denied — allow location for this page.")
                                    : t("Chưa lấy được vị trí — ra chỗ thoáng trời.", "No position yet — move to open sky.")); },
      { enableHighAccuracy: true, maximumAge: 2000, timeout: 20000 });
    return () => navigator.geolocation.clearWatch(id);
  }, [plot, t]);

  // La bàn điện thoại (Android: deviceorientationabsolute; iOS: webkitCompassHeading).
  useEffect(() => {
    const on = (e: DeviceOrientationEvent & { webkitCompassHeading?: number }) => {
      // màn hình xoay ngang thì "phía trên màn hình" lệch 90° so với trục máy (rà mã PR #143)
      const scr = (typeof screen !== "undefined" && screen.orientation?.angle) || 0;
      if (typeof e.webkitCompassHeading === "number") setHeading((e.webkitCompassHeading + scr) % 360);
      else if (e.absolute && typeof e.alpha === "number") setHeading((360 - e.alpha + scr) % 360);
    };
    window.addEventListener("deviceorientationabsolute", on as EventListener);
    window.addEventListener("deviceorientation", on as EventListener);
    return () => { window.removeEventListener("deviceorientationabsolute", on as EventListener); window.removeEventListener("deviceorientation", on as EventListener); };
  }, []);

  useEffect(() => {
    if (!plot) return;
    let live = true;
    setBrief(null); setBriefErr(false);
    getSiteBrief(plot.lat, plot.lon).then((b) => { if (live) setBrief(b); }).catch(() => { if (live) setBriefErr(true); });
    return () => { live = false; };
  }, [plot, lang]);

  const reload = useCallback(() => { if (key) listEntries(key).then(setEntries).catch(() => {}); }, [key]);
  useEffect(() => { reload(); }, [reload]);

  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 5000); return () => clearInterval(id); }, []);
  const nav = useMemo(() => {
    if (!plot || !fix) return null;
    const d = distanceM(fix.lat, fix.lon, plot.lat, plot.lon);
    const brg = bearingDeg(fix.lat, fix.lon, plot.lat, plot.lon);
    return { d, brg, state: arrival(d, fix.acc, Math.max(0, now - fix.at)) };
  }, [plot, fix, now]);

  async function askCompass() {
    const DOE = (window as unknown as { DeviceOrientationEvent?: { requestPermission?: () => Promise<string> } }).DeviceOrientationEvent;
    try { await DOE?.requestPermission?.(); } catch { /* iOS từ chối → giữ mũi tên theo hướng Bắc */ }
  }

  const [saveErr, setSaveErr] = useState<string | null>(null);
  async function savePhoto(f: File | null) {
    if (!key || !plot) return;
    setSaving(true); setSaveErr(null);
    try {
      await addEntry({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, plot: key, at: Date.now(),
        lat: fix?.lat ?? null, lon: fix?.lon ?? null, acc: fix?.acc ?? null, distM: nav ? Math.round(nav.d) : null, note: note.trim(), photo: f });
      setNote("");
      reload();
    } catch {
      setSaveErr(t("Không lưu được vào máy (bộ nhớ trình duyệt đầy hoặc bị chặn) — ảnh chưa được ghi, hãy chụp lại sau khi giải phóng bộ nhớ.",
                   "Couldn't save on this device (browser storage full or blocked) — the photo was not recorded; free up space and retake."));
    } finally { setSaving(false); }
  }

  if (!plot) {
    return (
      <AppShell><main className="pd-page dx-page">
        <h1><Footprints size={24} aria-hidden="true" className="ui-ic" /> {t("Đi xem đất", "Site visit")}</h1>
        <p className="ws-hint">{t("Mở trang này từ một thửa (nút “Đi xem đất”) để có toạ độ mảnh đất.", "Open this page from a plot (the “Site visit” button) to get the land's coordinates.")}</p>
        <Link className="bat-btn" href="/">{t("Chọn thửa", "Pick a plot")}</Link>
      </main></AppShell>
    );
  }

  const arrow = nav ? (nav.brg - (heading ?? 0) + 360) % 360 : 0;
  const stateTxt = !nav ? t("Đang chờ GPS…", "Waiting for GPS…")
    : nav.state === "here" ? t("Bạn đang đứng tại mảnh đất", "You are on the plot")
    : nav.state === "near" ? t("Sắp tới — mảnh đất ngay gần đây", "Almost there — the plot is close")
    : nav.state === "unsure" ? t(`GPS chưa chắc (±${Math.round(fix!.acc)} m) — đứng yên chỗ thoáng vài giây`, `GPS uncertain (±${Math.round(fix!.acc)} m) — stand still in open sky`)
    : t("Còn cách mảnh đất", "Still away from the plot");

  return (
    <AppShell>
      <main className="pd-page dx-page">
        <FeatureHero tone="water" icon={<Footprints />} eyebrow={t("Đứng tại mảnh đất", "On site")} title={t("Đi xem đất", "Site visit")}
          lede={t("Mũi tên dẫn tới đúng mảnh đất theo GPS, hướng nắng chiếu vào nhà, tiện ích quanh đất và mức nước lịch sử — cùng nhật ký ảnh có toạ độ để gửi người nhà.",
                  "An arrow guides you to the exact plot by GPS, plus sun direction, nearby amenities and historic water levels — with a geotagged photo journal to share with family.")}
          steps={[
            { title: t("Đi theo mũi tên", "Follow the arrow"), text: t("Khoảng cách + hướng tới thửa, xoay theo la bàn", "Distance + direction, turns with the compass") },
            { title: t("Xem tại chỗ", "Check on the spot"), text: t("Hướng nắng, đường, chợ, trường, nước", "Sun, roads, market, school, water") },
            { title: t("Chụp & lưu", "Capture & save"), text: t("Ảnh gắn toạ độ, in báo cáo buổi xem", "Geotagged photos, printable report") },
          ]}
          aside={<Link className="bat-btn ghost" href={`/plot/${plot.lat.toFixed(5)},${plot.lon.toFixed(5)}`}>{t("Mở trang thửa", "Open plot page")}</Link>} />

        <section className={`dx-nav ${nav?.state ?? "wait"}`}>
          <div className="dx-arrow" style={{ ["--r" as string]: `${arrow}deg` }} aria-hidden="true"><Navigation size={64} strokeWidth={1.6} /></div>
          <div>
            <p className="dx-state" aria-live="polite">{stateTxt}</p>
            {nav && <p className="dx-dist">{fmtDist(nav.d, en)}</p>}
            {nav && <p className="dx-sub">{t(`về phía ${compassName(nav.brg)} (${Math.round(nav.brg)}°)`, `to the ${compassName(nav.brg, true)} (${Math.round(nav.brg)}°)`)}
              {fix && ` · GPS ±${Math.round(fix.acc)} m`}{heading == null && ` · ${t("mũi tên theo hướng Bắc", "arrow relative to north")}`}</p>}
            {gpsErr && <p className="bat-err" role="alert">{gpsErr}</p>}
            {heading == null && <button type="button" className="bat-btn ghost dx-compass" onClick={askCompass}><Compass size={15} aria-hidden="true" /> {t("Bật la bàn", "Enable compass")}</button>}
          </div>
        </section>

        <div className="dx-grid">
          <section className="dx-card">
            <h2 title={brief?.sun?.method}><Sun size={17} aria-hidden="true" /> {t("Hướng nắng", "Sun path")}</h2>
            {brief?.sun ? (
              <div className="dx-sunwrap">
                <SunDial b={brief.sun} />
                <div>
                  <p className="dx-kv"><span>{t("Hôm nay", "Today")}</span><b>{brief.sun.today.rise} → {brief.sun.today.set}</b></p>
                  <p className="dx-kv"><span>{t("Hạ chí (21/6)", "June solstice")}</span><b>{brief.sun.june.rise} → {brief.sun.june.set}</b></p>
                  <p className="dx-kv"><span>{t("Đông chí (21/12)", "December solstice")}</span><b>{brief.sun.december.rise} → {brief.sun.december.set}</b></p>
                  <p className="dx-legend" title={brief.sun.afternoon}><i className="day" />{t("hôm nay", "today")} <i className="jun" />{t("hè", "summer")} <i className="dec" />{t("đông", "winter")} <i className="pm" />{t("nắng 15 giờ", "3 pm sun")}</p>
                </div>
              </div>
            ) : briefErr ? <p className="dx-txt">{t(`Chưa tải được — ${downNote("vi", paused)}.`, `Couldn't load — ${downNote("en", paused)}.`)}</p>
              : <Skeleton lines={4} label={t("Đang tính đường đi mặt trời…", "Computing the sun path…")} />}
          </section>

          <section className="dx-card">
            <h2 title={brief?.amenities?.note}><MapPin size={17} aria-hidden="true" /> {t("Quanh mảnh đất", "Around the plot")}</h2>
            {brief?.amenities ? (
              // v1.57.0 — thanh khoảng cách thay danh sách chữ: dài = xa, màu theo mức (≤ 1 km gần · ≤ 3 km vừa · xa hơn)
              <ul className="dx-amen dx-bars">{brief.amenities.items.map((a, i) => {
                const I = KIND_ICON[a.kind as keyof typeof KIND_ICON] ?? MapPin;
                const w = a.km != null ? Math.max(4, Math.min(100, (a.km / Math.max(1, brief.amenities!.radius_km)) * 100)) : 100;
                const lv = a.km == null ? "none" : a.km <= 1 ? "near" : a.km <= 3 ? "mid" : "far";
                return (
                  <li key={a.kind} className={`dx-bar ${lv}`} style={{ ["--w" as string]: `${w}%`, ["--i" as string]: i }} title={a.name || undefined}>
                    <I size={16} aria-hidden="true" /><span>{a.label}</span><b>{a.km != null ? fmtDist(a.km * 1000, en) : t("không thấy", "none")}</b><i aria-hidden="true" />
                  </li>
                );
              })}</ul>
            ) : brief ? <p className="dx-txt">{t("OpenStreetMap chưa trả lời — thử lại sau.", "OpenStreetMap didn't answer — try later.")}</p>
              : <Skeleton lines={4} label={t("Đang tìm tiện ích quanh đất…", "Finding nearby amenities…")} />}
          </section>

          <section className="dx-card">
            <h2><Waves size={17} aria-hidden="true" /> {t("Nước & địa hình", "Water & terrain")}</h2>
            {/* v1.57.0 — số to thay đoạn chữ: số đợt ngập radar + thước "thấp hơn bao nhiêu % vùng quanh" */}
            <div className="dx-stats">
              {brief?.water && (
                <div className={`dx-stat ${brief.water.read ? ((brief.water.n_events ?? 0) > 0 ? "bad" : "ok") : "na"}`} title={brief.water.text}>
                  <b>{brief.water.read ? (brief.water.n_events ?? 0) : "—"}</b>
                  <small>{brief.water.read ? t(`đợt ngập radar${brief.water.last ? ` · gần nhất ${brief.water.last.split("-").reverse().join("/")}` : ""}`,
                                               `radar flood events${brief.water.last ? ` · last ${brief.water.last}` : ""}`)
                                           : t("radar chưa đọc thửa này", "radar not read yet")}</small>
                </div>
              )}
              {brief?.terrain && (
                <div className="dx-stat" title={brief.terrain.meaning}>
                  <b><Mountain size={18} aria-hidden="true" /> {brief.terrain.elevation_m} m</b>
                  <div className="dx-gauge" role="img" aria-label={t(`Thấp hơn ${brief.terrain.lower_than_pct}% vùng quanh`, `Lower than ${brief.terrain.lower_than_pct}% of the area`)}>
                    <i style={{ left: `${100 - brief.terrain.lower_than_pct}%` }} />
                  </div>
                  <small>{t(`thấp hơn ${brief.terrain.lower_than_pct}% vùng quanh`, `lower than ${brief.terrain.lower_than_pct}% of the area`)}</small>
                </div>
              )}
            </div>
            {!brief && !briefErr && <Skeleton lines={3} label={t("Đang đọc nước và địa hình…", "Reading water and terrain…")} />}
          </section>
        </div>

        <section className="dx-card dx-journal">
          <h2 title={t("Lưu trong máy này, kể cả khi mất sóng", "Saved on this device, even offline")}><Camera size={17} aria-hidden="true" /> {t("Ảnh hiện trường có toạ độ", "Geotagged site photos")}</h2>
          <div className="dx-add">
            <input className="dx-note" value={note} maxLength={300} onChange={(e) => setNote(e.target.value)}
                   aria-label={t("Ghi chú cho nhật ký xem đất", "Note for the visit journal")}
                   placeholder={t("Ghi chú: mốc ranh, đường vào, hàng xóm nói gì…", "Note: boundary markers, access road, what neighbours said…")} />
            <input ref={fileIn} type="file" accept="image/*" capture="environment" hidden onChange={(e) => { savePhoto(e.target.files?.[0] ?? null); e.target.value = ""; }} />
            <button type="button" className="bat-btn" disabled={saving} onClick={() => fileIn.current?.click()}><Camera size={15} aria-hidden="true" /> {t("Chụp ảnh", "Take photo")}</button>
            <button type="button" className="bat-btn ghost" disabled={saving || !note.trim()} onClick={() => savePhoto(null)}>{t("Lưu ghi chú", "Save note")}</button>
            {entries.length > 0 && <button type="button" className="bat-btn ghost" onClick={() => window.print()}><Printer size={15} aria-hidden="true" /> {t("In báo cáo", "Print report")}</button>}
          </div>
          {saveErr && <p className="bat-err" role="alert">{saveErr}</p>}
          {entries.length > 0 && <ul className="dx-entries">{entries.map((e) => <Entry key={e.id} e={e} en={en} onDel={() => deleteEntry(e.id).then(reload)} />)}</ul>}
        </section>
      </main>
    </AppShell>
  );
}

function Entry({ e, en, onDel }: { e: VisitEntry; en: boolean; onDel: () => void }) {
  const { t } = useLang();
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!e.photo) return;
    const u = URL.createObjectURL(e.photo);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [e.photo]);
  const when = new Date(e.at).toLocaleString(en ? "en-GB" : "vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
  return (
    <li className="dx-entry">
      {url && <img src={url} alt={e.note || t("Ảnh xem đất", "Site photo")} />}
      <div>
        <p className="dx-meta">{when}{e.distM != null && ` · ${t("cách mảnh đất", "from plot")} ${e.distM} m`}{e.lat != null && ` · ${e.lat.toFixed(5)}, ${e.lon!.toFixed(5)} (±${Math.round(e.acc ?? 0)} m)`}</p>
        {e.note && <p className="dx-txt">{e.note}</p>}
      </div>
      <button type="button" className="dx-del" aria-label={t("Xoá mục", "Delete entry")} onClick={onDel}><Trash2 size={15} /></button>
    </li>
  );
}
