"use client";

/**
 * SỔ GHI THỬA NÀY Ở ĐÂU? (v1.63.0, /so-do). Chiêu lừa hay gặp: "lô đất có diện tích bằng với lô đã cọc, nhưng vị trí lại không
 * nằm ở chỗ đã xem" — người mua được dặn so "hình thể thửa trên giấy chứng nhận và thực tế" nhưng toạ độ trên sổ là VN-2000.
 * Dán bảng toạ độ góc thửa → vị trí thật trên bản đồ, hình thể + chiều dài từng cạnh, diện tích theo toạ độ so với số ghi trên sổ,
 * và "bạn có đang đứng đúng mảnh trên sổ không" (GPS). Tính trong trình duyệt (lib/vn2000.ts) — toạ độ không rời máy.
 * Không đoán kinh tuyến trục khi còn mơ hồ: phải chọn tỉnh (gợi ý từ chữ trên sổ) hoặc có GPS ở gần thửa.
 */
import { useMemo, useState } from "react";
import Link from "next/link";
import { MapPin, Navigation } from "lucide-react";
import { useLang } from "@/lib/i18n";
import { areaM2, distM, edgesM, inside, locateBy, MERIDIAN, meridianByGps, parsePoints, provinceInText, type Located } from "@/lib/vn2000";

const PROVINCES = Object.keys(MERIDIAN).sort((a, b) => a.localeCompare(b, "vi"));
const FAR_M = 100;            // đứng xa tâm thửa hơn mức này mà không ở trong thửa → "không phải mảnh trên sổ"

export default function SoDoCoords({ plotLat = null, plotLon = null }: { plotLat?: number | null; plotLon?: number | null }) {
  const { t, lang } = useLang();
  const [text, setText] = useState("");
  const [prov, setProv] = useState("");
  const [area, setArea] = useState("");
  const [gps, setGps] = useState<{ lat: number; lon: number; acc: number } | null>(null);
  const [gpsErr, setGpsErr] = useState<string | null>(null);
  const nf = (x: number, d = 0) => x.toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: d, minimumFractionDigits: d });

  const pts = useMemo(() => parsePoints(text), [text]);
  const guess = useMemo(() => provinceInText(text), [text]);
  const province = prov || guess || "";
  const lon0 = province ? MERIDIAN[province] : gps && pts.length >= 3 ? meridianByGps(pts, gps.lat, gps.lon) : null;
  const r: Located | null = pts.length >= 3 && lon0 !== null ? locateBy(pts, lon0) : null;
  const a = pts.length >= 3 ? areaM2(pts) : null;
  const declared = parseFloat(area.replace(",", "."));
  const diff = a && declared > 0 ? (100 * (a - declared)) / declared : null;
  const edges = pts.length >= 3 ? edgesM(pts) : [];
  const here = r && gps ? { d: distM(gps.lat, gps.lon, r.lat, r.lon), inside: inside(gps.lat, gps.lon, r.ring) } : null;
  const fromPlot = r && plotLat !== null && plotLon !== null ? distM(plotLat, plotLon, r.lat, r.lon) : null;

  function locate() {
    setGpsErr(null);
    if (!navigator.geolocation) { setGpsErr(t("Máy không có định vị.", "No location on this device.")); return; }
    navigator.geolocation.getCurrentPosition((p) => setGps({ lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy }),
      () => setGpsErr(t("Chưa lấy được vị trí — bật định vị cho trình duyệt rồi thử lại.", "Couldn't get your location — allow location and try again.")),
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
  }

  // hình thể thửa (toạ độ phẳng VN-2000: X bắc, Y đông) vẽ theo đúng tỉ lệ
  const shape = useMemo(() => {
    if (pts.length < 3) return null;
    const ys = pts.map((p) => p[1]), xs = pts.map((p) => p[0]);
    const minY = Math.min(...ys), maxY = Math.max(...ys), minX = Math.min(...xs), maxX = Math.max(...xs);
    const span = Math.max(maxY - minY, maxX - minX) || 1, S = 220 / span;
    const P = pts.map(([x, y]) => [20 + (y - minY) * S, 20 + (maxX - x) * S] as [number, number]);
    return { P, w: 40 + (maxY - minY) * S, h: 40 + (maxX - minX) * S };
  }, [pts]);

  const verdict = here ? (here.inside || here.d <= 25 ? "ok" : here.d > FAR_M ? "bad" : "warn") : null;
  return (
    <section className="sdc-box" aria-labelledby="sdc-h">
      <h2 id="sdc-h"><MapPin size={20} aria-hidden="true" className="ui-ic" /> {t("Sổ ghi thửa này ở đâu?", "Where does the certificate put this plot?")}</h2>
      <p className="sdc-lede">{t("Chống chiêu “dẫn đi xem một mảnh, sổ là mảnh khác”: gõ bảng toạ độ góc thửa in trên sổ (cột X, Y). Máy tính vị trí thật, hình thể, diện tích — ngay trên điện thoại, toạ độ không gửi đi đâu.",
                                 "Beats the “shown one plot, certificate is another” trick: type the corner coordinate table printed on the certificate (X, Y columns). Location, shape and area are computed on your phone — coordinates are not sent anywhere.")}</p>
      <label className="pk-field">{t("Bảng toạ độ góc thửa (mỗi dòng: số hiệu điểm, X, Y)", "Corner coordinates (one per line: point no., X, Y)")}
        <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} spellCheck={false}
                  placeholder={"1   2345678.90   567890.12\n2   2345701.35   567912.40\n3   2345689.10   567935.88\n4   2345666.72   567913.05"} /></label>
      <div className="sdc-row">
        <label className="pk-field">{t("Tỉnh của thửa (tỉnh cũ, trước 7/2025)", "Plot's province (pre-2025 province)")}
          <select value={province} onChange={(e) => setProv(e.target.value)}>
            <option value="">{t("— chọn tỉnh —", "— choose —")}</option>
            {PROVINCES.map((p) => <option key={p} value={p}>{p}</option>)}
          </select></label>
        <label className="pk-field">{t("Diện tích ghi trên sổ (m²)", "Area on the certificate (m²)")}
          <input className="bat-input" inputMode="decimal" value={area} onChange={(e) => setArea(e.target.value)} placeholder="600" /></label>
        <button type="button" className="bat-btn ghost sdc-gps" onClick={locate}><Navigation size={15} aria-hidden="true" /> {t("Tôi đang đứng ở mảnh đất", "I'm standing on the plot")}</button>
      </div>
      {guess && !prov && <p className="ws-hint">{t(`Lấy tỉnh “${guess}” từ chữ trên sổ — đổi được ở ô trên.`, `Province “${guess}” taken from the certificate text — change it above.`)}</p>}
      {gpsErr && <p className="bat-err">{gpsErr}</p>}
      {pts.length > 0 && pts.length < 3 && <p className="ws-hint">{t(`Mới đọc được ${pts.length} điểm — cần ít nhất 3 góc.`, `Only ${pts.length} point(s) read — need at least 3 corners.`)}</p>}
      {pts.length >= 3 && lon0 === null && (
        <p className="sdc-warn">{t("Chưa biết kinh tuyến trục: chọn tỉnh của thửa, hoặc bấm “Tôi đang đứng ở mảnh đất”. Máy không tự đoán — cùng bộ toạ độ đổi theo tỉnh khác có thể ra một chỗ cách hàng chục km.",
                                   "Central meridian unknown: choose the plot's province, or tap “I'm standing on the plot”. We don't guess — the same numbers read with another province's meridian can land tens of km away.")}</p>
      )}
      {r && (
        <div className="sdc-out">
          {shape && (
            <svg className="sdc-shape" viewBox={`0 0 ${shape.w} ${shape.h}`} role="img" aria-label={t("Hình thể thửa theo toạ độ trên sổ", "Plot shape from the certificate coordinates")}>
              <polygon points={shape.P.map((p) => p.join(",")).join(" ")} />
              {shape.P.map((p, i) => { const q = shape.P[(i + 1) % shape.P.length];
                return <text key={i} x={(p[0] + q[0]) / 2} y={(p[1] + q[1]) / 2}>{nf(edges[i], 1)} m</text>; })}
            </svg>
          )}
          <ul className="sdc-facts">
            <li><b>{t("Vị trí theo sổ", "Location per certificate")}</b> {nf(r.lat, 6)}, {nf(r.lon, 6)}
              <small>{t(`kinh tuyến trục ${Math.floor(r.lon0)}°${String(Math.round((r.lon0 % 1) * 60)).padStart(2, "0")}'`, `central meridian ${Math.floor(r.lon0)}°${String(Math.round((r.lon0 % 1) * 60)).padStart(2, "0")}'`)}{province ? ` · ${province}` : ""}</small></li>
            <li><b>{t("Diện tích theo toạ độ", "Area from coordinates")}</b> {nf(a ?? 0, 1)} m²
              {diff !== null && <small className={Math.abs(diff) > 5 ? "sdc-bad" : ""}>{Math.abs(diff) > 5
                ? t(`lệch ${nf(diff, 1)}% so với diện tích ghi trên sổ — hỏi lại, có thể chép sai toạ độ hoặc sổ đã đổi`, `${nf(diff, 1)}% off the stated area — ask; coordinates mistyped or the certificate changed`)
                : t(`khớp diện tích ghi trên sổ (lệch ${nf(diff, 1)}%)`, `matches the stated area (${nf(diff, 1)}% off)`)}</small>}</li>
            {fromPlot !== null && <li><b>{t("So với thửa đang kiểm", "Vs the plot being checked")}</b> {nf(fromPlot)} m
              <small className={fromPlot > 200 ? "sdc-bad" : ""}>{fromPlot > 200 ? t("tin rao và sổ chỉ hai chỗ khác nhau", "the listing and the certificate point to different places") : t("cùng một chỗ", "same place")}</small></li>}
          </ul>
          {here && (
            <p className={`sdc-verdict sdc-${verdict}`} role="status">{here.inside
              ? t("Bạn đang đứng TRONG thửa ghi trên sổ.", "You are standing INSIDE the plot on the certificate.")
              : verdict === "bad"
                ? t(`Bạn đang đứng cách thửa ghi trên sổ khoảng ${nf(here.d)} m — mảnh đang xem KHÔNG phải mảnh trên sổ. Đừng đặt cọc trước khi làm rõ.`,
                    `You are about ${nf(here.d)} m from the plot on the certificate — the land you're viewing is NOT the plot on paper. Don't pay a deposit until this is cleared up.`)
                : t(`Bạn đang ở sát thửa (cách tâm ${nf(here.d)} m, GPS sai số ±${nf(gps!.acc)} m) — đi vào giữa mảnh rồi bấm lại.`,
                    `You are next to the plot (${nf(here.d)} m from its centre, GPS ±${nf(gps!.acc)} m) — walk to the middle and tap again.`)}</p>
          )}
          <p className="gn-actions">
            <a className="bat-btn" href={`https://www.google.com/maps/search/?api=1&query=${r.lat.toFixed(6)},${r.lon.toFixed(6)}`} target="_blank" rel="noopener noreferrer">{t("Mở trên Google Maps", "Open in Google Maps")}</a>
            <Link className="bat-btn ghost" href={`/plot/${r.lat.toFixed(5)},${r.lon.toFixed(5)}`}>{t("Xem lịch sử nước của ĐÚNG thửa này", "Water history of THIS exact plot")}</Link>
          </p>
          <p className="eu-src">{t("Tính chuyển VN-2000 → WGS-84: múi 3°, k0 = 0,9999 (Thông tư 973/2001/TT-TCĐC), 7 tham số Quyết định 05/2007/QĐ-BTNMT — khớp PROJ/EPSG dưới 1 cm. Độ chính xác là của chính toạ độ trên sổ; ảnh vệ tinh có thể lệch vài mét; sổ rất cũ (hệ HN-72) không đổi được bằng cách này. Đây là đối chiếu, không thay đo đạc hay xác minh của Văn phòng đăng ký đất đai.",
                                   "VN-2000 → WGS-84: 3° zone, k0 = 0.9999 (Circular 973/2001), 7 parameters of Decision 05/2007 — matches PROJ/EPSG within 1 cm. Accuracy is that of the certificate's own coordinates; imagery may be off by metres; very old certificates (HN-72) can't be converted this way. A cross-check, not a survey or a land-registry verification.")}</p>
        </div>
      )}
    </section>
  );
}
