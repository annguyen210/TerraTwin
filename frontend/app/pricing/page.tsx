"use client";

/**
 * BẢNG GIÁ — lấy từ /api/plans (nguồn thật). Ghi RÕ đang thử nghiệm, chưa thu
 * tiền — đúng nguyên tắc trung thực, không giả vờ có doanh thu. Đất trước, EUDR sau (báo cáo 12/10/2026, mục 9).
 */

import AppShell from "@/components/AppShell";
import { useEffect, useState } from "react";
import Link from "next/link";
import { getPlans, type PlanCatalogue } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const vnd = (n: number) => (n === 0 ? "0đ" : `${n.toLocaleString("vi-VN")}đ`);

export default function PricingPage() {
  const { t } = useLang();
  const [cat, setCat] = useState<PlanCatalogue | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    getPlans().then(setCat).catch((e) => setErr(e.message));
  }, []);

  return (
    <AppShell>

      <main className="doc-body">
        <h1>{t("Bảng giá", "Pricing")}</h1>
        <p className="doc-lede">{cat?.billing ? t(
          "Đang thử nghiệm: mọi tính năng MIỄN PHÍ cho mọi tài khoản. Nông hộ luôn miễn phí. Giá sẽ công bố trước khi thu — không thu tiền khi chưa báo trước và chưa có pháp nhân. Khi thu: chuyển khoản VietQR (quét bằng app ngân hàng bất kỳ, không qua cổng thanh toán), gói tự kích hoạt khi tiền vào.",
          "In trial: every feature is FREE for every account. Farmers are always free. Prices will be published before any charge — nothing is charged without notice and a legal entity. When charging: VietQR bank transfer (scan with any banking app, no payment gateway); the plan activates itself when the money arrives.") : t(
          "Giai đoạn thử nghiệm: mọi tính năng MIỄN PHÍ cho mọi tài khoản, không cần đăng ký gói hay thanh toán gì.",
          "Trial phase: every feature is FREE for every account — no plan to pick, nothing to pay.")}</p>
        {!cat?.billing && (
          <section style={{ margin: "14px 0" }}>
            <h2>{t("Hiện tại: miễn phí toàn bộ", "Right now: everything is free")}</h2>
            <p className="tk-role">✓ {t("MỌI tài khoản — kể cả tài khoản người dùng thường — dùng ĐỦ MỌI tính năng: hồ sơ đất ký số, lịch sử nước radar, kiểm tin đăng, canh đất, so sánh thửa, ảnh thực địa, EUDR, IoT, API. Không có gói trả phí, không cần nâng cấp.",
                                       "EVERY account — including regular user accounts — gets EVERY feature: signed land dossiers, radar water history, listing checks, plot watch, comparison, field photos, EUDR, IoT, API. No paid plans, no upgrade needed.")}</p>
            <p className="doc-note">{t("TerraTwin đang trong giai đoạn thử nghiệm. Nếu sau này có gói trả phí, giá sẽ được công bố trước; nông hộ luôn miễn phí.",
                                       "TerraTwin is in its trial phase. If paid plans come later, prices will be announced first; farmers stay free.")}</p>
            {/* 6/12/2026 (chủ dự án: "sơ sài"): mỗi nhóm khách dùng được gì — chỉ tính năng ĐANG CHẠY, mỗi dòng dẫn tới đúng chỗ.
                Không có giá nào ở đây: chưa chia gói, chưa thu tiền (TERRATWIN_BILLING tắt). */}
            <h2 style={{ marginTop: 22 }}>{t("Mỗi nhóm dùng được gì — miễn phí trong thử nghiệm", "What each group can use — free during the trial")}</h2>
            <div className="pr-aud">
              {AUDIENCES.map((a) => (
                <section key={a.vi} className="pr-aud-card">
                  <h3>{t(a.vi, a.en)}</h3>
                  <ul>
                    {a.items.map((it) => (
                      <li key={it.href + it.vi}><Link prefetch={false} href={it.href}>{t(it.vi, it.en)}</Link></li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </section>
        )}
        {cat?.billing && (
          <>
        {/* GĐ7 kế hoạch tổng — ba gói cho người mua đất, chủ đất, tổ chức. Giá DỰ KIẾN, đang kiểm chứng bằng
            phỏng vấn; chưa thu tiền khi chưa có pháp nhân và cổng thanh toán. */}
        <p className="tk-role" style={{ margin: "14px 0" }}>✓ {t("MỌI tài khoản có ĐỦ MỌI tính năng — không có tính năng nào bị khoá sau gói trả phí. Gói chỉ khác HẠN MỨC (số hồ sơ, lượt quét, lượt API) và mức hỗ trợ; quản trị cấp khi bạn gửi yêu cầu ở Tài khoản của tôi.",
                                                                  "EVERY account has EVERY feature — nothing is locked behind a paid plan. Plans differ only in QUOTA (dossiers, scans, API calls) and support; an admin grants them when you request in My account.")}</p>
        <h2>{t("Đất ở, đất nông nghiệp — mua bán và canh đất", "Residential & farm land — buying and watching")}</h2>
        <p className="doc-note">{t("Giá DỰ KIẾN, đang hỏi ý kiến người mua đất, môi giới và cán bộ tín dụng. Hiện mọi tính năng miễn phí; sẽ báo trước khi thu.",
                                   "INDICATIVE prices, being validated with land buyers, brokers and loan officers. Everything is free for now; we will announce before charging.")}</p>
        <div className="price-grid">
          <div className="price-card">
            <h3>{t("Hồ sơ lẻ", "Single dossier")}</h3>
            <div className="price-amt">{t("50–100 nghìn đ", "VND 50–100k")}<small>{t(" / hồ sơ · dự kiến", " / dossier · indicative")}</small></div>
            <p className="price-for">{t("Người sắp mua, thuê đất — kiểm trước khi đặt cọc", "About to buy or rent land — check before the deposit")}</p>
            <ul>
              <li>{t("Lịch sử nước radar 2017 → nay", "Radar water history 2017 → now")}</li>
              <li>{t("Kiểm chứng tin đăng bán đất từng câu", "Sentence-by-sentence listing check")}</li>
              <li>{t("Hồ sơ ký số, QR, neo Bitcoin", "Signed dossier, QR, Bitcoin anchor")}</li>
            </ul>
          </div>
          <div className="price-card featured">
            <span className="price-tag">{t("Mở mỗi sáng", "Every morning")}</span>
            <h3>{t("Canh đất", "Land watch")}</h3>
            <div className="price-amt">{t("Theo tháng", "Monthly")}<small>{t(" · có sẵn cho mọi tài khoản", " · included for every account")}</small></div>
            <p className="price-for">{t("Chủ đất, nông hộ, hợp tác xã nhiều thửa", "Landowners, farmers, co-ops with many plots")}</p>
            <ul>
              <li>{t("Nhật ký thửa: chỉ báo khi có thay đổi thật", "Plot journal: only real changes")}</li>
              <li>{t("Cảnh báo đẩy, bản tin sáng", "Push alerts, morning brief")}</li>
              <li>{t("So sánh thửa, cảm biến IoT ký số", "Plot comparison, signed IoT sensors")}</li>
            </ul>
          </div>
          <div className="price-card">
            <h3>{t("Doanh nghiệp", "Business")}</h3>
            <div className="price-amt">{t("Hợp đồng", "Contract")}<small>{t(" · liên hệ", " · contact us")}</small></div>
            <p className="price-for">{t("Ngân hàng, bảo hiểm, sàn môi giới", "Banks, insurers, brokerages")}</p>
            <ul>
              <li>{t("Thẩm định hàng loạt từ CSV", "Batch appraisal from CSV")}</li>
              <li>{t("API có khoá, có hạn mức, xác thực hai lớp", "Keyed, metered API with two-factor login")}</li>
              <li>{t("Cam kết mức dịch vụ (SLA) khi lên gói trả phí", "Service-level agreement on paid plans")}</li>
            </ul>
          </div>
        </div>

        <h2>{t("Doanh nghiệp xuất khẩu — EUDR (áp dụng 30/12/2026)", "Exporters — EUDR (applies 30/12/2026)")}</h2>
        <div className="price-grid">
          <div className="price-card">
            <h3>{t("Nông hộ, hợp tác xã", "Farmers, co-ops")}</h3>
            <div className="price-amt">0đ<small>{t(" · mãi mãi", " · always")}</small></div>
            <p className="price-for">{t("Có hồ sơ để bán được cho đại lý xuất EU", "A dossier to sell to EU-bound traders")}</p>
            <ul>
              <li>{t("Lấy ranh: vẽ, đi bộ GPS, tải tệp", "Boundaries: draw, GPS walk, upload")}</li>
              <li>{t("Kiểm chuẩn EU + sàng lọc phá rừng", "EU format check + deforestation screening")}</li>
              <li>{t("Hồ sơ ký số + QR, tên chủ hộ ẩn", "Signed dossier + QR, name hidden")}</li>
              <li>{t("Xác nhận / từ chối đợt giao hàng", "Confirm / reject deliveries")}</li>
              <li>{t("Trang Hôm nay, hỏi đáp EUDR", "Today page, EUDR Q&A")}</li>
            </ul>
          </div>
          <div className="price-card featured">
            <span className="price-tag">{t("Cho hạn 30/12/2026", "For the 30/12/2026 deadline")}</span>
            <h3>{t("Doanh nghiệp xuất khẩu", "Exporters")}</h3>
            <div className="price-amt">{t("Theo thửa/năm", "Per plot/year")}<small>{t(" · miễn phí khi thử nghiệm", " · free during trial")}</small></div>
            <p className="price-for">{t("Nộp tờ khai thẩm định cho từng lô hàng", "File a due diligence statement per lot")}</p>
            <ul>
              <li>{t("Kiểm cả lô nhà cung cấp (GeoJSON, KML, Excel)", "Check whole supplier sets (GeoJSON, KML, Excel)")}</li>
              <li>{t("Giám sát hằng tuần + radar xuyên mây", "Weekly monitoring + cloud-piercing radar")}</li>
              <li>{t("Lô hàng: cân bằng khối lượng, chứng thư Merkle", "Lots: mass balance, Merkle certificate")}</li>
              <li>{t("Tờ khai DDS nháp + GeoJSON nộp EU", "Draft DDS + EU GeoJSON")}</li>
              <li>{t("Bảng tổng quan vùng nguyên liệu", "Sourcing overview dashboard")}</li>
            </ul>
          </div>
          <div className="price-card">
            <h3>{t("Ngân hàng, bảo hiểm", "Banks, insurers")}</h3>
            <div className="price-amt">{t("Theo lượt API", "Per API call")}<small>{t(" · liên hệ", " · contact us")}</small></div>
            <p className="price-for">{t("Tín dụng xanh, rủi ro tài sản bảo đảm", "Green credit, collateral risk")}</p>
            <ul>
              <li>{t("API hồ sơ thửa đã kiểm, đã ký", "API for verified, signed plot dossiers")}</li>
              <li>{t("Kiểm chữ ký + sổ minh bạch tự động", "Automatic signature + log verification")}</li>
              <li>{t("Thẩm định cả danh mục từ CSV", "Portfolio appraisal from CSV")}</li>
            </ul>
          </div>
        </div>

        <h2>{t("Hạn mức theo gói (cùng đủ mọi tính năng)", "Quota by plan (all with every feature)")}</h2>
        {err && <p className="doc-note">{err}</p>}
        {cat && (
          <>
            <div className="price-grid">
              {cat.plans.map((p) => (
                <div key={p.id} className={`price-card${p.id === "pro" ? " featured" : ""}`}>
                  {p.id === "pro" && <span className="price-tag">{t("Phổ biến", "Popular")}</span>}
                  <h3>{p.name}</h3>
                  <div className="price-amt">{vnd(p.price_vnd)}<small>{p.price_vnd ? t("/tháng", "/mo") : ""}</small></div>
                  <p className="price-for">{p.for}</p>
                  <div className="price-quota">{p.quota.toLocaleString("vi-VN")} {t("lượt quét/tháng", "scans/mo")}</div>
                  <ul>
                    {p.features.map((f) => <li key={f}>{f}</li>)}
                  </ul>
                </div>
              ))}
            </div>
            <p className="doc-note">{cat.disclaimer}</p>
          </>
        )}

          </>
        )}

        <div className="doc-cta">
          <Link href="/" className="doc-btn">{t("Dùng thử miễn phí", "Try it free")}</Link>
        </div>

        <footer className="doc-foot">
          <Link href="/about">{t("Cách hoạt động", "How it works")}</Link>
          <span>·</span>
          <Link href="/help">{t("Trợ giúp", "Help")}</Link>
          <span>·</span>
          <span>© {new Date().getFullYear()} TerraTwin</span>
        </footer>
      </main>
    </AppShell>
  );
}

const AUDIENCES: { vi: string; en: string; items: { vi: string; en: string; href: string }[] }[] = [
  { vi: "Người mua, thuê đất", en: "Land buyers and tenants", items: [
    { vi: "Kiểm lời rao: đặt từng câu cạnh số đo của đúng thửa", en: "Check a listing: each claim next to measurements of that plot", href: "/" },
    { vi: "Lịch sử nước radar từ 2017 và chỉ số ngập đo thật", en: "Radar water history since 2017 and a measured flood index", href: "/" },
    { vi: "So sánh 2–4 thửa trên cùng một bộ số đo", en: "Compare 2–4 plots on the same measurements", href: "/so-sanh" },
    { vi: "Hồ sơ đất ký số — ai cũng tự kiểm được", en: "Signed land dossier — anyone can verify it", href: "/kiem" },
  ] },
  { vi: "Hợp tác xã, doanh nghiệp xuất khẩu (EUDR)", en: "Co-ops and exporters (EUDR)", items: [
    { vi: "Lấy ranh vườn chuẩn EU, sàng lọc phá rừng sau 2020", en: "EU-format plot boundaries, deforestation screening after 2020", href: "/eudr" },
    { vi: "Kiểm cả bộ vườn nhà cung cấp từ GeoJSON, KML, Excel", en: "Check a whole supplier set from GeoJSON, KML, Excel", href: "/eudr?tab=lo" },
    { vi: "Ghép lô hàng, chứng thư Merkle, tờ khai DDS", en: "Build lots, Merkle certificates, DDS statements", href: "/lo" },
    { vi: "Bộ thí điểm in sẵn cho hợp tác xã", en: "Printable pilot kit for co-ops", href: "/thi-diem" },
  ] },
  { vi: "Ngân hàng, bảo hiểm, bên mua", en: "Banks, insurers, buyers", items: [
    { vi: "Thẩm định hàng loạt: bảng rủi ro cả danh mục, tải CSV", en: "Batch appraisal: a portfolio risk table, CSV download", href: "/batch" },
    { vi: "Báo cáo thẩm định in A4 / PDF cho từng thửa và cả danh mục", en: "A4 / PDF appraisal reports per plot and per portfolio", href: "/bao-cao?mau=1" },
    { vi: "API cho nhà phát triển: khoá, ví dụ mã, Swagger", en: "Developer API: keys, code examples, Swagger", href: "/nha-phat-trien" },
    { vi: "Kiểm hồ sơ, chứng thư lô hàng — kể cả chuẩn W3C VC", en: "Verify dossiers and lot certificates — W3C VC included", href: "/kiem" },
    { vi: "Trợ lý AI tự kiểm qua máy chủ MCP chỉ đọc", en: "Your AI assistant checks via a read-only MCP server", href: "/kiem" },
    { vi: "Trạm đo IoT ký số tại vườn", en: "Signed IoT field stations", href: "/thiet-bi" },
  ] },
];
