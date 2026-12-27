/**
 * v1.57.0 — PHỤ LỤC ĐIỀU KIỆN ĐẶT CỌC. Biến các điểm vênh TerraTwin tìm thấy (sổ đỏ ↔ tin rao ↔ bản đồ) thành điều khoản
 * HOÀN CỌC / PHẠT CỌC cụ thể để người mua đưa vào giấy đặt cọc — thay vì chỉ đọc một danh sách cảnh báo.
 *
 * Căn cứ: Điều 328 Bộ luật Dân sự 2015 — bên nhận cọc từ chối giao kết thì trả cọc + một khoản tương đương (phạt cọc), "trừ
 * trường hợp có thỏa thuận khác". Phụ lục dùng đúng chỗ “thỏa thuận khác” đó: điều kiện khách quan không đạt → hoàn cọc, không
 * ai bị phạt; bên bán không làm điều đã cam kết (xoá thế chấp đúng hạn) → trả cọc + phạt cọc.
 * Đây là BẢN THAM KHẢO do máy soạn từ số liệu, không phải tư vấn pháp lý — giao diện ghi rõ phải nhờ công chứng viên / luật sư.
 */
import type { SoDoFields } from "./soDo";

// bỏ dấu + chữ thường để so tên (chỉ nhập KIỂU từ soDo — Node chạy thẳng .ts trong bài kiểm không nhập được giá trị không đuôi)
const fold = (x: string) => x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[đĐ]/g, "d").toLowerCase();

export type TermSource = "so" | "tin" | "chung";
export type Term = { id: string; src: TermSource; level: "bad" | "warn" | "base"; title: string; text: string; on: boolean };

/** Dữ liệu chuyển sang /dat-coc (sessionStorage) — từ /so-do và/hoặc phiếu kiểm tin rao. */
export type DepositInput = {
  key?: string | null;          // thửa (lat,lon) của dữ liệu — khác thửa thì KHÔNG trộn (rà mã PR #150)
  so?: { fields: SoDoFields; listingAreaM2: number | null; listingThoCu: boolean; measuredAreaM2: number | null; seller: string; resM2: number | null; totalM2: number | null } | null;
  tin?: { zoning: "red" | "amber" | null; paper: string[]; lat: number; lon: number; place?: string | null } | null;
};

const KEY = "tt-dat-coc";
/** Ghi dữ liệu cho /dat-coc. Chỉ GỘP với dữ liệu cũ khi cùng một thửa đã biết; còn lại THAY hẳn — không trộn sổ thửa này với
 *  tin rao thửa khác (rà mã PR #150). */
export function saveDeposit(patch: DepositInput, key: string | null): void {
  try {
    const cur = loadDeposit();
    const next = key && cur.key === key ? { ...cur, ...patch, key } : { ...patch, key };
    sessionStorage.setItem(KEY, JSON.stringify(next));
  } catch { /* chế độ riêng tư */ }
}
export function loadDeposit(): DepositInput {
  try { return JSON.parse(sessionStorage.getItem(KEY) || "{}") as DepositInput; } catch { return {}; }
}

const n0 = (v: number) => Math.round(v).toLocaleString("vi-VN");
const dmy = (iso: string) => iso.split("-").reverse().join("/");
const HOAN = "Bên B hoàn trả toàn bộ tiền đặt cọc cho Bên A trong 03 ngày làm việc; phụ lục và hợp đồng đặt cọc chấm dứt, không bên nào bị phạt cọc.";
const PHAT = "Bên B trả lại tiền đặt cọc và một khoản tiền tương đương giá trị tiền đặt cọc (phạt cọc theo Điều 328 Bộ luật Dân sự 2015) trong 03 ngày làm việc.";

/** Danh sách điều khoản theo dữ liệu có được. `hanCongChung` = ngày hai bên hẹn công chứng (YYYY-MM-DD) hoặc rỗng. */
export function buildTerms(inp: DepositInput, hanCongChung: string): Term[] {
  const han = hanCongChung ? `ngày ${dmy(hanCongChung)}` : "ngày hai bên hẹn ký hợp đồng chuyển nhượng tại tổ chức hành nghề công chứng";
  const out: Term[] = [];
  const f = inp.so?.fields;
  const id = f && (f.so_thua || f.to_ban_do || f.so_phat_hanh)
    ? `thửa đất số ${f.so_thua ?? "…"}, tờ bản đồ số ${f.to_ban_do ?? "…"}${f.so_phat_hanh ? `, Giấy chứng nhận số phát hành ${f.so_phat_hanh}` : ""}${f.dia_chi ? `, địa chỉ ${f.dia_chi}` : ""}`
    : "thửa đất nêu tại hợp đồng đặt cọc";

  out.push({ id: "goc", src: "chung", level: "base", on: true, title: "Giấy tờ gốc",
    text: `Trước ${han}, Bên B xuất trình bản gốc Giấy chứng nhận của ${id} và giấy tờ tuỳ thân bản gốc của người đứng tên. Không xuất trình được: ${HOAN}` });
  out.push({ id: "tra-cuu", src: "chung", level: "base", on: true, title: "Tra cứu tại Văn phòng đăng ký đất đai",
    text: `Bên A được tra cứu thông tin thửa đất tại Văn phòng đăng ký đất đai trước ${han}. Nếu kết quả cho thấy thửa đất đang có tranh chấp, bị kê biên, bị ngăn chặn giao dịch, hoặc thuộc khu vực đã có quyết định thu hồi đất: ${HOAN}` });

  if (f && inp.so) {
    const s = inp.so;
    const res = f.uses.filter((u) => u.group === "residential");
    const other = [...new Set(f.uses.filter((u) => u.group !== "residential").map((u) => u.name.toLowerCase()))].join(", ");
    const forest = f.uses.some((u) => u.group === "forest_protect");
    if (f.the_chap.dang_ky > f.the_chap.xoa) {
      out.push({ id: "the-chap", src: "so", level: "bad", on: true, title: "Xoá thế chấp trước công chứng",
        text: `Giấy chứng nhận đang ghi đăng ký thế chấp chưa có dòng xoá. Bên B cam kết hoàn tất thủ tục xoá đăng ký thế chấp và xuất trình Giấy chứng nhận đã ghi xoá thế chấp trước ${han}. Quá hạn mà chưa xoá: ${PHAT}` });
    }
    if (forest) {
      // rừng phòng hộ / đặc dụng: KHÔNG phải chuyện chuyển mục đích — bị hạn chế chuyển nhượng (rà mã PR #150)
      out.push({ id: "rung", src: "so", level: "bad", on: true, title: "Đất rừng phòng hộ / đặc dụng",
        text: `Theo Giấy chứng nhận, thửa đất có ${other}, loại đất bị hạn chế chuyển nhượng. Trước ${han}, Bên B xuất trình văn bản của cơ quan nhà nước có thẩm quyền xác nhận thửa đất được phép chuyển nhượng cho Bên A. Không có: ${HOAN}` });
    } else if (res.length === 0 && f.uses.length) {
      out.push({ id: "dat-o", src: "so", level: s.listingThoCu ? "bad" : "warn", on: true, title: "Thửa đất chưa phải đất ở",
        text: s.listingThoCu
          ? `Theo Giấy chứng nhận, thửa đất là ${other}, không có đất ở, khác với nội dung rao bán “thổ cư”. Giá chuyển nhượng đã thoả thuận chỉ áp dụng nếu trước ${han} Bên B xuất trình quyết định cho phép chuyển mục đích sang đất ở của cơ quan nhà nước có thẩm quyền và chứng từ đã nộp tiền sử dụng đất. Không có: ${HOAN}`
          : `Hai bên xác nhận: theo Giấy chứng nhận, thửa đất là ${other}, chưa phải đất ở; giá chuyển nhượng không tính theo giá đất ở. Nếu Bên B đã hứa lo chuyển mục đích sang đất ở, việc đó phải xong trước ${han}; không xong: ${HOAN}` });
    } else if (res.length && other) {
      const known = s.resM2 != null && s.totalM2;
      out.push({ id: "dat-o", src: "so", level: s.listingThoCu ? "bad" : "warn", on: true,
        title: known ? `Đất ở chỉ ${n0(s.resM2!)} / ${n0(s.totalM2!)} m²` : "Chỉ một phần là đất ở",
        text: known
          ? `Hai bên xác nhận: theo Giấy chứng nhận, diện tích đất ở là ${n0(s.resM2!)} m²; phần còn lại ${n0(s.totalM2! - s.resM2!)} m² là ${other}${s.listingThoCu ? ", không phải toàn bộ là “thổ cư” như nội dung rao bán" : ""}. Giá chuyển nhượng được thoả thuận trên cơ sở này. Nếu tra cứu cho thấy diện tích đất ở nhỏ hơn ${n0(s.resM2!)} m²: ${HOAN}`
          : `Hai bên xác nhận: theo Giấy chứng nhận, thửa đất gồm đất ở …… m² và ${other} …… m²${s.listingThoCu ? ", không phải toàn bộ là “thổ cư” như nội dung rao bán" : ""}. Giá chuyển nhượng được thoả thuận trên cơ sở diện tích đất ở này. Nếu tra cứu cho thấy diện tích đất ở nhỏ hơn số đã ghi: ${HOAN}` });
    }
    if (f.hinh_thuc === "chung") {
      out.push({ id: "chung", src: "so", level: "warn", on: true, title: "Đủ chữ ký người sử dụng chung",
        text: `Thửa đất thuộc quyền sử dụng chung. Hợp đồng chuyển nhượng phải có chữ ký của tất cả những người có tên trên Giấy chứng nhận, hoặc người được họ uỷ quyền bằng văn bản công chứng. Thiếu bất kỳ chữ ký nào tại buổi công chứng: ${HOAN}` });
    }
    // Sổ đã sang tên: tên ở trang đầu KHÔNG còn là người có quyền bán — không ghi tên, ghi "người nhận chuyển nhượng mới nhất"
    const holder = !f.chuyen_nhuong && f.chu.length ? f.chu.join(", ") : null;
    // So tên người bán với người đứng tên đúng như assess(): trùng hết các chữ của tên người đứng tên mới là khớp
    const tok = (x: string) => new Set(fold(x).split(/\s+/).filter(Boolean));
    const sel = tok(s.seller || "");
    const match = holder ? Math.max(...f.chu.map((c) => { const a = tok(c); let k = 0; a.forEach((w) => { if (sel.has(w)) k++; }); return k / Math.max(1, a.size); })) : 0;
    out.push({ id: "nguoi-ban", src: "so", level: f.chuyen_nhuong || (s.seller && holder && match < 0.99) ? "warn" : "base", on: true, title: "Người nhận cọc là người đứng tên",
      text: `Người nhận tiền đặt cọc phải là ${f.chuyen_nhuong ? "người nhận chuyển nhượng được ghi MỚI NHẤT tại trang những thay đổi sau khi cấp Giấy chứng nhận" : `người đứng tên trên Giấy chứng nhận${holder ? ` (${holder})` : ""}`}, hoặc người được uỷ quyền bằng văn bản công chứng còn hiệu lực có nội dung nhận đặt cọc và chuyển nhượng. Không đúng: ${HOAN}` });
    if (f.han.length) {                         // đất ở lâu dài + phần có hạn trên cùng sổ: phần có hạn vẫn phải soi (rà mã PR #150)
      const end = new Date(f.han[0] + "T00:00:00");
      if (end.getTime() < Date.now() + 5 * 365.25 * 864e5) {
        out.push({ id: "thoi-han", src: "so", level: "warn", on: true, title: `Thời hạn sử dụng ${dmy(f.han[0])}`,
          text: `Thời hạn sử dụng đất ghi trên Giấy chứng nhận là đến ${dmy(f.han[0])}. Bên B cung cấp văn bản của cơ quan có thẩm quyền xác nhận thời hạn được gia hạn / điều chỉnh (nếu đã hết hoặc sắp hết) trước ${han}. Không có: ${HOAN}` });
      }
    }
    const tot = s.totalM2 ?? f.dien_tich_m2;
    if (tot) {
      // Lệch diện tích được GHI RA trong điều khoản, không chỉ tô màu (rà mã PR #150)
      const lst = s.listingAreaM2 && Math.abs(s.listingAreaM2 - tot) / tot > 0.03 ? s.listingAreaM2 : null;
      const map = s.measuredAreaM2 && Math.abs(s.measuredAreaM2 - tot) / tot > 0.15 ? s.measuredAreaM2 : null;
      const gap = [lst ? `tin rao ghi ${n0(lst)} m²` : "", map ? `ranh vẽ trên bản đồ khoảng ${n0(map)} m²` : ""].filter(Boolean).join(", ");
      out.push({ id: "do-dac", src: "so", level: gap ? "warn" : "base", on: true, title: gap ? `Diện tích lệch: sổ ${n0(tot)} m²` : "Đo đạc thực địa",
        text: `${gap ? `Giấy chứng nhận ghi ${n0(tot)} m² trong khi ${gap}. Hai bên xác nhận diện tích chuyển nhượng là diện tích trên Giấy chứng nhận, và giá đã thoả thuận tính trên diện tích này. ` : ""}Trước ${han}, hai bên cùng thuê đơn vị đo đạc có giấy phép đo thực địa thửa đất. Nếu diện tích thực tế nhỏ hơn ${n0(tot)} m² ghi trên Giấy chứng nhận quá 5 %, giá chuyển nhượng giảm tương ứng theo đơn giá trên mỗi m², hoặc Bên A được chọn chấm dứt: ${HOAN}` });
    }
  }
  if (inp.tin?.zoning) {
    out.push({ id: "quy-hoach", src: "tin", level: inp.tin.zoning === "red" ? "bad" : "warn", on: true, title: "Thông tin quy hoạch",
      text: `Trước ${han}, Bên A được đề nghị cơ quan có thẩm quyền cung cấp thông tin quy hoạch sử dụng đất của thửa đất. Nếu thửa đất nằm trong quy hoạch làm đường, công trình công cộng hoặc khu vực sẽ thu hồi: ${HOAN}` });
  }
  if (inp.tin?.paper?.length) {
    out.push({ id: "giay-to", src: "tin", level: "warn", on: true, title: "Lời rao về giấy tờ",
      text: `Tin rao có nội dung “${inp.tin.paper.slice(0, 3).join("; ")}”. Bên B cam kết tình trạng giấy tờ đúng như Giấy chứng nhận bản gốc xuất trình tại Điều về giấy tờ gốc; mọi giấy tờ viết tay, vi bằng, “sổ chung”, “sổ đang chờ cấp” không thay thế Giấy chứng nhận. Sai cam kết: ${PHAT}` });
  }
  return out;
}

/** Văn bản thuần của phụ lục (để chép / tải .doc). */
export function plainText(terms: Term[], meta: { benA: string; benB: string; tien: string; han: string; noi: string }): string {
  const on = terms.filter((x) => x.on);
  return [
    "PHỤ LỤC ĐIỀU KIỆN KÈM HỢP ĐỒNG ĐẶT CỌC",
    "(Bản tham khảo do TerraTwin soạn từ số liệu kiểm tra — nhờ công chứng viên hoặc luật sư xem lại trước khi ký)",
    "",
    `Bên đặt cọc (Bên A): ${meta.benA || "………………………………"}`,
    `Bên nhận đặt cọc (Bên B): ${meta.benB || "………………………………"}`,
    `Số tiền đặt cọc: ${meta.tien || "………………"} đồng`,
    "",
    ...on.map((x, i) => `Điều ${i + 1}. ${x.title}\n${x.text}`),
    "",
    `Điều ${on.length + 1}. Hiệu lực`,
    "Phụ lục này là bộ phận không tách rời của hợp đồng đặt cọc; nội dung nào khác với hợp đồng đặt cọc thì áp dụng phụ lục này.",
    "",
    `${meta.noi || "……………"}, ngày …… tháng …… năm ……`,
    "BÊN A                                   BÊN B",
    "(Ký, ghi rõ họ tên)                      (Ký, ghi rõ họ tên)",
  ].join("\n");
}
