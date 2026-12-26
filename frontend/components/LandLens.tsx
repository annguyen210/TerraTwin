"use client";

/**
 * "NHÌN NHƯ VỆ TINH NHÌN" (v1.39.0, 26/12/2026) — khối ảnh tương tác ở trang đầu. Chủ dự án muốn ảnh "chuyên nghiệp, công
 * nghệ, đúng sở trường TerraTwin, có chuyển động, bấm vào hiện thông tin".
 *
 * Mọi ảnh là ảnh vệ tinh THẬT cùng một khung (~6 km × 2,2 km): Sentinel-2 màu thật (ops/page_images.py) và lớp so sánh —
 * radar Sentinel-1 lúc bão Yagi / mùa khô (ops/radar_images.py, mặt nạ nước VV < −18 dB) hoặc NDVI cùng cảnh. Gạt thanh dọc để
 * so; toạ độ dưới con trỏ tính từ tâm + bề ngang khung (không bịa); điểm nhấp nháy bấm vào ra thẻ thông tin. Các con số trong
 * thẻ lấy từ tệp kết quả (radar-images.json, page-images.json) hoặc là con số đã công bố ở chỗ khác trên trang.
 */
import { useEffect, useRef, useState } from "react";
import { Crosshair, Info, Layers, MapPin, Radar, Sprout, Waves, X, type LucideIcon } from "lucide-react";
import pages from "@/lib/page-images.json";
import radar from "@/lib/radar-images.json";
import { useLang } from "@/lib/i18n";
import { dmy } from "@/lib/vnTime";

const HALF_W_M = 3000;              // cùng ops/page_images.py
const ASPECT = 1200 / 440;

type Spot = { x: number; y: number; icon: LucideIcon; vi: string; en: string; tVi: string; tEn: string; plot?: boolean };
type Overlay = { id: string; src: string; vi: string; en: string; legendVi: string; legendEn: string };
type Place = { id: string; vi: string; en: string; base: string; baseDate: string; lat: number; lon: number; overlays: Overlay[]; spots: Spot[] };

function useLangN() { const { t, lang } = useLang(); return { t, en: lang === "en" }; }

export default function LandLens({ onOpenPlot }: { onOpenPlot?: () => void }) {
  const { t, en } = useLangN();
  const tt = pages["kiem-tue-tinh"], lh = pages["eudr-lam-ha"], nd = pages["mo-hinh-ndvi-lam-ha"];
  const PLACES: Place[] = [
    { id: "yagi", vi: "Tuệ Tĩnh · radar lũ", en: "Tuệ Tĩnh · flood radar", base: tt.src, baseDate: tt.date, lat: tt.lat, lon: tt.lon,
      overlays: [
        { id: "yagi", src: radar.yagi.src, vi: `Radar ${dmy(radar.yagi.date, en)} · bão Yagi`, en: `Radar ${dmy(radar.yagi.date, en)} · Typhoon Yagi`,
          legendVi: `Xanh = điểm ảnh dưới ngưỡng nước VV < −18 dB · ${radar.yagi.water_pct.toLocaleString("vi")}% khung (gồm cả sông)`,
          legendEn: `Blue = pixels below the water threshold VV < −18 dB · ${radar.yagi.water_pct}% of the frame (river included)` },
        { id: "kho", src: radar.kho.src, vi: `Radar ${dmy(radar.kho.date, en)} · mùa khô`, en: `Radar ${dmy(radar.kho.date, en)} · dry season`,
          legendVi: `Cùng quỹ đạo · ${radar.kho.water_pct.toLocaleString("vi")}% khung dưới ngưỡng nước (gần như chỉ còn sông)`,
          legendEn: `Same orbit · ${radar.kho.water_pct}% of the frame below the water threshold (almost only the river)` },
      ],
      spots: [
        { x: 50, y: 50, icon: MapPin, plot: true, vi: "Thửa mẫu — ruộng UNOSAT ghi ngập", en: "Sample plot — UNOSAT-mapped flooding",
          tVi: "Bản đồ ngập UNOSAT ngày 10/9/2024 ghi điểm này ngập. Radar 12/9 thấy nước phủ cả vùng ruộng; lịch sử nước của thửa đếm 5 đợt trong mùa lũ từ 2017.",
          tEn: "The UNOSAT flood map of 10/9/2024 marks this point flooded. Radar on 12/9 sees water across the fields; the plot's water history counts 5 flood-season events since 2017." },
        { x: 63, y: 32, icon: Waves, vi: "Sông — nước thường trực", en: "River — permanent water",
          tVi: "Mặt nước luôn tối trên radar. TerraTwin tính đợt nước so với nền của chính thửa, nên sông không bị đếm thành lũ của ruộng.",
          tEn: "Open water is always dark on radar. TerraTwin measures water events against the plot's own baseline, so the river isn't counted as field flooding." },
        { x: 21, y: 42, icon: Layers, vi: "Làng — radar sáng trắng", en: "Village — bright on radar",
          tVi: "Mái nhà, tường phản xạ sóng mạnh nên sáng trắng. Radar khó thấy nước giữa nhà — vì vậy thửa mẫu chọn trên ruộng, không chọn giữa phố.",
          tEn: "Roofs and walls reflect strongly, so they show white. Radar struggles to see water between houses — which is why sample plots sit on fields, not in town." },
      ] },
    { id: "ndvi", vi: "Lâm Hà · sức sống cây", en: "Lâm Hà · vegetation vigour", base: lh.src, baseDate: lh.date, lat: lh.lat, lon: lh.lon,
      overlays: [
        { id: "ndvi", src: nd.src, vi: `NDVI ${dmy(nd.date, en)} · cùng cảnh`, en: `NDVI ${dmy(nd.date, en)} · same scene`,
          legendVi: "Đỏ = đất trống, mái nhà, nước · vàng = cây thưa · xanh = cây khoẻ, tán dày",
          legendEn: "Red = bare soil, roofs, water · yellow = sparse plants · green = healthy, dense canopy" },
      ],
      spots: [
        { x: 50, y: 50, icon: Sprout, plot: false, vi: "Vườn mẫu EUDR", en: "EUDR sample plot",
          tVi: "Ranh minh hoạ 1 ha quanh một điểm vườn cà phê. Ba bản đồ rừng 2020 bỏ phiếu xem vườn có phá rừng sau 31/12/2020 không.",
          tEn: "An illustrative 1 ha boundary around a coffee-farm point. Three 2020 forest maps vote on whether it was deforested after 31/12/2020." },
        { x: 72, y: 23, icon: Layers, vi: "Mảng đất trống", en: "Bare patch",
          tVi: "NDVI thấp (đỏ) — đất mới làm, chưa có tán cây. Với vườn khai hồ sơ EUDR, mảng như vậy là chỗ đáng kiểm lại theo chuỗi ảnh nhiều năm.",
          tEn: "Low NDVI (red) — freshly cleared soil with no canopy. For a plot filing an EUDR dossier, patches like this deserve a multi-year image check." },
        { x: 96, y: 52, icon: Waves, vi: "Suối", en: "Stream",
          tVi: "Nước có NDVI âm nên đỏ sẫm — khác hẳn vườn cây xanh hai bên.",
          tEn: "Water has negative NDVI, hence dark red — unlike the green orchards on both banks." },
      ] },
  ];

  const [pid, setPid] = useState(PLACES[0].id);
  const place = PLACES.find((p) => p.id === pid)!;
  const [oid, setOid] = useState(place.overlays[0].id);
  const ov = place.overlays.find((o) => o.id === oid) ?? place.overlays[0];
  const [split, setSplit] = useState(50);          // % bề ngang hiện LỚP SO SÁNH (bên trái thanh)
  const [cur, setCur] = useState<{ lat: number; lon: number } | null>(null);
  const [spot, setSpot] = useState<number | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);
  const played = useRef(false);
  // Cỡ khung ảnh: điểm bấm đặt theo khung ẢNH (object-fit: cover có thể cắt hai bên trên màn hẹp), không theo % khung chứa
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = stage.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  // Màn hẹp cắt hai bên ảnh (object-fit: cover): "máy quay" trượt ngang tới điểm đang chọn — focus = object-position x (%),
  // mọi phép tính vị trí điểm / toạ độ dùng CÙNG độ lệch này (rà mã PR #132: điểm ở mép ảnh bị cắt mất trên điện thoại).
  const [focus, setFocus] = useState(50);
  function frame(w: number, h: number) {
    const boxW = Math.max(w, h * ASPECT), boxH = boxW / ASPECT;
    return { boxW, boxH, offX: (w - boxW) * (focus / 100), offY: (h - boxH) / 2 };
  }
  function spotPos(x: number, y: number) {
    if (!size.w) return { left: `${x}%`, top: `${y}%` };
    const f = frame(size.w, size.h);
    return { left: `${f.offX + (x / 100) * f.boxW}px`, top: `${f.offY + (y / 100) * f.boxH}px` };
  }
  function pick(i: number | null) {
    setSpot(i);
    if (i == null || !size.w) return;
    const boxW = Math.max(size.w, size.h * ASPECT);
    if (boxW <= size.w + 1) return;                                // không bị cắt → không cần trượt
    const want = size.w / 2 - (place.spots[i].x / 100) * boxW;     // độ lệch để điểm ra giữa khung
    setFocus(Math.max(0, Math.min(100, (want / (size.w - boxW)) * 100)));
  }

  // Lần đầu khối lọt vào màn hình: thanh tự gạt qua lại một lượt để người xem biết là kéo được (tắt khi giảm chuyển động).
  useEffect(() => {
    const el = stage.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting || played.current || still) return;
      played.current = true;
      const t0 = performance.now();
      const tick = (now: number) => {
        const k = Math.min(1, (now - t0) / 2600);
        if (dragging.current) return;
        setSplit(50 + 32 * Math.sin(k * Math.PI * 2) * (1 - k * 0.35));
        if (k < 1) requestAnimationFrame(tick); else setSplit(58);
      };
      requestAnimationFrame(tick);
    }, { threshold: 0.5 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  function pctFromEvent(clientX: number) {
    const r = stage.current!.getBoundingClientRect();
    return Math.max(0, Math.min(100, ((clientX - r.left) / r.width) * 100));
  }
  function geo(clientX: number, clientY: number) {
    const r = stage.current!.getBoundingClientRect();
    // Ảnh hiển thị bằng object-fit: cover → tính theo khung ảnh thật (có thể bị cắt hai bên trên màn hẹp, lệch theo focus)
    const f = frame(r.width, r.height);
    const fx = (clientX - r.left - f.offX) / f.boxW, fy = (clientY - r.top - f.offY) / f.boxH;
    const halfH = HALF_W_M / ASPECT;
    const lat = place.lat + ((0.5 - fy) * 2 * halfH) / 111_320;
    const lon = place.lon + ((fx - 0.5) * 2 * HALF_W_M) / (111_320 * Math.cos((place.lat * Math.PI) / 180));
    return { lat, lon };
  }
  function switchPlace(id: string) {
    const p = PLACES.find((x) => x.id === id)!;
    setPid(id); setOid(p.overlays[0].id); setSpot(null); setSplit(55); setFocus(50);
  }

  const s = spot != null ? place.spots[spot] : null;
  return (
    <div className="ll">
      <div className="ll-bar">
        <div className="ll-places" role="tablist" aria-label={t("Nơi", "Place")}>
          {PLACES.map((p) => (
            <button key={p.id} type="button" role="tab" aria-selected={pid === p.id} className={pid === p.id ? "on" : ""} onClick={() => switchPlace(p.id)}>
              {p.id === "yagi" ? <Radar size={15} aria-hidden="true" /> : <Sprout size={15} aria-hidden="true" />} {t(p.vi, p.en)}
            </button>
          ))}
        </div>
        {place.overlays.length > 1 && (
          <div className="ll-ovs" role="group" aria-label={t("Lớp so sánh", "Comparison layer")}>
            {place.overlays.map((o) => (
              <button key={o.id} type="button" aria-pressed={oid === o.id} className={oid === o.id ? "on" : ""} onClick={() => setOid(o.id)}>{t(o.vi, o.en)}</button>
            ))}
          </div>
        )}
      </div>

      <div className="ll-main">
        <div className="ll-stage" ref={stage}
             onPointerMove={(e) => { setCur(geo(e.clientX, e.clientY)); if (dragging.current) setSplit(pctFromEvent(e.clientX)); }}
             onPointerLeave={() => setCur(null)}
             onPointerUp={() => { dragging.current = false; }} onPointerCancel={() => { dragging.current = false; }}>
          <img className="ll-img" src={place.base} alt={t(`Ảnh Sentinel-2 màu thật ${dmy(place.baseDate)}`, `Sentinel-2 true colour ${dmy(place.baseDate, true)}`)}
               width={1200} height={440} loading="lazy" decoding="async" draggable={false} style={{ objectPosition: `${focus}% 50%` }} />
          <img key={ov.src} className="ll-img ll-ov" src={ov.src} alt={t(ov.vi, ov.en)} width={1200} height={440} loading="lazy" decoding="async"
               draggable={false} style={{ clipPath: `inset(0 ${100 - split}% 0 0)`, objectPosition: `${focus}% 50%` }} />
          <span className="ll-scan" aria-hidden="true" />
          <span className="ll-tag l">{t(ov.vi, ov.en)}</span>
          <span className="ll-tag r">{t(`Màu thật · Sentinel-2 ${dmy(place.baseDate)}`, `True colour · Sentinel-2 ${dmy(place.baseDate, true)}`)}</span>

          <div className="ll-handle" style={{ left: `${split}%` }} role="slider" tabIndex={0} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(split)}
               aria-label={t("Kéo để so hai lớp ảnh", "Drag to compare the two layers")}
               onPointerDown={(e) => { dragging.current = true; (e.target as HTMLElement).setPointerCapture?.(e.pointerId); }}
               onPointerUp={() => { dragging.current = false; }} onPointerCancel={() => { dragging.current = false; }}
               onLostPointerCapture={() => { dragging.current = false; }}
               onKeyDown={(e) => { if (e.key === "ArrowLeft") setSplit((v) => Math.max(0, v - 5)); if (e.key === "ArrowRight") setSplit((v) => Math.min(100, v + 5)); }}>
            <span className="ll-knob"><span /><span /></span>
          </div>

          {place.spots.map((p, i) => (
            <button key={`${pid}-${i}`} type="button" className={`ll-spot${spot === i ? " on" : ""}`} style={{ ...spotPos(p.x, p.y), animationDelay: `${i * 0.4}s` }}
                    aria-label={t(p.vi, p.en)} aria-expanded={spot === i} onClick={(e) => { e.stopPropagation(); pick(spot === i ? null : i); }}>
              <span className="ll-ping" aria-hidden="true" /><p.icon size={14} aria-hidden="true" />
            </button>
          ))}

          <div className="ll-hud" aria-hidden="true">
            <Crosshair size={13} />
            {cur ? <span>{cur.lat.toFixed(5)}°N · {cur.lon.toFixed(5)}°E</span> : <span>{place.lat.toFixed(4)}°N · {place.lon.toFixed(4)}°E</span>}
            <span className="ll-hud-scale">≈ 6 km × 2,2 km</span>
          </div>
        </div>

        <aside className={`ll-info${s ? " open" : ""}`} aria-live="polite">
          {s ? (
            <div className="ll-card" key={`${pid}-${spot}`}>
              <button type="button" className="ll-x" onClick={() => pick(null)} aria-label={t("Đóng", "Close")}><X size={16} /></button>
              <span className="ll-card-ic"><s.icon size={20} aria-hidden="true" /></span>
              <b>{t(s.vi, s.en)}</b>
              <p>{t(s.tVi, s.tEn)}</p>
              {s.plot && onOpenPlot && <button type="button" className="hx-btn ll-go" onClick={onOpenPlot}><Waves size={16} aria-hidden="true" /> {t("Mở lịch sử nước của thửa này", "Open this plot's water history")}</button>}
            </div>
          ) : (
            <div className="ll-card idle">
              <span className="ll-card-ic"><Info size={20} aria-hidden="true" /></span>
              <b>{t("Bấm vào các điểm sáng trên ảnh", "Tap the glowing points on the image")}</b>
              <p>{t("Kéo thanh dọc để so lớp vệ tinh với ảnh màu thật. Rê chuột để đọc toạ độ thật.", "Drag the vertical bar to compare the satellite layer with true colour. Hover to read real coordinates.")}</p>
              <ol className="ll-steps">
                {place.spots.map((p, i) => (
                  <li key={i}><button type="button" onClick={() => pick(i)}><p.icon size={14} aria-hidden="true" /> {t(p.vi, p.en)}</button></li>
                ))}
              </ol>
            </div>
          )}
          <p className="ll-legend"><span className={`ll-sw ${ov.id}`} aria-hidden="true" /> {t(ov.legendVi, ov.legendEn)}</p>
        </aside>
      </div>
      <p className="ll-credit">{t("Ảnh chứa dữ liệu Copernicus Sentinel-1/-2 đã xử lý · Microsoft Planetary Computer", "Contains modified Copernicus Sentinel-1/-2 data · Microsoft Planetary Computer")}</p>
    </div>
  );
}
