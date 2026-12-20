/**
 * KẾT QUẢ TIN MẪU LƯU SẴN (5/12/2026) — GET /c/tin-mau?lang=vi|en.
 *
 * Nút đầu tiên khách/giám khảo bấm ở trang đầu là "Kiểm một tin đăng mẫu" → "Đối chiếu với số đo". Lúc máy chủ API miễn
 * phí đang ngủ, bước này mất ~34 giây (đo trên production 5/12/2026; lúc máy thức 0,25 giây). Tin mẫu và thửa mẫu cố
 * định (lib/demo.ts), kết quả chỉ đổi khi có ảnh radar mới — lưu một bản (unstable_cache: giữ qua các lần triển khai,
 * hết hạn thì trả bản cũ rồi làm mới ngầm). Trang hiện bản này kèm GIỜ TÍNH, đồng thời vẫn gọi máy chủ và thay bằng kết
 * quả mới khi có (components/ListingCheck.tsx). Kết quả thiếu lịch sử nước (needs_water) KHÔNG được lưu.
 * Máy chủ không lưu dấu vân tay của tin mẫu (backend services/listing_print.py).
 */
import { unstable_cache } from "next/cache";
import { NextResponse } from "next/server";
import { DEMO_LISTING, DEMO_PLOT } from "@/lib/demo";

const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";
export const maxDuration = 60;

const compute = unstable_cache(async (lang: string) => {
  const r = await fetch(`${API}/api/listing/check?lang=${lang}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "User-Agent": "TerraTwin-web-cache" },
    body: JSON.stringify({ text: DEMO_LISTING, lat: DEMO_PLOT.lat, lon: DEMO_PLOT.lon }),
    signal: AbortSignal.timeout(55_000),
  });
  if (r.status !== 200) throw new Error(`HTTP ${r.status}`);
  const j = await r.json();
  if (j.needs_water) throw new Error("chưa đọc lịch sử nước — không lưu kết quả thiếu");
  // v1.27.0 (rà mã PR #106): khoá đệm giữ qua các lần triển khai → đổi khoá khi dạng kết quả đổi, và không lưu kết quả của máy
  // chủ bản cũ (thiếu khối giấy tờ / các bước mua an toàn) — nếu không, lúc máy chủ ngủ người dùng chỉ thấy bản cũ thiếu khối mới.
  if (!j.paper || !j.buy_steps) throw new Error("máy chủ chưa lên bản có khối giấy tờ + các bước — không lưu");
  // v1.29.0: tin mẫu có giá → máy chủ bản mới trả khối "price"; bản cũ thì không lưu (khoá đệm đổi theo)
  if (!j.price) throw new Error("máy chủ chưa lên bản có khối giá — không lưu");
  // v1.32.0: thẻ thông tin CRF + độ "nổ" — bản lưu sẵn phải có cả hai, nếu không lúc máy chủ ngủ người xem thiếu khối mới
  if (!("hype" in j) || !("fields" in j)) throw new Error("máy chủ chưa lên bản có thẻ thông tin — không lưu");
  return { ...j, fingerprint: null, cached_at: new Date().toISOString() };
}, ["tin-mau-v5-crf"], { revalidate: 3600, tags: ["tin-mau"] });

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
