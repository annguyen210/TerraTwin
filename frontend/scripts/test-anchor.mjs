// /kiem — kiểm dấu neo Bitcoin độc lập (lib/anchorCheck.ts, 23/12/2026). Cây RFC 6962 3 lá dựng tay; GitHub và máy chủ giả.
// Phải ĐẠT khi tệp đầu cây + đường kiểm toán đúng; phải TRƯỢT khi GitHub bị sửa, đường sai, hay GitHub không có lần neo đó.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { checkAnchor as check, TLOG_RAW } from "../lib/anchorCheck.ts";
import { leafHash, sha256Hex, verifyInclusion } from "../lib/verify.ts";
const checkAnchor = (d, s, t, f) => check(d, s, t, { leafHash, sha256Hex, verifyInclusion }, f);

const sha = (...parts) => createHash("sha256").update(Buffer.concat(parts.map((p) => Buffer.from(p)))).digest();
const leaf = (entryHex) => sha([0], Buffer.from(entryHex, "hex"));
const node = (l, r) => sha([1], l, r);

const entries = ["a1", "b2", "c3"].map((s) => createHash("sha256").update(s).digest("hex"));
const [L0, L1, L2] = entries.map(leaf);
const root = node(node(L0, L1), L2).toString("hex");
const doc = { id: "hosothu00001", seq: 3, issued_at: "2026-12-20T00:00:00Z", facts: {},
  proof: { schema: "terratwin.dossier/1", facts_hash: "", prev_hash: "", entry_hash: entries[2], algorithm: "Ed25519", key_id: "k", signature: "" } };
const server = { status: "confirmed", tree_size: 3, proof: [node(L0, L1).toString("hex")] };

function gh(sthText, entryOver = {}) {
  const sthDigest = createHash("sha256").update(sthText).digest("hex");
  const index = { anchors: [{ tree_size: 3, root_hash: root, status: "confirmed", file: "sth/3.txt", ots: "sth/3.txt.ots",
    digest_sha256: sthDigest, bitcoin_height: 981106, bitcoin_time: "2026-12-21T21:48:21Z", ...entryOver }] };
  const files = { [`${TLOG_RAW}/anchors.json`]: JSON.stringify(index), [`${TLOG_RAW}/sth/3.txt`]: sthText };
  return async (url) => (url in files ? { ok: true, text: async () => files[url] } : { ok: false, text: async () => "" });
}
const t = (vi) => vi;
const sth = `terratwin.sth/1|3|${root}|2026-12-21T15:02:10Z`;

// 1 — đúng hết → đã neo, có số khối
let r = await checkAnchor(doc, server, t, gh(sth));
assert.equal(r.state, "confirmed", JSON.stringify(r.lines));
assert.equal(r.lines.find((l) => l.id === "anchor-gh").ok, true);
assert.equal(r.lines.find((l) => l.id === "anchor-path").ok, true);
assert.match(r.lines.find((l) => l.id === "anchor-btc-info").label, /981/);

// 2 — tệp đầu cây trên GitHub bị sửa gốc nhưng mục lục vẫn ghi mã băm cũ → trượt ngay bước GitHub
const forged = sth.replace(root, "f".repeat(64));
const ghForged = async (url) => (url.endsWith("sth/3.txt") ? { ok: true, text: async () => forged } : gh(sth)(url));
r = await checkAnchor(doc, server, t, ghForged);
assert.equal(r.state, "bad");
assert.equal(r.lines.find((l) => l.id === "anchor-gh").ok, false);

// 3 — máy chủ đưa đường kiểm toán sai → hồ sơ không thuộc gốc đã neo
r = await checkAnchor(doc, { ...server, proof: [L0.toString("hex")] }, t, gh(sth));
assert.equal(r.state, "bad");
assert.equal(r.lines.find((l) => l.id === "anchor-path").ok, false);

// 4 — hồ sơ KHÁC (entry_hash khác) với cùng đường → trượt (lá tính từ tệp, không lấy lá máy chủ gửi)
r = await checkAnchor({ ...doc, proof: { ...doc.proof, entry_hash: entries[0] } }, server, t, gh(sth));
assert.equal(r.lines.find((l) => l.id === "anchor-path").ok, false);

// 5 — GitHub không có lần neo cây cỡ đó → trượt
r = await checkAnchor(doc, { ...server, tree_size: 9 }, t, gh(sth));
assert.equal(r.state, "bad");

// 6 — chưa tới lượt neo / đang chờ khối
r = await checkAnchor(doc, { status: "not_yet" }, t, gh(sth));
assert.equal(r.state, "not_yet");
r = await checkAnchor(doc, server, t, gh(sth, { status: "pending", bitcoin_height: null }));
assert.equal(r.state, "pending");

// 7 — mạng hỏng khi tải tệp đầu cây → "chưa kiểm được", KHÔNG báo là bị sửa (rà mã PR #119)
const ghNoSth = async (url) => (url.endsWith("sth/3.txt") ? { ok: false, text: async () => "" } : gh(sth)(url));
r = await checkAnchor(doc, server, t, ghNoSth);
assert.equal(r.state, "unavailable");
assert.ok(!r.lines.some((l) => l.ok === false));

// 8 — mục lục không ghi mã băm đã neo → không được báo "băm lại khớp"
r = await checkAnchor(doc, server, t, gh(sth, { digest_sha256: undefined }));
assert.equal(r.state, "unavailable");
assert.ok(!r.lines.some((l) => l.ok === true));

// 9 — câu về khối Bitcoin nói rõ là THEO MỤC LỤC, chưa tự kiểm .ots
r = await checkAnchor(doc, server, t, gh(sth));
assert.match(r.lines.find((l) => l.id === "anchor-btc-info").label, /Theo mục lục/);

console.log("OK — dấu neo Bitcoin: gốc từ GitHub + đường Merkle trong trình duyệt; sửa GitHub, đường sai, hồ sơ khác, thiếu lần neo đều trượt; mạng hỏng / thiếu mã băm = chưa kiểm được.");
