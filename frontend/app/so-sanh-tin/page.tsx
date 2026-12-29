"use client";

/**
 * SO SÁNH TIN RAO — /so-sanh-tin (v1.33.0, 21/12/2026).
 *
 * Người mua thường phân vân giữa 2–3 mảnh. Trang này kiểm từng tin bằng đúng bộ kiểm tin rao (POST /api/listing/check: số đo
 * radar, giá so với khu vực, giấy tờ, thẻ thông tin CRF, độ "nổ") rồi đặt cạnh nhau trên MỘT bảng, đếm số DẤU HIỆU RỦI RO của
 * từng tin. Đếm dấu hiệu — không phải điểm định giá, không xếp hạng người bán; chữ tin không lưu (như ô kiểm tin rao).
 */
import { useState } from "react";
import Link from "next/link";
import { Columns3, Plus, X } from "lucide-react";
import AppShell from "@/components/AppShell";
import CopyEvidence from "@/components/CopyEvidence";
import { listingCheck, waterPoll, waterStart, type ListingCheckResult } from "@/lib/api";
import { findCoordInText, inVietnam, outsideMessage, parseCoord } from "@/lib/geo";
import { useLang } from "@/lib/i18n";

type Slot = { id: number; name: string; text: string; loc: string; r: ListingCheckResult | null; busy: string | null; err: string | null; at: { lat: number; lon: number } | null };
// rà mã PR #116: mỗi ô có id + tên CỐ ĐỊNH — kết quả trả về muộn ghi theo id, xoá ô khác không làm lệch
const mk = (id: number, name: string): Slot => ({ id, name, text: "", loc: "", r: null, busy: null, err: null, at: null });

/** Dấu hiệu rủi ro của MỘT tin — đếm minh bạch, mỗi loại tối đa theo số thật tìm thấy. */
function flags(r: ListingCheckResult): number {
  const paperHigh = (r.paper?.items ?? []).filter((i) => i.severity === "high").length;
  const self = r.fields?.checks?.length ?? 0;
  const price = r.price?.verdict === "very_low" || r.price?.verdict === "very_high" ? 1 : 0;
  const hype = r.hype?.level === "high" ? 1 : 0;
  return (r.counts.contradicted || 0) + paperHigh + self + price + hype;
}

export default function CompareListingsPage() {
  const { t } = useLang();
  const [slots, setSlots] = useState<Slot[]>([mk(0, "A"), mk(1, "B")]);
  const [copyRun, setCopyRun] = useState(0);
  const [copyItems, setCopyItems] = useState<{ name: string; text: string }[]>([]);
  const set = (id: number, p: Partial<Slot>) => setSlots((s) => s.map((x) => (x.id === id ? { ...x, ...p } : x)));

  function where(s: Slot): { lat: number; lon: number } | string {
    const c = s.loc.trim() ? parseCoord(s.loc) : findCoordInText(s.text);
    if (!c) return t("Cần vị trí: dán toạ độ hoặc link Google Maps của mảnh đất.", "Location needed: paste the plot's coordinates or a Google Maps link.");
    if (!inVietnam(c.lat, c.lon)) return outsideMessage(c.lat, c.lon);
    return { lat: c.lat, lon: c.lon };
  }

  async function checkOne(s: Slot) {
    const i = s.id;
    const w = where(s);
    if (typeof w === "string") { set(i, { err: w, r: null }); return; }
    set(i, { busy: t("Đang đối chiếu…", "Checking…"), err: null, at: w });
    try { set(i, { r: await listingCheck(s.text, w.lat, w.lon), busy: null }); }
    catch (e) { set(i, { err: (e as Error).message, busy: null }); }
  }

  async function readWater(s: Slot) {
    const i = s.id;
    if (!s.at) return;
    set(i, { busy: t("Đang đọc ảnh radar…", "Reading radar…") });
    try {
      const j = await waterStart(s.at.lat, s.at.lon);
      let id = j.state === "done" ? null : j.job_id!;
      while (id) {
        await new Promise((r) => setTimeout(r, 3000));
        const p = await waterPoll(id);
        if (p.progress) set(i, { busy: t(`Đang đọc ${p.progress.done}/${p.progress.total} cảnh radar…`, `Reading ${p.progress.done}/${p.progress.total} radar scenes…`) });
        if (p.state === "done") id = null;
        if (p.state === "error") throw new Error(p.message || "radar");
      }
      set(i, { r: await listingCheck(s.text, s.at.lat, s.at.lon), busy: null });
    } catch (e) { set(i, { err: (e as Error).message, busy: null }); }
  }

  const ready = slots.filter((s) => s.text.trim().length >= 10);
  // rà mã PR #155: sửa / bỏ tin sau khi so → kết quả chép cũ không còn đúng → gỡ khối tới khi bấm So sánh lại
  const copyFresh = copyItems.length >= 2 && copyItems.every((c) => slots.some((s) => s.name === c.name && s.text === c.text));
  const done = slots.filter((s) => s.r).map((s) => ({ s, i: s.id }));
  const scored = done.map((x) => ({ name: x.s.name, n: flags(x.s.r!) }));
  const min = scored.length ? Math.min(...scored.map((x) => x.n)) : 0;
  const best = scored.filter((x) => x.n === min);

  const rows: { key: string; label: string; cell: (r: ListingCheckResult) => { text: string; bad: number } }[] = [
    { key: "price", label: t("Giá so với khu vực", "Price vs the area"), cell: (r) => r.price?.available
        ? { text: `${r.price.ppm2_text} · ${r.price.verdict === "typical" ? t("trong khoảng phổ biến", "typical")
            : (r.price.percentile ?? 50) < 50 ? t(`thấp hơn ~${Math.round(100 - (r.price.percentile ?? 50))}% tin`, `below ~${Math.round(100 - (r.price.percentile ?? 50))}%`)
            : t(`cao hơn ~${Math.round(r.price.percentile ?? 50)}% tin`, `above ~${Math.round(r.price.percentile ?? 50)}%`)}`,
            bad: r.price.verdict === "very_low" || r.price.verdict === "very_high" ? 1 : 0 }
        : { text: t("chưa đọc được giá", "price not read"), bad: 0 } },
    { key: "contra", label: t("Câu trái với số đo", "Claims contradicted by data"), cell: (r) => {
        const bad = r.claims.filter((c) => c.verdict === "contradicted").map((c) => c.label);
        return { text: bad.length ? `${bad.length}: ${bad.join(", ")}` : t("0", "0"), bad: bad.length }; } },
    { key: "na", label: t("Câu vệ tinh chưa kiểm được", "Claims satellites can't check"), cell: (r) => ({ text: String(r.counts.insufficient || 0), bad: 0 }) },
    { key: "paper", label: t("Rủi ro giấy tờ mức cao", "High paperwork risks"), cell: (r) => {
        const hi = (r.paper?.items ?? []).filter((x) => x.severity === "high").map((x) => x.label);
        return { text: hi.length ? `${hi.length}: ${hi.join(", ")}` : "0", bad: hi.length }; } },
    { key: "self", label: t("Tin tự mâu thuẫn", "Self-contradicting"), cell: (r) => {
        const n = r.fields?.checks?.length ?? 0;
        return { text: n ? t(`${n} chỗ (vd ngang × sâu ≠ diện tích)`, `${n} (e.g. width × depth ≠ area)`) : "0", bad: n }; } },
    { key: "hype", label: t("Độ “nổ” của lời rao", "How hyped the ad is"), cell: (r) => r.hype
        ? { text: r.hype.level === "high" ? t(`cao (~${Math.min(99, Math.round(r.hype.percentile))}%)`, `high (~${Math.min(99, Math.round(r.hype.percentile))}%)`)
            : r.hype.level === "mid" ? t("vừa", "moderate") : t("trung tính", "neutral"), bad: r.hype.level === "high" ? 1 : 0 }
        : { text: "—", bad: 0 } },
    { key: "steps", label: t("Bước phải thêm khi mua", "Extra buying steps"), cell: (r) => ({ text: String(r.buy_steps?.added ?? 0), bad: 0 }) },
  ];

  return (
    <AppShell>
      <main className="cmp-wrap">
        <p className="dos-eyebrow">{t("SO SÁNH TIN RAO", "COMPARE LISTINGS")}</p>
        <h1><Columns3 size={24} aria-hidden="true" className="ui-ic" /> {t("Đang phân vân giữa vài mảnh? Đặt các tin rao cạnh nhau", "Torn between plots? Put the listings side by side")}</h1>
        <p className="cmp-lede">{t("Dán 2–3 tin rao kèm vị trí — đếm dấu hiệu rủi ro của từng tin trên một bảng. Chữ tin không được lưu.",
                                   "Paste 2–3 listings with locations — each one's risk signs counted on one table. Listing text is not stored.")}</p>

        <div className="sst-grid">
          {slots.map((s) => (
            <section key={s.id} className="sst-slot" aria-label={t(`Tin ${s.name}`, `Listing ${s.name}`)}>
              <div className="sst-head"><b>{t(`Tin ${s.name}`, `Listing ${s.name}`)}</b>
                {/* rà mã PR #116: không xoá ô đang đối chiếu; nút riêng (không dùng .cmp-x định vị tuyệt đối) */}
                {slots.length > 2 && <button type="button" className="sst-x" disabled={!!s.busy} aria-label={t(`Bỏ tin ${s.name}`, `Remove listing ${s.name}`)}
                  onClick={() => setSlots((x) => x.filter((y) => y.id !== s.id))}><X size={14} aria-hidden="true" /></button>}</div>
              <label className="pk-field">{t("Nội dung tin rao", "Listing text")}
                <textarea rows={5} maxLength={5000} value={s.text} aria-label={t(`Nội dung tin ${s.name}`, `Listing ${s.name} text`)}
                          onChange={(e) => set(s.id, { text: e.target.value, r: null, at: null })} /></label>
              <label className="pk-field">{t("Vị trí mảnh đất (toạ độ hoặc link Google Maps)", "Plot location (coordinates or Google Maps link)")}
                <input className="bat-input" value={s.loc} placeholder="16.5918, 107.5048" aria-label={t(`Vị trí mảnh đất của tin ${s.name}`, `Plot location for listing ${s.name}`)}
                       onChange={(e) => set(s.id, { loc: e.target.value, r: null, at: null })} /></label>
              {s.busy && <p className="ws-hint" role="status">{s.busy}</p>}
              {s.err && <p className="bat-err" role="alert">{s.err}</p>}
              {s.r?.headline && <p className={`lc-head lc-head-${s.r.headline.level}`}>{s.r.headline.text}</p>}
              {s.r?.needs_water && !s.busy && (
                <button type="button" className="bat-btn ghost" onClick={() => readWater(s)}>
                  {t("Đọc lịch sử nước radar (~2 phút) rồi so lại", "Read the radar water history (~2 min) and re-check")}</button>)}
              {s.at && <Link className="sst-plot" href={`/plot/${s.at.lat},${s.at.lon}`}>{t("Mở hồ sơ thửa này →", "Open this plot's record →")}</Link>}
            </section>
          ))}
        </div>
        <div className="gn-actions">
          {slots.length < 3 && <button type="button" className="bat-btn ghost" onClick={() => setSlots((x) => [...x, mk(Math.max(...x.map((y) => y.id)) + 1, ["A", "B", "C"].find((n) => !x.some((y) => y.name === n)) ?? "C")])}>
            <Plus size={15} aria-hidden="true" /> {t("Thêm tin thứ ba", "Add a third listing")}</button>}
          <button type="button" className="bat-btn" disabled={ready.length < 2 || slots.some((s) => s.busy)}
                  onClick={() => {
                    slots.forEach((s) => { if (s.text.trim().length >= 10) checkOne(s); });
                    // v1.61.0 — so chữ hai tin (không cần vị trí): đoạn chép nguyên văn + số bị đổi
                    setCopyItems(ready.map((s) => ({ name: s.name, text: s.text }))); setCopyRun((n) => n + 1);
                  }}>
            {t("So sánh các tin", "Compare the listings")}</button>
        </div>

        {copyFresh && <CopyEvidence items={copyItems} run={copyRun} />}

        {done.length >= 2 && (
          <>
            <p className="px-msg px-msg-ok" role="status">
              {best.length === done.length
                ? t(`Các tin có cùng số dấu hiệu rủi ro (${min}) — xem từng dòng bên dưới để chọn.`, `All listings have the same number of risk signs (${min}) — read the rows below to choose.`)
                : t(`Tin ít dấu hiệu rủi ro nhất: ${best.map((b) => b.name).join(", ")} (${min} dấu hiệu). Ít dấu hiệu chưa phải bảo đảm — vẫn xem sổ gốc và hỏi người bán.`,
                    `Fewest risk signs: ${best.map((b) => b.name).join(", ")} (${min}). Fewer signs is not a guarantee — still check the certificate and ask the seller.`)}</p>
            <div className="cmp-table" role="table" aria-label={t("Bảng so sánh tin rao", "Listing comparison table")}
                 style={{ ["--n" as string]: String(done.length) }}>
              <div className="cmp-row cmp-headrow" role="row">
                <div className="cmp-label" role="columnheader">{t("Tiêu chí", "Criterion")}</div>
                {done.map((d) => <div key={d.i} className="cmp-col" role="columnheader"><b>{t(`Tin ${d.s.name}`, `Listing ${d.s.name}`)}</b>
                  <small>{t(`${flags(d.s.r!)} dấu hiệu rủi ro`, `${flags(d.s.r!)} risk signs`)}</small></div>)}
              </div>
              {rows.map((row) => {
                const cells = done.map((d) => row.cell(d.s.r!));
                const lo = Math.min(...cells.map((c) => c.bad));
                return (
                  <div key={row.key} className="cmp-row" role="row">
                    <div className="cmp-label" role="rowheader">{row.label}</div>
                    {cells.map((c, k) => (
                      <div key={k} role="cell" className={`cmp-cell${c.bad > lo ? " sst-bad" : ""}`}>
                        <small className="cmp-colname">{t(`Tin ${done[k].s.name}`, `Listing ${done[k].s.name}`)}</small>
                        <span>{c.text}</span>
                      </div>))}
                  </div>
                );
              })}
            </div>
            <p className="eu-src">{t("Dấu hiệu rủi ro = câu trái với số đo + rủi ro giấy tờ mức cao + chỗ tin tự mâu thuẫn + giá rẻ/đắt bất thường so với khu vực + lời rao “nổ” cao. Đây là đếm dấu hiệu từ chữ tin và số đo — không phải định giá, không phải kết luận pháp lý về người bán.",
                                     "Risk signs = claims contradicted by data + high paperwork risks + self-contradictions + unusually cheap/expensive for the area + highly hyped wording. A count of signs from the text and measurements — not a valuation, not a legal finding about the seller.")}</p>
          </>
        )}
      </main>
    </AppShell>
  );
}
