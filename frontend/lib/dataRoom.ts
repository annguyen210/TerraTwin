/**
 * PHÒNG DỮ LIỆU (/du-lieu, v1.22.0 — đợt D của file full upgrade, 14/12/2026): DuckDB-WASM chạy NGAY TRONG TRÌNH DUYỆT.
 * Câu SQL không gửi về máy chủ. Bảng nạp từ nguồn thật đã công bố:
 *   diem_radar   — 1 098 điểm đã đo nước phủ bằng radar Sentinel-1 (tệp Parquet tĩnh /data/diem-radar-1098.parquet,
 *                  dựng bằng ops/build_radar_parquet.py từ kho đóng băng analog_v1, có SHA-256)
 *   so_lu        — sổ lũ công khai (OGC API – Features flood-reports)
 *   mo_hinh      — thẻ mô hình AI (kể cả mô hình trượt)
 *   cong_nghe    — bản đồ 413 công nghệ
 *   thua_cua_toi — thửa đã lưu của tài khoản (chỉ khi đăng nhập; dữ liệu chỉ nằm trong trình duyệt này)
 * Bản "eh" của DuckDB-WASM tự host ở /duckdb/ (scripts/copy-duckdb.mjs) — CSP không mở CDN.
 */
import type { AsyncDuckDB, AsyncDuckDBConnection } from "@duckdb/duckdb-wasm";
import { getFloodRegistry, getModelCards, getTechMap, getToken, listPlots } from "@/lib/api";

export type Duck = { db: AsyncDuckDB; conn: AsyncDuckDBConnection };

let ready: Promise<Duck> | null = null;

/** Mở DuckDB một lần cho cả trang (tải ~34 MB wasm — nén khi truyền — chỉ khi người dùng mở /du-lieu). */
export function openDuck(): Promise<Duck> {
  if (!ready) {
    ready = (async () => {
      const duckdb = await import("@duckdb/duckdb-wasm");
      const worker = new Worker("/duckdb/duckdb-browser-eh.worker.js");
      const db = new duckdb.AsyncDuckDB(new duckdb.VoidLogger(), worker);
      await db.instantiate(new URL("/duckdb/duckdb-eh.wasm", window.location.origin).href);
      // số nguyên lớn / thập phân / thời điểm → kiểu JS thường để hiện và xuất CSV (không ra BigInt, mảng Uint32)
      await db.open({ query: { castBigIntToDouble: true, castDecimalToDouble: true, castTimestampToDate: true } });
      const conn = await db.connect();
      // Parquet + JSON KHÔNG nhúng sẵn trong bản wasm. Thử bản xem trước 15/12/2026: tải thẳng từ extensions.duckdb.org hỏng,
      // và nạp 4 bảng song song làm hỏng cả phiên ("table index is out of bounds") → tự host 2 phần mở rộng đã ký ở
      // /duckdb/ext/ (scripts/copy-duckdb.mjs, kiểm SHA-256) và nạp TRƯỚC, lần lượt, một lần cho cả trang.
      await conn.query(`SET custom_extension_repository = '${window.location.origin}/duckdb/ext'`);
      for (const ext of ["parquet", "json"]) {
        await conn.query(`INSTALL ${ext}`);
        await conn.query(`LOAD ${ext}`);
      }
      return { db, conn };
    })().catch((e) => { ready = null; throw e; });
  }
  return ready;
}

export type TableInfo = { name: string; vi: string; en: string; rows: number; columns: { name: string; type: string; desc?: string }[] };
export type TableState = { name: string; vi: string; en: string; status: "loading" | "ok" | "skip" | "error"; note?: string; info?: TableInfo };

type ColDoc = Record<string, string>;
const SO_LU_DOC: ColDoc = { ngay_dang: "Ngày bài báo đăng", bao: "Tên báo", tinh: "Các tỉnh bài nêu (danh sách)", huyen: "Các huyện bài nêu (danh sách)",
  ngap_tu: "Ngày bắt đầu ngập bài nêu", ngap_den: "Ngày kết thúc ngập bài nêu", tom_tat: "Tóm tắt", duong_dan: "Đường dẫn bài gốc" };
const MO_HINH_DOC: ColDoc = { ma: "Mã thẻ", ten: "Tên mô hình / quy tắc", loai: "Loại", trang_thai: "accepted = đạt · rejected = trượt · khác = đang thử / tham chiếu",
  nhan_trang_thai: "Trạng thái như trên thẻ", nhiem_vu: "Bài toán", so_chi_so: "Số chỉ số đã chấm", so_chi_so_dat: "Số chỉ số qua ngưỡng ghi trước", ma_nguon: "Tệp mã" };
const CONG_NGHE_DOC: ColDoc = { phan: "Phần trong file đối chiếu", muc: "Mục", nhom: "Nhóm", cong_nghe: "Tên công nghệ",
  trang_thai: "used = đang dùng · platform = có sẵn trong nền tảng · plan = đã lên kế hoạch · no = không dùng", lo_trinh: "Khi nào cần (mục không dùng)", ghi_chu: "Dùng ở đâu / vì sao không" };
const THUA_DOC: ColDoc = { ma: "Mã thửa trong tài khoản (hai thửa trùng tên vẫn tách được)", ten: "Tên thửa", vi_do: "Vĩ độ", kinh_do: "Kinh độ", dien_tich_ha: "Diện tích (ha)", diem: "Điểm rà soát", hang: "Hạng", ngay_tao: "Ngày lưu" };

async function describe(conn: AsyncDuckDBConnection, name: string, vi: string, en: string, docs: ColDoc): Promise<TableInfo> {
  const cols = (await conn.query(`DESCRIBE ${name}`)).toArray().map((r) => r.toJSON() as { column_name: string; column_type: string });
  const n = Number((await conn.query(`SELECT count(*) AS n FROM ${name}`)).toArray()[0].toJSON().n);
  return { name, vi, en, rows: n, columns: cols.map((c) => ({ name: c.column_name, type: c.column_type, desc: docs[c.column_name] })) };
}

/** Nạp bảng từ mảng đối tượng qua JSON (DuckDB tự suy kiểu; danh sách → VARCHAR[]). */
async function fromRows(d: Duck, name: string, rows: Record<string, unknown>[], select = "*") {
  const file = `${name}.json`;
  await d.db.registerFileText(file, JSON.stringify(rows));
  await d.conn.query(`CREATE OR REPLACE TABLE ${name} AS SELECT ${select} FROM read_json_auto('${file}', maximum_object_size = 33554432)`);
}

export const TABLES: { name: string; vi: string; en: string }[] = [
  { name: "diem_radar", vi: "1 098 điểm đã đo nước phủ bằng radar Sentinel-1 (2017→2025)", en: "1,098 points with Sentinel-1 radar water readings (2017→2025)" },
  { name: "so_lu", vi: "Sổ lũ công khai — bài báo ghi ngập", en: "Public flood log — news reports of flooding" },
  { name: "mo_hinh", vi: "Thẻ mô hình AI — kể cả mô hình trượt", en: "AI model cards — failed ones included" },
  { name: "cong_nghe", vi: "Bản đồ 413 công nghệ", en: "Map of 413 technologies" },
  { name: "thua_cua_toi", vi: "Thửa đã lưu của bạn (chỉ trong trình duyệt này)", en: "Your saved plots (only in this browser)" },
];

/** Nạp từng bảng độc lập — một nguồn lỗi (máy chủ đang thức dậy) không giữ các bảng khác. */
export async function loadTable(d: Duck, name: string): Promise<TableInfo> {
  const meta = TABLES.find((x) => x.name === name)!;
  if (name === "diem_radar") {
    const [buf, man] = await Promise.all([
      fetch("/data/diem-radar-1098.parquet").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.arrayBuffer(); }),
      fetch("/data/diem-radar-1098.json").then((r) => r.json() as Promise<{ columns: { name: string; desc: string }[] }>),
    ]);
    await d.db.registerFileBuffer("diem-radar-1098.parquet", new Uint8Array(buf));
    await d.conn.query("CREATE OR REPLACE TABLE diem_radar AS SELECT * FROM read_parquet('diem-radar-1098.parquet')");
    return describe(d.conn, name, meta.vi, meta.en, Object.fromEntries(man.columns.map((c) => [c.name, c.desc])));
  }
  if (name === "so_lu") {
    const fc = await getFloodRegistry();
    const rows = (fc.features as { properties: Record<string, unknown> }[]).map(({ properties: p }) => ({
      ngay_dang: p.published ?? null, bao: p.publisher ?? null, tinh: p.provinces ?? [], huyen: p.districts ?? [],
      ngap_tu: p.flood_from ?? null, ngap_den: p.flood_to ?? null, tom_tat: p.summary_vi ?? null, duong_dan: p.url ?? null,
    }));
    await fromRows(d, name, rows, "* REPLACE (TRY_CAST(ngay_dang AS DATE) AS ngay_dang, TRY_CAST(ngap_tu AS DATE) AS ngap_tu, TRY_CAST(ngap_den AS DATE) AS ngap_den)");
    return describe(d.conn, name, meta.vi, meta.en, SO_LU_DOC);
  }
  if (name === "mo_hinh") {
    const { cards } = await getModelCards();
    await fromRows(d, name, cards.map((c) => ({
      ma: c.id, ten: c.name, loai: c.kind, trang_thai: c.status, nhan_trang_thai: c.status_label, nhiem_vu: c.task,
      so_chi_so: c.metrics.length, so_chi_so_dat: c.metrics.filter((m) => m.passed === true).length, ma_nguon: c.code,
    })));
    return describe(d.conn, name, meta.vi, meta.en, MO_HINH_DOC);
  }
  if (name === "cong_nghe") {
    const tm = await getTechMap();
    await fromRows(d, name, tm.items.map((i) => ({
      phan: i.part, muc: i.section, nhom: i.category, cong_nghe: i.item, trang_thai: i.status, lo_trinh: i.roadmap?.kind ?? null, ghi_chu: i.note,
    })));
    return describe(d.conn, name, meta.vi, meta.en, CONG_NGHE_DOC);
  }
  if (name === "thua_cua_toi") {
    if (!getToken()) throw new Error("login");
    const plots = await listPlots();
    if (!plots.length) {
      // tài khoản chưa lưu thửa: JSON rỗng thì DuckDB không suy được cột (rà mã PR #101) → tạo bảng rỗng đúng cột
      await d.conn.query(`CREATE OR REPLACE TABLE ${name} (ma INTEGER, ten VARCHAR, vi_do DOUBLE, kinh_do DOUBLE, dien_tich_ha DOUBLE,
        diem DOUBLE, hang VARCHAR, ngay_tao DATE)`);
    } else {
      await fromRows(d, name, plots.map((p) => ({
        ma: p.id, ten: p.name, vi_do: p.lat, kinh_do: p.lon, dien_tich_ha: p.area_ha, diem: p.score, hang: p.grade,
        ngay_tao: p.created_at?.slice(0, 10) ?? null,
      })), "* REPLACE (TRY_CAST(ngay_tao AS DATE) AS ngay_tao)");
    }
    return describe(d.conn, name, meta.vi, meta.en, THUA_DOC);
  }
  throw new Error(`bảng lạ: ${name}`);
}

/** Đăng xuất / đổi tài khoản: xoá bảng thửa của người trước khỏi DuckDB trong trình duyệt (rà mã PR #101). */
export async function dropMyPlots(d: Duck): Promise<void> {
  await d.conn.query("DROP TABLE IF EXISTS thua_cua_toi");
  try { await d.db.dropFile("thua_cua_toi.json"); } catch { /* chưa từng nạp */ }
}

/** Câu mẫu — chỉ dùng cột có thật; mỗi câu ghi bảng cần có. */
export const SAMPLES: { id: string; vi: string; en: string; needs: string[]; sql: string }[] = [
  { id: "tinh", needs: ["diem_radar"], vi: "Tỉnh nào radar thấy nước phủ nhiều nhất?", en: "Which provinces does radar see flooded most?",
    sql: `SELECT tinh_cu AS tinh,
       count(*) AS so_diem,
       sum(tung_co_nuoc::INT) AS diem_co_nuoc,
       round(100.0 * avg(tung_co_nuoc::INT), 1) AS ty_le_co_nuoc_pct
FROM diem_radar
GROUP BY 1
HAVING count(*) >= 10          -- bỏ tỉnh quá ít điểm
ORDER BY ty_le_co_nuoc_pct DESC
LIMIT 15` },
  { id: "caodo", needs: ["diem_radar"], vi: "Đất càng thấp càng hay ngập?", en: "Does lower land flood more?",
    sql: `SELECT CASE WHEN cao_do_m < 2   THEN '1. dưới 2 m'
            WHEN cao_do_m < 5   THEN '2. 2–5 m'
            WHEN cao_do_m < 20  THEN '3. 5–20 m'
            WHEN cao_do_m < 100 THEN '4. 20–100 m'
            ELSE '5. trên 100 m' END AS bac_cao_do,
       count(*) AS so_diem,
       round(100.0 * avg(tung_co_nuoc::INT), 1) AS ty_le_co_nuoc_pct,
       round(avg(so_dot_nuoc), 2) AS so_dot_tb
FROM diem_radar
GROUP BY 1
ORDER BY 1` },
  { id: "song", needs: ["diem_radar"], vi: "Gần sông có ngập hơn không?", en: "Is land near rivers flooded more?",
    sql: `SELECT CASE WHEN cach_song_km < 1 THEN '1. dưới 1 km'
            WHEN cach_song_km < 3 THEN '2. 1–3 km'
            WHEN cach_song_km < 10 THEN '3. 3–10 km'
            ELSE '4. từ 10 km' END AS cach_song,
       count(*) AS so_diem,
       round(100.0 * avg(tung_co_nuoc::INT), 1) AS ty_le_co_nuoc_pct
FROM diem_radar
GROUP BY 1
ORDER BY 1` },
  { id: "bao-nam", needs: ["so_lu"], vi: "Sổ lũ: số bài theo năm", en: "Flood log: articles per year",
    sql: `SELECT year(ngay_dang)::VARCHAR AS nam, count(*) AS so_bai
FROM so_lu
WHERE ngay_dang IS NOT NULL
GROUP BY 1
ORDER BY 1` },
  { id: "bao-tinh", needs: ["so_lu"], vi: "Sổ lũ: tỉnh được nêu nhiều nhất", en: "Flood log: most-mentioned provinces",
    sql: `SELECT tinh, count(*) AS so_bai
FROM (SELECT unnest(tinh) AS tinh FROM so_lu)
GROUP BY 1
ORDER BY so_bai DESC, tinh
LIMIT 15` },
  { id: "mo-hinh", needs: ["mo_hinh"], vi: "Mô hình: đạt, đang thử, trượt", en: "Models: passed, on trial, failed",
    sql: `SELECT CASE trang_thai WHEN 'accepted' THEN 'đạt'
                        WHEN 'rejected' THEN 'trượt, công bố'
                        ELSE 'đang thử / tham chiếu' END AS ket_qua,
       count(*) AS so_mo_hinh,
       string_agg(ten, ' · ' ORDER BY ten) AS ten
FROM mo_hinh
GROUP BY 1
ORDER BY so_mo_hinh DESC` },
  { id: "cong-nghe", needs: ["cong_nghe"], vi: "Công nghệ đang dùng theo phần", en: "Technologies in use by part",
    sql: `SELECT phan,
       count(*) FILTER (WHERE trang_thai = 'used') AS dang_dung,
       count(*) FILTER (WHERE trang_thai = 'platform') AS co_san,
       count(*) FILTER (WHERE trang_thai = 'no') AS khong_dung,
       count(*) AS tong
FROM cong_nghe
GROUP BY 1
ORDER BY 1` },
  { id: "thua-gan", needs: ["thua_cua_toi", "diem_radar"], vi: "Điểm radar gần nhất với từng thửa của tôi", en: "Nearest radar point to each of my plots",
    sql: `WITH cap AS (
  SELECT t.ma, t.ten, d.ma_diem, d.tinh_cu, d.so_dot_nuoc, d.cao_do_m,
         2 * 6371 * asin(sqrt(
           pow(sin(radians(d.vi_do - t.vi_do) / 2), 2) +
           cos(radians(t.vi_do)) * cos(radians(d.vi_do)) * pow(sin(radians(d.kinh_do - t.kinh_do) / 2), 2))) AS cach_km
  FROM thua_cua_toi t CROSS JOIN diem_radar d
)
SELECT ten, ma_diem, tinh_cu, round(cach_km, 1) AS cach_km, so_dot_nuoc, cao_do_m
FROM cap
QUALIFY row_number() OVER (PARTITION BY ma ORDER BY cach_km) = 1
ORDER BY cach_km` },
];

export type QueryResult = { columns: { name: string; type: string }[]; rows: Record<string, unknown>[]; ms: number };

export async function runSql(d: Duck, sql: string): Promise<QueryResult> {
  const t0 = performance.now();
  const res = await d.conn.query(sql);
  const ms = performance.now() - t0;
  const columns = res.schema.fields.map((f) => ({ name: f.name, type: String(f.type) }));
  // cột ngày của Arrow có thể về dạng số mili-giây → Date để hiện d/m/yyyy và xuất CSV yyyy-mm-dd
  const dateCols = columns.filter((c) => /^(Date|Timestamp)/.test(c.type)).map((c) => c.name);
  const rows = res.toArray().map((r) => {
    const o = r.toJSON() as Record<string, unknown>;
    for (const k of dateCols) if (typeof o[k] === "number" || typeof o[k] === "bigint") o[k] = new Date(Number(o[k]));
    return o;
  });
  return { columns, rows, ms };
}

/** Câu chỉ đọc một khối SELECT / WITH (bỏ dấu ; cuối) — dùng được cho COPY … TO Parquet. */
export function exportableSql(sql: string): string | null {
  const s = sql.trim().replace(/;\s*$/, "");
  if (s.includes(";")) return null;
  return /^(select|with|from|values|table)\b/i.test(s.replace(/^(--[^\n]*\n\s*)+/, "")) ? s : null;
}

/** Xuất kết quả ra Parquet ngay trong trình duyệt (COPY … TO, nén zstd). */
export async function toParquet(d: Duck, sql: string): Promise<Uint8Array> {
  const name = `ket-qua-${Date.now()}.parquet`;
  await d.conn.query(`COPY (${sql}) TO '${name}' (FORMAT PARQUET, COMPRESSION ZSTD)`);
  const buf = await d.db.copyFileToBuffer(name);
  await d.db.dropFile(name);
  return buf;
}

/** Giá trị → chữ hiện trong bảng / CSV (danh sách Arrow, ngày, số). */
export function cell(v: unknown, lang: string): string {
  if (v == null) return "";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN")
    : v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { maximumFractionDigits: 4 });
  if (typeof v === "boolean") return lang === "en" ? (v ? "yes" : "no") : (v ? "có" : "không");
  if (v instanceof Date) return lang === "en" ? v.toISOString().slice(0, 10) : `${v.getUTCDate()}/${v.getUTCMonth() + 1}/${v.getUTCFullYear()}`;
  if (typeof v === "object" && v && "toArray" in v && typeof (v as { toArray: unknown }).toArray === "function")
    return Array.from((v as { toArray: () => ArrayLike<unknown> }).toArray()).map((x) => cell(x, lang)).join(", ");
  return String(v);
}

/** CSV cho Excel (BOM UTF-8 để giữ dấu tiếng Việt; số dạng máy để tính tiếp được). */
export function toCsv(r: QueryResult): string {
  const esc = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  const raw = (v: unknown): string => {
    if (v == null) return "";
    if (v instanceof Date) return v.toISOString().slice(0, 10);
    if (typeof v === "object" && v && "toArray" in v) return Array.from((v as { toArray: () => ArrayLike<unknown> }).toArray()).map(raw).join("; ");
    return String(v);
  };
  return "﻿" + [r.columns.map((c) => esc(c.name)).join(","), ...r.rows.map((row) => r.columns.map((c) => esc(raw(row[c.name]))).join(","))].join("\n");
}
