// Test phụ lục điều kiện đặt cọc (lib/depositTerms.ts, v1.57.0) — điểm vênh nào thành điều khoản nào. Chữ sổ là GIẢ LẬP.
import assert from "node:assert/strict";
import { assess, parseSoDo } from "../lib/soDo.ts";
import { buildTerms, plainText } from "../lib/depositTerms.ts";

const t = (vi) => vi;
const SO = `GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT
Ông: NGUYỄN VĂN MẪU
a) Thửa đất số: 318 , tờ bản đồ số: 7
b) Địa chỉ: ấp Mẫu, xã Minh Hoạ
c) Diện tích: 250,0 m²
d) Hình thức sử dụng: Sử dụng chung
e) Mục đích sử dụng: Đất ở tại nông thôn: 80 m²; Đất trồng cây lâu năm: 170 m²
g) Thời hạn sử dụng: Đất ở: Lâu dài
NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN
Đăng ký thế chấp tại Ngân hàng X theo Hợp đồng thế chấp số 12`;
const f = parseSoDo(SO).fields;
const v = assess(f, { listingAreaM2: 250, listingThoCu: true, today: new Date("2026-12-27") }, t);
const so = { fields: f, listingAreaM2: 250, listingThoCu: true, measuredAreaM2: null, seller: "Trần Văn B", resM2: v.resM2, totalM2: v.totalM2 };

const terms = buildTerms({ so }, "2027-01-20");
const ids = terms.map((x) => x.id);
for (const k of ["goc", "tra-cuu", "the-chap", "dat-o", "chung", "nguoi-ban", "do-dac"]) assert.ok(ids.includes(k), k);
assert.ok(!ids.includes("thoi-han"), "đất ở lâu dài → không cần điều khoản thời hạn");
assert.equal(terms.find((x) => x.id === "the-chap").level, "bad");
assert.match(terms.find((x) => x.id === "the-chap").text, /phạt cọc theo Điều 328/);
assert.match(terms.find((x) => x.id === "dat-o").text, /đất ở là 80 m²; phần còn lại 170 m²/);
assert.match(terms.find((x) => x.id === "goc").text, /thửa đất số 318, tờ bản đồ số 7/);
assert.match(terms.find((x) => x.id === "goc").text, /ngày 20\/01\/2027/);
assert.match(terms.find((x) => x.id === "nguoi-ban").text, /NGUYỄN VĂN MẪU/);

// Không có sổ, chỉ có tin: 2 điều khoản luôn có + quy hoạch + giấy tờ
const tin = buildTerms({ tin: { zoning: "red", paper: ["sổ chung", "vi bằng"], lat: 10, lon: 106 } }, "");
assert.deepEqual(tin.map((x) => x.id), ["goc", "tra-cuu", "quy-hoach", "giay-to"]);
assert.match(tin[0].text, /ngày hai bên hẹn ký hợp đồng chuyển nhượng/);
// Không có gì: vẫn 2 điều khoản nên luôn có
assert.equal(buildTerms({}, "").length, 2);

// Văn bản thuần: đánh số đúng các điều đang BẬT + điều hiệu lực
const on = terms.map((x) => ({ ...x, on: x.id !== "do-dac" }));
const txt = plainText(on, { benA: "A", benB: "B", tien: "100.000.000", han: "", noi: "Huế" });
assert.match(txt, /Điều 1\. Giấy tờ gốc/);
assert.doesNotMatch(txt, /Đo đạc thực địa/);
assert.match(txt, new RegExp(`Điều ${on.filter((x) => x.on).length + 1}\\. Hiệu lực`));
assert.match(txt, /100\.000\.000 đồng/);

// (rà mã PR #150) đất ở + cây lâu năm KHÔNG có diện tích từng loại → vẫn có điều khoản, để trống chỗ điền
const mixNoArea = parseSoDo(`Diện tích: 300 m²
Mục đích sử dụng: Đất ở tại nông thôn; Đất trồng cây lâu năm
Thời hạn sử dụng: Đất ở: Lâu dài; Đất trồng cây lâu năm: đến ngày 01/06/2028`).fields;
const vm = assess(mixNoArea, { today: new Date("2026-12-27") }, t);
const tm = buildTerms({ so: { fields: mixNoArea, listingAreaM2: null, listingThoCu: false, measuredAreaM2: null, seller: "", resM2: vm.resM2, totalM2: vm.totalM2 } }, "");
assert.match(tm.find((x) => x.id === "dat-o").text, /đất ở …… m²/);
assert.ok(tm.some((x) => x.id === "thoi-han"), "lâu dài + phần có hạn 2028 → vẫn có điều khoản thời hạn");
// rừng phòng hộ → điều khoản hạn chế chuyển nhượng, KHÔNG phải chuyển mục đích
const rung = parseSoDo(`Diện tích: 5000 m²
Mục đích sử dụng: Đất rừng phòng hộ`).fields;
const tr2 = buildTerms({ so: { fields: rung, listingAreaM2: null, listingThoCu: true, measuredAreaM2: null, seller: "", resM2: 0, totalM2: 5000 } }, "");
assert.ok(tr2.some((x) => x.id === "rung") && !tr2.some((x) => x.id === "dat-o"));
// sổ đã sang tên → không ghi tên trang đầu
const sang = parseSoDo(SO + `
Chuyển nhượng cho bà LÊ THỊ HOA`).fields;
const ts = buildTerms({ so: { ...so, fields: sang } }, "");
assert.doesNotMatch(ts.find((x) => x.id === "nguoi-ban").text, /NGUYỄN VĂN MẪU/);
assert.match(ts.find((x) => x.id === "nguoi-ban").text, /MỚI NHẤT/);
// tin rao ghi nhiều hơn sổ + ranh vẽ lệch → ghi ra trong điều khoản
const tg = buildTerms({ so: { ...so, listingAreaM2: 320, measuredAreaM2: 400 } }, "");
assert.match(tg.find((x) => x.id === "do-dac").text, /tin rao ghi 320 m², ranh vẽ trên bản đồ khoảng 400 m²/);

console.log("test-dat-coc: OK");
