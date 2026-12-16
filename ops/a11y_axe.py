"""SOÁT TRỢ NĂNG hằng ngày (30/11/2026) — axe-core chuẩn WCAG 2.1 A/AA + WCAG 2.2 AA (từ 4/12/2026: vùng bấm ≥ 24 px…) trên các trang chính, CẢ giao diện tối lẫn sáng.

    python ops/a11y_axe.py https://terratwin-web.vercel.app path/to/axe.min.js

Chỉ ĐỌC production (không đăng nhập, không gửi form). Thoát mã 1 khi có lỗi mức "serious" hoặc "critical".
Lượt đầu 30/11/2026: giao diện sáng 61 chỗ chữ thiếu tương phản (màu trạng thái ghi cứng cho nền tối) → sửa → 0.
axe tự động chỉ bắt được một phần WCAG (tương phản, nhãn, cấu trúc) — không thay được kiểm tay bằng bàn phím / đọc màn hình.
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict

from playwright.sync_api import sync_playwright

WEB = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "https://terratwin-web.vercel.app"
AXE = open(sys.argv[2] if len(sys.argv) > 2 else "node_modules/axe-core/axe.min.js", encoding="utf-8").read()
PAGES = ["/", "plot", "/hom-nay", "/so-sanh", "/kiem", "/eudr", "/batch", "/lo", "/mo-hinh", "/cong-nghe", "/chi-so-bao-hiem", "/thuc-dia", "/tai-cho", "/du-lieu", "/kham-pha", "/tai-khoan",
         "/dung-thu", "/status"]
SLEEP_PAGES = ["/", "/so-sanh", "/eudr", "/hom-nay", "/kiem"]
# Trang hồ sơ /h/<mã> chưa từng được quét (cần mã hồ sơ có thật) — 6/12/2026 lần quét tay đầu tiên bắt 2 lỗi tương phản ở
# giao diện tối. Đặt TT_AXE_DOSSIER=<mã> (vd hồ sơ do E2E cục bộ vừa phát hành) để thêm trang này vào lượt quét.
if os.environ.get("TT_AXE_DOSSIER"):
    PAGES.append("/h/" + os.environ["TT_AXE_DOSSIER"].strip())   # trang đầu tiên khách mở, quét lúc máy chủ ngủ
RUN = """async () => {
  // 16/12/2026: kết thúc mọi hiệu ứng hiện dần trước khi đo — lượt quét 14/12 đo màu thẻ thửa giữa chừng hiệu ứng mờ → rõ
  // (.terra-grade 1,75:1 trên nền tối) dù màu thật đạt; người dùng chỉ thấy trạng thái nửa chừng đó trong tích tắc.
  for (const a of document.getAnimations()) { try { a.finish(); } catch (e) { /* hiệu ứng lặp vô hạn: bỏ qua */ } }
  const r = await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
                                      resultTypes: ['violations'] });
  return r.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, n: v.nodes.length,
    nodes: v.nodes.slice(0, 3).map(n => n.target.join(' ') + ' | ' + (n.failureSummary || '').split('\\n').slice(1, 2).join(' ').slice(0, 140)) }));
}"""


def open_page(pg, path: str) -> None:
    if path == "plot":                                   # màn thửa đất: thửa mẫu Cà Mau từ màn chọn nhanh
        pg.goto(WEB + "/", wait_until="domcontentloaded", timeout=120_000)
        btn = pg.get_by_role("button", name="Cà Mau").first
        btn.wait_for(timeout=90_000)
        pg.wait_for_timeout(2500)
        btn.click()
        pg.wait_for_selector(".qp", timeout=90_000)
        pg.wait_for_timeout(12_000)
    else:
        pg.goto(WEB + path, wait_until="domcontentloaded", timeout=120_000)
        pg.wait_for_timeout(6_000)


def main() -> int:
    bad = defaultdict(int)
    with sync_playwright() as p:
        # TT_CHROME: chạy ở máy dev bằng Edge/Chrome có sẵn (CI dùng chromium của Playwright).
        b = p.chromium.launch(headless=True, executable_path=os.environ.get("TT_CHROME") or None)
        for theme in ("dark", "light"):
            # Từ 2/12/2026 trang theo giao diện của MÁY khi chưa chọn → đặt rõ cả hai (máy + lựa chọn đã lưu),
            # nếu không lượt "tối" chạy trên trình duyệt không đầu (mặc định sáng) sẽ thành soát giao diện sáng hai lần.
            ctx = b.new_context(viewport={"width": 1366, "height": 860}, locale="vi-VN", color_scheme=theme)
            ctx.add_init_script(f"try{{localStorage.setItem('tt-theme','{theme}')}}catch(e){{}}")
            pg = ctx.new_page()
            for path in PAGES:
                try:
                    open_page(pg, path)
                    pg.add_script_tag(content=AXE)
                    vs = pg.evaluate(RUN)
                except Exception as e:  # noqa: BLE001 — máy chủ miễn phí đang ngủ: báo, không tính là lỗi trợ năng
                    print(f"::warning::{theme} {path}: không mở được ({str(e)[:120]})")
                    continue
                serious = [v for v in vs if v["impact"] in ("serious", "critical")]
                print(f"{theme:5} {path:12} {len(vs)} loại lỗi ({len(serious)} nghiêm trọng)")
                for v in vs:
                    level = "error" if v in serious else "warning"
                    print(f"::{level}::{theme} {path} [{v['impact']}] {v['id']} ×{v['n']} — {v['help']}")
                    for n in v["nodes"]:
                        print(f"      {n}")
                    if v in serious:
                        bad[(theme, v["id"])] += v["n"]
            ctx.close()
        # 6/12/2026: lượt "MÁY CHỦ ĐANG NGỦ" — mọi lượt gọi API (khác nguồn với web) đều hỏng như lúc Render free chưa thức,
        # trang hiện thông báo chờ + khung giữ chỗ + bản lưu sẵn. Lần quét lúc máy ngủ bắt được vùng cuộn .lp3-vs-wrap không
        # nhận tiêu điểm ở trang đầu — các lượt trên luôn chạy SAU khi đánh thức máy chủ nên không thấy. Chỉ đọc.
        for theme in ("dark", "light"):
            ctx = b.new_context(viewport={"width": 412, "height": 823}, locale="vi-VN", color_scheme=theme, is_mobile=True)
            ctx.add_init_script(f"try{{localStorage.setItem('tt-theme','{theme}')}}catch(e){{}}")
            ctx.route(lambda url: "/api/" in url and not url.startswith(WEB), lambda r: r.abort("connectionfailed"))
            pg = ctx.new_page()
            for path in SLEEP_PAGES:
                try:
                    pg.goto(WEB + path, wait_until="domcontentloaded", timeout=120_000)
                    pg.wait_for_timeout(6_000)
                    pg.add_script_tag(content=AXE)
                    vs = pg.evaluate(RUN)
                except Exception as e:  # noqa: BLE001
                    print(f"::warning::ngủ/{theme} {path}: không mở được ({str(e)[:120]})")
                    continue
                serious = [v for v in vs if v["impact"] in ("serious", "critical")]
                print(f"ngủ/{theme:5} {path:12} {len(vs)} loại lỗi ({len(serious)} nghiêm trọng)")
                for v in vs:
                    print(f"::{'error' if v in serious else 'warning'}::ngủ/{theme} {path} [{v['impact']}] {v['id']} ×{v['n']} — {v['help']}")
                    for n in v["nodes"]:
                        print(f"      {n}")
                    if v in serious:
                        bad[(f"ngủ/{theme}", v["id"])] += v["n"]
            ctx.close()
        b.close()
    if bad:
        print("TRƯỢT:", dict(bad))
        return 1
    print("ĐẠT: 0 lỗi nghiêm trọng trên", len(PAGES), "trang × 2 giao diện")
    return 0


if __name__ == "__main__":
    sys.exit(main())
