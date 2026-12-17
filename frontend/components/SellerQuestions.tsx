"use client";

/**
 * CÂU NÊN HỎI NGƯỜI BÁN + GỬI KẾT QUẢ (v1.30.0, 17/12/2026 — đợt G6 "chỉ TerraTwin có", bản 2/3).
 *
 * SellerQuestionsBlock — danh sách ngắn để cầm điện thoại gọi người bán: mỗi câu sinh từ một dấu hiệu của chính tin này
 * (backend services/seller_questions.py), kèm "vì sao hỏi"; nút chép cả danh sách.
 * ShareResult — dựng MỘT ẢNH tóm tắt ngay trên máy (canvas, không gửi chữ tin lên đâu) rồi mở bảng chia sẻ của điện thoại
 * (Zalo, Messenger…) qua Web Share; máy không chia sẻ được tệp thì tải ảnh về + chép liên kết thửa.
 */
import { useState } from "react";
import { MessageCircleQuestion, Share2 } from "lucide-react";
import type { ListingCheckResult, SellerQuestions } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export function SellerQuestionsBlock({ s }: { s: SellerQuestions }) {
  const { t } = useLang();
  const [copied, setCopied] = useState(false);
  function copy() {
    navigator.clipboard?.writeText(s.text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000); }).catch(() => {});
  }
  return (
    <section className="pr sq" aria-labelledby="sq-h">
      <h3 id="sq-h"><MessageCircleQuestion size={18} aria-hidden /> {t("Câu nên hỏi người bán", "Questions to ask the seller")}</h3>
      <ol className="sq-list">
        {s.questions.map((x, i) => (
          <li key={i}><b>{x.q}</b>{x.why && <p>{t("Vì sao hỏi: ", "Why ask: ")}{x.why}</p>}</li>
        ))}
      </ol>
      <div className="gn-actions">
        <button className="bat-btn ghost" onClick={copy}>{copied ? t("Đã chép danh sách", "List copied") : t("Chép danh sách câu hỏi", "Copy the questions")}</button>
      </div>
      <p className="eu-src">{s.note}</p>
    </section>
  );
}

/** Ngắt chữ theo bề rộng (đo bằng canvas) — trả các dòng, tối đa `max` dòng (dòng cuối thêm "…"). */
function wrap(ctx: CanvasRenderingContext2D, text: string, width: number, max: number): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    const next = cur ? `${cur} ${w}` : w;
    if (ctx.measureText(next).width <= width) { cur = next; continue; }
    if (cur) lines.push(cur);
    cur = w;
    if (lines.length === max) break;
  }
  if (cur && lines.length < max) lines.push(cur);
  if (lines.length === max && words.join(" ").length > lines.join(" ").length) lines[max - 1] = lines[max - 1].replace(/\s*\S*$/, " …");
  return lines;
}

function css(name: string, fallback: string): string {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

/** Ảnh 1080×1350 (khổ 4:5 hợp Zalo/Facebook): câu đầu, số câu khớp/mâu thuẫn, giá, 3 câu hỏi đầu, liên kết thửa. */
async function renderCard(r: ListingCheckResult, lat: number, lon: number, demo: boolean, t: (vi: string, en: string) => string): Promise<Blob | null> {
  const W = 1080, H = 1350, P = 72;
  const c = document.createElement("canvas");
  c.width = W; c.height = H;
  const ctx = c.getContext("2d");
  if (!ctx) return null;
  const ink = "#1b2420", dim = "#56615b", accent = css("--terra", "#1f6b47"), bad = "#b3261e", warn = "#9a6410", ok = "#1f7a4c";
  const font = (px: number, w = 400) => `${w} ${px}px system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif`;
  ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = accent; ctx.fillRect(0, 0, W, 132);
  ctx.fillStyle = "#ffffff"; ctx.font = font(44, 700); ctx.fillText("TerraTwin", P, 82);
  ctx.font = font(30); ctx.fillText(t("Kiểm tin rao đất trước khi mua", "Check a land listing before you buy"), P + 250, 80);
  let y = 132 + 64;
  if (demo) {
    ctx.fillStyle = warn; ctx.font = font(28, 700);
    ctx.fillText(t("TIN MẪU do TerraTwin soạn để minh hoạ — không phải tin rao thật", "SAMPLE listing written by TerraTwin — not a real ad"), P, y);
    y += 54;
  }
  if (r.headline) {
    ctx.fillStyle = r.headline.level === "bad" ? bad : r.headline.level === "ok" ? ok : ink;
    ctx.font = font(38, 700);
    for (const line of wrap(ctx, r.headline.text, W - 2 * P, 5)) { ctx.fillText(line, P, y); y += 50; }
    y += 14;
  }
  ctx.fillStyle = ink; ctx.font = font(32, 600);
  ctx.fillText(t(`${r.counts.contradicted || 0} mâu thuẫn · ${r.counts.consistent || 0} khớp · ${r.counts.insufficient || 0} không đủ dữ liệu`,
                 `${r.counts.contradicted || 0} contradicted · ${r.counts.consistent || 0} consistent · ${r.counts.insufficient || 0} not enough data`), P, y);
  y += 60;
  if (r.price?.available) {
    const v = r.price.verdict;
    ctx.fillStyle = v === "very_low" || v === "very_high" ? bad : v === "typical" ? ok : warn;
    ctx.font = font(30, 600);
    for (const line of wrap(ctx, r.price.message, W - 2 * P, 3)) { ctx.fillText(line, P, y); y += 42; }
    y += 18;
  }
  const qs = r.questions?.questions.slice(0, 3) ?? [];
  if (qs.length) {
    ctx.fillStyle = accent; ctx.font = font(32, 700);
    ctx.fillText(t("Nên hỏi người bán:", "Ask the seller:"), P, y); y += 50;
    ctx.fillStyle = ink; ctx.font = font(29);
    qs.forEach((x, i) => {
      const lines = wrap(ctx, `${i + 1}. ${x.q}`, W - 2 * P, 3);
      for (const line of lines) { if (y < H - 190) { ctx.fillText(line, P, y); y += 40; } }
      y += 10;
    });
  }
  ctx.fillStyle = "#eef2ef"; ctx.fillRect(0, H - 160, W, 160);
  ctx.fillStyle = dim; ctx.font = font(26);
  ctx.fillText(t("Xem số đo của thửa:", "See the plot's measurements:"), P, H - 106);
  ctx.fillStyle = accent; ctx.font = font(28, 600);
  ctx.fillText(`terratwin-web.vercel.app/plot/${lat.toFixed(5)},${lon.toFixed(5)}`, P, H - 66);
  ctx.fillStyle = dim; ctx.font = font(22);
  ctx.fillText(t("Đối chiếu dữ liệu đo — không phải kết luận pháp lý về người bán.", "Compared against measured data — not a legal finding about the seller."), P, H - 28);
  return await new Promise((res) => c.toBlob((b) => res(b), "image/png"));
}

export function ShareResult({ r, lat, lon, demo }: { r: ListingCheckResult; lat: number; lon: number; demo: boolean }) {
  const { t } = useLang();
  const [state, setState] = useState<"" | "busy" | "shared" | "saved" | "err">("");
  async function share() {
    setState("busy");
    try {
      const blob = await renderCard(r, lat, lon, demo, t);
      if (!blob) throw new Error("canvas");
      const file = new File([blob], "terratwin-kiem-tin-rao.png", { type: "image/png" });
      const url = `${window.location.origin}/plot/${lat.toFixed(5)},${lon.toFixed(5)}`;
      const text = t("Kết quả kiểm tin rao đất bằng TerraTwin — xem số đo của thửa:", "Land listing check by TerraTwin — see the plot's measurements:");
      if (navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file], title: "TerraTwin", text: `${text} ${url}` });
        setState("shared");
        return;
      }
      const a = document.createElement("a");                 // máy tính: tải ảnh về + chép liên kết để dán vào Zalo
      a.href = URL.createObjectURL(blob); a.download = file.name; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      navigator.clipboard?.writeText(`${text} ${url}`).catch(() => {});
      setState("saved");
    } catch (e) {
      setState((e as Error).name === "AbortError" ? "" : "err");   // người dùng tự đóng bảng chia sẻ thì không báo lỗi
    }
  }
  return (
    <div className="sq-share">
      <button className="bat-btn" onClick={share} disabled={state === "busy"}>
        <Share2 size={16} aria-hidden="true" /> {state === "busy" ? t("Đang dựng ảnh…", "Building the image…") : t("Gửi kết quả cho người thân (ảnh)", "Send the result to family (image)")}
      </button>
      <span className="doc-note" role="status" aria-live="polite">
        {state === "shared" ? t("Đã mở bảng chia sẻ.", "Share sheet opened.")
          : state === "saved" ? t("Đã tải ảnh về và chép liên kết thửa — dán vào Zalo/Messenger kèm ảnh.", "Image downloaded and plot link copied — paste both into your chat app.")
          : state === "err" ? t("Không dựng được ảnh trên trình duyệt này.", "Couldn't build the image in this browser.")
          : t("Ảnh dựng ngay trên máy bạn — chữ tin rao không gửi lên đâu.", "The image is built on your device — the listing text is not uploaded.")}
      </span>
    </div>
  );
}
