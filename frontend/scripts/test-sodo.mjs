// Test đọc sổ đỏ từ chữ OCR + đối chiếu cho người mua (lib/soDo.ts, v1.54.0) — Node 22 bỏ kiểu TypeScript, không thư viện test.
// Chữ mẫu dưới đây là chữ GIẢ LẬP theo bố cục giấy chứng nhận (tên người, số thửa bịa), có cài lỗi OCR thường gặp.
import assert from "node:assert/strict";
import { assess, claimsThoCu, fold, fuzzyFind, parseSoDo, viNumber } from "../lib/soDo.ts";

const t = (vi) => vi;
const today = new Date("2026-12-27T00:00:00");

// 1. gấp chữ giữ độ dài
const s = "Thửa đất số: 245 — Đất ở tại nông thôn";
assert.equal(fold(s).length, s.length);
assert.equal(fold("Đất ỞỒ"), "dat oo");

// 2. Sellers: nhãn sai 1 chữ vẫn thấy, sai nhiều thì không
assert.ok(fuzzyFind("a) thira dat so: 245", "thua dat so", 2));
assert.equal(fuzzyFind("a) thira dat so: 245", "thua dat so", 1), null);
assert.equal(fuzzyFind("abc xyz", "thua dat so", 1), null);
assert.equal(fuzzyFind("xx thua dat so 1", "thua dat so", 1).start, 3);

// 3. số kiểu Việt
assert.equal(viNumber("1.250,5"), 1250.5);
assert.equal(viNumber("350,0"), 350);
assert.equal(viNumber("1.250"), 1250);
assert.equal(viNumber("3O5"), 305);

// 4. mẫu cũ, chữ sạch, nhiều mục đích
const OLD = `GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT
I. Người sử dụng đất
Ông: NGUYỄN VĂN AN, sinh năm 1970
CMND số 012345678, Địa chỉ thường trú: thôn Đông, xã Tân Phú
II. Thửa đất
a) Thửa đất số: 245 , tờ bản đồ số: 12
b) Địa chỉ: ấp Tân Hòa, xã Tân Phú, huyện Châu Thành
c) Diện tích: 350,0 m² (Bằng chữ: Ba trăm năm mươi mét vuông)
d) Hình thức sử dụng: Riêng: 350 m²; Chung: không m²
e) Mục đích sử dụng: Đất ở tại nông thôn: 100 m²; Đất trồng cây lâu năm: 250 m²
g) Thời hạn sử dụng: Đất ở: Lâu dài; Đất trồng cây lâu năm: đến ngày 15/10/2043
h) Nguồn gốc sử dụng: Công nhận QSDĐ như giao đất có thu tiền sử dụng đất
BX 123456   Số vào sổ cấp GCN: CH 01234`;
const a = parseSoDo(OLD);
assert.ok(a.looks_like);
assert.equal(a.fields.so_thua, "245");
assert.equal(a.fields.to_ban_do, "12");
assert.equal(a.fields.dien_tich_m2, 350);
assert.match(a.fields.dia_chi, /Tân Hòa/);
assert.doesNotMatch(a.fields.dia_chi, /thôn Đông/, "không lấy địa chỉ thường trú của chủ");
assert.deepEqual(a.fields.uses.map((u) => [u.code, u.area_m2]), [["ONT", 100], ["CLN", 250]]);
assert.equal(a.fields.lau_dai, true);
assert.deepEqual(a.fields.han, ["2043-10-15"]);
assert.equal(a.fields.hinh_thuc, "rieng");
assert.equal(a.fields.so_phat_hanh, "BX 123456");
assert.equal(a.fields.so_vao_so, "CH 01234");
assert.deepEqual(a.fields.chu, ["NGUYỄN VĂN AN"]);
assert.equal(a.found.so_thua, "exact");

// tin rao "350 m² full thổ cư" → chỉ 100 m² đất ở: phải DỪNG
const v = assess(a.fields, { listingAreaM2: 350, listingThoCu: true, today }, t);
assert.equal(v.signal, "stop");
assert.equal(v.resM2, 100);
assert.equal(v.checks.find((c) => c.id === "use").level, "bad");
assert.equal(v.checks.find((c) => c.id === "area_listing").level, "ok");
// không nói thổ cư → chỉ cần xem
assert.equal(assess(a.fields, { listingAreaM2: 350, today }, t).signal, "check");
// người bán khác tên → dừng; trùng tên → không có cờ người bán
assert.equal(assess(a.fields, { seller: "Trần Thị Bình", today }, t).checks.find((c) => c.id === "seller").level, "bad");
assert.equal(assess(a.fields, { seller: "nguyen van an", today }, t).checks.find((c) => c.id === "seller").level, "ok");
assert.equal(assess(a.fields, { seller: "An", today }, t).checks.find((c) => c.id === "seller").level, "bad");

// 5. mẫu cũ, chữ OCR lỗi: mất dấu, "rn2", "O" thay "0", nhãn sai một chữ
const NOISY = `GIAY CHUNG NHAN QUYEN SU DUNG DAT
a) Thira dat so: 1O7 , to ban đo so: 3
c) Dien tich: 1.250,5 rn2
e) Muc dich su dung: CLN
g) Thoi han su dung: đen ngay 01/01/2020`;
const b = parseSoDo(NOISY);
assert.equal(b.fields.so_thua, "107");
assert.equal(b.found.so_thua, "fuzzy");
assert.equal(b.fields.to_ban_do, "3");
assert.equal(b.fields.dien_tich_m2, 1250.5);
assert.deepEqual(b.fields.uses.map((u) => u.code), ["CLN"]);
assert.deepEqual(b.fields.han, ["2020-01-01"]);
const vb = assess(b.fields, { listingAreaM2: 1500, today }, t);
assert.equal(vb.checks.find((c) => c.id === "term").level, "warn", "hạn đã qua → hỏi gia hạn");
assert.equal(vb.checks.find((c) => c.id === "area_listing").level, "bad", "tin ghi nhiều hơn sổ 20%");
assert.equal(vb.checks.find((c) => c.id === "use").level, "warn");

// 6. mẫu 2024: "Loại đất", ký hiệu trong ngoặc, sử dụng chung
const NEW = `GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU TÀI SẢN GẮN LIỀN VỚI ĐẤT
Thửa đất số: 88   Tờ bản đồ số: 41
Diện tích: 92,4 m²
Loại đất: Đất ở tại đô thị (ODT)
Hình thức sử dụng: Sử dụng chung
Thời hạn sử dụng: Lâu dài`;
const c = parseSoDo(NEW);
assert.equal(c.fields.so_thua, "88");
assert.equal(c.fields.to_ban_do, "41");
assert.equal(c.fields.dien_tich_m2, 92.4);
assert.deepEqual(c.fields.uses.map((u) => u.code), ["ODT"]);
assert.equal(c.fields.hinh_thuc, "chung");
const vc = assess(c.fields, { listingThoCu: true, today }, t);
assert.equal(vc.checks.find((x) => x.id === "use").level, "ok");
assert.equal(vc.checks.find((x) => x.id === "shared").level, "warn");
assert.equal(vc.signal, "check");

// 7. trang những thay đổi: thế chấp chưa xoá → dừng; đã xoá → ổn
const P4 = `NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN
Đăng ký thế chấp bằng quyền sử dụng đất tại Ngân hàng X theo hồ sơ số 123
`;
const d = parseSoDo(OLD + "\n" + P4);
assert.deepEqual(d.fields.the_chap, { dang_ky: 1, xoa: 0 });
assert.equal(assess(d.fields, { today }, t).checks.find((x) => x.id === "mortgage").level, "bad");
const e = parseSoDo(OLD + "\n" + P4 + "Xóa đăng ký thế chấp ngày 02/03/2024\nChuyển nhượng cho bà LÊ THỊ HOA");
assert.deepEqual(e.fields.the_chap, { dang_ky: 1, xoa: 1 });
assert.equal(assess(e.fields, { today }, t).checks.find((x) => x.id === "mortgage").level, "ok");
assert.equal(e.fields.chuyen_nhuong, 1);
assert.ok(e.fields.chu.includes("LÊ THỊ HOA"));

// 8. không phải sổ đỏ → không bịa trường
const z = parseSoDo("Hóa đơn bán lẻ\nTổng cộng: 150.000 đ\nCảm ơn quý khách");
assert.equal(z.looks_like, false);
assert.equal(z.fields.so_thua, null);
assert.equal(z.fields.uses.length, 0);
assert.equal(assess(z.fields, { today }, t).checks[0].level, "unk");
// "Bà" + chữ thường không phải tên; "Ba trăm" không phải tên
assert.deepEqual(parseSoDo("Bằng chữ: Ba trăm mét vuông, bà con hàng xóm").fields.chu, []);

// 9. tin rao nói thổ cư
assert.ok(claimsThoCu("Bán lô đất 5x20 full thổ cư, sổ hồng riêng"));
assert.ok(claimsThoCu("100m2 tho cu"));
assert.ok(!claimsThoCu("Đất vườn cây ăn trái, gần sông"));

// 10. (rà mã PR #149) thế chấp đếm theo DÒNG; "giải chấp" là xoá; thiếu trang thay đổi / diện tích / thời hạn → không "khớp"
const MORT = OLD + `
NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN
Đăng ký thế chấp tại Ngân hàng X theo Hợp đồng thế chấp số 12
Đã giải chấp ngày 05/06/2024`;
const mo = parseSoDo(MORT);
assert.deepEqual(mo.fields.the_chap, { dang_ky: 1, xoa: 1 });
assert.equal(mo.fields.trang_thay_doi, true);
assert.equal(assess(mo.fields, { today }, t).checks.find((x) => x.id === "mortgage").level, "ok");
assert.equal(a.fields.trang_thay_doi, false);
assert.equal(assess(a.fields, { today }, t).checks.find((x) => x.id === "changes").level, "unk");
const onlyUse = parseSoDo("Loại đất: Đất ở tại đô thị (ODT)").fields;
const vo = assess(onlyUse, { today }, t);
assert.notEqual(vo.signal, "clear", "chỉ có loại đất thì không được ra 'khớp'");
assert.ok(vo.checks.some((x) => x.id === "area" && x.level === "unk"));
assert.ok(vo.checks.some((x) => x.id === "term" && x.level === "unk"));
// 11. nhãn hỏng ở trước không thắng nhãn đúng hơn ở sau
assert.equal(fuzzyFind("thxa dxt so 9 ... thua dat so 5", "thua dat so", 2).start, 18);
// 12. câu phủ định không phải lời rao thổ cư
assert.ok(!claimsThoCu("Đất vườn, không phải đất ở, chưa lên thổ cư"));
assert.ok(!claimsThoCu("Đất trồng cây, chưa có thổ cư"));
assert.ok(claimsThoCu("Không ngập, 100m2 thổ cư"));
// 13. ký hiệu đứng một mình: LUN / NKH / LMU
assert.deepEqual(parseSoDo("Mục đích sử dụng: LUN").fields.uses.map((u) => u.code), ["LUN"]);

console.log("test-sodo: OK");
