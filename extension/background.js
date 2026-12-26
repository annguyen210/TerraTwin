// Bấm biểu tượng tiện ích trên thanh công cụ = bấm nút "Kiểm bằng TerraTwin" của trang (nếu trang có nút); trang khác → mở TerraTwin.
chrome.action.onClicked.addListener(async (tab) => {
  try { await chrome.tabs.sendMessage(tab.id, { type: "tt-open" }); }
  catch { chrome.tabs.create({ url: "https://terratwin-web.vercel.app/" }); }
});
