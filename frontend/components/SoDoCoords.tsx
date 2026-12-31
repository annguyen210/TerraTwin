"use client";

/**
 * SỔ GHI THỬA NÀY Ở ĐÂU? (v1.63.0, /so-do). Chiêu lừa hay gặp: "lô đất có diện tích bằng với lô đã cọc, nhưng vị trí lại không
 * nằm ở chỗ đã xem" — người mua được dặn so "hình thể thửa trên giấy chứng nhận và thực tế" nhưng toạ độ trên sổ là VN-2000.
 * Dán bảng toạ độ góc thửa → vị trí thật trên bản đồ, hình thể + chiều dài từng cạnh, diện tích theo toạ độ so với số ghi trên sổ,
 * và "bạn có đang đứng đúng mảnh trên sổ không" (GPS). Tính trong trình duyệt (lib/vn2000.ts) — toạ độ không rời máy.
 * Không đoán kinh tuyến trục khi còn mơ hồ: phải chọn tỉnh (gợi ý từ chữ trên sổ) hoặc có GPS ở gần thửa.
 */
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { MapPin, Navigation } from "lucide-react";
import { useLang } from "@/lib/i18n";
import { areaM2, distToRingM, edgesM, inside, locateBy, MERIDIAN, meridianByGps, num, parseTable, provinceInText, type Located } from "@/lib/vn2000";

const PROVINCES = Object.keys(MERIDIAN).sort((a, b) => a.localeCompare(b, "vi"));
const FAR_M = 75;             // cách CẠNH thửa hơn mức này (sau khi trừ sai số GPS) → "không phải mảnh trên sổ"
const SAME_M = 30;            // ghim tin rao cách cạnh thửa ≤ mức này (hoặc nằm trong) → cùng chỗ

export default function SoDoCoords({ plotLat = null, plotLon = null }: { plotLat?: number | null; plotLon?: number | null }) {
  const { t, lang } = useLang();
  const [text, setText] = useState("");
  // bảng toạ độ dán ở ô tìm trang đầu (components/Start.tsx) → điền sẵn, đọc một lần rồi xoá
  useEffect(() => {
    try {
      const v = sessionStorage.getItem("tt-sodo-toado");
      if (v) { setText(v); sessionStorage.removeItem("tt-sodo-toado"); }
    } catch { /* không có sessionStorage */ }
    if (window.location.hash === "#toa-do") document.getElementById("toa-do")?.scrollIntoView({ block: "start" });
  }, []);
  const [prov, setProv] = useState("");
  const [area, setArea] = useState("");
  const [gps, setGps] = useState<{ lat: number; lon: number; acc: number } | null>(null);
  const [gpsErr, setGpsErr] = useState<string | null>(null);
  const nf = (x: number, d = 0) => x.toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: d, minimumFractionDigits: d });

  const { points: pts, skipped } = useMemo(() => parseTable(text), [text]);
  // rà mã PR #161: tên tỉnh trong chữ trên sổ có thể là địa chỉ CHỦ, hoặc tên tỉnh sau sáp nhập → chỉ GỢI Ý, người dùng bấm mới dùng
  const guess = useMemo(() => provinceInText(text), [text]);
  const byGps = !prov && gps && pts.length >= 3 ? meridianByGps(pts, gps.lat, gps.lon) : null;
  const lon0 = prov ? MERIDIAN[prov] : byGps;
  const r: Located | null = pts.length >= 3 && lon0 !== null ? locateBy(pts, lon0) : null;
  const a = pts.length >= 3 ? areaM2(pts) : null;
  const declared = num(area) ?? NaN;
  const diff = a && declared > 0 ? (100 * (a - declared)) / declared : null;
  const edges = pts.length >= 3 ? edgesM(pts) : [];
  // khoảng cách tới CẠNH thửa + sai số GPS; kinh tuyến lấy từ chính GPS thì KHÔNG kết luận "đúng mảnh" (vòng tròn)
  const here = r && gps ? { edge: distToRingM(gps.lat, gps.lon, r.ring), inside: inside(gps.lat, gps.lon, r.ring), acc: gps.acc } : null;
  const fromPlot = r && plotLat !== null && plotLon !== null
    ? (inside(plotLat, plotLon, r.ring) ? 0 : distToRingM(plotLat, plotLon, r.ring)) : null;

  function locate() {
    setGpsErr(null);
    setGps(null);                                     // rà mã PR #161: đo lại thì bỏ kết luận của vị trí cũ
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
    // lề ngang 50 (nhãn cạnh trái/phải ~35 đơn vị nằm ngoài hình không bị cắt), lề dọc 20
    const P = pts.map(([x, y]) => [50 + (y - minY) * S, 20 + (maxX - x) * S] as [number, number]);
    // chiều vòng của đa giác (toạ độ màn hình, y hướng xuống): dấu diện tích có hướng quyết định pháp tuyến (dy, −dx) chỉ ra ngoài hay vào trong
    const a2 = P.reduce((acc, v, i) => { const w = P[(i + 1) % P.length]; return acc + v[0] * w[1] - w[0] * v[1]; }, 0);
    return { P, w: 100 + (maxY - minY) * S, h: 40 + (maxX - minX) * S, out: a2 > 0 ? 1 : -1 };
  }, [pts]);

  const verdict = !here ? null
    : !prov ? "circular"
    : here.inside ? (here.edge >= here.acc ? "ok" : "unsure")
    : here.edge - here.acc > FAR_M ? "bad" : here.edge <= here.acc + 10 ? "unsure" : "warn";
  return (
    <section className="sdc-box" id="toa-do" aria-labelledby="sdc-h">
      <h2 id="sdc-h"><MapPin size={20} aria-hidden="true" className="ui-ic" /> {t("Sổ ghi thửa này ở đâu?", "Where does the certificate put this plot?")}</h2>
      <p className="sdc-lede">{t("Chống chiêu “dẫn đi xem một mảnh, sổ là mảnh khác”: gõ bảng toạ độ góc thửa in trên sổ (cột X, Y). Máy tính vị trí thật, hình thể, diện tích ngay trên điện thoại; vị trí thửa chỉ rời máy khi bạn bấm mở bản đồ.",
                                 "Beats the “shown one plot, certificate is another” trick: type the corner coordinate table printed on the certificate (X, Y columns). Location, shape and area are computed on your phone; the plot location leaves your device only if you tap to open a map.")}</p>
      <label className="pk-field">{t("Bảng toạ độ góc thửa (mỗi dòng: số hiệu điểm, X, Y)", "Corner coordinates (one per line: point no., X, Y)")}
        <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} spellCheck={false}
                  placeholder={"1   2345678.90   567890.12\n2   2345701.35   567912.40\n3   2345689.10   567935.88\n4   2345666.72   567913.05"} /></label>
      <div className="sdc-row">
        <label className="pk-field">{t("Tỉnh của thửa (tỉnh cũ, trước 7/2025)", "Plot's province (pre-2025 province)")}
          <select value={prov} onChange={(e) => setProv(e.target.value)}>
            <option value="">{t("— chọn tỉnh —", "— choose —")}</option>
            {PROVINCES.map((p) => <option key={p} value={p}>{p}</option>)}
          </select></label>
        <label className="pk-field">{t("Diện tích ghi trên sổ (m²)", "Area on the certificate (m²)")}
          <input className="bat-input" inputMode="decimal" value={area} onChange={(e) => setArea(e.target.value)} placeholder="600" /></label>
        <button type="button" className="bat-btn ghost sdc-gps" onClick={locate}><Navigation size={15} aria-hidden="true" /> {t("Tôi đang đứng ở mảnh đất", "I'm standing on the plot")}</button>
      </div>
      {guess && !prov && (
        <p className="ws-hint">{t(`Chữ trên sổ có tên tỉnh “${guess}” — đúng tỉnh nơi THỬA nằm (không phải địa chỉ chủ)? `, `The certificate text names “${guess}” — is that where the PLOT is (not the owner's address)? `)}
          <button type="button" className="bat-btn ghost" onClick={() => setProv(guess)}>{t(`Dùng ${guess}`, `Use ${guess}`)}</button></p>
      )}
      {skipped.length > 0 && <p className="sdc-warn">{t(`Dòng ${skipped.join(", ")} có số nhưng không đọc được thành cặp X–Y — thiếu một góc là sai hình thể và diện tích. Sửa dòng đó trước khi tin kết quả.`,
                                                      `Line(s) ${skipped.join(", ")} have numbers but no X–Y pair — a missing corner distorts shape and area. Fix them before trusting the result.`)}</p>}
      {gpsErr && <p className="bat-err">{gpsErr}</p>}
      {pts.length > 0 && pts.length < 3 && <p className="ws-hint">{t(`Mới đọc được ${pts.length} điểm — cần ít nhất 3 góc.`, `Only ${pts.length} point(s) read — need at least 3 corners.`)}</p>}
      {pts.length >= 3 && lon0 === null && skipped.length === 0 && (
        <p className="sdc-warn">{t("Chưa biết kinh tuyến trục: chọn tỉnh của thửa, hoặc bấm “Tôi đang đứng ở mảnh đất”. Máy không tự đoán — cùng bộ toạ độ đổi theo tỉnh khác có thể ra một chỗ cách hàng chục km.",
                                   "Central meridian unknown: choose the plot's province, or tap “I'm standing on the plot”. We don't guess — the same numbers read with another province's meridian can land tens of km away.")}</p>
      )}
      {r && skipped.length === 0 && (
        <div className="sdc-out">
          {shape && (
            <svg className="sdc-shape" viewBox={`0 0 ${shape.w} ${shape.h}`} role="img" aria-label={t("Hình thể thửa theo toạ độ trên sổ", "Plot shape from the certificate coordinates")}>
              <title>{t(`Các cạnh: ${edges.map((e) => `${nf(e, 1)} m`).join(", ")}`, `Edges: ${edges.map((e) => `${nf(e, 1)} m`).join(", ")}`)}</title>
              <polygon points={shape.P.map((p) => p.join(",")).join(" ")} />
              {shape.P.map((p, i) => { const q = shape.P[(i + 1) % shape.P.length];
                // nhãn đặt LỆCH RA NGOÀI cạnh theo PHÁP TUYẾN NGOÀI của chính cạnh đó (không nằm đè nét viền — "26,0 m" từng đọc thành
                // "26,0,m", kiểm production 30/12; thửa chữ L: tâm trung bình có thể nằm ngoài thửa nên không dùng — rà mã PR #165)
                const mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2, len = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1;
                const ux = ((q[1] - p[1]) / len) * shape.out, uy = ((p[0] - q[0]) / len) * shape.out;
                return <text key={i} x={mx + ux * 8} y={my + uy * 10} dominantBaseline="central"
                             textAnchor={ux < -0.5 ? "end" : ux > 0.5 ? "start" : "middle"}>{nf(edges[i], 1)} m</text>; })}
            </svg>
          )}
          <ul className="sdc-facts">
            <li><b>{t("Các cạnh", "Edges")}</b> {edges.map((e) => `${nf(e, 1)} m`).join(" · ")}
              <small>{t("so với kích thước cạnh ghi trên sơ đồ thửa của sổ", "compare with the edge lengths on the certificate's plot sketch")}</small></li>
            <li><b>{t("Vị trí theo sổ", "Location per certificate")}</b> {nf(r.lat, 6)}, {nf(r.lon, 6)}
              <small>{t(`kinh tuyến trục ${Math.floor(r.lon0)}°${String(Math.round((r.lon0 % 1) * 60)).padStart(2, "0")}'`, `central meridian ${Math.floor(r.lon0)}°${String(Math.round((r.lon0 % 1) * 60)).padStart(2, "0")}'`)}{prov ? ` · ${prov}` : t(" · chọn theo GPS — chọn tỉnh để kiểm chắc", " · picked from GPS — choose the province to verify")}</small></li>
            <li><b>{t("Diện tích theo toạ độ", "Area from coordinates")}</b> {nf(a ?? 0, 1)} m²
              {diff !== null && <small className={Math.abs(diff) > 5 ? "sdc-bad" : ""}>{Math.abs(diff) > 5
                ? t(`lệch ${nf(diff, 1)}% so với diện tích ghi trên sổ — hỏi lại, có thể chép sai toạ độ hoặc sổ đã đổi`, `${nf(diff, 1)}% off the stated area — ask; coordinates mistyped or the certificate changed`)
                : t(`khớp diện tích ghi trên sổ (lệch ${nf(diff, 1)}%)`, `matches the stated area (${nf(diff, 1)}% off)`)}</small>}</li>
            {fromPlot !== null && <li><b>{t("So với thửa đang kiểm", "Vs the plot being checked")}</b> {fromPlot === 0 ? t("nằm trong thửa", "inside the plot") : `${nf(fromPlot)} m`}
              <small className={fromPlot > SAME_M ? "sdc-bad" : ""}>{fromPlot > SAME_M ? t("điểm của tin rao nằm NGOÀI thửa ghi trên sổ — hỏi lại người bán", "the listing's pin is OUTSIDE the plot on the certificate — ask the seller") : t("điểm của tin rao nằm trong / sát thửa trên sổ", "the listing's pin is in / next to the plot on the certificate")}</small></li>}
          </ul>
          {here && (
            <p className={`sdc-verdict sdc-${verdict === "bad" ? "bad" : verdict === "ok" ? "ok" : "mid"}`} role="status">{
              verdict === "circular"
                ? t("Kinh tuyến trục đang lấy từ chính vị trí GPS của bạn, nên chưa kết luận được bạn có đứng đúng mảnh không. Chọn tỉnh của thửa ở trên rồi bấm lại.",
                    "The central meridian came from your own GPS, so this can't confirm you're on the right plot. Choose the plot's province above and tap again.")
              : verdict === "ok" ? t(`Bạn đang đứng TRONG thửa ghi trên sổ (GPS sai số ±${nf(here.acc)} m).`, `You are standing INSIDE the plot on the certificate (GPS ±${nf(here.acc)} m).`)
              : verdict === "bad" ? t(`Bạn đang đứng cách mép thửa ghi trên sổ khoảng ${nf(here.edge)} m (GPS ±${nf(here.acc)} m) — mảnh đang xem KHÔNG phải mảnh trên sổ. Đừng đặt cọc trước khi làm rõ.`,
                                      `You are about ${nf(here.edge)} m from the edge of the plot on the certificate (GPS ±${nf(here.acc)} m) — the land you're viewing is NOT the plot on paper. Don't pay a deposit until this is cleared up.`)
              : verdict === "unsure" ? t(`Chưa chắc: sai số GPS (±${nf(here.acc)} m) lớn hơn khoảng cách tới mép thửa (${nf(here.edge)} m). Ra chỗ trống, đợi GPS ổn định rồi bấm lại.`,
                                         `Not sure yet: GPS error (±${nf(here.acc)} m) exceeds the distance to the plot edge (${nf(here.edge)} m). Move to open sky, let GPS settle, tap again.`)
              : t(`Bạn đang ở gần thửa (cách mép ${nf(here.edge)} m, GPS ±${nf(here.acc)} m) — đi vào giữa mảnh rồi bấm lại.`,
                  `You are near the plot (${nf(here.edge)} m from its edge, GPS ±${nf(here.acc)} m) — walk to the middle and tap again.`)}</p>
          )}
          <p className="gn-actions">
            <a className="bat-btn" href={`https://www.google.com/maps/search/?api=1&query=${r.lat.toFixed(6)},${r.lon.toFixed(6)}`} target="_blank" rel="noopener noreferrer">{t("Mở trên Google Maps", "Open in Google Maps")}</a>
            <Link className="bat-btn ghost" href={`/plot/${r.lat.toFixed(5)},${r.lon.toFixed(5)}`}>{t("Lịch sử nước radar tại tâm thửa này", "Radar water history at this plot's centre")}</Link>
          </p>
          <p className="eu-src">{t("Tính chuyển VN-2000 → WGS-84: múi 3°, k0 = 0,9999 (Thông tư 973/2001/TT-TCĐC), 7 tham số Quyết định 05/2007/QĐ-BTNMT — khớp PROJ/EPSG dưới 1 cm. Độ chính xác là của chính toạ độ trên sổ; ảnh vệ tinh có thể lệch vài mét; lịch sử nước đo trên ô ~100 m quanh tâm thửa; sổ rất cũ (hệ HN-72) không đổi được bằng cách này. Đây là đối chiếu, không thay đo đạc hay xác minh của Văn phòng đăng ký đất đai.",
                                   "VN-2000 → WGS-84: 3° zone, k0 = 0.9999 (Circular 973/2001), 7 parameters of Decision 05/2007 — matches PROJ/EPSG within 1 cm. Accuracy is that of the certificate's own coordinates; imagery may be off by metres; water history covers a ~100 m box around the centre; very old certificates (HN-72) can't be converted this way. A cross-check, not a survey or a land-registry verification.")}</p>
        </div>
      )}
    </section>
  );
}
