// Lỗ hổng 4/12/2026: hồ sơ GIẢ tự ký bằng khoá lạ (nhét khoá đó vào tệp) từng được báo "hợp lệ" khi kiểm offline.
// Nay chữ ký tự khớp vẫn đúng về toán học, nhưng dòng "khoá ký là của TerraTwin" phải TRƯỢT.
import assert from "node:assert/strict";
import { didKeyToB64, verifyDossierOffline } from "../lib/verify.ts";

const enc = new TextEncoder();
const hex = async (s) => Buffer.from(await crypto.subtle.digest("SHA-256", enc.encode(s))).toString("hex");
const kp = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
const pub = Buffer.from(await crypto.subtle.exportKey("raw", kp.publicKey)).toString("base64");
const facts = { location: { lat: 16.46, lon: 107.59 }, note: "hồ sơ giả" };
const facts_canonical = JSON.stringify(facts);
const facts_hash = await hex(facts_canonical);
const doc = { id: "giamaogiamao", seq: 7, issued_at: "2026-12-04T00:00:00Z", facts, facts_canonical,
  proof: { schema: "terratwin.dossier/1", facts_hash, prev_hash: "0".repeat(64), entry_hash: "", algorithm: "Ed25519",
           key_id: "keygia", public_key_b64: pub, signature: "" } };
doc.proof.entry_hash = await hex(`${doc.proof.schema}|${doc.seq}|${doc.id}|${doc.issued_at}|${facts_hash}|${doc.proof.prev_hash}`);
doc.proof.signature = Buffer.from(await crypto.subtle.sign({ name: "Ed25519" }, kp.privateKey, enc.encode(doc.proof.entry_hash))).toString("base64");
const t = (vi) => vi;
const trusted = new Map([["RL0qmx6zajrdWMl33Z8Z4B1I1GnxYVfWUQYA/W1Ov4E=", "cce532040f1ccd9a"]]);
const lines = await verifyDossierOffline(doc, t, trusted);
const by = Object.fromEntries(lines.map((l) => [l.id, l.ok]));
assert.equal(by.content, true); assert.equal(by.entry, true); assert.equal(by.signature, true);     // tự khớp — đúng toán học
assert.equal(by.signer, false, "khoá lạ phải bị bắt");                                               // nhưng KHÔNG phải khoá TerraTwin
const ok = await verifyDossierOffline(doc, t, new Map([[pub, "khoa-that"]]));
assert.equal(ok.find((l) => l.id === "signer").ok, true);
assert.equal(didKeyToB64("did:key:z6MkrJVnaZkeFzdQyMZu1cgjg7k1pZZ6pvBQ7XJPt4swbTQ2")?.length, 44);
console.log("OK — hồ sơ giả tự ký bằng khoá lạ: chữ ký tự khớp nhưng bị bắt ở 'khoá ký là của TerraTwin'.");
