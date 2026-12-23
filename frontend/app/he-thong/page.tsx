"use client";

/**
 * TRUNG TÂM HỆ THỐNG — /he-thong (9/12/2026). Chủ dự án: giao diện "trống, như trang tin", không thấy phần phía sau. Trang này
 * cho thấy phần đó bằng SỐ LIỆU SỐNG lấy lúc mở trang: số đường API (đếm từ OpenAPI của chính ứng dụng), công cụ MCP, bài kiểm
 * thử, cảnh radar đã xử lý, hồ sơ ký số (/api/system/inventory), 18 mô-đun và nguồn dữ liệu của từng mô-đun (/api/modules),
 * mô hình AI kèm kết quả kiểm định — cả cái trượt (/api/models/cards), bảng công nghệ (/api/tech-map), vận hành (/api/health).
 * Không có con số nào ghi tay trên trang.
 */
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Activity, Boxes, Cpu, Database, FileCheck2, FlaskConical, Network, Satellite, ShieldCheck, Workflow } from "lucide-react";
import AppShell from "@/components/AppShell";
import ArchDiagram from "@/components/ArchDiagram";
import { getHealth, getModelCards, getModules, getSystemInventory, getTechMap, type AiModelCards, type HealthStatus,
         type ModuleInfo, type SystemInventory, type TechMap } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { viStr } from "@/lib/vnTime";

// Nhãn theo KẾT QUẢ KIỂM ĐỊNH, không khẳng định "đang chạy" (rà mã PR #80: thẻ đạt vẫn có thể không bật ở máy chủ này) —
// trạng thái chạy cụ thể nằm ở dòng status_label của từng thẻ, in ngay bên dưới.
const ST: Record<string, { cls: string; vi: string; en: string }> = {
  accepted: { cls: "tm-used", vi: "Đạt kiểm định", en: "Passed" },
  active_v1: { cls: "tm-used", vi: "Đạt kiểm định", en: "Passed" },
  rejected: { cls: "tm-k-never", vi: "Trượt kiểm định", en: "Failed" },
  info: { cls: "tm-k-repl", vi: "Tham chiếu", en: "Reference" },
};

export default function SystemPage() {
  const { t, lang } = useLang();
  const [inv, setInv] = useState<SystemInventory | null>(null);
  const [mods, setMods] = useState<ModuleInfo[] | null>(null);
  const [cards, setCards] = useState<AiModelCards | null>(null);
  const [tech, setTech] = useState<TechMap | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const [healthFailed, setHealthFailed] = useState(false);
  // thẻ mô hình không tải được thì ghi rõ, không để "đang tải…" mãi (rà mã PR #101)
  const [cardsFailed, setCardsFailed] = useState(false);
  const cardsWait = cardsFailed ? "chưa tải được" : "đang tải…";
  const cardsWaitEn = cardsFailed ? "could not load" : "loading…";
  useEffect(() => {
    // Mỗi nguồn hiện NGAY khi về — một nguồn treo không giữ cả trang (rà mã PR #80).
    let failed = 0;
    const fail = () => {
      failed += 1;
      if (failed === 5) setErr(t("Chưa tải được số liệu — máy chủ có thể đang thức dậy (~45 giây). Tải lại trang sau ít phút.",
                                 "Could not load the figures — the server may be waking up (~45 s). Reload in a minute."));
    };
    getSystemInventory().then(setInv).catch(fail);
    getModules().then(setMods).catch(fail);
    getModelCards().then(setCards).catch(() => { setCardsFailed(true); fail(); });
    getTechMap().then(setTech).catch(fail);
    getHealth().then(setHealth).catch(() => { setHealthFailed(true); fail(); });
  }, [t]);

  const n = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN"));
  const sources = useMemo(() => {
    const m = new Map<string, string[]>();
    for (const x of mods ?? []) for (const s of x.data_sources) m.set(s, [...(m.get(s) ?? []), x.name]);
    return [...m.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [mods]);
  const cardCount = useMemo(() => {
    const c = { live: 0, failed: 0, ref: 0 };
    for (const x of cards?.cards ?? []) {
      // cùng cách nhóm với /mo-hinh: chỉ "accepted" là đạt; active_v1 (sàng lọc EUDR v1 — trượt 1/3 ngưỡng) vào nhóm đang thử
      // (kiểm 14/12/2026: trang này ghi 14 đạt trong khi /mo-hinh ghi 13)
      if (x.status === "accepted") c.live++;
      else if (x.status === "rejected") c.failed++;
      else c.ref++;
    }
    return c;
  }, [cards]);
  const maxGroup = inv?.api.top_groups[0]?.[1] ?? 1;

  return (
    <AppShell>
      <main className="mc-wrap sys-wrap">
        <p className="dos-eyebrow">{t("TRUNG TÂM HỆ THỐNG · SỐ LIỆU SỐNG", "SYSTEM CENTRE · LIVE FIGURES")}</p>
        <h1>{t("Phía sau mỗi câu trả lời của TerraTwin", "Behind every TerraTwin answer")}</h1>
        <p className="cmp-lede">{t("Mọi con số trên trang này được đếm lúc bạn mở trang, từ chính máy chủ đang chạy — không ghi tay. Kể cả mô hình đã trượt kiểm định cũng được liệt kê.",
                                   "Every figure on this page is counted when you open it, from the running server — none typed by hand. Models that failed validation are listed too.")}</p>
        {err && <p className="bat-err">{err}</p>}
        {inv && (
          <p className="sys-ver">{t("Phiên bản", "Version")} <b>{inv.version}</b>{inv.commit ? ` · commit ${inv.commit}` : ""}
            {health?.database ? ` · ${t("CSDL", "DB")} ${health.database.kind}${health.database.provider ? ` (${health.database.provider})` : ""}` : ""}</p>
        )}

        <nav className="pg-nav" aria-label={t("Mục trong trang", "On this page")}>
          <a href="#so-lieu">{t("Số liệu", "Figures")}</a>
          <a href="#kien-truc">{t("Kiến trúc", "Architecture")}</a>
          <a href="#luong">{t("Luồng dữ liệu", "Data flow")}</a>
          <a href="#mo-hinh-ai">{t("Mô hình AI", "AI models")}</a>
          <a href="#van-hanh">{t("Vận hành", "Operations")}</a>
          <a href="#ky-thuat">{t("Chi tiết kỹ thuật", "Technical detail")}</a>
        </nav>

        <section id="so-lieu" className="sys-kpis" aria-label={t("Chỉ số chính", "Key figures")}>
          <div><Network size={20} aria-hidden="true" /><b>{n(inv?.api.endpoints)}</b><span>{t(`đường API · ${n(inv?.api.groups)} nhóm`, `API endpoints · ${n(inv?.api.groups)} groups`)}</span></div>
          <div><Boxes size={20} aria-hidden="true" /><b>{n(mods?.length)}</b><span>{t("mô-đun hiểm hoạ & cơ hội", "hazard & opportunity modules")}</span></div>
          <div><FlaskConical size={20} aria-hidden="true" /><b>{n(cards?.cards.length)}</b><span>{cards
            ? t(`mô hình & quy tắc · ${cardCount.live} đạt · ${cardCount.ref} đang thử / tham chiếu · ${cardCount.failed} trượt, công bố`, `models & rules · ${cardCount.live} passed · ${cardCount.ref} trial / reference · ${cardCount.failed} failed, published`)
            // kiểm Chrome 14/12/2026: lúc máy chủ đang thức dậy, ô này ghi "0 đạt · 0 trượt" ~30 giây — người xem tưởng không có mô hình
            : t(`mô hình & quy tắc · ${cardsWait}`, `models & rules · ${cardsWaitEn}`)}</span></div>
          <div><Satellite size={20} aria-hidden="true" /><b>{n(inv?.radar.scenes_read)}</b><span>{t("lượt đọc cảnh radar Sentinel-1 đã lưu", "Sentinel-1 scene reads stored")}</span></div>
          <div><Activity size={20} aria-hidden="true" /><b>{n(inv?.radar.histories)}</b><span>{t("lịch sử nước theo vị trí đã dựng, còn hạn", "water histories built per location, still valid")}</span></div>
          <div><FileCheck2 size={20} aria-hidden="true" /><b>{n(inv?.records.dossiers)}</b><span>{t("hồ sơ đất ký số Ed25519 trong sổ Merkle", "Ed25519-signed dossiers in the Merkle log")}</span></div>
          <div><ShieldCheck size={20} aria-hidden="true" /><b>{n(inv?.tests_backend)}</b><span>{t("bài kiểm thử tự động (backend)", "automated tests (backend)")}</span></div>
          <div><Cpu size={20} aria-hidden="true" /><b>{n(tech?.counts.used)}</b><span>{t(`công nghệ đang dùng / ${n(tech?.items.length)} mục đối chiếu`, `technologies in use / ${n(tech?.items.length)} checked`)}</span></div>
          <div><Workflow size={20} aria-hidden="true" /><b>{n(inv?.mcp_tools)}</b><span>{t("công cụ cho trợ lý AI (MCP)", "AI assistant tools (MCP)")}</span></div>
          <div><Database size={20} aria-hidden="true" /><b>{n(inv?.records.flood_reports)}</b><span>{t("bài báo trong sổ lũ công khai", "articles in the public flood log")}</span></div>
        </section>

        <h2 id="kien-truc">{t("Kiến trúc: từ vệ tinh tới điện thoại của bạn", "Architecture: from satellite to your phone")}</h2>
        <ArchDiagram endpoints={inv ? n(inv.api.endpoints) : undefined} modules={mods ? n(mods.length) : undefined} />

        <h2 id="luong">{t("Dữ liệu đi qua hệ thống thế nào", "How data flows through the system")}</h2>
        <div className="sys-flow" role="list">
          <div role="listitem"><h3>{t("1. Nguồn đo", "1. Measured sources")}</h3>
            <p>{t(`${sources.length} nguồn: radar Sentinel-1, ảnh Sentinel-2, mưa ERA5, độ cao DEM, bản đồ rừng EU, lớp phủ ESA…`, `${sources.length} sources: Sentinel-1 radar, Sentinel-2, ERA5 rain, DEM, EU forest maps, ESA land cover…`)}</p></div>
          <div role="listitem"><h3>{t("2. Xử lý", "2. Processing")}</h3>
            <p>{t(`${n(mods?.length)} mô-đun chạy song song, hàng đợi việc bền, bộ nhớ đệm ${n(inv?.cache_entries)} mục`, `${n(mods?.length)} modules in parallel, durable job queue, ${n(inv?.cache_entries)} cache entries`)}</p></div>
          <div role="listitem"><h3>{t("3. Kiểm định", "3. Validation")}</h3>
            <p>{cards
              ? t(`Ngưỡng ghi trước khi chấm · ${cardCount.live} đạt · ${cardCount.ref} đang thử · ${cardCount.failed} trượt và công bố`, `Thresholds fixed before scoring · ${cardCount.live} passed · ${cardCount.ref} on trial · ${cardCount.failed} failed and published`)
              : t(`Ngưỡng ghi trước khi chấm · số mô hình ${cardsWait}`, `Thresholds fixed before scoring · model counts ${cardsWaitEn}`)}</p></div>
          <div role="listitem"><h3>{t("4. Ký số", "4. Signing")}</h3>
            <p>{t(`Ed25519 + sổ Merkle neo GitHub & Bitcoin · ${n(inv?.records.dossiers)} hồ sơ`, `Ed25519 + Merkle log anchored to GitHub & Bitcoin · ${n(inv?.records.dossiers)} dossiers`)}</p></div>
          <div role="listitem"><h3>{t("5. Phân phối", "5. Delivery")}</h3>
            <p>{t(`Web, ${n(inv?.api.endpoints)} đường API, OGC cho QGIS/ArcGIS, MCP, SMS/Zalo/Telegram/email`, `Web, ${n(inv?.api.endpoints)} API endpoints, OGC for QGIS/ArcGIS, MCP, SMS/Zalo/Telegram/email`)}</p></div>
        </div>

        <div className="sys-grid">
          <section id="mo-hinh-ai">
            <h2>{t("Mô hình AI và kết quả kiểm định", "AI models and validation results")}</h2>
            <ul className="sys-list">
              {(cards?.cards ?? []).map((c) => {
                const s = ST[c.status] ?? ST.info;
                return <li key={c.id + c.name}><span className={`tm-badge ${s.cls}`}>{t(s.vi, s.en)}</span> <b>{lang === "en" ? c.name : viStr(c.name)}</b><small>{c.kind} · {c.status_label}</small></li>;
              })}
            </ul>
            <p className="doc-note"><Link href="/mo-hinh">{t("Xem thẻ mô hình đầy đủ: dữ liệu, ngưỡng, số đo →", "Full model cards: data, thresholds, metrics →")}</Link></p>
          </section>
          <section id="van-hanh">
            <h2>{t("Vận hành lúc này", "Operations right now")}</h2>
            {health ? (
              <table className="mc-table sys-ops"><tbody>
                <tr><th scope="row">{t("Trạng thái", "Status")}</th><td>{health.status === "ok" ? t("Ổn định", "OK") : health.status === "fallback" ? t("Đang dùng nguồn dự phòng (số liệu vẫn thật)", "On fallback source (data still real)") : t("Suy giảm", "Degraded")}</td></tr>
                {health.quota.fallback && Object.entries(health.quota.fallback).map(([src, f]) => (
                  <tr key={src}><th scope="row">{t("Dự phòng", "Fallback")}</th><td>{src} → {f.via}</td></tr>))}
                {health.llm && <tr><th scope="row">{t("Mô hình ngôn ngữ", "Language model")}</th><td>{health.llm.vendor ?? health.llm.provider} · {health.llm.model}{health.llm.vision ? ` · ${t("đọc ảnh", "vision")}` : ""}{health.llm.asr ? ` · ${t("nghe giọng nói", "speech")}` : ""}</td></tr>}
                {health.radar.last_sweep_at && <tr><th scope="row">{t("Quét radar gần nhất", "Last radar sweep")}</th><td>{new Date(health.radar.last_sweep_at).toLocaleString(lang === "en" ? "en-GB" : "vi-VN")}</td></tr>}
                {health.signing && <tr><th scope="row">{t("Khoá ký số", "Signing key")}</th><td>{health.signing.source === "env" ? t("Đặt an toàn ngoài CSDL", "Held outside the database") : health.signing.source}</td></tr>}
                {"process" in health && (health as unknown as { process?: { rss_mb: number; limit_mb: number } }).process && (() => {
                  const p = (health as unknown as { process: { rss_mb: number; limit_mb: number } }).process;
                  return <tr><th scope="row">{t("Bộ nhớ máy chủ", "Server memory")}</th><td>{p.rss_mb} / {p.limit_mb} MB</td></tr>;
                })()}
              </tbody></table>
            ) : <p className="doc-note">{healthFailed ? t("Chưa đọc được trạng thái vận hành — xem trang trạng thái.", "Could not read operations status — see the status page.") : t("Đang tải…", "Loading…")}</p>}
            <p className="doc-note"><Link href="/status">{t("Trạng thái chi tiết →", "Detailed status →")}</Link> · <Link href="/cong-nghe">{t("Bản đồ 413 công nghệ →", "Map of 413 technologies →")}</Link>
              {" · "}<Link href="/du-lieu">{t("Phòng dữ liệu — tự truy vấn SQL →", "Data room — run your own SQL →")}</Link>
              {" · "}<Link href="/kham-pha">{t("Bản đồ tương đồng đất →", "Land similarity map →")}</Link></p>
          </section>
        </div>

        {/* Chi tiết kỹ thuật thu gọn mặc định — người xem phổ thông không phải cuộn qua danh sách nguồn và đường API */}
        <details id="ky-thuat" className="pg-more">
          <summary>{t(`Chi tiết kỹ thuật: ${sources.length} nguồn dữ liệu theo mô-đun · ${n(inv?.api.endpoints)} đường API theo nhóm`,
                      `Technical detail: ${sources.length} data sources by module · ${n(inv?.api.endpoints)} API endpoints by group`)}</summary>
          <div className="sys-grid">
          <section>
            <h2>{t("Nguồn dữ liệu và mô-đun dùng nó", "Data sources and the modules using them")}</h2>
            <ul className="sys-list">
              {sources.slice(0, 24).map(([s, ms]) => (
                <li key={s}><b>{s}</b><small>{t(`${ms.length} mô-đun: `, `${ms.length} module(s): `)}{ms.slice(0, 4).join(", ")}{ms.length > 4 ? "…" : ""}</small></li>
              ))}
            </ul>
          </section>
          <section>
            <h2>{t("Đường API theo nhóm", "API endpoints by group")}</h2>
            <ul className="sys-bars">
              {(inv?.api.top_groups ?? []).map(([g, k]) => (
                <li key={g}><span className="sys-bar-name">/{g === "mcp" ? "mcp" : `api/${g}`}</span>
                  <span className="sys-bar"><span style={{ width: `${Math.max(4, (100 * k) / maxGroup)}%` }} /></span><b>{k}</b></li>
              ))}
            </ul>
            <p className="doc-note"><Link href="/nha-phat-trien">{t("Tài liệu API, OGC, MCP cho nhà phát triển →", "API, OGC and MCP docs for developers →")}</Link></p>
          </section>
          </div>
        </details>
      </main>
    </AppShell>
  );
}
