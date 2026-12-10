/**
 * CSV dùng chung cho các nút "Xuất CSV" (13/12/2026). Ô bắt đầu bằng = + - @ tab CR thêm dấu ' (chặn công thức khi mở bằng
 * Excel — CSV injection); BOM UTF-8 để Excel đọc đúng tiếng Việt.
 */
export function csvCell(v: unknown): string {
  const s = v == null ? "" : String(v);
  // khoảng trắng / xuống dòng đứng trước = + - @ cũng bị chặn — "\n=1+1" lọt qua phép kiểm ký tự đầu (rà mã PR #84)
  const safe = /^\s*[=+\-@]|^[\t\r\n]/.test(s) ? `'${s}` : s;
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export function downloadCsv(name: string, head: string[], rows: unknown[][]): void {
  const text = "﻿" + [head.map(csvCell).join(","), ...rows.map((r) => r.map(csvCell).join(","))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
