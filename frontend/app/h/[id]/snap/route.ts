/**
 * BẢN LƯU SẴN của hồ sơ (5/12/2026) — GET /h/<mã>/snap.
 *
 * Máy chủ API gói miễn phí ngủ sau 15 phút không ai gọi; người mua quét QR phải chờ ~50 giây mới thấy gì. Phần ĐÓNG BĂNG
 * của hồ sơ (nội dung đã ký, chữ ký, QR — GET /api/dossier/{id}/snapshot) không bao giờ đổi sau lúc phát hành, nên lưu
 * một lần trong bộ đệm `fetch` của Next: giữ qua các lần triển khai, chỉ lưu phản hồi 200 (lỗi / máy chủ chưa thức thì
 * lần sau gọi lại). Trang /h hiện bản này ngay, trình duyệt tự kiểm chữ ký số, rồi thay bằng bốn phép kiểm của máy chủ.
 * Bản lưu sẵn KHÔNG tự nhận là "máy chủ đã kiểm" — xem app/h/[id]/page.tsx.
 * Gọi /snapshot không đếm lượt kiểm (bộ đệm không phải người); lượt kiểm vẫn do trình duyệt gọi /api/dossier/{id}.
 */
import { NextResponse } from "next/server";

const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";
export const maxDuration = 60;             // lượt đầu có thể phải chờ máy chủ thức (~50 giây)

export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[A-Za-z0-9_-]{6,64}$/.test(id)) {
    return NextResponse.json({ detail: "Mã hồ sơ không hợp lệ." }, { status: 400, headers: { "Cache-Control": "no-store" } });
  }
  try {
    const r = await fetch(`${API}/api/dossier/${id}/snapshot`, {
      cache: "force-cache",
      next: { tags: [`dossier-${id}`] },
      headers: { "User-Agent": "TerraTwin-web-cache" },
      signal: AbortSignal.timeout(55_000),
    });
    if (r.status !== 200) {
      return NextResponse.json({ detail: r.status === 404 ? "Không có hồ sơ nào mang mã này." : `Máy chủ trả ${r.status}.` },
        { status: r.status === 404 ? 404 : 502, headers: { "Cache-Control": "no-store" } });
    }
    return new NextResponse(await r.text(), {
      headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=300, s-maxage=86400" },
    });
  } catch {
    return NextResponse.json({ detail: "Máy chủ chưa trả lời." }, { status: 504, headers: { "Cache-Control": "no-store" } });
  }
}
