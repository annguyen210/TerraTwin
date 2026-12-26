/* TerraTwin — Kiểm tin rao đất (tiện ích trình duyệt, A–Z mục C9, 26/12/2026).
 * Trên trang rao bán đất: gắn MỘT nút nổi "Kiểm bằng TerraTwin". Bấm → lấy chữ của tin (phần người dùng bôi đen, nếu có;
 * không thì tiêu đề + khối mô tả dài nhất trên trang) và mở TerraTwin với #tin=<chữ>. Phần sau # KHÔNG gửi lên máy chủ nào
 * (không vào log của TerraTwin hay của trang rao); tiện ích không đọc cookie, không gửi dữ liệu đi đâu khác. */
(() => {
  const TT = "https://terratwin-web.vercel.app/";
  const MAX = 4000;

  function listingText() {
    const sel = String(window.getSelection() || "").trim();
    if (sel.length >= 40) return sel.slice(0, MAX);
    const title = (document.querySelector("h1")?.innerText || document.title || "").trim();
    // Khối mô tả: phần tử có nhiều chữ nhất trong các ứng viên hay gặp ở trang rao (mô tả, chi tiết, nội dung)
    const cands = [...document.querySelectorAll(
      "[class*=description], [class*=Description], [class*=detail], [class*=content], [itemprop=description], article, section")];
    let best = "";
    for (const el of cands) {
      const t = (el.innerText || "").trim();
      if (t.length > best.length && t.length < 8000) best = t;
    }
    const price = (document.querySelector("[class*=price], [class*=Price]")?.innerText || "").trim().split("\n")[0];
    return [title, price, best].filter(Boolean).join("\n").replace(/\n{3,}/g, "\n\n").slice(0, MAX);
  }

  function open() {
    const txt = listingText();
    if (txt.length < 20) { alert("Chưa đọc được chữ của tin rao — hãy bôi đen phần mô tả rồi bấm lại."); return; }
    window.open(TT + "#tin=" + encodeURIComponent(txt), "_blank", "noopener");
  }

  if (document.getElementById("tt-ext-btn")) return;
  const b = document.createElement("button");
  b.id = "tt-ext-btn";
  b.type = "button";
  b.title = "Đặt từng câu trong tin rao cạnh số đo vệ tinh của đúng thửa (mở TerraTwin ở thẻ mới)";
  b.innerHTML = '<span class="tt-ext-dot"></span> Kiểm bằng TerraTwin';
  b.addEventListener("click", open);
  document.body.appendChild(b);
  // Bấm biểu tượng trên thanh công cụ: trang không có "cử chỉ người dùng" nên window.open bị chặn → trả link về cho
  // background.js mở tab bằng chrome.tabs.create (rà mã PR #137).
  chrome.runtime?.onMessage?.addListener((m, _s, reply) => {
    if (!m || m.type !== "tt-open") return;
    const txt = listingText();
    reply({ url: txt.length >= 20 ? TT + "#tin=" + encodeURIComponent(txt) : TT });
  });
})();
