"use client";

/**
 * THẺ MÔ HÌNH (GĐ5) — mọi mô hình / quy tắc AI của TerraTwin, KỂ CẢ cái đã trượt: dữ liệu, cách chia tập, điểm trên
 * tập giữ lại so với ngưỡng đặt trước, giới hạn đã biết, trường hợp không nên dùng, mã nguồn. Số đọc từ API, API
 * đọc thẳng từ tệp kiểm định đã commit — không ai gõ tay số đẹp vào đây.
 */
import { useEffect, useMemo, useState } from "react";
import AppShell from "@/components/AppShell";
import { getModelCards, type AiModelCards } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const ST: Record<string, string> = { accepted: "mc-ok", active_v1: "mc-mid", pending: "mc-mid", rejected: "mc-bad" };
// 30/11/2026 — trang dài 25 000 px trên điện thoại (23 thẻ mở hết bảng). Nay: thanh tóm tắt Đạt/Đang thử/Trượt làm bộ lọc +
// ô tìm; thẻ thu gọn còn tên, trạng thái, chỉ số chính so với ngưỡng — bấm mới mở bảng chi tiết. Thẻ TRƯỢT vẫn hiện đủ như cũ.
type Grp = "ok" | "mid" | "bad";
const grp = (status: string): Grp => (ST[status] === "mc-ok" ? "ok" : ST[status] === "mc-bad" ? "bad" : "mid");

export default function ModelCardsPage() {
  const { t, lang } = useLang();
  const [d, setD] = useState<AiModelCards | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { getModelCards().then(setD).catch((e) => setErr(e.message)); }, [lang]);
  const [f, setF] = useState<"all" | Grp>("all");
  const [q, setQ] = useState("");
  const counts = useMemo(() => {
    const c: Record<Grp, number> = { ok: 0, mid: 0, bad: 0 };
    for (const x of d?.cards ?? []) c[grp(x.status)]++;
    return c;
  }, [d]);
  const cards = useMemo(() => {
    const k = q.trim().toLowerCase();
    return (d?.cards ?? []).filter((c) => (f === "all" || grp(c.status) === f) &&
      (!k || `${c.name} ${c.kind} ${c.task} ${c.status_label}`.toLowerCase().includes(k)));
  }, [d, f, q]);

  return (
    <AppShell>
      <main className="mc-wrap">
        <p className="dos-eyebrow">{t("THẺ MÔ HÌNH · TERRATWIN", "MODEL CARDS · TERRATWIN")}</p>
        <h1>{t("Mọi mô hình AI, kể cả cái đã trượt", "Every AI model, including the ones that failed")}</h1>
        {d && <p className="cmp-lede">{d.rule}</p>}
        <p className="doc-note"><a href="/cong-nghe">{t("Xem bản đồ công nghệ: 413 mục khoa học máy tính, dữ liệu, AI — dùng ở đâu, hay vì sao không dùng →",
                                                      "See the technology map: 413 CS, data and AI items — where used, or why not →")}</a></p>
        {err && <p className="bat-err">{err}</p>}
        {!d && !err && <p className="doc-note">{t("Đang tải…", "Loading…")}</p>}
        {d && (
          <div className="tm-filter mc-filter" role="group" aria-label={t("Lọc thẻ mô hình", "Filter model cards")}>
            {([["all", t(`Tất cả (${d.cards.length})`, `All (${d.cards.length})`)],
               ["ok", t(`✓ Đạt ngưỡng (${counts.ok})`, `✓ Passed (${counts.ok})`)],
               ["mid", t(`◐ Đang thử / chờ (${counts.mid})`, `◐ Trial / pending (${counts.mid})`)],
               ["bad", t(`✗ Trượt — công bố (${counts.bad})`, `✗ Failed — published (${counts.bad})`)]] as const).map(([k, label]) => (
              <button key={k} type="button" className={`${f === k ? "on" : ""} mcf-${k}`} aria-pressed={f === k} onClick={() => setF(k)}>{label}</button>
            ))}
            <input className="bat-input" placeholder={t("Tìm: lũ, mặn, trợ lý, EUDR…", "Search: flood, salinity, copilot, EUDR…")} value={q}
                   onChange={(e) => setQ(e.target.value)} aria-label={t("Tìm thẻ mô hình", "Search model cards")} />
          </div>
        )}
        {d && cards.length === 0 && <p className="doc-note">{t("Không có thẻ nào khớp.", "No matching cards.")}</p>}
        <div className="mc-grid">
          {cards.map((c) => {
            const key = c.metrics.find((m) => m.passed != null) ?? c.metrics[0];
            return (
            <article key={c.id} className={`mc-card ${ST[c.status] ?? "mc-mid"}`}>
              <header>
                <span className="mc-kind">{c.kind}</span>
                <h2>{c.name}</h2>
                <b className="mc-status">{c.status_label}</b>
              </header>
              <p className="mc-task">{c.task}</p>
              {key && (
                <p className={`mc-key ${key.passed === true ? "mc-pass" : key.passed === false ? "mc-fail" : ""}`}>
                  <span>{key.label}</span>
                  <b>{key.value ?? "—"}{key.passed === true ? " ✓" : key.passed === false ? " ✗" : ""}</b>
                  {key.threshold && <small>{t(`ngưỡng ${key.threshold}`, `threshold ${key.threshold}`)}</small>}
                </p>
              )}
              <details className="mc-more">
                <summary>{t("Xem bảng số, dữ liệu, giới hạn", "Metrics, data, limits")}</summary>
              {c.metrics.length > 0 && (
                <table className="mc-table">
                  <thead><tr><th>{t("Chỉ số", "Metric")}</th><th>{t("Kết quả", "Result")}</th><th>{t("Ngưỡng đặt trước", "Pre-set threshold")}</th></tr></thead>
                  <tbody>
                    {c.metrics.map((m, i) => (
                      <tr key={i}>
                        <td>{m.label}</td>
                        <td className={m.passed === true ? "mc-pass" : m.passed === false ? "mc-fail" : ""}>
                          {m.value ?? "—"}{m.passed === true ? " ✓" : m.passed === false ? " ✗" : ""}</td>
                        <td>{m.threshold}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <dl>
                <dt>{t("Dữ liệu", "Data")}</dt><dd>{c.data ?? "—"}</dd>
                <dt>{t("Chia tập / cổng", "Split / gate")}</dt><dd>{c.split}</dd>
                {c.limits && <><dt>{t("Giới hạn đã biết", "Known limits")}</dt><dd>{c.limits}</dd></>}
                <dt>{t("Không nên dùng cho", "Not for")}</dt><dd>{c.not_for}</dd>
              </dl>
              <a href={c.code} target="_blank" rel="noreferrer" className="mc-code">{t("Mã nguồn", "Source code")} →</a>
              </details>
            </article>
            );
          })}
        </div>
      </main>
    </AppShell>
  );
}
