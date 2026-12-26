"use client";

/**
 * ẢNH ĐẦU TRANG — ảnh Sentinel-2 THẬT của một nơi có thật (23/12/2026). Các trang nhiều số (/kiem, /eudr, /danh-muc,
 * /mo-hinh) trước không có tấm ảnh nào. Không dùng ảnh AI hay ảnh kho: chú thích ghi nơi, ngày chụp, % mây của cảnh và
 * nguồn — đọc từ lib/page-images.json do ops/page_images.py ghi, không gõ tay.
 *
 * v1.39.0 (26/12/2026): ảnh "sống" — rê chuột hiện toạ độ thật dưới con trỏ (tâm + bề ngang khung ~6 km, cùng công thức
 * ops/page_images.py), vệt quét chạy ngang; bấm vào ảnh mở thẻ thông tin cảnh chụp (mã cảnh, ngày, mây, toạ độ) + nút mở hồ
 * sơ thửa ở đúng điểm vừa bấm.
 */
import { useRef, useState } from "react";
import Link from "next/link";
import { Crosshair, MapPin, Satellite, X } from "lucide-react";
import meta from "@/lib/page-images.json";
import { useLang } from "@/lib/i18n";
import { dmy } from "@/lib/vnTime";

export type PageImageName = keyof typeof meta;

const HALF_W_M = 3000;

export default function PageImage({ name }: { name: PageImageName }) {
  const { t, lang } = useLang();
  const m = meta[name];
  const en = lang === "en";
  const place = t(m.place_vi, m.place_en);
  const layer = m.layer === "ndvi" ? t("chỉ số NDVI: đỏ = đất trống, xanh = cây khoẻ", "NDVI: red = bare, green = healthy vegetation")
                                   : t("màu thật", "true colour");
  const box = useRef<HTMLDivElement>(null);
  const [cur, setCur] = useState<{ lat: number; lon: number } | null>(null);
  const [pin, setPin] = useState<{ lat: number; lon: number; x: number; y: number } | null>(null);

  function geo(clientX: number, clientY: number) {
    const r = box.current!.getBoundingClientRect();
    const A = m.w / m.h;
    const bw = Math.max(r.width, r.height * A), bh = bw / A;            // object-fit: cover
    const fx = (clientX - r.left - (r.width - bw) / 2) / bw, fy = (clientY - r.top - (r.height - bh) / 2) / bh;
    const halfH = HALF_W_M / A;
    return {
      lat: m.lat + ((0.5 - fy) * 2 * halfH) / 111_320,
      lon: m.lon + ((fx - 0.5) * 2 * HALF_W_M) / (111_320 * Math.cos((m.lat * Math.PI) / 180)),
      x: ((clientX - r.left) / r.width) * 100, y: ((clientY - r.top) / r.height) * 100,
    };
  }

  return (
    <div className={`pg-img-wrap${pin ? " pinned" : ""}`}>
    <figure className="pg-img live">
      <div ref={box} className="pg-img-stage" role="button" tabIndex={0}
           aria-label={t(`Ảnh vệ tinh ${place} — bấm để xem thông tin cảnh chụp`, `Satellite image of ${place} — click for scene details`)}
           onPointerMove={(e) => { const g = geo(e.clientX, e.clientY); setCur({ lat: g.lat, lon: g.lon }); }}
           onPointerLeave={() => setCur(null)}
           onClick={(e) => setPin(geo(e.clientX, e.clientY))}
           onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setPin({ lat: m.lat, lon: m.lon, x: 50, y: 50 }); } if (e.key === "Escape") setPin(null); }}>
        <img src={m.src} width={m.w} height={m.h} alt={t(`Ảnh vệ tinh Sentinel-2: ${place}`, `Sentinel-2 satellite image: ${place}`)}
             decoding="async" fetchPriority="low" draggable={false} />
        <span className="pg-scan" aria-hidden="true" />
        {pin && <span className="pg-pin" style={{ left: `${pin.x}%`, top: `${pin.y}%` }} aria-hidden="true"><MapPin size={22} /></span>}
        <span className="pg-hud" aria-hidden="true"><Crosshair size={12} /> {(cur ?? m).lat.toFixed(5)}°N · {(cur ?? m).lon.toFixed(5)}°E</span>
      </div>
      <figcaption>
        <b>{place}</b> · Sentinel-2 {dmy(m.date, en)} · {layer} · {t("mây cả cảnh", "scene cloud")} {m.cloud_scene_pct.toLocaleString(en ? "en" : "vi")}%
        · Copernicus / Planetary Computer
      </figcaption>
    </figure>
      {pin && (
        <div className="pg-info" role="dialog" aria-label={t("Thông tin cảnh chụp", "Scene details")}>
          <button type="button" className="ll-x" onClick={() => setPin(null)} aria-label={t("Đóng", "Close")}><X size={16} /></button>
          <span className="ll-card-ic"><Satellite size={18} aria-hidden="true" /></span>
          <div>
            <b>{place}</b>
            <dl>
              <div><dt>{t("Vệ tinh", "Satellite")}</dt><dd>Sentinel-2 L2A · {layer}</dd></div>
              <div><dt>{t("Ngày chụp", "Captured")}</dt><dd>{dmy(m.date, en)}</dd></div>
              <div><dt>{t("Mây cả cảnh", "Scene cloud")}</dt><dd>{m.cloud_scene_pct.toLocaleString(en ? "en" : "vi")}%</dd></div>
              <div><dt>{t("Điểm vừa bấm", "Point clicked")}</dt><dd className="mono">{pin.lat.toFixed(5)}, {pin.lon.toFixed(5)}</dd></div>
              <div><dt>{t("Mã cảnh", "Scene ID")}</dt><dd className="mono pg-scene">{m.scene}</dd></div>
            </dl>
          </div>
          <Link prefetch={false} className="hx-btn ll-go" href={`/plot/${pin.lat.toFixed(5)},${pin.lon.toFixed(5)}`}>
            <MapPin size={16} aria-hidden="true" /> {t("Mở hồ sơ thửa ở điểm này", "Open the plot record here")}</Link>
        </div>
      )}
    </div>
  );
}
