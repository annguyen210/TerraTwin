"use client";

/**
 * BẢN ĐỒ MẠNG NGẬP CÙNG NHAU (11/12/2026, /danh-muc → Rủi ro tương quan) — đường nối hai thửa có đợt nước trong cùng năm (dày
 * theo trọng số Jaccard), chấm tô theo nhóm rủi ro (Louvain), to theo PageRank. Rê chuột lên chấm: tên, nhóm, năm có nước.
 * Màu do trang truyền vào (colorOf): bước tối của bảng màu phân loại đã kiểm, 4 nhóm đông nhất có màu, còn lại xám — trùng
 * với bảng nhóm bên dưới.
 */
import { useEffect, useMemo, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";

export type NetNode = { id: number; name: string; lat: number; lon: number; community?: number; pagerank?: number; flood_years: number[] };
export type NetEdge = { a: number; b: number; weight: number; years: number[] };

export default function NetworkMap({ nodes, edges, label, groupName, colorOf }:
  { nodes: NetNode[]; edges: NetEdge[]; label: string; groupName: (c: number) => string; colorOf: (n: NetNode) => string }) {
  const box = useRef<HTMLDivElement>(null);
  // mọi trường dùng để vẽ nằm trong khoá — làm mới ra cạnh / nhóm khác thì dựng lại, không để đường cũ (rà mã PR #86)
  const key = useMemo(() => JSON.stringify([nodes.map((n) => [n.id, n.name, n.lat, n.lon, n.community, n.pagerank, colorOf(n), n.flood_years]),
                                            edges.map((e) => [e.a, e.b, e.weight])]), [nodes, edges, colorOf]);

  useEffect(() => {
    if (!box.current || !nodes.length) return;
    const byId = new Map(nodes.map((n) => [n.id, n]));
    const prMax = Math.max(...nodes.map((n) => n.pagerank ?? 0), 1e-9);
    const map = new maplibregl.Map({
      container: box.current,
      style: {
        version: 8,
        sources: {
          sat: { type: "raster", tileSize: 256, maxzoom: 18,
                 tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
                 attribution: "Esri, Vantor (Maxar), Earthstar Geographics" },
        },
        layers: [{ id: "sat", type: "raster", source: "sat", paint: { "raster-opacity": 0.75 } }],
      },
      center: [nodes[0].lon, nodes[0].lat], zoom: 8, attributionControl: { compact: true },
    });
    trackReady(map);
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: "rn-pop" });
    whenStyleReady(map, () => {
      map.addSource("edges", { type: "geojson", data: { type: "FeatureCollection", features: edges.flatMap((e) => {
        const a = byId.get(e.a), b = byId.get(e.b);
        return a && b ? [{ type: "Feature" as const, properties: { w: e.weight }, geometry: { type: "LineString" as const, coordinates: [[a.lon, a.lat], [b.lon, b.lat]] } }] : [];
      }) } });
      map.addLayer({ id: "edges", type: "line", source: "edges",
                     paint: { "line-color": "#ffffff", "line-opacity": ["interpolate", ["linear"], ["get", "w"], 0, 0.25, 1, 0.9],
                              "line-width": ["interpolate", ["linear"], ["get", "w"], 0, 1, 1, 5] } });
      map.addSource("nodes", { type: "geojson", data: { type: "FeatureCollection", features: nodes.map((n) => ({
        type: "Feature" as const, properties: { id: n.id, color: colorOf(n), r: 7 + 9 * ((n.pagerank ?? 0) / prMax) },
        geometry: { type: "Point" as const, coordinates: [n.lon, n.lat] } })) } });
      map.addLayer({ id: "nodes", type: "circle", source: "nodes",
                     paint: { "circle-radius": ["get", "r"], "circle-color": ["get", "color"], "circle-stroke-width": 2, "circle-stroke-color": "#ffffff" } });
      map.addLayer({ id: "nodes-hit", type: "circle", source: "nodes", paint: { "circle-radius": 16, "circle-color": "#000000", "circle-opacity": 0.01 } });
      const b = new maplibregl.LngLatBounds();
      nodes.forEach((n) => b.extend([n.lon, n.lat]));
      map.fitBounds(b, { padding: 50, maxZoom: 13, duration: 0 });
      map.on("mousemove", "nodes-hit", (e) => {
        const n = byId.get(Number(e.features?.[0]?.properties?.id));
        if (!n) return;
        map.getCanvas().style.cursor = "pointer";
        const el = document.createElement("div");
        const t = document.createElement("b");
        t.textContent = n.name;
        const s = document.createElement("div");
        s.textContent = `${groupName(n.community ?? 0)} · ${n.flood_years.length ? n.flood_years.join(", ") : "—"}`;
        el.append(t, s);
        popup.setLngLat([n.lon, n.lat]).setDOMContent(el).addTo(map);
      });
      map.on("mouseleave", "nodes-hit", () => { map.getCanvas().style.cursor = ""; popup.remove(); });
      map.on("click", "nodes-hit", (e) => {
        const n = byId.get(Number(e.features?.[0]?.properties?.id));
        if (n) window.location.href = `/plot/${n.lat.toFixed(5)},${n.lon.toFixed(5)}`;
      });
    });
    return () => { popup.remove(); map.remove(); };
    // dựng lại theo `key` (nút, nhóm, số cạnh) — không theo mỗi lần trang vẽ lại
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return <div ref={box} className="pd-map rn-map" role="region" aria-label={label} />;   // có nút bấm bên trong → region, không phải img
}
