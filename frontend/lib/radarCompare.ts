/**
 * Chọn cặp cảnh radar "TRƯỚC – SAU" cho một đợt nước (10/12/2026, components/RadarCompare.tsx).
 *
 *  · SAU  = ngày bộ dò dùng để quyết định MỨC PHỦ CAO NHẤT của đợt (flag_date); thiếu thì cảnh có trung vị VV thấp nhất
 *    (rà mã PR #81: trung vị thấp nhất có thể là cảnh 10–25% trong khi đợt đạt 25–50% ở cảnh khác).
 *  · TRƯỚC = cảnh KHÔ gần nhất trước ngày bắt đầu đợt: phân vị 25 VÀ trung vị đều ≥ −18 dB, KHÔNG nằm trong bất kỳ đợt nước
 *    nào bộ dò đã ghi (chuỗi không có phân vị 10, nên cảnh chỉ ướt ở phân vị 10 bị loại nhờ danh sách đợt — rà mã PR #81),
 *    cách ngày bắt đầu ≥ MIN_GAP_DAYS. Không có cảnh khô trong LOOKBACK_DAYS → null (không bịa một cặp so sánh).
 *    Chỉ dùng chuỗi radar ĐÃ ĐỌC — không gọi thêm gì.
 */
export const WATER_DB = -18;
export const MIN_GAP_DAYS = 5;
export const LOOKBACK_DAYS = 120;

type Row = [string, number, number];          // [ngày ISO, p50 dB, p25 dB] — WaterHistoryResult.series

const day = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / 86_400_000;

export function wettest(series: Row[], dates: string[]): string | null {
  const p50 = new Map(series.map(([d, v]) => [d, v] as [string, number]));
  const have = dates.filter((d) => p50.has(d));
  if (!have.length) return dates[0] ?? null;
  return have.reduce((best, d) => ((p50.get(d) ?? 0) < (p50.get(best) ?? 0) ? d : best), have[0]);
}

type Ev = { start: string; end?: string; dates?: string[]; flag_date?: string };

export function dryBefore(series: Row[], start: string, events: Ev[] = []): string | null {
  const s = day(start);
  const wet = events.map((e) => [day(e.start), day(e.end ?? e.start)] as const);
  let best: string | null = null;
  for (const [d, p50, p25] of series) {
    const k = day(d);
    if (k > s - MIN_GAP_DAYS || k < s - LOOKBACK_DAYS) continue;
    if (p50 < WATER_DB || p25 < WATER_DB) continue;
    if (wet.some(([a, b]) => k >= a && k <= b)) continue;
    if (best === null || k > day(best)) best = d;
  }
  return best;
}

export function comparePair(series: Row[], ev: Ev, events: Ev[] = []): { before: string; after: string } | null {
  const after = ev.flag_date ?? wettest(series, ev.dates?.length ? ev.dates : [ev.start]);
  const before = dryBefore(series, ev.start, events);
  return after && before ? { before, after } : null;
}
