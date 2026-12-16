"use client";

/**
 * BẢN ĐỒ NƠI GIỐNG THỬA NÀY (đợt E, 14/12/2026). Hai khung trên cùng một bản đồ:
 *  • "Quanh thửa" — ảnh độ giống AlphaEarth 2025 (±1,2 km, mỗi điểm ảnh 10 m) phủ lên ảnh vệ tinh: càng đậm càng giống thửa.
 *  • "Cả nước"    — 8 nơi giống nhất trong 1 098 điểm đã đo radar: chấm xanh nước = radar từng thấy nước phủ, xám = chưa.
 * Bấm chấm → mở hồ sơ nơi đó.
 */
import { useEffect, useMemo, useRef } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import type { AnalogPlace } from "@/lib/api";
import { WATER, DRY } from "@/lib/analogColors";
import { useLang } from "@/lib/i18n";

export default function AnalogMap({ lat, lon, local, places, view, label }: {
  lat: number; lon: number; local: { png: string; bounds: [number, number, number, number] } | null;
  places: AnalogPlace[]; view: "local" | "national"; label: string;
}) {
  const { t } = useLang();
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const viewRef = useRef(view);                    // ảnh độ giống nạp xong SAU khi dựng bản đồ → cần khung đang chọn lúc đó
  viewRef.current = view;
  const key = useMemo(() => JSON.stringify([lat, lon, local?.bounds, places.map((p) => [p.key, p.lat, p.lon, p.water_seen])]),
                      [lat, lon, local, places]);

  const fit = (map: maplibregl.Map, v: "local" | "national") => {
    if (v === "local" && local) {
      const [w, s, e, n] = local.bounds;
      map.fitBounds([[w, s], [e, n]], { padding: 10, duration: 0 });
    } else {
      const b = new maplibregl.LngLatBounds([lon, lat], [lon, lat]);
      places.forEach((p) => b.extend([p.lon, p.lat]));
      map.fitBounds(b, { padding: 40, maxZoom: 9, duration: 0 });
    }
    const show = (id: string, on: boolean) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
    show("sim", v === "local");
    show("places", v === "national");
    show("places-hit", v === "national");
  };

  useEffect(() => {
    if (!box.current) return;
    const map = new maplibregl.Map({
      container: box.current,
      style: {
        version: 8,
        sources: {
          sat: { type: "raster", tileSize: 256, maxzoom: 18,
                 tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
                 attribution: "Esri, Vantor (Maxar), Earthstar Geographics · AlphaEarth Foundations (Google, Google DeepMind)" },
        },
        layers: [{ id: "sat", type: "raster", source: "sat", paint: { "raster-opacity": 0.85 } }],
      },
      center: [lon, lat], zoom: 13, attributionControl: { compact: true },
      // Bản đồ nằm giữa trang dài: cuộn chuột qua bản đồ phải cuộn TRANG, không phóng bản đồ (kiểm Chrome 14/12/2026: cuộn
      // lên bị kẹt ở bản đồ). Phóng = Ctrl/⌘ + cuộn hoặc nút +/−; điện thoại = hai ngón.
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
    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: "rn-pop" });
    const byKey = new Map(places.map((p) => [p.key, p]));
    whenStyleReady(map, () => {
      if (local) {
        // Kiểm production 14/12/2026: nguồn "image" với url data: → MapLibre tải bằng fetch → CSP connect-src chặn
        // (AJAXError "Failed to fetch") → bản đồ chỉ còn ảnh vệ tinh, KHÔNG có lớp độ giống. Không nới connect-src: nạp ảnh
        // qua <img> (img-src cho data:), vẽ lên canvas rồi dùng nguồn "canvas" — không có yêu cầu mạng nào.
        const [w, s, e, n] = local.bounds;
        const img = new Image();
        img.onload = () => {
          if (mapRef.current !== map || map.getSource("sim")) return;
          const cv = document.createElement("canvas");
          cv.width = img.naturalWidth;
          cv.height = img.naturalHeight;
          cv.getContext("2d")?.drawImage(img, 0, 0);
          map.addSource("sim", { type: "canvas", canvas: cv, animate: false, coordinates: [[w, n], [e, n], [e, s], [w, s]] });
          map.addLayer({ id: "sim", type: "raster", source: "sim", paint: { "raster-opacity": 0.9, "raster-resampling": "nearest" } },
                       map.getLayer("places") ? "places" : undefined);              // dưới chấm nơi giống + chấm thửa
          map.setLayoutProperty("sim", "visibility", viewRef.current === "local" ? "visible" : "none");
        };
        img.src = local.png;
      }
      map.addSource("places", { type: "geojson", data: { type: "FeatureCollection", features: places.map((p) => ({
        type: "Feature" as const, properties: { key: p.key, color: p.water_seen ? WATER : DRY },
        geometry: { type: "Point" as const, coordinates: [p.lon, p.lat] } })) } });
      map.addLayer({ id: "places", type: "circle", source: "places",
                     paint: { "circle-radius": 8, "circle-color": ["get", "color"], "circle-stroke-width": 2, "circle-stroke-color": "#ffffff" } });
      map.addLayer({ id: "places-hit", type: "circle", source: "places", paint: { "circle-radius": 16, "circle-color": "#000000", "circle-opacity": 0.01 } });
      map.addSource("plot", { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [lon, lat] } } });
      map.addLayer({ id: "plot", type: "circle", source: "plot",
                     paint: { "circle-radius": 7, "circle-color": "#ffffff", "circle-stroke-width": 3, "circle-stroke-color": "#111111" } });
      fit(map, view);
      map.on("mousemove", "places-hit", (e) => {
        const p = byKey.get(String(e.features?.[0]?.properties?.key));
        if (!p) return;
        map.getCanvas().style.cursor = "pointer";
        const el = document.createElement("div");
        const b = document.createElement("b");
        b.textContent = `${p.district}, ${p.province}`;
        const s = document.createElement("div");
        s.textContent = `${Math.round(p.similarity * 100)} % · ${p.n_events}/${p.n_scenes}`;
        el.append(b, s);
        popup.setLngLat([p.lon, p.lat]).setDOMContent(el).addTo(map);
      });
      map.on("mouseleave", "places-hit", () => { map.getCanvas().style.cursor = ""; popup.remove(); });
      map.on("click", "places-hit", (e) => {
        const p = byKey.get(String(e.features?.[0]?.properties?.key));
        if (p) window.location.href = `/plot/${p.lat.toFixed(5)},${p.lon.toFixed(5)}`;
      });
    });
    return () => { popup.remove(); map.remove(); mapRef.current = null; };
    // dựng lại theo `key` (vị trí, ảnh, danh sách) — đổi khung nhìn chỉ đổi lớp hiện + khung, không dựng lại
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    const map = mapRef.current;
    if (map) whenStyleReady(map, () => fit(map, view));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view]);

  return <div ref={box} className="pd-map an-map" role="region" aria-label={label} />;   // có nút bấm bên trong → region, không phải img
}
