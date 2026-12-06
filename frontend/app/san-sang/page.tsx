"use client";

/**
 * GÓI SẴN SÀNG THIÊN TAI — dùng khi MẤT SÓNG (6/12/2026, chủ dự án: người vùng cao, chỉ có điện thoại, hay mất sóng).
 * Lúc còn sóng: tải gói vài KB cho nơi ở (GPS) hoặc một thửa (?lat&lon) → cất trên máy (lib/readyPack.ts). Mất mạng: trang
 * offline của ứng dụng (public/offline.html) tự hiện gói. Nói thẳng giới hạn: mất sóng hoàn toàn thì KHÔNG nhận được cảnh báo
 * mới — gói chỉ giúp biết trước chỗ đất cao, dấu hiệu nguy hiểm, số khẩn cấp và nguy cơ đọc lần cuối (kèm giờ đọc).
 */
import { useEffect, useState } from "react";
import { LifeBuoy, LocateFixed, Download, Trash2 } from "lucide-react";
import AppShell from "@/components/AppShell";
import { getReadyPack, type ReadyPack } from "@/lib/api";
import { loadPacks, removePack, savePack, type SavedPack } from "@/lib/readyPack";
import { useLang } from "@/lib/i18n";
import { badgeBg, levelOf } from "@/lib/riskScale";

export default function ReadyPackPage() {
  const { t, lang } = useLang();
  const [lat, setLat] = useState(""); const [lon, setLon] = useState(""); const [name, setName] = useState("");
  const [packs, setPacks] = useState<SavedPack[]>([]);
  const [busy, setBusy] = useState<"" | "gps" | "pack">("");
  const [err, setErr] = useState<string | null>(null);
  const [online, setOnline] = useState(true);

  useEffect(() => {
    setPacks(loadPacks());
    const q = new URLSearchParams(window.location.search);
    if (q.get("lat") && q.get("lon")) { setLat(q.get("lat")!); setLon(q.get("lon")!); }
    const on = () => setOnline(navigator.onLine);
    on(); window.addEventListener("online", on); window.addEventListener("offline", on);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", on); };
  }, []);

  function useGps() {
    setErr(null);
    if (!navigator.geolocation) { setErr(t("Điện thoại này không cho lấy vị trí.", "This device cannot provide a location.")); return; }
    setBusy("gps");
    navigator.geolocation.getCurrentPosition(
      (p) => { setLat(p.coords.latitude.toFixed(5)); setLon(p.coords.longitude.toFixed(5)); setBusy(""); },
      () => { setErr(t("Không lấy được vị trí — bật định vị rồi thử lại, hoặc gõ toạ độ.", "Could not get the location — turn on location or type coordinates.")); setBusy(""); },
      { enableHighAccuracy: true, timeout: 20000 });
  }

  async function download() {
    const a = Number(lat), b = Number(lon);
    if (!Number.isFinite(a) || !Number.isFinite(b)) { setErr(t("Cần vĩ độ, kinh độ hợp lệ.", "Valid latitude and longitude are needed.")); return; }
    setBusy("pack"); setErr(null);
    try {
      const p = await getReadyPack(a, b);
      if (!p.available) throw new Error(p.message || t("Nơi này ngoài phạm vi phục vụ.", "This place is out of the service area."));
      setPacks(savePack(name, p));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(""); }
  }

  return (
    <AppShell>
      <main className="doc-body rp2-wrap">
        <p className="eu-eyebrow">{t("DÙNG KHI MẤT SÓNG · SẠT LỞ · LŨ QUÉT", "FOR NO-SIGNAL AREAS · LANDSLIDES · FLASH FLOODS")}</p>
        <h1><LifeBuoy size={26} aria-hidden="true" className="ui-ic" /> {t("Gói sẵn sàng thiên tai", "Disaster-ready pack")}</h1>
        <p className="doc-lede">{t(
          "Lúc còn sóng, tải về điện thoại một gói nhỏ (vài KB — sóng 2G cũng tải được) cho nơi bạn ở. Khi mất mạng, mở TerraTwin là gói hiện ra: chỗ đất cao gần nhất, dấu hiệu sạt lở và lũ quét, số khẩn cấp, nguy cơ đọc lần cuối.",
          "While you have signal, save a small pack (a few KB — 2G is enough) for where you live. Without signal, opening TerraTwin shows it: nearest higher ground, landslide and flash-flood signs, emergency numbers, the last-read risk.")}</p>
        <p className="doc-note rp2-honest">{t(
          "Nói thật: khi mất sóng hoàn toàn, KHÔNG phần mềm nào nhận được cảnh báo MỚI. Gói giúp bạn biết trước nên chạy về đâu và nhận ra dấu hiệu nguy hiểm; phần nguy cơ là bản đọc lúc còn sóng (luôn ghi giờ đọc). Không thay lệnh sơ tán của chính quyền.",
          "Honestly: with no signal at all, NO app can receive NEW warnings. The pack helps you know where to go and recognise danger signs; the risk part is the copy read while online (always time-stamped). It does not replace official evacuation orders.")}</p>
        {!online && <p className="bat-err">{t("Đang mất mạng — chỉ xem được gói đã lưu bên dưới.", "Offline — only the saved packs below are available.")}</p>}

        <section className="bat-card">
          <h2>{t("Tải gói cho một nơi", "Save a pack for a place")}</h2>
          <div className="eu-fields">
            <label>{t("Tên nơi (tuỳ chọn)", "Place name (optional)")}<input className="bat-input" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder={t("vd: Nhà ở bản Sì Thâu", "e.g. Home in Si Thau village")} /></label>
            <label>{t("Vĩ độ", "Latitude")}<input className="bat-input" inputMode="decimal" value={lat} onChange={(e) => setLat(e.target.value)} placeholder="22.3600" /></label>
            <label>{t("Kinh độ", "Longitude")}<input className="bat-input" inputMode="decimal" value={lon} onChange={(e) => setLon(e.target.value)} placeholder="103.5900" /></label>
          </div>
          <div className="bat-row">
            <button className="bat-btn ghost" onClick={useGps} disabled={!!busy}><LocateFixed size={15} aria-hidden="true" className="ui-ic" /> {busy === "gps" ? t("Đang lấy vị trí…", "Locating…") : t("Dùng vị trí của tôi", "Use my location")}</button>
            <button className="bat-btn" onClick={download} disabled={!!busy || !online || !lat || !lon}><Download size={15} aria-hidden="true" className="ui-ic" /> {busy === "pack" ? t("Đang tải gói… (máy chủ có thể cần ~45 giây để thức)", "Saving… (the server may need ~45 s to wake)") : t("Tải gói về máy", "Save pack to this phone")}</button>
          </div>
          {err && <p className="bat-err">{err}</p>}
          <p className="ws-hint">{t("Lưu tối đa 3 nơi (nhà, rẫy, nhà người thân). Tải lại khi có sóng để cập nhật phần nguy cơ.", "Up to 3 places (home, field, relatives). Re-save when online to refresh the risk part.")}</p>
        </section>

        {packs.map((s) => <PackCard key={s.id} s={s} lang={lang} onRemove={() => setPacks(removePack(s.id))} />)}
      </main>
    </AppShell>
  );
}

function PackCard({ s, lang, onRemove }: { s: SavedPack; lang: string; onRemove: () => void }) {
  const { t } = useLang();
  const p: ReadyPack = s.pack;
  const age = Math.round((Date.now() - new Date(p.generated_at).getTime()) / 36e5);
  const expired = Date.now() > new Date(p.forecast_valid_until).getTime();
  return (
    <section className="bat-card rp2-card">
      <div className="bat-row bat-between">
        <h2>🛟 {s.name}</h2>
        <button className="doc-link-btn" onClick={onRemove}><Trash2 size={14} aria-hidden="true" className="ui-ic" /> {t("Xoá khỏi máy", "Remove")}</button>
      </div>
      <p className="rp2-hg">⛰ {p.high_ground ? p.high_ground.text : t("Chưa tìm được chỗ đất cao trong mô hình độ cao quanh đây.", "No higher ground found in the elevation model nearby.")}</p>
      {p.high_ground?.target && <p className="ws-hint">{t("Toạ độ chỗ cao", "Higher ground at")}: <code>{p.high_ground.target.lat}, {p.high_ground.target.lon}</code> — {p.high_ground.caveat}</p>}
      <p className={expired ? "bat-err" : "ws-hint"}>
        {expired && t("HẾT HẠN — phần nguy cơ đã quá 7 ngày, đừng dựa vào. ", "EXPIRED — the risk part is over 7 days old; do not rely on it. ")}
        {t(`Nguy cơ đọc lúc ${new Date(p.generated_at).toLocaleString("vi-VN")} (${age} giờ trước — có thể đã khác):`,
           `Risk read at ${new Date(p.generated_at).toLocaleString("en-GB")} (${age} h ago — may have changed):`)}</p>
      <ul className="rp2-haz">
        {p.hazards.map((h) => { const lv = levelOf(h.risk_level); return (
          <li key={h.id}><span className="bat-badge" style={{ background: badgeBg(lv.color) }}>{lang === "en" ? lv.en : lv.vi}</span> <b>{h.name}</b>{h.headline ? ` — ${h.headline}` : ""}</li>); })}
      </ul>
      {p.history_10y && <p className="ws-hint">{t(`10 năm qua tại đây: sạt lở ${p.history_10y.landslide ?? "?"} đợt · lũ ${p.history_10y.flood ?? "?"} đợt vượt ngưỡng.`,
                                                  `Past 10 years here: ${p.history_10y.landslide ?? "?"} landslide and ${p.history_10y.flood ?? "?"} flood episodes over threshold.`)}</p>}
      {p.terrain && <p className="ws-hint">{t(`Độ dốc ${p.terrain.slope_deg ?? "?"}° · cao ${p.terrain.elevation_m ?? "?"} m`, `Slope ${p.terrain.slope_deg ?? "?"}° · elevation ${p.terrain.elevation_m ?? "?"} m`)}{p.terrain.meaning ? ` — ${p.terrain.meaning}` : ""}</p>}
      <div className="rp2-signs">
        {([[t("Dấu hiệu sạt lở", "Landslide signs"), p.signs.landslide], [t("Dấu hiệu lũ quét", "Flash-flood signs"), p.signs.flash_flood], [t("Làm ngay", "Act now"), p.signs.do]] as [string, string[]][]).map(([h, xs]) => (
          <div key={h}><h3>{h}</h3><ul>{xs.map((x) => <li key={x}>{x}</li>)}</ul></div>
        ))}
      </div>
      <p className="rp2-em">{t("Gọi khẩn cấp", "Emergency")}: {p.emergency.map((e) => <a key={e.number} href={`tel:${e.number}`}>{e.number} ({e.label})</a>)}</p>
      <p className="eu-src">{p.note}</p>
    </section>
  );
}
