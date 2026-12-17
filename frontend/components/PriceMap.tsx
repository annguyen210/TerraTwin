"use client";

/**
 * BẢN ĐỒ GIÁ RAO ĐẤT × NGẬP (v1.31.0, 17/12/2026 — trang /gia-dat). Huyện tô theo giá rao trung vị lô ≤ 1.000 m² (thang một
 * họ màu vàng → nâu, nhạt = rẻ, đậm = đắt; xám = chưa đủ 20 tin); chấm xanh = điểm radar Sentinel-1 đã thấy nước, chấm trắng =
 * điểm đã đo mà không thấy nước (to theo số đợt). Dữ liệu tĩnh frontend/public/data/gia-huyen.json (ops/price_map.py).
 */
import { useEffect, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";

export type PriceProps = { k: string; d: string; p: string; rp: number; rw: number; rn: number; cy: number; cx: number;
  n?: number; m?: number; lo?: number; hi?: number };
export type PriceFC = { type: "FeatureCollection"; features: { type: "Feature"; geometry: unknown; properties: PriceProps }[] };
export type RadarPoint = { k: string; la: number; lo: number; w: number; n: number; p: string; d: string };

// giá trung vị (triệu/m²) → màu; ngưỡng cố định để cùng màu = cùng mức giá ở mọi nơi
export const BREAKS = [2, 5, 10, 20, 50];
export const RAMP = ["#fff7bc", "#fee391", "#fec44f", "#fe9929", "#d95f0e", "#993404"];
export const NODATA = "#9aa29e";
export const WET = "#1d6fb8";

export default function PriceMap({ fc, points, selected, onSelect, label, showDry }:
  { fc: PriceFC; points: RadarPoint[]; selected: string | null; onSelect: (p: PriceProps) => void; label: string; showDry: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);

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
          labels: { type: "raster", tileSize: 256, maxzoom: 18,
                    tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"] },
        },
        layers: [{ id: "sat", type: "raster", source: "sat", paint: { "raster-saturation": -0.6, "raster-brightness-max": 0.7 } },
                 { id: "labels", type: "raster", source: "labels" }],
      },
      center: [106.3, 16.0], zoom: 4.6, attributionControl: { compact: true },
    });
    trackReady(map);
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const pts = { type: "FeatureCollection" as const, features: points.map((p) => ({ type: "Feature" as const,
      geometry: { type: "Point" as const, coordinates: [p.lo, p.la] }, properties: { w: p.w, n: p.n } })) };
    whenStyleReady(map, () => {
      map.addSource("gh", { type: "geojson", data: fc as never, promoteId: "k",
                            attribution: "Giá rao: tinixai/vietnam-real-estates (CC BY-NC 4.0) · Ranh huyện: geoBoundaries VNM ADM2 2020 (CC BY 3.0 IGO)" });
      const color = ["case", ["has", "m"],
        ["step", ["get", "m"], RAMP[0], BREAKS[0], RAMP[1], BREAKS[1], RAMP[2], BREAKS[2], RAMP[3], BREAKS[3], RAMP[4], BREAKS[4], RAMP[5]],
        NODATA];
      map.addLayer({ id: "gh-fill", type: "fill", source: "gh",
                     paint: { "fill-color": color as never, "fill-opacity": ["case", ["has", "m"], 0.78, 0.25] as never } });
      map.addLayer({ id: "gh-line", type: "line", source: "gh", paint: { "line-color": "#ffffff", "line-width": 0.5, "line-opacity": 0.7 } });
      map.addLayer({ id: "gh-sel", type: "line", source: "gh", filter: ["==", ["get", "k"], ""], paint: { "line-color": "#111", "line-width": 2.5 } });
      map.addSource("rp", { type: "geojson", data: pts as never });
      // kiểm bản xem trước 17/12: 800+ chấm trắng "không thấy nước" phủ kín màu giá → mặc định chỉ hiện chấm xanh, chấm khô
      // nhỏ, mờ và chỉ hiện khi người dùng bật
      map.addLayer({ id: "rp-dry", type: "circle", source: "rp", filter: ["!=", ["get", "w"], 1],
                     layout: { visibility: showDry ? "visible" : "none" },
                     paint: { "circle-radius": 2, "circle-color": "#ffffff", "circle-opacity": 0.6 } });
      map.addLayer({ id: "rp-dot", type: "circle", source: "rp", filter: ["==", ["get", "w"], 1], paint: {
        "circle-radius": ["interpolate", ["linear"], ["get", "n"], 0, 3, 10, 5, 30, 8] as never,
        "circle-color": WET, "circle-stroke-color": "#ffffff", "circle-stroke-width": 1 } });
      map.on("click", "gh-fill", (e) => {
        const p = e.features?.[0]?.properties as PriceProps | undefined;
        if (p) onSelect(p);
      });
      map.on("mouseenter", "gh-fill", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "gh-fill", () => { map.getCanvas().style.cursor = ""; });
    });
    return () => { map.remove(); mapRef.current = null; };
  }, [fc, points, onSelect]);   // eslint-disable-line react-hooks/exhaustive-deps -- showDry đổi bằng setLayoutProperty bên dưới

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => { if (map.getLayer("rp-dry")) map.setLayoutProperty("rp-dry", "visibility", showDry ? "visible" : "none"); });
  }, [showDry]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => { if (map.getLayer("gh-sel")) map.setFilter("gh-sel", ["==", ["get", "k"], selected ?? ""]); });
  }, [selected]);

  // role="region" như AnalogMap / FieldMap: trong khung có nút phóng to/thu nhỏ bấm được (rà mã PR #112); bảng bên dưới là
  // bản đọc được không cần bản đồ
  return <div ref={box} className="fm-map" role="region" aria-label={label} />;
}
