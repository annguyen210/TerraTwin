"use client";
/**
 * THẺ "TIN RAO ĐÃ KIỂM" (3/12/2026) — người bán đăng kèm tin rao (Chợ Tốt, Batdongsan, Zalo, Facebook) một ảnh vuông 1080 px
 * + đoạn chữ dán sẵn, có QR tới trang hồ sơ công khai. Người mua quét → tự kiểm → chủ hồ sơ thấy lượt kiểm tăng
 * (backend/app/services/dossier_checks.py). Mỗi tin rao như vậy là một lần TerraTwin được giới thiệu tận tay người mua.
 *
 * TRUNG THỰC: chỉ in lại đúng số đo ĐÃ KÝ trong hồ sơ — kể cả khi bất lợi cho người bán (nước phủ N đợt, tin rao có câu
 * mâu thuẫn). Không có chữ "an toàn", "không ngập" do TerraTwin tự thêm; người mua đọc số và quét QR để xem nguồn.
 * Vẽ bằng canvas ngay trên máy (không gửi gì lên máy chủ). QR vẽ lại từ đường path của SVG segno bằng Path2D — vẽ ảnh SVG
 * lên canvas thì một số trình duyệt "làm bẩn" canvas và chặn xuất ảnh.
 */
import { useEffect, useRef, useState } from "react";
import { Copy, Download, Megaphone } from "lucide-react";
import type { Dossier } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const S = 1080;

function qrPaths(dataUri: string | null | undefined): { w: number; scale: number; paths: { d: string; fill?: string; stroke?: string }[] } | null {
  if (!dataUri) return null;
  try {
    const raw = dataUri.startsWith("data:image/svg+xml;base64,") ? atob(dataUri.split(",")[1])
      : decodeURIComponent(dataUri.replace(/^data:image\/svg\+xml(;charset=utf-8)?,/, ""));
    const doc = new DOMParser().parseFromString(raw, "image/svg+xml");
    const svg = doc.querySelector("svg");
    if (!svg) return null;
    const w = parseFloat(svg.getAttribute("width") || "0");
    const paths = [...doc.querySelectorAll("path")].map((p) => ({
      d: p.getAttribute("d") || "", fill: p.getAttribute("fill") || undefined, stroke: p.getAttribute("stroke") || undefined,
    }));
    // segno đặt phép phóng ở thẻ <g transform="scale(4)"> bao các path (không ở từng path)
    const m = /scale\(([\d.]+)\)/.exec(doc.querySelector("[transform]")?.getAttribute("transform") || "");
    return w > 0 && paths.length ? { w, scale: m ? parseFloat(m[1]) : 1, paths } : null;
  } catch {
    return null;
  }
}

function wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/)) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width > maxW && line) { out.push(line); line = word; } else line = next;
  }
  if (line) out.push(line);
  return out;
}

export default function ListingCard({ d }: { d: Dossier }) {
  const { t, lang } = useLang();
  const cv = useRef<HTMLCanvasElement>(null);
  const [copied, setCopied] = useState(false);
  const [ready, setReady] = useState(false);
  const f = d.facts;
  const w = f.water_history_radar;
  const tr = f.terrain;
  const lc = f.listing_check;
  const date = (iso: string) => { const [y, m, dd] = iso.slice(0, 10).split("-"); return `${dd}/${m}/${y}`; };

  // Các dòng số liệu — CHỈ từ phần đã ký.
  const lines: string[] = [];
  if (w) lines.push(w.n_events === 0
    ? t(`Radar vệ tinh ${w.first.slice(0, 4)}–${w.last.slice(0, 4)}: không thấy nước phủ thửa trong ${w.n_scenes} cảnh`,
        `Satellite radar ${w.first.slice(0, 4)}–${w.last.slice(0, 4)}: no water on the plot in ${w.n_scenes} scenes`)
    : t(`Radar vệ tinh ${w.first.slice(0, 4)}–${w.last.slice(0, 4)}: nước phủ thửa ${w.n_events} đợt (${w.n_scenes} cảnh)`,
        `Satellite radar ${w.first.slice(0, 4)}–${w.last.slice(0, 4)}: water covered the plot ${w.n_events} times (${w.n_scenes} scenes)`));
  const wa = d.water_annual;
  if (wa && wa.years_with_water > 0) lines.push(t(`${wa.years_with_water}/${wa.years_observed} ${wa.basis === "season" ? "mùa lũ" : "năm"} có nước phủ thửa (${wa.first_year}–${wa.last_year})`,
                                                  `${wa.years_with_water}/${wa.years_observed} ${wa.basis === "season" ? "flood seasons" : "years"} with water (${wa.first_year}–${wa.last_year})`));
  if (tr) lines.push(t(`Cao độ ${tr.elevation_m} m · thấp hơn ${tr.lower_than_pct}% đất trong ${tr.radius_km} km`,
                       `Elevation ${tr.elevation_m} m · lower than ${tr.lower_than_pct}% of land within ${tr.radius_km} km`));
  if (lc) {
    const n = (k: string) => lc.counts[k] ?? 0;
    lines.push(t(`Đối chiếu tin rao: ${n("contradicted")} mâu thuẫn · ${n("consistent")} khớp · ${n("insufficient")} chưa đủ dữ liệu`,
                 `Listing check: ${n("contradicted")} contradicted · ${n("consistent")} consistent · ${n("insufficient")} not enough data`));
  }
  const seal = t(`Hồ sơ số ${String(d.seq).padStart(6, "0")} · ký số Ed25519 · phát hành ${date(d.issued_at)}`,
                 `Dossier no. ${String(d.seq).padStart(6, "0")} · Ed25519-signed · issued ${date(d.issued_at)}`);
  const text = [
    t("Hồ sơ đất số TerraTwin cho thửa này (ký số, ai cũng tự kiểm được):", "TerraTwin land dossier for this plot (digitally signed, anyone can verify):"),
    d.url,
    ...lines.map((l) => `• ${l}`),
    t("Mở link hoặc quét QR để tự kiểm số đo và nguồn — không cần tin lời người bán.",
      "Open the link or scan the QR to check the measurements and sources yourself — no need to take the seller's word."),
  ].join("\n");

  useEffect(() => {
    const c = cv.current;
    if (!c) return;
    let cancelled = false;
    (async () => {
      const fam = getComputedStyle(document.body).fontFamily || "system-ui, sans-serif";
      const mono = getComputedStyle(document.documentElement).getPropertyValue("--font-mono-stack") || "monospace";
      // Canvas KHÔNG tự tải phông: cỡ/đậm nào chưa dùng trên trang thì vẽ bằng phông dự phòng. Tải trước đúng các kiểu
      // dùng dưới đây, kèm chữ tiếng Việt để trình duyệt tải cả bộ ký tự tiếng Việt (unicode-range).
      const vi = "Đối chiếu tin rao ĐẠT Hồ sơ đất đã ký số 0123456789";
      try {
        await Promise.all([`800 40px ${fam}`, `500 28px ${fam}`, `700 54px ${fam}`, `500 31px ${fam}`, `600 27px ${fam}`,
                           `700 30px ${fam}`, `500 26px ${mono}`, `500 24px ${mono}`].map((x) => document.fonts.load(x, vi)));
        await document.fonts.ready;
      } catch { /* không có Font Loading API: vẽ bằng phông sẵn có */ }
      if (cancelled) return;
      const ctx = c.getContext("2d");
      if (!ctx) return;
      // Nền giấy khảo sát (hướng A) — đọc rõ khi đăng kèm ảnh chụp đất, in ra cũng đẹp.
      ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, S, S);
      ctx.fillStyle = "#1d5f8a"; ctx.fillRect(0, 0, S, 14);
      ctx.fillStyle = "#16202a"; ctx.font = `800 40px ${fam}`; ctx.fillText("TerraTwin", 72, 112);
      ctx.fillStyle = "#56626e"; ctx.font = `500 28px ${fam}`;
      ctx.fillText(t("Sự thật về một mảnh đất — đo bằng vệ tinh", "The truth about a plot — measured by satellite"), 72, 158);
      ctx.fillStyle = "#16202a"; ctx.font = `700 54px ${fam}`;
      let y = 262;
      for (const l of wrap(ctx, t("Tin rao này kèm hồ sơ đất đã ký số", "This listing comes with a signed land dossier"), S - 144)) { ctx.fillText(l, 72, y); y += 64; }
      ctx.font = `500 26px ${mono}`; ctx.fillStyle = "#56626e";
      ctx.fillText(`${f.location.lat.toFixed(5)} N · ${f.location.lon.toFixed(5)} E${f.location.area_ha ? ` · ${f.location.area_ha} ha` : ""}`, 72, y + 4);
      y += 50;
      ctx.strokeStyle = "#dfe4ea"; ctx.lineWidth = 2;
      ctx.font = `500 31px ${fam}`; ctx.fillStyle = "#16202a";
      for (const l of lines) {
        ctx.beginPath(); ctx.moveTo(72, y); ctx.lineTo(S - 72, y); ctx.stroke();
        y += 50;
        for (const part of wrap(ctx, l, S - 144 - 330)) { ctx.fillText(part, 72, y); y += 42; }
        y += 6;
      }
      ctx.beginPath(); ctx.moveTo(72, y); ctx.lineTo(S - 400, y); ctx.stroke();
      // Dải "đã ký"
      ctx.fillStyle = "#eef5f1"; ctx.fillRect(72, S - 214, S - 144, 64);
      ctx.fillStyle = "#1c5a3b"; ctx.font = `600 27px ${fam}`; ctx.fillText(seal, 96, S - 172);
      ctx.fillStyle = "#16202a"; ctx.font = `700 30px ${fam}`;
      ctx.fillText(t("Quét QR để tự kiểm — không cần tin lời người bán", "Scan the QR to check — no need to trust the seller"), 72, S - 100);
      ctx.fillStyle = "#1d5f8a"; ctx.font = `500 24px ${mono}`; ctx.fillText(d.url.replace(/^https?:\/\//, ""), 72, S - 60);
      // QR
      const q = qrPaths(d.qr);
      if (q) {
        const size = 300, x0 = S - 72 - size, y0 = S - 214 - 24 - size;
        ctx.save(); ctx.translate(x0, y0); ctx.scale(size / q.w, size / q.w); ctx.scale(q.scale, q.scale);
        ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, q.w / q.scale, q.w / q.scale);
        for (const p of q.paths) {
          const path = new Path2D(p.d);
          if (p.stroke) { ctx.strokeStyle = p.stroke; ctx.lineWidth = 1; ctx.stroke(path); }
          else if (p.fill && p.fill !== "none") { ctx.fillStyle = p.fill; ctx.fill(path); }
        }
        ctx.restore();
      }
      if (!cancelled) setReady(true);
    })();
    return () => { cancelled = true; };
  }, [d, lang]); // eslint-disable-line react-hooks/exhaustive-deps

  function download() {
    const c = cv.current;
    if (!c) return;
    const a = document.createElement("a");
    a.href = c.toDataURL("image/png");
    a.download = `terratwin-tin-rao-${d.id}.png`;
    a.click();
  }
  async function copy() {
    try { await navigator.clipboard.writeText(text); setCopied(true); window.setTimeout(() => setCopied(false), 2500); } catch { /* bỏ qua */ }
  }

  return (
    <section className="dos-section lcard">
      <h2><Megaphone size={18} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Đăng kèm tin rao bán đất", "Attach to a land listing")}</h2>
      <p className="dos-note">
        {t("Ảnh vuông để đăng cùng ảnh thửa (Chợ Tốt, Batdongsan, Zalo, Facebook) và đoạn chữ dán vào tin. Người mua quét QR là tự kiểm được số đo và nguồn; lượt kiểm hiện ở đầu trang này. Thẻ in lại đúng số đã ký — kể cả số bất lợi.",
           "A square image to post with your plot photos (Chợ Tốt, Batdongsan, Zalo, Facebook) and text to paste into the listing. Buyers scan the QR to check the measurements and sources; checks show at the top of this page. The card repeats the signed figures exactly — including unfavourable ones.")}
      </p>
      <div className="lcard-row">
        <canvas ref={cv} width={S} height={S} className="lcard-canvas" role="img"
                aria-label={t("Xem trước ảnh đăng kèm tin rao", "Preview of the listing image")} />
        <div className="lcard-side">
          <pre className="lcard-text">{text}</pre>
          <div className="bat-row">
            <button type="button" className="bat-btn" onClick={download} disabled={!ready}>
              <Download size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Tải ảnh (PNG)", "Download image (PNG)")}
            </button>
            <button type="button" className="bat-btn ghost" onClick={copy}>
              <Copy size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {copied ? t("Đã chép", "Copied") : t("Chép đoạn chữ", "Copy text")}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
