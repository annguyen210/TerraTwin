/**
 * Nội dung THẺ CHIA SẺ một thửa (v1.67.0) — hàm thuần, để scripts/test-og-plot.mjs kiểm bằng node. Chỉ in SỐ ĐO khi máy chủ có sẵn
 * trong bộ nhớ đệm (/api/water/summary không chạy radar); chưa có thì thẻ mời bấm vào xem — không đoán, không vẽ ô năm nào.
 * Radar mù (nhà cửa / tán cây dày) → nói rõ "0 đợt không có nghĩa là không ngập", không vẽ dải năm (dải toàn ô tối sẽ đánh lừa).
 */
export type OgWater = { cached?: boolean; available?: boolean; n_events?: number; events?: { start: string; end?: string | null }[];
  first?: string | null; last?: string | null; last_event?: string | null; blind?: { kind: "urban" | "canopy"; pct?: number } | null;
  water_surface?: boolean };
export type OgPlace = { available?: boolean; label?: string; commune?: string | null; province?: string | null };
export type OgLine = { text: string; tone?: "water" | "ok" | "dim" | "gold" };
export type OgPlotCard = { kicker: string; title: string; lines: OgLine[]; years: { year: number; wet: boolean }[] | null; foot: string; measured: boolean };

const dmy = (iso: string) => { const [y, m, d] = iso.slice(0, 10).split("-"); return `${d}/${m}/${y}`; };
const yearOf = (iso?: string | null) => (iso && /^\d{4}/.test(iso) ? Number(iso.slice(0, 4)) : null);

export function parseCoord(raw: string): { lat: number; lon: number } | null {
  let s = raw || "";
  try { s = decodeURIComponent(s); } catch { /* "%" lẻ trong link hỏng → dùng nguyên chuỗi, rơi về thẻ chung (rà mã PR #166) */ }
  const m = s.match(/^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{2,3}(?:\.\d+)?)\s*$/);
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
  const n = w.n_events;
  // mặt nước thường xuyên (ao, sông, kênh) trong khung đo: radar đo nước DÂNG so với nền, nước sẵn có không thành "đợt" →
  // không được nói "chưa thấy nước lần nào", không vẽ dải năm toàn ô tối (rà mã PR #166)
  if (w.water_surface) {
    return { kicker, title, foot, years: null, measured: true,
      lines: [{ text: "Khung đo có mặt nước thường xuyên (ao, sông, kênh) — chưa tách được nước ngập khỏi nước sẵn có.", tone: "gold" },
              { text: "Mở để dời ô ngắm vào giữa phần đất và xem lại.", tone: "dim" }] };
  }
  // radar mù (nhà cửa / tán cây dày) mà KHÔNG thấy đợt nào → không kết luận; có thấy đợt → vẫn báo số đợt, kèm lưu ý có thể còn sót
  if (w.blind && n === 0) {
    const why = w.blind.kind === "urban" ? "nhà cửa dày" : "tán cây dày";
    return { kicker, title, foot, years: null, measured: true,
      lines: [{ text: `Radar mù ở chỗ này (${why}): 0 đợt KHÔNG có nghĩa là không ngập.`, tone: "gold" },
              { text: "Mở để xem nguồn khác và câu cần hỏi người ở đó.", tone: "dim" }] };
  }
  const to = Math.max(from, yearOf(w.last) ?? nowYear);
  // năm có nước: cả năm bắt đầu lẫn năm kết thúc của mỗi đợt (đợt kéo qua năm mới — rà mã PR #166)
  const wet = new Set((w.events ?? []).flatMap((e) => [yearOf(e.start), yearOf(e.end ?? null)]).filter((y): y is number => y !== null));
  const years = [] as { year: number; wet: boolean }[];
  for (let y = Math.max(from, to - 9); y <= to; y++) years.push({ year: y, wet: wet.has(y) });
  const lines: OgLine[] = n > 0
    ? [{ text: `Radar thấy nước ${n} đợt từ năm ${from}.`, tone: "water" },
       ...(w.last_event ? [{ text: `Đợt gần nhất: ${dmy(w.last_event)}.` } as OgLine] : []),
       ...(w.blind ? [{ text: "Chỗ này radar nhìn không hết (nhà cửa / tán cây) — có thể còn đợt bị sót.", tone: "gold" } as OgLine] : [])]
    : [{ text: `Radar chưa thấy nước lần nào từ năm ${from}.`, tone: "ok" },
       { text: "Radar chụp lại 6–12 ngày một lần — đợt ngập rất ngắn có thể lọt.", tone: "dim" }];
  return { kicker, title, foot, years, measured: true, lines };
}
