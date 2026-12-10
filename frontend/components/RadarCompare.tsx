"use client";

/**
 * SO SÁNH RADAR TRƯỚC – SAU MỘT ĐỢT NƯỚC (10/12/2026). Hai bản đồ chồng nhau, bản trên cắt theo thanh kéo: trái là cảnh khô
 * gần nhất trước đợt, phải là cảnh ướt nhất của đợt (lib/radarCompare.ts). Ảnh radar Sentinel-1 thật (xám) + lớp nước
 * VV < −18 dB (xanh), ô ảnh tải thẳng từ Planetary Computer như bản đồ chính. Kéo / phóng một bên thì bên kia theo.
 */
import { useEffect, useRef, useState } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import { X } from "lucide-react";
import { waterScene, type WaterScene } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const vnDate = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;

function makeMap(el: HTMLDivElement, s: WaterScene, lat: number, lon: number): maplibregl.Map {
  const map = new maplibregl.Map({
    container: el,
    style: {
      version: 8,
      sources: {
        sat: { type: "raster", tileSize: 256, maxzoom: 18,
               tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"] },
        radar: { type: "raster", tileSize: 256, maxzoom: 14, tiles: [s.radar_tiles], attribution: s.attribution },
        water: { type: "raster", tileSize: 256, maxzoom: 14, tiles: [s.water_tiles] },
        plot: { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [lon, lat] } } },
      },
      layers: [
        { id: "sat", type: "raster", source: "sat" },
        { id: "radar", type: "raster", source: "radar", paint: { "raster-opacity": 0.85 } },
        { id: "water", type: "raster", source: "water" },
        { id: "plot", type: "circle", source: "plot",
          paint: { "circle-radius": 7, "circle-color": "rgba(0,0,0,0)", "circle-stroke-width": 3, "circle-stroke-color": "#ffd23f" } },
      ],
    },
    center: [lon, lat], zoom: 14, attributionControl: { compact: true },
  });
  trackReady(map);                        // không có thì bật/tắt lớp nước sau lần nạp đầu không chạy (rà mã PR #81)
  return map;
}

export default function RadarCompare({ lat, lon, before, after, onClose }:
  { lat: number; lon: number; before: string; after: string; onClose: () => void }) {
  const { t } = useLang();
  const [scenes, setScenes] = useState<{ b: WaterScene; a: WaterScene } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pos, setPos] = useState(50);
  const [water, setWater] = useState(true);
  const [tileErr, setTileErr] = useState(false);
  const leftEl = useRef<HTMLDivElement>(null);
  const rightEl = useRef<HTMLDivElement>(null);
  const maps = useRef<maplibregl.Map[]>([]);

  useEffect(() => {
    let live = true;
    setScenes(null); setErr(null);
    Promise.all([waterScene(lat, lon, before), waterScene(lat, lon, after)])
      .then(([b, a]) => { if (live) setScenes({ b, a }); })
      .catch((e) => { if (live) setErr((e as Error).message); });
    return () => { live = false; };
  }, [lat, lon, before, after]);

  useEffect(() => {
    if (!scenes || !leftEl.current || !rightEl.current) return;
    const L = makeMap(leftEl.current, scenes.b, lat, lon);
    const R = makeMap(rightEl.current, scenes.a, lat, lon);
    maps.current = [L, R];
    setTileErr(false);
    for (const m of [L, R]) m.on("error", (e) => {
      const src = (e as unknown as { sourceId?: string }).sourceId;
      if (src === "radar" || src === "water") setTileErr(true);
    });
    let syncing = false;
    const follow = (from: maplibregl.Map, to: maplibregl.Map) => () => {
      if (syncing) return;
      syncing = true;
      to.jumpTo({ center: from.getCenter(), zoom: from.getZoom(), bearing: from.getBearing(), pitch: from.getPitch() });
      syncing = false;
    };
    L.on("move", follow(L, R));
    R.on("move", follow(R, L));
    return () => { L.remove(); R.remove(); maps.current = []; };
  }, [scenes, lat, lon]);

  useEffect(() => {
    for (const m of maps.current) whenStyleReady(m, () => { if (m.getLayer("water")) m.setLayoutProperty("water", "visibility", water ? "visible" : "none"); });
  }, [water, scenes]);

  return (
    <div className="rc-box" role="group" aria-label={t("So sánh ảnh radar trước và sau đợt nước", "Compare radar images before and after the water event")}>
      <div className="rc-head">
        <b>{t("Radar trước – sau", "Radar before – after")}</b>
        <span>{t(`Trái: ${vnDate(before)} (khô) · Phải: ${vnDate(after)} (ướt nhất của đợt)`, `Left: ${vnDate(before)} (dry) · Right: ${vnDate(after)} (wettest of the event)`)}</span>
        <button type="button" className="wh-off" onClick={onClose} aria-label={t("Đóng so sánh", "Close comparison")}><X size={15} aria-hidden="true" /></button>
      </div>
      {err && <p className="bat-err">{err}</p>}
      {!scenes && !err && <p className="ws-hint" role="status">{t("Đang tải hai cảnh radar…", "Loading the two radar scenes…")}</p>}
      {scenes && (
        <>
          <div className="rc-stage">
            <div ref={leftEl} className="rc-map" />
            <div ref={rightEl} className="rc-map" style={{ clipPath: `inset(0 0 0 ${pos}%)` }} />
            <div className="rc-line" style={{ left: `${pos}%` }} aria-hidden="true" />
            <span className="rc-tag rc-tag-l">{t("TRƯỚC", "BEFORE")} · {vnDate(scenes.b.date)}</span>
            <span className="rc-tag rc-tag-r">{t("SAU", "AFTER")} · {vnDate(scenes.a.date)}</span>
          </div>
          {tileErr && <p className="bat-err" role="alert">{t("Một phần ô ảnh radar không tải được từ Planetary Computer — chỗ trống chỉ còn ảnh nền quang học, KHÔNG phải ảnh radar. Thử mở lại sau.",
                                                               "Some radar tiles failed to load from Planetary Computer — gaps show only the optical basemap, NOT radar. Try again later.")}</p>}
          <label className="rc-slider">
            <span className="sr-only">{t("Kéo để so sánh trước và sau", "Drag to compare before and after")}</span>
            <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(Number(e.target.value))} />
          </label>
          <label className="idx-check"><input type="checkbox" checked={water} onChange={(e) => setWater(e.target.checked)} />
            {t(" Hiện lớp nước (xanh: VV < −18 dB)", " Show water layer (blue: VV < −18 dB)")}</label>
          <p className="doc-note">{scenes.a.legend} {t("Viền vàng: điểm thửa.", "Yellow ring: the plot point.")} {scenes.a.attribution}.</p>
        </>
      )}
    </div>
  );
}
