"use client";

/**
 * SO SÁNH THỬA (GĐ6 · năng lực 7) — đặt 2–4 thửa cạnh nhau trên một màn. Người phân vân giữa hai mảnh đất
 * quyết định ở đây. Mỗi hàng đánh dấu giá trị thuận lợi nhất theo RIÊNG tiêu chí đó (có dấu ✓, không chỉ
 * bằng màu); không có điểm tổng, không khuyên mua. Điện thoại: mỗi tiêu chí thành một thẻ 2×2, không cuộn ngang.
 *
 * Nguồn danh sách: ?p=lat,lon,tên|lat,lon,tên (từ "Thửa của tôi") hoặc danh sách đã thêm từ Sổ tay thửa.
 */
import { DEMO_COMPARE } from "@/lib/demo";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { comparePlots, waterPoll, waterStart, waterStatus, type CompareResult, placeAt } from "@/lib/api";
import WaterTimeline from "@/components/WaterTimeline";
import { useLang } from "@/lib/i18n";
import { viStr } from "@/lib/vnTime";

type Pt = { lat: number; lon: number; name?: string };
const KEY = "tt-compare";

function parse(q: string | null): Pt[] {
  if (!q) return [];
  return q.split("|").map((s) => {
    const [a, b, ...n] = s.split(",");
    return { lat: parseFloat(a), lon: parseFloat(b), name: n.join(",").trim() || undefined };
  }).filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon)).slice(0, 4);
}

function readSaved(): Pt[] {
  try { return JSON.parse(localStorage.getItem(KEY) || "[]").slice(0, 4); } catch { return []; }
}
function save(pts: Pt[]) {
  try { localStorage.setItem(KEY, JSON.stringify(pts)); } catch { /* chế độ riêng tư: bỏ qua */ }
}

export default function ComparePage() {
  const { t, lang } = useLang();
  const [pts, setPts] = useState<Pt[] | null>(null);
  const [r, setR] = useState<CompareResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [add, setAdd] = useState("");
  const [reading, setReading] = useState<string | null>(null);   // tự đọc lịch sử nước cho thửa chưa đọc
  const tried = useRef(new Set<string>());
  const [round, setRound] = useState(0);
  // 6/12/2026 (chủ dự án: "sơ sài" — trang mở ra chỉ có một ô trống): chưa có thửa nào thì tự hiện bảng VÍ DỤ 2 thửa mẫu có
  // thật, ghi rõ là ví dụ, KHÔNG lưu vào danh sách của người dùng; thêm hay bỏ một thửa là thoát chế độ ví dụ.
  const [sample, setSample] = useState(false);
  const [cachedAt, setCachedAt] = useState<string | null>(null);
  const samplePts = () => DEMO_COMPARE.map((p) => ({ lat: p.lat, lon: p.lon, name: lang === "en" ? p.en : p.vi }));

  useEffect(() => {
    const fromUrl = parse(new URLSearchParams(window.location.search).get("p"));
    const mine = fromUrl.length ? fromUrl : readSaved();
    if (mine.length >= 2) { setPts(mine); return; }
    setSample(true); setPts(samplePts());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!pts) return;
    if (!sample) save(pts);
    if (pts.length < 2) { setR(null); return; }
    let live = true, done = false;
    setBusy(true); setErr(null); setCachedAt(null);
    if (sample) {                      // bảng ví dụ lưu sẵn (app/c/so-sanh-mau) hiện ngay trong lúc máy chủ thức
      fetch(`/c/so-sanh-mau?lang=${lang}`).then((x) => (x.ok ? x.json() : null))
        .then((c: (CompareResult & { cached_at: string }) | null) => { if (c && live && !done) { setR(c); setCachedAt(c.cached_at); } })
        .catch(() => { /* chờ máy chủ như thường */ });
    }
    comparePlots(pts).then((x) => { done = true; if (live) { setR(x); setCachedAt(null); } })
      .catch((e) => { done = true; if (live) setErr(e.message); })
      .finally(() => live && setBusy(false));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pts, lang, round]);
  useEffect(() => { if (sample) setPts(samplePts()); }, [lang]);   // đổi ngôn ngữ: tên thửa mẫu theo ngôn ngữ mới

  const unread = r ? r.columns.filter((c) => !c.water_read).map((c) => `${c.lat},${c.lon}`).join("|") : "";
  useEffect(() => {
    // Báo cáo kiểm toàn bộ 12/10/2026, mục 4: thửa nào chưa đọc lịch sử nước radar thì TỰ đọc (chạy nền), xong
    // lấy lại bảng — không bắt người dùng mở từng Sổ tay thửa. Mỗi thửa chỉ thử một lần mỗi lượt xem.
    if (!unread) return;
    const todo = unread.split("|").map((k) => { const [a, b] = k.split(","); return { key: k, lat: +a, lon: +b }; })
      .filter((c) => !tried.current.has(c.key));
    if (!todo.length) return;
    todo.forEach((c) => tried.current.add(c.key));
    let live = true;
    (async () => {
      try { if (!(await waterStatus()).enabled) return; } catch { return; }
      let done = 0;
      setReading(t(`Đang tự đọc lịch sử nước radar cho ${todo.length} thửa (thửa mới thường khoảng 1 phút mỗi thửa)…`,
                   `Reading radar water history for ${todo.length} plot(s) (a new plot usually about 1 min each)…`));
      await Promise.all(todo.map(async (c) => {
        try {
          const j = await waterStart(c.lat, c.lon);
          let id = j.state === "done" ? null : j.job_id ?? null;
          while (id && live) {
            await new Promise((ok) => setTimeout(ok, 4000));
            const s = await waterPoll(id);
            if (s.state === "done" || s.state === "error") id = null;
          }
        } catch { /* hết hạn mức / lỗi mạng: giữ "chưa đọc" */ }
        done += 1;
        if (live) setReading(t(`Đã đọc ${done}/${todo.length} thửa…`, `Read ${done}/${todo.length} plot(s)…`));
      }));
      if (live) { setReading(null); setRound((n) => n + 1); }
    })();
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [unread]);

  function addPoint() {
    const m = add.match(/-?\d+(\.\d+)?/g);
    if (!m || m.length < 2 || !pts) return;
    const p = { lat: parseFloat(m[0]), lon: parseFloat(m[1]) };
    if (sample) { setSample(false); setPts([p]); setAdd(""); return; }   // thửa của mình: bỏ bảng ví dụ, bắt đầu danh sách mới
    if (pts.some((x) => Math.abs(x.lat - p.lat) < 1e-5 && Math.abs(x.lon - p.lon) < 1e-5)) return;
    setPts([...pts, p].slice(0, 4));
    setAdd("");
  }

  const fmt = (v: number | string | null, unit: string) =>
    v == null ? "—" : typeof v === "number"
      ? `${v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { maximumFractionDigits: 1 })}${unit}`
      : lang === "en" ? v : viStr(v);
  // cột chỉ có toạ độ (thửa dán vào) → tên xã/phường + tỉnh gần nhất (OpenStreetMap, GET /api/place/at, đệm 30 ngày)
  const [places, setPlaces] = useState<Record<string, string>>({});
  const colKey = (c: { lat: number; lon: number }) => `${c.lat.toFixed(5)},${c.lon.toFixed(5)}`;
  const coordOnly = (name: string) => /^-?\d+(\.\d+)?,\s*-?\d+(\.\d+)?$/.test(name.trim());
  useEffect(() => {
    if (!r) return;
    let live = true;
    r.columns.filter((c) => coordOnly(c.name) && !(colKey(c) in places)).forEach((c) => {
      placeAt(c.lat, c.lon).then((x) => { if (live && x.available && x.label) setPlaces((m) => ({ ...m, [colKey(c)]: x.label as string })); })
        .catch(() => {});
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [r]);
  const colName = (c: { name: string; lat: number; lon: number }) => (coordOnly(c.name) ? places[colKey(c)] ?? c.name : c.name);

  return (
    <AppShell>
      <main className="cmp-wrap">
        <p className="dos-eyebrow">{t("SO SÁNH THỬA · TERRATWIN", "PLOT COMPARISON · TERRATWIN")}</p>
        <h1>{t("So sánh thửa đất", "Compare plots")}</h1>
        <p className="cmp-lede">{t("Đặt 2–4 thửa cạnh nhau bằng cùng một bộ số đo. Dán toạ độ để thêm thửa.",
                                   "Put 2–4 plots side by side with the same measurements. Paste coordinates to add a plot.")}</p>
        <PageImage name="so-sanh-da-lat" />

        <div className="cmp-add">
          <label className="sr-only" htmlFor="cmp-in">{t("Toạ độ thửa (vĩ độ, kinh độ)", "Plot coordinates (lat, lon)")}</label>
          <input id="cmp-in" value={add} onChange={(e) => setAdd(e.target.value)} placeholder="16.4637, 107.5909"
                 onKeyDown={(e) => e.key === "Enter" && addPoint()} disabled={(pts?.length ?? 0) >= 4} />
          <button className="bat-btn" onClick={addPoint} disabled={(pts?.length ?? 0) >= 4 || !add.trim()}>{t("Thêm thửa", "Add plot")}</button>
        </div>

        {/* 30/11/2026 — người mới vào chỉ thấy một ô trống, không biết công cụ làm gì. Cho thử ngay bằng 2 thửa mẫu CÓ THẬT đã được
            hâm sẵn lịch sử nước (backend demo_plots.DEMO_PLOTS): ruộng ngập bão Yagi (UNOSAT ghi) cạnh ruộng ven đô Đông Anh. */}
        {pts && pts.length < 2 && (
          <div className="cmp-empty">
            <p>{t("Cần ít nhất 2 thửa. Chọn trong \"Thửa của tôi\" hoặc bấm \"So sánh\" ở Sổ tay thửa — hoặc xem thử ngay:",
                  "Need at least 2 plots. Pick them in \"My plots\" or press \"Compare\" on a Land Passport — or try it now:")}</p>
            <button type="button" className="bat-btn" onClick={() => { setSample(true); setPts(samplePts()); }}>
              {t("So sánh thử 2 thửa mẫu", "Compare 2 sample plots")}</button>
            <small>{t("Ruộng Tuệ Tĩnh: bản đồ ngập UNOSAT 10/9/2024 ghi ngập. Hai thửa là thửa thật, số đo thật.",
                      "Tuệ Tĩnh: the UNOSAT flood map of 10/9/2024 marks it flooded. Both are real plots with real measurements.")}</small>
          </div>
        )}
        {sample && (
          <p className="doc-note cmp-sample" role="status">
            {t("Đang xem VÍ DỤ: 2 thửa mẫu có thật — ruộng Tuệ Tĩnh mà bản đồ ngập UNOSAT 10/9/2024 ghi ngập, cạnh ruộng ven đô Đông Anh. Dán toạ độ thửa của bạn ở ô trên để bắt đầu so sánh của riêng bạn.",
               "Viewing an EXAMPLE: 2 real sample plots — the Tuệ Tĩnh field the UNOSAT flood map of 10/9/2024 marks flooded, next to a peri-urban field in Đông Anh. Paste your own plot's coordinates above to start your comparison.")}
            {cachedAt && <>{" "}{t(`Bảng lưu sẵn lúc ${new Date(cachedAt).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })} ${new Date(cachedAt).toLocaleDateString("vi-VN")} — đang lấy số đo mới nhất…`,
                                   `Cached table from ${new Date(cachedAt).toLocaleString("en-GB")} — fetching the latest measurements…`)}</>}
          </p>
        )}
        {busy && !cachedAt && <p className="doc-note">{t("Đang lấy số đo cho từng thửa…", "Fetching measurements for each plot…")}</p>}
        {reading && <p className="doc-note" aria-live="polite">{reading}</p>}
        {err && <p className="bat-err">{err}</p>}

        {r && (
          <div className="cmp-table" role="table" aria-label={t("Bảng so sánh thửa", "Plot comparison table")}
               style={{ ["--n" as string]: r.columns.length }}>
            <div className="cmp-row cmp-headrow" role="row">
              <div className="cmp-label" role="columnheader">{t("Tiêu chí", "Criterion")}</div>
              {r.columns.map((c, i) => (
                <div key={i} className="cmp-col" role="columnheader">
                  <b>{colName(c)}</b>
                  <Link prefetch={false} href={`/plot/${c.lat},${c.lon}`}>{c.lat.toFixed(4)}, {c.lon.toFixed(4)}</Link>
                  {c.on_water && <small className="cmp-water">{t("Điểm nằm trên mặt nước thường xuyên — dời ô ngắm vào đúng thửa", "Point is on permanent water — move it onto the plot")}</small>}
                  {!c.water_read && <small>{reading ? t("Đang đọc lịch sử nước…", "Reading water history…") : t("Chưa đọc được lịch sử nước", "Water history not available yet")}</small>}
                  <button type="button" className="cmp-x" aria-label={t(`Bỏ ${c.name}`, `Remove ${c.name}`)}
                          onClick={() => { setSample(false); setPts((pts ?? []).filter((_, j) => j !== i)); }}>×</button>
                </div>
              ))}
            </div>
            {r.rows.map((row) => (
              <div key={row.key} className="cmp-row" role="row">
                <div className="cmp-label" role="rowheader">{row.label}<small>{row.source}</small></div>
                {row.values.map((v, i) => {
                  const best = row.best?.includes(i);
                  return (
                    <div key={i} role="cell" className={`cmp-cell${best ? " cmp-best" : ""}`}>
                      <small className="cmp-colname">{colName(r.columns[i])}</small>
                      <span>{fmt(v, row.unit)}{best && <span className="cmp-tick" aria-label={t("thuận lợi nhất theo tiêu chí này", "most favourable on this criterion")}> ✓</span>}</span>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        )}
        {/* v1.44.0 — KHÁC BIỆT CHÍNH: mỗi thửa thuận lợi hơn ở tiêu chí nào (chỉ tóm lại dấu ✓ của bảng, kèm số đo). Giữ nguyên
            tắc của trang: KHÔNG chấm điểm tổng, KHÔNG khuyên mua — người dùng tự cân tiêu chí nào quan trọng với mình. */}
        {r && r.columns.length >= 2 && (() => {
          const per = r.columns.map((_, i) => r.rows.filter((row) => row.best?.includes(i) && (row.best?.length ?? 0) < r.columns.length));
          if (!per.some((x) => x.length)) return null;
          return (
            <section className="cmp-diff" aria-label={t("Khác biệt chính", "Key differences")}>
              <h2>{t("Khác biệt chính", "Key differences")}</h2>
              <p className="cmp-diff-note">{t("Thửa nào thuận lợi hơn ở tiêu chí nào — theo đúng số đo trong bảng. TerraTwin không chấm điểm tổng, không khuyên mua: tiêu chí nào quan trọng là do bạn cân.",
                                              "Which plot is more favourable on which criterion — straight from the table. TerraTwin gives no overall score and no buying advice: you weigh what matters.")}</p>
              <div className="cmp-diff-grid" style={{ ["--n" as string]: r.columns.length }}>
                {r.columns.map((c, i) => (
                  <div key={i} className="cmp-diff-col">
                    <b>{colName(c)}</b>
                    {per[i].length ? (
                      <ul>{per[i].map((row) => <li key={row.key}><span>{row.label}</span><em>{fmt(row.values[i], row.unit)}</em></li>)}</ul>
                    ) : <p className="cmp-diff-none">{t("Không thuận lợi hơn ở tiêu chí nào trong bảng.", "Not more favourable on any criterion in the table.")}</p>}
                  </div>
                ))}
              </div>
            </section>
          );
        })()}
        {r && r.columns.length >= 2 && <WaterTimeline cols={r.columns} stamp={r.columns.map((c) => (c.water_read ? 1 : 0)).join("")} />}
        {r && <p className="dos-src">{r.note}</p>}
      </main>
    </AppShell>
  );
}
