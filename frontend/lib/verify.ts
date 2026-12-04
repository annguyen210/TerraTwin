/**
 * KIỂM CHỨNG NGAY TRONG TRÌNH DUYỆT — không gọi máy chủ TerraTwin.
 *
 * Người nhận hồ sơ (nhà nhập khẩu EU, ngân hàng) không cần tin máy chủ: trình duyệt tự
 *   1. băm lại `facts_canonical` (đúng chuỗi đã băm lúc phát hành — không dựng lại JSON,
 *      vì JavaScript viết số khác Python: 4 / 4.0) và so với facts_hash,
 *   2. dựng lại entry_message từ các trường và băm → entry_hash,
 *   3. kiểm chữ ký Ed25519 trên entry_hash bằng WebCrypto,
 *   4. kiểm bằng chứng Merkle (RFC 9162 §2.1.3.2) cho chứng thư lô hàng / sổ minh bạch.
 */

const enc = new TextEncoder();

/** Bản ArrayBuffer riêng — WebCrypto (TS 5.7+) không nhận Uint8Array trên SharedArrayBuffer. */
function ab(u: Uint8Array): ArrayBuffer {
  return u.buffer.slice(u.byteOffset, u.byteOffset + u.byteLength) as ArrayBuffer;
}

function toHex(buf: ArrayBuffer): string {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function fromHex(h: string): Uint8Array {
  const out = new Uint8Array(h.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(h.slice(2 * i, 2 * i + 2), 16);
  return out;
}

function fromB64(b: string): Uint8Array {
  const s = atob(b);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

export async function sha256Hex(data: string | Uint8Array): Promise<string> {
  const bytes = typeof data === "string" ? enc.encode(data) : data;
  return toHex(await crypto.subtle.digest("SHA-256", ab(bytes)));
}

async function sha256(bytes: Uint8Array): Promise<Uint8Array> {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", ab(bytes)));
}

function concat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}

/** true/false — hoặc null khi trình duyệt chưa hỗ trợ Ed25519 trong WebCrypto. */
export async function verifyEd25519(pubB64: string, sigB64: string, message: string): Promise<boolean | null> {
  try {
    const key = await crypto.subtle.importKey("raw", ab(fromB64(pubB64)), { name: "Ed25519" }, false, ["verify"]);
    return await crypto.subtle.verify({ name: "Ed25519" }, key, ab(fromB64(sigB64)), ab(enc.encode(message)));
  } catch (e) {
    const name = (e as DOMException)?.name;
    if (name === "NotSupportedError" || name === "SyntaxError" || name === "TypeError") return null;
    return false;
  }
}

export async function leafHash(data: Uint8Array): Promise<Uint8Array> {
  return sha256(concat(new Uint8Array([0]), data));
}

async function nodeHash(l: Uint8Array, r: Uint8Array): Promise<Uint8Array> {
  return sha256(concat(new Uint8Array([1]), l, r));
}

function eq(a: Uint8Array, b: Uint8Array) {
  return a.length === b.length && a.every((v, i) => v === b[i]);
}

/** RFC 9162 §2.1.3.2 — đường kiểm toán từ lá tới gốc. */
export async function verifyInclusion(leafHex: string, index: number, size: number, proofHex: string[], rootHex: string): Promise<boolean> {
  if (index < 0 || index >= size) return false;
  let fn = index, sn = size - 1;
  let r = fromHex(leafHex);
  for (const ph of proofHex) {
    const p = fromHex(ph);
    if (sn === 0) return false;
    if (fn & 1 || fn === sn) {
      r = await nodeHash(p, r);
      if (!(fn & 1)) {
        do { fn >>= 1; sn >>= 1; } while (!(fn & 1) && fn !== 0);
      }
    } else {
      r = await nodeHash(r, p);
    }
    fn >>= 1; sn >>= 1;
  }
  return sn === 0 && eq(r, fromHex(rootHex));
}

export type CheckLine = { id: string; ok: boolean | null; label: string };

export type DossierFile = {
  id: string; seq: number; issued_at: string; facts: Record<string, unknown>; facts_canonical?: string;
  proof: { schema: string; facts_hash: string; prev_hash: string; entry_hash: string; algorithm: string;
           key_id: string; signature: string; public_key_b64?: string | null; entry_message?: string };
};

/** Kiểm một tệp hồ sơ hoàn toàn offline. */
export async function verifyDossierOffline(doc: DossierFile, t: (vi: string, en: string) => string,
                                          trusted?: Map<string, string>): Promise<CheckLine[]> {
  const out: CheckLine[] = [];
  const p = doc.proof;
  if (!doc.facts_canonical) {
    out.push({ id: "content", ok: null, label: t("Tệp không có facts_canonical (tải lại từ TerraTwin bản mới) — chưa kiểm được nội dung offline.",
      "File has no facts_canonical (re-download from TerraTwin) — content can't be checked offline.") });
  } else {
    const h = await sha256Hex(doc.facts_canonical);
    let same = false;
    try { same = JSON.stringify(JSON.parse(doc.facts_canonical)) === JSON.stringify(doc.facts); } catch { same = false; }
    out.push({ id: "content", ok: h === p.facts_hash && same, label: h === p.facts_hash && same
      ? t("Nội dung khớp mã băm SHA-256 lúc phát hành", "Content matches its issuance SHA-256 hash")
      : t("Nội dung ĐÃ BỊ SỬA so với lúc phát hành", "Content was ALTERED since issuance") });
  }
  const msg = `${p.schema}|${doc.seq}|${doc.id}|${doc.issued_at}|${p.facts_hash}|${p.prev_hash}`;
  const eh = await sha256Hex(msg);
  out.push({ id: "entry", ok: eh === p.entry_hash, label: eh === p.entry_hash
    ? t("Mục sổ đăng ký (số thứ tự, mã, thời điểm, mắt xích) toàn vẹn", "Registry entry (seq, ID, time, chain link) intact")
    : t("Mục sổ đăng ký bị sửa", "Registry entry altered") });
  // Lời diễn giải không thuộc phần ký; tệp tải từ TerraTwin KHÔNG có nó. Có trong tệp nghĩa là ai đó đã thêm vào —
  // offline không dựng lại được nên KHÔNG hiển thị, chỉ cảnh báo (kiểm trực tuyến sẽ dựng lại và so từng câu).
  const extra = Object.keys(doc as unknown as Record<string, unknown>).filter((k) => !["id", "seq", "issued_at", "facts", "facts_canonical", "proof"].includes(k));
  if (extra.length) {
    out.push({ id: "extra", ok: null, label: t(`Tệp có thêm trường KHÔNG thuộc bản đã ký (${extra.join(", ")}) — đừng tin các trường này; chỉ số liệu trong phần đã ký là bằng chứng.`,
      `File carries fields NOT in the signed record (${extra.join(", ")}) — do not trust them; only the signed content is evidence.`) });
  }
  if (!p.public_key_b64) {
    out.push({ id: "signature", ok: null, label: t("Tệp không kèm khoá công khai — chưa kiểm chữ ký offline.", "No public key in the file — signature not checked offline.") });
  } else {
    const ok = await verifyEd25519(p.public_key_b64, p.signature, p.entry_hash);
    out.push({ id: "signature", ok, label: ok === null
      ? t("Trình duyệt này chưa hỗ trợ Ed25519 (cần Chrome 137+, Firefox 129+, Safari 17+).", "This browser lacks Ed25519 support (needs Chrome 137+, Firefox 129+, Safari 17+).")
      : ok ? t(`Chữ ký Ed25519 hợp lệ (khoá ${p.key_id})`, `Valid Ed25519 signature (key ${p.key_id})`)
        : t("Chữ ký KHÔNG hợp lệ", "Signature INVALID") });
    // 4/12/2026: chữ ký khớp MỘT khoá chưa đủ — khoá đó phải là khoá của TerraTwin (lib/trustedKeys.ts). Không có dòng này
    // thì ai cũng tự ký được hồ sơ giả bằng khoá của mình và trang vẫn báo hợp lệ.
    if (trusted) {
      const kid = trusted.get(p.public_key_b64);
      out.push({ id: "signer", ok: !!kid, label: kid
        ? t(`Khoá ký là khoá công khai của TerraTwin (${kid})`, `The signing key is TerraTwin's public key (${kid})`)
        : t("Khoá ký KHÔNG có trong danh sách khoá của TerraTwin — tệp có thể là giả mạo, dù chữ ký tự khớp",
            "The signing key is NOT in TerraTwin's key list — the file may be forged, even though its signature self-matches") });
    }
  }
  return out;
}

/* ───────────── W3C Verifiable Credential 2.0 — eddsa-jcs-2022 (4/12/2026) ─────────────
 * Kiểm tệp hồ sơ dạng VC (tải ở trang /h/… → "Tải dạng W3C VC") NGAY TRONG TRÌNH DUYỆT, không gọi máy chủ:
 * JCS (RFC 8785) → SHA-256(cấu hình bằng chứng) ‖ SHA-256(tài liệu) → Ed25519 với khoá lấy từ did:key.
 * Cùng thuật toán với backend/app/services/vc.py (đã tái tạo đúng từng byte bộ ví dụ B.3 của W3C). */
const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

function b58decode(s: string): Uint8Array {
  let n = 0n;
  for (const c of s) {
    const i = B58.indexOf(c);
    if (i < 0) throw new Error("base58 sai");
    n = n * 58n + BigInt(i);
  }
  const bytes: number[] = [];
  while (n > 0n) { bytes.unshift(Number(n % 256n)); n /= 256n; }
  for (const c of s) { if (c === "1") bytes.unshift(0); else break; }
  return new Uint8Array(bytes);
}

/** JSON Canonicalization Scheme: khoá sắp theo đơn vị mã UTF-16 (đúng phép sort mặc định của JS), số/chuỗi theo JSON.stringify. */
export function jcs(v: unknown): string {
  if (v === null || typeof v !== "object") return JSON.stringify(v);
  if (Array.isArray(v)) return "[" + v.map(jcs).join(",") + "]";
  const o = v as Record<string, unknown>;
  return "{" + Object.keys(o).filter((k) => o[k] !== undefined).sort().map((k) => JSON.stringify(k) + ":" + jcs(o[k])).join(",") + "}";
}

export type VcResult = { valid: boolean | null; reason: string; signer?: string; type?: string[]; dossierId?: string };

export async function verifyVc(doc: Record<string, unknown>): Promise<VcResult> {
  const proof = doc.proof as Record<string, unknown> | undefined;
  if (!proof || proof.type !== "DataIntegrityProof" || proof.cryptosuite !== "eddsa-jcs-2022")
    return { valid: false, reason: "no-proof" };
  if (proof.proofPurpose !== "assertionMethod") return { valid: false, reason: "purpose" };
  const opts: Record<string, unknown> = { ...proof };
  delete opts.proofValue;
  const ctx = opts["@context"] as unknown[] | undefined;
  const dctx = (doc["@context"] as unknown[] | undefined) ?? [];
  if (ctx && JSON.stringify(dctx.slice(0, ctx.length)) !== JSON.stringify(ctx)) return { valid: false, reason: "context" };
  const vm = String(opts.verificationMethod ?? "");
  if (!vm.startsWith("did:key:z")) return { valid: false, reason: "did" };
  let pub: Uint8Array, sig: Uint8Array;
  try {
    const raw = b58decode(vm.split("#")[0].slice("did:key:z".length));
    if (raw.length !== 34 || raw[0] !== 0xed || raw[1] !== 0x01) return { valid: false, reason: "did" };
    pub = raw.slice(2);
    sig = b58decode(String(proof.proofValue ?? "").replace(/^z/, ""));
  } catch { return { valid: false, reason: "encoding" }; }
  const body: Record<string, unknown> = { ...doc };
  delete body.proof;
  const data = concat(await sha256(enc.encode(jcs(opts))), await sha256(enc.encode(jcs(body))));
  const subj = doc.credentialSubject as { dossier?: { id?: string } } | undefined;
  const meta = { signer: vm.split("#")[0], type: doc.type as string[] | undefined, dossierId: subj?.dossier?.id };
  try {
    const key = await crypto.subtle.importKey("raw", ab(pub), { name: "Ed25519" }, false, ["verify"]);
    const ok = await crypto.subtle.verify({ name: "Ed25519" }, key, ab(sig), ab(data));
    return { valid: ok, reason: ok ? "ok" : "signature", ...meta };
  } catch (e) {
    const name = (e as DOMException)?.name;
    if (name === "NotSupportedError" || name === "SyntaxError" || name === "TypeError") return { valid: null, reason: "no-ed25519", ...meta };
    return { valid: false, reason: "signature", ...meta };
  }
}

/** did:key Ed25519 → khoá công khai base64 (để đối chiếu với danh sách khoá của TerraTwin). */
export function didKeyToB64(did: string): string | null {
  try {
    const raw = b58decode(did.split("#")[0].slice("did:key:z".length));
    if (raw.length !== 34 || raw[0] !== 0xed || raw[1] !== 0x01) return null;
    let s = "";
    for (const b of raw.slice(2)) s += String.fromCharCode(b);
    return btoa(s);
  } catch { return null; }
}
