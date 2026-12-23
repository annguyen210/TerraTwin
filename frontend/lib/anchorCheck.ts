/**
 * KIỂM DẤU NEO BITCOIN NGAY TRONG TRÌNH DUYỆT (/kiem, 23/12/2026).
 *
 * Trang hồ sơ /h/… đã hiện "Đã neo vào Bitcoin" — nhưng đó là lời MÁY CHỦ TerraTwin nói. Ở /kiem, người kiểm không phải tin
 * máy chủ: gốc cây lấy THẲNG từ nhánh `transparency-log` công khai trên GitHub (không qua TerraTwin), đường kiểm toán Merkle
 * từ hồ sơ tới gốc đó kiểm bằng mã băm tính trong trình duyệt, tệp đầu cây được băm lại so với mã băm đã neo. Máy chủ TerraTwin
 * chỉ cung cấp ĐƯỜNG kiểm toán (một dãy mã băm) — sai một mã là đường không dẫn tới gốc trên GitHub.
 *
 * Còn lại một bước không làm được trong trình duyệt: đọc tệp .ots và đối chiếu khối Bitcoin. Bước đó dùng công cụ độc lập
 * (opentimestamps.org hoặc `ots verify`) — trang đưa đúng hai tệp cần tải.
 */
import type { CheckLine, DossierFile } from "./verify";

/** Hàm băm / Merkle của lib/verify.ts — truyền vào (không import giá trị) để bài kiểm node chạy được tệp này không qua bundler. */
export type VerifyFns = {
  leafHash: (data: Uint8Array) => Promise<Uint8Array>;
  sha256Hex: (data: string) => Promise<string>;
  verifyInclusion: (leafHex: string, index: number, size: number, proofHex: string[], rootHex: string) => Promise<boolean>;
};

export const TLOG_RAW = "https://raw.githubusercontent.com/annguyen210/TerraTwin/transparency-log";

export type AnchorEntry = {
  tree_size: number; root_hash: string; status: string; file?: string; ots?: string; digest_sha256?: string;
  bitcoin_height?: number | null; bitcoin_time?: string | null; submitted_at?: string | null;
};
export type ServerAnchor = { status: string; tree_size?: number; proof?: string[] } | null | undefined;

export type AnchorResult = {
  state: "confirmed" | "pending" | "not_yet" | "bad" | "unavailable";
  lines: CheckLine[];
  entry?: AnchorEntry;
  sthUrl?: string; otsUrl?: string;
};

type Fetch = (url: string) => Promise<{ ok: boolean; text: () => Promise<string> }>;
type T = (vi: string, en: string) => string;

const hex = (b: Uint8Array) => Array.from(b).map((x) => x.toString(16).padStart(2, "0")).join("");
const fromHex = (h: string) => new Uint8Array((h.match(/../g) ?? []).map((x) => parseInt(x, 16)));

/**
 * @param doc     tệp hồ sơ đã qua kiểm offline (mục sổ toàn vẹn — seq và entry_hash đáng tin)
 * @param server  phần `anchor` máy chủ TerraTwin trả cho hồ sơ này (chỉ dùng tree_size + proof)
 */
export async function checkAnchor(doc: DossierFile, server: ServerAnchor, t: T, v: VerifyFns, fetchFn: Fetch = fetch): Promise<AnchorResult> {
  if (!server || server.status === "unavailable") {
    return { state: "unavailable", lines: [{ id: "anchor-info", ok: null, label: t("Chưa đọc được trạng thái neo Bitcoin — thử lại sau.", "Could not read the Bitcoin anchor status — try again later.") }] };
  }
  if (server.status === "not_yet") {
    return { state: "not_yet", lines: [{ id: "anchor-info", ok: null, label: t(
      "Hồ sơ phát hành sau lần neo Bitcoin gần nhất — lượt neo hằng ngày tới (06:17 giờ Việt Nam) sẽ bao gồm nó.",
      "Issued after the latest Bitcoin anchor — the next daily run (23:17 UTC) will include it.") }] };
  }
  if (!server.tree_size || !server.proof) {
    return { state: "bad", lines: [{ id: "anchor-path", ok: false, label: t("Máy chủ không trả đường kiểm toán tới gốc đã neo.", "The server returned no audit path to the anchored root.") }] };
  }

  let index: { anchors?: AnchorEntry[] } | AnchorEntry[];
  try {
    const r = await fetchFn(`${TLOG_RAW}/anchors.json`);
    if (!r.ok) throw new Error();
    index = JSON.parse(await r.text());
  } catch {
    return { state: "unavailable", lines: [{ id: "anchor-info", ok: null, label: t("Không đọc được mục lục neo trên GitHub — kiểm lại khi có mạng.", "Could not read the anchor index on GitHub — retry when online.") }] };
  }
  const list = Array.isArray(index) ? index : index.anchors ?? [];
  const entry = list.find((a) => Number(a.tree_size) === server.tree_size);
  const lines: CheckLine[] = [];
  if (!entry || !entry.file) {
    lines.push({ id: "anchor-gh", ok: false, label: t(`GitHub KHÔNG có lần neo cây ${server.tree_size} hồ sơ mà máy chủ nói tới.`,
      `GitHub has NO anchor for the ${server.tree_size}-dossier tree the server refers to.`) });
    return { state: "bad", lines };
  }
  const sthUrl = `${TLOG_RAW}/${entry.file}`;
  const otsUrl = entry.ots ? `${TLOG_RAW}/${entry.ots}` : undefined;

  // 1 — tệp đầu cây trên GitHub: băm lại phải ra đúng mã băm đã gửi neo, và ghi đúng gốc cây
  let sth: string | null = null;
  try { const r = await fetchFn(sthUrl); if (r.ok) sth = await r.text(); } catch { /* sth = null: không đọc được */ }
  // Không đọc được tệp hoặc mục lục không ghi mã băm đã neo → CHƯA KIỂM ĐƯỢC, không phải "bị sửa" (rà mã PR #119)
  if (sth === null || !entry.digest_sha256) {
    lines.push({ id: "anchor-info", ok: null, label: sth === null
      ? t("Không tải được tệp đầu cây trên GitHub — kiểm lại khi có mạng.", "Could not download the tree-head file from GitHub — retry when online.")
      : t("Mục lục neo không ghi mã băm đã gửi neo — chưa đối chiếu được tệp đầu cây.", "The anchor index lists no anchored digest — the tree-head file cannot be compared.") });
    return { state: "unavailable", lines, entry, sthUrl, otsUrl };
  }
  const [, size, root] = sth.split("|");
  const digestOk = (await v.sha256Hex(sth)) === entry.digest_sha256;
  const sthOk = digestOk && Number(size) === server.tree_size && root === entry.root_hash;
  lines.push({ id: "anchor-gh", ok: sthOk, label: sthOk
    ? t(`Gốc cây ${server.tree_size} hồ sơ lấy từ GitHub (không qua máy chủ TerraTwin); tệp đầu cây băm lại khớp mã băm đã neo`,
        `Root of the ${server.tree_size}-dossier tree fetched from GitHub (not via TerraTwin's server); the tree-head file re-hashes to the anchored digest`)
    : t("Tệp đầu cây trên GitHub KHÔNG khớp mục lục neo — đừng tin dấu neo này", "The tree-head file on GitHub does NOT match the anchor index — do not trust this anchor") });
  if (!sthOk) return { state: "bad", lines, entry, sthUrl, otsUrl };

  // 2 — hồ sơ nằm trong gốc đó: lá tính từ entry_hash CỦA TỆP (không lấy lá máy chủ gửi), đường máy chủ đưa phải dẫn tới gốc GitHub
  const leaf = hex(await v.leafHash(fromHex(doc.proof.entry_hash)));
  const inc = await v.verifyInclusion(leaf, doc.seq - 1, server.tree_size, server.proof, root);
  lines.push({ id: "anchor-path", ok: inc, label: inc
    ? t(`Hồ sơ #${doc.seq} nằm trong gốc cây đã neo (đường kiểm toán Merkle ${server.proof.length} mã băm, kiểm trong trình duyệt)`,
        `Dossier #${doc.seq} is inside the anchored root (Merkle audit path of ${server.proof.length} hashes, checked in your browser)`)
    : t("Đường kiểm toán KHÔNG dẫn từ hồ sơ này tới gốc đã neo — hồ sơ không thuộc cây đã neo", "The audit path does NOT lead from this dossier to the anchored root — the dossier is not in the anchored tree") });
  if (!inc) return { state: "bad", lines, entry, sthUrl, otsUrl };

  // 3 — khối Bitcoin (theo mục lục trên GitHub; tệp .ots kiểm độc lập ở opentimestamps.org)
  // Số khối lấy từ MỤC LỤC trên GitHub — trình duyệt chưa tự kiểm bằng chứng .ots với chuỗi Bitcoin (rà mã PR #119), nên câu
  // nói rõ "theo mục lục" và chỉ đường kiểm độc lập; không khẳng định thay cho phép kiểm đó.
  if (entry.status === "confirmed" && entry.bitcoin_height) {
    lines.push({ id: "anchor-btc-info", ok: null, label: t(
      `Theo mục lục neo trên GitHub, gốc này đã vào khối Bitcoin #${entry.bitcoin_height.toLocaleString("vi-VN")}${entry.bitcoin_time ? ` (${new Date(entry.bitcoin_time).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })})` : ""}. Phần khối Bitcoin trình duyệt chưa tự kiểm — tải hai tệp bên dưới lên opentimestamps.org để kiểm độc lập; khớp thì từ khối đó không ai, kể cả TerraTwin, lùi ngày hồ sơ này được.`,
      `According to the anchor index on GitHub, this root went into Bitcoin block #${entry.bitcoin_height}${entry.bitcoin_time ? ` (${new Date(entry.bitcoin_time).toUTCString()})` : ""}. Your browser has not checked the Bitcoin part itself — upload the two files below to opentimestamps.org to verify independently; if they match, nobody, TerraTwin included, can backdate this dossier past that block.`) });
    return { state: "confirmed", lines, entry, sthUrl, otsUrl };
  }
  lines.push({ id: "anchor-btc-info", ok: null, label: t("Gốc đã gửi lên OpenTimestamps, đang chờ Bitcoin xác nhận (thường vài giờ).",
    "The root was sent to OpenTimestamps and awaits Bitcoin confirmation (usually a few hours).") });
  return { state: "pending", lines, entry, sthUrl, otsUrl };
}
