// IN PHIẾU CHO CẢ THÔN (7/12/2026) — trưởng thôn dán danh sách nhà, mỗi dòng: tên, vĩ độ, kinh độ.
// Tách ở đây (không import gì) để kiểm bằng scripts/test-village.mjs.

export const VILLAGE_MAX = 40;
export type VillageRow = { name: string; lat: number; lon: number };

// Tên rồi HAI số có dấu CHẤM thập phân ở cuối dòng; ngăn cách bằng dấu phẩy, chấm phẩy, tab hay khoảng trắng.
// Dấu phẩy thập phân kiểu Việt ("22,36") lẫn với dấu phẩy ngăn cột nên KHÔNG đoán — báo dòng đó để người nhập sửa.
const LINE = /^(?:(.*?)[\s,;]+)?(-?\d{1,3}\.\d+)[\s,;]+(-?\d{1,3}\.\d+)\s*$/;

export function parseVillage(text: string): { rows: VillageRow[]; bad: string[] } {
  const rows: VillageRow[] = [];
  const bad: string[] = [];
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  lines.forEach((line, i) => {
    if (i === 0 && !/\d/.test(line) && /(lat|lon|vĩ|kinh|tên|ten)/i.test(line)) return;   // dòng tiêu đề
    const m = LINE.exec(line);
    if (!m) { bad.push(line); return; }
    const lat = Number(m[2]), lon = Number(m[3]);
    if (!(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) { bad.push(line); return; }
    const name = (m[1] ?? "").replace(/[,;\s]+$/, "").trim() || `Nhà ${rows.length + 1}`;
    if (rows.length >= VILLAGE_MAX) { bad.push(line); return; }
    rows.push({ name: name.slice(0, 60), lat, lon });
  });
  return { rows, bad };
}
