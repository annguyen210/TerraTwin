/**
 * Chọn cặp cảnh radar "TRƯỚC – SAU" cho một đợt nước (10/12/2026, components/RadarCompare.tsx).
 *
 *  · SAU  = cảnh có trung vị VV thấp nhất trong các ngày của đợt (ướt nhất — cùng cách wettestOfEvent).
 *  · TRƯỚC = cảnh KHÔ gần nhất trước ngày bắt đầu đợt: phân vị 25 VÀ trung vị đều ≥ −18 dB (ngưỡng nước của bộ dò), cách
 *    ngày bắt đầu ≥ MIN_GAP_DAYS để không lấy nhầm cảnh đang ngập sớm. Không có cảnh khô trong LOOKBACK_DAYS → null (không
 *    bịa một cặp so sánh). Chỉ dùng chuỗi radar ĐÃ ĐỌC — không gọi thêm gì.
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

export function dryBefore(series: Row[], start: string): string | null {
  const s = day(start);
  let best: string | null = null;
  for (const [d, p50, p25] of series) {
    const k = day(d);
    if (k > s - MIN_GAP_DAYS || k < s - LOOKBACK_DAYS) continue;
    if (p50 < WATER_DB || p25 < WATER_DB) continue;
    if (best === null || k > day(best)) best = d;
  }
  return best;
}

export function comparePair(series: Row[], ev: { start: string; dates?: string[] }): { before: string; after: string } | null {
  const after = wettest(series, ev.dates?.length ? ev.dates : [ev.start]);
  const before = dryBefore(series, ev.start);
  return after && before ? { before, after } : null;
}
