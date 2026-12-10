/**
 * SỐ LIỆU CÔNG KHAI LƯU SẴN (5/12/2026) — GET /c/api/<…>.
 *
 * Máy chủ API gói miễn phí cần ~45 giây để thức — đo trên production 5/12/2026: /api/reliability 44,6 s lúc máy ngủ,
 * 0,25 s lúc thức; trang đầu đứng trống suốt khoảng đó. Các số liệu TỔNG HỢP CÔNG KHAI dưới đây (không phụ thuộc người
 * xem, không cần đăng nhập) đi qua bộ đệm `fetch` của Next với `revalidate`: hết hạn thì vẫn trả ngay bản cũ rồi làm mới
 * ngầm (stale-while-revalidate); giữ qua các lần triển khai; chỉ lưu phản hồi 200.
 * Chỉ mở cho danh sách ALLOW — không phải proxy tuỳ ý (không mở được endpoint ghi hay endpoint riêng của người dùng).
 */
import { NextResponse } from "next/server";

const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";
export const maxDuration = 60;             // lần đầu (chưa có bản lưu) có thể phải chờ máy chủ thức

const ALLOW: Record<string, { revalidate: number; params: string[] }> = {
  "api/reliability": { revalidate: 3600, params: ["days", "module_id"] },
  "api/guard/stats": { revalidate: 600, params: [] },
  "api/eudr/public-stats": { revalidate: 600, params: [] },
  "api/modules": { revalidate: 86400, params: ["lang"] },
  // trang /mo-hinh (tab mở sẵn khi thi) và /cong-nghe — đọc từ tệp kiểm định đã commit, chỉ đổi khi triển khai backend
  "api/models/cards": { revalidate: 1800, params: ["lang"] },
  "api/tech-map": { revalidate: 1800, params: [] },
  // /he-thong (9/12/2026): số đếm tổng của hệ thống — máy chủ tự lưu 10 phút, ở đây lưu thêm để trang hiện ngay lúc máy ngủ
  "api/system/inventory": { revalidate: 600, params: [] },
  // /ban-do-lu (10/12/2026): sổ lũ công khai dạng GeoJSON — chỉ đổi khi triển khai backend
  "api/ogc/collections/flood-reports/items": { revalidate: 3600, params: ["limit"] },
};

export async function GET(req: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const key = (await params).path.join("/");
  const rule = ALLOW[key];
  if (!rule) return NextResponse.json({ detail: "Không có." }, { status: 404, headers: { "Cache-Control": "no-store" } });
  const inq = new URL(req.url).searchParams;
  const q = new URLSearchParams();
  for (const p of rule.params) {
    const v = inq.get(p);
    if (v !== null && /^[\w.-]{1,40}$/.test(v)) q.set(p, v);    // thứ tự cố định → khoá bộ đệm ổn định
  }
  const qs = q.toString();
  try {
    const r = await fetch(`${API}/${key}${qs ? `?${qs}` : ""}`, {
      next: { revalidate: rule.revalidate, tags: ["public-stats"] },
      headers: { "User-Agent": "TerraTwin-web-cache" },
      signal: AbortSignal.timeout(55_000),
    });
    if (r.status !== 200) {
      return NextResponse.json({ detail: `Máy chủ trả ${r.status}.` }, { status: r.status === 404 ? 404 : 502, headers: { "Cache-Control": "no-store" } });
    }
    return new NextResponse(await r.text(), {
      headers: { "Content-Type": "application/json; charset=utf-8",
                 "Cache-Control": `public, s-maxage=60, stale-while-revalidate=${rule.revalidate}` },
    });
  } catch {
    return NextResponse.json({ detail: "Máy chủ chưa trả lời." }, { status: 504, headers: { "Cache-Control": "no-store" } });
  }
}
