// TRẠNG THÁI MÁY CHỦ DỮ LIỆU (v1.62.0, 29/12/2026). Render miễn phí có HAI kiểu "không trả lời" khác hẳn nhau:
//   · NGỦ (vắng 15 phút) — gọi là thức sau 30–60 giây → nói "đang đánh thức", chờ là đúng;
//   · BỊ ĐÌNH CHỈ (hết giờ miễn phí trong tháng, 27/12/2026) — 503 kèm header `x-render-routing: suspend`, trang HTML
//     "Service Suspended" — chờ bao lâu cũng không thức. Trước bản này giao diện vẫn nói "thử lại sau ít giây", người dùng
//     bấm lại mãi rồi bỏ đi. Trình duyệt KHÔNG đọc được phản hồi đó (không có header CORS) → phân loại ở phía máy chủ web
//     (app/c/may-chu/route.ts), giao diện chỉ hỏi đường đó.
export type ServerState = "up" | "waking" | "suspended";

/** status null = không kết nối được / hết giờ chờ. */
export function classify(status: number | null, routing: string | null, body: string): ServerState {
  if (status !== null && status >= 200 && status < 300) return "up";
  if (status === 503 && ((routing || "").toLowerCase().includes("suspend") || /service (has been )?suspended/i.test(body || ""))) {
    return "suspended";
  }
  return "waking";
}
