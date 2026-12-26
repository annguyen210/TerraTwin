"use client";

/**
 * KIỂM OFFLINE — thả tệp hồ sơ (.json tải từ /h/<mã>) hoặc bằng chứng thuộc lô hàng vào
 * đây: trình duyệt TỰ kiểm bằng WebCrypto, không gửi tệp đi đâu, không cần máy chủ
 * TerraTwin còn sống. Đây là thứ cho nhà nhập khẩu EU, ngân hàng, kiểm toán viên.
 */

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Bot, Bitcoin, FileCheck2, Link2, Lock, QrCode, ShieldCheck, Upload } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { BASE, getDossierAnchor } from "@/lib/api";
import { checkAnchor, type AnchorResult } from "@/lib/anchorCheck";
import { useLang } from "@/lib/i18n";
import { didKeyToB64, leafHash, sha256Hex, verifyDossierOffline, verifyInclusion, verifyVc, type CheckLine, type DossierFile } from "@/lib/verify";
import { knownKeys, refreshKeys } from "@/lib/trustedKeys";

type Result = { kind: "dossier" | "lot_proof"; title: string; lines: CheckLine[]; summary?: string };

export default function OfflineVerify() {
  const { t } = useLang();
  const [dragOver, setDragOver] = useState(false);
  const [fileName, setFileName] = useState<string | null>(null);
  const [res, setRes] = useState<Result | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [cert, setCert] = useState<DossierFile | null>(null);
  // Dấu neo Bitcoin kiểm độc lập (cần mạng): gốc lấy từ GitHub, đường Merkle kiểm trong trình duyệt (lib/anchorCheck.ts)
  const [lastDoc, setLastDoc] = useState<DossierFile | null>(null);
  const [anchorRes, setAnchorRes] = useState<AnchorResult | "busy" | null>(null);
  const anchorRun = useRef(0);          // tệp mới / lượt mới → kết quả về muộn của lượt cũ bị bỏ (rà mã PR #119)
  async function runAnchor(d: DossierFile) {
    const run = ++anchorRun.current;
    setAnchorRes("busy");
    try {
      const srv = await getDossierAnchor(d.id);
      const out = await checkAnchor(d, srv.anchor, t, { leafHash, sha256Hex, verifyInclusion });
      if (run === anchorRun.current) setAnchorRes(out);
    } catch {
      if (run !== anchorRun.current) return;
      setAnchorRes({ state: "unavailable", lines: [{ id: "anchor-info", ok: null,
        label: t("Không hỏi được máy chủ TerraTwin (mất mạng hoặc máy chủ đang thức dậy) — bấm kiểm lại sau ít phút.",
                 "Could not reach TerraTwin's server (offline or waking up) — retry in a minute.") }] });
    }
  }
  // Kiểm A–Z 24/11/2026: trang đầu hứa "Kiểm một hồ sơ — mã, QR hoặc tệp JSON" mà trang này chỉ nhận tệp. Dán mã hoặc
  // đường link (kể cả link đọc từ QR bằng camera điện thoại) → mở trang hồ sơ, giữ nguyên phần sau dấu # nếu có.
  const [code, setCode] = useState("");
  const [codeErr, setCodeErr] = useState<string | null>(null);
  // Lúc trang mở mà có mạng: tải danh sách khoá ký của TerraTwin (kể cả khoá mới) và nhớ trên máy — sau đó tắt mạng vẫn
  // đối chiếu được "khoá ký là của TerraTwin" (lib/trustedKeys.ts). Lỗi mạng: dùng danh sách ghim sẵn.
  useEffect(() => { refreshKeys().catch(() => {}); }, []);
  function openCode() {
    const raw = code.trim();
    const m = raw.match(/\/h\/([A-Za-z0-9_-]{6,40})(\/the)?([?#].*)?$/) ?? raw.match(/^([A-Za-z0-9_-]{6,40})$/);
    if (!m) {
      setCodeErr(t("Không đọc được mã — dán mã hồ sơ (12 ký tự) hoặc cả đường link /h/…", "Can't read that — paste the dossier code (12 characters) or the whole /h/… link"));
      return;
    }
    setCodeErr(null);
    window.location.href = `/h/${m[1]}${m[3] ?? ""}`;
  }

  async function onFile(f: File | undefined) {
    setErr(null); setRes(null); setAnchorRes(null); setLastDoc(null); anchorRun.current++;
    if (!f) return;
    let doc: Record<string, unknown>;
    try { doc = JSON.parse(await f.text()); } catch { setErr(t("Tệp không phải JSON hợp lệ.", "The file is not valid JSON.")); return; }
    // 4/12/2026 — hồ sơ dạng W3C Verifiable Credential 2.0 (eddsa-jcs-2022): kiểm chữ ký ngay trong trình duyệt.
    const vproof = doc.proof as { cryptosuite?: string } | undefined;
    if (doc["@context"] && vproof?.cryptosuite === "eddsa-jcs-2022") {
      const v = await verifyVc(doc);
      const why: Record<string, string> = {
        "no-proof": t("không có bằng chứng eddsa-jcs-2022", "no eddsa-jcs-2022 proof"), purpose: t("mục đích bằng chứng sai", "wrong proof purpose"),
        context: t("@context của bằng chứng không khớp tài liệu", "proof @context does not match the document"),
        did: t("người ký không phải did:key Ed25519", "signer is not an Ed25519 did:key"), encoding: t("mã hoá base58 hỏng", "broken base58 encoding"),
        signature: t("chữ ký KHÔNG khớp nội dung — tệp đã bị sửa hoặc không phải bản gốc", "signature does NOT match the content — the file was edited or is not the original"),
        "no-ed25519": t("trình duyệt này chưa hỗ trợ Ed25519 (cần Chrome 137+, Firefox 129+, Safari 17+)", "this browser lacks Ed25519 (need Chrome 137+, Firefox 129+, Safari 17+)"),
      };
      const lines: CheckLine[] = [
        // Dấu ✓/✗ do giao diện tự thêm theo `ok` — nhãn không lặp lại.
        { id: "vc-sig", ok: v.valid, label: v.valid ? t("Chữ ký W3C Verifiable Credential (eddsa-jcs-2022) hợp lệ", "Valid W3C Verifiable Credential signature (eddsa-jcs-2022)")
            : (why[v.reason] ?? v.reason) },
        ...(v.signer ? (() => {
          const kid = knownKeys().get(didKeyToB64(v.signer!) ?? "");
          return [{ id: "vc-signer", ok: !!kid, label: kid
            ? t(`Người ký là khoá công khai của TerraTwin (${kid})`, `The signer is TerraTwin's public key (${kid})`)
            : t(`Người ký ${v.signer.slice(0, 24)}… KHÔNG có trong danh sách khoá của TerraTwin — tệp có thể là giả mạo, dù chữ ký tự khớp`,
                `Signer ${v.signer.slice(0, 24)}… is NOT in TerraTwin's key list — the file may be forged, even though its signature self-matches`) }];
        })() : []),
        ...(v.dossierId ? [{ id: "vc-link-info", ok: null, label: t(`Mở /h/${v.dossierId} để xem hồ sơ gốc trong sổ minh bạch`, `Open /h/${v.dossierId} for the original in the transparency log`) }] : []),
      ];
      setRes({ kind: "dossier", lines, title: t(`Hồ sơ dạng W3C VC · ${v.dossierId ?? "—"}`, `W3C VC dossier · ${v.dossierId ?? "—"}`) });
      return;
    }
    if (doc.proof && doc.facts) {
      const d = doc as unknown as DossierFile;
      const lines = await verifyDossierOffline(d, t, knownKeys());
      // Dấu neo chỉ có nghĩa khi MỌI phép kiểm offline đạt (nội dung khớp mã băm, mục sổ, chữ ký, khoá của TerraTwin) — neo chứng
      // minh entry_hash có từ trước, mà entry_hash chỉ phủ nội dung khi dòng "nội dung" đạt (rà mã PR #119). Không tự gọi máy
      // chủ: trang hứa kiểm offline — người dùng bấm nút mới hỏi (và máy chủ không đếm là một lượt xem hồ sơ).
      if (lines.every((l) => l.ok === true || l.id.endsWith("-info"))) setLastDoc(d);
      const facts = d.facts as { kind?: string; plot?: { ref?: string }; lot?: { ref?: string } };
      if (facts.kind === "lot_certificate") setCert(d);
      setRes({ kind: "dossier", lines,
        title: facts.kind === "eudr_plot" ? t(`Hồ sơ vườn EUDR · ${facts.plot?.ref ?? d.id}`, `EUDR plot dossier · ${facts.plot?.ref ?? d.id}`)
          : facts.kind === "lot_certificate" ? t(`Chứng thư lô hàng · ${facts.lot?.ref || d.id}`, `Lot certificate · ${facts.lot?.ref || d.id}`)
            : t(`Hồ sơ đất số · ${d.id}`, `Land dossier · ${d.id}`) });
      return;
    }
    if (doc.leaf_data && doc.proof && doc.root) {
      const p = doc as unknown as { leaf_data: string; leaf: { dossier_id: string; entry_hash: string; kg: number };
                                     leaf_index: number; tree_size: number; root: string; proof: string[]; lot_certificate: string };
      const lines: CheckLine[] = [];
      let parsed: { dossier_id?: string; entry_hash?: string; kg?: number } = {};
      try { parsed = JSON.parse(p.leaf_data); } catch { /* sai định dạng */ }
      const fieldsOk = parsed.dossier_id === p.leaf.dossier_id && parsed.entry_hash === p.leaf.entry_hash && Number(parsed.kg) === Number(p.leaf.kg);
      lines.push({ id: "leaf", ok: fieldsOk, label: fieldsOk ? t("Lá khớp mã hồ sơ, mã mục sổ và số kg ghi trong bằng chứng", "Leaf matches the dossier ID, entry hash and kg in the proof")
        : t("Lá KHÔNG khớp các trường ghi trong bằng chứng", "Leaf does NOT match the fields in the proof") });
      const lh = Array.from(await leafHash(new TextEncoder().encode(p.leaf_data))).map((b) => b.toString(16).padStart(2, "0")).join("");
      const inc = await verifyInclusion(lh, p.leaf_index, p.tree_size, p.proof, p.root);
      lines.push({ id: "path", ok: inc, label: inc ? t(`Đường kiểm toán Merkle hợp lệ: lá #${p.leaf_index + 1}/${p.tree_size} dẫn đúng tới gốc ${p.root.slice(0, 16)}… (${p.proof.length} mã băm)`,
        `Merkle audit path valid: leaf #${p.leaf_index + 1}/${p.tree_size} leads to root ${p.root.slice(0, 16)}… (${p.proof.length} hashes)`)
        : t("Đường kiểm toán Merkle SAI", "Merkle audit path INVALID") });
      if (cert) {
        const root = (cert.facts as { merkle?: { root?: string } }).merkle?.root;
        lines.push({ id: "cert", ok: root === p.root, label: root === p.root
          ? t("Gốc khớp chứng thư lô hàng đã ký (tệp chứng thư đã kiểm ở trên)", "Root matches the signed lot certificate (checked above)")
          : t("Gốc KHÁC gốc trong chứng thư lô hàng đã thả", "Root DIFFERS from the dropped lot certificate") });
      } else {
        lines.push({ id: "cert", ok: null, label: t("Thả thêm tệp chứng thư lô hàng (.json) để đối chiếu gốc với nội dung đã ký.",
          "Also drop the lot certificate (.json) to compare the root with the signed content.") });
      }
      setRes({ kind: "lot_proof", title: t(`Bằng chứng thuộc lô · vườn ${p.leaf.dossier_id} · ${p.leaf.kg} kg`, `Lot inclusion proof · plot ${p.leaf.dossier_id} · ${p.leaf.kg} kg`), lines });
      return;
    }
    setErr(t("Không nhận ra tệp: cần tệp hồ sơ TerraTwin hoặc bằng chứng thuộc lô.", "Unrecognised file: need a TerraTwin dossier or a lot inclusion proof."));
  }

  const allOk = res?.lines.filter((l) => !l.id.endsWith("-info")).every((l) => l.ok === true);   // dòng "-info" chỉ là lời dẫn
  return (
    <AppShell>
      <main className="bat-wrap eu-wrap tt-reveal">
        <div>
          <p className="eu-eyebrow">{t("Kiểm offline · không cần tin máy chủ", "Offline check · no need to trust the server")}</p>
          <h1>{t("Kiểm hồ sơ ngay trong trình duyệt", "Verify a dossier in your browser")}</h1>
          <p className="doc-lede">{t(
            "Thả tệp .json của hồ sơ — trình duyệt tự kiểm chữ ký và sổ Merkle. Tệp không rời máy, tắt mạng vẫn kiểm được.",
            "Drop the dossier .json — your browser checks the signature and Merkle log. The file stays on your device; works offline.")}</p>
        </div>
        <PageImage name="kiem-tue-tinh" />
        {/* v1.41.0 (26/12/2026) — chủ dự án: khung chọn/thả tệp và dán link "quá nghiệp dư". Hai ô cạnh nhau: vùng thả tệp lớn có
            viền chạy + biểu tượng khiên quay quỹ đạo, ô dán mã/link có biểu tượng đầu ô và nút liền khối. Giữ #verify-file, .eu-drop. */}
        <section className="kv-hub" aria-label={t("Kiểm một hồ sơ", "Verify a dossier")}>
          <label className={`eu-drop has-btn kv-drop${dragOver ? " over" : ""}${fileName ? " has-file" : ""}`}
                 onDragOver={(e) => { e.preventDefault(); setDragOver(true); }} onDragLeave={() => setDragOver(false)}
                 onDrop={(e) => { e.preventDefault(); setDragOver(false); const f = e.dataTransfer.files?.[0]; if (f) { setFileName(f.name); onFile(f); } }}>
            <span className="kv-orb" aria-hidden="true">
              <span className="kv-orb-ring" /><span className="kv-orb-ring r2" />
              {fileName ? <FileCheck2 size={30} strokeWidth={1.7} /> : <Upload size={30} strokeWidth={1.7} />}
            </span>
            <b className="kv-drop-t">{dragOver ? t("Thả tệp vào đây", "Drop it here") : t("Kéo thả tệp hồ sơ .json", "Drag & drop the dossier .json")}</b>
            <span className="kv-drop-s">{t("hoặc", "or")} <span className="kv-drop-btn">{t("chọn tệp trên máy", "browse your device")}</span></span>
            <span className="kv-types" aria-label={t("Loại tệp nhận", "Accepted files")}>
              {[t("Hồ sơ vườn", "Plot dossier"), t("Hồ sơ đất số", "Land dossier"), t("Chứng thư lô", "Lot certificate"), t("Bằng chứng thuộc lô", "Inclusion proof")].map((x) => <i key={x}>{x}</i>)}
            </span>
            {fileName && <span className="kv-file"><FileCheck2 size={15} aria-hidden="true" /> {fileName}</span>}
            <span className="kv-local"><Lock size={13} aria-hidden="true" /> {t("Tệp không rời máy · kiểm được khi tắt mạng", "File never leaves your device · works offline")}</span>
            <input id="verify-file" type="file" accept="application/json,.json"
                   onChange={(e) => { const f = e.target.files?.[0]; setFileName(f?.name ?? null); onFile(f); }} />
          </label>

          <div className="kv-or" aria-hidden="true"><span>{t("hoặc", "or")}</span></div>

          <form className="kv-code kv-paste" onSubmit={(e) => { e.preventDefault(); openCode(); }}>
            <span className="kv-paste-ic" aria-hidden="true"><QrCode size={26} strokeWidth={1.7} /></span>
            <b className="kv-drop-t">{t("Dán mã hoặc đường link hồ sơ", "Paste a dossier code or link")}</b>
            <label htmlFor="verify-code" className="kv-paste-s">{t("Quét mã QR trên hồ sơ bằng camera điện thoại, rồi dán link vào đây.",
              "Scan the QR on the dossier with your phone camera, then paste the link here.")}</label>
            <div className="kv-row kv-field">
              <Link2 size={17} aria-hidden="true" className="kv-field-ic" />
              <input id="verify-code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" spellCheck={false}
                     placeholder={t("vd. 7KQ2M9XW4TJA hoặc …/h/7KQ2M9XW4TJA", "e.g. 7KQ2M9XW4TJA or …/h/7KQ2M9XW4TJA")} />
              <button type="submit" className="bat-btn" disabled={!code.trim()}>{t("Mở hồ sơ", "Open")} <ArrowRight size={16} aria-hidden="true" /></button>
            </div>
            {codeErr && <p className="bat-err">{codeErr}</p>}
            <ul className="kv-trust">
              <li><ShieldCheck size={15} aria-hidden="true" /> {t("Chữ ký Ed25519", "Ed25519 signature")}</li>
              <li><Bitcoin size={15} aria-hidden="true" /> {t("Neo Bitcoin", "Bitcoin anchor")}</li>
              <li><FileCheck2 size={15} aria-hidden="true" /> {t("Sổ Merkle công khai", "Public Merkle log")}</li>
            </ul>
          </form>
        </section>
        {err && <p className="bat-err" role="alert">{err}</p>}
        {res && (
          <section className={`bat-card eu-verify kv-result ${allOk ? "ok" : "bad"}`}>
            <h2>{allOk ? <ShieldCheck size={18} aria-hidden="true" className="ui-ic" /> : <FileCheck2 size={18} aria-hidden="true" className="ui-ic" />} {res.title}</h2>
            <ul className="eu-checks">
              {res.lines.map((l, i) => <li key={l.id} style={{ animationDelay: `${i * 0.08}s` }} className={l.id.endsWith("-info") ? "info" : l.ok === true ? "ok" : l.ok === false ? "bad" : "unk"}><span className="kv-ck" aria-hidden="true">{l.id.endsWith("-info") ? "→" : l.ok === true ? "✓" : l.ok === false ? "✗" : "?"}</span>{" "}<span>{l.label}</span></li>)}
            </ul>
            <p className="eu-src">{allOk
              ? t("Mọi phép kiểm đạt, chạy hoàn toàn trong trình duyệt. Còn một bước nên làm khi có mạng: so mã khoá với danh sách khoá công khai của TerraTwin.",
                  "Every check passed, entirely in your browser. One step to do when online: compare the key ID with TerraTwin's public key list.")
              : t("Có phép kiểm không đạt hoặc chưa kiểm được — đừng dựa vào nội dung khi chưa làm rõ.",
                  "Some checks failed or could not run — don't rely on the content until resolved.")}</p>
          </section>
        )}
        {res?.kind === "dossier" && lastDoc && (
          <section className="bat-card kv-anchor" aria-live="polite">
            <h2><Bitcoin size={18} aria-hidden="true" className="ui-ic" /> {t("Dấu thời gian Bitcoin — kiểm độc lập", "Bitcoin timestamp — independent check")}</h2>
            <p className="doc-note">{t("Hồ sơ đã tồn tại trước một khối Bitcoin — không ai lùi ngày được, kể cả TerraTwin. Kiểm thẳng với GitHub trong trình duyệt. Cần mạng.",
              "The dossier existed before a Bitcoin block — nobody can backdate it, TerraTwin included. Checked against GitHub in your browser. Needs a connection.")}</p>
            {anchorRes === "busy" ? <p className="doc-note" role="status">{t("Đang đối chiếu với GitHub…", "Checking against GitHub…")}</p>
              : anchorRes ? (
                <>
                  <ul className="eu-checks">
                    {anchorRes.lines.map((l) => <li key={l.id} className={l.id.endsWith("-info") ? "info" : l.ok === true ? "ok" : l.ok === false ? "bad" : "unk"}>{l.id.endsWith("-info") ? "→" : l.ok === true ? "✓" : l.ok === false ? "✗" : "?"} {l.label}</li>)}
                  </ul>
                  {anchorRes.sthUrl && (
                    <p className="eu-src">
                      <a href={anchorRes.sthUrl} target="_blank" rel="noreferrer">{t("tệp đầu cây (.txt)", "tree-head file (.txt)")}</a>
                      {anchorRes.otsUrl && <> · <a href={anchorRes.otsUrl} target="_blank" rel="noreferrer">{t("bằng chứng OpenTimestamps (.ots)", "OpenTimestamps proof (.ots)")}</a></>}
                      {" · "}<a href="https://opentimestamps.org" target="_blank" rel="noreferrer">{t("tự kiểm khối Bitcoin tại opentimestamps.org", "check the Bitcoin block yourself at opentimestamps.org")}</a>
                    </p>
                  )}
                  {anchorRes.state === "unavailable" && <button type="button" className="bat-btn ghost" onClick={() => runAnchor(lastDoc)}>{t("Kiểm lại", "Retry")}</button>}
                </>
              ) : <button type="button" className="bat-btn" onClick={() => runAnchor(lastDoc)}>{t("Kiểm dấu neo Bitcoin", "Check the Bitcoin anchor")}</button>}
          </section>
        )}
        <section className="bat-card">
          <h2>{t("Kiểm thế nào", "How it checks")}</h2>
          {/* 30/11/2026: lời thường trước; công thức băm cho người kiểm kỹ thuật gập lại bên dưới. */}
          <ul className="eu-reasons kv-plain">
            <li>{t("Nội dung KHÔNG bị sửa — dù chỉ một chữ hay một con số.", "The content has NOT been edited — not even one letter or number.")}</li>
            <li>{t("Hồ sơ nằm đúng chỗ trong sổ công khai của TerraTwin, nối với hồ sơ trước nó — không ai lén chèn hay rút ra được.",
                   "The dossier sits in its place in TerraTwin's public log, chained to the one before — nobody can slip one in or pull one out.")}</li>
            <li>{t("Chữ ký số đúng là của TerraTwin — không làm giả được.", "The digital signature really is TerraTwin's — it can't be forged.")}</li>
          </ul>
          <details className="kv-tech">
            <summary>{t("Chi tiết kỹ thuật (cho người kiểm độc lập)", "Technical details (for independent auditors)")}</summary>
          <ul className="eu-reasons">
            <li>{t("Nội dung: SHA-256 của đúng chuỗi đã băm lúc phát hành phải bằng facts_hash.", "Content: SHA-256 of the exact string hashed at issuance must equal facts_hash.")}</li>
            <li>{t("Mục sổ: SHA-256(lược đồ | số thứ tự | mã | thời điểm | facts_hash | prev_hash) phải bằng entry_hash; prev_hash nối vào hồ sơ trước.", "Registry entry: SHA-256(schema | seq | ID | time | facts_hash | prev_hash) must equal entry_hash; prev_hash links to the previous dossier.")}</li>
            <li>{t("Chữ ký: Ed25519 trên entry_hash bằng khoá công khai kèm tệp — và khoá đó PHẢI nằm trong danh sách khoá của TerraTwin (ghim sẵn trong trang + /api/dossiers/keys); khoá lạ = có thể giả mạo dù chữ ký tự khớp.", "Signature: Ed25519 over entry_hash with the public key in the file — and that key MUST be in TerraTwin's key list (pinned in the page + /api/dossiers/keys); an unknown key = possibly forged even if the signature self-matches.")}</li>
            <li>{t("Bằng chứng thuộc lô: băm lá (tiền tố 0x00), đi theo đường kiểm toán (tiền tố 0x01) tới gốc Merkle — RFC 6962/9162.", "Lot inclusion: hash the leaf (0x00 prefix), follow the audit path (0x01 prefix) to the Merkle root — RFC 6962/9162.")}</li>
          </ul>
          </details>
        </section>
        {/* 2/12/2026: máy chủ MCP (backend/app/routes_mcp.py) — trợ lý AI của ngân hàng/bên mua tự kiểm, không cần viết mã. */}
        <section className="bat-card kv-mcp">
          <h2><Bot size={18} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Cho trợ lý AI của bạn tự kiểm", "Let your AI assistant check")}</h2>
          <p className="muted">
            {t("Thêm địa chỉ dưới đây làm máy chủ MCP trong trợ lý AI (ChatGPT, Gemini, Copilot…) — trợ lý tự tra hồ sơ, kiểm tệp, đối chiếu tin rao. Chỉ đọc, không cần tài khoản.",
               "Add the address below as an MCP server in your AI assistant (ChatGPT, Gemini, Copilot…) — it looks up dossiers, verifies files, checks listings. Read-only, no account.")}
          </p>
          <code className="kv-mcp-url">{`${BASE.replace(/\/$/, "")}/mcp`}</code>
          <p className="muted kv-mcp-note">
            {t("Bốn công cụ: get_dossier · verify_dossier_document · check_listing · water_history. Chuẩn MCP 2025-06-18 (HTTP, không phiên). Hạn mức như trang web.",
               "Four tools: get_dossier · verify_dossier_document · check_listing · water_history. MCP 2025-06-18 (HTTP, stateless). Same rate limits as the website.")}
          </p>
        </section>
      </main>
    </AppShell>
  );
}
