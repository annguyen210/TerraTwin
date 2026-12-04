// Bộ kiểm W3C VC trong trình duyệt (lib/verify.ts → verifyVc, jcs) phải khớp bộ ví dụ B.3 của đặc tả vc-di-eddsa (eddsa-jcs-2022).
import assert from "node:assert/strict";
import { jcs, verifyVc } from "../lib/verify.ts";

const ctx = ["https://www.w3.org/ns/credentials/v2", "https://www.w3.org/ns/credentials/examples/v2"];
const unsigned = {
  "@context": ctx, id: "urn:uuid:58172aac-d8ba-11ed-83dd-0b3aef56cc33", type: ["VerifiableCredential", "AlumniCredential"],
  name: "Alumni Credential", description: "A minimum viable example of an Alumni Credential.",
  issuer: "https://vc.example/issuers/5678", validFrom: "2023-01-01T00:00:00Z",
  credentialSubject: { id: "did:example:abcdefgh", alumniOf: "The School of Examples" },
};
assert.equal(jcs(unsigned), '{"@context":["https://www.w3.org/ns/credentials/v2","https://www.w3.org/ns/credentials/examples/v2"],"credentialSubject":{"alumniOf":"The School of Examples","id":"did:example:abcdefgh"},"description":"A minimum viable example of an Alumni Credential.","id":"urn:uuid:58172aac-d8ba-11ed-83dd-0b3aef56cc33","issuer":"https://vc.example/issuers/5678","name":"Alumni Credential","type":["VerifiableCredential","AlumniCredential"],"validFrom":"2023-01-01T00:00:00Z"}');
const did = "did:key:z6MkrJVnaZkeFzdQyMZu1cgjg7k1pZZ6pvBQ7XJPt4swbTQ2";
const signed = { ...unsigned, proof: {
  type: "DataIntegrityProof", cryptosuite: "eddsa-jcs-2022", created: "2023-02-24T23:36:38Z",
  verificationMethod: `${did}#z6MkrJVnaZkeFzdQyMZu1cgjg7k1pZZ6pvBQ7XJPt4swbTQ2`, proofPurpose: "assertionMethod", "@context": ctx,
  proofValue: "z2HnFSSPPBzR36zdDgK8PbEHeXbR56YF24jwMpt3R1eHXQzJDMWS93FCzpvJpwTWd3GAVFuUfjoJdcnTMuVor51aX" } };
const ok = await verifyVc(signed);
if (ok.valid === null) { console.log("BỎ QUA — Node này chưa có Ed25519 trong WebCrypto"); process.exit(0); }
assert.equal(ok.valid, true, JSON.stringify(ok));
assert.equal(ok.signer, did);
const bad = await verifyVc({ ...signed, credentialSubject: { ...signed.credentialSubject, alumniOf: "The School of Exampless" } });
assert.equal(bad.valid, false);
assert.equal(jcs({ b: 1.5, a: [100, 1e-7, 1e21, 0.000001] }), '{"a":[100,1e-7,1e+21,0.000001],"b":1.5}');
console.log("OK — kiểm W3C VC trong trình duyệt khớp bộ ví dụ B.3 của W3C (eddsa-jcs-2022); sửa 1 chữ → hỏng.");
