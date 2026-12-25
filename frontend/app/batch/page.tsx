"use client";

/**
 * THẨM ĐỊNH HÀNG LOẠT — dán / tải CSV nhiều thửa → bảng rủi ro cả danh mục.
 *
 * Cho cán bộ tín dụng, hợp tác xã, bảo hiểm: họ không mở từng thửa trên bản đồ.
 * Máy chủ chạy nền (hàng đợi bền), trang hỏi tiến độ; kết quả lưu theo tài
 * khoản để mở lại, tải CSV (mở được bằng Excel), hoặc xoá.
 */

import GuestPreview from "@/components/GuestPreview";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import BizTabs from "@/components/BizTabs";
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  batchTemplateUrl, deleteBatch, downloadBatchCsv, getBatch, getToken, listBatches, streamBatch, submitBatch,
  type BatchRow, type BatchRowError, type BatchRunInfo, type BatchState, type BatchSummary,
  listBatchWatches, unwatchBatch, watchBatch, type BatchWatch,
} from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { RANK, ResultView } from "@/components/BatchResult";
// 6/12/2026: kết quả thẩm định MẪU thật (ops/batch_sample.py chạy batch.run trên 8 thửa mẫu) cho khách chưa đăng nhập.
import batchSample from "@/data/batch_sample.json";


export default function BatchPage() {
  const { t, lang } = useLang();
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [csv, setCsv] = useState("");
  const [title, setTitle] = useState("");
  const [submitErr, setSubmitErr] = useState<string | null>(null);
  const [rowErrors, setRowErrors] = useState<BatchRowError[]>([]);
  const [busy, setBusy] = useState(false);
  const [runs, setRuns] = useState<BatchRunInfo[]>([]);
  const [current, setCurrent] = useState<BatchState | null>(null);
  const [maxRows, setMaxRows] = useState(50);

  // 6/12/2026: giám sát danh mục định kỳ — mỗi tuần thẩm định lại, báo thửa đổi (backend services/batch_watch.py)
  const [watches, setWatches] = useState<BatchWatch[]>([]);
  const refreshRuns = useCallback(async () => {
    const r = await listBatches();
    setRuns(r.runs);
    if (r.max_rows) setMaxRows(r.max_rows);
    listBatchWatches().then((w) => setWatches(w.items)).catch(() => {});
    return r;
  }, []);

  useEffect(() => {
    const ok = Boolean(getToken());
    setAuthed(ok);
    if (!ok) return;
    refreshRuns().then((r) => {
      if (r.active) setCurrent({ id: r.active.id, state: r.active.state as BatchState["state"], progress: r.active.progress });
      else if (r.runs[0]) getBatch(r.runs[0].id).then(setCurrent).catch(() => {});
    }).catch((e) => setSubmitErr(e.message));
  }, [refreshRuns]);

  // Đang chạy → tiến độ ĐẨY VỀ qua Server-Sent Events (8/12/2026); mỗi luồng ~2 phút rồi mở lượt mới — chính các lượt mở
  // lại giữ máy chủ gói free không ngủ. Luồng hỏng (proxy chặn, máy chủ bản cũ chưa có /events) → quay về hỏi lặp 3 giây.
  const runId = current && (current.state === "queued" || current.state === "running") ? current.id : null;
  useEffect(() => {
    if (!runId) return;
    const ctl = new AbortController();
    let poll: ReturnType<typeof setInterval> | undefined;
    const onState = (s: BatchState) => { setCurrent(s); if (s.state === "done") refreshRuns().catch(() => {}); };
    (async () => {
      try {
        for (let k = 0; k < 60; k++) {
          if (await streamBatch(runId, onState, ctl.signal) === "done") return;
        }
      } catch {
        if (ctl.signal.aborted) return;
      }
      poll = setInterval(async () => {
        try { onState(await getBatch(runId)); } catch { /* thử lại ở nhịp sau */ }
      }, 3000);
    })();
    return () => { ctl.abort(); if (poll) clearInterval(poll); };
  }, [runId, refreshRuns]);

  async function submit() {
    setBusy(true);
    setSubmitErr(null);
    setRowErrors([]);
    try {
      const r = await submitBatch(csv, title);
      setRowErrors(r.errors);
      setCurrent({ id: r.job_id, state: "queued", progress: { done: 0, total: r.rows, current: "" } });
    } catch (e) {
      setSubmitErr((e as Error).message);
      setRowErrors((e as Error & { rowErrors?: BatchRowError[] }).rowErrors ?? []);
    } finally {
      setBusy(false);
    }
  }

  const rows = useMemo(() => [...(current?.rows ?? [])].sort((a, b) =>
    (RANK[a.risk_level] ?? 9) - (RANK[b.risk_level] ?? 9) || (a.score ?? 999) - (b.score ?? 999)),
  [current?.rows]);
  const s = current?.summary;

  return (
    <AppShell>
      <BizTabs />

      <main className="bat-wrap">
        <h1>{t("Thẩm định hàng loạt", "Batch appraisal")}</h1>
        <p className="doc-lede">{t(
          `Dán hoặc tải lên bảng toạ độ nhiều thửa (tối đa ${maxRows} thửa mỗi lần). Mỗi thửa được kiểm loại đất thật (ESA WorldCover), rủi ro hiện tại từ dữ liệu thật và mười năm hiểm hoạ — rồi gộp thành bảng rủi ro cả danh mục.`,
          `Paste or upload a table of plot coordinates (up to ${maxRows} per run). Each plot gets its real land type (ESA WorldCover), current risk from real data and ten years of hazards — then everything is rolled up into a portfolio risk table.`)}</p>
        <PageImage name="batch-dak-lak" />

        {authed === false && (
          <GuestPreview
            why={{ vi: "Cần tài khoản (miễn phí) vì kết quả là danh mục của tổ chức bạn — chỉ bạn xem được.",
                   en: "An account (free) is needed because the result is your organisation's portfolio — visible only to you." }}
            steps={[
              { vi: `Dán hoặc tải lên bảng CSV: mã thửa, vĩ độ, kinh độ, diện tích (tối đa ${maxRows} thửa mỗi lần).`,
                en: `Paste or upload a CSV: plot ID, latitude, longitude, area (up to ${maxRows} plots per run).` },
              { vi: "TerraTwin kiểm từng thửa: loại đất thật (ESA WorldCover), rủi ro hiện tại, mười năm hiểm hoạ.",
                en: "TerraTwin checks every plot: real land type (ESA WorldCover), current risk, ten years of hazards." },
              { vi: "Nhận bảng rủi ro cả danh mục, tải về CSV để đưa vào hồ sơ tín dụng / bảo hiểm.",
                en: "Get a portfolio risk table and download it as CSV for credit / insurance files." },
            ]}
            gets={[
              { vi: "Thửa nào rủi ro cao nhất, vì sao, kèm nguồn dữ liệu từng cột", en: "Which plots carry the most risk, why, with the data source of every column" },
              { vi: "Lưu từng lượt thẩm định để so lại sau", en: "Each run saved so you can compare later" },
            ]}
            extra={<a className="bat-btn ghost" href={batchTemplateUrl()}>{t("Tải tệp CSV mẫu", "Download the CSV template")}</a>}
          />
        )}
        {authed === false && <SampleResult />}

        {authed && (
          <>
            <section className="bat-card">
              <div className="bat-row">
                <input id="batch-title" className="bat-input" placeholder={t("Tên danh mục (tuỳ chọn), vd: Khoản vay Q4", "Portfolio name (optional), e.g. Q4 loans")}
                       value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
                <label className="bat-btn ghost">
                  {t("Chọn tệp CSV", "Choose CSV file")}
                  <input id="batch-file" type="file" accept=".csv,text/csv" hidden
                         onChange={async (e) => { const f = e.target.files?.[0]; if (f) setCsv(await f.text()); }} />
                </label>
                <a className="bat-btn ghost" href={batchTemplateUrl()}>{t("Tải tệp mẫu", "Download template")}</a>
              </div>
              <textarea id="batch-csv" className="bat-csv" rows={7} spellCheck={false} value={csv}
                        onChange={(e) => setCsv(e.target.value)}
                        placeholder={"ma,lat,lon,area_ha\nKV-001,16.4600,107.5900,0.3\nKV-002,10.4000,105.2000,1.5"} />
              <div className="bat-row">
                <button className="bat-btn" disabled={busy || !csv.trim()} onClick={submit}>
                  {busy ? t("Đang gửi…", "Submitting…") : t("Thẩm định danh mục", "Appraise portfolio")}
                </button>
                <small>{t("Nhận cột ma/lat/lon/area_ha hoặc vi_do/kinh_do/dien_tich, tuỳ chọn ma_dinh_danh (12 chữ số, Nghị định 326/2026); dấu , hoặc ; (Excel tiếng Việt).",
                          "Accepts ma/lat/lon/area_ha or vi_do/kinh_do/dien_tich, optional ma_dinh_danh (12-digit location ID, Decree 326/2026); comma or semicolon (Vietnamese Excel).")}</small>
              </div>
              {submitErr && <p className="bat-err">{submitErr}</p>}
              {rowErrors.length > 0 && (
                <ul className="bat-rowerr">
                  {rowErrors.slice(0, 20).map((e) => <li key={e.line}>{t("Dòng", "Line")} {e.line}: {e.message}</li>)}
                </ul>
              )}
            </section>

            {current && (current.state === "queued" || current.state === "running") && (
              <section className="bat-card">
                <b>{t("Đang thẩm định…", "Appraising…")}</b>
                <div className="bat-bar"><span style={{ width: `${current.progress?.total ? (100 * current.progress.done) / current.progress.total : 3}%` }} /></div>
                <small>{current.progress?.done ?? 0}/{current.progress?.total ?? "?"} {t("thửa", "plots")}
                  {current.progress?.current ? ` · ${current.progress.current}` : ""}
                  {current.progress?.phase === "paused_quota" &&
                    <> · <b>{t("đang TẠM DỪNG: nguồn dữ liệu miễn phí báo quá hạn mức — tự chạy tiếp khi thông",
                               "PAUSED: a free data source reports its quota exceeded — resumes automatically")}</b></>}</small>
                <p className="bat-keepopen">{t(
                  "Giữ trang này mở tới khi xong. Máy chủ gói miễn phí ngủ sau 15 phút không có ai truy cập; nếu bạn đóng trang, lô sẽ dừng và tự chạy tiếp từ thửa dở khi bạn mở lại trang này.",
                  "Keep this page open until it finishes. The free-tier server sleeps after 15 minutes with no visitors; if you close the page the batch pauses and resumes from the last plot when you reopen this page.")}</p>
              </section>
            )}
            {current?.state === "error" && <p className="bat-err">{current.message ?? current.error}</p>}

            {current?.state === "done" && s && (
              <section className="bat-card">
                <div className="bat-row bat-between">
                  <h2>{current.title || t("Kết quả thẩm định", "Appraisal result")}</h2>
                  <div className="bat-row">
<Link prefetch={false} className="bat-btn" href={`/bao-cao?batch=${encodeURIComponent(current.id)}`}>{t("Báo cáo PDF", "PDF report")}</Link>
                    {watches.some((w) => w.source_run_id === current.id || w.last_run_id === current.id)
                      ? <span className="eu-badge eu-low">{t("Đang theo dõi hằng tuần", "Watched weekly")}</span>
                      : <button className="bat-btn ghost" onClick={() => watchBatch(current.id).then(() => refreshRuns()).catch((e) => setSubmitErr(e.message))}>
                          {t("Theo dõi hằng tuần", "Watch weekly")}</button>}
                    <button className="bat-btn ghost" onClick={() => downloadBatchCsv(current.id).catch((e) => setSubmitErr(e.message))}>{t("Tải CSV", "Download CSV")}</button>
                    <button className="bat-btn ghost danger" onClick={async () => {
                      await deleteBatch(current.id).catch((e) => setSubmitErr(e.message));
                      setCurrent(null); refreshRuns().catch(() => {});
                    }}>{t("Xoá", "Delete")}</button>
                  </div>
                </div>
                <ResultView s={s} rows={rows} />
              </section>
            )}

            {watches.length > 0 && (
              <section className="bat-card bw-card">
                <h2>{t("Danh mục đang theo dõi", "Watched portfolios")}</h2>
                <p className="ws-hint">{t("Mỗi tuần TerraTwin thẩm định lại đúng các thửa này, so với lần trước và báo thửa đổi mức rủi ro qua kênh bạn đã cài ở Tài khoản (email, Zalo, Telegram, webhook).",
                                          "Every week TerraTwin re-appraises these plots, compares with last time and reports plots whose risk changed through the channels set in Account (email, Zalo, Telegram, webhook).")}</p>
                <ul className="bw-list">
                  {watches.map((w) => (
                    <li key={w.id}>
                      <div className="bat-row bat-between">
                        <b>{w.title || w.source_run_id}</b>
                        <button className="doc-link-btn" onClick={() => unwatchBatch(w.id).then(() => refreshRuns()).catch((e) => setSubmitErr(e.message))}>{t("Bỏ theo dõi", "Stop watching")}</button>
                      </div>
                      <small>{w.pending_run_id ? t("Đang thẩm định lại…", "Re-appraising…")
                        : w.last_checked_at ? t(`Kiểm gần nhất ${new Date(w.last_checked_at).toLocaleDateString("vi-VN")} · lần tới sau 7 ngày`, `Last checked ${new Date(w.last_checked_at).toLocaleDateString("en-GB")} · next after 7 days`) : ""}</small>
                      {w.last_diff?.headline && <p className={w.last_diff.worse ? "bw-head bad" : "bw-head"}>{w.last_diff.headline}</p>}
                      {(w.last_diff?.changed?.length ?? 0) > 0 && (
                        <ul className="bw-changes">
                          {w.last_diff!.changed.map((c) => (
                            <li key={c.ref}><b>{c.ref}</b> — {c.notes.join("; ")}{" "}
                              <Link prefetch={false} href={`/bao-cao?lat=${c.lat}&lon=${c.lon}`}>{t("báo cáo thửa", "plot report")}</Link></li>
                          ))}
                        </ul>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {runs.length > 0 && (
              <section className="bat-card">
                <h2>{t("Các lần thẩm định trước", "Previous appraisals")}</h2>
                <ul className="bat-runs">
                  {runs.map((r) => (
                    <li key={r.id}>
                      <button className="doc-link-btn" onClick={() => getBatch(r.id).then(setCurrent).catch((e) => setSubmitErr(e.message))}>
                        {r.title || r.id.slice(0, 8)}
                      </button>
                      <small>{new Date(r.created_at).toLocaleString(lang === "en" ? "en-GB" : "vi-VN")} · {r.n_rows} {t("thửa", "plots")}{r.headline ? ` · ${r.headline}` : ""}</small>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </main>
    </AppShell>
  );
}

/** Khách chưa đăng nhập (ngân hàng, bảo hiểm) thấy NGAY bảng rủi ro danh mục trông ra sao — số THẬT, ghi ngày tính. */
function SampleResult() {
  const { t, lang } = useLang();
  const d = (lang === "en" ? batchSample.en : batchSample.vi) as unknown as { rows: BatchRow[]; summary: BatchSummary };
  const rows = [...d.rows].sort((a, b) => (RANK[a.risk_level] ?? 9) - (RANK[b.risk_level] ?? 9) || (a.score ?? 999) - (b.score ?? 999));
  const when = new Date(batchSample.computed_at);
  const day = `${String(when.getDate()).padStart(2, "0")}/${String(when.getMonth() + 1).padStart(2, "0")}/${when.getFullYear()}`;
  return (
    <section className="bat-card bat-sample">
      <h2>{t(`Kết quả mẫu — ${batchSample.plots} thửa có thật`, `Sample result — ${batchSample.plots} real plots`)}</h2>
      <p className="doc-note">{t(
        `Chạy đúng bộ thẩm định này trên ${batchSample.plots} thửa mẫu mà trang Hôm nay canh mỗi ngày, bằng dữ liệu thật, ngày ${day}. Danh mục của bạn ra bảng như dưới đây. Không có diện tích thật nên cột diện tích để trống. Cột "Điểm 7 ngày tới" là thời tiết sắp tới (ngày tính đang mùa khô); cột ngập/hạn 10 năm mới là chỗ các thửa khác nhau.`,
        `The same appraisal run on the ${batchSample.plots} sample plots the Today page watches daily, with real data, on ${day}. Your portfolio produces a table like this. No real areas, so the area column is empty. "Score, next 7 days" is the coming weather (dry season on that day); the 10-year flood/drought columns are where plots differ.`)}</p>
      <ResultView s={d.summary} rows={rows} />
      <p className="bat-row"><Link prefetch={false} className="bat-btn ghost" href="/bao-cao?mau=1">{t("Xem bản báo cáo in (PDF) của danh mục mẫu", "View the printable (PDF) report of the sample portfolio")}</Link></p>
    </section>
  );
}
