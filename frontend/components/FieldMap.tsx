"use client";

/**
 * BẢN ĐỒ LỘ TRÌNH THỰC ĐỊA (10/12/2026, trang /thuc-dia) — mỗi đội một màu: đường đi (điểm tập kết → các thửa → về), điểm dừng
 * đánh số theo thứ tự đi, điểm tập kết ★. Số thứ tự là marker HTML (kiểu bản đồ không có nguồn glyph cho lớp chữ). Nền ảnh ESRI
 * như bản đồ danh mục.
 */
import { useEffect, useMemo, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import { TEAM_COLORS, type FieldRoute } from "@/lib/fieldTeams";

export default function FieldMap({ routes, label }: { routes: FieldRoute[]; label: string }) {
  const box = useRef<HTMLDivElement>(null);
  const stopEls = useRef(new Map<number, HTMLDivElement>());
  // Bản đồ chỉ dựng lại khi HÌNH lộ trình đổi; đánh dấu "đã hỏi" chỉ đổi lớp của marker — không mất góc nhìn, không tải lại
  // ảnh nền (rà mã PR #85).
  const geo = useMemo(() => JSON.stringify(routes.map((r) => [r.team, r.depot.lat, r.depot.lon, r.stops.map((s) => [s.id, s.lat, s.lon])])), [routes]);

  useEffect(() => {
    if (!box.current || !routes.length) return;
    const first = routes[0].stops[0] ?? routes[0].depot;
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
        layers: [{ id: "sat", type: "raster", source: "sat" }, { id: "labels", type: "raster", source: "labels", maxzoom: 15 }],
      },
      center: [first.lon, first.lat], zoom: 9, attributionControl: { compact: true },
    });
    trackReady(map);
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const markers: maplibregl.Marker[] = [];
    whenStyleReady(map, () => {
      const b = new maplibregl.LngLatBounds();
      routes.forEach((r, k) => {
        const color = TEAM_COLORS[k % TEAM_COLORS.length];
        const line = [[r.depot.lon, r.depot.lat], ...r.stops.map((s) => [s.lon, s.lat]), [r.depot.lon, r.depot.lat]];
        map.addSource(`route-${k}`, { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: line } } });
        map.addLayer({ id: `route-${k}-halo`, type: "line", source: `route-${k}`, paint: { "line-color": "#ffffff", "line-width": 6, "line-opacity": 0.8 } });
        map.addLayer({ id: `route-${k}`, type: "line", source: `route-${k}`, paint: { "line-color": color, "line-width": 3 } });
        line.forEach((c) => b.extend(c as [number, number]));
        const dep = document.createElement("div");
        dep.className = "fm-depot";
        dep.style.background = color;
        dep.textContent = "★";
        dep.title = `Đội ${r.team}: điểm tập kết`;
        markers.push(new maplibregl.Marker({ element: dep }).setLngLat([r.depot.lon, r.depot.lat]).addTo(map));
        r.stops.forEach((s, i) => {
          const el = document.createElement("div");
          el.className = `fm-stop${s.done ? " done" : ""}`;
          stopEls.current.set(s.id, el);
          el.style.borderColor = color;
          el.textContent = String(i + 1);
          el.title = `${r.team}.${i + 1} ${s.name}`;
          markers.push(new maplibregl.Marker({ element: el }).setLngLat([s.lon, s.lat]).addTo(map));
        });
      });
      map.fitBounds(b, { padding: 50, maxZoom: 14, duration: 0 });
    });
    const els = stopEls.current;
    return () => { markers.forEach((m) => m.remove()); els.clear(); map.remove(); };
    // routes đọc trong lúc dựng; dựng lại theo `geo` (hình lộ trình), không theo trạng thái điểm dừng
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [geo]);

  useEffect(() => {
    routes.forEach((r) => r.stops.forEach((s) => stopEls.current.get(s.id)?.classList.toggle("done", s.done)));
  }, [routes]);

  return <div ref={box} className="pd-map fm-map" role="region" aria-label={label} />;   // có nút bấm bên trong → region, không phải img
}
