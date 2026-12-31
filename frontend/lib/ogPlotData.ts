/**
 * Nội dung THẺ CHIA SẺ một thửa (v1.67.0) — hàm thuần, để scripts/test-og-plot.mjs kiểm bằng node. Chỉ in SỐ ĐO khi máy chủ có sẵn
 * trong bộ nhớ đệm (/api/water/summary không chạy radar); chưa có thì thẻ mời bấm vào xem — không đoán, không vẽ ô năm nào.
 * Radar mù (nhà cửa / tán cây dày) → nói rõ "0 đợt không có nghĩa là không ngập", không vẽ dải năm (dải toàn ô tối sẽ đánh lừa).
 */
export type OgWater = { cached?: boolean; available?: boolean; n_events?: number; events?: { start: string; end?: string | null }[];
  first?: string | null; last?: string | null; last_event?: string | null; blind?: { kind: "urban" | "canopy"; pct?: number } | null };
export type OgPlace = { available?: boolean; label?: string; commune?: string | null; province?: string | null };
export type OgLine = { text: string; tone?: "water" | "ok" | "dim" | "gold" };
export type OgPlotCard = { kicker: string; title: string; lines: OgLine[]; years: { year: number; wet: boolean }[] | null; foot: string; measured: boolean };

const dmy = (iso: string) => { const [y, m, d] = iso.slice(0, 10).split("-"); return `${d}/${m}/${y}`; };
const yearOf = (iso?: string | null) => (iso && /^\d{4}/.test(iso) ? Number(iso.slice(0, 4)) : null);

export function parseCoord(raw: string): { lat: number; lon: number } | null {
  const m = decodeURIComponent(raw || "").match(/^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{2,3}(?:\.\d+)?)\s*$/);
  if (!m) return null;
  const lat = Number(m[1]), lon = Number(m[2]);
  return lat >= 8 && lat <= 24 && lon >= 102 && lon <= 110.5 ? { lat, lon } : null;
}

export function plotCard(lat: number, lon: number, w: OgWater | null, place: OgPlace | null, host: string, nowYear: number): OgPlotCard {
  const name = place?.available && place.label ? place.label : [place?.commune, place?.province].filter(Boolean).join(", ");
  const title = name || `Thửa ${lat.toFixed(5)}, ${lon.toFixed(5)}`;
  const foot = `${lat.toFixed(5)}, ${lon.toFixed(5)} · ${host}`;
  const kicker = "LỊCH SỬ NƯỚC CỦA ĐÚNG THỬA · RADAR VỆ TINH SENTINEL-1";
  if (!w || !w.cached || w.available === false || typeof w.n_events !== "number") {
    return { kicker, title, foot, years: null, measured: false,
      lines: [{ text: "Bấm để xem radar đếm số mùa thửa này có nước từ 2017 — nhìn xuyên mây, ra từng ngày." },
              { text: "Kiểm lời rao trước khi xuống tiền.", tone: "dim" }] };
  }
  const from = yearOf(w.first) ?? 2017;
  if (w.blind) {
    const why = w.blind.kind === "urban" ? "nhà cửa dày" : "tán cây dày";
    return { kicker, title, foot, years: null, measured: true,
      lines: [{ text: `Radar mù ở chỗ này (${why}): 0 đợt KHÔNG có nghĩa là không ngập.`, tone: "gold" },
              { text: "Mở để xem nguồn khác và câu cần hỏi người ở đó.", tone: "dim" }] };
  }
  const to = Math.max(from, yearOf(w.last) ?? nowYear);
  const wet = new Set((w.events ?? []).map((e) => yearOf(e.start)).filter((y): y is number => y !== null));
  const years = [] as { year: number; wet: boolean }[];
  for (let y = Math.max(from, to - 9); y <= to; y++) years.push({ year: y, wet: wet.has(y) });
  const n = w.n_events;
  const lines: OgLine[] = n > 0
    ? [{ text: `Radar thấy nước ${n} đợt từ năm ${from}.`, tone: "water" },
       ...(w.last_event ? [{ text: `Đợt gần nhất: ${dmy(w.last_event)}.` } as OgLine] : [])]
    : [{ text: `Radar chưa thấy nước lần nào từ năm ${from}.`, tone: "ok" },
       { text: "Radar chụp lại 6–12 ngày một lần — đợt ngập rất ngắn có thể lọt.", tone: "dim" }];
  return { kicker, title, foot, years, measured: true, lines };
}
