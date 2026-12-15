// DuckDB-WASM cho Phòng dữ liệu (/du-lieu, 14/12/2026) — chép bản "eh" (WebAssembly exception handling: Chrome 95+, Firefox 100+,
// Safari 15.2+) vào public/duckdb/ sau mỗi lần cài, cùng cách copy-ort.mjs: tự host bộ máy (không mở CDN
// chung; chỉ phần mở rộng parquet/json tải từ extensions.duckdb.org khi cần), luôn khớp đúng phiên bản đã cài. ~34 MB thô, nén khi truyền; chỉ tải khi người dùng mở /du-lieu.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "node_modules", "@duckdb", "duckdb-wasm", "dist");
const dst = join(root, "public", "duckdb");
mkdirSync(dst, { recursive: true });
for (const f of ["duckdb-eh.wasm", "duckdb-browser-eh.worker.js"]) copyFileSync(join(src, f), join(dst, f));
console.log("@duckdb/duckdb-wasm → public/duckdb/");
