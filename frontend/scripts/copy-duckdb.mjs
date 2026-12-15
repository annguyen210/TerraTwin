// DuckDB-WASM cho Phòng dữ liệu (/du-lieu, 14/12/2026) — chép bản "eh" (WebAssembly exception handling: Chrome 95+, Firefox 100+,
// Safari 15.2+) vào public/duckdb/ sau mỗi lần cài, cùng cách copy-ort.mjs: tự host, luôn khớp đúng phiên bản đã cài. ~34 MB thô,
// nén khi truyền; chỉ tải khi người dùng mở /du-lieu.
//
// Bản wasm KHÔNG nhúng sẵn Parquet / JSON — DuckDB tải phần mở rộng lúc chạy. Thử trên bản xem trước 15/12/2026: tải thẳng từ
// extensions.duckdb.org trong trình duyệt hỏng ("Failed to load … parquet.duckdb_extension.wasm") → tự host luôn 2 tệp đó ở
// public/duckdb/ext/<phiên bản DuckDB>/wasm_eh/ (đúng cấu trúc kho phần mở rộng), trang trỏ custom_extension_repository về đây.
// Tệp tải lúc cài và KIỂM SHA-256 ghim dưới đây (tệp đã ký của DuckDB) — lệch mã băm là không chép, không dùng tệp lạ.
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "node_modules", "@duckdb", "duckdb-wasm", "dist");
const dst = join(root, "public", "duckdb");
mkdirSync(dst, { recursive: true });
for (const f of ["duckdb-eh.wasm", "duckdb-browser-eh.worker.js"]) copyFileSync(join(src, f), join(dst, f));
console.log("@duckdb/duckdb-wasm → public/duckdb/");

// @duckdb/duckdb-wasm 1.32.0 = DuckDB v1.4.3 (đổi gói thì đổi cả hai dòng dưới + mã băm; bài kiểm test_phong_du_lieu.py ghim)
export const DUCKDB_CORE = "v1.4.3";
const EXT = {
  parquet: "22765c8f7dc741cda2b571a66ac7bb355295d7d69a6c37e5315b265672984f55",
  json: "b997276c8e15cc3ebdeda340d73d15dc1c4f4755ad281280451cb0a2f79302e9",
};
const extDir = join(dst, "ext", DUCKDB_CORE, "wasm_eh");
mkdirSync(extDir, { recursive: true });
const sha = (buf) => createHash("sha256").update(buf).digest("hex");
for (const [name, want] of Object.entries(EXT)) {
  const file = join(extDir, `${name}.duckdb_extension.wasm`);
  if (existsSync(file) && sha(readFileSync(file)) === want) continue;
  try {
    const r = await fetch(`https://extensions.duckdb.org/${DUCKDB_CORE}/wasm_eh/${name}.duckdb_extension.wasm`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const buf = Buffer.from(await r.arrayBuffer());
    if (sha(buf) !== want) throw new Error("SHA-256 lệch — không dùng");
    writeFileSync(file, buf);
    console.log(`DuckDB ${name} extension → public/duckdb/ext/${DUCKDB_CORE}/wasm_eh/`);
  } catch (e) {
    // không làm hỏng cài đặt (máy không có mạng vẫn build được); Phòng dữ liệu sẽ báo lỗi rõ ở bảng cần phần mở rộng
    console.warn(`! Không tải được phần mở rộng DuckDB ${name}: ${e.message}`);
  }
}
