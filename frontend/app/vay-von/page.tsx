"use client";

/**
 * HỒ SƠ VAY VỐN THẾ CHẤP ĐẤT (24/12/2026, NGUOI_DUNG_MUON_GI.md — nông hộ: "Vay vốn ngân hàng cần giấy tờ gì?").
 *
 * Hai phần tách bạch, KHÔNG trộn:
 *   1. Giấy tờ PHÁP LÝ ngân hàng thường hỏi — căn cứ luật ghi kèm, người dùng tự đánh dấu đã chuẩn bị (lưu trên máy).
 *   2. Bằng chứng BỔ SUNG TerraTwin đưa được (báo cáo thẩm định in PDF, hồ sơ đất số ký số, giá rao khu vực) — KHÔNG thay sổ
 *      đỏ, không thay thẩm định giá của ngân hàng; nói thẳng như vậy trên trang.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { FileCheck2, Landmark, MapPinned } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { getToken, listPlots, type ServerPlot } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const STORE = "tt-vay-von-done";

const DOCS: { id: string; vi: string; en: string; why: [string, string] }[] = [
  { id: "gcn", vi: "Giấy chứng nhận quyền sử dụng đất (sổ đỏ / sổ hồng) — bản gốc", en: "Land-use right certificate (red/pink book) — original",
    why: ["Điều kiện thế chấp: có giấy chứng nhận, đất không tranh chấp, không bị kê biên, còn thời hạn sử dụng (Luật Đất đai 2024, điều kiện thực hiện quyền thế chấp).",
          "Conditions to mortgage: a certificate, no dispute, not seized, within the land-use term (Land Law 2024, conditions for mortgage rights)."] },
  { id: "cccd", vi: "Căn cước công dân của chủ đất (và vợ / chồng nếu là tài sản chung)", en: "ID card of the owner (and spouse if jointly owned)",
    why: ["Tài sản chung của vợ chồng thì cả hai cùng ký hợp đồng thế chấp.", "Jointly owned property needs both spouses to sign the mortgage."] },
  { id: "phuong-an", vi: "Phương án dùng vốn và nguồn trả nợ (thu nhập, sản lượng vụ mùa)", en: "Loan purpose and repayment source (income, harvest)",
    why: ["Ngân hàng xét khả năng trả nợ, không chỉ giá trị đất.", "The bank assesses ability to repay, not only the land value."] },
  { id: "hop-dong", vi: "Hợp đồng thế chấp có công chứng / chứng thực", en: "Notarised / certified mortgage contract",
    why: ["Hợp đồng thế chấp quyền sử dụng đất phải công chứng hoặc chứng thực (Luật Đất đai 2024).", "A land-use-right mortgage contract must be notarised or certified (Land Law 2024)."] },
  { id: "dang-ky", vi: "Đăng ký thế chấp tại Văn phòng đăng ký đất đai", en: "Register the mortgage at the land registration office",
    why: ["Thủ tục đăng ký biện pháp bảo đảm theo Nghị định 99/2022/NĐ-CP — thường ngân hàng làm cùng bạn.",
          "Security-interest registration under Decree 99/2022/ND-CP — usually done together with the bank."] },
];

export default function LoanPage() {
  const { t } = useLang();
  const [done, setDone] = useState<Set<string>>(() => new Set());
  const [plots, setPlots] = useState<ServerPlot[] | null>(null);
  const [plotsErr, setPlotsErr] = useState<string | null>(null);
  const [authed, setAuthed] = useState<boolean | null>(null);
  useEffect(() => {
    try { setDone(new Set(JSON.parse(localStorage.getItem(STORE) || "[]") as string[])); } catch { /* chế độ riêng tư */ }
    // Đăng nhập / đăng xuất / đổi tài khoản ngay trong trang (setToken phát "tt-auth") → bỏ thửa của phiên cũ, nạp theo phiên mới
    // (rà mã PR #124 — cùng cách /danh-muc). Lỗi tải KHÔNG hiện thành "chưa lưu thửa nào".
    let run = 0;
    const sync = () => {
      const me = ++run;
      const ok = !!getToken();
      setAuthed(ok); setPlots(null); setPlotsErr(null);
      if (ok) listPlots().then((x) => { if (me === run) setPlots(x); }).catch((e) => { if (me === run) setPlotsErr((e as Error).message); });
    };
    sync();
    window.addEventListener("tt-auth", sync);
    window.addEventListener("storage", sync);
    return () => { window.removeEventListener("tt-auth", sync); window.removeEventListener("storage", sync); };
  }, []);
  function flip(id: string) {
    setDone((cur) => {
      const n = new Set(cur);
      if (n.has(id)) n.delete(id); else n.add(id);
      try { localStorage.setItem(STORE, JSON.stringify([...n])); } catch { /* chế độ riêng tư */ }
      return n;
    });
  }
  const nDone = DOCS.filter((d) => done.has(d.id)).length;
  const coord = (p: ServerPlot) => `${p.lat.toFixed(5)},${p.lon.toFixed(5)}`;
  return (
    <AppShell>
      <main className="bat-wrap eu-wrap">
        <div>
          <p className="eu-eyebrow">{t("Nông hộ · vay vốn thế chấp đất", "Farmers · land-secured loans")}</p>
          <h1><Landmark size={24} aria-hidden="true" className="ui-ic" /> {t("Hồ sơ vay vốn thế chấp đất", "Loan file for a land mortgage")}</h1>
          <p className="doc-lede">{t(
            "Ngân hàng cần giấy tờ pháp lý của mảnh đất và cần tin rằng đất đó an toàn. Phần 1 là giấy tờ bạn phải tự chuẩn bị; phần 2 là bằng chứng TerraTwin đo được cho đúng thửa của bạn để kèm theo.",
            "The bank needs the land's legal papers and confidence that the land is safe. Part 1 is paperwork you prepare; part 2 is evidence TerraTwin measured for your exact plot to attach.")}</p>
        </div>
        <PageImage name="vay-von-thuan-an" />

        <section className="bat-card">
          <h2><FileCheck2 size={18} aria-hidden="true" className="ui-ic" /> {t("1 · Giấy tờ ngân hàng thường hỏi", "1 · Papers banks usually ask for")}</h2>
          <p className="bs-progress" aria-live="polite">
            <span className="bs-bar" aria-hidden="true"><span style={{ width: `${(100 * nDone) / DOCS.length}%` }} /></span>
            {t(`Đã chuẩn bị ${nDone}/${DOCS.length}`, `${nDone}/${DOCS.length} ready`)}
          </p>
          <ol className="bs-list">
            {DOCS.map((d) => (
              <li key={d.id} className={done.has(d.id) ? "bs-done" : undefined}>
                <label className="bs-check"><input type="checkbox" checked={done.has(d.id)} onChange={() => flip(d.id)} /><b>{t(d.vi, d.en)}</b></label>
                <p>{t(d.why[0], d.why[1])}</p>
              </li>
            ))}
          </ol>
          <p className="eu-src">{t("Danh sách chung để chuẩn bị — mỗi ngân hàng có thể hỏi thêm. Căn cứ: Luật Đất đai 2024, Nghị định 99/2022/NĐ-CP; đối chiếu văn bản gốc và hỏi ngân hàng của bạn. Dấu đã chuẩn bị chỉ lưu trên máy này.",
                                   "A general checklist — each bank may ask for more. Basis: Land Law 2024, Decree 99/2022/ND-CP; check the original texts and ask your bank. Ticks are saved on this device only.")}</p>
        </section>

        <section className="bat-card">
          <h2><MapPinned size={18} aria-hidden="true" className="ui-ic" /> {t("2 · Bằng chứng TerraTwin đo cho thửa của bạn", "2 · Evidence TerraTwin measures for your plot")}</h2>
          <ul className="eu-reasons">
            <li>{t("Báo cáo thẩm định in A4 / PDF: lịch sử nước radar từ 2017, độ cao, loại đất, mười năm hiểm hoạ — mỗi số ghi nguồn, có mã QR để ngân hàng mở bản trên web.",
                   "A4 / PDF appraisal report: radar water history since 2017, elevation, land cover, ten years of hazards — every figure sourced, with a QR code to the web version.")}</li>
            <li>{t("Hồ sơ đất số ký số: ngân hàng tự kiểm ở trang Kiểm, không cần tin TerraTwin — sửa một chữ là lộ.",
                   "A signed land dossier: the bank verifies it on the Verify page without trusting TerraTwin — any edit shows.")}</li>
            <li>{t("Giá rao đất cùng cỡ trong huyện — để tham khảo, KHÔNG phải định giá.", "Asking prices for same-size land in the district — for reference, NOT a valuation.")}</li>
          </ul>
          {authed === false && (
            <p className="doc-note">{t("Đăng nhập để chọn thửa đã lưu — hoặc ", "Sign in to pick a saved plot — or ")}<Link href="/">{t("chọn thửa trên bản đồ", "pick a plot on the map")}</Link>.</p>
          )}
          {plotsErr && <p className="bat-err">{plotsErr}</p>}
          {authed && plots === null && !plotsErr && <p className="doc-note">{t("Đang tải thửa đã lưu…", "Loading saved plots…")}</p>}
          {plots && plots.length === 0 && <p className="doc-note">{t("Chưa lưu thửa nào — ", "No saved plot yet — ")}<Link href="/">{t("mở thửa trên bản đồ rồi bấm Lưu", "open a plot on the map and press Save")}</Link>.</p>}
          {plots && plots.length > 0 && (
            <ul className="vv-plots">
              {plots.map((p) => (
                <li key={p.id}>
                  <b>{p.name}</b>
                  <span className="vv-acts">
                    <Link className="bat-btn" href={`/bao-cao?lat=${p.lat}&lon=${p.lon}`}
                          aria-label={t(`Báo cáo thẩm định (PDF) — ${p.name}`, `Appraisal report (PDF) — ${p.name}`)}>{t("Báo cáo thẩm định (PDF)", "Appraisal report (PDF)")}</Link>
                    <Link className="bat-btn ghost" href={`/plot/${coord(p)}`}
                          aria-label={t(`Mở thửa ${p.name} — phát hành hồ sơ ký số`, `Open plot ${p.name} — issue a signed dossier`)}>{t("Mở thửa — phát hành hồ sơ ký số", "Open plot — issue a signed dossier")}</Link>
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p className="eu-src">{t("Báo cáo và hồ sơ của TerraTwin là bằng chứng BỔ SUNG về rủi ro tự nhiên của thửa — không thay giấy chứng nhận quyền sử dụng đất, không thay thẩm định giá của ngân hàng.",
                                   "TerraTwin's report and dossier are SUPPLEMENTARY evidence about the plot's natural risks — they don't replace the land certificate or the bank's own valuation.")}</p>
        </section>
      </main>
    </AppShell>
  );
}
