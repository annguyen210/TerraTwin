/**
 * v1.54.0 — ĐỌC SỔ ĐỎ TỪ CHỮ OCR + ĐỐI CHIẾU CHO NGƯỜI MUA. Chạy hoàn toàn trên máy (không gửi ảnh, không gửi chữ).
 *
 * Chữ do Tesseract đọc từ ảnh chụp điện thoại luôn có lỗi: mất dấu, "m" thành "rn", "0" thành "o", nhãn bị sai một hai chữ.
 * Vì vậy:
 *   1. GẤP CHỮ 1:1 — bỏ dấu, chữ thường, MỖI ký tự gốc thành ĐÚNG một ký tự gấp → tìm trên bản gấp, cắt lại trên bản gốc.
 *   2. TÌM NHÃN GẦN ĐÚNG (thuật toán Sellers 1980: quy hoạch động khoảng cách sửa, khớp bắt đầu ở bất kỳ đâu) — chịu được
 *      khoảng ⌊độ dài/5⌋ lỗi mỗi nhãn ("thira dat so" — "ử" đọc thành "ir" — vẫn là "thửa đất số").
 *   3. SỬA SỐ — trong ô số, o/O→0, l/I/|→1; số kiểu Việt "1.250,5" → 1250.5.
 * Hai mẫu giấy chứng nhận đều đọc được: mẫu cũ (mục đích sử dụng, thời hạn sử dụng) và mẫu theo Luật Đất đai 2024
 * (loại đất, thời hạn). Trường nào không thấy thì để trống — KHÔNG đoán; người dùng sửa / điền tay trước khi đối chiếu.
 *
 * TerraTwin KHÔNG tra sổ địa chính: kết quả chỉ nói chữ trên ảnh nói gì và chỗ nào mâu thuẫn với tin rao. Tình trạng
 * thật (thế chấp mới, tranh chấp, kê biên, quy hoạch) chỉ văn phòng đăng ký đất đai trả lời được.
 */

export type UseGroup = "residential" | "agri" | "rice" | "forest_production" | "forest_protect" | "nonagri" | "other";
export type LandUse = { code: string | null; name: string; group: UseGroup; area_m2: number | null };
export type SoDoFields = {
  so_thua: string | null; to_ban_do: string | null; dien_tich_m2: number | null; dia_chi: string | null;
  uses: LandUse[]; lau_dai: boolean; han: string[];            // han: các ngày hết hạn ISO (YYYY-MM-DD), sớm nhất trước
  hinh_thuc: "rieng" | "chung" | null; so_phat_hanh: string | null; so_vao_so: string | null; chu: string[];
  the_chap: { dang_ky: number; xoa: number }; chuyen_nhuong: number;
  trang_thay_doi: boolean;                                     // có chụp trang "những thay đổi sau khi cấp" không
};
export type FieldKey = "so_thua" | "to_ban_do" | "dien_tich_m2" | "dia_chi" | "uses" | "han" | "hinh_thuc" | "so_phat_hanh" | "chu";
export type Parsed = { fields: SoDoFields; found: Partial<Record<FieldKey, "exact" | "fuzzy">>; looks_like: boolean; n_chars: number };

// Ký hiệu loại đất (Thông tư về bản đồ địa chính) → tên, nhóm. Tên dài trước để "đất ở tại nông thôn" thắng "đất ở".
const USES: [string, string, UseGroup][] = [
  ["ONT", "Đất ở tại nông thôn", "residential"], ["ODT", "Đất ở tại đô thị", "residential"],
  ["LUC", "Đất chuyên trồng lúa nước", "rice"], ["LUK", "Đất trồng lúa nước còn lại", "rice"], ["LUN", "Đất trồng lúa nương", "rice"],
  ["CLN", "Đất trồng cây lâu năm", "agri"], ["BHK", "Đất bằng trồng cây hàng năm khác", "agri"],
  ["NHK", "Đất nương rẫy trồng cây hàng năm khác", "agri"], ["HNK", "Đất trồng cây hàng năm khác", "agri"],
  ["NTS", "Đất nuôi trồng thủy sản", "agri"], ["NKH", "Đất nông nghiệp khác", "agri"], ["LMU", "Đất làm muối", "agri"],
  ["RSX", "Đất rừng sản xuất", "forest_production"], ["RPH", "Đất rừng phòng hộ", "forest_protect"], ["RDD", "Đất rừng đặc dụng", "forest_protect"],
  ["TMD", "Đất thương mại, dịch vụ", "nonagri"], ["SKC", "Đất cơ sở sản xuất phi nông nghiệp", "nonagri"],
  [ "", "Đất ở", "residential"], ["", "Đất trồng lúa", "rice"], ["", "Đất nông nghiệp", "agri"], ["", "Đất vườn", "agri"],
];

/** Gấp chữ: bỏ dấu, đ→d, chữ thường. GIỮ ĐỘ DÀI — ký tự thứ i của bản gấp ứng với ký tự thứ i của bản gốc (đã NFC). */
export function fold(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    let b = ch === "đ" || ch === "Đ" ? "d" : ch.normalize("NFD").replace(/[̀-ͯ]/g, "");
    b = (b[0] ?? " ").toLowerCase();
    out += b.length === 1 ? b : " ";
  }
  return out;
}

/**
 * Sellers (1980): tìm chỗ trong `text` khớp `pat` với ít lần sửa nhất (≤ k). Trả {start, end, dist} của lần khớp đầu tiên
 * có khoảng cách nhỏ nhất kể từ `from`, hoặc null. O(|text|·|pat|) thời gian, O(|pat|) bộ nhớ cho mỗi cột + truy vết start.
 */
export function fuzzyFind(text: string, pat: string, k: number, from = 0): { start: number; end: number; dist: number } | null {
  const m = pat.length;
  let prev = new Array<number>(m + 1), cur = new Array<number>(m + 1);
  let pStart = new Array<number>(m + 1), cStart = new Array<number>(m + 1);
  for (let i = 0; i <= m; i++) { prev[i] = i; pStart[i] = from; }
  let best: { start: number; end: number; dist: number } | null = null;
  for (let j = from; j < text.length; j++) {
    cur[0] = 0; cStart[0] = j + 1;
    for (let i = 1; i <= m; i++) {
      const sub = prev[i - 1] + (pat[i - 1] === text[j] ? 0 : 1);
      const del = prev[i] + 1;          // bỏ một ký tự của text
      const ins = cur[i - 1] + 1;       // thiếu một ký tự của nhãn
      if (sub <= del && sub <= ins) { cur[i] = sub; cStart[i] = pStart[i - 1]; }
      else if (del <= ins) { cur[i] = del; cStart[i] = pStart[i]; }
      else { cur[i] = ins; cStart[i] = cStart[i - 1]; }
    }
    // Lấy lần khớp ÍT LỖI NHẤT trong cả đoạn (lần đầu nếu bằng nhau) — nhãn đọc hỏng ở trước không được thắng nhãn đúng hơn ở sau
    if (cur[m] <= k && (!best || cur[m] < best.dist)) {
      best = { start: cStart[m], end: j + 1, dist: cur[m] };
      if (cur[m] === 0) break;
    }
    [prev, cur] = [cur, prev]; [pStart, cStart] = [cStart, pStart];
  }
  return best;
}

function findLabel(f: string, labels: string[], from = 0): { end: number; exact: boolean; start: number } | null {
  let hit: { end: number; exact: boolean; start: number } | null = null;
  for (const lb of labels) {
    const i = f.indexOf(lb, from);
    if (i >= 0 && (!hit || i < hit.start)) hit = { start: i, end: i + lb.length, exact: true };
  }
  if (hit) return hit;
  for (const lb of labels) {
    const r = fuzzyFind(f, lb, Math.floor(lb.length / 5), from);
    if (r && (!hit || r.start < hit.start)) hit = { start: r.start, end: r.end, exact: r.dist === 0 };
  }
  return hit;
}

/** Phần chữ ngay sau nhãn tới hết dòng (gộp thêm dòng sau nếu dòng này gần như trống). */
function after(src: string, end: number, maxLen = 160): string {
  let s = src.slice(end, end + maxLen);
  const nl = s.indexOf("\n");
  if (nl >= 0) {
    const head = s.slice(0, nl);
    s = head.replace(/[\s:.;,\-–]/g, "").length === 0 ? s.slice(nl + 1).split("\n")[0] : head;   // nhãn cuối dòng, giá trị ở dòng dưới
  }
  return s.replace(/^[\s:.;,\-–]+/, "");
}

const DIGITISH = /[0-9oOlI|]/;
function fixDigits(s: string): string { return s.replace(/[oO]/g, "0").replace(/[lI|]/g, "1"); }

/** Số kiểu Việt: "1.250,5" → 1250.5 · "350,0" → 350 · "1.250" → 1250 · "12.5" → 12.5. */
export function viNumber(raw: string): number | null {
  const s = fixDigits(raw).replace(/\s+/g, "");
  if (!/^\d[\d.,]*$/.test(s)) return null;
  let n: string;
  if (s.includes(".") && s.includes(",")) n = s.replace(/\./g, "").replace(",", ".");
  else if (s.includes(",")) n = s.replace(",", ".");                     // sổ đỏ dùng phẩy thập phân: "350,5"
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) n = s.replace(/\./g, "");
  else n = s;
  const v = parseFloat(n);
  return Number.isFinite(v) ? v : null;
}

function firstInt(seg: string): string | null {
  const m = seg.match(/^[^0-9oOlI|]{0,6}([0-9oOlI|]{1,5})(?![0-9])/);
  if (!m || !/\d/.test(m[1])) return null;
  return String(parseInt(fixDigits(m[1]), 10));
}

/** Diện tích đầu tiên trong đoạn: số rồi m²/m2/rn2. */
function areaIn(seg: string): number | null {
  for (const m of seg.matchAll(/([0-9oOlI|][0-9oOlI|.,\s]{0,12}?)\s*(?:m|rn)\s*[²2]?(?![a-z])/gi)) {
    if (!/\d/.test(m[1])) continue;                  // "o" của một chữ thường, không phải số
    const v = viNumber(m[1].trim());
    if (v != null && v > 0 && v < 10_000_000) return v;
  }
  return null;
}

function isoDate(d: string, mo: string, y: string): string | null {
  const dd = +fixDigits(d), mm = +fixDigits(mo), yy = +fixDigits(y);
  if (!(dd >= 1 && dd <= 31 && mm >= 1 && mm <= 12 && yy >= 1990 && yy <= 2200)) return null;
  return `${yy}-${String(mm).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
}

const FUSES = USES.map(([c, n, g]) => ({ code: c || null, name: n, group: g, f: fold(n) }));

/** Các loại đất trong một đoạn (mục đích sử dụng / loại đất), kèm diện tích từng loại nếu sổ ghi. */
function usesIn(src: string, f: string): LandUse[] {
  const out: LandUse[] = [];
  const taken: [number, number][] = [];
  for (const u of FUSES) {
    let from = 0;
    for (;;) {
      const i = f.indexOf(u.f, from);
      if (i < 0) break;
      from = i + u.f.length;
      const nextCh = f[i + u.f.length] ?? " ";
      if (/[a-z]/.test(nextCh)) continue;                         // "đất ở" không được ăn vào "đất ổn định"
      if (taken.some(([a, b]) => i < b && i + u.f.length > a)) continue;
      taken.push([i, i + u.f.length]);
      const tail = src.slice(i + u.f.length, i + u.f.length + 40);
      const codeHit = tail.match(/^\s*\(?\s*([A-Z]{3})\s*\)?/);
      const area = (/^\s*(?:\([A-Z]{3}\))?\s*[:\-–]?\s*[0-9oOlI|]/.test(tail)) ? areaIn(tail) : null;
      out.push({ code: u.code ?? (codeHit && FUSES.find((x) => x.code === codeHit[1]) ? codeHit[1] : null), name: u.name, group: u.group, area_m2: area });
    }
  }
  // Ký hiệu đứng một mình ("ONT", "CLN") khi tên bị OCR làm hỏng
  for (const m of src.matchAll(/\b(ONT|ODT|LUC|LUK|LUN|CLN|BHK|NHK|HNK|NTS|NKH|LMU|RSX|RPH|RDD|TMD|SKC)\b/g)) {
    if (out.some((u) => u.code === m[1])) continue;
    const u = FUSES.find((x) => x.code === m[1])!;
    out.push({ code: u.code, name: u.name, group: u.group, area_m2: null });
  }
  return out;
}

export function parseSoDo(raw: string): Parsed {
  const src = raw.normalize("NFC").replace(/\r/g, "");
  const f = fold(src);
  const found: Parsed["found"] = {};
  const flds: SoDoFields = {
    so_thua: null, to_ban_do: null, dien_tich_m2: null, dia_chi: null, uses: [], lau_dai: false, han: [], hinh_thuc: null,
    so_phat_hanh: null, so_vao_so: null, chu: [], the_chap: { dang_ky: 0, xoa: 0 }, chuyen_nhuong: 0, trang_thay_doi: false,
  };
  const mark = (k: FieldKey, exact: boolean) => { found[k] = exact ? "exact" : "fuzzy"; };

  const thua = findLabel(f, ["thua dat so", "thua so"]);
  if (thua) { const v = firstInt(after(src, thua.end, 30)); if (v) { flds.so_thua = v; mark("so_thua", thua.exact); } }
  const to = findLabel(f, ["to ban do so", "to ban do"]);
  if (to) { const v = firstInt(after(src, to.end, 30)); if (v) { flds.to_ban_do = v; mark("to_ban_do", to.exact); } }

  const dt = findLabel(f, ["dien tich"]);
  if (dt) { const v = areaIn(src.slice(dt.end, dt.end + 60)); if (v) { flds.dien_tich_m2 = v; mark("dien_tich_m2", dt.exact); } }

  // Địa chỉ THỬA (sau nhãn thửa đất), không phải địa chỉ thường trú của chủ
  for (let from = thua ? thua.end : 0, guard = 0; guard < 4; guard++) {
    const dc = findLabel(f, ["dia chi"], from);
    if (!dc) break;
    if (f.slice(dc.end, dc.end + 14).includes("thuong tru")) { from = dc.end; continue; }
    const v = after(src, dc.end, 140).split(/\s[c-h]\)\s|;\s*(?:dien|diện)/i)[0].trim().replace(/[.;,]+$/, "");
    if (v.length >= 4) { flds.dia_chi = v; mark("dia_chi", dc.exact); }
    break;
  }

  const md = findLabel(f, ["muc dich su dung", "loai dat"]);
  if (md) {
    const seg = src.slice(md.end, md.end + 260), segF = f.slice(md.end, md.end + 260);
    const stop = segF.search(/thoi han|hinh thuc|nguon goc|\n\s*[g-h]\)/);
    const s2 = stop > 0 ? seg.slice(0, stop) : seg, f2 = stop > 0 ? segF.slice(0, stop) : segF;
    flds.uses = usesIn(s2, f2);
    if (flds.uses.length) mark("uses", md.exact);
  }
  if (!flds.uses.length) { flds.uses = usesIn(src, f); if (flds.uses.length) found.uses = "fuzzy"; }

  const th = findLabel(f, ["thoi han su dung", "thoi han"]);
  if (th) {
    const seg = src.slice(th.end, th.end + 220), segF = f.slice(th.end, th.end + 220);
    const stop = segF.search(/nguon goc|hinh thuc|\n\s*[h-i]\)/);
    const s2 = stop > 0 ? seg.slice(0, stop) : seg, f2 = stop > 0 ? segF.slice(0, stop) : segF;
    flds.lau_dai = /lau dai/.test(f2);
    const ds: string[] = [];
    for (const m of s2.matchAll(/([0-9oOlI]{1,2})\s*[/.\-]\s*([0-9oOlI]{1,2})\s*[/.\-]\s*([0-9oOlI]{4})/g)) {
      const d = isoDate(m[1], m[2], m[3]); if (d) ds.push(d);
    }
    if (!ds.length) for (const m of f2.matchAll(/nam\s+(\d{4})/g)) { const d = isoDate("31", "12", m[1]); if (d) ds.push(d); }
    flds.han = ds.sort();
    if (flds.lau_dai || ds.length) mark("han", th.exact);
  }

  const ht = findLabel(f, ["hinh thuc su dung"]);
  if (ht) {
    const segF = f.slice(ht.end, ht.end + 90).split("\n").slice(0, 2).join(" ");
    const shared = segF.match(/chung\s*[:\-]?\s*([0-9][0-9.,]*)/);
    if ((shared && (viNumber(shared[1]) ?? 0) > 0) || (/chung/.test(segF) && !/rieng/.test(segF))) flds.hinh_thuc = "chung";
    else if (/rieng/.test(segF)) flds.hinh_thuc = "rieng";
    if (flds.hinh_thuc) mark("hinh_thuc", ht.exact);
  }

  const seri = src.match(/\b([A-Z]{2})\s?(\d{6})\b/);
  if (seri) { flds.so_phat_hanh = `${seri[1]} ${seri[2]}`; found.so_phat_hanh = "exact"; }
  const vs = findLabel(f, ["so vao so cap"]);
  if (vs) { const m = after(src, vs.end, 40).match(/[A-Z]{1,3}\s?[0-9oOlI]{3,7}/); if (m) flds.so_vao_so = m[0].replace(/\s+/g, " "); }

  // Tên chủ: "Ông: NGUYỄN VĂN AN" — chữ IN HOA trên CÙNG dòng (không tràn sang "CCCD" dòng dưới). Chỉ ở trên máy.
  for (const m of src.matchAll(/(?:^|[\s,;(])(?:[Ôô]ng|[Bb]à|ÔNG|BÀ|Ong|Ba)(?!\p{L})[ \t]*[:.]?[ \t]*((?:\p{Lu}+[ \t]+){1,5}\p{Lu}+)(?!\p{L})/gu)) {
    const name = m[1].replace(/\s+/g, " ").trim();
    if (name.length >= 5 && !flds.chu.includes(name)) flds.chu.push(name);
    if (flds.chu.length >= 3) break;
  }
  if (flds.chu.length) found.chu = "exact";

  // Trang "những thay đổi sau khi cấp": đăng ký thế chấp và xoá đăng ký thế chấp, chuyển nhượng
  // Đếm theo DÒNG ghi chép: "Đăng ký thế chấp … theo Hợp đồng thế chấp số 12" là MỘT lần đăng ký; dòng có "xoá"/"giải chấp" là xoá.
  let dk = 0, xoa = 0;
  for (const line of f.split("\n")) {
    if (/xoa\s+(?:dang ky\s+)?the chap|giai chap|giai the chap/.test(line)) xoa++;
    else if (/the chap/.test(line)) dk++;
  }
  flds.the_chap = { dang_ky: dk, xoa };
  flds.chuyen_nhuong = (f.match(/chuyen nhuong cho/g) ?? []).length;
  flds.trang_thay_doi = /nhung thay doi|thay doi sau khi cap/.test(f) || dk + xoa + flds.chuyen_nhuong > 0;

  const hits = ["giay chung nhan", "quyen su dung dat", "thua dat", "to ban do", "dien tich"].filter((w) => f.includes(w)).length;
  return { fields: flds, found, looks_like: hits >= 2, n_chars: src.replace(/\s/g, "").length };
}

// ─────────────────────────────────── ĐỐI CHIẾU CHO NGƯỜI MUA ───────────────────────────────────
export type Level = "ok" | "warn" | "bad" | "unk";
export type Check = { id: string; level: Level; title: string; why: string };
export type Context = { listingAreaM2?: number | null; listingThoCu?: boolean; measuredAreaM2?: number | null; seller?: string; today?: Date };
export type Verdict = { signal: "stop" | "check" | "clear"; checks: Check[]; resM2: number | null; totalM2: number | null };

type T = (vi: string, en: string) => string;
const fmt = (n: number) => Math.round(n).toLocaleString("vi-VN");
const dmy = (iso: string) => iso.split("-").reverse().join("/");

export function assess(fl: SoDoFields, ctx: Context, t: T): Verdict {
  const out: Check[] = [];
  const today = ctx.today ?? new Date();
  const total = fl.dien_tich_m2 ?? (fl.uses.every((u) => u.area_m2) && fl.uses.length ? fl.uses.reduce((s, u) => s + (u.area_m2 ?? 0), 0) : null);
  const res = fl.uses.filter((u) => u.group === "residential");
  const resM2 = res.length ? (res.every((u) => u.area_m2 != null) ? res.reduce((s, u) => s + (u.area_m2 ?? 0), 0) : (fl.uses.length === 1 ? total : null)) : 0;
  const other = fl.uses.filter((u) => u.group !== "residential");
  const otherNames = [...new Set(other.map((u) => u.name.toLowerCase()))].join(", ");

  // 1. Loại đất — điều quyết định có xây nhà được không
  if (!fl.uses.length) {
    out.push({ id: "use", level: "unk", title: t("Chưa đọc được loại đất", "Land type not read"),
      why: t("Điền ô loại đất (mục đích sử dụng) bên trên — đây là điều quan trọng nhất: đất ở mới xây nhà được.",
             "Fill in the land type above — it is the key point: only residential land can be built on.") });
  } else if (fl.uses.some((u) => u.group === "forest_protect")) {
    out.push({ id: "use", level: "bad", title: t("Đất rừng phòng hộ / đặc dụng", "Protection / special-use forest land"),
      why: t("Loại đất bị hạn chế chuyển nhượng và không được xây nhà. Rủi ro pháp lý rất cao — đừng đặt cọc.",
             "Transfers are restricted and building is not allowed. Very high legal risk — do not pay a deposit.") });
  } else if (!res.length) {
    const rice = fl.uses.some((u) => u.group === "rice");
    out.push({ id: "use", level: ctx.listingThoCu ? "bad" : "warn",
      title: ctx.listingThoCu ? t("Tin rao nói thổ cư nhưng sổ KHÔNG có đất ở", "The listing says residential but the certificate has NO residential land")
                              : t(`Không có đất ở — ${otherNames}`, `No residential land — ${otherNames}`),
      why: t(`Không được xây nhà ở khi chưa được cơ quan nhà nước cho chuyển mục đích và nộp tiền sử dụng đất.${rice ? " Đất trồng lúa chỉ chuyển được khi nằm trong kế hoạch sử dụng đất của địa phương — rất khó." : ""} Hỏi UBND xã/phường trước khi trả giá như đất ở.`,
             `No house may be built until the state approves a change of use and the land-use fee is paid.${rice ? " Rice land can only be converted if the local land-use plan allows it — hard." : ""} Ask the commune office before paying a residential price.`) });
  } else if (other.length) {
    const part = resM2 != null && total ? ` ${fmt(resM2)} / ${fmt(total)} m²` : "";
    out.push({ id: "use", level: ctx.listingThoCu && resM2 != null && total != null && resM2 < total * 0.97 ? "bad" : "warn",
      title: t(`Chỉ một phần là đất ở —${part || " có cả " + otherNames}`, `Only part is residential —${part || " also " + otherNames}`),
      why: t(`Phần còn lại là ${otherNames}: không xây nhà trên phần đó nếu chưa chuyển mục đích.${ctx.listingThoCu ? " Tin rao nói thổ cư — trả giá theo phần đất ở thật, không theo cả mảnh." : ""}`,
             `The rest is ${otherNames}: no building there without a change of use.${ctx.listingThoCu ? " The listing claims residential — price by the real residential part, not the whole plot." : ""}`) });
  } else {
    out.push({ id: "use", level: "ok", title: t(`Đất ở${resM2 ? ` — ${fmt(resM2)} m²` : ""}`, `Residential land${resM2 ? ` — ${fmt(resM2)} m²` : ""}`),
      why: t("Xây nhà được (vẫn cần giấy phép xây dựng nơi bắt buộc, và đúng quy hoạch).", "A house can be built (a building permit may still be needed, and zoning applies).") });
  }

  // Trường then chốt chưa có → "chưa đủ để kết luận", không bao giờ ra "khớp" từ một ảnh chụp thiếu (rà mã PR #149)
  if (!total) out.push({ id: "area", level: "unk", title: t("Chưa có diện tích trên sổ", "Certificate area missing"),
    why: t("Điền ô diện tích ở bước 2 — chưa có thì không đối chiếu được với tin rao.", "Fill in the area in step 2 — needed to compare with the listing.") });

  // 2. Thời hạn
  if (fl.han.length) {
    const end = new Date(fl.han[0] + "T00:00:00");
    const yrs = (end.getTime() - today.getTime()) / (365.25 * 864e5);
    out.push(yrs < 0
      ? { id: "term", level: "warn", title: t(`Thời hạn ghi trên sổ đã qua (${dmy(fl.han[0])})`, `The term on the certificate has passed (${dmy(fl.han[0])})`),
          why: t("Hỏi văn phòng đăng ký đất đai đã gia hạn / xác nhận tiếp tục sử dụng chưa — có giấy xác nhận mới ký.", "Ask the land registration office whether it was extended — sign only with written confirmation.") }
      : yrs < 5
        ? { id: "term", level: "warn", title: t(`Còn khoảng ${Math.max(0, Math.floor(yrs))} năm (${dmy(fl.han[0])})`, `About ${Math.max(0, Math.floor(yrs))} years left (${dmy(fl.han[0])})`),
            why: t("Phần đất có thời hạn sắp hết — giá phải tính tới việc gia hạn.", "The fixed-term part ends soon — the price should account for renewal.") }
        : { id: "term", level: "ok", title: t(`Thời hạn tới ${dmy(fl.han[0])}${fl.lau_dai ? " (phần đất ở lâu dài)" : ""}`, `Term until ${dmy(fl.han[0])}${fl.lau_dai ? " (residential part indefinite)" : ""}`),
            why: t("Còn đủ dài.", "Long enough.") });
  } else if (fl.lau_dai) {
    out.push({ id: "term", level: "ok", title: t("Sử dụng lâu dài", "Indefinite term"), why: t("Không có hạn phải gia hạn.", "No renewal needed.") });
  } else {
    out.push({ id: "term", level: "unk", title: t("Chưa đọc được thời hạn sử dụng", "Term not read"),
      why: t("Điền ở bước 2 (“Lâu dài” hoặc ngày hết hạn).", "Fill it in at step 2 (“Lâu dài” or the end date).") });
  }

  // 3. Sử dụng chung
  if (fl.hinh_thuc === "chung") out.push({ id: "shared", level: "warn", title: t("Sử dụng chung", "Shared ownership"),
    why: t("Khi bán phải có đủ chữ ký (hoặc uỷ quyền công chứng) của MỌI người có tên trên sổ.", "Every person named on the certificate must sign (or give notarised authority).") });

  // 4. Diện tích: sổ ↔ tin rao, sổ ↔ ranh đo trên bản đồ
  if (total && ctx.listingAreaM2) {
    const d = (ctx.listingAreaM2 - total) / total * 100;
    const lv: Level = Math.abs(d) <= 3 ? "ok" : Math.abs(d) <= 10 ? "warn" : "bad";
    out.push({ id: "area_listing", level: lv, title: t(`Tin rao ${fmt(ctx.listingAreaM2)} m² · sổ ${fmt(total)} m²`, `Listing ${fmt(ctx.listingAreaM2)} m² · certificate ${fmt(total)} m²`),
      why: lv === "ok" ? t("Khớp.", "Consistent.")
        : t(`Lệch ${Math.abs(d).toFixed(0)}%${d > 0 ? " — tin rao ghi NHIỀU hơn sổ; hợp đồng chỉ ghi được diện tích trên sổ." : " — tin ghi ít hơn sổ; hỏi phần còn lại ở đâu."}`,
            `${Math.abs(d).toFixed(0)}% off${d > 0 ? " — the listing claims MORE than the certificate; the contract can only state the certificate area." : " — the listing says less; ask where the rest is."}`) });
  }
  if (total && ctx.measuredAreaM2) {
    const d = Math.abs(ctx.measuredAreaM2 - total) / total * 100;
    out.push({ id: "area_map", level: d <= 15 ? "ok" : d <= 30 ? "warn" : "bad",
      title: t(`Ranh vẽ trên bản đồ ~${fmt(ctx.measuredAreaM2)} m² · sổ ${fmt(total)} m²`, `Boundary drawn on the map ~${fmt(ctx.measuredAreaM2)} m² · certificate ${fmt(total)} m²`),
      why: d <= 15 ? t("Cỡ khớp (ranh vẽ tay lệch được vài chục m²).", "Roughly consistent (a hand-drawn boundary is off by tens of m²).")
                   : t("Lệch nhiều — có thể sổ không phải của mảnh đang xem, hoặc đất đã bị lấn / tách thửa. Đo lại tại chỗ cùng cán bộ địa chính.",
                       "Large gap — the certificate may be for another plot, or the land was encroached / split. Re-measure with the cadastral officer.") });
  }

  // 5. Thế chấp, chuyển nhượng trên trang "những thay đổi"
  if (fl.the_chap.dang_ky > 0 || fl.the_chap.xoa > 0) {
    const open = fl.the_chap.dang_ky > fl.the_chap.xoa;
    out.push({ id: "mortgage", level: open ? "bad" : "ok",
      title: open ? t("Sổ có ghi thế chấp, chưa thấy dòng xoá", "Mortgage recorded, no release seen") : t("Thế chấp đã được xoá", "Mortgage released"),
      why: open ? t("Không đặt cọc khi sổ còn thế chấp ngân hàng. Đòi xem dòng “xoá đăng ký thế chấp” có dấu của văn phòng đăng ký.",
                    "Do not pay a deposit while the land is mortgaged. Ask for the stamped “mortgage release” entry.")
                : t(`Thấy ${fl.the_chap.xoa} dòng xoá thế chấp trên ảnh. Vẫn hỏi văn phòng đăng ký xem có thế chấp mới chưa ghi lên sổ.`,
                    `${fl.the_chap.xoa} release entr${fl.the_chap.xoa > 1 ? "ies" : "y"} on the photo. Still ask the office about newer mortgages not yet on the paper.`) });
  }
  if (!fl.trang_thay_doi) out.push({ id: "changes", level: "unk", title: t("Chưa có trang “những thay đổi sau khi cấp”", "No “changes after issue” page yet"),
    why: t("Thế chấp, sang tên, tách thửa ghi ở trang đó — chụp thêm trang ấy thì mới soi được.", "Mortgages, transfers and splits are written there — add a photo of it to check them.") });
  if (fl.chuyen_nhuong > 0) out.push({ id: "transfer", level: "warn", title: t("Sổ đã từng sang tên", "The certificate has been transferred before"),
    why: t("Người có quyền bán là người đứng tên MỚI NHẤT ở trang những thay đổi — không phải tên ở trang đầu.", "The right seller is the LATEST name on the changes page — not the one on the first page.") });

  // 6. Người bán ↔ người đứng tên
  if (ctx.seller && ctx.seller.trim() && fl.chu.length) {
    const tok = (s: string) => new Set(fold(s).split(/\s+/).filter(Boolean));
    const sel = tok(ctx.seller);
    // Tỉ lệ chữ trong tên người đứng tên có mặt trong tên người bán — "An" không được coi là khớp "NGUYỄN VĂN AN"
    const best = Math.max(...fl.chu.map((c) => { const a = tok(c); let k = 0; a.forEach((w) => { if (sel.has(w)) k++; }); return k / Math.max(1, a.size); }));
    out.push(best >= 0.99
      ? { id: "seller", level: "ok", title: t("Người bán trùng tên người đứng tên", "Seller matches the named holder"), why: t("Vẫn đối chiếu căn cước gốc khi ký.", "Still check the original ID card when signing.") }
      : best >= 0.5
      ? { id: "seller", level: "warn", title: t("Tên người bán chỉ trùng một phần", "The seller's name only partly matches"),
          why: t("Hỏi rõ quan hệ với người đứng tên; chỉ ký khi người đứng tên ký hoặc có uỷ quyền công chứng.", "Ask how they relate to the holder; sign only with the holder or a notarised power of attorney.") }
      : { id: "seller", level: "bad", title: t("Người bán KHÔNG phải người đứng tên trên sổ", "The seller is NOT the named holder"),
          why: t("Chỉ ký khi có người đứng tên ký, hoặc hợp đồng uỷ quyền đã công chứng. Cò đất thường bán đất không phải của mình.",
                 "Sign only with the named holder, or a notarised power of attorney. Brokers often sell land that is not theirs.") });
  }

  const signal = out.some((c) => c.level === "bad") ? "stop" : out.some((c) => c.level === "warn" || c.level === "unk") ? "check" : "clear";
  return { signal, checks: out, resM2: resM2 ?? null, totalM2: total ?? null };
}

/** Câu tin rao có nói "thổ cư" / "đất ở" không (để biết phải soi phần đất ở). */
export function claimsThoCu(listing: string): boolean {
  const f = fold(listing.normalize("NFC"));
  for (const m of f.matchAll(/tho\s*cu|dat\s*o\b|full\s*tc|\btc\s*100|100\s*%?\s*tc/g)) {
    const before = f.slice(Math.max(0, m.index! - 24), m.index!);
    // "không phải đất ở", "chưa lên thổ cư", "không có thổ cư", "chưa có sổ thổ cư" — câu PHỦ ĐỊNH không phải lời rao
    if (/(?:khong|chua)(?:\s+(?:phai|co|len|duoc|chuyen|so|la))*\s*$/.test(before)) continue;
    return true;
  }
  return false;
}
