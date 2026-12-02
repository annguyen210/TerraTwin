"use client";
import { MapPin, Mountain, Waves } from "lucide-react";

import { useEffect, useRef, useState } from "react";
import maplibregl, { trackReady, whenStyleReady } from "@/lib/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import { useLang } from "@/lib/i18n";
import { autoBoundary, highGround, type HighGround } from "@/lib/api";

type Pt = [number, number]; // [lng, lat]

// A8 — cờ tắt cứng. Xem chú thích ở nút "Tự vẽ ranh thửa" bên dưới.
const AUTO_BOUNDARY_READY = false;

function areaHa(pts: Pt[]): number {
  if (pts.length < 3) return 0;
  const latMean = (pts.reduce((s, p) => s + p[1], 0) / pts.length) * (Math.PI / 180);
  const mLat = 111320;
  const mLon = 111320 * Math.cos(latMean);
  let a = 0;
  for (let i = 0; i < pts.length; i++) {
    const [x1, y1] = pts[i];
    const [x2, y2] = pts[(i + 1) % pts.length];
    a += x1 * mLon * (y2 * mLat) - x2 * mLon * (y1 * mLat);
  }
  return Math.abs(a / 2) / 10000;
}

function centroid(pts: Pt[]): Pt {
  const n = pts.length;
  return [
    pts.reduce((s, p) => s + p[0], 0) / n,
    pts.reduce((s, p) => s + p[1], 0) / n,
  ];
}

type Heat = {
  cells: { lat: number; lon: number; value: number | null; risk: string }[];
  cell_dlat: number;
  cell_dlon: number;
} | null;

const RISK_FILL: Record<string, string> = {
  safe: "#2E9E67",
  warning: "#B07A2E",
  danger: "#C2412E",
  unknown: "#5a6b73",
};

export default function MapView({
  onPick,
  flyTo,
  heat,
  plot,
  radar,
  onMove,
}: {
  onPick: (lat: number, lon: number, areaHa?: number) => void;
  flyTo?: { lat: number; lon: number; key: number } | null;
  heat?: Heat;
  // GĐ2 — ảnh radar Sentinel-1 của một ngày + mặt nạ nước (kéo thanh thời gian trong Lịch sử nước).
  radar?: { radar_tiles: string; water_tiles: string; item: string } | null;
  // GĐ1 — người dùng bắt đầu kéo bản đồ (trang thu tấm trượt điện thoại về nấc thấp để thấy tâm ngắm).
  onMove?: () => void;
  // Ô ĐANG PHÂN TÍCH. Trước đây bản đồ — thứ CHIẾM NHIỀU CHỖ NHẤT trên màn
  // hình — không phản ánh gì cả, kể cả sau khi đã quét xong: nó vẫn là một tấm
  // nền trơn. Người dùng nhìn vào phần lớn nhất của sản phẩm và thấy trống.
  // Khung này cho họ thấy ĐÚNG mảnh đất vừa được chấm, và màu viền nói luôn
  // mức rủi ro cao nhất tìm được.
  plot?: { lat: number; lon: number; spanM: number; risk: string } | null;
}) {
  const { t } = useLang();
  const ref = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const moveRef = useRef<(() => void) | undefined>(undefined);
  useEffect(() => { moveRef.current = onMove; }, [onMove]);
  const ptsRef = useRef<Pt[]>([]);
  const [count, setCount] = useState(0);
  const [autoDrawing, setAutoDrawing] = useState(false);   // A8
  const [autoMsg, setAutoMsg] = useState<string | null>(null);
  // BẢN SAO SỐ 3D (nâng cấp 24/11/2026): địa hình 3D + mô phỏng "nước dâng tới X m" tô theo độ cao.
  const [is3d, setIs3d] = useState(false);
  const [level, setLevel] = useState<number | null>(null);
  // Chỗ cao gần nhất (25/11/2026): Dijkstra trên lưới độ cao quanh thửa — services/high_ground.py.
  const [hg, setHg] = useState<HighGround | null>(null);
  const [hgBusy, setHgBusy] = useState(false);
  async function findHigh() {
    if (!plot || hgBusy) return;
    setHgBusy(true);
    try { setHg(await highGround(plot.lat, plot.lon)); }
    catch (e) { setHg({ available: false, message: (e as Error).message }); }
    finally { setHgBusy(false); }
  }
  useEffect(() => { setHg(null); }, [plot?.lat, plot?.lon]);

  function refresh() {
    const map = mapRef.current;
    if (!map) return;
    const pts = ptsRef.current;
    const dpts = map.getSource("dpts") as maplibregl.GeoJSONSource | undefined;
    const dpoly = map.getSource("dpoly") as maplibregl.GeoJSONSource | undefined;
    dpts?.setData({
      type: "FeatureCollection",
      features: pts.map((p) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: p },
        properties: {},
      })),
    } as any);
    dpoly?.setData({
      type: "FeatureCollection",
      features:
        pts.length >= 3
          ? [
              {
                type: "Feature",
                geometry: { type: "Polygon", coordinates: [[...pts, pts[0]]] },
                properties: {},
              },
            ]
          : [],
    } as any);
    setCount(pts.length);
  }

  useEffect(() => {
    if (!ref.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: ref.current,
      // Nền ẢNH VỆ TINH THẬT (ESRI World Imagery) — thấy tận thửa đất, đúng thông
      // điệp "con mắt cắm vào đất Việt". Không cần API key.
      style: {
        version: 8,
        sources: {
          sat: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            ],
            tileSize: 256,
            // ESRI World Imagery chỉ có ảnh tới ~z18 ở phần lớn Việt Nam (nông
            // thôn/ruộng). Không đặt maxzoom thì zoom sâu hơn sẽ xin tile không
            // tồn tại → ESRI trả tile "Map data not yet available". Đặt maxzoom=18
            // để MapLibre PHÓNG TO tile thật z18 (hơi mờ nhưng là ảnh thật) thay
            // vì báo lỗi.
            maxzoom: 18,
            attribution: "Esri, Vantor (Maxar), Earthstar Geographics — ngày chụp ghi dưới thửa",
          },
          labels: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
            ],
            tileSize: 256,
            maxzoom: 18,
          },
        },
        layers: [
          { id: "sat", type: "raster", source: "sat" },
          // Nhãn ESRI ở Việt Nam chỉ có tới z14 (z15+ là ô trong suốt — đo 16/10/2026 tại Hội An). Khi bay tới zoom
          // sâu, MapLibre phóng to ô z14 làm ảnh giữ chỗ → chữ "Phường…" cao cả trăm điểm ảnh, vỡ hạt. Ẩn lớp nhãn
          // từ z15: ở đó nguồn vốn không có nhãn nào.
          { id: "labels", type: "raster", source: "labels", maxzoom: 15 },
        ],
      },
      center: [106.3, 9.6],
      zoom: 7,
      // Cho phép zoom sâu hơn nguồn ảnh (overzoom): thấy sát thửa đất, ảnh mờ dần
      // nhưng KHÔNG bao giờ hiện tile lỗi.
      maxZoom: 19,
    });
    trackReady(map);
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.on("load", () => {
      // Lớp bản đồ nhiệt nằm DƯỚI các lớp vẽ tay để không che điểm người dùng chọn.
      map.addSource("plot", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "plot-line", type: "line", source: "plot",
        paint: { "line-color": ["get", "color"], "line-width": 2.5, "line-dasharray": [2, 1.5] },
      });
      map.addLayer({
        id: "plot-glow", type: "line", source: "plot",
        paint: { "line-color": ["get", "color"], "line-width": 9, "line-opacity": 0.16 },
      });
      map.addSource("heat", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "heat-fill",
        type: "fill",
        source: "heat",
        paint: { "fill-color": ["get", "color"], "fill-opacity": 0.45 },
      });
      map.addLayer({
        id: "heat-line",
        type: "line",
        source: "heat",
        paint: { "line-color": ["get", "color"], "line-width": 0.5, "line-opacity": 0.6 },
      });
      map.addSource("dpoly", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({ id: "dpoly-fill", type: "fill", source: "dpoly", paint: { "fill-color": "#5fcb8e", "fill-opacity": 0.25 } });
      map.addLayer({ id: "dpoly-line", type: "line", source: "dpoly", paint: { "line-color": "#5fcb8e", "line-width": 2 } });
      // Độ cao: AWS Terrain Tiles (mã hoá terrarium, ~30 m ở Việt Nam từ SRTM). Hai nguồn riêng: một cho địa hình 3D,
      // một cho lớp đổ bóng + mô phỏng nước dâng (MapLibre khuyên không dùng chung một nguồn cho terrain và lớp vẽ).
      // KHÔNG truyền `attribution: undefined` — MapLibre kiểm lược đồ, ném lỗi và dừng cả khối thêm nguồn này (kiểm cục bộ
      // 24/11/2026: bật 3D làm sập trang, nguồn điểm vẽ ranh phía sau cũng mất).
      for (const id of ["dem-terrain", "dem-relief"]) {
        map.addSource(id, { type: "raster-dem", encoding: "terrarium", tileSize: 256, maxzoom: 15,
                            tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
                            ...(id === "dem-relief" ? { attribution: "Độ cao: AWS Terrain Tiles (SRTM, GMTED)" } : {}) });
      }
      map.addSource("dpts", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({ id: "dpts-c", type: "circle", source: "dpts", paint: { "circle-radius": 5, "circle-color": "#2E9E67", "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
    });
    map.on("dragstart", () => moveRef.current?.());
    map.on("click", (e) => {
      ptsRef.current.push([e.lngLat.lng, e.lngLat.lat]);
      refresh();
    });
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Vẽ lưới bản đồ nhiệt: mỗi ô là một ô vuông quanh tâm ô.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const draw = () => {
      const src = map.getSource("heat") as maplibregl.GeoJSONSource | undefined;
      if (!src) return;
      if (!heat || heat.cells.length === 0) {
        src.setData({ type: "FeatureCollection", features: [] } as any);
        return;
      }
      const hy = heat.cell_dlat / 2;
      const hx = heat.cell_dlon / 2;
      src.setData({
        type: "FeatureCollection",
        features: heat.cells.map((c) => ({
          type: "Feature",
          properties: {
            // Ô có thể tự chỉ định màu (dùng cho bản đồ NGÀY ĐẾN, nơi màu mã
            // hoá thời điểm chứ không phải mức độ). Không có thì về màu rủi ro.
            color: (c as { color?: string }).color
              ?? RISK_FILL[c.risk] ?? RISK_FILL.unknown,
            value: c.value ?? -1,
          },
          geometry: {
            type: "Polygon",
            coordinates: [[
              [c.lon - hx, c.lat - hy],
              [c.lon + hx, c.lat - hy],
              [c.lon + hx, c.lat + hy],
              [c.lon - hx, c.lat + hy],
              [c.lon - hx, c.lat - hy],
            ]],
          },
        })),
      } as any);
    };
    whenStyleReady(map, draw);
  }, [heat]);

  // GĐ2 — lớp radar: ảnh xám VV + mặt nạ nước, đặt DƯỚI khung thửa và lớp vẽ tay.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      for (const id of ["s1-water", "s1-radar"]) if (map.getLayer(id)) map.removeLayer(id);
      for (const id of ["s1-water", "s1-radar"]) if (map.getSource(id)) map.removeSource(id);
      if (!radar) return;
      const before = map.getLayer("plot-line") ? "plot-line" : undefined;
      map.addSource("s1-radar", { type: "raster", tiles: [radar.radar_tiles], tileSize: 256, maxzoom: 14,
                                  attribution: "Copernicus Sentinel-1 · Microsoft Planetary Computer" });
      map.addLayer({ id: "s1-radar", type: "raster", source: "s1-radar", paint: { "raster-opacity": 0.55 } }, before);
      map.addSource("s1-water", { type: "raster", tiles: [radar.water_tiles], tileSize: 256, maxzoom: 14 });
      map.addLayer({ id: "s1-water", type: "raster", source: "s1-water", paint: { "raster-opacity": 0.9 } }, before);
    };
    whenStyleReady(map, apply);
  }, [radar]);

  // Địa hình 3D: bật/tắt terrain + đổ bóng, nghiêng camera.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => {
      if (is3d) {
        map.setTerrain({ source: "dem-terrain", exaggeration: 1.6 });
        if (!map.getLayer("hillshade")) {
          map.addLayer({ id: "hillshade", type: "hillshade", source: "dem-relief",
                         paint: { "hillshade-exaggeration": 0.35, "hillshade-shadow-color": "#0b1218" } },
                       map.getLayer("plot-line") ? "plot-line" : undefined);
        }
        map.easeTo({ pitch: 60, duration: 900 });
      } else {
        map.setTerrain(null);
        if (map.getLayer("hillshade")) map.removeLayer("hillshade");
        map.easeTo({ pitch: 0, duration: 600 });
      }
    });
  }, [is3d]);

  // Mô phỏng nước dâng tới `level` m: tô xanh mọi điểm có độ cao ≤ level (mô hình "bồn tắm" tĩnh).
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => {
      if (level == null) {
        if (map.getLayer("flood-sim")) map.removeLayer("flood-sim");
        return;
      }
      const ramp = ["interpolate", ["linear"], ["elevation"],
                    -100, "rgba(38,120,220,0.80)", level, "rgba(38,120,220,0.80)",
                    level + 0.05, "rgba(0,0,0,0)", 9000, "rgba(0,0,0,0)"];
      if (map.getLayer("flood-sim")) {
        map.setPaintProperty("flood-sim", "color-relief-color", ramp as never);
      } else {
        map.addLayer({ id: "flood-sim", type: "color-relief", source: "dem-relief",
                       paint: { "color-relief-color": ramp as never, "color-relief-opacity": 0.75 } } as never,
                     map.getLayer("plot-line") ? "plot-line" : undefined);
      }
    });
  }, [level]);

  // Vẽ đường tới chỗ cao gần nhất.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => {
      for (const id of ["hg-line", "hg-dot"]) if (map.getLayer(id)) map.removeLayer(id);
      if (map.getSource("hg")) map.removeSource("hg");
      if (!hg?.found || !hg.path || !hg.target) return;
      map.addSource("hg", { type: "geojson", data: { type: "FeatureCollection", features: [
        { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: hg.path } },
        { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [hg.target.lon, hg.target.lat] } },
      ] } });
      map.addLayer({ id: "hg-line", type: "line", source: "hg", filter: ["==", ["geometry-type"], "LineString"],
                     paint: { "line-color": "#ffd23f", "line-width": 4, "line-dasharray": [1.5, 1] } });
      map.addLayer({ id: "hg-dot", type: "circle", source: "hg", filter: ["==", ["geometry-type"], "Point"],
                     paint: { "circle-radius": 8, "circle-color": "#3ecb83", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
    });
  }, [hg]);

  // Vẽ khung ô vừa phân tích.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    whenStyleReady(map, () => drawPlot(map));
  }, [plot]);

  function drawPlot(map: maplibregl.Map) {
    const src = map.getSource("plot") as maplibregl.GeoJSONSource | undefined;
    if (!src) return;
    if (!plot) {
      src.setData({ type: "FeatureCollection", features: [] });
      return;
    }
    const color =
      plot.risk === "danger" ? "#E2705C"
      : plot.risk === "warning" ? "#D8A253"
      : "#5CBF8B";
    const dy = plot.spanM / 2 / 111320;
    const dx = plot.spanM / 2 / (111320 * Math.max(0.2, Math.abs(Math.cos((plot.lat * Math.PI) / 180))));
    src.setData({
      type: "FeatureCollection",
      features: [{
        type: "Feature",
        properties: { color },
        geometry: {
          type: "Polygon",
          coordinates: [[
            [plot.lon - dx, plot.lat - dy], [plot.lon + dx, plot.lat - dy],
            [plot.lon + dx, plot.lat + dy], [plot.lon - dx, plot.lat + dy],
            [plot.lon - dx, plot.lat - dy],
          ]],
        },
      }],
    });
  }

  // Bay tới nơi vừa tìm/vị trí — ZOOM SÂU tới mức thấy TỪNG THỬA (z16, ~0.6 m/px)
  // để người dùng nhận ra đúng thửa của mình, không dừng ở mức cả thị trấn.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !flyTo) return;
    map.flyTo({ center: [flyTo.lon, flyTo.lat], zoom: 16 });
    // KHÔNG tự chấm điểm — để người dùng tự kéo ô ngắm vào đúng thửa rồi bấm.
    ptsRef.current = [];
    refresh();
  }, [flyTo?.key]);

  function analyze() {
    const pts = ptsRef.current;
    if (pts.length === 0) return;
    if (pts.length < 3) {
      onPick(pts[0][1], pts[0][0]);
      return;
    }
    const c = centroid(pts);
    onPick(c[1], c[0], Math.round(areaHa(pts) * 100) / 100);
  }

  // Phân tích ĐÚNG chỗ giữa ô ngắm ✛ — cách chính xác nhất để chấm thửa của mình:
  // kéo/zoom cho thửa vào giữa rồi bấm, khỏi phải chạm trúng một ô bé xíu.
  function analyzeCenter() {
    const map = mapRef.current;
    if (!map) return;
    const c = map.getCenter();
    ptsRef.current = [];
    refresh();
    onPick(c.lat, c.lng);
  }

  function clear() {
    ptsRef.current = [];
    refresh();
    setAutoMsg(null);
  }

  // A8 — gọi watershed tại tâm ô ngắm, vẽ ranh trả về lên bản đồ dưới dạng đa
  // giác THƯỜNG (cùng cơ chế với vẽ tay): nếu ranh sai, người dùng bấm "Xoá"
  // rồi tự vẽ lại bằng tay — không cần một cơ chế kéo-sửa riêng.
  async function autoDraw() {
    const map = mapRef.current;
    if (!map) return;
    const c = map.getCenter();
    setAutoDrawing(true);
    setAutoMsg(null);
    try {
      const r = await autoBoundary(c.lat, c.lng, 500);
      if (!r.available || !r.outline_rows || !r.bbox || !r.grid_size) {
        setAutoMsg([r.message, r.why, ...(r.next_steps ?? [])].filter(Boolean).join(" "));
        return;
      }
      const [lonMin, latMin, lonMax, latMax] = r.bbox;
      const g = r.grid_size;
      const rc = (row: number, col: number): Pt => [
        lonMin + ((col + 0.5) / g) * (lonMax - lonMin),
        latMax - ((row + 0.5) / g) * (latMax - latMin),
      ];
      const left = r.outline_rows.map(([row, cLeft]) => rc(row, cLeft));
      const right = r.outline_rows.slice().reverse().map(([row, , cRight]) => rc(row, cRight));
      ptsRef.current = [...left, ...right];
      refresh();
      setAutoMsg(r.message);
      if (r.area_ha != null) onPick(c.lat, c.lng, r.area_ha);
    } catch (e) {
      setAutoMsg((e as Error).message);
    } finally {
      setAutoDrawing(false);
    }
  }

  return (
    <div style={{ position: "absolute", inset: 0 }}>
      <div ref={ref} style={{ position: "absolute", inset: 0 }} />

      {/* Kính ngắm CỐ ĐỊNH giữa màn — người dùng kéo/zoom cho ĐÚNG thửa của mình
          vào giữa rồi bấm "Phân tích đúng chỗ này". Cách chấm chính xác nhất khi
          một tỉnh có hàng nghìn thửa. */}
      <div className="map-cross" aria-hidden>
        <span className="mc-v" /><span className="mc-h" /><span className="mc-o" />
      </div>

      {/* BẢN SAO SỐ 3D (nâng cấp 24/11/2026) */}
      <div className="twin-sim" role="group" aria-label={t("Bản sao số 3D", "3D digital twin")}>
        <button type="button" className={is3d ? "on" : ""} aria-pressed={is3d} onClick={() => setIs3d((v) => !v)}>
          <Mountain size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Địa hình 3D", "3D terrain")}
        </button>
        <button type="button" className={level != null ? "on" : ""} aria-pressed={level != null}
                onClick={() => setLevel((v) => (v == null ? 2 : null))}>
          <Waves size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Mô phỏng nước dâng", "Water-rise simulation")}
        </button>
        {plot && (
          <button type="button" className={hg?.found ? "on" : ""} onClick={findHigh} disabled={hgBusy}>
            <Mountain size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {hgBusy ? t("Đang tìm…", "Searching…") : t("Chỗ cao gần nhất", "Nearest high ground")}
          </button>
        )}
        {hg && (
          <div className="twin-lv">
            <span>{hg.available ? hg.text : hg.message}</span>
            {hg.caveat && <small>{hg.caveat}</small>}
          </div>
        )}
        {level != null && (
          <div className="twin-lv">
            <label htmlFor="twin-level">{t(`Mực nước: ${level.toFixed(1)} m so với mực biển`, `Water level: ${level.toFixed(1)} m above sea level`)}</label>
            <input id="twin-level" type="range" min={0} max={15} step={0.5} value={level}
                   onChange={(e) => setLevel(Number(e.target.value))} />
            <small>{t("Mô phỏng tĩnh theo độ cao (dữ liệu ~30 m, sai số vài mét ở đồng bằng), không tính đê, cống, dòng chảy — để hình dung vùng trũng, KHÔNG phải bản đồ ngập.",
                      "Static elevation-based simulation (~30 m data, a few metres of error in deltas), ignores dykes, sluices and flow — to visualise low ground, NOT a flood map.")}</small>
          </div>
        )}
      </div>

      <div className="drawbar">
        <span className="db-hint">
          {count === 0
            // Kiểm A–Z 21/11/2026, P1-3: tự vẽ ranh đang tắt (ảnh 10 m không thấy bờ ruộng nhỏ) — nói rõ cách vẽ tay.
            // 29/11/2026: bản điện thoại hiện câu ngắn (.db-short) — câu dài che gần nửa phần bản đồ còn thấy.
            ? <>
                <span className="db-long">{t("Đưa ĐÚNG thửa vào giữa ô ngắm ✛ rồi bấm nút xanh — hoặc chạm lần lượt từng góc thửa để vẽ ranh (từ 3 điểm là có diện tích)",
                  "Put your exact plot in the ✛ crosshair and tap the green button — or tap each corner of the plot to draw its boundary (3+ points give an area)")}</span>
                <span className="db-short">{t("Kéo cho thửa vào ✛ — hoặc chạm các góc thửa để vẽ ranh", "Move your plot into ✛ — or tap its corners to draw it")}</span>
              </>
            : t(`${count} điểm${count >= 3 ? " · đã tạo vùng ruộng" : ""}`,
                `${count} point(s)${count >= 3 ? " · field area created" : ""}`)}
        </span>
        <button className="db-primary" onClick={analyzeCenter}>
          <MapPin size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Phân tích đúng thửa ở giữa", "Analyze the plot at center")}
        </button>
        {/* A8 — TẠM ẨN. watershed_from_seed() luôn lan tới đúng trần an toàn
            MAX_AREA_PX_RATIO bất kể kích cỡ khung (đo thật: 500m→85.0ha,
            150m→7.65ha, 1000m→333.9ha — luôn = 0,85×khung) vì hàng đợi ưu
            tiên toàn cục rò qua nhiễu ảnh thật thay vì dừng ở bờ ruộng. Diện
            tích sai này từng chảy thẳng vào onPick() → lưu làm diện tích
            thửa. Chỉ bật lại sau khi watershed.py trả available:false đúng
            lúc chạm trần thay vì trả con số trần ra, và diện tích ổn định
            qua nhiều cỡ khung tại toạ độ ruộng thật (xem AUTO_BOUNDARY_READY
            bên dưới). */}
        {AUTO_BOUNDARY_READY && (
          <button onClick={autoDraw} disabled={autoDrawing}>
            {autoDrawing
              ? t("Đang tự vẽ ranh…", "Auto-drawing boundary…")
              : `${t("Tự vẽ ranh thửa", "Auto-draw plot boundary")}`}
          </button>
        )}
        {count > 0 && (
          <>
            <button onClick={analyze}>{t("Phân tích điểm/vùng đã chấm", "Analyze marked point/area")}</button>
            <button onClick={clear} className="ghost">{t("Xóa", "Clear")}</button>
          </>
        )}
        {autoMsg && <span className="db-hint">{autoMsg}</span>}
      </div>
    </div>
  );
}
