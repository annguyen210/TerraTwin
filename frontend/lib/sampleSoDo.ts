/**
 * v1.55.0 — SỔ MẪU MINH HOẠ cho nút "Thử với sổ mẫu" ở /so-do. Vẽ bằng canvas trên máy: vài dòng chữ theo bố cục trang thửa đất,
 * nền hồng có vân, dấu nước đỏ "MẪU MINH HOẠ — KHÔNG PHẢI GIẤY TỜ THẬT" chéo qua chữ và một con dấu đỏ, bóng tối một góc như
 * ảnh chụp tay. KHÔNG phải mẫu giấy chứng nhận của nhà nước (không quốc huy, không bố cục chính thức); địa chỉ "ấp Mẫu, xã Minh
 * Hoạ", người đứng tên "NGUYỄN VĂN MẪU" là bịa. Số liệu khớp TIN MẪU (lib/demo.ts — "250m2 thổ cư 100%") để người thử thấy đúng
 * điều bộ đọc bắt được: sổ chỉ có 80 m² đất ở. Dấu nước và dấu đỏ bị lọc kênh đỏ xoá trước khi đọc — ảnh nhỏ sau khi lọc cho thấy.
 */
export async function sampleSoDo(): Promise<File> {
  const W = 1500, H = 1100;
  const c = document.createElement("canvas");
  c.width = W; c.height = H;
  const x = c.getContext("2d")!;
  x.fillStyle = "#f3c6cc"; x.fillRect(0, 0, W, H);
  x.strokeStyle = "rgba(220,120,130,.35)";
  for (let r = 40; r < 760; r += 26) { x.beginPath(); x.arc(W / 2, H / 2, r, 0, Math.PI * 2); x.stroke(); }
  x.save(); x.translate(30, 10); x.rotate(-0.012);
  x.fillStyle = "#1b1b1b"; x.font = '34px "Times New Roman", "Noto Serif", serif';
  const L = [
    "II. Thửa đất",
    "a) Thửa đất số: 318 , tờ bản đồ số: 7",
    "b) Địa chỉ: ấp Mẫu, xã Minh Hoạ",
    "c) Diện tích: 250,0 m² (Bằng chữ: Hai trăm năm mươi mét vuông)",
    "d) Hình thức sử dụng: Riêng: 250 m²; Chung: không m²",
    "e) Mục đích sử dụng: Đất ở tại nông thôn: 80 m²;",
    "    Đất trồng cây lâu năm: 170 m²",
    "g) Thời hạn sử dụng: Đất ở: Lâu dài; Đất trồng cây lâu năm:",
    "    đến ngày 15/10/2043",
    "h) Nguồn gốc sử dụng: Công nhận QSDĐ như giao đất có thu tiền",
    "I. Người sử dụng đất: Ông: NGUYỄN VĂN MẪU, sinh năm 1970",
  ];
  L.forEach((s, i) => x.fillText(s, 70, 110 + i * 78));
  x.restore();
  // dấu nước đỏ chéo + con dấu đỏ — đều bị lọc kênh đỏ xoá
  x.save(); x.translate(W / 2, H / 2); x.rotate(-0.42);
  x.fillStyle = "rgba(205,25,35,.5)"; x.font = "bold 64px sans-serif"; x.textAlign = "center";
  x.fillText("MẪU MINH HOẠ", 0, -20); x.font = "bold 40px sans-serif"; x.fillText("KHÔNG PHẢI GIẤY TỜ THẬT", 0, 40);
  x.restore();
  x.strokeStyle = "rgba(210,20,30,.75)"; x.lineWidth = 7;
  x.beginPath(); x.arc(1150, 430, 135, 0, Math.PI * 2); x.stroke();
  const g = x.createLinearGradient(0, 0, W, H);
  g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, "rgba(0,0,0,.33)");
  x.fillStyle = g; x.fillRect(0, 0, W, H);
  const b = await new Promise<Blob | null>((ok) => c.toBlob(ok, "image/jpeg", 0.85));
  return new File([b!], "so-mau-minh-hoa.jpg", { type: "image/jpeg" });
}
