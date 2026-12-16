"use client";

/**
 * BẢN ĐỒ DANH MỤC (9/12/2026, trang /danh-muc) — mọi thửa đã lưu trên ảnh vệ tinh, tô màu theo mức cảnh báo của lượt rà soát
 * gần nhất, viền xanh khi radar từng thấy nước. Bấm một chấm → mở thửa đó. Cùng nền ảnh ESRI với bản đồ chính (đã có trong CSP).
 */
import { useEffect, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import { useLang } from "@/lib/i18n";
import "maplibre-gl/dist/maplibre-gl.css";

export type MapPlot = { id: number; name: string; lat: number; lon: number; level: string; wet: boolean };

const COLOR: Record<string, string> = { danger: "#c2412e", warning: "#d68a1c", safe: "#2e9e67", unknown: "#8a96a0" };

export default function PortfolioMap({ plots, onOpen, label }: { plots: MapPlot[]; onOpen: (p: MapPlot) => void; label: string }) {
  const { t } = useLang();
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);

  useEffect(() => {
    if (!box.current || plots.length === 0) return;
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
      center: [plots[0].lon, plots[0].lat], zoom: 6, attributionControl: { compact: true },
      // bản đồ nằm giữa trang dài (/hom-nay, /danh-muc): cuộn chuột cuộn TRANG; phóng = Ctrl/⌘ + cuộn (v1.19, như v1.16.2)
      cooperativeGestures: true,
      locale: {
        "CooperativeGesturesHandler.WindowsHelpText": t("Giữ Ctrl và cuộn để phóng to bản đồ", "Use Ctrl + scroll to zoom the map"),
        "CooperativeGesturesHandler.MacHelpText": t("Giữ ⌘ và cuộn để phóng to bản đồ", "Use ⌘ + scroll to zoom the map"),
        "CooperativeGesturesHandler.MobileHelpText": t("Dùng hai ngón tay để di chuyển bản đồ", "Use two fingers to move the map"),
      },
    });
    trackReady(map);                      // không có thì whenStyleReady sau lần nạp đầu không chạy (rà mã PR #81)
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    const fc = {
      type: "FeatureCollection" as const,
      features: plots.map((p) => ({ type: "Feature" as const, id: p.id,
        properties: { id: p.id, name: p.name, color: COLOR[p.level] ?? COLOR.unknown, wet: p.wet ? 1 : 0 },
        geometry: { type: "Point" as const, coordinates: [p.lon, p.lat] } })),
    };
    whenStyleReady(map, () => {
      map.addSource("plots", { type: "geojson", data: fc });
      map.addLayer({ id: "plots-ring", type: "circle", source: "plots", filter: ["==", ["get", "wet"], 1],
                     paint: { "circle-radius": 13, "circle-color": "rgba(0,0,0,0)", "circle-stroke-width": 3, "circle-stroke-color": "#4fb3ff" } });
      map.addLayer({ id: "plots-dot", type: "circle", source: "plots",
                     paint: { "circle-radius": 8, "circle-color": ["get", "color"], "circle-stroke-width": 2, "circle-stroke-color": "#ffffff" } });
      // vùng chạm vô hình bán kính 14 px (≥ 24 px theo WCAG 2.5.8) — chấm 16 px khó chạm trên điện thoại (rà mã PR #84)
      map.addLayer({ id: "plots-hit", type: "circle", source: "plots", paint: { "circle-radius": 14, "circle-color": "#000000", "circle-opacity": 0.01 } });
      // (không lớp chữ: kiểu bản đồ không có nguồn glyph — tên thửa nằm trong bảng ngay dưới bản đồ)
      const b = new maplibregl.LngLatBounds();
      plots.forEach((p) => b.extend([p.lon, p.lat]));
      map.fitBounds(b, { padding: 60, maxZoom: 13, duration: 0 });
      map.on("click", "plots-hit", (e) => {
        const id = Number(e.features?.[0]?.properties?.id);
        const p = plots.find((x) => x.id === id);
        if (p) onOpen(p);
      });
      map.on("mouseenter", "plots-hit", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "plots-hit", () => { map.getCanvas().style.cursor = ""; });
    });
    return () => { map.remove(); mapRef.current = null; };
  }, [plots, onOpen]);

  // role="region", không phải "img": bản đồ có nút phóng to/thu nhỏ bấm được — axe 14/12 bắt "nested-interactive" ở /batch
  return <div ref={box} className="pd-map" role="region" aria-label={label} />;
}
