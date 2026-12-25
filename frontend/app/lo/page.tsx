"use client";

/**
 * LÔ HÀNG — doanh nghiệp ghép một lô xuất khẩu từ các đợt nhập của từng vườn (mã hồ sơ
 * vườn + số kg). TerraTwin kiểm từng vườn (chữ ký, mức sàng lọc, giám sát) và CÂN BẰNG
 * KHỐI LƯỢNG (kg ≤ diện tích × năng suất trần, cộng dồn mọi lô cùng vụ, kể cả của doanh
 * nghiệp khác) rồi phát hành CHỨNG THƯ LÔ HÀNG (gốc Merkle đã ký) + tờ khai DDS nháp.
 */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { BadgeCheck, Download, Package, Trash2 } from "lucide-react";
import GuestPreview, { AuthWait } from "@/components/GuestPreview";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import BizTabs from "@/components/BizTabs";
import {
  fetchMeRetry, getToken, lotCertify, lotCreate, lotDelete, lotDownload, lotFromSet, lotGet, lotUpdate, lotsList,
  type AuthUser, type Lot, type LotDelivery,
} from "@/lib/api";
import { useLang } from "@/lib/i18n";

const COMMODITIES: [string, string, string][] = [
  ["coffee", "Cà phê", "Coffee"], ["rubber", "Cao su", "Rubber"], ["cocoa", "Ca cao", "Cocoa"], ["wood", "Gỗ", "Wood"], ["other", "Khác", "Other"],
];

type Row = LotDelivery & { ref?: string; level?: string };

function parseRows(text: string): Row[] {
  return text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean).map((l) => {
    const [id, kg, date, ...ack] = l.split(/[,;\t]/).map((x) => x.trim());
    return { dossier_id: id, kg: Number((kg || "").replace(",", ".")), date: date || null, review_ack: ack.join(", ") || null };
  }).filter((r) => r.dossier_id && !/^ma|dossier/i.test(r.dossier_id));
}

export default function LotsPage() {
  const { t } = useLang();
  const [user, setUser] = useState<AuthUser | null>(null);
  // Chưa biết đã đăng nhập chưa → khung chờ, không vẽ phần mời khách rồi chớp sang.
  const [checking, setChecking] = useState(true);
  const [lots, setLots] = useState<Lot[]>([]);
  const [cur, setCur] = useState<Lot | null>(null);
  const [ref, setRef] = useState("");
  const [commodity, setCommodity] = useState("coffee");
  const [season, setSeason] = useState(() => { const y = new Date().getFullYear(); return `${y}/${String((y + 1) % 100).padStart(2, "0")}`; });
  const [operator, setOperator] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [paste, setPaste] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const refresh = useCallback(async () => { const r = await lotsList(); setLots(r.lots); }, []);

  useEffect(() => {
    if (!getToken()) { setChecking(false); return; }
    // fetchMeRetry: máy chủ đang thức dậy (hỏng một lần) không bị hiểu là "chưa đăng nhập"; 401 thật thì dừng ngay.
    fetchMeRetry().then((u) => { setUser(u); refresh().catch(() => {}); }).catch(() => setUser(null))
      .finally(() => setChecking(false));
    const setId = new URLSearchParams(window.location.search).get("set");
    if (setId) lotFromSet(setId).then((r) => {
      setRef(r.ref); setCommodity(r.commodity || "coffee"); setOperator(r.operator || "");
      setRows(r.rows.map((x) => ({ dossier_id: x.dossier_id, kg: 0, ref: x.ref, level: x.level })));
    }).catch((e) => setErr(e.message));
  }, [refresh]);

  function load(l: Lot) {
    setCur(l); setRef(l.ref); setCommodity(l.commodity); setSeason(l.season); setOperator(l.operator);
    setRows(l.deliveries.map((d) => ({ ...d, ref: l.checks.rows?.find((r) => r.dossier_id === d.dossier_id)?.ref })));
  }

  async function save() {
    setBusy(true); setErr(null);
    const body = { ref, commodity, season, operator, deliveries: rows.filter((r) => r.kg > 0).map(({ dossier_id, kg, date, review_ack }) => ({ dossier_id, kg, date: date || null, review_ack: review_ack || null })) };
    try {
      const l = cur ? await lotUpdate(cur.id, body) : await lotCreate(body);
      load(l); refresh().catch(() => {});
      if (l.errors?.length) setErr(l.errors.join(" · "));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  async function certify() {
    if (!cur) return;
    setBusy(true); setErr(null);
    try { const r = await lotCertify(cur.id); load(r.lot); refresh().catch(() => {}); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  const chk = cur?.checks;
  const byId = Object.fromEntries((chk?.rows ?? []).map((r) => [r.dossier_id, r]));
  const locked = cur?.state === "certified";

  return (
    <AppShell user={user} onAuth={setUser}>
      <BizTabs />
      <main className="bat-wrap eu-wrap tt-reveal">
        <div>
          <p className="eu-eyebrow">{t("Lô hàng · cân bằng khối lượng · chứng thư Merkle", "Lots · mass balance · Merkle certificate")}</p>
          <h1>{t("Ghép lô hàng từ các vườn đã có hồ sơ", "Build a lot from plots with dossiers")}</h1>
          <p className="doc-lede">{t(
            "Mỗi đợt nhập là một mã hồ sơ vườn và số kg. TerraTwin chặn vườn chưa đạt sàng lọc và vườn khai vượt năng suất trần (cộng dồn mọi lô cùng vụ, kể cả của doanh nghiệp khác — một vườn bán cho hai nơi vẫn chỉ có một sức sản xuất), rồi phát hành chứng thư lô hàng ký số và tờ khai DDS nháp.",
            "Each delivery is a plot dossier ID and a quantity in kg. TerraTwin blocks plots that didn't pass screening and plots declared above the yield cap (summed across every lot in the season, including other companies' — a plot sold twice still has one capacity), then issues a signed lot certificate and a draft DDS.")}</p>
        </div>
        <PageImage name="lo-buon-ma-thuot" />
        {checking ? <AuthWait /> : !user ? (
          <GuestPreview
            why={{ vi: "Cần tài khoản (miễn phí) vì danh sách nhà cung cấp là bí mật kinh doanh — chỉ bạn xem được.",
                   en: "An account (free) is needed because the supplier list is a trade secret — visible only to you." }}
            steps={[
              { vi: "Thêm từng đợt nhập: mã hồ sơ vườn (vườn đã được sàng lọc EUDR) và số kg.", en: "Add each delivery: the plot dossier ID (a plot already screened for EUDR) and the kg." },
              { vi: "TerraTwin chặn vườn chưa đạt sàng lọc và vườn khai vượt năng suất trần — cộng dồn mọi lô cùng vụ.",
                en: "TerraTwin blocks plots that failed screening and plots declared above the yield cap — summed across every lot in the season." },
              { vi: "Phát hành chứng thư lô hàng ký số + tờ khai DDS nháp; bên mua tự kiểm ở /kiem.",
                en: "Issue a signed lot certificate + a draft DDS; the buyer checks it themselves at /kiem." },
            ]}
            gets={[
              { vi: "Chứng thư Merkle cho từng lô — sửa một số kg là bị phát hiện", en: "A Merkle certificate per lot — changing one kg figure is detected" },
              { vi: "Tờ khai DDS nháp và GeoJSON đúng mẫu EU", en: "A draft DDS and EU-format GeoJSON" },
            ]}
            extra={<Link className="bat-btn ghost" href="/eudr">{t("Chưa có hồ sơ vườn? Làm ở Hồ sơ EUDR", "No plot dossier yet? Make one in EUDR dossier")}</Link>}
          />
        ) : null}
        {!checking && !user && <HowLotsWork />}
        {!user ? null : (
          <>
            <section className="bat-card">
              <div className="bat-row bat-between">
                <h2><Package size={18} aria-hidden="true" className="ui-ic" /> {cur ? t(`Lô ${cur.ref || cur.id}`, `Lot ${cur.ref || cur.id}`) : t("Lô hàng mới", "New lot")}
                  {locked && <span className="eu-badge eu-low"><BadgeCheck size={14} aria-hidden="true" /> {t("Đã có chứng thư", "Certified")}</span>}</h2>
                {cur && <button className="bat-btn ghost" onClick={() => { setCur(null); setRows([]); setRef(""); }}>{t("Lô mới", "New lot")}</button>}
              </div>
              <div className="eu-fields">
                <label>{t("Mã lô", "Lot ref")}<input className="bat-input" disabled={locked} value={ref} maxLength={80} onChange={(e) => setRef(e.target.value)} placeholder="EX-2026-001" /></label>
                <label>{t("Nông sản", "Commodity")}
                  <select className="bat-input" disabled={locked} value={commodity} onChange={(e) => setCommodity(e.target.value)}>
                    {COMMODITIES.map(([k, vi, en]) => <option key={k} value={k}>{t(vi, en)}</option>)}
                  </select></label>
                <label>{t("Vụ", "Season")}<input className="bat-input" disabled={locked} value={season} maxLength={16} onChange={(e) => setSeason(e.target.value)} /></label>
                <label>{t("Doanh nghiệp", "Operator")}<input className="bat-input" disabled={locked} value={operator} maxLength={160} onChange={(e) => setOperator(e.target.value)} /></label>
              </div>
              {!locked && (
                <>
                  <label className="eu-fields-1">{t("Dán đợt nhập: mỗi dòng “mã hồ sơ, kg, ngày (YYYY-MM-DD)”", "Paste deliveries: one per line “dossier ID, kg, date (YYYY-MM-DD)”")}
                    <textarea className="bat-csv" rows={4} value={paste} onChange={(e) => setPaste(e.target.value)} placeholder={"3scihq2x5sk6, 2500, 2026-12-10\nk7m2p9qwx4ab, 1800, 2026-12-11"} />
                  </label>
                  <div className="bat-row">
                    <button className="bat-btn ghost" disabled={!paste.trim()} onClick={() => { setRows([...rows, ...parseRows(paste)]); setPaste(""); }}>{t("Thêm vào bảng", "Add to table")}</button>
                  </div>
                </>
              )}
              {rows.length > 0 && (
                <div className="bat-table-wrap">
                  <table className="bat-table">
                    <thead><tr><th>{t("Hồ sơ vườn", "Plot dossier")}</th><th>kg</th><th>{t("Ngày nhập", "Date")}</th><th>{t("Kiểm", "Check")}</th><th>{t("Ghi chú xem xét (vườn “cần xem lại”)", "Review note (“needs review” plots)")}</th><th></th></tr></thead>
                    <tbody>
                      {rows.map((r, i) => {
                        const c = byId[r.dossier_id];
                        return (
                          <tr key={`${r.dossier_id}-${i}`} className={c?.status === "blocked" ? "bat-failed" : ""}>
                            <td><Link prefetch={false} href={`/h/${r.dossier_id}`}>{r.dossier_id}</Link><small>{c?.ref ?? r.ref ?? ""}{c?.area_ha ? ` · ${c.area_ha} ha` : ""}{c?.level ? ` · ${c.level}` : ""}</small></td>
                            <td><input className="bat-input eu-num" disabled={locked} inputMode="decimal" value={r.kg || ""} onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, kg: Number(e.target.value.replace(",", ".")) } : x))} /></td>
                            <td><input className="bat-input eu-num" disabled={locked} value={r.date ?? ""} placeholder="YYYY-MM-DD" onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, date: e.target.value } : x))} /></td>
                            <td>{c ? <span className={`eu-badge ${c.status === "ok" ? "eu-low" : c.status === "warning" ? "eu-review" : "eu-high"}`}>{c.status === "ok" ? t("Đạt", "OK") : c.status === "warning" ? t("Lưu ý", "Warning") : t("Bị chặn", "Blocked")}</span> : "—"}
                              {c?.cap_kg ? <small>{t("vụ này", "season")} {c.season_kg?.toLocaleString("vi-VN")} / {t("trần", "cap")} {c.cap_kg.toLocaleString("vi-VN")} kg</small> : null}
                              {c?.notes.map((n, k) => <small key={k}>{n}</small>)}
                              {c && !c.notes.some((n) => /xác nhận|confirm/i.test(n)) && <small>{t("Chưa có xác nhận của nông hộ (nông hộ mở link đầy đủ của hồ sơ để xác nhận).", "Not yet confirmed by the farmer (they confirm via the dossier's full link).")}</small>}</td>
                            <td><input className="bat-input" disabled={locked} value={r.review_ack ?? ""} maxLength={300} placeholder={t("vd: đã xem ảnh thực địa, cà phê che bóng", "e.g. field photos checked, shaded coffee")} onChange={(e) => setRows(rows.map((x, j) => j === i ? { ...x, review_ack: e.target.value } : x))} /></td>
                            <td>{!locked && <button className="bat-btn ghost danger" aria-label={t("Bỏ dòng", "Remove row")} onClick={() => setRows(rows.filter((_, j) => j !== i))}><Trash2 size={14} aria-hidden="true" /></button>}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              {chk?.headline && <p className={`bat-head ${chk.certifiable ? "eu-ok-line" : "eu-err-txt"}`}>{chk.headline}</p>}
              {err && <p className="bat-err">{err}</p>}
              <div className="bat-row">
                {!locked && <button className="bat-btn ghost" disabled={busy || !rows.some((r) => r.kg > 0)} onClick={save}>{busy ? t("Đang kiểm…", "Checking…") : t("Lưu & kiểm cân bằng khối lượng", "Save & check mass balance")}</button>}
                {!locked && cur && <button className="bat-btn" disabled={busy || !chk?.certifiable} onClick={certify}><BadgeCheck size={15} aria-hidden="true" className="ui-ic" /> {t("Phát hành chứng thư lô hàng", "Issue lot certificate")}</button>}
                {cur && <button className="bat-btn ghost" onClick={() => lotDownload(cur.id, "dds").catch((e) => setErr(e.message))}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Tờ khai DDS nháp (.json)", "Draft DDS (.json)")}</button>}
                {cur && <button className="bat-btn ghost" onClick={() => lotDownload(cur.id, "geojson").catch((e) => setErr(e.message))}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("GeoJSON vị trí cả lô", "GeoJSON for the lot")}</button>}
                {cur?.certificate_id && <Link prefetch={false} className="bat-btn" href={`/h/${cur.certificate_id}`}>{t("Mở chứng thư", "Open the certificate")}</Link>}
                {cur && !locked && <button className="bat-btn ghost danger" onClick={async () => { await lotDelete(cur.id).catch((e) => setErr(e.message)); setCur(null); setRows([]); refresh().catch(() => {}); }}>{t("Xoá bản nháp", "Delete draft")}</button>}
              </div>
            </section>
            {lots.length > 0 && (
              <section className="bat-card">
                <h2>{t("Các lô hàng", "Lots")}</h2>
                <ul className="bat-runs">
                  {lots.map((l) => (
                    <li key={l.id}>
                      <button className="doc-link-btn" onClick={() => lotGet(l.id).then(load).catch((e) => setErr(e.message))}>{l.ref || l.id}</button>
                      <small>{l.season} · {l.state === "certified" ? t("đã có chứng thư", "certified") : t("bản nháp", "draft")}{l.checks?.headline ? ` · ${l.checks.headline}` : ""}</small>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </main>
    </AppShell>
  );
}

/** Khách chưa đăng nhập thấy chứng thư lô hàng chặn gian lận RA SAO (6/12/2026, chủ dự án: "sơ sài"). Không có lô thật để
 *  làm mẫu, nên đây là SƠ ĐỒ CÁCH HOẠT ĐỘNG + quy tắc chặn THẬT của backend (services/lots.py: YIELD_CAP_T_HA — giữ khớp). */
function HowLotsWork() {
  const { t } = useLang();
  const nodes: [string, string, string, string][] = [
    ["Vườn có hồ sơ ký số", "Plots with signed dossiers", "Mỗi vườn đã sàng lọc phá rừng sau 31/12/2020, ranh đo diện tích.", "Each plot screened for deforestation after 31/12/2020, boundary with measured area."],
    ["Lô hàng", "Lot", "Mỗi đợt nhập = mã hồ sơ vườn + số kg. Kiểm: vườn đạt sàng lọc, tổng kg cả vụ ≤ diện tích × năng suất trần.", "Each delivery = plot dossier ID + kg. Checks: plot passed screening, season total ≤ area × yield cap."],
    ["Chứng thư Merkle ký số", "Signed Merkle certificate", "Gốc Merkle của các đợt nhập, ký Ed25519, vào sổ minh bạch công khai. Không lộ danh sách nhà cung cấp.", "Merkle root of the deliveries, Ed25519-signed, in the public transparency log. The supplier list stays private."],
    ["Bên mua tự kiểm", "Buyer verifies", "Kiểm cả lô ở /kiem; mỗi vườn nhận bằng chứng thuộc lô để tự chứng minh mà không lộ vườn khác.", "Check the whole lot at /kiem; each plot gets an inclusion proof to show it is in the lot without revealing the others."],
  ];
  return (
    <section className="bat-card lo-how">
      <h2>{t("Chứng thư lô hàng chặn gian lận thế nào", "How the lot certificate blocks fraud")}</h2>
      <ol className="lo-flow">
        {nodes.map(([vi, en, dvi, den], i) => (
          <li key={vi}><span className="gp-n">{i + 1}</span><b>{t(vi, en)}</b><small>{t(dvi, den)}</small></li>
        ))}
      </ol>
      <h3>{t("Ba kiểu gian lận bị chặn", "Three kinds of fraud that are blocked")}</h3>
      <ul className="lo-fraud">
        <li><b>{t("\"Rửa hàng\" qua vườn sạch", "\"Laundering\" through a clean plot")}</b> — {t(
          "hàng từ vùng mới phá rừng khai là của một vườn có hồ sơ đẹp: tổng kg MỌI lô cùng vụ từ một vườn — kể cả của doanh nghiệp khác trên TerraTwin — không được vượt diện tích ranh × năng suất trần. Một vườn bán cho hai nơi vẫn chỉ có một sức sản xuất.",
          "goods from newly cleared land declared as a clean plot's: the season total across EVERY lot from one plot — other companies' on TerraTwin included — cannot exceed boundary area × yield cap. A plot sold to two buyers still has one capacity.")}</li>
        <li><b>{t("Sửa số sau khi phát hành", "Editing numbers after issuing")}</b> — {t(
          "đổi một số kg là gốc Merkle không còn khớp chữ ký; trang /kiem báo đỏ ngay trong trình duyệt.",
          "changing one kg figure breaks the Merkle root against the signature; /kiem flags it red right in the browser.")}</li>
        <li><b>{t("Vườn rủi ro, hồ sơ giả, nông hộ không nhận", "Risky plots, forged dossiers, farmer refusal")}</b> — {t(
          "vườn sàng lọc \"rủi ro cao\" hoặc chưa xác định không vào được lô; vườn \"cần xem lại\" phải ghi lý do đã xem xét (ảnh thực địa, giấy tờ) trước; hồ sơ hỏng chữ ký hay sổ móc xích bị chặn; nông hộ chủ vườn từ chối xác nhận đợt giao cũng bị chặn.",
          "plots screened \"high risk\" or undetermined cannot join; \"needs review\" plots need a recorded reason (field photos, documents) first; dossiers failing signature or chain checks are blocked; a delivery the plot owner rejects is blocked too.")}</li>
      </ul>
      <div className="bat-table-wrap">
        <table className="bat-table lo-caps">
          <thead><tr><th>{t("Cây", "Crop")}</th><th className="num">{t("Năng suất trần (tấn/ha/năm)", "Yield cap (t/ha/yr)")}</th><th className="num">{t("Bình quân Việt Nam để so", "Vietnam average, for reference")}</th></tr></thead>
          <tbody>
            <tr><td>{t("Cà phê (nhân)", "Coffee (green)")}</td><td className="num">6,0</td><td className="num">~2,7–3</td></tr>
            <tr><td>{t("Cao su (khô)", "Rubber (dry)")}</td><td className="num">3,5</td><td className="num">~1,7</td></tr>
            <tr><td>{t("Ca cao (hạt)", "Cocoa (beans)")}</td><td className="num">2,5</td><td className="num">~1</td></tr>
          </tbody>
        </table>
      </div>
      <p className="eu-src">{t("Trần đặt rộng có chủ ý (khoảng gấp 2 bình quân) để không chặn nhầm vườn thâm canh tốt — vượt trần nghĩa là thửa đó KHÔNG THỂ làm ra chừng ấy hàng.",
                               "The cap is deliberately generous (about 2× the average) so well-farmed plots are not blocked — exceeding it means the plot CANNOT have produced that much.")}</p>
    </section>
  );
}
