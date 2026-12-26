// Bấm biểu tượng tiện ích trên thanh công cụ = bấm nút "Kiểm bằng TerraTwin" của trang (nếu trang có nút); trang khác → mở TerraTwin.
chrome.action.onClicked.addListener(async (tab) => {
  let url = "https://terratwin-web.vercel.app/";
  try {
    const r = await chrome.tabs.sendMessage(tab.id, { type: "tt-open" });
    if (r && typeof r.url === "string") url = r.url;
  } catch { /* trang không phải trang tin rao được hỗ trợ */ }
  chrome.tabs.create({ url });
});
