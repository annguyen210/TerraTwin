/** v1.70.0 — link trong tin cảnh báo mang ?src=alert&via=<kênh>; trả tên kênh (đã lọc) hoặc null. Hàm thuần — scripts/test-return-alert.mjs. */
const VIAS = new Set(["email", "zalo", "telegram", "ntfy", "push", "text"]);

export function returnViaAlert(search: string): string | null {
  const q = new URLSearchParams(search || "");
  if (q.get("src") !== "alert") return null;
  const via = (q.get("via") || "").toLowerCase();
  return VIAS.has(via) ? via : "khac";
}
