"use client";

/**
 * KIỂM CHỨNG TIN ĐĂNG (GĐ3 kế hoạch tổng) — dán nội dung tin đăng bán đất, từng câu khẳng định được đặt cạnh
 * số đo của thửa: Khớp / Mâu thuẫn / Không đủ dữ liệu. Chỉ nhận chữ người dùng tự dán; không lưu nội dung.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { clearListingDraft, takeListingDraft } from "@/lib/listingDraft";
import { DEMO_PLOT, isDemoListing } from "@/lib/demo";
import { FileDown, FileSearch, FileSignature, ListOrdered, ScanText, ShieldAlert } from "lucide-react";
import { saveDeposit } from "@/lib/depositTerms";
import { claimsThoCu } from "@/lib/soDo";
import { saveBuyReport } from "@/lib/buyReport";
import LandCard from "@/components/LandCard";
import { issueDossier, listingCheck, waterPoll, waterStart, type BuySteps, type ListingCheckResult, type PaperRisks, type ZoningPortal } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { PriceBlock } from "@/components/PriceCheck";
import { SellerQuestionsBlock, ShareResult } from "@/components/SellerQuestions";
import { AlternativesBlock, FieldsBlock, HypeBlock } from "@/components/ListingExtras";

// Đổi tab trong thẻ thửa (Kiểm chứng → Hồ sơ → Kiểm chứng) dựng lại thẻ này từ đầu: chữ đã dán và kết quả mất trắng —
// đúng lúc kịch bản demo quay lại tab Kiểm chứng. Giữ theo thửa trong BỘ NHỚ TRANG (tải lại trang là hết; không lưu đâu cả).
const memo = new Map<string, { text: string; r: ListingCheckResult | null; checked?: string }>();

const V: Record<string, { cls: string; vi: string; en: string }> = {
  consistent: { cls: "lc-ok", vi: "Khớp", en: "Consistent" },
  contradicted: { cls: "lc-bad", vi: "Mâu thuẫn", en: "Contradicted" },
  insufficient: { cls: "lc-na", vi: "Không đủ dữ liệu", en: "Not enough data" },
};

export default function ListingCheck({ lat, lon, areaPick = false, areaHa }: { lat: number; lon: number; areaPick?: boolean; areaHa?: number }) {
  const { t, lang } = useLang();
  const key = `${lat.toFixed(5)},${lon.toFixed(5)}`;
  const [text, setText] = useState(() => memo.get(key)?.text ?? "");
  const [r, setR] = useState<ListingCheckResult | null>(() => memo.get(key)?.r ?? null);
  // Chữ tin ĐÃ KIỂM (rà mã PR #119): báo cáo mua đất in chữ này cạnh kết luận — sửa ô sau khi kiểm thì phải kiểm lại mới in.
  const [checked, setChecked] = useState<string>(() => memo.get(key)?.checked ?? "");
  // Chọn thửa KHÁC khi đang ở tab này: giữ chữ tin (vẫn là tin đó), bỏ kết quả (nó đo cho thửa cũ).
  const [shownKey, setShownKey] = useState(key);
  if (shownKey !== key) { setShownKey(key); setR(null); }
  useEffect(() => { memo.set(key, { text, r, checked }); }, [key, text, r, checked]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [issuing, setIssuing] = useState(false);
  const [water, setWater] = useState<string | null>(null);   // tiến độ đọc lịch sử nước radar
  const [fromStart, setFromStart] = useState(false);
  // 5/12/2026: tin mẫu trên thửa mẫu → hiện ngay kết quả LƯU SẴN (app/c/tin-mau/route.ts) kèm giờ tính trong lúc máy chủ
  // thức (~34 giây lúc ngủ), rồi thay bằng kết quả của máy chủ. cachedAt ≠ null nghĩa là đang hiện bản lưu sẵn.
  const [cachedAt, setCachedAt] = useState<string | null>(null);
  useEffect(() => {                                // tin đã dán ở trang đầu → điền sẵn (chỉ khi ô còn trống)
    const d = takeListingDraft();
    if (d) { setText((cur) => cur || d); setFromStart(true); }
  }, []);

  async function readWaterThenRecheck() {
    // "Không ngập"/"cao ráo" cần lịch sử nước radar của thửa. Đọc (~1 phút lần đầu, chạy nền) rồi tự đối chiếu lại.
    setErr(null); setWater(t("Đang bắt đầu đọc ảnh radar…", "Starting the radar read…"));
    try {
      const j = await waterStart(lat, lon);
      let id = j.state === "done" ? null : j.job_id!;
      while (id) {
        await new Promise((r) => setTimeout(r, 3000));
        const s = await waterPoll(id);
        if (s.progress) setWater(t(`Đang đọc ${s.progress.done}/${s.progress.total} cảnh radar…`, `Reading ${s.progress.done}/${s.progress.total} radar scenes…`));
        if (s.state === "done") id = null;
        if (s.state === "error") throw new Error(s.message || t("Đọc radar lỗi.", "Radar read failed."));
      }
      setWater(null);
      const sent = text;
      setR(await listingCheck(sent, lat, lon)); setChecked(sent);
    } catch (e) { setWater(null); setErr((e as Error).message); }
  }

  async function toDossier() {
    // GĐ3 — phát hành Hồ sơ đất số kèm kết quả đối chiếu (máy chủ chạy lại; nguyên văn tin không được lưu).
    setIssuing(true); setErr(null);
    try {
      const d = await issueDossier(lat, lon, null, [], text);
      window.location.href = `/h/${d.id}?moi=1`;
    } catch (e) { setErr((e as Error).message); setIssuing(false); }
  }

  async function run() {
    setBusy(true); setErr(null); setCachedAt(null);
    let live = false;
    const sent = text;
    if (isDemoListing(text) && key === `${DEMO_PLOT.lat.toFixed(5)},${DEMO_PLOT.lon.toFixed(5)}`) {
      fetch(`/c/tin-mau?lang=${lang}`).then((x) => (x.ok ? x.json() : null))
        .then((c: (ListingCheckResult & { cached_at: string }) | null) => { if (c && !live && c.card !== undefined) { setR(c); setChecked(sent); setCachedAt(c.cached_at); } })
        .catch(() => { /* không có bản lưu sẵn: chờ máy chủ như thường */ });
    }
    try { const x = await listingCheck(sent, lat, lon); live = true; setR(x); setChecked(sent); setCachedAt(null); clearListingDraft(); setFromStart(false); }
    catch (e) { live = true; setErr((e as Error).message); } finally { setBusy(false); }
  }
  const cachedLabel = (() => {
    if (!cachedAt) return "";
    const d = new Date(cachedAt), p = (n: number) => String(n).padStart(2, "0");
    return t(`${p(d.getHours())}:${p(d.getMinutes())} ngày ${p(d.getDate())}/${p(d.getMonth() + 1)}`,
             `${p(d.getHours())}:${p(d.getMinutes())} on ${p(d.getDate())}/${p(d.getMonth() + 1)}`);
  })();

  return (
    <section className="lc">
      <div className="wh-head">
        <FileSearch size={18} aria-hidden="true" />
        <h3>{t("Kiểm chứng tin đăng bán đất", "Check a land listing")}</h3>
      </div>
      <label className="pk-field">{t("Dán nội dung tin đăng (vd \"đất cao ráo, không bao giờ ngập, gần sông\")",
                                     "Paste the listing text (e.g. \"high ground, never floods, near the river\")")}
        <textarea rows={4} maxLength={5000} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      {/* Tin mẫu của trang đầu: ghi rõ là tin SOẠN để minh hoạ — cả trước lẫn sau khi có kết quả, để ảnh chụp màn hình
          không bị hiểu là một tin rao thật bị bắt lỗi. */}
      {isDemoListing(text) ? (
        <p className="doc-note lc-sample">{t("TIN MẪU do TerraTwin soạn để minh hoạ — không phải tin rao thật. Bấm đối chiếu để xem từng câu được kiểm thế nào, hoặc xoá đi và dán tin bạn định mua.",
                                             "A SAMPLE listing written by TerraTwin for illustration — not a real ad. Run the check to see how each claim is tested, or replace it with the listing you are considering.")}</p>
      ) : fromStart && <p className="doc-note">{t("Đã điền sẵn nội dung tin bạn dán ở trang đầu — kiểm lại rồi bấm đối chiếu.",
                                               "Pre-filled with the listing text you pasted on the start page — review it, then run the check.")}</p>}
      <div className="gn-actions">
        <button className="bat-btn" onClick={run} disabled={busy || text.trim().length < 3}>
          {busy ? t("Đang đối chiếu…", "Checking…") : t("Đối chiếu với số đo", "Compare with measurements")}</button>
      </div>
      {err && <p className="bat-err">{err}</p>}
      {r?.card && <LandCard c={r.card} />}
      {r && text.trim() === checked.trim() && (
        // v1.54.0 — bước tiếp theo của người mua: chụp sổ đỏ, đối chiếu với CHÍNH tin này (diện tích tin, có nói thổ cư không,
        // diện tích ranh vẽ nếu có). Sửa chữ tin sau khi kiểm thì ẩn — không mang số của tin cũ sang (rà mã PR #149).
        <Link className="sd-cta" href={`/so-do?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}${r.price?.read.area_m2 ? `&dt=${r.price.read.area_m2}` : ""}${claimsThoCu(checked) ? "&tc=1" : ""}${areaHa ? `&ha=${areaHa}` : ""}`}>
          <ScanText size={22} aria-hidden="true" />
          <span><b>{t("Có ảnh sổ đỏ? Chụp sổ — đối chiếu với tin này", "Have the certificate? Photograph it — compare with this listing")}</b>
            <small>{t("Bao nhiêu m² là đất ở thật, còn hạn, thế chấp, người bán có phải người đứng tên. Đọc ngay trên máy, ảnh không tải lên.",
                      "How much is really residential, term, mortgage, whether the seller is the holder. Read on your device, nothing uploaded.")}</small></span>
        </Link>
      )}
      {r && text.trim() === checked.trim() && (
        // v1.57.0 — điểm vênh của TIN (quy hoạch, lời rao về giấy tờ) → điều khoản hoàn cọc; /so-do thêm điều khoản từ sổ
        <Link className="sd-cta" href="/dat-coc" onClick={() => {
          const z = r.card?.flags.find((f) => f.area === "zoning" && f.level !== "green");
          saveDeposit({ tin: { zoning: z ? (z.level as "red" | "amber") : null, lat, lon,
            paper: [...new Set((r.paper?.items ?? []).filter((x) => x.severity !== "low").flatMap((x) => x.phrases))].slice(0, 4) } }, key);
        }}>
          <FileSignature size={22} aria-hidden="true" />
          <span><b>{t("Soạn phụ lục đặt cọc từ phiếu này", "Draft deposit clauses from this card")}</b>
            <small>{t("Mỗi điểm vênh thành một điều kiện hoàn cọc — in hoặc tải Word, kèm giấy đặt cọc.", "Each finding becomes a refund condition — print or download Word, attach to the deposit.")}</small></span>
        </Link>
      )}
      {r && (r.claims.length === 0 ? (
        <p className="doc-note">{t("Không thấy câu khẳng định nào kiểm được (ngập, cao ráo, gần sông/biển, bằng phẳng, sạt lở, thổ cư, nước ngọt, vị trí huyện/tỉnh).",
                                   "No checkable claims found (flooding, high ground, near river/sea, flat, landslides, residential, fresh water, district/province).")}</p>
      ) : (
        <>
          {cachedAt && (
            <p className="doc-note lc-cached" role="status">{busy
              ? t(`Kết quả lưu sẵn, tính lúc ${cachedLabel} — máy chủ đang khởi động, đang đối chiếu lại với số đo mới nhất…`,
                  `Cached result computed at ${cachedLabel} — the server is starting; re-checking against the latest measurements…`)
              : t(`Kết quả lưu sẵn, tính lúc ${cachedLabel} — máy chủ chưa trả lời nên lần này chưa đối chiếu lại được.`,
                  `Cached result computed at ${cachedLabel} — the server did not answer, so it was not re-checked this time.`)}</p>
          )}
          {r.headline && <p className={`lc-head lc-head-${r.headline.level}`} role="status">{r.headline.text}</p>}
          {/* Dấu vân tay tin rao (25/11/2026): cùng bài đã được kiểm ở NƠI KHÁC → dấu hiệu tin chép / đăng cho nhiều thửa. */}
          {(r.fingerprint?.reuse?.length ?? 0) > 0 && (
            <p className="lc-head lc-head-bad" role="alert">
              {t(`Tin này giống ${Math.round(100 * r.fingerprint!.reuse[0].similarity)}% một tin đã được kiểm cho thửa ở ${r.fingerprint!.reuse[0].province || "nơi khác"} (cách ~${r.fingerprint!.reuse[0].km} km, ngày ${r.fingerprint!.reuse[0].date.split("-").reverse().join("/")}) — dấu hiệu cùng một bài rao được dán cho nhiều mảnh đất. Hỏi người bán đúng thửa nào, xem sổ đỏ tận nơi.`,
                 `This listing is ${Math.round(100 * r.fingerprint!.reuse[0].similarity)}% similar to one already checked for a plot in ${r.fingerprint!.reuse[0].province || "another place"} (~${r.fingerprint!.reuse[0].km} km away, ${r.fingerprint!.reuse[0].date}) — a sign the same ad text is pasted for several plots. Ask the seller which plot exactly and see the title deed on site.`)}
            </p>
          )}
          {r.fingerprint?.anomaly?.unusual && (
            <p className="doc-note">{t(`Tin này KHÁC THƯỜNG so với ${r.fingerprint.anomaly.n} tin đã kiểm (nhiều lời cam kết tuyệt đối / từ hối thúc / mâu thuẫn với số đo) — không có nghĩa là lừa đảo, nhưng nên kiểm kỹ hơn.`,
                                         `This listing is UNUSUAL compared with ${r.fingerprint.anomaly.n} checked listings (many absolute promises / urgency words / contradictions) — not proof of fraud, but check more carefully.`)}</p>
          )}
          <p className="wh-sum">{t(`${r.counts.contradicted || 0} mâu thuẫn · ${r.counts.consistent || 0} khớp · ${r.counts.insufficient || 0} không đủ dữ liệu`,
                                   `${r.counts.contradicted || 0} contradicted · ${r.counts.consistent || 0} consistent · ${r.counts.insufficient || 0} not enough data`)}</p>
          {/* P2-1 (kiểm A–Z 21/11/2026): lời thường trước — nên làm gì tiếp với từng nhóm câu; chi tiết số đo ở danh sách dưới. */}
          {(() => {
            const nhom = (v: string) => r.claims.filter((c) => c.verdict === v).map((c) => c.label);
            const bad = nhom("contradicted"), na = nhom("insufficient"), ok = nhom("consistent");
            return (
              <ul className="wh-points lc-points">
                {bad.length > 0 && <li>{t(`Hỏi lại người bán về: ${bad.join(", ")} — số đo nói khác lời rao.`,
                                          `Ask the seller again about: ${bad.join(", ")} — the measurements say otherwise.`)}</li>}
                {na.length > 0 && <li>{t(`Tự kiểm thêm: ${na.join(", ")} — vệ tinh không trả lời được, cần xem giấy tờ hoặc hỏi địa phương.`,
                                         `Check yourself: ${na.join(", ")} — satellites can't answer this; see the papers or ask locally.`)}</li>}
                {ok.length > 0 && <li>{t(`Khớp với số đo: ${ok.join(", ")}.`, `Consistent with measurements: ${ok.join(", ")}.`)}</li>}
              </ul>
            );
          })()}
          <ul className="lc-list">
            {r.claims.map((c, i) => (
              <li key={i} className={V[c.verdict].cls}>
                <div><span className="lc-tag">{t(V[c.verdict].vi, V[c.verdict].en)}</span><b>{c.label}</b> — <q>{c.sentence}</q></div>
                <p>{t("Dữ liệu ghi nhận", "The data shows")}: {c.evidence}{c.source ? ` (${c.source})` : ""}</p>
                {/* P2-2 — bước tiếp theo cho câu thổ cư/quy hoạch: CHỈ cổng cơ quan nhà nước đã kiểm (.gov.vn). */}
                {c.type === "residential" && c.verdict === "insufficient" && r.zoning && (
                  <p className="lc-next">
                    {r.zoning.portal ? (
                      <a className="bat-btn ghost" href={r.zoning.portal.url} target="_blank" rel="noopener noreferrer">
                        {t(`Tra quy hoạch ở cổng chính thức — ${r.zoning.portal.name}`, `Look up zoning on the official portal — ${r.zoning.portal.name}`)}</a>
                    ) : null}{" "}
                    <span className="doc-note">{r.zoning.note}</span>
                  </p>
                )}
              </li>
            ))}
          </ul>
          {r.needs_water && (
            <div className="lc-water">
              <p>{t("Câu về ngập / cao ráo cần lịch sử nước radar Sentinel-1 của thửa này — chưa đọc.", "Flood / high-ground claims need this plot's Sentinel-1 radar water history — not read yet.")}</p>
              <button className="bat-btn" onClick={readWaterThenRecheck} disabled={!!water}>
                {water ?? t("Đọc lịch sử nước radar (thường khoảng 2 phút) rồi đối chiếu lại", "Read the radar water history (usually about 2 min) and re-check")}</button>
            </div>
          )}
          <p className="eu-src">{r.note}</p>
          <div className="gn-actions">
            <button className="bat-btn ghost" onClick={toDossier} disabled={issuing || areaPick}
              title={areaPick ? t("Đang ở điểm giữa một địa danh, chưa phải thửa — bấm đúng thửa trên bản đồ để phát hành hồ sơ ký số.",
                                  "This is the centre of a named place, not a plot — tap the exact plot on the map to issue a signed dossier.") : undefined}>
              {issuing ? t("Đang phát hành…", "Issuing…") : t("Đưa kết quả vào Hồ sơ đất số ký số", "Add the result to a signed land dossier")}</button>
          </div>
        </>
      ))}
      {r?.fields && <FieldsBlock f={r.fields} />}
      {r?.price && <PriceBlock p={r.price} />}
      {r?.alternatives && <AlternativesBlock a={r.alternatives} />}
      {r?.hype && <HypeBlock h={r.hype} />}
      {r?.questions && <SellerQuestionsBlock s={r.questions} />}
      {r && (r.claims.length > 0 || r.price?.available) && <ShareResult r={r} lat={lat} lon={lon} demo={isDemoListing(text)} />}
      {r && checked && (r.claims.length > 0 || r.price?.available || (r.questions?.questions.length ?? 0) > 0
              || (r.buy_steps?.steps.length ?? 0) > 0 || (r.paper?.items.length ?? 0) > 0) && (
        // Báo cáo mua đất một chạm (23/12/2026): in kết quả này kèm báo cáo thẩm định thửa — cầm đi xem đất, hỏi người bán tại chỗ
        <p className="px-more">
          <button type="button" className="bat-btn" disabled={text.trim() !== checked.trim()} onClick={() => {
            if (saveBuyReport({ lat, lon, text: checked, r, at: new Date().toISOString(), areaPick: !!areaPick })) window.location.href = `/bao-cao?lat=${lat}&lon=${lon}&mua=1`;
          }}><FileDown size={15} aria-hidden="true" className="ui-ic" /> {t("In báo cáo mua đất (PDF) — kèm câu hỏi người bán", "Print a buyer's report (PDF) — with seller questions")}</button>
          {text.trim() !== checked.trim() && <small> {t("Bạn đã sửa chữ tin sau khi kiểm — bấm kiểm lại rồi mới in.", "You edited the listing after checking — check again before printing.")}</small>}
        </p>
      )}
      {r && <p className="px-more"><Link href="/so-sanh-tin">{t("Đang phân vân với tin khác? So sánh 2–3 tin cạnh nhau →", "Torn between listings? Compare 2–3 side by side →")}</Link></p>}
      {r?.paper && <PaperRiskBlock p={r.paper} zoning={r.zoning ?? null}
                                   zoningShown={!!r.zoning && r.claims.some((c) => c.type === "residential" && c.verdict === "insufficient")} />}
      {r?.buy_steps && <BuyStepsBlock s={r.buy_steps} store={`tt-buy-done:${key}`} />}
    </section>
  );
}

/** v1.25.0 (đợt G2): chữ tin rao tự nói ra rủi ro giấy tờ — vi bằng, giấy tay, sổ chung, chưa có sổ, góp vốn, lộ giới,
 *  thế chấp, giục cọc. Dò bằng Aho-Corasick ở máy chủ (services/listing_risk.py); câu phủ định / "sổ riêng" là lời cam kết. */
function PaperRiskBlock({ p, zoning, zoningShown }: { p: PaperRisks; zoning: ZoningPortal | null; zoningShown: boolean }) {
  const { t, lang } = useLang();
  const nf = (v: number, d = 1) => v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { maximumFractionDigits: d });
  const SEV = { high: t("Mức cao", "High"), medium: t("Cần hỏi rõ", "Ask about it"), low: t("Lưu ý", "Note") } as const;
  // cổng quy hoạch đã hiện dưới câu thổ cư "không đủ dữ liệu" thì không lặp lại (rà mã PR #104)
  const showZoning = !zoningShown && zoning && p.items.some((i) => i.id === "quy_hoach" || i.id === "nong_nghiep" || i.id === "gop_von");
  const high = p.items.filter((i) => i.severity === "high").length;
  return (
    <section className="pr" aria-labelledby="pr-h">
      <h3 id="pr-h"><ShieldAlert size={18} aria-hidden /> {t("Giấy tờ: chữ trong tin nói gì", "Paperwork: what the listing's words say")}</h3>
      {/* tóm tắt đọc ra cho trình đọc màn hình — kết quả chỉ có phần giấy tờ thì không có câu đầu nào khác báo (rà mã PR #104) */}
      <p className={p.items.length ? "pr-sum" : "sr-only"} role="status" aria-live="polite">{p.items.length
        ? t(`${p.items.length} nhóm dấu hiệu rủi ro giấy tờ${high ? `, ${high} nhóm mức cao` : ""}${p.clean_claims.length ? ` · ${p.clean_claims.length} lời cam kết cần tự kiểm` : ""}.`,
            `${p.items.length} paperwork risk group(s)${high ? `, ${high} high` : ""}${p.clean_claims.length ? ` · ${p.clean_claims.length} promise(s) to verify` : ""}.`)
        : t("Không thấy cụm từ rủi ro giấy tờ nào.", "No paperwork risk phrases found.")}</p>
      {p.items.length === 0 ? (
        <p className="doc-note">{t(`Không thấy cụm từ rủi ro giấy tờ nào trong ${p.n_patterns} cụm đã dò (vi bằng, giấy tay, sổ chung, chưa có sổ, góp vốn, lộ giới, thế chấp, giục cọc…). Không có nghĩa là giấy tờ sạch — vẫn phải xem sổ gốc.`,
                                   `No paperwork risk phrases among the ${p.n_patterns} searched (bailiff record, handwritten papers, shared certificate, no certificate, capital contribution, road reserve, mortgage, deposit pressure…). That does not mean the papers are clean — still see the original certificate.`)}</p>
      ) : (
        <ul className="pr-list">
          {p.items.map((i) => (
            <li key={i.id} className={`pr-item pr-${i.severity}`}>
              <div className="pr-top"><span className="pr-sev">{SEV[i.severity]}</span><b>{i.label}</b></div>
              {i.quotes.map((q, k) => <q key={k} className="pr-q">{q}</q>)}
              <p>{i.why}</p>
              <p className="pr-check"><b>{t("Tự kiểm: ", "Check: ")}</b>{i.check}</p>
              {i.prevalence_pct != null && p.corpus_n != null && (
                <small>{t(`Trong ${nf(p.corpus_n, 0)} tin rao đất công khai, ${nf(i.prevalence_pct, 2)}% có nhắc tới nhóm này.`,
                          `In ${nf(p.corpus_n, 0)} public land listings, ${nf(i.prevalence_pct, 2)}% mention this group.`)}</small>
              )}
            </li>
          ))}
        </ul>
      )}
      {(p.denied_clean?.length ?? 0) > 0 && (
        <div className="pr-item pr-medium">
          <div className="pr-top"><span className="pr-sev">{t("Cần hỏi rõ", "Ask about it")}</span><b>{t("Tin tự nói CHƯA có", "The listing itself says it does NOT have")}</b></div>
          <p>{p.denied_clean!.map((q, k) => <q key={k} className="pr-q">{q}</q>)}</p>
          <p className="pr-check"><b>{t("Tự kiểm: ", "Check: ")}</b>{t("hỏi vì sao chưa có, và chỉ đặt cọc khi điều kiện hoàn cọc ghi rõ việc này.", "ask why not, and only pay a deposit with refund conditions that cover it.")}</p>
        </div>
      )}
      {p.clean_claims.length > 0 && (
        <div className="pr-clean">
          <p><b>{t("Tin nói giấy tờ sạch — đó là lời cam kết, hãy tự kiểm:", "The listing says the papers are clean — that is a promise; check it yourself:")}</b></p>
          <p>{p.clean_claims.map((q, k) => <q key={k} className="pr-q">{q}</q>)}</p>
        </div>
      )}
      {showZoning && zoning && (
        <p className="lc-next">
          {zoning.portal ? (
            <a className="bat-btn ghost" href={zoning.portal.url} target="_blank" rel="noopener noreferrer">
              {t(`Tra quy hoạch ở cổng chính thức — ${zoning.portal.name}`, `Look up zoning on the official portal — ${zoning.portal.name}`)}</a>
          ) : null}
          <span className="doc-note">{zoning.note}</span>
        </p>
      )}
      <p className="eu-src">{p.note}{(p.n_learned ?? 0) > 0 && t(` Từ điển ${p.n_patterns} cụm, trong đó ${p.n_learned} cụm do máy gợi ý từ tin rao thật (vectơ từ PPMI + SVD) rồi duyệt tay.`,
                                                                  ` Dictionary of ${p.n_patterns} phrases, ${p.n_learned} of them suggested by a model trained on real listings (PPMI + SVD word vectors) and then reviewed by hand.`)}</p>
    </section>
  );
}

/** v1.27.0 (đợt G4): các bước mua đất an toàn — thứ tự là sắp xếp tô-pô (Kahn) ở máy chủ; bước gắn nhãn "thêm" sinh ra từ dấu hiệu
 *  của chính tin này (giải chấp, tách thửa, chờ có sổ, xem lại mùa lũ…). */
function BuyStepsBlock({ s, store }: { s: BuySteps; store: string }) {
  const { t } = useLang();
  // Đánh dấu bước đã làm (24/12/2026, KE_HOACH 2.2d) — nhớ trên máy này theo từng thửa (localStorage), không gửi đi đâu.
  const [done, setDone] = useState<Set<string>>(() => new Set());
  useEffect(() => {
    try { setDone(new Set(JSON.parse(localStorage.getItem(store) || "[]") as string[])); } catch { setDone(new Set()); }
  }, [store]);
  function flip(id: string) {
    setDone((cur) => {
      const n = new Set(cur);
      if (n.has(id)) n.delete(id); else n.add(id);
      try { localStorage.setItem(store, JSON.stringify([...n])); } catch { /* chế độ riêng tư */ }
      return n;
    });
  }
  const nDone = s.steps.filter((x) => done.has(x.id)).length;
  return (
    <section className="pr bs" aria-labelledby="bs-h">
      <h3 id="bs-h"><ListOrdered size={18} aria-hidden /> {t("Các bước mua an toàn — theo đúng thứ tự", "Safe buying steps — in order")}</h3>
      {s.added > 0 && <p className="pr-sum">{t(`${s.added} bước được thêm vì dấu hiệu trong tin này.`, `${s.added} step(s) added because of signs in this listing.`)}</p>}
      <p className="bs-progress" aria-live="polite">
        <span className="bs-bar" aria-hidden="true"><span style={{ width: `${(100 * nDone) / Math.max(1, s.steps.length)}%` }} /></span>
        {t(`Đã làm ${nDone}/${s.steps.length} bước`, `${nDone}/${s.steps.length} steps done`)}
      </p>
      <ol className="bs-list">
        {s.steps.map((x) => (
          <li key={x.id} className={`${x.added ? "bs-added" : ""}${done.has(x.id) ? " bs-done" : ""}`.trim() || undefined}>
            <label className="bs-check">
              <input type="checkbox" checked={done.has(x.id)} onChange={() => flip(x.id)} />
              <b>{x.text}</b>
            </label>
            {x.added && <span className="bs-tag">{t("thêm vì tin này", "added for this listing")}</span>}
            <p>{x.why}</p>
          </li>
        ))}
      </ol>
      <p className="eu-src">{t("Dấu đã làm chỉ lưu trên máy này.", "Ticks are saved on this device only.")}</p>
      <p className="eu-src">{s.note}</p>
    </section>
  );
}
