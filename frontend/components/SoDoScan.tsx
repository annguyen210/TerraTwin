"use client";
/**
 * v1.54.0 — CHỤP SỔ ĐỎ, ĐỐI CHIẾU VỚI TIN RAO. Ba bước: chụp từng trang (đọc chữ trên máy, lib/ocr.ts) → kiểm từng ô máy đọc
 * (mỗi ô ghi rõ đọc chắc / gần đúng / không thấy) → kết luận cho người mua (lib/soDo.ts assess: loại đất, phần đất ở thật,
 * thời hạn, sử dụng chung, diện tích sổ ↔ tin ↔ ranh vẽ, thế chấp, người bán ↔ người đứng tên). Ảnh và chữ không rời máy.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Camera, CheckCircle2, CircleHelp, FileSignature, ImagePlus, Lock, OctagonX, RotateCw, Trash2 } from "lucide-react";
import { buildTerms, saveDeposit } from "@/lib/depositTerms";
import { useLang } from "@/lib/i18n";
import { prepare, readText, stopOcr, type OcrProgress } from "@/lib/ocr";
import { sampleSoDo } from "@/lib/sampleSoDo";
import { assess, fold, parseSoDo, viNumber, type FieldKey, type LandUse, type Parsed, type SoDoFields } from "@/lib/soDo";

type Page = { id: number; file: File; rot: number; thumb: string | null; text: string | null; conf: number | null; err?: string };
const CODES: [string, string, LandUse["group"]][] = [
  ["ONT", "Đất ở tại nông thôn", "residential"], ["ODT", "Đất ở tại đô thị", "residential"], ["CLN", "Đất trồng cây lâu năm", "agri"],
  ["HNK", "Đất trồng cây hàng năm khác", "agri"], ["BHK", "Đất bằng trồng cây hàng năm khác", "agri"], ["LUC", "Đất chuyên trồng lúa nước", "rice"],
  ["LUK", "Đất trồng lúa nước còn lại", "rice"], ["NTS", "Đất nuôi trồng thủy sản", "agri"], ["RSX", "Đất rừng sản xuất", "forest_production"],
  ["RPH", "Đất rừng phòng hộ", "forest_protect"], ["RDD", "Đất rừng đặc dụng", "forest_protect"], ["TMD", "Đất thương mại, dịch vụ", "nonagri"],
  ["SKC", "Đất cơ sở sản xuất phi nông nghiệp", "nonagri"], ["LUN", "Đất trồng lúa nương", "rice"],
  ["NHK", "Đất nương rẫy trồng cây hàng năm khác", "agri"], ["NKH", "Đất nông nghiệp khác", "agri"], ["LMU", "Đất làm muối", "agri"],
];
const EMPTY: SoDoFields = { so_thua: null, to_ban_do: null, dien_tich_m2: null, dia_chi: null, uses: [], lau_dai: false, han: [],
  hinh_thuc: null, so_phat_hanh: null, so_vao_so: null, chu: [], the_chap: { dang_ky: 0, xoa: 0 }, chuyen_nhuong: 0, trang_thay_doi: false };
/** Ngày dd/mm/yyyy có thật trên lịch (31/02 không) → ISO, ngược lại null. */
function realDate(d: number, m: number, y: number): string | null {
  const x = new Date(Date.UTC(y, m - 1, d));
  return x.getUTCFullYear() === y && x.getUTCMonth() === m - 1 && x.getUTCDate() === d ? x.toISOString().slice(0, 10) : null;
}
const dmy = (iso: string) => iso.split("-").reverse().join("/");

export default function SoDoScan({ listingAreaM2, listingThoCu, measuredAreaM2, autoSample = false, plotKey = null, onFields }: {
  listingAreaM2: number | null; listingThoCu: boolean; measuredAreaM2: number | null; autoSample?: boolean; plotKey?: string | null;
  onFields?: (f: SoDoFields) => void;          // v1.64.0 — các ô đã đọc / sửa, cho phiếu hỏi Văn phòng đăng ký (AskRegistry)
}) {
  const { t } = useLang();
  const [pages, setPages] = useState<Page[]>([]);
  const [prog, setProg] = useState<(OcrProgress & { page: number }) | null>(null);
  const [fl, setFl] = useState<SoDoFields>(EMPTY);
  useEffect(() => { onFields?.(fl); }, [fl]);  // eslint-disable-line react-hooks/exhaustive-deps
  const [found, setFound] = useState<Parsed["found"]>({});
  const [looks, setLooks] = useState<boolean | null>(null);
  const [touched, setTouched] = useState<Set<FieldKey>>(new Set());
  // Ô người dùng sửa tay — bản trong ref để lượt đọc chữ đang chạy (await vài giây) thấy cả ô vừa sửa TRONG lúc đọc (rà mã PR #149)
  const touchedRef = useRef<Set<FieldKey>>(new Set());
  const touch = (k: FieldKey) => { touchedRef.current = new Set(touchedRef.current).add(k); setTouched(touchedRef.current); };
  const [lArea, setLArea] = useState(listingAreaM2 ? String(listingAreaM2) : "");
  const [thoCu, setThoCu] = useState(listingThoCu);
  const [seller, setSeller] = useState("");
  const [hanText, setHanText] = useState("");
  const nextId = useRef(1);
  const busy = prog !== null;

  useEffect(() => () => { void stopOcr(); pages.forEach((p) => p.thumb && URL.revokeObjectURL(p.thumb)); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Gộp chữ mọi trang → đọc lại các trường; ô người dùng đã sửa tay thì GIỮ nguyên
  function reparse(ps: Page[]) {
    const text = ps.map((p) => p.text ?? "").join("\n\n");
    // Không còn chữ nào (bỏ trang duy nhất đọc được, xoay ra trang trắng) → các ô đọc từ ảnh cũng phải trống, không giữ số cũ
    const r = parseSoDo(text);
    const touched = touchedRef.current;
    setLooks(text.trim() ? r.looks_like : null);
    setFound(r.found);
    setFl((cur) => {
      const n = { ...r.fields };
      (["so_thua", "to_ban_do", "dien_tich_m2", "dia_chi", "hinh_thuc"] as const).forEach((k) => { if (touched.has(k)) (n as Record<string, unknown>)[k] = cur[k]; });
      if (touched.has("uses")) n.uses = cur.uses;
      if (touched.has("han")) { n.han = cur.han; n.lau_dai = cur.lau_dai; }
      if (touched.has("chu")) n.chu = cur.chu;
      return n;
    });
    if (!touched.has("han")) setHanText([r.fields.lau_dai ? "Lâu dài" : "", ...r.fields.han.map(dmy)].filter(Boolean).join("; "));
  }

  async function run(ps: Page[], id: number) {
    const p = ps.find((x) => x.id === id)!;
    setProg({ stage: "load", pct: 0, page: id });
    let res: Page;
    try {
      const c = await prepare(p.file, p.rot);
      const blob = await new Promise<Blob | null>((ok) => c.toBlob(ok, "image/png"));
      const thumb = blob ? URL.createObjectURL(blob) : null;
      const { text, conf } = await readText(c, (g) => setProg({ ...g, page: id }));
      if (p.thumb) URL.revokeObjectURL(p.thumb);
      res = { ...p, thumb, text, conf, err: undefined };
    } catch (e) {
      res = { ...p, text: "", conf: null, err: (e as Error).message || "lỗi" };
    }
    setProg(null);
    const nps = ps.map((x) => (x.id === id ? res : x));
    setPages(nps);
    reparse(nps);
    return nps;
  }

  async function add(files: File[]) {
    if (!files.length || busy) return;
    let ps = [...pages];
    const ids: number[] = [];
    for (const f of files.slice(0, 4 - pages.length)) {
      const id = nextId.current++;
      ids.push(id);
      ps.push({ id, file: f, rot: 0, thumb: null, text: null, conf: null });
    }
    setPages(ps);
    for (const id of ids) ps = await run(ps, id);
  }
  // v1.55.0 — "Thử với sổ mẫu": sổ minh hoạ vẽ trên máy (lib/sampleSoDo.ts), khớp tin mẫu "250m2 thổ cư 100%"
  const [isSample, setIsSample] = useState(false);
  async function trySample() { setIsSample(true); setThoCu(true); setLArea((v) => v || "250"); await add([await sampleSoDo()]); }
  const autoRan = useRef(false);
  useEffect(() => { if (autoSample && !autoRan.current) { autoRan.current = true; void trySample(); } }, [autoSample]); // eslint-disable-line react-hooks/exhaustive-deps

  async function rotate(id: number) {
    if (busy) return;
    const ps = pages.map((p) => (p.id === id ? { ...p, rot: (p.rot + 90) % 360 } : p));
    setPages(ps);
    await run(ps, id);
  }
  function remove(id: number) {
    const p = pages.find((x) => x.id === id);
    if (p?.thumb) URL.revokeObjectURL(p.thumb);
    const ps = pages.filter((x) => x.id !== id);
    setPages(ps); reparse(ps);
    if (!ps.length) { setFl(EMPTY); setFound({}); setHanText(""); touchedRef.current = new Set(); setTouched(touchedRef.current); setIsSample(false); }
  }

  function edit<K extends keyof SoDoFields>(k: K, v: SoDoFields[K], key: FieldKey) {
    setFl((cur) => ({ ...cur, [k]: v }));
    touch(key);
  }
  function editHan(v: string) {
    setHanText(v);
    const ds = [...v.matchAll(/(\d{1,2})\s*\/\s*(\d{1,2})\s*\/\s*(\d{4})/g)]
      .map((m) => realDate(+m[1], +m[2], +m[3])).filter((d): d is string => !!d).sort();     // 31/02 không phải ngày — bỏ
    setFl((cur) => ({ ...cur, han: ds, lau_dai: /lau dai/.test(fold(v)) }));
    touch("han");
  }
  function editUse(i: number, patch: Partial<LandUse>) {
    const u = fl.uses.map((x, j) => (j === i ? { ...x, ...patch } : x));
    edit("uses", u, "uses");
  }
  function setUseCode(i: number, code: string) {
    const c = CODES.find((x) => x[0] === code);
    if (c) editUse(i, { code: c[0], name: c[1], group: c[2] });
  }

  const v = useMemo(() => assess(fl, {
    listingAreaM2: viNumber(lArea.trim()) || null, listingThoCu: thoCu, measuredAreaM2, seller,
  }, t), [fl, lArea, thoCu, measuredAreaM2, seller, t]);
  // Số trên nút = số điều khoản THẬT sẽ soạn từ sổ (không đếm ô thiếu dữ liệu — rà mã PR #150)
  const nTerms = useMemo(() => buildTerms({ so: { fields: fl, listingAreaM2: viNumber(lArea.trim()) || null, listingThoCu: thoCu, measuredAreaM2,
    seller, resM2: v.resM2, totalM2: v.totalM2 } }, "").filter((x) => x.src === "so").length, [fl, lArea, thoCu, measuredAreaM2, seller, v]);
  // Ảnh không giống giấy chứng nhận (và chưa sửa tay ô nào) → KHÔNG hiện kết luận từ chữ đọc nhầm (rà mã PR #149)
  const hasData = (pages.some((p) => p.text) && looks !== false) || touched.size > 0;

  const src = (k: FieldKey, filled: boolean) => {
    if (touched.has(k)) return <span className="sd-src sd-src-me">{t("bạn sửa", "edited")}</span>;
    if (!filled) return <span className="sd-src sd-src-no">{t("không thấy — điền tay", "not found — type it")}</span>;
    return found[k] === "exact" ? <span className="sd-src sd-src-ok">{t("đọc từ ảnh", "read")}</span>
      : <span className="sd-src sd-src-mid">{t("gần đúng — kiểm lại", "approximate — check")}</span>;
  };
  const LV = { ok: CheckCircle2, warn: AlertTriangle, bad: OctagonX, unk: CircleHelp } as const;
  const stage = prog ? (prog.stage === "load" ? t(`Tải bộ đọc chữ… ${prog.pct}% (lần đầu ~4 MB, sau đó dùng được khi mất mạng)`, `Loading the reader… ${prog.pct}% (first time ~4 MB, then works offline)`)
                                           : t(`Đang đọc chữ trang ${pages.findIndex((p) => p.id === prog.page) + 1}… ${prog.pct}%`, `Reading page ${pages.findIndex((p) => p.id === prog.page) + 1}… ${prog.pct}%`)) : null;

  return (
    <div className="sd">
      {/* ── 1. Chụp ── */}
      <section className="dx-card sd-step">
        <h2 className="sd-h"><span className="sd-n">1</span>{t("Chụp sổ", "Photograph the certificate")}</h2>
        <p className="sd-p">{t("Chụp thẳng, đủ sáng, cả trang nằm trong khung. Trang có số thửa, diện tích, mục đích sử dụng — thêm trang “những thay đổi sau khi cấp” để soi thế chấp, sang tên. Tối đa 4 ảnh.",
                              "Shoot straight on, well lit, whole page in frame. The page with parcel number, area and land use — add the “changes after issue” page to check mortgages and transfers. Up to 4 photos.")}</p>
        <div className="sd-pages">
          {pages.map((p, i) => (
            <figure key={p.id} className={`sd-page${prog?.page === p.id ? " on" : ""}`}>
              {p.thumb ? <img src={p.thumb} alt={t(`Trang ${i + 1} sau khi lọc`, `Page ${i + 1} after filtering`)} /> : <div className="sd-ph" aria-hidden="true" />}
              <figcaption>
                <b>{t(`Trang ${i + 1}`, `Page ${i + 1}`)}</b>
                <span>{prog?.page === p.id ? `${prog.pct}%` : p.err ? t("lỗi đọc", "read error") : p.conf != null ? t(`tin cậy ${p.conf}%`, `confidence ${p.conf}%`) : "…"}</span>
              </figcaption>
              <div className="sd-acts">
                <button type="button" onClick={() => rotate(p.id)} disabled={busy} aria-label={t("Xoay 90° rồi đọc lại", "Rotate 90° and re-read")}><RotateCw size={15} /></button>
                <button type="button" onClick={() => remove(p.id)} disabled={busy} aria-label={t("Bỏ trang này", "Remove this page")}><Trash2 size={15} /></button>
              </div>
            </figure>
          ))}
          {pages.length < 4 && (
            <label className={`sd-drop${busy ? " dis" : ""}`}>
              {pages.length ? <ImagePlus size={26} aria-hidden="true" /> : <Camera size={30} aria-hidden="true" />}
              <b>{pages.length ? t("Thêm trang", "Add a page") : t("Chụp / chọn ảnh sổ", "Take / pick a photo")}</b>
              <small>{t("JPG, PNG, ảnh điện thoại", "JPG, PNG, phone photo")}</small>
              <input type="file" className="sr-only" accept="image/*" capture="environment" multiple disabled={busy} onChange={(e) => { const fs = Array.from(e.target.files ?? []); e.target.value = ""; setIsSample(false); void add(fs); }} />
            </label>
          )}
        </div>
        {!pages.length && !busy && (
          <button type="button" className="bat-btn ghost sd-sample" onClick={() => void trySample()}>
            {t("Chưa có sổ? Thử với sổ mẫu minh hoạ", "No certificate? Try the illustrative sample")}</button>
        )}
        {isSample && <p className="doc-note">{t("Đang dùng SỔ MẪU do TerraTwin vẽ để minh hoạ (không phải giấy tờ thật) — khớp tin rao mẫu “250m2 thổ cư 100%”. Dấu nước đỏ trên sổ mẫu bị bộ lọc xoá trước khi đọc.",
                                               "Using a SAMPLE drawn by TerraTwin for illustration (not a real document) — matching the sample listing “250m2, 100% residential”. The red watermark is filtered out before reading.")}</p>}
        {stage && (
          <div className="sd-prog" role="status">
            <span>{stage}</span>
            <i style={{ width: `${prog!.pct}%` }} />
          </div>
        )}
        <p className="sd-priv"><Lock size={13} aria-hidden="true" /> {t("Ảnh và chữ đọc được KHÔNG rời máy bạn — không tải lên TerraTwin, không lưu. Nền hồng và con dấu đỏ được lọc đi trước khi đọc (ảnh nhỏ bên trên là thứ máy thấy).",
                                                                     "Photos and text NEVER leave your device — nothing is uploaded or stored. The pink background and red stamps are filtered out before reading (the thumbnails show what the reader sees).")}</p>
        {looks === false && <p className="bat-err">{t("Ảnh này không giống giấy chứng nhận quyền sử dụng đất (không thấy các nhãn thửa đất, tờ bản đồ, diện tích). Chụp lại gần hơn, thẳng hơn — hoặc điền tay bên dưới.",
                                                     "This doesn't look like a land-use certificate (no parcel / map sheet / area labels found). Retake closer and straighter — or type the fields below.")}</p>}
      </section>

      {/* ── 2. Kiểm từng ô ── */}
      <section className="dx-card sd-step">
        <h2 className="sd-h"><span className="sd-n">2</span>{t("Kiểm từng ô với sổ thật", "Check each field against the paper")}</h2>
        <p className="sd-p">{t("Máy đọc chữ có thể nhầm 1 ↔ 7, 0 ↔ 8. Sửa ô nào sai — kết luận ở bước 3 tính lại ngay.", "The reader can confuse 1 ↔ 7, 0 ↔ 8. Fix any wrong field — step 3 recalculates instantly.")}</p>
        <div className="sd-grid">
          <label className="sd-f"><span>{t("Thửa đất số", "Parcel no.")} {hasData && src("so_thua", !!fl.so_thua)}</span>
            <input className="bat-input" inputMode="numeric" value={fl.so_thua ?? ""} onChange={(e) => edit("so_thua", e.target.value || null, "so_thua")} /></label>
          <label className="sd-f"><span>{t("Tờ bản đồ số", "Map sheet no.")} {hasData && src("to_ban_do", !!fl.to_ban_do)}</span>
            <input className="bat-input" inputMode="numeric" value={fl.to_ban_do ?? ""} onChange={(e) => edit("to_ban_do", e.target.value || null, "to_ban_do")} /></label>
          <label className="sd-f"><span>{t("Diện tích (m²)", "Area (m²)")} {hasData && src("dien_tich_m2", fl.dien_tich_m2 != null)}</span>
            <input className="bat-input" inputMode="decimal" value={fl.dien_tich_m2 ?? ""} onChange={(e) => edit("dien_tich_m2", viNumber(e.target.value.trim()) || null, "dien_tich_m2")} /></label>
          <label className="sd-f"><span>{t("Hình thức sử dụng", "Ownership")} {hasData && src("hinh_thuc", !!fl.hinh_thuc)}</span>
            <select className="bat-input" value={fl.hinh_thuc ?? ""} onChange={(e) => edit("hinh_thuc", (e.target.value || null) as SoDoFields["hinh_thuc"], "hinh_thuc")}>
              <option value="">{t("— không rõ —", "— unknown —")}</option><option value="rieng">{t("Riêng", "Sole")}</option><option value="chung">{t("Chung", "Shared")}</option>
            </select></label>
          <label className="sd-f sd-wide"><span>{t("Địa chỉ thửa", "Plot address")} {hasData && src("dia_chi", !!fl.dia_chi)}</span>
            <input className="bat-input" value={fl.dia_chi ?? ""} onChange={(e) => edit("dia_chi", e.target.value || null, "dia_chi")} /></label>
          <div className="sd-f sd-wide">
            <span>{t("Mục đích sử dụng / loại đất", "Land use / type")} {hasData && src("uses", fl.uses.length > 0)}</span>
            <div className="sd-uses">
              {fl.uses.map((u, i) => (
                <div key={i} className={`sd-use sd-g-${u.group}`}>
                  <select className="bat-input" value={u.code ?? ""} onChange={(e) => setUseCode(i, e.target.value)} aria-label={t("Loại đất", "Land type")}>
                    {!u.code && <option value="">{u.name}</option>}
                    {CODES.map(([c, n]) => <option key={c} value={c}>{c} · {n}</option>)}
                  </select>
                  <input className="bat-input" inputMode="decimal" placeholder="m²" aria-label={t("Diện tích loại đất này (m²)", "Area of this type (m²)")}
                         value={u.area_m2 ?? ""} onChange={(e) => editUse(i, { area_m2: viNumber(e.target.value.trim()) || null })} />
                  <button type="button" className="sd-x" onClick={() => edit("uses", fl.uses.filter((_, j) => j !== i), "uses")} aria-label={t("Bỏ", "Remove")}><Trash2 size={14} /></button>
                </div>
              ))}
              <button type="button" className="bat-btn ghost sd-adduse" onClick={() => edit("uses", [...fl.uses, { code: "ONT", name: CODES[0][1], group: "residential", area_m2: null }], "uses")}>
                + {t("Thêm loại đất", "Add a land type")}</button>
            </div>
          </div>
          <label className="sd-f"><span>{t("Thời hạn sử dụng", "Term")} {hasData && src("han", fl.lau_dai || fl.han.length > 0)}</span>
            <input className="bat-input" placeholder={t("Lâu dài; 15/10/2043", "Lâu dài; 15/10/2043")} value={hanText} onChange={(e) => editHan(e.target.value)} /></label>
          <label className="sd-f"><span>{t("Người đứng tên", "Named holder")} {hasData && src("chu", fl.chu.length > 0)}</span>
            <input className="bat-input" value={fl.chu.join("; ")} onChange={(e) => edit("chu", e.target.value.split(";").map((x) => x.trim()).filter(Boolean), "chu")} /></label>
          {(fl.so_phat_hanh || fl.so_vao_so) && (
            <p className="sd-f sd-wide sd-meta">{t("Số phát hành", "Serial")}: <b>{fl.so_phat_hanh ?? "—"}</b> · {t("Số vào sổ", "Register no.")}: <b>{fl.so_vao_so ?? "—"}</b></p>
          )}
        </div>
        <details className="sd-raw">
          <summary>{t("Chữ máy đọc được (để tự soi)", "Raw text read (to inspect)")}</summary>
          <pre>{pages.map((p, i) => `— ${t("Trang", "Page")} ${i + 1} —\n${p.text ?? ""}`).join("\n\n") || "—"}</pre>
        </details>
      </section>

      {/* ── 3. Kết luận ── */}
      <section className={`dx-card sd-step sd-verdict sd-${v.signal}`}>
        <h2 className="sd-h"><span className="sd-n">3</span>{t("Đối chiếu với tin rao", "Compare with the listing")}</h2>
        <div className="sd-ctx">
          <label className="sd-f"><span>{t("Diện tích tin rao (m²)", "Listing area (m²)")}</span>
            <input className="bat-input" inputMode="decimal" value={lArea} onChange={(e) => setLArea(e.target.value)} /></label>
          <label className="sd-f"><span>{t("Tên người bán", "Seller's name")}</span>
            <input className="bat-input" value={seller} onChange={(e) => setSeller(e.target.value)} placeholder={t("như trên căn cước", "as on their ID")} /></label>
          <label className="sd-chk"><input type="checkbox" checked={thoCu} onChange={(e) => setThoCu(e.target.checked)} /> {t("Tin rao nói “thổ cư” / đất ở", "The listing says “residential”")}</label>
          {measuredAreaM2 && <p className="sd-meta">{t(`Ranh vẽ trên bản đồ: ~${Math.round(measuredAreaM2).toLocaleString("vi-VN")} m²`, `Boundary drawn on the map: ~${Math.round(measuredAreaM2).toLocaleString("vi-VN")} m²`)}</p>}
        </div>
        {!hasData ? (
          <p className="sd-p">{t("Chụp sổ ở bước 1 (hoặc điền tay ở bước 2) — kết luận hiện ở đây.", "Photograph the certificate in step 1 (or type step 2) — the verdict shows here.")}</p>
        ) : (
          <>
            <p className={`sd-sig sd-sig-${v.signal}`} role="status">
              {v.signal === "stop" ? t("DỪNG — có điểm phải làm rõ trước khi đặt cọc", "STOP — something must be cleared up before any deposit")
                : v.signal === "check" ? t("CẦN HỎI THÊM — chưa có gì chặn, còn điểm phải hỏi", "ASK MORE — nothing blocking, but questions remain")
                : t("CHỮ TRÊN SỔ KHỚP — vẫn phải tra tại văn phòng đăng ký", "THE PAPER IS CONSISTENT — still verify at the registry")}
            </p>
            <ul className="sd-checks">
              {v.checks.map((c) => { const I = LV[c.level]; return (
                <li key={c.id} className={`sd-c sd-c-${c.level}`}><I size={18} aria-hidden="true" /><div><b>{c.title}</b><p>{c.why}</p></div></li>
              ); })}
            </ul>
          </>
        )}
        {hasData && (
          // v1.57.0 — thay danh sách việc nên làm bằng MỘT việc làm được ngay: các điểm vênh → điều khoản hoàn cọc
          <Link className="bat-btn sd-dc" href="/dat-coc" onClick={() => saveDeposit({ so: { fields: fl, listingAreaM2: viNumber(lArea.trim()) || null,
            listingThoCu: thoCu, measuredAreaM2, seller, resM2: v.resM2, totalM2: v.totalM2 } }, plotKey)}>
            <FileSignature size={17} aria-hidden="true" /> {t(`Soạn phụ lục đặt cọc — ${nTerms} điều khoản từ sổ`, `Draft the deposit appendix — ${nTerms} clauses from the certificate`)}
          </Link>
        )}
        <p className="sd-meta sd-cad">{t("TerraTwin không tra được sổ địa chính — thế chấp, tranh chấp mới nhất chỉ văn phòng đăng ký đất đai trả lời; phụ lục có sẵn điều khoản hoàn cọc cho việc đó.",
                                   "TerraTwin cannot query the cadastre — only the land registry knows the latest mortgages and disputes; the clauses include a refund for that.")}</p>
      </section>
    </div>
  );
}
