"use client";
/**
 * v1.57.0 — /dat-coc: PHỤ LỤC ĐIỀU KIỆN ĐẶT CỌC. Nhận các điểm vênh từ /so-do và phiếu kiểm tin rao (sessionStorage, không gửi
 * máy chủ), soạn thành điều khoản hoàn cọc / phạt cọc trên một trang giấy A4 xem trực tiếp; bật/tắt từng điều, điền hai bên,
 * số tiền, ngày hẹn công chứng; in / lưu PDF, tải tệp Word, chép chữ. Toàn bộ chạy trên máy.
 */
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Check, Copy, FileDown, FileSignature, Printer, ScanText, ShieldCheck } from "lucide-react";
import AppShell from "@/components/AppShell";
import FeatureHero from "@/components/FeatureHero";
import { buildTerms, loadDeposit, plainText, type DepositInput, type Term } from "@/lib/depositTerms";
import { useLang } from "@/lib/i18n";

const SRC = { so: ["từ sổ đỏ", "from certificate"], tin: ["từ tin rao", "from listing"], chung: ["luôn nên có", "always"] } as const;
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export default function DatCocPage() {
  const { t, lang } = useLang();
  const en = lang === "en";
  const [inp, setInp] = useState<DepositInput | null>(null);
  const [off, setOff] = useState<Set<string>>(new Set());
  const [m, setM] = useState({ benA: "", benB: "", tien: "", han: "", noi: "" });
  const [copied, setCopied] = useState(false);
  const [other, setOther] = useState(false);
  useEffect(() => {
    // Mở từ trang thửa (?lat&lon): chỉ dùng điểm vênh đã lưu nếu ĐÚNG thửa đó — không lấy sổ / tin của thửa khác (rà mã PR #151)
    const q = new URLSearchParams(window.location.search);
    const la = parseFloat(q.get("lat") ?? ""), lo = parseFloat(q.get("lon") ?? "");
    const d = loadDeposit();
    if (Number.isFinite(la) && Number.isFinite(lo) && d.key !== `${la.toFixed(5)},${lo.toFixed(5)}` && (d.so || d.tin)) { setOther(true); setInp({}); }
    else setInp(d);
  }, []);

  const terms: Term[] = useMemo(() => (inp ? buildTerms(inp, m.han).map((x) => ({ ...x, on: !off.has(x.id) })) : []), [inp, m.han, off]);
  const on = terms.filter((x) => x.on);
  const fromData = terms.filter((x) => x.src !== "chung");
  const has = !!(inp?.so || inp?.tin);
  const toggle = (id: string) => setOff((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  async function copy() {
    try { await navigator.clipboard.writeText(plainText(terms, m)); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { /* bị chặn */ }
  }
  function word() {
    const body = plainText(terms, m).split("\n").map((l, i) => i === 0 ? `<h2 style="text-align:center">${esc(l)}</h2>`
      : /^Điều \d+\./.test(l) ? `<p><b>${esc(l)}</b></p>` : `<p>${esc(l) || "&nbsp;"}</p>`).join("");
    const html = `<html><head><meta charset="utf-8"><title>Phu luc dat coc</title></head><body style="font-family:'Times New Roman';font-size:13pt;line-height:1.5">${body}</body></html>`;
    const u = URL.createObjectURL(new Blob(["﻿", html], { type: "application/msword" }));
    const a = document.createElement("a"); a.href = u; a.download = "phu-luc-dat-coc.doc"; a.click();
    setTimeout(() => URL.revokeObjectURL(u), 1000);
  }
  const set = (k: keyof typeof m) => (e: React.ChangeEvent<HTMLInputElement>) => setM((v) => ({ ...v, [k]: e.target.value }));

  return (
    <AppShell>
      <main className="pd-page dc-page">
        <FeatureHero tone="gold" icon={<FileSignature />} eyebrow={t("Mua đất · trước khi đặt cọc", "Buying land · before the deposit")}
          title={t("Biến điểm vênh thành điều khoản hoàn cọc", "Turn red flags into refund clauses")}
          lede={t("Mỗi điểm TerraTwin tìm thấy trên sổ đỏ và tin rao thành một điều kiện: không đạt thì lấy lại tiền cọc. Kèm vào giấy đặt cọc, nhờ công chứng viên xem lại.",
                  "Every issue TerraTwin found on the certificate and the listing becomes a condition: if it fails, the deposit comes back. Attach it to the deposit agreement, have a notary review it.")}
          steps={[
            { title: t("Kiểm sổ & tin", "Check paper & ad"), text: t("Từ /so-do và phiếu kiểm", "From /so-do and the check card") },
            { title: t("Chọn điều khoản", "Pick clauses"), text: t("Bật / tắt, điền hai bên", "Toggle, fill in the parties") },
            { title: t("In / tải Word", "Print / Word"), text: t("Kèm giấy đặt cọc", "Attach to the deposit") },
          ]} />

        {inp && !has && (
          <section className="dx-card dc-empty">
            <ShieldCheck size={34} aria-hidden="true" />
            <h2 className="dc-empty-h">{t("Chưa có điểm vênh nào để soạn", "No findings to draft from yet")}</h2>
            <p>{other ? t("Điểm vênh đang lưu là của một thửa KHÁC — không dùng cho thửa này. Chụp sổ đỏ / kiểm tin rao của thửa này trước.",
                          "The saved findings belong to ANOTHER plot — not used here. Scan this plot's certificate / check its listing first.")
                      : t("Chụp sổ đỏ hoặc kiểm tin rao trước — mỗi điểm vênh sẽ thành một điều khoản. Vẫn soạn được hai điều khoản nên luôn có ở dưới.",
                          "Scan the certificate or check the listing first — each finding becomes a clause. The two always-recommended clauses are below.")}</p>
            <div className="dc-empty-go">
              <Link className="bat-btn" href="/so-do"><ScanText size={16} aria-hidden="true" /> {t("Chụp sổ đỏ", "Scan certificate")}</Link>
              <Link className="bat-btn ghost" href="/so-do?mau=1&dt=250&tc=1">{t("Thử với sổ mẫu", "Try the sample")}</Link>
            </div>
          </section>
        )}

        {inp && (
          <div className="dc-studio">
            <aside className="dc-ctl">
              <div className="dc-stats">
                <span><b>{on.length}</b><small>{t("điều khoản", "clauses")}</small></span>
                <span className="hot"><b>{fromData.filter((x) => x.on).length}</b><small>{t("từ điểm vênh", "from findings")}</small></span>
                <span className="bad"><b>{on.filter((x) => x.level === "bad").length}</b><small>{t("điểm nặng", "serious")}</small></span>
              </div>
              <div className="dc-form">
                <label>{t("Bên đặt cọc (bạn)", "Depositor (you)")}<input className="bat-input" value={m.benA} onChange={set("benA")} /></label>
                <label>{t("Bên nhận cọc", "Recipient")}<input className="bat-input" value={m.benB} onChange={set("benB")} /></label>
                <label>{t("Tiền cọc (đồng)", "Deposit (VND)")}<input className="bat-input" inputMode="numeric" value={m.tien} onChange={set("tien")} placeholder="100.000.000" /></label>
                <label>{t("Ngày hẹn công chứng", "Notarisation date")}<input className="bat-input" type="date" value={m.han} onChange={set("han")} /></label>
                <label className="w">{t("Nơi ký", "Place")}<input className="bat-input" value={m.noi} onChange={set("noi")} /></label>
              </div>
              <ul className="dc-terms">
                {terms.map((x) => (
                  <li key={x.id} className={`dc-term lv-${x.level}${x.on ? " on" : ""}`}>
                    <button type="button" role="switch" aria-checked={x.on} onClick={() => toggle(x.id)}>
                      <span className="dc-sw" aria-hidden="true"><i /></span>
                      <span className="dc-tt"><b>{x.title}</b><small>{t(SRC[x.src][0], SRC[x.src][1])}</small></span>
                    </button>
                  </li>
                ))}
              </ul>
              <div className="dc-acts">
                <button type="button" className="bat-btn" onClick={() => window.print()}><Printer size={16} aria-hidden="true" /> {t("In / lưu PDF", "Print / PDF")}</button>
                <button type="button" className="bat-btn ghost" onClick={word}><FileDown size={16} aria-hidden="true" /> Word</button>
                <button type="button" className="bat-btn ghost" onClick={copy}>{copied ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />} {copied ? t("Đã chép", "Copied") : t("Chép", "Copy")}</button>
              </div>
            </aside>

            <article className="dc-paper" aria-label={t("Bản xem trước phụ lục", "Appendix preview")} lang="vi">
              <p className="dc-draft">{t("BẢN THAM KHẢO — nhờ công chứng viên / luật sư xem lại trước khi ký", "REFERENCE DRAFT — have a notary / lawyer review before signing")}</p>
              <h2>PHỤ LỤC ĐIỀU KIỆN KÈM HỢP ĐỒNG ĐẶT CỌC</h2>
              <dl className="dc-parties">
                <div><dt>Bên đặt cọc (Bên A):</dt><dd>{m.benA || "……………………………………"}</dd></div>
                <div><dt>Bên nhận đặt cọc (Bên B):</dt><dd>{m.benB || "……………………………………"}</dd></div>
                <div><dt>Số tiền đặt cọc:</dt><dd>{m.tien ? `${m.tien} đồng` : "……………… đồng"}</dd></div>
              </dl>
              <ol className="dc-arts">
                {on.map((x, i) => (
                  <li key={x.id} className={`lv-${x.level}`}>
                    <h3>Điều {i + 1}. {x.title}</h3>
                    <p>{x.text}</p>
                  </li>
                ))}
                <li><h3>Điều {on.length + 1}. Hiệu lực</h3>
                  <p>Phụ lục này là bộ phận không tách rời của hợp đồng đặt cọc; nội dung nào khác với hợp đồng đặt cọc thì áp dụng phụ lục này.</p></li>
              </ol>
              <p className="dc-date">{m.noi || "……………"}, ngày …… tháng …… năm ……</p>
              <div className="dc-sign"><div><b>BÊN A</b><small>(Ký, ghi rõ họ tên)</small></div><div><b>BÊN B</b><small>(Ký, ghi rõ họ tên)</small></div></div>
            </article>
          </div>
        )}
        <p className="dc-legal">{en ? "TerraTwin drafts from measurements and the photo you scanned; it is not legal advice and does not verify the cadastre."
          : "TerraTwin soạn từ số đo và ảnh sổ bạn chụp; không phải tư vấn pháp lý, không tra được sổ địa chính. Căn cứ phạt cọc: Điều 328 Bộ luật Dân sự 2015."}</p>
      </main>
    </AppShell>
  );
}
