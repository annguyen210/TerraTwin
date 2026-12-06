/**
 * BẢNG SO SÁNH MẪU LƯU SẴN (6/12/2026) — GET /c/so-sanh-mau?lang=vi|en.
 *
 * Trang /so-sanh trước đây mở ra là một ô nhập trống (chủ dự án: "sơ sài"). Nay trang tự hiện bảng so sánh 2 thửa mẫu có
 * thật (lib/demo.ts DEMO_COMPARE), ghi rõ là ví dụ. Bảng lưu một bản (unstable_cache: giữ qua các lần triển khai, hết hạn
 * thì trả bản cũ rồi làm mới ngầm) để không bắt người xem chờ máy chủ API miễn phí thức (~45 giây); trang vẫn gọi máy
 * chủ và thay bằng bảng mới. Bảng có thửa CHƯA đọc lịch sử nước thì KHÔNG lưu (bảng thiếu).
 */
import { unstable_cache } from "next/cache";
import { NextResponse } from "next/server";
import { DEMO_COMPARE } from "@/lib/demo";

const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";
export const maxDuration = 60;

const compute = unstable_cache(async (lang: "vi" | "en") => {
  const points = DEMO_COMPARE.map((p) => ({ lat: p.lat, lon: p.lon, name: p[lang] }));
  const r = await fetch(`${API}/api/compare?lang=${lang}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "User-Agent": "TerraTwin-web-cache" },
    body: JSON.stringify({ points }),
    signal: AbortSignal.timeout(55_000),
  });
  if (r.status !== 200) throw new Error(`HTTP ${r.status}`);
  const j = await r.json();
  if (!Array.isArray(j.columns) || j.columns.some((c: { water_read?: boolean }) => !c.water_read)) {
    throw new Error("có thửa chưa đọc lịch sử nước — không lưu bảng thiếu");
  }
  return { ...j, cached_at: new Date().toISOString() };
}, ["so-sanh-mau-v1"], { revalidate: 3600, tags: ["so-sanh-mau"] });

export async function GET(req: Request) {
  const lang = new URL(req.url).searchParams.get("lang") === "en" ? "en" : "vi";
  try {
    return NextResponse.json(await compute(lang), {
      headers: { "Cache-Control": "public, s-maxage=60, stale-while-revalidate=3600" },
    });
  } catch {
    return NextResponse.json({ detail: "Chưa có bản lưu sẵn." }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
