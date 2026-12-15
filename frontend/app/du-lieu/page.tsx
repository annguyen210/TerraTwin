"use client";

/**
 * PHÒNG DỮ LIỆU (v1.22.0, 14/12/2026 — đợt D của file full upgrade): người dùng tự viết SQL trên dữ liệu thật của TerraTwin,
 * chạy bằng DuckDB-WASM ngay trong trình duyệt (câu truy vấn không về máy chủ), xem bảng + biểu đồ, tải CSV / Parquet.
 * Lõi ở lib/dataRoom.ts.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Database, Download, FileSpreadsheet, Play, Table2 } from "lucide-react";
import AppShell from "@/components/AppShell";
import { useLang } from "@/lib/i18n";
import { getToken } from "@/lib/api";
import { cell, dropMyPlots, exportableSql, loadTable, openDuck, runSql, SAMPLES, TABLES, toCsv, toParquet, type Duck, type QueryResult,
         type TableState } from "@/lib/dataRoom";

const SHOW = 500;   // số dòng hiện trên trang; CSV / Parquet xuất đủ

function download(data: BlobPart, name: string, type: string) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

const isNum = (type: string) => /^(Int|Uint|Float|Decimal)/.test(type);

export default function DataRoomPage() {
  const { t, lang } = useLang();
  const [duck, setDuck] = useState<Duck | null>(null);
  const [boot, setBoot] = useState<"loading" | "ok" | "error">("loading");
  const [bootErr, setBootErr] = useState("");
  const [tables, setTables] = useState<TableState[]>(TABLES.map((x) => ({ ...x, status: "loading" })));
  const [sql, setSql] = useState(SAMPLES[0].sql);
  const [res, setRes] = useState<QueryResult | null>(null);
  const [resSql, setResSql] = useState("");   // câu đã cho ra `res` — Parquet xuất ĐÚNG kết quả đang hiện, không phải câu đang gõ dở
  const [qErr, setQErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const ranFirst = useRef(false);
  const duckRef = useRef<Duck | null>(null);
  const resSqlRef = useRef("");
  resSqlRef.current = resSql;

  const setTable = (name: string, patch: Partial<TableState>) =>
    setTables((ts) => ts.map((x) => (x.name === name ? { ...x, ...patch } : x)));

  // Đăng nhập / đăng xuất / đổi tài khoản ngay trên trang (rà mã PR #101): bảng thửa phải theo đúng tài khoản đang đăng nhập —
  // đăng xuất thì XOÁ khỏi DuckDB (người sau dùng chung máy không truy vấn được thửa của người trước), đăng nhập thì nạp.
  useEffect(() => {
    const onAuth = async () => {
      const d = duckRef.current;
      if (!d) return;
      await dropMyPlots(d).catch(() => undefined);
      setRes((r) => (r && /thua_cua_toi/.test(resSqlRef.current) ? null : r));
      if (!getToken()) { setTable("thua_cua_toi", { status: "skip", note: "login", info: undefined }); return; }
      setTable("thua_cua_toi", { status: "loading", note: undefined, info: undefined });
      try { setTable("thua_cua_toi", { status: "ok", info: await loadTable(d, "thua_cua_toi") }); }
      catch (e) { setTable("thua_cua_toi", { status: "error", note: (e as Error).message }); }
    };
    window.addEventListener("tt-auth", onAuth);
    return () => window.removeEventListener("tt-auth", onAuth);
  }, []);

  useEffect(() => {
    let live = true;
    openDuck().then(async (d) => {
      if (!live) return;
      duckRef.current = d;
      setDuck(d); setBoot("ok");
      // LẦN LƯỢT, không song song: cùng một kết nối DuckDB — thử bản xem trước 15/12/2026, nạp song song làm hỏng cả phiên
      for (const tb of TABLES) {
        if (!live) return;
        try {
          const info = await loadTable(d, tb.name);
          if (live) setTable(tb.name, { status: "ok", info });
        } catch (e) {
          const msg = (e as Error).message;
          if (live) setTable(tb.name, msg === "login" ? { status: "skip", note: "login" } : { status: "error", note: msg });
        }
      }
    }).catch((e: Error) => { if (live) { setBoot("error"); setBootErr(e.message); } });
    return () => { live = false; };
  }, []);

  const run = useCallback(async (q?: string) => {
    if (!duck) return;
    const text = (q ?? sql).trim();
    if (!text) return;
    ranFirst.current = true;   // người dùng đã tự chạy → câu mẫu tự chạy không đè kết quả của họ (rà mã PR #101)
    setBusy(true); setQErr(null);
    try { const r = await runSql(duck, text); setRes(r); setResSql(text); }
    catch (e) { setRes(null); setResSql(""); setQErr((e as Error).message); }
    finally { setBusy(false); }
  }, [duck, sql]);

  // chạy câu mẫu đầu tiên ngay khi bảng radar sẵn sàng — người mở trang thấy kết quả thật, không phải ô trống
  const radarReady = tables.find((x) => x.name === "diem_radar")?.status === "ok";
  useEffect(() => {
    if (radarReady && duck && !ranFirst.current) run(SAMPLES[0].sql);
  }, [radarReady, duck, run]);

  const ready = (names: string[]) => names.every((n) => tables.find((x) => x.name === n)?.status === "ok");
  const pick = (s: (typeof SAMPLES)[number]) => { setSql(s.sql); run(s.sql); };

  const chart = useMemo(() => {
    if (!res || !res.rows.length || res.rows.length > 40) return null;
    const label = res.columns.find((c) => !isNum(c.type));
    const value = res.columns.find((c) => isNum(c.type));
    if (!label || !value) return null;
    const vals = res.rows.map((r) => Number(r[value.name] ?? 0));
    const max = Math.max(...vals.map(Math.abs), 1e-9);
    return { label: label.name, value: value.name, max, rows: res.rows.map((r, i) => ({ k: cell(r[label.name], lang), v: vals[i] })) };
  }, [res, lang]);

  const exportSql = res ? exportableSql(resSql) : null;
  const doParquet = async () => {
    if (!duck || !exportSql) return;
    setExporting(true);
    try { download(new Uint8Array(await toParquet(duck, exportSql)), "terratwin-ket-qua.parquet", "application/vnd.apache.parquet"); }
    catch (e) { setQErr((e as Error).message); }
    finally { setExporting(false); }
  };

  const status = (x: TableState) => x.status === "ok" ? t(`${cell(x.info!.rows, lang)} dòng`, `${cell(x.info!.rows, lang)} rows`)
    : x.status === "loading" ? t("đang nạp…", "loading…")
    : x.note === "login" ? t("đăng nhập để có", "sign in to load")
    : t("chưa tải được — máy chủ có thể đang thức dậy, tải lại sau ít phút", "could not load — the server may be waking up, reload in a minute");

  return (
    <AppShell wide>
      <main className="mc-wrap dr-wrap">
        <p className="dos-eyebrow">{t("PHÒNG DỮ LIỆU · SQL TRONG TRÌNH DUYỆT", "DATA ROOM · SQL IN YOUR BROWSER")}</p>
        <h1>{t("Tự hỏi dữ liệu của TerraTwin bằng SQL", "Ask TerraTwin's data yourself, in SQL")}</h1>
        <p className="cmp-lede">{t("Năm bảng dữ liệu thật — 1 098 điểm đo radar, sổ lũ, thẻ mô hình, bản đồ công nghệ và thửa của bạn — nạp vào DuckDB chạy ngay trên máy bạn. Câu truy vấn không gửi về máy chủ. Kết quả tải về CSV hoặc Parquet để mở bằng Excel, Python, QGIS.",
                                   "Five real tables — 1,098 radar measurement points, the flood log, model cards, the technology map and your plots — loaded into DuckDB running on your machine. Queries never leave your browser. Download results as CSV or Parquet for Excel, Python, QGIS.")}</p>

        {boot === "loading" && <p className="ws-hint" role="status">{t("Đang mở bộ máy SQL trong trình duyệt (tải một lần, khoảng 8 MB)…", "Opening the in-browser SQL engine (one-time download, about 8 MB)…")}</p>}
        {boot === "error" && <p className="bat-err">{t("Trình duyệt này chưa mở được DuckDB-WASM (cần Chrome 95+, Firefox 100+ hoặc Safari 15.2+).", "This browser could not start DuckDB-WASM (needs Chrome 95+, Firefox 100+ or Safari 15.2+).")} <small>{bootErr}</small></p>}

        <section className="dr-tables" aria-label={t("Các bảng", "Tables")}>
          {tables.map((x) => (
            <details key={x.name} className={`dr-table dr-${x.status}`}>
              <summary>
                <Table2 size={16} aria-hidden="true" /> <code>{x.name}</code>
                <span className="dr-tstat">{status(x)}</span>
                <small>{t(x.vi, x.en)}</small>
                {/* chi tiết lỗi thật của DuckDB / API — thử bản xem trước 14/12: chỉ ghi "chưa tải được" thì không dò được nguyên nhân */}
                {x.status === "error" && x.note && <small className="dr-terr">{x.note.slice(0, 240)}</small>}
              </summary>
              {x.info && (
                <>
                  <ul className="dr-cols">
                    {x.info.columns.map((c) => <li key={c.name}><code>{c.name}</code> <i>{c.type}</i>{c.desc ? <span> — {c.desc}</span> : null}</li>)}
                  </ul>
                  <button type="button" className="dr-mini" onClick={() => { const q = `SELECT *\nFROM ${x.name}\nLIMIT 20`; setSql(q); run(q); }}>
                    {t("Xem 20 dòng đầu", "Show first 20 rows")}
                  </button>
                </>
              )}
              {x.name === "thua_cua_toi" && x.note === "login" && <p className="doc-note"><Link href="/tai-khoan">{t("Đăng nhập", "Sign in")}</Link>{t(" để nạp thửa đã lưu của bạn — dữ liệu chỉ nằm trong trình duyệt này.", " to load your saved plots — the data stays in this browser.")}</p>}
            </details>
          ))}
        </section>

        <section className="dr-samples" aria-label={t("Câu hỏi mẫu", "Sample questions")}>
          {SAMPLES.map((s) => (
            <button key={s.id} type="button" className="dr-chip" disabled={!duck || !ready(s.needs) || busy} onClick={() => pick(s)}
                    title={ready(s.needs) ? undefined : t(`Cần bảng ${s.needs.join(", ")}`, `Needs table ${s.needs.join(", ")}`)}>
              {t(s.vi, s.en)}
            </button>
          ))}
        </section>

        <section className="dr-editor">
          <label htmlFor="dr-sql"><Database size={16} aria-hidden="true" /> {t("Câu SQL (DuckDB) — Ctrl + Enter để chạy", "SQL (DuckDB) — Ctrl + Enter to run")}</label>
          <textarea id="dr-sql" spellCheck={false} value={sql} rows={Math.min(18, Math.max(6, sql.split("\n").length + 1))}
                    onChange={(e) => setSql(e.target.value)}
                    onKeyDown={(e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run(); } }} />
          <div className="dr-actions">
            <button type="button" className="bat-btn" disabled={!duck || busy} onClick={() => run()}>
              <Play size={16} aria-hidden="true" /> {busy ? t("Đang chạy…", "Running…") : t("Chạy", "Run")}
            </button>
            <button type="button" className="bat-btn ghost" disabled={!res || !res.rows.length} onClick={() => res && download(toCsv(res), "terratwin-ket-qua.csv", "text/csv;charset=utf-8")}>
              <FileSpreadsheet size={16} aria-hidden="true" /> CSV
            </button>
            <button type="button" className="bat-btn ghost" disabled={!duck || !exportSql || exporting} onClick={doParquet}
                    title={exportSql ? undefined : t("Chỉ xuất Parquet cho một câu SELECT / WITH", "Parquet export needs a single SELECT / WITH")}>
              <Download size={16} aria-hidden="true" /> {exporting ? t("Đang xuất…", "Exporting…") : "Parquet"}
            </button>
          </div>
        </section>

        {qErr && <p className="bat-err" role="alert">{t("DuckDB báo lỗi: ", "DuckDB error: ")}<code>{qErr}</code></p>}

        {res && (
          <section className="dr-result" aria-live="polite">
            <p className="dr-meta">
              {t(`${cell(res.rows.length, lang)} dòng · ${cell(Math.round(res.ms), lang)} ms trên máy bạn`, `${cell(res.rows.length, lang)} rows · ${cell(Math.round(res.ms), lang)} ms on your machine`)}
              {res.rows.length > SHOW && t(` · hiện ${SHOW} dòng đầu, CSV / Parquet có đủ`, ` · showing the first ${SHOW}, CSV / Parquet have all`)}
            </p>
            {chart && (
              <figure className="dr-chart">
                <figcaption><code>{chart.value}</code> {t("theo", "by")} <code>{chart.label}</code></figcaption>
                {chart.rows.map((r, i) => (
                  <div key={i} className="dr-bar">
                    <span className="dr-bar-k">{r.k}</span>
                    <span className="dr-bar-track"><span className="dr-bar-fill" style={{ width: `${Math.max(0, (Math.abs(r.v) / chart.max) * 100)}%` }} /></span>
                    <span className="dr-bar-v">{cell(r.v, lang)}</span>
                  </div>
                ))}
              </figure>
            )}
            <div className="dr-grid-wrap">
              <table className="dr-grid">
                <thead><tr>{res.columns.map((c) => <th key={c.name} scope="col" className={isNum(c.type) ? "num" : undefined}>{c.name}</th>)}</tr></thead>
                <tbody>
                  {res.rows.slice(0, SHOW).map((r, i) => (
                    <tr key={i}>{res.columns.map((c) => {
                      const v = r[c.name];
                      const s = cell(v, lang);
                      return <td key={c.name} className={isNum(c.type) ? "num" : undefined}>
                        {typeof v === "string" && /^https?:\/\//.test(v) ? <a href={v} target="_blank" rel="noopener noreferrer">{t("mở bài", "open")}</a> : s}
                      </td>;
                    })}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <p className="doc-note">
          {t("Nguồn: bảng diem_radar là kho đóng băng của giao thức analog_v1 (mã băm SHA-256 ghi trong ", "Sources: diem_radar is the frozen corpus of protocol analog_v1 (SHA-256 in ")}
          <a href="/data/diem-radar-1098.json" target="_blank" rel="noopener noreferrer">diem-radar-1098.json</a>
          {t("); các bảng khác đọc thẳng từ API công khai lúc bạn mở trang. Tỉnh/huyện của điểm radar theo ranh 2020. ", "); the other tables are read from the public API when you open the page. Radar points use 2020 province/district boundaries. ")}
          <Link href="/nha-phat-trien">{t("Muốn gọi thẳng API? Tài liệu cho nhà phát triển →", "Prefer the API? Developer docs →")}</Link>
          {" · "}<Link href="/kham-pha">{t("Xem 1 098 điểm radar xếp theo độ giống nhau →", "See the 1,098 radar points arranged by likeness →")}</Link>
        </p>
      </main>
    </AppShell>
  );
}
