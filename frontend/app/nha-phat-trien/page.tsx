"use client";

/**
 * CỔNG NHÀ PHÁT TRIỂN (6/12/2026) — doanh nghiệp, ngân hàng, bên tích hợp gọi thẳng API của TerraTwin.
 * Mọi đường dẫn ở đây đối chiếu với openapi.json của bản chính thức (237 đường dẫn) — không liệt kê thứ chưa có.
 * Khoá API: tạo ở /tai-khoan, gửi header X-API-Key (backend/app/auth.py); hạn mức theo khoá (services/plans.py).
 */
import { useState } from "react";
import Link from "next/link";
import { BookOpen, KeyRound, Bot, Webhook, Gauge } from "lucide-react";
import AppShell from "@/components/AppShell";
import { BASE } from "@/lib/api";
import { useLang } from "@/lib/i18n";

type Ep = { m: string; p: string; key: boolean; vi: string; en: string };
const GROUPS: { vi: string; en: string; items: Ep[] }[] = [
  { vi: "Thửa đất", en: "Plots", items: [
    { m: "GET", p: "/api/report/plot?lat=…&lon=…", key: false, vi: "Báo cáo thẩm định một thửa: 13 số đo có nguồn, 10 năm hiểm hoạ, lịch sử nước, mã vân tay", en: "Plot appraisal report: 13 sourced measurements, 10-year hazards, water history, fingerprint" },
    { m: "POST", p: "/api/passport", key: false, vi: "Sổ tay thửa: địa hình, lịch sử hiểm hoạ 10 năm", en: "Land passport: terrain, 10-year hazard history" },
    { m: "POST", p: "/api/water/history", key: false, vi: "Bắt đầu đọc lịch sử nước radar Sentinel-1 (chạy nền, trả job_id)", en: "Start reading Sentinel-1 radar water history (background job, returns job_id)" },
    { m: "GET", p: "/api/water/history/{job_id}", key: false, vi: "Tiến độ / kết quả lịch sử nước, kèm chỉ số ngập đo thật", en: "Progress / result of the water history, with the measured flood index" },
    { m: "GET", p: "/api/water/index-backtest?lat=…&lon=…&cover=50&mode=both", key: false, vi: "Thử ngược chỉ số ngập viễn thám cho bảo hiểm (radar + mưa ERA5): số năm chi trả, khoảng tin cậy, rủi ro cơ sở", en: "Backtest a remote-sensing flood index for insurance (radar + ERA5 rain): payout years, confidence interval, basis risk" },
    { m: "GET", p: "/api/water/rice-calendar.csv?lat=…&lon=…", key: false, vi: "Lịch vụ lúa đo bằng radar (CSV cho hồ sơ MRV), cận dưới", en: "Radar crop calendar for rice (CSV for MRV records), a lower bound" },
    { m: "PATCH", p: "/api/plots/{id}/location-code", key: true, vi: "Khai mã định danh địa điểm 12 chữ số (Nghị định 326/2026) cho thửa đã lưu", en: "Declare the 12-digit location identifier (Decree 326/2026) for a saved plot" },
    { m: "POST", p: "/api/compare", key: false, vi: "So sánh 2–4 thửa trên cùng bộ số đo", en: "Compare 2–4 plots on the same measurements" },
    { m: "POST", p: "/api/listing/check", key: false, vi: "Kiểm lời rao: từng câu Khớp / Mâu thuẫn / Không đủ dữ liệu", en: "Check a listing: each claim Consistent / Contradicted / Not enough data" },
  ] },
  { vi: "Hồ sơ ký số & kiểm chứng", en: "Signed dossiers & verification", items: [
    { m: "GET", p: "/api/dossier/{id}", key: false, vi: "Hồ sơ đất số + bốn phép kiểm của máy chủ", en: "Land dossier + the server's four checks" },
    { m: "GET", p: "/api/dossier/{id}/vc", key: false, vi: "Hồ sơ dạng W3C Verifiable Credential 2.0 (eddsa-jcs-2022)", en: "Dossier as a W3C Verifiable Credential 2.0 (eddsa-jcs-2022)" },
    { m: "GET", p: "/api/dossier/{id}/ladm", key: false, vi: "Hồ sơ dạng ISO 19152 LADM (mô hình quốc tế của ngành quản lý đất đai)", en: "Dossier as ISO 19152 LADM (the land administration sector's international model)" },
    { m: "POST", p: "/api/dossier/verify", key: false, vi: "Kiểm một tệp hồ sơ ai đó gửi cho bạn", en: "Verify a dossier file someone sent you" },
    { m: "GET", p: "/api/dossiers/keys", key: false, vi: "Khoá công khai Ed25519 để tự kiểm chữ ký", en: "Ed25519 public keys to verify signatures yourself" },
    { m: "GET", p: "/api/log/sth", key: false, vi: "Đầu cây Merkle đã ký của sổ minh bạch (RFC 6962)", en: "Signed Merkle tree head of the transparency log (RFC 6962)" },
    { m: "GET", p: "/api/dossiers/schema", key: false, vi: "Lược đồ JSON công khai của tệp hồ sơ", en: "Public JSON schema of the dossier file" },
  ] },
  { vi: "EUDR & danh mục", en: "EUDR & portfolios", items: [
    { m: "POST", p: "/api/eudr/validate", key: false, vi: "Kiểm tệp ranh GeoJSON / KML theo chuẩn EU", en: "Validate a GeoJSON / KML boundary file against EU rules" },
    { m: "POST", p: "/api/eudr/screen", key: false, vi: "Sàng lọc phá rừng sau 31/12/2020 cho một ranh vườn", en: "Deforestation screening after 31/12/2020 for one plot boundary" },
    { m: "POST", p: "/api/batch", key: true, vi: "Thẩm định hàng loạt tới 50 thửa từ CSV (chạy nền)", en: "Batch appraisal of up to 50 plots from CSV (background)" },
    { m: "GET", p: "/api/batch", key: true, vi: "Các lượt thẩm định của bạn", en: "Your appraisal runs" },
    { m: "POST", p: "/api/iot/ingest", key: false, vi: "Trạm IoT gửi số đo đã ký Ed25519 (khoá thiết bị)", en: "IoT stations post Ed25519-signed readings (device key)" },
  ] },
  { vi: "Hệ thống", en: "System", items: [
    { m: "GET", p: "/api/models/cards", key: false, vi: "Thẻ mô hình — mọi mô hình, kể cả cái đã trượt", en: "Model cards — every model, failed ones included" },
    { m: "GET", p: "/api/version", key: false, vi: "Commit backend đang chạy", en: "Backend commit currently running" },
  ] },
];

export default function DevPortal() {
  const { t } = useLang();
  const [lang, setLang] = useState<"curl" | "py" | "js">("curl");
  const ex = examples(BASE);
  return (
    <AppShell>
      <main className="doc-body dev-wrap">
        <p className="eu-eyebrow">{t("NHÀ PHÁT TRIỂN · API", "DEVELOPERS · API")}</p>
        <h1>{t("API TerraTwin — dữ liệu đo về một thửa đất, kiểm chứng được", "TerraTwin API — measured land data you can verify")}</h1>
        <p className="doc-lede">{t(
          "Ngân hàng, bảo hiểm, doanh nghiệp xuất khẩu và sàn bất động sản đưa thẳng số đo radar, địa hình, hiểm hoạ và hồ sơ ký số của TerraTwin vào hệ thống của mình. Phần lớn đường dẫn đọc không cần khoá.",
          "Banks, insurers, exporters and property platforms pull TerraTwin's radar, terrain and hazard measurements and signed dossiers straight into their own systems. Most read endpoints need no key.")}</p>
        <p className="ws-hint"><Link href="/tai-cho">{t("Muốn chạy trong hạ tầng của tổ chức mình? Triển khai tại chỗ — Docker, Kubernetes + Helm, LLM nội bộ →", "Want to run it in your own infrastructure? On-premises — Docker, Kubernetes + Helm, in-house LLM →")}</Link></p>
        <div className="dev-links">
          <a className="bat-btn" href={`${BASE}/docs`} target="_blank" rel="noopener noreferrer"><BookOpen size={15} aria-hidden="true" className="ui-ic" /> {t("Tài liệu tương tác (Swagger)", "Interactive docs (Swagger)")}</a>
          <a className="bat-btn ghost" href={`${BASE}/openapi.json`} target="_blank" rel="noopener noreferrer">OpenAPI JSON</a>
          <Link prefetch={false} className="bat-btn ghost" href="/tai-khoan"><KeyRound size={15} aria-hidden="true" className="ui-ic" /> {t("Tạo khoá API", "Create an API key")}</Link>
        </div>

        <section className="dev-sec">
          <h2>{t("Bắt đầu trong 3 bước", "Start in 3 steps")}</h2>
          <ol className="gp-steps">
            <li><span className="gp-n">1</span><span>{t("Tạo tài khoản miễn phí, vào Tài khoản → Khoá API → tạo khoá. Khoá chỉ hiện MỘT lần; máy chủ chỉ giữ mã băm.", "Create a free account, go to Account → API keys → create a key. It is shown ONCE; the server keeps only a hash.")}</span></li>
            <li><span className="gp-n">2</span><span>{t("Gửi kèm header X-API-Key: <khoá> với đường dẫn cần khoá (đánh dấu 🔑 bên dưới). Đường dẫn đọc công khai không cần khoá.", "Send the header X-API-Key: <key> on endpoints that need it (marked 🔑 below). Public read endpoints need no key.")}</span></li>
            <li><span className="gp-n">3</span><span>{t("Thêm ?lang=en để nhận lời văn tiếng Anh. Số liệu, nguồn và đơn vị giống hệt bản tiếng Việt.", "Add ?lang=en for English wording. Figures, sources and units are identical to the Vietnamese version.")}</span></li>
          </ol>
          <p className="doc-note">{t("Gốc API:", "API base:")} <code>{BASE}</code></p>
        </section>

        <section className="dev-sec">
          <h2>{t("Ví dụ: lấy báo cáo thẩm định một thửa", "Example: get a plot appraisal report")}</h2>
          <div className="dev-tabs" role="tablist" aria-label={t("Ngôn ngữ ví dụ", "Example language")}>
            {([["curl", "curl"], ["py", "Python"], ["js", "JavaScript"]] as const).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={lang === k} className={lang === k ? "on" : ""} onClick={() => setLang(k)}>{label}</button>
            ))}
          </div>
          <pre className="dev-code" tabIndex={0} aria-label={t("Mã ví dụ", "Example code")}><code>{ex.report[lang]}</code></pre>
          <h3>{t("Kiểm một tệp hồ sơ khách hàng gửi", "Verify a dossier file a customer sent")}</h3>
          <pre className="dev-code" tabIndex={0} aria-label={t("Mã ví dụ kiểm hồ sơ", "Dossier verification example")}><code>{ex.verify[lang]}</code></pre>
        </section>

        {/* 8/12/2026 — chuẩn GIS mở OGC API – Features (backend/app/routes_ogc.py) */}
        <section className="dev-sec">
          <h2>{t("Mở trong QGIS, ArcGIS (chuẩn OGC API – Features)", "Open in QGIS, ArcGIS (OGC API – Features)")}</h2>
          <p>{t("Phần mềm GIS đọc thẳng dữ liệu TerraTwin theo chuẩn mở của OGC, không cần viết mã. Trong QGIS: Lớp → Thêm lớp → Thêm lớp WFS / OGC API – Features → dán địa chỉ dưới đây. Có hai bộ sưu tập: sổ lũ công khai (flood-reports) và thửa của bạn (plots — cần đăng nhập).",
                 "GIS software reads TerraTwin data directly via the open OGC standard, no code needed. In QGIS: Layer → Add Layer → Add WFS / OGC API – Features Layer → paste the address below. Two collections: the public flood log (flood-reports) and your plots (plots — sign-in required).")}</p>
          <pre className="dev-code" tabIndex={0} aria-label={t("Địa chỉ OGC API – Features", "OGC API – Features address")}><code>{`${BASE}/api/ogc`}</code></pre>
        </section>

        <section className="dev-sec">
          <h2>{t("Danh mục đường dẫn chính", "Main endpoints")}</h2>
          {GROUPS.map((g) => (
            <div key={g.vi} className="bat-table-wrap" role="region" tabIndex={0} aria-label={t(g.vi, g.en)}>
              <table className="bat-table dev-table">
                <caption>{t(g.vi, g.en)}</caption>
                <thead><tr><th>{t("Phương thức", "Method")}</th><th>{t("Đường dẫn", "Path")}</th><th>{t("Làm gì", "What it does")}</th></tr></thead>
                <tbody>
                  {g.items.map((e) => (
                    <tr key={e.m + e.p}><td><span className={`dev-m dev-${e.m.toLowerCase()}`}>{e.m}</span></td>
                      <td><code>{e.p}</code>{e.key && <span title={t("Cần khoá API", "API key required")}> 🔑</span>}</td><td>{t(e.vi, e.en)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
          <p className="eu-src">{t("Đầy đủ mọi đường dẫn (kèm lược đồ từng tham số): tài liệu Swagger ở trên.", "Every endpoint with full parameter schemas: the Swagger docs above.")}</p>
        </section>

        <section className="dev-sec dev-grid">
          <div className="pr-aud-card">
            <h3><Bot size={16} aria-hidden="true" className="ui-ic" /> {t("Trợ lý AI (MCP)", "AI assistants (MCP)")}</h3>
            <p>{t("Thêm máy chủ MCP chỉ đọc vào trợ lý AI của bạn — tự tra hồ sơ, kiểm tệp, đối chiếu tin rao, đọc lịch sử nước, lịch vụ lúa và thử ngược chỉ số bảo hiểm:", "Add the read-only MCP server to your AI assistant — it looks up dossiers, verifies files, checks listings, reads water history and the rice crop calendar, and backtests insurance indices:")}</p>
            <code className="eu-hash">{BASE}/mcp</code>
          </div>
          <div className="pr-aud-card">
            <h3><Webhook size={16} aria-hidden="true" className="ui-ic" /> {t("Nhận cảnh báo đẩy", "Push alerts")}</h3>
            <p>{t("Thửa đã lưu có cảnh báo thì TerraTwin gửi qua email, Zalo, Telegram hoặc webhook của bạn — cài ở Tài khoản.", "When a saved plot has an alert, TerraTwin sends it by email, Zalo, Telegram or your webhook — set it up in Account.")}</p>
          </div>
          <div className="pr-aud-card">
            <h3><Gauge size={16} aria-hidden="true" className="ui-ic" /> {t("Hạn mức & lưu ý", "Limits & notes")}</h3>
            <ul>
              <li>{t("500 lượt API/tháng mỗi khoá trong giai đoạn thử nghiệm (chống lạm dụng, không tính tiền).", "500 API calls/month per key during the trial (abuse protection, not billing).")}</li>
              <li>{t("Máy chủ gói miễn phí ngủ khi vắng: lượt gọi đầu tiên có thể mất ~45 giây.", "The free-tier server sleeps when idle: the first call can take ~45 seconds.")}</li>
              <li>{t("Lịch sử nước của thửa mới đọc 1–3 phút (chạy nền); sau đó giữ 6 ngày.", "A new plot's water history takes 1–3 minutes (background), then is cached for 6 days.")}</li>
            </ul>
          </div>
        </section>
      </main>
    </AppShell>
  );
}

function examples(base: string) {
  const lat = "20.9716", lon = "106.2834";
  return {
    report: {
      curl: `curl "${base}/api/report/plot?lat=${lat}&lon=${lon}"`,
      py: `import requests\n\nr = requests.get("${base}/api/report/plot", params={"lat": ${lat}, "lon": ${lon}}, timeout=120)\nrep = r.json()\nprint(rep["appraisal"]["land_label"], rep["appraisal"]["risk_level"])\nfor m in rep["measurements"]:\n    print(m["label"], m["value"], m["unit"], "·", m["source"])\nprint("vân tay:", rep["fingerprint"])`,
      js: `const r = await fetch("${base}/api/report/plot?lat=${lat}&lon=${lon}");\nconst rep = await r.json();\nconsole.log(rep.appraisal.land_label, rep.appraisal.risk_level);\nfor (const m of rep.measurements) console.log(m.label, m.value, m.unit, "·", m.source);`,
    },
    verify: {
      curl: `curl -X POST "${base}/api/dossier/verify" \\\n  -H "Content-Type: application/json" \\\n  --data @terratwin-ho-so.json`,
      py: `import json, requests\n\ndoc = json.load(open("terratwin-ho-so.json", encoding="utf-8"))\nr = requests.post("${base}/api/dossier/verify", json=doc, timeout=60).json()\nprint("hợp lệ:", r["valid"], "| khớp sổ:", r.get("matches_registry"))`,
      js: `const doc = JSON.parse(await file.text());\nconst r = await fetch("${base}/api/dossier/verify", {\n  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(doc),\n}).then((x) => x.json());\nconsole.log("hợp lệ:", r.valid);`,
    },
  };
}
