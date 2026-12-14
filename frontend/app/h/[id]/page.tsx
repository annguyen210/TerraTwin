"use client";

/**
 * HỒ SƠ ĐẤT SỐ — trang công khai của một hồ sơ đã phát hành (/h/<mã>).
 *
 * Người nhận (ngân hàng, người mua, bảo hiểm) quét QR trên bản in là tới đây:
 * thấy đúng nội dung đã phát hành và kết quả BỐN phép kiểm do máy chủ chạy lại
 * ngay lúc mở (nội dung ↔ mã băm, mục sổ, chữ ký Ed25519, móc xích). Họ cũng tự
 * kiểm được một tệp JSON ai đó gửi cho họ. Nội dung đóng băng lúc phát hành,
 * bằng ngôn ngữ lúc phát hành — đây là giấy tờ, không phải trang sống.
 */

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Users } from "lucide-react";
import {
  BASE, evidenceThumbSrc, getDossier, verifyDossierFile,
  type Dossier, type DossierAnchor, type DossierFileCheck, type DossierModule,
} from "@/lib/api";
import { verifyDossierOffline, type CheckLine } from "@/lib/verify";
import { refreshKeys } from "@/lib/trustedKeys";
import EudrDossierView from "@/components/EudrDossierView";
import LotCertificateView from "@/components/LotCertificateView";
import DeliveryConfirm from "@/components/DeliveryConfirm";
import DossierNarrative from "@/components/DossierNarrative";
import ListingCard from "@/components/ListingCard";
import AppShell from "@/components/AppShell";
import { useLang } from "@/lib/i18n";
import { dmy } from "@/lib/vnTime";
import { levelOf } from "@/lib/riskScale";
import type { EudrDossierFacts, LotCertificateFacts } from "@/lib/api";

function fmtTime(iso: string) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getUTCDate())}/${p(d.getUTCMonth() + 1)}/${d.getUTCFullYear()} ` +
    `${p(d.getUTCHours())}:${p(d.getUTCMinutes())} UTC`;
}

function fmtDate(iso: string | null | undefined) {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return d && m && y ? `${d}/${m}/${y}` : iso;
}

function statusTag(m: DossierModule, t: (vi: string, en: string) => string) {
  if (m.status === "need_data") return t("thiếu dữ liệu", "no data");
  if (m.status === "out_of_scope") return t("không áp dụng", "not applicable");
  return m.is_real ? t("đo thật", "measured") : t("ước lượng", "estimated");
}

const REPO = "https://github.com/annguyen210/TerraTwin";

/** GĐ4 — trạng thái neo gốc cây vào Bitcoin (OpenTimestamps), đọc từ nhánh transparency-log công khai. */
function AnchorLine({ a, t }: { a: DossierAnchor; t: (vi: string, en: string) => string }) {
  if (a.status === "confirmed") return (
    <div className="dos-anchor ok">
      <b>{t("Đã neo vào Bitcoin", "Anchored in Bitcoin")}</b>
      <p>{t(`Hồ sơ nằm trong gốc cây ${a.tree_size} hồ sơ, ghi vào khối Bitcoin #${a.bitcoin_height} lúc ${a.bitcoin_time ? fmtTime(a.bitcoin_time) : "—"}. Từ thời điểm đó không ai — kể cả TerraTwin — lùi ngày hồ sơ này được.`,
             `This dossier is inside the root of a ${a.tree_size}-dossier tree recorded in Bitcoin block #${a.bitcoin_height} at ${a.bitcoin_time ? fmtTime(a.bitcoin_time) : "—"}. From then on nobody — TerraTwin included — can backdate it.`)}</p>
      <p className="dos-src">{a.sth_url && <a href={a.sth_url} target="_blank" rel="noreferrer">{t("tệp đầu cây", "tree-head file")}</a>}
        {a.ots_url && <> · <a href={a.ots_url} target="_blank" rel="noreferrer">{t("bằng chứng .ots", ".ots proof")}</a></>}
        {" · "}<a href="https://opentimestamps.org" target="_blank" rel="noreferrer">{t("kiểm tại opentimestamps.org", "verify at opentimestamps.org")}</a></p>
    </div>
  );
  if (a.status === "pending") return (
    <div className="dos-anchor wait">
      <b>{t("Đang neo vào Bitcoin", "Anchoring in Bitcoin")}</b>
      <p>{t(`Gốc cây ${a.tree_size} hồ sơ (có chứa hồ sơ này) đã gửi lên OpenTimestamps${a.submitted_at ? " lúc " + fmtTime(a.submitted_at) : ""}; chờ Bitcoin xác nhận, thường vài giờ.`,
             `The root of the ${a.tree_size}-dossier tree (which contains this dossier) was sent to OpenTimestamps${a.submitted_at ? " at " + fmtTime(a.submitted_at) : ""}; awaiting Bitcoin confirmation, usually a few hours.`)}</p>
    </div>
  );
  if (a.status === "root_mismatch") return (
    <div className="dos-anchor bad">
      <b>{t("✗ Gốc cây đã neo KHÔNG khớp sổ hiện tại", "✗ The anchored tree root does NOT match the current log")}</b>
      <p>{t("Sổ đăng ký đã bị viết lại sau khi neo. Đừng tin hồ sơ này cho tới khi có giải thích.", "The registry was rewritten after anchoring. Do not trust this dossier until explained.")}</p>
    </div>
  );
  if (a.status === "not_yet") return (
    <div className="dos-anchor wait">
      <p>{t("Hồ sơ phát hành sau lần neo Bitcoin gần nhất; lượt neo hằng ngày tới (06:17 giờ Việt Nam) sẽ bao gồm nó.",
             "Issued after the latest Bitcoin anchor; the next daily anchoring run (23:17 UTC) will include it.")}</p>
    </div>
  );
  return <div className="dos-anchor wait"><p>{t("Chưa đọc được trạng thái neo Bitcoin — thử lại sau.", "Could not read the Bitcoin anchor status — try again later.")}</p></div>;
}

export default function DossierPage() {
  const params = useParams();
  const id = String(Array.isArray(params.id) ? params.id[0] : params.id ?? "");
  const { t, lang } = useLang();
  // 5/12/2026: `snap` = bản lưu sẵn (phần ĐÓNG BĂNG, /h/<mã>/snap trên Vercel) hiện ngay lúc máy chủ còn ngủ; `srv` = bản
  // của máy chủ kèm bốn phép kiểm. Trang hiện `srv` khi có, không thì `snap` — và KHÔNG nói "máy chủ đã kiểm" khi chưa có.
  const [srv, setSrv] = useState<Dossier | null>(null);
  const [snap, setSnap] = useState<Dossier | null>(null);
  const [local, setLocal] = useState<CheckLine[] | null>(null);   // chữ ký số do trình duyệt tự kiểm trên bản lưu sẵn
  const d = srv ?? snap;
  const [err, setErr] = useState<string | null>(null);
  const [fileCheck, setFileCheck] = useState<DossierFileCheck | null>(null);
  const [fileErr, setFileErr] = useState<string | null>(null);
  const [tok, setTok] = useState<string | null>(null);
  const [fresh, setFresh] = useState(false);   // GĐ1 — vừa phát hành: hiệu ứng "đóng dấu" một lần

  useEffect(() => {
    let live = true;
    // ?d=… = chuỗi tiết lộ chọn lọc chủ hồ sơ đưa (vd họ tên) — máy chủ đối chiếu với cam kết đã ký.
    const qs = new URLSearchParams(window.location.search);
    const token = qs.get("d");
    setTok(token);
    if (qs.get("moi") === "1") {
      setFresh(true);
      qs.delete("moi");                      // tải lại trang không đóng dấu lần nữa
      window.history.replaceState(null, "", window.location.pathname + (qs.toString() ? `?${qs}` : ""));
    }
    setSrv(null); setSnap(null); setLocal(null); setErr(null);
    getDossier(id, token).then((x) => live && setSrv(x)).catch((e) => live && setErr(e.message));
    fetch(`/h/${encodeURIComponent(id)}/snap`).then((r) => (r.ok ? r.json() : null)).then(async (s: Dossier | null) => {
      if (!live || !s) return;
      setSnap(s);
      // Chỉ đưa 6 trường của bản đã ký — url/qr/chỉ số ngập là phần trang thêm, không thuộc chữ ký.
      const signed = { id: s.id, seq: s.seq, issued_at: s.issued_at, facts: s.facts, facts_canonical: s.facts_canonical, proof: s.proof };
      const lines = await verifyDossierOffline(signed, t, await refreshKeys(4000));
      if (live) setLocal(lines);
    }).catch(() => { /* không có bản lưu sẵn: chờ máy chủ như trước */ });
    return () => { live = false; };
  }, [id, lang]);

  function download() {
    if (!d) return;
    // facts_canonical: đúng chuỗi đã băm → trang /kiem kiểm offline được.
    const doc = { id: d.id, seq: d.seq, issued_at: d.issued_at, facts: d.facts, facts_canonical: d.facts_canonical, proof: d.proof };
    const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `terratwin-ho-so-${d.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function checkFile(f: File | undefined) {
    setFileCheck(null);
    setFileErr(null);
    if (!f) return;
    try {
      setFileCheck(await verifyDossierFile(JSON.parse(await f.text())));
    } catch (e) {
      setFileErr(e instanceof SyntaxError
        ? t("Tệp không phải JSON hợp lệ.", "The file is not valid JSON.")
        : (e as Error).message);
    }
  }

  const f = d?.facts;
  const v = srv?.verification;
  const localOk = local && (local.some((c) => c.ok === false) ? false : local.some((c) => c.ok === true) ? true : null);
  const lu = f?.land_use;
  const hist = f?.history_10y ? Object.entries(f.history_10y) : [];
  const cr = f?.current_risk;
  const isEudr = f?.kind === "eudr_plot";
  const isLot = (f as { kind?: string } | undefined)?.kind === "lot_certificate";

  return (
    <AppShell extra={d ? <span className="dos-noprint tt-dos-actions">
        <button className="doc-link-btn" onClick={download}>{t("Tải JSON đã ký", "Download signed JSON")}</button>
        <button className="doc-link-btn" onClick={() => window.print()}>{t("In", "Print")}</button>
        <Link prefetch={false} className="doc-link-btn" href={`/h/${id}/the`}>{t("Thẻ in A6", "A6 card")}</Link>
      </span> : null}>
      <div className="dos">
        {d && <div className="dos-noprint tt-dos-mobile">
          <button className="bat-btn ghost" onClick={download}>{t("Tải JSON đã ký", "Download signed JSON")}</button>
        </div>}

      <main className="dos-wrap">
        {err && !d && <p className="doc-note">{err}</p>}
        {!d && !err && <p className="doc-note">{t("Đang tải và kiểm chứng hồ sơ…", "Loading and verifying the dossier…")}</p>}

        {d && f && (
          <article className="dos-paper">
            <div className="dos-head">
              <div>
                <p className="dos-eyebrow">{isLot ? t("CHỨNG THƯ LÔ HÀNG · TERRATWIN", "LOT CERTIFICATE · TERRATWIN") : isEudr
                  ? t("HỒ SƠ VƯỜN CHUẨN EUDR · TERRATWIN", "EUDR PLOT DOSSIER · TERRATWIN")
                  : t("HỒ SƠ ĐẤT SỐ · TERRATWIN", "DIGITAL LAND DOSSIER · TERRATWIN")}</p>
                <h1>{isLot ? ((f as unknown as LotCertificateFacts).lot.ref || t("Lô hàng", "Lot"))
                  : isEudr ? f.plot!.ref : <>{t("Thửa", "Plot")} {f.location.lat.toFixed(5)}, {f.location.lon.toFixed(5)}</>}</h1>
                <p className="dos-meta">
                  {t("Phát hành", "Issued")} {fmtTime(d.issued_at)} · {t("Số", "No.")} {String(d.seq).padStart(6, "0")} ·{" "}
                  {t("Mã", "ID")} <code>{d.id}</code>
                  {isLot ? null : isEudr ? <> · {f.plot!.area_ha} ha</> : f.location.area_ha ? <> · {f.location.area_ha} ha</> : null}
                </p>
              </div>
              {fresh && v?.valid && (
                <div className="dos-stamp" role="status">{t("ĐÃ KÝ SỐ", "SIGNED")}<small>{fmtTime(d.issued_at)}</small></div>
              )}
              {d.qr && (
                <figure className="dos-qr">
                  <img src={d.qr} alt={t("Mã QR tới trang kiểm chứng", "QR code to the verification page")} width={112} height={112} />
                  <figcaption>{t("Quét để kiểm bản gốc", "Scan to verify the original")}</figcaption>
                </figure>
              )}
            </div>

            {v ? (
              <section className={`dos-verify ${v.valid && d.anchor?.status !== "root_mismatch" ? "ok" : "bad"}`} aria-live="polite">
                <b>{v.valid && d.anchor?.status !== "root_mismatch"
                  ? t("✓ Bản gốc — đã kiểm chứng", "✓ Original — verified")
                  : t("✗ KHÔNG qua kiểm chứng — đừng tin nội dung dưới đây", "✗ FAILED verification — do not trust the content below")}</b>
                <ul>
                  {v.checks.map((c) => <li key={c.id} className={c.ok ? "ok" : "bad"}>{c.ok ? "✓" : "✗"} {c.label}</li>)}
                </ul>
                <small>{t("Máy chủ vừa chạy lại bốn phép kiểm này khi bạn mở trang.",
                          "The server re-ran these four checks when you opened this page.")}</small>
              </section>
            ) : (
            <section className={`dos-verify ${localOk === false ? "bad" : localOk ? "ok" : "wait"}`} aria-live="polite">
              <b>{localOk === false
                ? (local!.every((c) => c.ok !== false || c.id === "signer")
                  ? t("✗ Chữ ký KHÔNG phải của khoá TerraTwin — đừng tin nội dung dưới đây", "✗ Not signed by a TerraTwin key — do not trust the content below")
                  : t("✗ Chữ ký số KHÔNG khớp nội dung — đừng tin nội dung dưới đây", "✗ Digital signature does NOT match the content — do not trust the content below"))
                : localOk ? t("✓ Chữ ký số hợp lệ — trình duyệt của bạn vừa tự kiểm", "✓ Valid digital signature — checked by your own browser")
                : t("Đang kiểm chữ ký số…", "Checking the digital signature…")}</b>
              {local && <ul>
                {local.map((c) => <li key={c.id} className={c.ok === null ? "info" : c.ok ? "ok" : "bad"}>{c.ok === null ? "→" : c.ok ? "✓" : "✗"} {c.label}</li>)}
              </ul>}
              <small>{err
                ? t(`Máy chủ chưa trả lời (${err}) — lần này chưa đối chiếu được sổ đăng ký và móc xích. Phần chữ ký ở trên kiểm ngay trong trình duyệt, không cần máy chủ.`,
                    `The server did not answer (${err}) — the registry and chain were not cross-checked this time. The signature above was checked in your browser, no server needed.`)
                : t("Đang đối chiếu sổ đăng ký và móc xích với máy chủ — máy chủ có thể đang khởi động (tới ~50 giây). Nội dung dưới đây là bản lưu sẵn; chữ ký số ở trên cho biết nó có đúng bản TerraTwin đã ký không.",
                    "Cross-checking the registry and chain with the server — it may be starting up (up to ~50 seconds). The content below is a cached copy; the signature above tells you whether it is exactly what TerraTwin signed.")}</small>
            </section>
            )}

            {/* 3/12/2026: lượt BÊN KHÁC kiểm (backend/app/services/dossier_checks.py) — không tính chủ hồ sơ, máy tự động, mở lại. */}
            {d.checks && (
              <p className="dos-checks">
                <Users size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" />{" "}
                {d.checks.others > 0
                  ? <>{t("Đã được người khác kiểm", "Checked by others")} <b>{d.checks.others}</b> {t("lần", d.checks.others === 1 ? "time" : "times")}
                      {" · "}{t("gần nhất", "latest")} {fmtDate(d.checks.last)}
                      <small>{[
                        d.checks.by_via.web ? t(`${d.checks.by_via.web} mở link/QR`, `${d.checks.by_via.web} via link/QR`) : "",
                        d.checks.by_via.file ? t(`${d.checks.by_via.file} kiểm tệp`, `${d.checks.by_via.file} file check`) : "",
                        d.checks.by_via.ai ? t(`${d.checks.by_via.ai} qua trợ lý AI`, `${d.checks.by_via.ai} via AI assistant`) : "",
                      ].filter(Boolean).join(" · ")} · {t("mỗi thiết bị tính 1 lần/ngày, không tính chủ hồ sơ", "each device counted once a day, owner excluded")}</small></>
                  : <>{t("Chưa ai khác kiểm hồ sơ này — gửi link hoặc mã QR cho người mua, ngân hàng để họ tự kiểm.",
                         "Nobody else has checked this dossier yet — send the link or QR to the buyer or bank so they can check it.")}</>}
              </p>
            )}

            {d.monitor && (
              <section className={`dos-live ${d.monitor.changed ? "bad" : "ok"}`}>
                <b>{d.monitor.changed
                  ? t("Giám sát sau phát hành: vườn đã XẤU ĐI so với lúc phát hành", "Post-issuance monitoring: the plot has WORSENED since issuance")
                  : t("Giám sát sau phát hành: chưa thấy thay đổi", "Post-issuance monitoring: no change found")}</b>
                <span>{t("Kiểm lại", "Re-checked")} {fmtTime(d.monitor.checked_at)} · {t("lúc phát hành", "at issuance")}: {d.monitor.issued_level} → {t("nay", "now")}: {d.monitor.level}
                  {d.monitor.s2_after ? ` · ${t("ảnh mới nhất", "latest image")} ${fmtDate(d.monitor.s2_after)}` : ""}</span>
                <small>{t("Kết quả SỐNG — không phải nội dung đã ký (hồ sơ đã ký là bất biến).", "LIVE result — not signed content (the signed dossier is immutable).")}</small>
              </section>
            )}

            {!isEudr && !isLot && d.narrative && <DossierNarrative n={d.narrative} />}
            {/* 4/12/2026: xuất dạng W3C Verifiable Credential 2.0 (backend/app/services/vc.py) — ví định danh số, hệ thống của
                ngân hàng / bên nhập khẩu EU tự kiểm được theo chuẩn chung; /kiem cũng kiểm được tệp này ngay trong trình duyệt. */}
            {v?.valid && (
              <p className="dos-vc">
                <a className="doc-link-btn" href={`${BASE}/api/dossier/${id}/vc`} download={`terratwin-${id}.vc.json`}>
                  {t("Tải dạng W3C Verifiable Credential 2.0", "Download as W3C Verifiable Credential 2.0")}
                </a>
                <small>{t("Chuẩn chứng chỉ số của W3C (eddsa-jcs-2022, người ký did:key) — ví định danh số và hệ thống của ngân hàng, bên nhập khẩu EU tự kiểm được mà không cần định dạng riêng của TerraTwin.",
                          "W3C's digital credential standard (eddsa-jcs-2022, did:key signer) — digital identity wallets and bank / EU importer systems can verify it without TerraTwin's own format.")}</small>
              </p>
            )}
            {/* 6/12/2026: bản xem ISO 19152 LADM (backend services/ladm.py) — hệ thống địa chính / quốc tế đọc được phần đo đạc +
                phần tự khai theo mô hình chuẩn của ngành quản lý đất đai. Chứng thư lô hàng không phải thửa đất → không có. */}
            {v?.valid && !isLot && (
              <p className="dos-vc">
                <a className="doc-link-btn" href={`${BASE}/api/dossier/${id}/ladm`} download={`terratwin-${id}.ladm.json`}>
                  {t("Tải dạng ISO 19152 (LADM)", "Download as ISO 19152 (LADM)")}
                </a>
                <small>{t("Mô hình quốc tế của ngành quản lý đất đai: đơn vị không gian, diện tích, nguồn đo, quyền tự khai (luôn \"chưa xác minh\") — để hệ thống địa chính và tổ chức quốc tế đọc được. Dựng từ chính nội dung đã ký.",
                          "The land administration sector's international model: spatial unit, area, measurement sources, declared rights (always \"unverified\") — readable by cadastral and international systems. Built from the signed content itself.")}</small>
              </p>
            )}
            {/* 3/12/2026: thẻ "Tin rao đã kiểm" — ảnh + chữ + QR để người bán đăng kèm tin rao (components/ListingCard.tsx). */}
            {!isEudr && !isLot && v?.valid && <ListingCard d={d} />}

            {isEudr && <EudrDossierView f={f as unknown as EudrDossierFacts} revealed={d.revealed} />}
            {isEudr && tok && <DeliveryConfirm id={d.id} token={tok} />}
            {isLot && <LotCertificateView f={f as unknown as LotCertificateFacts} certId={d.id} />}

            {!isEudr && !isLot && <>
            <div className="dos-grid">
              <section>
                <h2>{t("Loại đất", "Land type")}</h2>
                {lu ? (
                  <>
                    <div className="lu-bar dos-bar" aria-hidden="true">
                      {lu.classes.map((c) => <span key={c.code} className={`lu-${c.group}`} style={{ width: `${c.pct}%` }} />)}
                    </div>
                    <ul className="dos-list">
                      {lu.classes.map((c) => <li key={c.code}><span>{c.name}</span><b>{c.pct.toFixed(0)}%</b></li>)}
                    </ul>
                    <p className="dos-src">{lu.source} · {lu.pixels} {t("điểm ảnh 10 m", "10 m pixels")}</p>
                  </>
                ) : <p className="dos-miss">{t("Không lấy được lúc phát hành.", "Not available at issuance.")}</p>}
              </section>

              <section>
                <h2>{t("Địa hình", "Terrain")}</h2>
                {f.terrain ? (
                  <>
                    <ul className="dos-list">
                      <li><span>{t("Cao độ", "Elevation")}</span><b>{f.terrain.elevation_m} m</b></li>
                      <li><span>{t(`Thấp hơn đất trong ${f.terrain.radius_km} km`, `Lower than land within ${f.terrain.radius_km} km`)}</span><b>{f.terrain.lower_than_pct}%</b></li>
                      <li><span>{t("Độ dốc", "Slope")}</span><b>{f.terrain.slope_deg ?? "—"}°</b></li>
                    </ul>
                    <p className="dos-note">{f.terrain.meaning}</p>
                  </>
                ) : <p className="dos-miss">{t("Không lấy được lúc phát hành.", "Not available at issuance.")}</p>}
              </section>
            </div>

            {f.water_history_radar && (
              <section>
                <h2>{t("Lịch sử nước — radar Sentinel-1, ĐO THẬT", "Water history — Sentinel-1 radar, MEASURED")}</h2>
                <p><b>{f.water_history_radar.n_events === 0
                  ? t(`Không thấy đợt nước phủ nào trong ${f.water_history_radar.n_scenes} cảnh radar (${dmy(f.water_history_radar.first)} → ${dmy(f.water_history_radar.last)}).`,
                      `No water events in ${f.water_history_radar.n_scenes} radar scenes (${dmy(f.water_history_radar.first, true)} → ${dmy(f.water_history_radar.last, true)}).`)
                  : t(`Nước đã phủ ${f.water_history_radar.n_events} đợt trong ${f.water_history_radar.n_scenes} cảnh radar (${dmy(f.water_history_radar.first)} → ${dmy(f.water_history_radar.last)}).`,
                      `Water covered the plot ${f.water_history_radar.n_events} times in ${f.water_history_radar.n_scenes} radar scenes (${dmy(f.water_history_radar.first, true)} → ${dmy(f.water_history_radar.last, true)}).`)}</b></p>
                {d.water_annual && (
                  <p className="dos-annual">
                    <b>{d.water_annual.years_with_water}/{d.water_annual.years_observed}</b>{" "}
                    {d.water_annual.basis === "season" ? t("mùa lũ có nước phủ thửa", "flood seasons with water on the plot")
                      : t("năm có nước phủ thửa", "years with water on the plot")} ({d.water_annual.first_year}–{d.water_annual.last_year})
                    {d.water_annual.years_with_water > 0
                      ? t(` · giữ nhịp này, 10 năm tới khả năng gặp ít nhất một năm có nước ${Math.round(d.water_annual.p_10y * 100)}% (khoảng ${Math.round(d.water_annual.p_10y_ci95[0] * 100)}–${Math.round(d.water_annual.p_10y_ci95[1] * 100)}%)`,
                          ` · at this rate, chance of at least one wet year in the next 10: ${Math.round(d.water_annual.p_10y * 100)}% (range ${Math.round(d.water_annual.p_10y_ci95[0] * 100)}–${Math.round(d.water_annual.p_10y_ci95[1] * 100)}%)`)
                      : t(` · chưa thấy năm nào, nhưng ${d.water_annual.years_observed} năm chưa đủ để nói "không bao giờ"`,
                          ` · none seen, but ${d.water_annual.years_observed} years are not enough to say "never"`)}
                    <small>{t("Tính lại từ chính phần lịch sử nước đã ký ở trên — ai có tệp hồ sơ cũng ra cùng con số. ", "Recomputed from the signed water history above — anyone with the file gets the same figure. ")}{d.water_annual.note}</small>
                  </p>
                )}
                {f.water_history_radar.events.length > 0 && (
                  <ul className="dos-list">
                    {f.water_history_radar.events.map((e) => (
                      <li key={e.start}><span>{e.start === e.end ? dmy(e.start, lang === "en") : `${dmy(e.start, lang === "en")} → ${dmy(e.end, lang === "en")}`}</span>
                        <b>{t(`phủ ${e.peak_cover}`, `${e.peak_cover} covered`)} · {e.n_scenes} {t("cảnh", "scenes")}</b></li>
                    ))}
                  </ul>
                )}
                <p className="dos-note">{f.water_history_radar.method} {f.water_history_radar.limits}</p>
              </section>
            )}

            <section>
              <h2>{t("Mười năm hiểm hoạ tại chính thửa này", "Ten years of hazards at this exact plot")}</h2>
              {hist.length ? (
                <div className="dos-table-wrap">
                  {/* 1/12/2026 — kiểm điện thoại 390 px: 5 cột bị cắt, cột đầu bóp 4 dòng. "stack": màn ≤ 600 px mỗi dòng thành một
                      thẻ, nhãn ô lấy từ data-label; bản in vẫn là bảng. */}
                  <table className="dos-table stack">
                    <thead><tr>
                      <th>{t("Hiểm hoạ", "Hazard")}</th><th>{t("Số đợt vượt ngưỡng", "Episodes over threshold")}</th>
                      <th>{t("Tháng nhiều nhất", "Peak month")}</th><th>{t("Nặng nhất", "Most severe")}</th><th>{t("Gần nhất", "Latest")}</th>
                    </tr></thead>
                    <tbody>
                      {hist.map(([mid, h]) => (
                        <tr key={mid}>
                          <td className="dos-th-cell">{h.name}</td>
                          <td className="num" data-label={t("Số đợt vượt ngưỡng", "Episodes over threshold")}>{h.events}</td>
                          <td className="num" data-label={t("Tháng nhiều nhất", "Peak month")}>{h.peak_month ?? "—"}</td>
                          {/* 0 đợt vượt ngưỡng thì không có "đợt nặng nhất" — worst_date chỉ là ngày cao nhất, vẫn dưới ngưỡng (kiểm 1/12/2026).
                              Chỉ đổi phần hiển thị; dữ kiện đã ký giữ nguyên trong tệp JSON. */}
                          <td className="num" data-label={t("Nặng nhất", "Most severe")}>{h.events ? fmtDate(h.worst_date) : "—"}</td>
                          <td className="num" data-label={t("Gần nhất", "Latest")}>{fmtDate(h.latest)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="dos-miss">{t("Không lấy được lúc phát hành.", "Not available at issuance.")}</p>}
              {f.history_caveat && <p className="dos-src">{f.history_caveat}</p>}
            </section>

            {!cr && f.predictions_note && (
              <section>
                <h2>{t("Dự báo không nằm trong hồ sơ", "Forecasts are not in this dossier")}</h2>
                <p className="dos-note">{f.predictions_note}</p>
              </section>
            )}

            {cr && <section>
              <h2>{t("Hiện trạng rủi ro lúc phát hành", "Risk status at issuance")}</h2>
              {cr ? (
                <>
                  <p className="dos-score">
                    <b>{cr.terrascore.score}/100 · {cr.terrascore.grade}</b>{" "}
                    <small>({t("hiểm hoạ 7 ngày tới lúc phát hành, không phải lịch sử ngập", "next-7-day hazards at issuance, not flood history")})</small>{" "}
                    {cr.terrascore.summary}
                  </p>
                  <ul className="dos-mods">
                    {cr.modules.map((m) => {
                      const lv = levelOf(m.risk_level, m.threat);
                      return (
                        <li key={m.id} title={m.headline}>
                          <span className="dos-dot" style={{ background: lv.color }} />
                          <span className="dos-mname">{m.name}</span>
                          <span className="dos-mlv">{lang === "en" ? lv.en : lv.vi}</span>
                          <span className="dos-mtag">{statusTag(m, t)}</span>
                        </li>
                      );
                    })}
                  </ul>
                  <p className="dos-src">
                    {t("Đánh giá lúc", "Assessed at")} {fmtTime(cr.assessed_at)} · {t("tỉ lệ dữ liệu thật", "real-data ratio")} {Math.round(cr.real_data_ratio * 100)}%
                    {cr.not_assessed_in_dossier.length > 0 && <> · {t(`${cr.not_assessed_in_dossier.length} mô-đun ảnh vệ tinh không chạy trong hồ sơ`,
                      `${cr.not_assessed_in_dossier.length} satellite-image modules not run for the dossier`)}</>}
                  </p>
                </>
              ) : <p className="dos-miss">{t("Không lấy được lúc phát hành.", "Not available at issuance.")}</p>}
            </section>}

            {f.land_change && (
              <section>
                <h2>{t("Đất có đổi khác sau 2021?", "Has the land changed since 2021?")}</h2>
                <p className={`dos-score ${f.land_change.changed ? "dos-flag" : ""}`}><b>{f.land_change.headline}</b></p>
                <div className="dos-table-wrap">
                  <table className="dos-table">
                    <thead><tr>
                      <th>{t("Nhóm lớp phủ", "Cover group")}</th>
                      <th>2021 (WorldCover)</th>
                      <th>{dmy(f.land_change.now.image.date, lang === "en")} ({t("mô hình", "model")})</th>
                      <th>{t("Chênh", "Change")}</th>
                    </tr></thead>
                    <tbody>
                      {(["built", "crop", "tree", "water", "open"] as const).map((g) => (
                        <tr key={g}>
                          <td>{{ built: t("Xây dựng", "Built-up"), crop: t("Trồng trọt", "Cropland"),
                                 tree: t("Cây xanh", "Trees"), water: t("Mặt nước", "Water"),
                                 open: t("Đất trống / cỏ", "Open land") }[g]}</td>
                          <td className="num">{(f.land_change!.before.groups_pct[g] ?? 0).toFixed(0)}%</td>
                          <td className="num">{(f.land_change!.now.groups_pct[g] ?? 0).toFixed(0)}%</td>
                          <td className="num">{f.land_change!.delta_pts[g] > 0 ? "+" : ""}{f.land_change!.delta_pts[g].toFixed(0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="dos-src">
                  {f.land_change.now.source} · {t("ảnh quang mây tại thửa", "cloud-free at plot")} {f.land_change.now.image.clear_pct_at_plot}%
                  {f.land_change.model.miou_holdout != null && <> · {t("mIoU trên tỉnh mô hình chưa từng thấy", "mIoU on provinces the model never saw")} {f.land_change.model.miou_holdout.toFixed(2)}</>}
                  {" · "}{f.land_change.caveat}
                </p>
              </section>
            )}

            {f.listing_check && f.listing_check.claims.length > 0 && (
              <section>
                <h2>{t("Đối chiếu tin đăng bán đất (lúc phát hành)", "Land listing check (at issuance)")}</h2>
                <ul className="dos-list dos-lc">
                  {f.listing_check.claims.map((c, i) => (
                    <li key={i} className={`dos-lc-${c.verdict}`}>
                      <span><b>{c.label}</b> — {c.evidence}</span>
                      <b>{c.verdict === "contradicted" ? t("Mâu thuẫn", "Contradicted") : c.verdict === "consistent" ? t("Khớp", "Consistent") : t("Không đủ dữ liệu", "Not enough data")}</b>
                    </li>
                  ))}
                </ul>
                <p className="dos-src">{f.listing_check.note}</p>
              </section>
            )}

            {f.field_evidence && f.field_evidence.length > 0 && (
              <section>
                <h2>{t("Ảnh thực địa đã kiểm", "Verified field photos")}</h2>
                <div className="dos-photos">
                  {f.field_evidence.map((e) => (
                    <figure key={e.id} className={`dos-photo ${e.verdict}`}>
                      <img src={evidenceThumbSrc(e)} alt={t("Ảnh thực địa", "Field photo")} loading="lazy" />
                      <figcaption>
                        <b className="dos-photo-v">{e.verdict_label}</b>
                        <ul>
                          {e.checks.map((c) => (
                            <li key={c.id} className={c.ok === false ? "bad" : c.ok === null ? "unk" : "ok"}>
                              {c.ok === false ? "✗" : c.ok === null ? "?" : "✓"} {c.label}
                            </li>
                          ))}
                        </ul>
                        <code title={t("SHA-256 của ảnh gốc", "SHA-256 of the original photo")}>{e.sha256.slice(0, 16)}…</code>
                      </figcaption>
                    </figure>
                  ))}
                </div>
                <p className="dos-src">{f.field_evidence[0].caveat}</p>
              </section>
            )}

            {f.track_record && (
              <section>
                <h2>{t("Độ tin cậy của chính TerraTwin", "TerraTwin's own track record")}</h2>
                <p className="dos-note">{f.track_record.headline ?? t("Không lấy được lúc phát hành.", "Not available at issuance.")}</p>
              </section>
            )}
            </>}

            {!isLot && <section>
              <h2>{t("Nguồn dữ liệu", "Data sources")}</h2>
              <ul className="dos-bullets">{(f.sources ?? []).map((s) => <li key={s}>{s}</li>)}</ul>
              {(f.missing?.length ?? 0) > 0 && (
                <p className="dos-miss">{t("Thiếu lúc phát hành:", "Missing at issuance:")} {f.missing.map((k: string) => ({
                  land_use: t("loại đất", "land cover"),
                  passport: t("địa hình + lịch sử thời tiết 10 năm", "terrain + 10-year weather history"),
                  water_history_radar: t("lịch sử nước radar (chưa đọc xong lúc phát hành)", "radar water history (not read yet at issuance)"),
                  terrain: t("địa hình", "terrain"),
                  history_10y: t("mười năm hiểm hoạ (ERA5)", "ten-year hazard history (ERA5)"),
                } as Record<string, string>)[k] ?? k).join(", ")}</p>
              )}
              <p className="dos-disclaimer">{f.disclaimer}</p>
            </section>}

            {d.transparency && (
              <section>
                <h2>{t("Sổ minh bạch (RFC 6962)", "Transparency log (RFC 6962)")}</h2>
                <p className="dos-src">{t(
                  `Hồ sơ này là lá #${d.transparency.seq} của cây Merkle gồm ${d.transparency.tree_size} hồ sơ; đầu cây đã ký lúc ${fmtTime(d.transparency.head.timestamp)}. Mỗi ngày một tác vụ độc lập trên GitHub lưu đầu cây và kiểm cây chỉ được thêm, không bị sửa (nhánh transparency-log).`,
                  `This dossier is leaf #${d.transparency.seq} of a Merkle tree of ${d.transparency.tree_size} dossiers; tree head signed at ${fmtTime(d.transparency.head.timestamp)}. Every day an independent GitHub job stores the tree head and checks the tree is append-only (branch transparency-log).`)}</p>
                <p className="dos-src"><code className="eu-hash">{d.transparency.root_hash}</code></p>
                {d.anchor && <AnchorLine a={d.anchor} t={t} />}
                <p className="dos-src">{t("Tự kiểm mọi thứ trên trang này mà không cần tin máy chủ: ", "Check everything on this page without trusting the server: ")}
                  <code>python verify_dossier.py {d.id}</code>{" "}
                  (<a href={`${REPO}/blob/main/ops/verify_dossier.py`} target="_blank" rel="noreferrer">{t("tải script độc lập", "get the standalone script")}</a>
                  {" · "}<a href={`${REPO}/blob/main/backend/data/schema/terratwin-document-1.schema.json`} target="_blank" rel="noreferrer">{t("lược đồ JSON của tệp hồ sơ", "JSON Schema of the dossier file")}</a>)</p>
              </section>
            )}

            <section className="dos-proof">
              <h2>{t("Bằng chứng kỹ thuật", "Technical proof")}</h2>
              <dl>
                <dt>{t("Mã băm nội dung (SHA-256)", "Content hash (SHA-256)")}</dt><dd><code>{d.proof.facts_hash}</code></dd>
                <dt>{t("Mục sổ đăng ký", "Registry entry")}</dt><dd><code>{d.proof.entry_hash}</code></dd>
                <dt>{t("Nối vào mục trước", "Links to previous entry")}</dt><dd><code>{d.proof.prev_hash}</code></dd>
                <dt>{t("Chữ ký", "Signature")} ({d.proof.algorithm}, {t("khoá", "key")} {d.proof.key_id})</dt><dd><code>{d.proof.signature}</code></dd>
              </dl>
              <p className="dos-src">
                {t("Tự kiểm không cần tin máy chủ: tải ", "Verify without trusting the server: download ")}
                <a href={`${process.env.NEXT_PUBLIC_API ?? "http://localhost:8000"}/api/dossiers/keys`} target="_blank" rel="noreferrer">{t("khoá công khai", "the public key")}</a>
                {t(" và ", " and ")}
                <a href={`${process.env.NEXT_PUBLIC_API ?? "http://localhost:8000"}/api/dossiers/log`} target="_blank" rel="noreferrer">{t("sổ đăng ký công khai", "the public registry")}</a>
                {t(" (chỉ mã băm, không nội dung hay toạ độ của ai), kiểm chữ ký Ed25519 trên entry_hash và từng mắt xích prev_hash.",
                   " (hashes only — nobody's content or coordinates), then check the Ed25519 signature over entry_hash and every prev_hash link.")}
              </p>
            </section>

            <section className="dos-noprint dos-check">
              <h2>{t("Kiểm một tệp hồ sơ ai đó gửi bạn", "Check a dossier file someone sent you")}</h2>
              <label className="dos-file">
                <input id="dossier-file" type="file" accept="application/json,.json" onChange={(e) => checkFile(e.target.files?.[0])} />
                <span>{t("Chọn tệp .json đã tải từ TerraTwin", "Choose a .json file downloaded from TerraTwin")}</span>
              </label>
              {fileErr && <p className="dos-miss">{fileErr}</p>}
              {fileCheck && <p className={`dos-verify-inline ${fileCheck.valid ? "ok" : "bad"}`}>{fileCheck.valid ? "✓" : "✗"} {fileCheck.message}</p>}
            </section>
          </article>
        )}
      </main>
      </div>
    </AppShell>
  );
}
