"use client";

/**
 * GÓI SẴN SÀNG THIÊN TAI — dùng khi MẤT SÓNG (6/12/2026, chủ dự án: người vùng cao, chỉ có điện thoại, hay mất sóng).
 * Lúc còn sóng: tải gói vài KB cho nơi ở (GPS) hoặc một thửa (?lat&lon) → cất trên máy (lib/readyPack.ts). Mất mạng: trang
 * offline của ứng dụng (public/offline.html) tự hiện gói. Nhà KHÔNG có điện thoại thông minh: "In phiếu dán tường" — tờ A4 chỉ
 * giữ phần KHÔNG đổi theo ngày (chỗ cao, địa hình, 10 năm, dấu hiệu, số khẩn cấp, ô viết tay số trưởng thôn / nơi sơ tán), bỏ
 * nguy cơ 7 ngày (giấy dán cả mùa — số dự báo cũ trên tường là sai), kèm QR để ai có sóng quét tải gói mới.
 * 7/12/2026 — IN PHIẾU CHO CẢ THÔN: trưởng thôn dán danh sách nhà (tên, vĩ độ, kinh độ; tối đa 40), gõ MỘT lần số điện thoại
 * trưởng thôn và nơi sơ tán của thôn → mỗi nhà một tờ, in một lượt. Gói của cả thôn chỉ giữ trong trang (không chiếm 3 chỗ
 * lưu trên máy). Hết lượt trong giờ (429) thì DỪNG và nói rõ — nhà đã tạo vẫn in được. Nói thẳng giới hạn: mất sóng hoàn toàn thì KHÔNG nhận được cảnh báo
 * mới — gói chỉ giúp biết trước chỗ đất cao, dấu hiệu nguy hiểm, số khẩn cấp và nguy cơ đọc lần cuối (kèm giờ đọc).
 */
import { useEffect, useState } from "react";
import { LifeBuoy, LocateFixed, Download, Trash2, Printer, Users } from "lucide-react";
import AppShell from "@/components/AppShell";
import { getReadyPack, getToken, type ReadyPack } from "@/lib/api";
import { parseVillage, VILLAGE_MAX, type VillageRow } from "@/lib/village";
import { loadPacks, removePack, savePack, type SavedPack } from "@/lib/readyPack";
import { useLang } from "@/lib/i18n";
import { inVietnam, outsideMessage } from "@/lib/geo";
import { badgeBg, levelOf } from "@/lib/riskScale";

export default function ReadyPackPage() {
  const { t, lang } = useLang();
  const [lat, setLat] = useState(""); const [lon, setLon] = useState(""); const [name, setName] = useState("");
  const [packs, setPacks] = useState<SavedPack[]>([]);
  const [busy, setBusy] = useState<"" | "gps" | "pack">("");
  const [err, setErr] = useState<string | null>(null);
  const [online, setOnline] = useState(true);
  const [printing, setPrinting] = useState<SavedPack[] | null>(null);
  const [extra, setExtra] = useState<SheetExtra>({});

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
      (p) => {
        setBusy("");
        // 21/12/2026: vị trí đoán theo mạng có thể ra nước khác — không điền toạ độ ngoài Việt Nam vào ô
        if (!inVietnam(p.coords.latitude, p.coords.longitude)) { setErr(outsideMessage(p.coords.latitude, p.coords.longitude, "gps")); return; }
        setLat(p.coords.latitude.toFixed(5)); setLon(p.coords.longitude.toFixed(5));
      },
      () => { setErr(t("Không lấy được vị trí — bật định vị rồi thử lại, hoặc gõ toạ độ.", "Could not get the location — turn on location or type coordinates.")); setBusy(""); },
      { enableHighAccuracy: true, timeout: 20000 });
  }

  useEffect(() => {
    if (!printing) return;
    const done = () => setPrinting(null);
    window.addEventListener("afterprint", done, { once: true });
    window.print();
    return () => window.removeEventListener("afterprint", done);
  }, [printing]);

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
      <main className={`doc-body rp2-wrap${printing ? " rp2-printing" : ""}`}>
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
          {err && <p className="bat-err" role="alert">{err}</p>}
          <p className="ws-hint">{t("Lưu tối đa 3 nơi (nhà, rẫy, nhà người thân). Tải lại khi có sóng để cập nhật phần nguy cơ.", "Up to 3 places (home, field, relatives). Re-save when online to refresh the risk part.")}</p>
          <p className="ws-hint">{t("Nhà không có điện thoại thông minh (người già, hộ nghèo): tải gói rồi bấm “In phiếu dán tường” — trưởng thôn in một tờ A4 dán trong nhà, không cần điện thoại, không cần sóng.",
                                    "Households without a smartphone (elderly, poor households): save the pack, then “Print wall sheet” — the village head prints one A4 sheet to hang at home; no phone, no signal needed.")}</p>
        </section>

        {packs.map((s) => <PackCard key={s.id} s={s} lang={lang} onRemove={() => setPacks(removePack(s.id))} onPrint={() => { setExtra({}); setPrinting([s]); }} />)}
        <VillageBatch online={online} onPrint={(list, ex) => { setExtra(ex); setPrinting(list); }} />
        {printing && printing.map((s) => <WallSheet key={s.id} s={s} extra={extra} />)}
      </main>
    </AppShell>
  );
}

function PackCard({ s, lang, onRemove, onPrint }: { s: SavedPack; lang: string; onRemove: () => void; onPrint: () => void }) {
  const { t } = useLang();
  const p: ReadyPack = s.pack;
  const age = Math.round((Date.now() - new Date(p.generated_at).getTime()) / 36e5);
  const expired = Date.now() > new Date(p.forecast_valid_until).getTime();
  return (
    <section className="bat-card rp2-card">
      <div className="bat-row bat-between">
        <h2>🛟 {s.name}</h2>
        <div className="bat-row">
          <button className="doc-link-btn" onClick={onPrint}><Printer size={14} aria-hidden="true" className="ui-ic" /> {t("In phiếu dán tường", "Print wall sheet")}</button>
          <button className="doc-link-btn" onClick={onRemove}><Trash2 size={14} aria-hidden="true" className="ui-ic" /> {t("Xoá khỏi máy", "Remove")}</button>
        </div>
      </div>
      <p className="rp2-hg">⛰ {p.high_ground ? here(p.high_ground.text) : t("Chưa tìm được chỗ đất cao trong mô hình độ cao quanh đây.", "No higher ground found in the elevation model nearby.")}</p>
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
      {p.terrain && <p className="ws-hint">{t(`Độ dốc ${p.terrain.slope_deg ?? "?"}° · cao ${p.terrain.elevation_m ?? "?"} m`, `Slope ${p.terrain.slope_deg ?? "?"}° · elevation ${p.terrain.elevation_m ?? "?"} m`)}{p.terrain.meaning ? ` — ${here(p.terrain.meaning)}` : ""}</p>}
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

type SheetExtra = { phone?: string; gather?: string };

/** IN PHIẾU CHO CẢ THÔN — tạo gói cho từng nhà (2 nhà cùng lúc, để máy chủ miễn phí không quá tải), rồi in một lượt. */
function VillageBatch({ online, onPrint }: { online: boolean; onPrint: (list: SavedPack[], extra: SheetExtra) => void }) {
  const { t } = useLang();
  const [text, setText] = useState("");
  const [phone, setPhone] = useState("");
  const [gather, setGather] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<SavedPack[]>([]);
  const [errs, setErrs] = useState<string[]>([]);
  const [count, setCount] = useState(0);
  const [stopNote, setStopNote] = useState<string | null>(null);
  const parsed = parseVillage(text);

  async function run() {
    const rows: VillageRow[] = parsed.rows;
    setBusy(true); setDone([]); setErrs([]); setCount(0); setStopNote(null);
    const out: (SavedPack | null)[] = rows.map(() => null);
    const bad: string[] = [];
    let next = 0, stop = false, n = 0;
    const worker = async () => {
      while (!stop && next < rows.length) {
        const i = next++;
        const r = rows[i];
        try {
          const p = await getReadyPack(r.lat, r.lon);
          if (p.available) out[i] = { id: `thon-${i}`, name: r.name, saved_at: new Date().toISOString(), pack: p };
          else bad.push(`${r.name}: ${p.message || t("ngoài phạm vi phục vụ", "out of service area")}`);
        } catch (e) {
          if ((e as { status?: number }).status === 429) {
            stop = true;
            setStopNote(getToken()
              ? t("Hết lượt tạo gói trong giờ này — thử lại sau. Các nhà đã tạo vẫn in được.", "Hourly quota used up — try later. Houses already done can still be printed.")
              : t("Hết lượt trong giờ này (chưa đăng nhập: 20 nhà/giờ). Đăng nhập để tạo tới 200 nhà/giờ. Các nhà đã tạo vẫn in được.",
                  "Hourly quota used up (guests: 20 houses/hour). Sign in for up to 200/hour. Houses already done can still be printed."));
          } else bad.push(`${r.name}: ${(e as Error).message}`);
        }
        setCount(++n);
      }
    };
    await Promise.all([worker(), worker()]);
    setDone(out.filter((x): x is SavedPack => x !== null));
    setErrs(bad);
    setBusy(false);
  }

  return (
    <section className="bat-card">
      <h2><Users size={20} aria-hidden="true" className="ui-ic" /> {t("In phiếu cho cả thôn", "Print sheets for a whole village")}</h2>
      <p className="ws-hint">{t(`Dán danh sách nhà, mỗi dòng: tên, vĩ độ, kinh độ (dấu chấm thập phân, tối đa ${VILLAGE_MAX} nhà). Mỗi nhà một tờ A4 có chỗ đất cao của riêng nhà đó.`,
                                `Paste the houses, one per line: name, latitude, longitude (dot decimals, up to ${VILLAGE_MAX}). One A4 sheet per house, with that house's own higher ground.`)}</p>
      <label className="pk-field">{t("Danh sách nhà", "Houses")}
        <textarea className="bat-input" rows={6} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={"Nhà ông Lò Văn A, 22.36011, 103.59022\nNhà bà Giàng Thị B, 22.36120, 103.59150"} />
      </label>
      <div className="eu-fields">
        <label>{t("Số điện thoại trưởng thôn / công an xã (in sẵn trên mọi tờ)", "Village head / police phone (printed on every sheet)")}
          <input className="bat-input" inputMode="tel" maxLength={40} value={phone} onChange={(e) => setPhone(e.target.value)} /></label>
        <label>{t("Nơi tập trung sơ tán của thôn (in sẵn)", "Village evacuation point (printed)")}
          <input className="bat-input" maxLength={80} value={gather} onChange={(e) => setGather(e.target.value)} placeholder={t("vd: Nhà văn hoá thôn", "e.g. village hall")} /></label>
      </div>
      {parsed.bad.length > 0 && <p className="bat-err">{t(`${parsed.bad.length} dòng chưa đọc được (cần tên, vĩ độ, kinh độ; dấu chấm thập phân; tối đa ${VILLAGE_MAX} nhà): `, `${parsed.bad.length} line(s) not understood: `)}{parsed.bad.slice(0, 3).join(" · ")}</p>}
      <div className="bat-row">
        <button className="bat-btn" onClick={run} disabled={busy || !online || parsed.rows.length === 0}>
          {busy ? t(`Đang tạo ${count}/${parsed.rows.length} nhà… (mỗi nhà khoảng 10–30 giây)`, `Making ${count}/${parsed.rows.length}… (10–30 s each)`)
                : t(`Tạo phiếu cho ${parsed.rows.length} nhà`, `Make sheets for ${parsed.rows.length} houses`)}
        </button>
        {done.length > 0 && !busy && (
          <button className="bat-btn ghost" onClick={() => onPrint(done, { phone: phone.trim(), gather: gather.trim() })}>
            <Printer size={15} aria-hidden="true" className="ui-ic" /> {t(`In ${done.length} tờ`, `Print ${done.length} sheets`)}
          </button>
        )}
      </div>
      {stopNote && <p className="bat-err" role="status">{stopNote}</p>}
      {errs.length > 0 && <p className="bat-err">{t("Không tạo được: ", "Not made: ")}{errs.join(" · ")}</p>}
      {done.length > 0 && !busy && <p className="ws-hint" role="status">{t(`Đã tạo ${done.length}/${parsed.rows.length} tờ. Gói của cả thôn chỉ giữ trong trang này, không lưu vào 3 chỗ trên máy.`,
                                                                          `${done.length}/${parsed.rows.length} sheets ready. Village packs stay on this page only.`)}</p>}
    </section>
  );
}

/** Tờ A4 dán tường — chỉ hiện khi in (CSS .rp2-sheet). Chữ to, đen trắng, in máy rẻ cũng đọc được. */
function WallSheet({ s, extra = {} }: { s: SavedPack; extra?: SheetExtra }) {
  const { t } = useLang();
  const p: ReadyPack = s.pack;
  const day = new Date(p.generated_at).toLocaleDateString("vi-VN");
  return (
    <article className="rp2-sheet" aria-label={t("Phiếu sẵn sàng thiên tai để in", "Printable disaster-ready sheet")}>
      <header className="rp2-sh-head">
        <div>
          <p className="rp2-sh-eyebrow">{t("PHIẾU SẴN SÀNG THIÊN TAI · SẠT LỞ · LŨ QUÉT", "DISASTER-READY SHEET · LANDSLIDE · FLASH FLOOD")}</p>
          <h1>{s.name}</h1>
          <p>{t("Toạ độ", "Coordinates")}: {p.lat}, {p.lon} · {t("lập ngày", "made on")} {day}</p>
        </div>
        {p.qr && <figure><img src={p.qr} alt="" width={96} height={96} /><figcaption>{t("Có sóng: quét để xem nguy cơ mới nhất", "With signal: scan for the latest risk")}</figcaption></figure>}
      </header>
      <section className="rp2-sh-go">
        <h2>{t("THẤY DẤU HIỆU BÊN DƯỚI — ĐI NGAY VỀ CHỖ CAO", "SEE THE SIGNS BELOW — GO TO HIGHER GROUND NOW")}</h2>
        <p>{p.high_ground ? here(p.high_ground.text) : t("Mô hình độ cao không tìm được chỗ cao gần đây — hỏi trưởng thôn nơi tránh trú và viết vào ô bên dưới.", "The elevation model found no higher ground nearby — ask the village head for a shelter and write it below.")}</p>
        {p.high_ground?.caveat && <small>{p.high_ground.caveat}</small>}
      </section>
      <section className="rp2-sh-cols">
        {([[t("Dấu hiệu sạt lở", "Landslide signs"), p.signs.landslide], [t("Dấu hiệu lũ quét", "Flash-flood signs"), p.signs.flash_flood], [t("Làm ngay", "Act now"), p.signs.do]] as [string, string[]][]).map(([h, xs]) => (
          <div key={h}><h3>{h}</h3><ul>{xs.map((x) => <li key={x}>{x}</li>)}</ul></div>
        ))}
      </section>
      <section className="rp2-sh-em">
        {p.emergency.map((e) => <div key={e.number}><b>{e.number}</b><span>{e.label}</span></div>)}
      </section>
      <section className="rp2-sh-write">
        <p>{t("Số điện thoại trưởng thôn / công an xã", "Village head / commune police phone")}: {extra.phone ? <b>{extra.phone}</b> : <span />}</p>
        <p>{t("Nơi tập trung sơ tán của thôn", "Village evacuation point")}: {extra.gather ? <b>{extra.gather}</b> : <span />}</p>
      </section>
      {(p.terrain || p.history_10y) && (
        <p className="rp2-sh-facts">
          {p.terrain && t(`Nơi này: dốc ${p.terrain.slope_deg ?? "?"}°, cao ${p.terrain.elevation_m ?? "?"} m. `, `Here: slope ${p.terrain.slope_deg ?? "?"}°, elevation ${p.terrain.elevation_m ?? "?"} m. `)}
          {p.history_10y && t(`10 năm qua: ${p.history_10y.landslide ?? "?"} đợt mưa vượt ngưỡng sạt lở, ${p.history_10y.flood ?? "?"} đợt vượt ngưỡng lũ.`,
                                `Past 10 years: ${p.history_10y.landslide ?? "?"} rain episodes over the landslide threshold, ${p.history_10y.flood ?? "?"} over the flood threshold.`)}
        </p>
      )}
      <footer>{t("Nguy cơ từng ngày thay đổi nên KHÔNG in trên phiếu — nghe loa xã, đài, tin nhắn của nhà mạng, hoặc quét mã QR khi có sóng. Chỗ cao ước tính từ mô hình độ cao vệ tinh, cần kiểm lại tại chỗ. Lập bằng TerraTwin; không thay lệnh sơ tán của chính quyền.",
                 "Daily risk changes, so it is NOT printed here — listen to the commune loudspeaker, radio, carrier text alerts, or scan the QR when you have signal. Higher ground is estimated from a satellite elevation model; check it on site. Made with TerraTwin; not a substitute for official evacuation orders.")}</footer>
    </article>
  );
}

/** Câu chỗ cao dùng chung với Kế hoạch thửa ("cao hơn thửa") — gói này là cho NƠI Ở, nên đọc là "nơi này". */
function here(text: string): string {
  return text.replace(/Thửa này/g, "Nơi này").replace(/thửa này/g, "nơi này").replace(/thửa/g, "nơi này")
    .replace(/This plot/g, "This place").replace(/this plot/g, "this place").replace(/the plot/g, "this place");
}
