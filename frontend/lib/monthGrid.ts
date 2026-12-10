/**
 * LỊCH NGẬP THEO THÁNG (12/12/2026, components/WaterHistory.tsx) — lưới năm × 12 tháng từ chuỗi radar ĐÃ ĐỌC của thửa:
 * mỗi ô = số cảnh radar chụp trong tháng đó và số cảnh nằm trong một đợt nước bộ dò đã ghi (event.dates). Tháng không có
 * cảnh nào là "chưa quan sát" (không phải khô). Cột tổng cuối: tỉ lệ năm có nước của từng tháng — "tháng nào hay có nước".
 * Không gọi thêm gì, không đổi quy tắc bộ dò.
 */
type Row = [string, number, number];
type Ev = { start: string; dates?: string[] };

export type MonthCell = { scenes: number; wet: number };
export type MonthGrid = { years: number[]; cells: Record<number, MonthCell[]>; monthWetYears: number[]; monthSeenYears: number[] };

export function monthGrid(series: Row[], events: Ev[]): MonthGrid {
  const wetDates = new Set(events.flatMap((e) => (e.dates?.length ? e.dates : [e.start])));
  const cells: Record<number, MonthCell[]> = {};
  for (const [d] of series) {
    const y = Number(d.slice(0, 4)), m = Number(d.slice(5, 7)) - 1;
    if (!cells[y]) cells[y] = Array.from({ length: 12 }, () => ({ scenes: 0, wet: 0 }));
    cells[y][m].scenes += 1;
    if (wetDates.has(d.slice(0, 10))) cells[y][m].wet += 1;
  }
  const years = Object.keys(cells).map(Number).sort((a, b) => a - b);
  const monthWetYears = Array.from({ length: 12 }, (_, m) => years.filter((y) => cells[y][m].wet > 0).length);
  const monthSeenYears = Array.from({ length: 12 }, (_, m) => years.filter((y) => cells[y][m].scenes > 0).length);
  return { years, cells, monthWetYears, monthSeenYears };
}
