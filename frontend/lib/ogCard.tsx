/**
 * THẺ CHIA SẺ (v1.67.0) — ảnh xem trước khi dán link TerraTwin vào Zalo / Facebook / Messenger. Trước đây link chỉ hiện chữ trơn
 * (không có og:image). Dùng chung cho thẻ trang chủ (app/opengraph-image.tsx) và thẻ từng thửa (app/plot/[coord]/opengraph-image.tsx).
 * Chữ tiếng Việt có dấu: tải ĐÚNG các chữ cần vẽ của Be Vietnam Pro (font giao diện) từ Google Fonts lúc dựng ảnh — cách tài liệu
 * Next hướng dẫn; tải hỏng thì vẫn vẽ bằng font mặc định chứ không làm hỏng link.
 */
import { ImageResponse } from "next/og";

export const OG_SIZE = { width: 1200, height: 630 };
export const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";
export const SITE_HOST = (process.env.NEXT_PUBLIC_SITE_URL || "https://terratwin-web.vercel.app").replace(/^https?:\/\//, "").replace(/\/$/, "");

const C = { bg: "#061a20", panel: "#0d2a33", line: "#22505d", text: "#e8f3f0", dim: "#8fb3ab", gold: "#e3b45a", water: "#4fb3e8", ok: "#7ccf9b" };

// Bộ chữ CỐ ĐỊNH (đủ tiếng Việt có dấu + số + dấu câu) gửi Google Fonts — không gửi nội dung thẻ (toạ độ, tên nơi, số đợt) ra ngoài
// (rà mã PR #166); tải một lần mỗi tiến trình rồi dùng lại.
const VOWELS = "aăâeêioôơuưy";
const TONES = ["", "\u0300", "\u0301", "\u0309", "\u0303", "\u0323"];
const VN = [...VOWELS].flatMap((v) => TONES.map((t) => (v + t).normalize("NFC"))).join("");
const CHARSET = [...new Set((VN + VN.toUpperCase() + "bcdđfghjklmnpqrstvwxz" + "BCDĐFGHJKLMNPQRSTVWXZ" + "0123456789"
  + " .,:;!?-–—·/()%+=\"'“”‘’…×°²³<>#&@*").split(""))].join("");
const fontCache = new Map<number, Promise<ArrayBuffer | null>>();

function font(weight: number): Promise<ArrayBuffer | null> {
  let p = fontCache.get(weight);
  if (!p) { p = loadFont(CHARSET, weight); fontCache.set(weight, p); p.then((r) => { if (!r) fontCache.delete(weight); }); }
  return p;
}

async function loadFont(text: string, weight: number): Promise<ArrayBuffer | null> {
  try {
    const css = await (await fetch(`https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@${weight}&text=${encodeURIComponent(text)}`,
      { signal: AbortSignal.timeout(4000) })).text();
    const src = css.match(/src: url\((.+?)\) format\('(opentype|truetype)'\)/);
    if (!src) return null;
    const r = await fetch(src[1], { signal: AbortSignal.timeout(4000) });
    return r.ok ? await r.arrayBuffer() : null;
  } catch {
    return null;
  }
}

/** Gọi API có hạn giờ ngắn — máy chủ ngủ / bị đình chỉ thì thẻ vẫn ra (không số đo), không treo link. */
export async function apiJson<T>(path: string, ms = 3500): Promise<T | null> {
  try {
    const r = await fetch(`${API}${path}`, { signal: AbortSignal.timeout(ms), next: { revalidate: 1800 } });
    return r.ok ? ((await r.json()) as T) : null;
  } catch {
    return null;
  }
}

export type CardData = {
  kicker: string;
  title: string;
  lines: { text: string; tone?: "water" | "ok" | "dim" | "gold" }[];
  years?: { year: number; wet: boolean }[] | null;
  foot: string;
};

export async function renderCard(d: CardData) {
  const [regular, bold] = await Promise.all([font(500), font(800)]);
  const fonts = [
    ...(regular ? [{ name: "BVP", data: regular, weight: 500 as const, style: "normal" as const }] : []),
    ...(bold ? [{ name: "BVP", data: bold, weight: 800 as const, style: "normal" as const }] : []),
  ];
  const tone = (t?: string) => (t === "water" ? C.water : t === "ok" ? C.ok : t === "gold" ? C.gold : t === "dim" ? C.dim : C.text);
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: C.bg, color: C.text,
                    padding: "56px 64px", fontFamily: "BVP", position: "relative" }}>
        <div style={{ position: "absolute", right: -160, top: -160, width: 560, height: 560, borderRadius: 9999,
                      border: `2px solid ${C.line}`, display: "flex" }} />
        <div style={{ position: "absolute", right: -60, top: -60, width: 360, height: 360, borderRadius: 9999,
                      border: `2px solid ${C.line}`, display: "flex" }} />
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div style={{ width: 44, height: 44, borderRadius: 12, background: C.gold, display: "flex", alignItems: "center", justifyContent: "center" }}>
            <div style={{ width: 18, height: 18, borderRadius: 9999, border: `4px solid ${C.bg}`, display: "flex" }} />
          </div>
          <div style={{ fontSize: 30, fontWeight: 800, display: "flex" }}>TerraTwin</div>
          <div style={{ fontSize: 22, color: C.dim, display: "flex", marginLeft: 8 }}>Sự thật về một mảnh đất</div>
        </div>
        <div style={{ marginTop: 44, fontSize: 24, color: C.gold, fontWeight: 800, letterSpacing: 2, display: "flex" }}>{d.kicker}</div>
        <div style={{ marginTop: 10, fontSize: d.title.length > 34 ? 52 : 64, fontWeight: 800, lineHeight: 1.1, display: "flex", maxWidth: 1000 }}>{d.title}</div>
        <div style={{ marginTop: 26, display: "flex", flexDirection: "column", gap: 10 }}>
          {d.lines.map((l, i) => (
            <div key={i} style={{ fontSize: 30, color: tone(l.tone), display: "flex", maxWidth: 1060 }}>{l.text}</div>
          ))}
        </div>
        {d.years && d.years.length > 0 && (
          <div style={{ marginTop: 28, display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 10 }}>
              {d.years.map((y) => (
                <div key={y.year} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
                  <div style={{ width: 84, height: 40, borderRadius: 8, display: "flex",
                                background: y.wet ? C.water : C.panel, border: `2px solid ${y.wet ? C.water : C.line}` }} />
                  <div style={{ fontSize: 18, color: C.dim, display: "flex" }}>{String(y.year)}</div>
                </div>
              ))}
            </div>
            <div style={{ fontSize: 18, color: C.dim, display: "flex" }}>Ô sáng = năm radar thấy nước</div>
          </div>
        )}
        <div style={{ marginTop: "auto", fontSize: 22, color: C.dim, display: "flex" }}>{d.foot}</div>
      </div>
    ),
    { ...OG_SIZE, fonts: fonts.length ? fonts : undefined },
  );
}
