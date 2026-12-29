/**
 * TRẠNG THÁI MÁY CHỦ DỮ LIỆU — GET /c/may-chu (v1.62.0). Chạy ở máy chủ web (Vercel) nên đọc được phản hồi thật của Render mà
 * trình duyệt không đọc được (503 "Service Suspended" không kèm header CORS). Trả {state: up | waking | suspended}.
 * Gọi /api/live cũng là đánh thức máy chủ nếu nó đang ngủ. Lib phân loại: lib/serverState.ts.
 */
import { NextResponse } from "next/server";
import { classify } from "@/lib/serverState";

const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";
export const maxDuration = 15;
export const dynamic = "force-dynamic";

export async function GET() {
  let status: number | null = null, routing: string | null = null, body = "";
  try {
    const r = await fetch(`${API}/api/live`, { cache: "no-store", signal: AbortSignal.timeout(8000),
                                               headers: { "User-Agent": "TerraTwin-web-status" } });
    status = r.status;
    routing = r.headers.get("x-render-routing");
    body = (await r.text()).slice(0, 600);
  } catch { /* không kết nối được / quá 8 giây — máy chủ đang thức hoặc mạng chập chờn */ }
  const state = classify(status, routing, body);
  return NextResponse.json({ state, checked_at: new Date().toISOString() },
                           { headers: { "Cache-Control": state === "suspended" ? "public, s-maxage=60" : "no-store" } });
}
