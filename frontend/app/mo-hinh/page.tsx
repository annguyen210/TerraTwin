"use client";

/**
 * THẺ MÔ HÌNH (GĐ5) — mọi mô hình / quy tắc AI của TerraTwin, KỂ CẢ cái đã trượt: dữ liệu, cách chia tập, điểm trên
 * tập giữ lại so với ngưỡng đặt trước, giới hạn đã biết, trường hợp không nên dùng, mã nguồn. Số đọc từ API, API
 * đọc thẳng từ tệp kiểm định đã commit — không ai gõ tay số đẹp vào đây.
 */
import { useEffect, useMemo, useState } from "react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { getModelCards, verdictStats, type AiModelCards, type VerdictStats } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { viStr } from "@/lib/vnTime";

const ST: Record<string, string> = { accepted: "mc-ok", active_v1: "mc-mid", pending: "mc-mid", rejected: "mc-bad" };
// 30/11/2026 — trang dài 25 000 px trên điện thoại (23 thẻ mở hết bảng). Nay: thanh tóm tắt Đạt/Đang thử/Trượt làm bộ lọc +
// ô tìm; thẻ thu gọn còn tên, trạng thái, chỉ số chính so với ngưỡng — bấm mới mở bảng chi tiết. Thẻ TRƯỢT vẫn hiện đủ như cũ.
type Grp = "ok" | "mid" | "bad";
const grp = (status: string): Grp => (ST[status] === "mc-ok" ? "ok" : ST[status] === "mc-bad" ? "bad" : "mid");

/** v1.23.0 (15/12/2026): người dùng thật đối chiếu kết luận với điều họ thấy tận mắt (nút "đúng với thực tế không?" ở trang thửa).
 *  Tách khỏi số kiểm định đăng ký trước; dưới 10 câu đúng/sai thì ghi "chưa đủ", không khoe tỉ lệ. */
function RealUserChecks() {
  const { t, lang } = useLang();
  const [s, setS] = useState<VerdictStats | null>(null);
  const [fail, setFail] = useState(false);
  // mỗi lần tải lại (đổi ngôn ngữ) xoá cờ lỗi cũ — một lần lỗi không giấu mục này mãi (rà mã PR #102)
  useEffect(() => { setFail(false); verdictStats().then(setS).catch(() => setFail(true)); }, [lang]);
  if (fail) return null;
  const pct = (r: number | null) => (r == null ? t("chưa đủ", "not enough") : `${(r * 100).toLocaleString(lang === "en" ? "en-GB" : "vi-VN", { maximumFractionDigits: 0 })}%`);
  return (
    <section id="nguoi-dung" className="ruc" aria-label={t("Người dùng thật đối chiếu", "Real-user checks")}>
      <h2>{t("Người dùng thật đối chiếu với thực tế", "Real users check against reality")}</h2>
      <p className="doc-note">{t(`Ở trang mỗi thửa, người ở đó bấm "Đúng / Sai / Không chắc" dưới từng kết luận. Đây là số đếm thật, tách riêng khỏi kiểm định đăng ký trước; tỉ lệ đúng chỉ hiện khi có từ ${s?.min_for_rate ?? 10} câu đúng/sai trở lên.`,
                                 `On each plot page, people who know the place press "Right / Wrong / Not sure" under each conclusion. These are real counts, kept apart from pre-registered validation; the agreement rate shows only from ${s?.min_for_rate ?? 10} right/wrong answers.`)}</p>
      {!s ? <p className="doc-note">{t("Đang tải…", "Loading…")}</p> : s.total === 0 ? (
        <p className="ruc-empty">{t("Chưa có câu trả lời nào — hãy mở thửa của bạn và đối chiếu kết luận đầu tiên.", "No answers yet — open your plot and check the first conclusion.")}</p>
      ) : (
        <div className="ruc-scroll">{/* 6 cột: cuộn ngang trên điện thoại (rà mã PR #102) */}
        <table className="mc-table">
          <thead><tr><th scope="col">{t("Kết luận", "Conclusion")}</th><th scope="col" className="num">{t("Đúng", "Right")}</th>
            <th scope="col" className="num">{t("Sai", "Wrong")}</th><th scope="col" className="num">{t("Không chắc", "Not sure")}</th>
            <th scope="col" className="num">{t("Người · thửa", "People · plots")}</th><th scope="col" className="num">{t("Tỉ lệ đúng", "Agreement")}</th></tr></thead>
          <tbody>{Object.entries(s.kinds).map(([k, v]) => (
            <tr key={k}><th scope="row">{v.label}</th><td className="num">{v.yes}</td><td className="num">{v.no}</td><td className="num">{v.unsure}</td>
              <td className="num">{v.users} · {v.plots}</td><td className="num">{pct(v.agree_rate)}</td></tr>
          ))}</tbody>
        </table>
        </div>
      )}
    </section>
  );
}

export default function ModelCardsPage() {
  const { t, lang } = useLang();
  // kiểm Chrome 16/12/2026: thẻ mô hình hiện "90.2%", "125.2 mm", "Loại đất — U-Net (2026-10-01)" — số & ngày kiểu Việt khi xem tiếng Việt
  // v1.28.2: ô số liệu của thẻ có thể là SỐ (không phải chuỗi) — v1.28.1 gọi viStr trên số → "e.replace is not a function", sập trang
  const v = <T,>(x: T): T | string => (typeof x === "string" && lang !== "en" ? viStr(x) : x);
  const fx = (x: number, d: number) => (lang === "en" ? x.toFixed(d) : x.toFixed(d).replace(".", ","));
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
        <PageImage name="mo-hinh-ndvi-lam-ha" />
        {d && (
          <>
            <nav className="pg-nav" aria-label={t("Mục trong trang", "On this page")}>
              <a href="#tom-tat">{t("Tóm tắt", "Summary")}</a>
              <a href="#nguoi-dung">{t("Người dùng đối chiếu", "Real-user checks")}</a>
              <a href="#the-mo-hinh" onClick={() => setF("all")}>{t("Mọi thẻ mô hình", "All model cards")}</a>
              <a href="#the-mo-hinh" onClick={() => setF("ok")}>{t(`✓ Đạt (${counts.ok})`, `✓ Passed (${counts.ok})`)}</a>
              <a href="#the-mo-hinh" onClick={() => setF("mid")}>{t(`◐ Đang thử (${counts.mid})`, `◐ Trial (${counts.mid})`)}</a>
              <a href="#the-mo-hinh" onClick={() => setF("bad")}>{t(`✗ Trượt (${counts.bad})`, `✗ Failed (${counts.bad})`)}</a>
            </nav>
            {/* Tóm tắt đưa lên đầu: người xem biết ngay bao nhiêu mô hình, bao nhiêu đạt/trượt trước khi đọc từng thẻ */}
            <section id="tom-tat" className="pg-sum" aria-label={t("Tóm tắt thẻ mô hình", "Model card summary")}>
              <div><b>{d.cards.length}</b><span>{t("mô hình & quy tắc", "models & rules")}</span></div>
              <div className="ok"><b>{counts.ok}</b><span>{t("đạt ngưỡng", "passed")}</span></div>
              <div className="mid"><b>{counts.mid}</b><span>{t("đang thử / chờ", "trial / pending")}</span></div>
              <div className="bad"><b>{counts.bad}</b><span>{t("trượt — vẫn công bố", "failed — still published")}</span></div>
              <p>{t("Mỗi thẻ: ngưỡng ghi trước khi chấm, kết quả trên tập giữ riêng, giới hạn đã biết. Bảng số chi tiết nằm trong nút \"Xem bảng số\" của từng thẻ.",
                    "Each card: threshold fixed before scoring, result on a held-out set, known limits. Detailed tables sit behind each card's \"Metrics\" button.")}</p>
            </section>
          </>
        )}
        <RealUserChecks />

        {d && (
          <div id="the-mo-hinh" className="tm-filter mc-filter" role="group" aria-label={t("Lọc thẻ mô hình", "Filter model cards")}>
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
                <h2>{v(c.name)}</h2>
                <b className="mc-status">{c.status_label}</b>
              </header>
              <p className="mc-task">{v(c.task)}</p>
              {key && (
                <p className={`mc-key ${key.passed === true ? "mc-pass" : key.passed === false ? "mc-fail" : ""}`}>
                  <span>{v(key.label)}</span>
                  <b>{v(key.value) ?? "—"}{key.passed === true ? " ✓" : key.passed === false ? " ✗" : ""}</b>
                  {key.threshold && <small>{t(`ngưỡng ${v(key.threshold)}`, `threshold ${key.threshold}`)}</small>}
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
                        <td>{v(m.label)}</td>
                        <td className={m.passed === true ? "mc-pass" : m.passed === false ? "mc-fail" : ""}>
                          {v(m.value) ?? "—"}{m.passed === true ? " ✓" : m.passed === false ? " ✗" : ""}</td>
                        <td>{v(m.threshold)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {c.index_bench && (
                <div className="pd-tablewrap" tabIndex={0} role="region" aria-label={t("Bảng đo chỉ mục vectơ (cuộn ngang được)", "Vector index bench (scrolls horizontally)")}>
                  {/* Bảng đo chỉ mục: recall@10 so với vét cạn trên vectơ AlphaEarth thật; sản phẩm dùng cây Ball chính xác vì kho ~1 100 vectơ */}
                  <table className="mc-table ma-table">
                    <caption>{t(`Bảng đo chỉ mục trên ${c.index_bench.n_corpus.toLocaleString("vi-VN")} vectơ AlphaEarth thật (${c.index_bench.dim} chiều), ${c.index_bench.n_query} truy vấn, 10 láng giềng — sản phẩm dùng cây Ball chính xác`,
                                `Index bench on ${c.index_bench.n_corpus.toLocaleString("en-US")} real AlphaEarth vectors (${c.index_bench.dim}-d), ${c.index_bench.n_query} queries, 10 neighbours — the product uses an exact ball tree`)}</caption>
                    <thead><tr><th scope="col">{t("Chỉ mục", "Index")}</th><th scope="col">{t("Chính xác?", "Exact?")}</th><th scope="col">recall@10</th>
                      <th scope="col">{t("ms / truy vấn", "ms / query")}</th><th scope="col">{t("Dựng (giây)", "Build (s)")}</th><th scope="col">{t("Byte / vectơ", "Bytes / vector")}</th></tr></thead>
                    <tbody>{c.index_bench.rows.map((r) => (
                      <tr key={r.method} className={r.method === "brute" ? "ma-base" : ""}>
                        <th scope="row">{r.name}</th><td>{r.exact ? t("có", "yes") : t("xấp xỉ", "approx.")}</td><td>{fx(r.recall_at_10, 3)}</td>
                        <td>{fx(r.query_ms, 2)}</td><td>{fx(r.build_s, 1)}</td><td>{r.bytes_per_vector.toFixed(0)}</td>
                      </tr>))}</tbody>
                  </table>
                </div>
              )}
              {c.rain_board && (
                <div className="pd-tablewrap" tabIndex={0} role="region" aria-label={t("Bảng đấu dự báo mưa tháng (cuộn ngang được)", "Monthly rainfall forecast arena (scrolls horizontally)")}>
                  {/* Bảng đấu dự báo mưa tháng: kỹ năng = 1 − MAE mô hình / MAE trung bình khí hậu; ★ = ứng viên chọn trên 2016–2020 */}
                  <table className="mc-table ma-table">
                    <caption>{t("Kỹ năng so với trung bình khí hậu (dương = tốt hơn, âm = tệ hơn) — xếp theo kiểm tra 2021–2025, tầm 1 tháng; ★ = ứng viên chọn trên kiểm định 2016–2020",
                                "Skill vs climatology (positive = better, negative = worse) — ranked by 2021–2025 test, 1-month lead; ★ = candidate picked on 2016–2020")}</caption>
                    <thead><tr><th scope="col">#</th><th scope="col">{t("Mô hình", "Model")}</th><th scope="col">{t("Kiểm định 1 tháng", "Validation 1-month")}</th>
                      <th scope="col">{t("Kiểm tra 1 tháng", "Test 1-month")}</th><th scope="col">{t("Kiểm tra 3 tháng", "Test 3-month")}</th><th scope="col">MAE (mm)</th></tr></thead>
                    <tbody>{c.rain_board.map((r, i) => {
                      const pick = c.rain_board!.filter((x) => !x.baseline).reduce((a, b) => (b.validation_h1_skill > a.validation_h1_skill ? b : a));
                      return (
                        <tr key={r.model} className={r.baseline ? "ma-base" : r.model === pick.model ? "fd-best" : ""}>
                          <td>{i + 1}</td><th scope="row">{r.name}{r.model === pick.model ? " ★" : ""}</th>
                          <td>{fx(r.validation_h1_skill, 3)}</td><td>{fx(r.test_h1_skill, 3)}</td><td>{fx(r.test_h3_skill, 3)}</td><td>{fx(r.test_h1_mae, 1)}</td>
                        </tr>);
                    })}</tbody>
                  </table>
                </div>
              )}
              {c.leaderboard && (
                <div className="pd-tablewrap" tabIndex={0} role="region" aria-label={t("Bảng xếp hạng mô hình (cuộn ngang được)", "Model leaderboard (scrolls horizontally)")}>
                  {/* Bảng đấu mô hình (11/12/2026): mọi mô hình cùng dữ liệu; ★ = ứng viên chọn bằng kiểm định chéo (không theo điểm kiểm tra) */}
                  <table className="mc-table ma-table">
                    <caption>{t("Bảng xếp hạng theo AUC tập kiểm tra (13 tỉnh giữ riêng) — công bố để minh bạch; quyết định chỉ theo ứng viên ★ chọn bằng kiểm định chéo",
                                "Ranked by test AUC (13 held-out provinces) — published for transparency; the decision uses only the ★ cross-validation pick")}</caption>
                    <thead><tr><th scope="col">#</th><th scope="col">{t("Mô hình", "Model")}</th><th scope="col">{t("AUC kiểm định chéo", "CV AUC")}</th><th scope="col">{t("AUC kiểm tra", "Test AUC")}</th><th scope="col">Brier</th></tr></thead>
                    <tbody>{c.leaderboard.map((r, i) => {
                      const pick = c.leaderboard!.reduce((a, b) => (b.model !== "logreg_1var" && (a.model === "logreg_1var" || b.cv_auc > a.cv_auc) ? b : a));
                      return (
                        <tr key={r.model} className={r.model === "logreg_1var" ? "ma-base" : r.model === pick.model ? "fd-best" : ""}>
                          <td>{i + 1}</td><th scope="row">{r.name}{r.model === pick.model ? " ★" : ""}</th>
                          <td>{fx(r.cv_auc, 3)} ± {fx(r.cv_sd, 3)}</td><td>{fx(r.test_auc, 3)}</td><td>{fx(r.test_brier, 3)}</td>
                        </tr>);
                    })}</tbody>
                  </table>
                  {c.side && (
                    <p className="doc-note">
                      {t("Thí nghiệm phụ — mã hoá vùng cho logistic (AUC kiểm tra): ", "Side experiments — region encoding for logistic (test AUC): ")}
                      {c.side.encodings.map((e) => `${e.encoding} ${e.test_auc}`).join(" · ")}.{" "}
                      {t("Chuẩn hoá cho KNN: ", "Scaling for KNN: ")}{c.side.scaling.map((e) => `${e.scaling} ${e.test_auc}`).join(" · ")}.{" "}
                      {t(`Soát dữ liệu: LOF gắn cờ ${c.side.data_quality.lof_flagged}, One-Class SVM ${c.side.data_quality.ocsvm_flagged}, cả hai ${c.side.data_quality.both} điểm (không loại).`,
                         `Data audit: LOF flagged ${c.side.data_quality.lof_flagged}, One-Class SVM ${c.side.data_quality.ocsvm_flagged}, both ${c.side.data_quality.both} points (none removed).`)}
                    </p>
                  )}
                </div>
              )}
              <dl>
                <dt>{t("Dữ liệu", "Data")}</dt><dd>{v(c.data) ?? "—"}</dd>
                <dt>{t("Chia tập / cổng", "Split / gate")}</dt><dd>{v(c.split)}</dd>
                {c.limits && <><dt>{t("Giới hạn đã biết", "Known limits")}</dt><dd>{v(c.limits)}</dd></>}
                <dt>{t("Không nên dùng cho", "Not for")}</dt><dd>{v(c.not_for)}</dd>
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
