"use client";

/**
 * BẢN ĐỒ SỔ LŨ CÔNG KHAI (10/12/2026, trang /ban-do-lu) — ranh huyện (ADM2 2020) của từng bài báo ghi ngập trong sổ lũ, tô
 * theo năm. Bấm một vùng → chọn bài đó. Dữ liệu: OGC API – Features `flood-reports` của chính TerraTwin.
 */
import { useEffect, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";

export type FloodFeature = { type: "Feature"; id: string | number; geometry: unknown;
  properties: { publisher: string; published: string; url: string; flood_from?: string; flood_to?: string; provinces?: string[];
                districts?: string[]; summary_vi?: string; summary_en?: string } };

export const yearColor = (y: number) => {
  // 2017 → 2026: xanh nhạt → xanh đậm → tím (năm gần hơn đậm hơn)
  const stops = ["#9ecae1", "#6baed6", "#4292c6", "#2171b5", "#08519c", "#3f2b96", "#5b2a86", "#7a1f78", "#9b1b5a", "#b3143b"];
  return stops[Math.max(0, Math.min(stops.length - 1, y - 2017))];
};

export default function FloodRegistryMap({ features, selected, onSelect, label }:
  { features: FloodFeature[]; selected: (string | number)[]; onSelect: (ids: string[]) => void; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);

  useEffect(() => {
    if (!box.current || !features.length) return;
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
        layers: [{ id: "sat", type: "raster", source: "sat", paint: { "raster-saturation": -0.4, "raster-brightness-max": 0.75 } },
                 { id: "labels", type: "raster", source: "labels" }],
      },
      center: [106.5, 16.2], zoom: 4.6, attributionControl: { compact: true },
    });
    trackReady(map);                      // không có thì chọn bài sau lần nạp đầu không tô viền (rà mã PR #81)
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const fc = { type: "FeatureCollection" as const,
      features: features.map((f, i) => ({ ...f, id: i, properties: { ...f.properties, fid: String(f.id), color: yearColor(Number(f.properties.published.slice(0, 4))) } })) };
    whenStyleReady(map, () => {
      // Ranh huyện: geoBoundaries VNM ADM2 2020 — CC BY 3.0 IGO, phải ghi nguồn (rà mã PR #81)
      map.addSource("fr", { type: "geojson", data: fc as never,
                            attribution: "Ranh huyện: geoBoundaries VNM ADM2 2020 (Chính phủ Việt Nam qua HDX, CC BY 3.0 IGO)" });
      map.addLayer({ id: "fr-fill", type: "fill", source: "fr", paint: { "fill-color": ["get", "color"], "fill-opacity": 0.55 } });
      map.addLayer({ id: "fr-line", type: "line", source: "fr", paint: { "line-color": "#ffffff", "line-width": 0.8, "line-opacity": 0.8 } });
      map.addLayer({ id: "fr-sel", type: "line", source: "fr", filter: ["==", ["get", "fid"], ""],
                     paint: { "line-color": "#ffd23f", "line-width": 3 } });
      // Một huyện có thể nằm trong nhiều bài (vd Quảng Điền) — trả HẾT các bài tại điểm bấm, không chỉ bài trên cùng (rà mã PR #81)
      map.on("click", "fr-fill", (e) => {
        const ids = [...new Set((e.features ?? []).map((f) => String(f.properties?.fid)).filter((x) => x && x !== "undefined"))];
        if (ids.length) onSelect(ids);
      });
      map.on("mouseenter", "fr-fill", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "fr-fill", () => { map.getCanvas().style.cursor = ""; });
    });
    return () => { map.remove(); mapRef.current = null; };
  }, [features, onSelect]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => {
      if (map.getLayer("fr-sel")) map.setFilter("fr-sel", ["in", ["get", "fid"], ["literal", selected.map(String)]]);
    });
  }, [selected]);

  return <div ref={box} className="fm-map" role="img" aria-label={label} />;
}
