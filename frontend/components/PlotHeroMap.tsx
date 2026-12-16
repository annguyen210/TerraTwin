"use client";

/**
 * BẢN ĐỒ ĐẦU SỔ TAY THỬA (v1.17, 14/12/2026) — kiểm Chrome: trang thửa mở ra chỉ có toạ độ và chữ, không thấy mảnh đất. Nay
 * màn đầu là ảnh vệ tinh của chính thửa: chấm thửa + KHUNG ĐO radar (200 × 200 m — đúng ô mà lịch sử nước đọc ảnh Sentinel-1)
 * + lớp "giống thửa" AlphaEarth khi khối Nơi giống thửa này đã tải xong (bật/tắt). Cuộn trang không bị bản đồ giữ lại.
 * v1.18: TUA LẠI — `scene` = cảnh radar Sentinel-1 thật của ngày ướt nhất một đợt (GET /api/water/scene): ảnh radar xám +
 * mặt nạ nước xanh (VV < −18 dB) phủ lên ảnh vệ tinh, đổi theo từng đợt.
 */
import { useEffect, useMemo, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import { useLang } from "@/lib/i18n";
import type { WaterScene } from "@/lib/api";

const FRAME_M = 100;                     // services/water_history.py RADIUS_M — nửa cạnh khung đo radar

export default function PlotHeroMap({ lat, lon, overlay, showOverlay, scene, onSceneError, label }: {
  lat: number; lon: number; overlay: { png: string; bounds: [number, number, number, number] } | null;
  showOverlay: boolean; scene?: WaterScene | null; onSceneError?: () => void; label: string;
}) {
  const { t } = useLang();
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const showRef = useRef(showOverlay);
  showRef.current = showOverlay;
  const errRef = useRef(onSceneError);
  errRef.current = onSceneError;
  const frame = useMemo(() => {
    const dlat = FRAME_M / 111_320, dlon = FRAME_M / (111_320 * Math.max(0.2, Math.cos((lat * Math.PI) / 180)));
    return [[lon - dlon, lat - dlat], [lon + dlon, lat - dlat], [lon + dlon, lat + dlat], [lon - dlon, lat + dlat], [lon - dlon, lat - dlat]];
  }, [lat, lon]);

  useEffect(() => {
    if (!box.current) return;
    const map = new maplibregl.Map({
      container: box.current,
      style: {
        version: 8,
        sources: {
          sat: { type: "raster", tileSize: 256, maxzoom: 18,
                 tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
                 attribution: "Esri, Vantor (Maxar), Earthstar Geographics" },
        },
        layers: [{ id: "sat", type: "raster", source: "sat" }],
      },
      center: [lon, lat], zoom: 15.2, attributionControl: { compact: true },
      cooperativeGestures: true,
      locale: {
        "CooperativeGesturesHandler.WindowsHelpText": t("Giữ Ctrl và cuộn để phóng to bản đồ", "Use Ctrl + scroll to zoom the map"),
        "CooperativeGesturesHandler.MacHelpText": t("Giữ ⌘ và cuộn để phóng to bản đồ", "Use ⌘ + scroll to zoom the map"),
        "CooperativeGesturesHandler.MobileHelpText": t("Dùng hai ngón tay để di chuyển bản đồ", "Use two fingers to move the map"),
      },
    });
    mapRef.current = map;
    trackReady(map);
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    // khung bản đồ cao theo cột ô số bên cạnh (CSS) — báo MapLibre vẽ lại khi khung đổi cỡ
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => map.resize()) : null;
    if (ro && box.current) ro.observe(box.current);
    // ô ảnh radar / mặt nạ nước tải hỏng → báo lên để chú thích không còn gọi bản đồ là "ảnh radar" (rà mã PR #95)
    map.on("error", (e) => {
      const id = (e as unknown as { sourceId?: string }).sourceId;
      if (id === "tl-radar" || id === "tl-water") errRef.current?.();
    });
    whenStyleReady(map, () => {
      map.addSource("frame", { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: frame } } });
      map.addLayer({ id: "frame", type: "line", source: "frame", paint: { "line-color": "#ffffff", "line-width": 2, "line-dasharray": [2, 1.5] } });
      map.addSource("plot", { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [lon, lat] } } });
      map.addLayer({ id: "plot", type: "circle", source: "plot",
                     paint: { "circle-radius": 7, "circle-color": "#ffffff", "circle-stroke-width": 3, "circle-stroke-color": "#111111" } });
    });
    return () => { ro?.disconnect(); map.remove(); mapRef.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lat, lon]);

  // Tua lại: thay cảnh radar theo đợt đang chiếu; tắt tua lại (scene = null) thì gỡ lớp và về khung thửa.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => {
      for (const id of ["tl-water", "tl-radar"]) {
        if (map.getLayer(id)) map.removeLayer(id);
        if (map.getSource(id)) map.removeSource(id);
      }
      if (!scene) return;
      const before = map.getLayer("frame") ? "frame" : undefined;
      map.addSource("tl-radar", { type: "raster", tileSize: 256, maxzoom: 14, tiles: [scene.radar_tiles], attribution: scene.attribution });
      map.addSource("tl-water", { type: "raster", tileSize: 256, maxzoom: 14, tiles: [scene.water_tiles] });
      map.addLayer({ id: "tl-radar", type: "raster", source: "tl-radar", paint: { "raster-opacity": 0.8 } }, before);
      map.addLayer({ id: "tl-water", type: "raster", source: "tl-water" }, before);
      const z = map.getZoom();
      if (z > 14.8 || z < 12.5) map.easeTo({ center: [lon, lat], zoom: 14.3, duration: 500 });
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scene]);

  // Lớp giống thửa: nguồn canvas (ảnh data: qua <img>) — nguồn "image" bị CSP connect-src chặn (xem AnalogMap, v1.16.2).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !overlay) return;
    const [w, s, e, n] = overlay.bounds;
    const img = new Image();
    img.onload = () => whenStyleReady(map, () => {
      if (mapRef.current !== map || map.getSource("sim")) return;
      const cv = document.createElement("canvas");
      cv.width = img.naturalWidth;
      cv.height = img.naturalHeight;
      cv.getContext("2d")?.drawImage(img, 0, 0);
      map.addSource("sim", { type: "canvas", canvas: cv, animate: false, coordinates: [[w, n], [e, n], [e, s], [w, s]] });
      map.addLayer({ id: "sim", type: "raster", source: "sim", paint: { "raster-opacity": 0.85, "raster-resampling": "nearest" } },
                   map.getLayer("frame") ? "frame" : undefined);
      map.setLayoutProperty("sim", "visibility", showRef.current ? "visible" : "none");
      if (showRef.current) map.fitBounds([[w, s], [e, n]], { padding: 8, duration: 0 });
    });
    img.src = overlay.png;
  }, [overlay]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => {
      if (!map.getLayer("sim")) return;
      map.setLayoutProperty("sim", "visibility", showOverlay ? "visible" : "none");
      if (showOverlay && overlay) {
        const [w, s, e, n] = overlay.bounds;
        map.fitBounds([[w, s], [e, n]], { padding: 8, duration: 400 });
      } else {
        map.easeTo({ center: [lon, lat], zoom: 15.2, duration: 400 });
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showOverlay]);

  return <div ref={box} className="pd-map ph-map" role="region" aria-label={label} />;   // có nút bấm bên trong → region, không phải img
}
