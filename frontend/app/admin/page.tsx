"use client";
import { AlertTriangle, CheckCircle2 } from "lucide-react";

/**
 * Đ11 — trang quản trị. Trước đây "coop" chỉ là một dòng bình luận trong code,
 * chưa route/giao diện nào dùng tới, và health/quota/radar/funnel/backup-status/
 * drift mỗi thứ chỉ có API, không ai xem được ngoài gọi tay curl.
 *
 * Hai vai trò khác nhau thấy khác nhau:
 *   admin — mọi tab (sức khoẻ + phễu + sao lưu + trôi + hợp tác xã).
 *   coop  — chỉ tab "Hợp tác xã" (xem thửa thành viên đã đồng ý chia sẻ).
 * Vai trò 'user' thường: 403 rõ ràng, không phải màn trắng.
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  fetchMe, getHealth, getFunnel, getBackupStatus, getDrift, getCoopPlots, updateCoop,
  excludePilotFeedback, getPilotSummary, downloadPilotCsv, adminCohorts, adminCreateCohort, adminCohortPublic, type AdminCohort, adminLabelers, adminAddLabeler, adminRemoveLabeler, adminLabelSummary,
  adminLabelExport, adminUsers, adminUpdateUser, adminDeleteUser, adminUpgradeRequests, adminDecideUpgrade, adminPayments, type AdminPayment, adminWaterConfirms, adminSeasonCases, adminListingGold, adminListingGoldAdd, adminListingGoldDelete,
  type AdminUser, type UpgradeReq, type AdminWaterConfirms, type AdminSeasonCases, type ListingGoldView,
  type AuthUser, type HealthStatus, type CoopPlot, type PilotSummary, type LabelSummary,
  adminOpsMetrics, type OpsMetrics,
} from "@/lib/api";
import { useLang } from "@/lib/i18n";
import AppShell from "@/components/AppShell";
import { getToken } from "@/lib/api";

type Tab = "users" | "upgrades" | "health" | "ops" | "funnel" | "pilot" | "label" | "truth" | "gold" | "backup" | "drift" | "coop";

function when(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("vi-VN", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function HealthTab() {
  const [h, setH] = useState<HealthStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getHealth().then((r) => live && setH(r)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, []);

  if (err) return <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>;
  if (!h) return <p className="ws-hint">Đang tải…</p>;

  return (
    <div>
      <p>
        Trạng thái: <b style={{ color: h.status === "ok" ? "var(--ok, #3ecb83)" : h.status === "fallback" ? "#7fc0ea" : "var(--warn, #e0a44a)" }}>
          {h.status === "ok" ? "bình thường" : h.status === "fallback" ? "dùng nguồn dự phòng — số liệu vẫn thật" : "suy giảm"}
        </b>
        {" · "}{h.modules} mô-đun · {h.service}
      </p>

      <h4 style={{ marginTop: 18 }}>Hạn mức nguồn dữ liệu</h4>
      {h.quota.exhausted.length === 0 ? (
        <p className="ws-hint">Chưa nguồn nào hết hạn mức.</p>
      ) : (
        <ul>
          {h.quota.exhausted.map((src) => (
            <li key={src}>
              <b>{src}</b> — hết hạn mức {h.quota.minutes_since_detected[src] ?? "?"} phút trước
              ({h.quota.count_429_24h[src] ?? 0} lượt 429/24h)
            </li>
          ))}
        </ul>
      )}
      <p className="ws-hint">{h.quota.message}</p>

      <h4 style={{ marginTop: 18 }}>Radar (rà soát nền)</h4>
      <p>Lượt quét gần nhất: <b>{when(h.radar.last_sweep_at)}</b></p>

      <h4 style={{ marginTop: 18 }}>Email</h4>
      <p>
        Gửi email{h.email.transport ? ` (${h.email.transport})` : ""}:{" "}
        {!h.email.smtp_configured ? "CHƯA cấu hình"
          : h.email.email_verification_works ? "đã cấu hình" : "đã cấu hình nhưng gửi HỎNG"}
        {h.email.message && <span className="ws-hint"> — {h.email.message}</span>}
      </p>

      <h4 style={{ marginTop: 18 }}>Lượt gọi</h4>
      <p>{h.calls.total} lượt · {h.calls.cache_hits} từ cache
        {h.calls.hit_rate_pct != null && ` (${h.calls.hit_rate_pct}%)`}</p>
    </div>
  );
}

/** Biểu đồ cột/đường SVG tự vẽ — không thêm thư viện biểu đồ (bundle nhẹ, chạy được trên máy yếu). */
function Spark({ vals, color, kind, unit, label }: {
  vals: (number | null)[]; color: string; kind: "bar" | "line"; unit: string; label: string;
}) {
  const W = 840, H = 120, pad = 4;
  const nums = vals.filter((v): v is number => v != null);
  const peak = nums.length ? Math.max(...nums) : 0;
  const max = Math.max(1, peak);          // trục vẽ ≥ 1 (không chia 0); NHÃN ghi số thật — kiểm Chrome 1/12/2026: "cao nhất 1 lỗi" khi 0 lỗi
  const x = (i: number) => pad + (i * (W - 2 * pad)) / Math.max(1, vals.length - 1);
  const y = (v: number) => H - pad - (v / max) * (H - 2 * pad);
  const bw = Math.max(1, (W - 2 * pad) / Math.max(1, vals.length) - 1);
  let path = "";
  vals.forEach((v, i) => { if (v != null) path += `${path && vals[i - 1] != null ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; });
  return (
    <figure className="ops-fig">
      <figcaption>{label} <span className="ws-hint">· {peak > 0 ? `cao nhất ${Math.round(peak)} ${unit}` : "không có"}</span></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={label}>
        <line x1={0} x2={W} y1={H - pad} y2={H - pad} stroke="var(--line-2)" />
        {kind === "bar"
          ? vals.map((v, i) => (v ? <rect key={i} x={x(i) - bw / 2} y={y(v)} width={bw} height={H - pad - y(v)} fill={color} /> : null))
          : <path d={path} fill="none" stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" />}
      </svg>
    </figure>
  );
}

function OpsTab() {
  const [m, setM] = useState<OpsMetrics | null>(null);
  const [mins, setMins] = useState(180);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    const load = () => adminOpsMetrics(mins).then((r) => live && (setM(r), setErr(null))).catch((e) => live && setErr(e.message));
    load();
    const id = window.setInterval(load, 30_000);               // tự làm mới 30 giây
    return () => { live = false; window.clearInterval(id); };
  }, [mins]);
  if (err) return <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>;
  if (!m) return <p className="ws-hint">Đang tải…</p>;
  const up = m.uptime_s >= 3600 ? `${Math.floor(m.uptime_s / 3600)} giờ ${Math.floor((m.uptime_s % 3600) / 60)} phút`
    : `${Math.floor(m.uptime_s / 60)} phút`;
  const tt = m.totals;
  const first = m.series[0], last = m.series[m.series.length - 1];
  const hhmm = (t: number) => new Date(t * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
  return (
    <div>
      <div className="ws-row" style={{ gap: 8 }}>
        {[60, 180, 720, 1440].map((v) => (
          <button key={v} className={`ws-link${mins === v ? " on" : ""}`} onClick={() => setMins(v)}>{v < 60 * 2 ? `${v} phút` : `${v / 60} giờ`}</button>
        ))}
      </div>
      <p style={{ marginTop: 10 }}>
        Máy chủ chạy liên tục <b>{up}</b> · <b>{tt.requests}</b> lượt gọi · lỗi máy chủ (5xx) <b>{tt.errors_5xx}</b>
        {tt.error_rate_pct != null && ` (${tt.error_rate_pct}%)`}
        {tt.p95_ms_median_minute != null && <> · p95 điển hình <b>{tt.p95_ms_median_minute} ms</b></>}
      </p>
      {first && last && <p className="ws-hint">Từ {hhmm(first.t)} đến {hhmm(last.t)} · tự làm mới 30 giây</p>}
      <Spark vals={m.series.map((r) => r.n)} color="var(--terra, #5fcb8e)" kind="bar" unit="lượt/phút" label="Lượt gọi mỗi phút" />
      <Spark vals={m.series.map((r) => r.c5)} color="#e0605a" kind="bar" unit="lỗi/phút" label="Lỗi máy chủ (5xx) mỗi phút" />
      <Spark vals={m.series.map((r) => r.p95_ms)} color="#e0a44a" kind="line" unit="ms" label="Độ trễ p95 mỗi phút" />
      <h4 style={{ marginTop: 18 }}>Route nhiều lượt nhất (từ lần khởi động)</h4>
      <table className="ws-table">
        <thead><tr><th>Route</th><th>Lượt</th><th>5xx</th><th>TB</th><th>p95 ≤</th></tr></thead>
        <tbody>{m.top_routes.map((r) => (
          <tr key={r.route}><td>{r.route === "unmatched" ? <span title="unmatched">Không khớp đường dẫn nào (404, yêu cầu kiểm CORS)</span> : <code>{r.route}</code>}</td><td>{r.n}</td><td>{r.c5 || ""}</td>
            <td>{r.mean_ms != null ? `${r.mean_ms} ms` : "—"}</td>
            <td>{r.p95_over_max ? "> 60 s" : r.p95_le_s != null ? `${r.p95_le_s} s` : "—"}</td></tr>))}</tbody>
      </table>
      {m.slow_routes.length > 0 && (
        <>
          <h4 style={{ marginTop: 18 }}>Route chậm nhất (trung bình, ≥ 3 lượt)</h4>
          <ul>{m.slow_routes.map((r) => <li key={r.route}><code>{r.route}</code> — {r.mean_ms} ms ({r.n} lượt)</li>)}</ul>
        </>
      )}
      <p className="ws-hint">{m.note} Số dạng Prometheus cho Grafana: <code>/metrics</code> (khoá cron/quản trị).</p>
    </div>
  );
}

function FunnelTab() {
  const [data, setData] = useState<Awaited<ReturnType<typeof getFunnel>> | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getFunnel(30).then((r) => live && setData(r)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, []);

  if (err) return <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>;
  if (!data) return <p className="ws-hint">Đang tải…</p>;

  return (
    <div>
      <p className="ws-hint">{data.note}</p>
      {data.filter_note && <p className="ws-hint"><b>{data.filter_note}</b></p>}
      <table className="ws-table">
        <thead><tr><th>Bước</th><th>Số lượt</th><th>% so với "mở app"</th></tr></thead>
        <tbody>
          {data.steps.map((s) => (
            <tr key={s.step}>
              <td>{s.step}</td>
              <td>{s.count}</td>
              <td>{s.pct_of_open != null ? `${s.pct_of_open}%` : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {data.sales && (
        <>
          <h4 style={{ margin: "18px 0 6px" }}>Phễu bán hàng (kế hoạch tổng GĐ7)</h4>
          <table className="ws-table">
            <thead><tr><th>Bước</th><th>Số lượt</th><th>% so với "mở app"</th></tr></thead>
            <tbody>
              {data.sales.map((s) => (
                <tr key={s.step}>
                  <td>{{ open: "Mở app", pick_plot: "Chọn thửa", dossier: "Phát hành hồ sơ", pay: "Trả tiền (chưa mở)" }[s.step] ?? s.step}</td>
                  <td>{s.count}</td>
                  <td>{s.pct_of_open != null ? `${s.pct_of_open}%` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {data.return_7d && (
        <p className="ws-hint" style={{ marginTop: 12 }}>
          <b>Quay lại trong 7 ngày:</b> {data.return_7d.rate_pct != null ? `${data.return_7d.rate_pct}%` : "—"} ({data.return_7d.returned}/{data.return_7d.cohort} tài khoản) — {data.return_7d.note}
        </p>
      )}
      {data.return_from_alert != null && (
        <p className="ws-hint">
          <b>Quay lại nhờ cảnh báo:</b> {data.return_from_alert} lượt mở lại TerraTwin từ link trong email / Zalo / Telegram / thông báo đẩy
          — đo cảnh báo có kéo người dùng quay lại thật không.
        </p>
      )}
      {data.unique_visitors && (
        <p className="ws-hint">
          <b>Người khác nhau (HyperLogLog, không lưu IP):</b> 7 ngày ≈ {data.unique_visitors.unique_7d} · 30 ngày ≈ {String(data.unique_visitors["unique_30d"] ?? "—")}
          {" "}(sai số ±{data.unique_visitors.std_error_pct}%) · theo ngày: {data.unique_visitors.daily.map((d) => `${d.date.slice(8, 10)}/${d.date.slice(5, 7)}: ${d.unique}`).join(" · ") || "chưa có"}
        </p>
      )}
      {(data.top_places?.length ?? 0) > 0 && (
        <p className="ws-hint">
          <b>Nơi được tìm nhiều nhất tháng này (Count-Min Sketch):</b> {data.top_places!.map((x) => `${x.place} (${x.searches})`).join(" · ")}
        </p>
      )}
    </div>
  );
}

function PilotTab() {
  const [data, setData] = useState<PilotSummary | null>(null);
  const [err, setErr] = useState<string | null>(null);
  // LOẠI phiếu khỏi số liệu (phiếu thử / rác / lọt vào do lỗi) — xoá MỀM, bắt buộc lý do (kiểm A–Z lần 2). Bấm "Loại khỏi số
  // liệu" → ô lý do + xác nhận ngay trên dòng, không dùng hộp thoại trình duyệt.
  const [ask, setAsk] = useState<number | null>(null);
  const [why, setWhy] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const load = () => getPilotSummary().then(setData).catch((e) => setErr(e.message));

  useEffect(() => {
    let live = true;
    getPilotSummary().then((r) => live && setData(r)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, []);

  async function exclude(id: number) {
    try {
      await excludePilotFeedback(id, why.trim());
      setMsg(`Đã loại phiếu #${id} khỏi số liệu (lý do: ${why.trim()}).`); setAsk(null); setWhy(""); await load();
    } catch (e) { setErr((e as Error).message); }
  }

  if (err) return <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>;
  if (!data) return <p className="ws-hint">Đang tải…</p>;
  const ROLE: Record<string, string> = { farmer: "Nông hộ", coop: "Cán bộ HTX", exporter: "Xuất khẩu", buyer: "Người định mua đất",
    broker: "Môi giới", other: "Khác" };
  const rows = [["Tất cả", data.all] as const, ...Object.entries(data.by_role).map(([k, b]) => [ROLE[k] ?? k, b] as const)];

  return (
    <div>
      <CohortsSection />
      {data.note && <p className="ws-hint">{data.note}</p>}
      <table className="ws-table">
        <thead><tr><th>Nhóm</th><th>Số phiếu</th><th>Dễ dùng (1–5)</th><th>Tin kết quả (1–5)</th><th>Phút/hồ sơ (trung vị)</th><th>Dùng tiếp: có / có thể / không</th></tr></thead>
        <tbody>
          {rows.map(([name, b]) => (
            <tr key={name}>
              <td>{name}</td><td>{b.n}</td><td>{b.ease_mean ?? "—"}</td><td>{b.trust_mean ?? "—"}</td>
              <td>{b.minutes_median ?? "—"}</td><td>{b.would_use.yes} / {b.would_use.maybe} / {b.would_use.no}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="ws-hint">Bước khó nhất: {Object.entries(data.all.hardest).map(([k, n]) => `${k} ${n}`).join(" · ")}</p>
      {/* Kiểm toán được: phiếu đã loại không vào số đếm nhưng luôn được kể ra, kèm lý do. */}
      {data.excluded && data.excluded.n > 0 && <p className="ws-hint">{data.excluded.note}. Phiếu đã loại vẫn có trong CSV (cột excluded_at, exclude_reason).</p>}
      <p className="ws-hint">Ngày 22/11/2026 đã XOÁ CỨNG 1 phiếu thử (trước khi có chức năng loại) — xem docs/NHAT_KY_SO_LIEU_THI_DIEM.md.</p>
      <button className="doc-btn" onClick={() => downloadPilotCsv().catch((e) => setErr(e.message))}>Tải CSV</button>
      <h4 style={{ marginTop: 18 }}>Góp ý mới nhất</h4>
      {msg && <p className="ws-hint" role="status">{msg}</p>}
      {data.latest.length === 0 ? <p className="ws-hint">Chưa có phiếu nào. Gửi thử ở <Link href="/dung-thu">/dung-thu</Link> (người mua đất, môi giới) hoặc <Link href="/thi-diem">/thi-diem</Link> (HTX, EUDR).</p> : (
        <ul className="pilot-latest">
          {/* MỌI phiếu (trước chỉ hiện phiếu có lời góp ý — phiếu chỉ chấm điểm không thấy được, cũng không xoá được). */}
          {data.latest.slice(0, 50).map((r) => (
            <li key={r.id}>
              #{r.id} · {when(r.created_at)} · {ROLE[r.role] ?? r.role}{r.region ? ` · ${r.region}` : ""}{r.source === "paper" ? " · phiếu giấy" : ""}
              {` · dễ ${r.ease} · tin ${r.trust} · dùng tiếp: ${r.would_use} · khó nhất: ${r.hardest}`}
              {r.comment ? `: ${r.comment}` : " (không có lời góp ý)"}{r.contact ? ` (liên hệ: ${r.contact})` : ""}{" "}
              {ask === r.id ? (
                <>
                  <input type="text" maxLength={200} placeholder="Lý do (vd: phiếu thử nội bộ)" value={why}
                         onChange={(e) => setWhy(e.target.value)} aria-label={`Lý do loại phiếu #${r.id}`} />{" "}
                  <button className="doc-btn" disabled={why.trim().length < 3} onClick={() => exclude(r.id)}>Loại phiếu #{r.id}</button>{" "}
                  <button className="doc-btn ghost" onClick={() => { setAsk(null); setWhy(""); }}>Huỷ</button>
                </>
              ) : (
                <button className="doc-btn ghost" onClick={() => { setAsk(r.id); setMsg(null); setWhy(""); }}>Loại khỏi số liệu</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** ĐỢT THÍ ĐIỂM (7/12/2026): tạo đợt → link mời có mã → tài khoản + phiếu của đợt tự gắn → báo cáo số đếm thật. */
function CohortsSection() {
  const [list, setList] = useState<AdminCohort[] | null>(null);
  const [code, setCode] = useState(""); const [name, setName] = useState(""); const [region, setRegion] = useState("");
  const [msg, setMsg] = useState<string | null>(null); const [err, setErr] = useState<string | null>(null);
  const load = () => adminCohorts().then((r) => setList(r.cohorts)).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  const site = typeof window !== "undefined" ? window.location.origin : "";
  async function create() {
    setErr(null); setMsg(null);
    try { const r = await adminCreateCohort(code.trim(), name.trim(), region.trim()); setMsg(`Đã tạo đợt ${r.code}.`);
          setCode(""); setName(""); setRegion(""); load(); }
    catch (e) { setErr((e as Error).message); }
  }
  async function flip(c: AdminCohort) {
    setErr(null); setMsg(null);
    try { await adminCohortPublic(c.code, !c.public); load(); } catch (e) { setErr((e as Error).message); }
  }
  return (
    <section style={{ marginBottom: 24 }}>
      <h4>Đợt thí điểm</h4>
      <p className="ws-hint">Mỗi hợp tác xã, xã hay doanh nghiệp một đợt. Gửi link mời có mã đợt: tài khoản tạo từ link và phiếu góp ý gửi
        từ máy đó tự tính vào đợt. Báo cáo chỉ có số tổng; bật "công khai" thì ai có link báo cáo cũng xem được (vd. ban giám khảo).</p>
      <div className="bat-row">
        <input className="bat-input" aria-label="Mã đợt" placeholder="Mã đợt, vd HTX-EA-TIEU" value={code} maxLength={40}
               onChange={(e) => setCode(e.target.value.toUpperCase())} />
        <input className="bat-input" aria-label="Tên đợt" placeholder="Tên, vd HTX cà phê Ea Tiêu" value={name} maxLength={120}
               onChange={(e) => setName(e.target.value)} />
        <input className="bat-input" aria-label="Địa bàn" placeholder="Địa bàn (không bắt buộc)" value={region} maxLength={80}
               onChange={(e) => setRegion(e.target.value)} />
        <button className="doc-btn" disabled={!/^[A-Z0-9-]{3,40}$/.test(code.trim()) || name.trim().length < 3} onClick={create}>Tạo đợt</button>
      </div>
      {msg && <p className="ws-hint" role="status">{msg}</p>}
      {err && <p className="ws-err">{err}</p>}
      {list && list.length > 0 && (
        <table className="ws-table">
          <thead><tr><th>Mã</th><th>Tên</th><th>Tài khoản</th><th>Phiếu</th><th>Link mời</th><th>Báo cáo</th><th>Công khai</th></tr></thead>
          <tbody>
            {list.map((c) => (
              <tr key={c.code}>
                <td><code>{c.code}</code></td><td>{c.name}{c.region ? ` · ${c.region}` : ""}</td><td>{c.accounts}</td><td>{c.feedback}</td>
                <td><code>{site}/thi-diem?dot={c.code}</code><br /><code>{site}/dung-thu?dot={c.code}</code></td>
                <td><Link href={`/thi-diem/ket-qua?dot=${c.code}`}>Xem báo cáo</Link></td>
                <td><button className="doc-btn ghost" onClick={() => flip(c)}>{c.public ? "Đang công khai — tắt" : "Riêng tư — bật công khai"}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {list && list.length === 0 && <p className="ws-hint">Chưa có đợt nào.</p>}
    </section>
  );
}

function UsersTab({ meId }: { meId?: number }) {
  const [q, setQ] = useState("");
  const [d, setD] = useState<Awaited<ReturnType<typeof adminUsers>> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [months, setMonths] = useState(3);
  const load = (qq = q) => adminUsers(qq).then(setD).catch((e) => setErr(e.message));
  useEffect(() => { load(""); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  async function act(u: AdminUser, body: Parameters<typeof adminUpdateUser>[1]) {
    setErr(null); setMsg(null);
    try { const r = await adminUpdateUser(u.id, body); setMsg(`${u.email}: ${r.changed.join("; ") || "không đổi"}`); load(); }
    catch (e) { setErr((e as Error).message); }
  }
  async function remove(u: AdminUser) {
    setErr(null); setMsg(null);
    const typed = window.prompt(`XOÁ VĨNH VIỄN ${u.email}: mọi thửa, quan sát, nhật ký… của tài khoản này mất hẳn, không khôi phục được `
      + `(hồ sơ đã phát hành vẫn ở sổ công khai, chỉ gỡ người phát hành).\n\nGõ lại đúng email để xác nhận:`);
    if (typed == null) return;
    try { const r = await adminDeleteUser(u.id, typed); setMsg(`Đã xoá ${r.deleted}`); load(); }
    catch (e) { setErr((e as Error).message); }
  }
  return (
    <div>
      <p className="ws-hint">Mọi tài khoản có <b>đủ mọi tính năng</b>. Ở đây quản trị <b>cấp hạn mức</b> (gói) có thời hạn, vai trò hợp tác xã và cả
        <b> quyền quản trị</b>. Không tự bỏ quyền của chính mình được; email quản trị gốc (biến TERRATWIN_ADMIN_EMAILS) chỉ bỏ được trên máy chủ.</p>
      <div className="ws-row">
        <input placeholder="Tìm theo email hoặc tên" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load()} />
        <button className="doc-btn" onClick={() => load()}>Tìm</button>
        <label className="ws-hint">Thời hạn gói cấp: <select value={months} onChange={(e) => setMonths(Number(e.target.value))}>
          {[1, 3, 6, 12, 0].map((m) => <option key={m} value={m}>{m ? `${m} tháng` : "không hạn"}</option>)}</select></label>
      </div>
      {err && <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>}
      {msg && <p className="ws-hint">✓ {msg}</p>}
      {d && <p className="ws-hint">{d.total} tài khoản · {d.pending_requests} yêu cầu nâng cấp đang chờ</p>}
      {d && (
        <div style={{ overflowX: "auto" }}>
          <table className="ws-table">
            <thead><tr><th>Tài khoản</th><th>Vai trò</th><th>Gói (hạn mức)</th><th>Thửa / hồ sơ</th><th>Hoạt động gần nhất</th><th>Cấp</th></tr></thead>
            <tbody>
              {d.users.map((u) => (
                <tr key={u.id}>
                  <td><b>{u.email}</b><br /><small>{u.name || "—"} · {u.email_verified ? "email ✓" : "email chưa xác thực"} · {u.totp_enabled ? "2FA ✓" : "2FA —"}</small></td>
                  <td>{u.role}</td>
                  <td>{u.plan_name}{u.plan_until ? <><br /><small>đến {when(u.plan_until)}</small></> : null}</td>
                  <td>{u.plots} / {u.dossiers}</td>
                  <td>{when(u.last_active)}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    <button className="ws-link" onClick={() => act(u, { plan: "pro", months })}>Mở rộng ×3</button>{" · "}
                    <button className="ws-link" onClick={() => act(u, { plan: "enterprise", months })}>Doanh nghiệp ×10</button>{" · "}
                    <button className="ws-link" onClick={() => act(u, { plan: "free" })}>Về miễn phí</button><br />
                    {u.role !== "admin" && <>
                      <button className="ws-link" onClick={() => act(u, { role: u.role === "coop" ? "user" : "coop" })}>
                        {u.role === "coop" ? "Bỏ vai trò HTX" : "Cấp vai trò HTX"}</button>{" · "}
                      <button className="ws-link" onClick={() => { if (window.confirm(`Cấp QUYỀN QUẢN TRỊ cho ${u.email}? Người này sẽ thấy và làm được mọi thứ trong trang Quản trị.`)) act(u, { role: "admin" }); }}>
                        Cấp quyền quản trị</button><br />
                      <button className="ws-link" style={{ color: "var(--warn, #e0a44a)" }} onClick={() => remove(u)}>Xoá tài khoản…</button>
                    </>}
                    {u.role === "admin" && u.id !== meId && (
                      <button className="ws-link" onClick={() => { if (window.confirm(`Bỏ quyền quản trị của ${u.email}?`)) act(u, { role: "user" }); }}>Bỏ quyền quản trị</button>
                    )}
                    {u.role === "admin" && u.id === meId && <span className="ws-hint">(tài khoản của bạn)</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function UpgradesTab() {
  const [status, setStatus] = useState("pending");
  const [list, setList] = useState<UpgradeReq[] | null>(null);
  const [note, setNote] = useState<Record<number, string>>({});
  const [months, setMonths] = useState(3);
  const [err, setErr] = useState<string | null>(null);
  const load = (st = status) => adminUpgradeRequests(st).then((r) => setList(r.requests)).catch((e) => setErr(e.message));
  useEffect(() => { load(status); }, [status]);  // eslint-disable-line react-hooks/exhaustive-deps
  async function decide(r: UpgradeReq, approve: boolean) {
    try { await adminDecideUpgrade(r.id, { approve, months, note: note[r.id] ?? "" }); load(); } catch (e) { setErr((e as Error).message); }
  }
  const ST: Record<string, string> = { pending: "Đang chờ", approved: "Đã duyệt", rejected: "Đã từ chối" };
  const [pay, setPay] = useState<{ sepay_configured: boolean; payments: AdminPayment[] } | null>(null);
  useEffect(() => { adminPayments().then(setPay).catch(() => setPay(null)); }, [list]);
  const PS: Record<string, string> = { matched: "đã cấp gói", underpaid: "thiếu tiền", unmatched: "chưa khớp", ignored: "bỏ qua" };
  return (
    <div>
      {pay && (
        <div className="adm-note">
          <b>Chuyển khoản SePay</b> · {pay.sepay_configured ? "đang bật — tiền vào đúng mã + đủ giá thì gói tự kích hoạt"
            : "chưa bật (máy chủ chưa đặt TERRATWIN_SEPAY_API_KEY) — đối chiếu sao kê tay"}
          {pay.payments.length > 0 && (
            <table className="ws-table" style={{ marginTop: 8 }}>
              <thead><tr><th>Lúc</th><th>Số tiền</th><th>Nội dung</th><th>Yêu cầu</th><th>Kết quả</th></tr></thead>
              <tbody>{pay.payments.map((p) => (
                <tr key={p.id}><td>{when(p.created_at)}</td><td>{p.amount_vnd.toLocaleString("vi-VN")} đ</td><td><small>{p.content}</small></td>
                  <td>{p.request_id ? `#${p.request_id}` : "—"}</td><td>{PS[p.status] ?? p.status}{p.note ? ` · ${p.note}` : ""}</td></tr>))}</tbody>
            </table>
          )}
        </div>
      )}
      <p className="ws-hint">Người dùng xin <b>nâng hạn mức</b> (không phải tính năng — tính năng đã mở hết). Duyệt là cấp gói ngay, có thời hạn; ghi chú hiện cho người dùng ở Tài khoản của tôi.</p>
      <div className="ws-row">
        {["pending", "approved", "rejected", "all"].map((s) => (
          <button key={s} className={status === s ? "doc-btn" : "ws-link"} onClick={() => setStatus(s)}>{ST[s] ?? "Tất cả"}</button>
        ))}
        <label className="ws-hint">Thời hạn khi duyệt: <select value={months} onChange={(e) => setMonths(Number(e.target.value))}>
          {[1, 3, 6, 12, 0].map((m) => <option key={m} value={m}>{m ? `${m} tháng` : "không hạn"}</option>)}</select></label>
      </div>
      {err && <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>}
      {list && list.length === 0 && <p className="ws-hint">Không có yêu cầu nào.</p>}
      {list?.map((r) => (
        <div key={r.id} className="adm-note">
          <b>{r.email}</b> xin <b>{r.plan_wanted_name}</b> · {when(r.created_at)} · {ST[r.status]}
          {r.reason && <p style={{ margin: "6px 0" }}>“{r.reason}”</p>}
          {r.status === "pending" ? (
            <div className="ws-row">
              <input placeholder="Ghi chú cho người dùng (tuỳ chọn)" value={note[r.id] ?? ""} onChange={(e) => setNote({ ...note, [r.id]: e.target.value })} />
              <button className="doc-btn" onClick={() => decide(r, true)}>Duyệt & cấp</button>
              <button className="ws-link" onClick={() => decide(r, false)}>Từ chối</button>
            </div>
          ) : r.admin_note ? <p className="ws-hint">Ghi chú: {r.admin_note}</p> : null}
        </div>
      ))}
    </div>
  );
}

function LabelTab() {
  const [sum, setSum] = useState<LabelSummary | null>(null);
  const [list, setList] = useState<{ email: string }[]>([]);
  const [email, setEmail] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const load = () => {
    adminLabelSummary().then(setSum).catch((e) => setErr(e.message));
    adminLabelers().then((r) => setList(r.labelers)).catch((e) => setErr(e.message));
  };
  useEffect(load, []);
  const add = async () => {
    if (!email.trim()) return;
    try { await adminAddLabeler(email.trim()); setEmail(""); load(); } catch (e) { setErr((e as Error).message); }
  };
  const T = { T_lost: "Rừng 2020 + mất", T_forest: "Rừng 2020, không mất", T_clean: "Không phải rừng 2020" } as const;
  return (
    <div>
      <p className="ws-hint">Kiểm định EUDR v3: hai người ĐỘC LẬP gán nhãn ảnh 2020 ở <Link href="/gan-nhan">/gan-nhan</Link>. Trang này
        chỉ hiện tiến độ và độ đồng thuận — KHÔNG có kết quả máy; chỉ chấm một lần sau khi khoá nhãn.</p>
      {err && <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>}
      <h4>Người được gán nhãn (ngoài quản trị viên)</h4>
      <ul>{list.map((l) => <li key={l.email}>{l.email}{" "}
        <button className="ws-link" onClick={() => adminRemoveLabeler(l.email).then(load).catch((e) => setErr(e.message))}>gỡ</button></li>)}
        {list.length === 0 && <li className="ws-hint">Chưa có ai — thêm email người gán thứ hai.</li>}</ul>
      <div className="ws-row">
        <input type="email" placeholder="email@vd.vn" value={email} onChange={(e) => setEmail(e.target.value)} />
        <button className="doc-btn" onClick={add}>Cấp quyền gán nhãn</button>
      </div>
      {sum && (
        <>
          <h4 style={{ marginTop: 18 }}>Tiến độ ({sum.n_cells} ô)</h4>
          <ul>{sum.per_labeler.map((p) => <li key={p.email}>{p.email}: {p.labeled} ô</li>)}</ul>
          <p>Ô có ≥2 nhãn: <b>{sum.cells_2plus}</b> · đồng thuận rừng/không rừng: <b>{sum.agree_forest ?? "—"}</b> ·
            Cohen&apos;s kappa: <b>{sum.kappa_forest ?? "—"}</b></p>
          <table className="ws-table">
            <thead><tr><th>Nhóm sự thật</th><th>Số ô</th><th>Cần tối thiểu</th></tr></thead>
            <tbody>{(Object.keys(T) as (keyof typeof T)[]).map((k) => (
              <tr key={k}><td>{T[k]}</td><td>{sum.truth_counts[k]}</td><td>{sum.min_n_per_set}</td></tr>))}</tbody>
          </table>
          <p className="ws-hint">Bị loại: {Object.entries(sum.excluded).map(([k, n]) => `${k} ${n}`).join(" · ")}</p>
          <button className="doc-btn" onClick={() => adminLabelExport().catch((e) => setErr(e.message))}>Xuất nhãn (JSON) để chấm</button>
        </>
      )}
    </div>
  );
}

/** Tập vàng cổng GĐ3: dán tin đăng THẬT bạn tự thu thập + tích loại câu khẳng định CÓ trong tin. Không có ô nào
 *  được tích sẵn — gợi ý của máy sẽ làm lệch nhãn (bộ tách câu là thứ đang được chấm). */
function GoldTab() {
  const [v, setV] = useState<ListingGoldView | null>(null);
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  const [claims, setClaims] = useState<string[]>([]);
  // "Không khẳng định loại nào" phải tích TƯỜNG MINH: quên tích nhãn và tin thật sự không có câu nào là hai thứ khác nhau,
  // mà lưu ra giống hệt nhau — một tin quên nhãn sẽ thành "thừa" oan cho bộ tách câu.
  const [none, setNone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const load = () => { adminListingGold().then(setV).catch((e) => setErr(e.message)); };
  useEffect(load, []);
  const add = async () => {
    setErr(null); setSaved(null);
    try {
      await adminListingGoldAdd(text, claims, note);
      setSaved(claims.length ? claims.map(name).join(", ") : "không câu khẳng định nào");
      setText(""); setNote(""); setClaims([]); setNone(false); load();
    }
    catch (e) { setErr((e as Error).message); }
  };
  const labelled = claims.length > 0 || none;
  const name = (id: string) => v?.claim_types.find((c) => c.id === id)?.vi ?? id;
  return (
    <div>
      <p className="ws-hint">Cổng GĐ3 đo bộ tách câu khẳng định trên ≥ 20 tin đăng THẬT do bạn tự thu thập (tin bạn bè gửi, nhóm Zalo, tờ rơi —
        KHÔNG cào trang bất động sản). Dán nguyên văn, rồi tích những loại câu tin đó KHẲNG ĐỊNH. Số điện thoại, email, đường dẫn tự bị xoá trước khi lưu.
        Không ô nào tích sẵn: máy gợi ý sẽ làm lệch nhãn, vì bộ tách câu chính là thứ đang được chấm.</p>
      <p className="ws-hint">Làm thẳng trên điện thoại được: đăng nhập trang này trên điện thoại → mở tin trong Zalo/Facebook → giữ ngón tay để chép
        chữ → dán vào ô dưới → tích loại câu → Thêm tin. Tin chỉ có ảnh thì gõ lại phần chữ trong ảnh.</p>
      {err && <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>}
      {saved && <p className="ws-hint" role="status">✓ Đã lưu tin với nhãn: <b>{saved}</b></p>}
      <textarea rows={4} style={{ width: "100%" }} placeholder="Dán nội dung tin đăng…" value={text} onChange={(e) => setText(e.target.value)} />
      <div className="ws-row" style={{ flexWrap: "wrap", gap: 10 }}>
        {v?.claim_types.map((c) => (
          <label key={c.id} style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
            <input type="checkbox" checked={claims.includes(c.id)}
                   onChange={(e) => { setNone(false); setClaims((cur) => e.target.checked ? [...cur, c.id] : cur.filter((x) => x !== c.id)); }} /> {c.vi}
          </label>
        ))}
        <label style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
          <input type="checkbox" checked={none} onChange={(e) => { setNone(e.target.checked); if (e.target.checked) setClaims([]); }} />
          <i>Tin này không khẳng định loại nào</i>
        </label>
      </div>
      <div className="ws-row">
        <input placeholder="Nguồn (vd: tin bạn gửi, nhóm Zalo xã) — không dán đường dẫn" value={note} onChange={(e) => setNote(e.target.value)} />
        <button className="doc-btn" disabled={text.trim().length < 10 || !labelled} onClick={add}
                title={labelled ? undefined : "Tích ít nhất một loại câu, hoặc tích \"không khẳng định loại nào\""}>Thêm tin</button>
      </div>
      {text.trim().length >= 10 && !labelled && <p className="ws-hint">Tích các loại câu tin này khẳng định — hoặc tích “Tin này không khẳng định loại nào”.</p>}
      {v && (
        <>
          <h4 style={{ marginTop: 16 }}>Đã có {v.score.n}/20 tin {v.score.enough ? "— đủ số lượng tối thiểu" : ""}</h4>
          {v.score.per_type.length > 0 && (
            <table className="ws-table">
              <thead><tr><th>Loại câu</th><th>Chính xác</th><th>Độ phủ</th><th>F1</th><th>Đúng / thừa / sót</th></tr></thead>
              <tbody>{v.score.per_type.map((r) => (
                <tr key={r.type}><td>{name(r.type)}</td><td>{r.precision}</td><td>{r.recall}</td><td>{r.f1}</td><td>{r.tp} / {r.fp} / {r.fn}</td></tr>))}</tbody>
            </table>
          )}
          {v.score.macro_f1 != null && <p>F1 trung bình: <b>{v.score.macro_f1}</b>{v.score.enough ? "" : " (chưa đủ 20 tin — chỉ để xem)"}</p>}
          {/* Kiểm 18/11/2026: bảng này từng đọc như "F1 1, đủ để chấm cổng" mà không nói ai gán nhãn. */}
          <p className="adm-note adm-warn" role="note">Tin lần 6–9 trong tập này là tập phát triển luật, không tính kết quả.
            F1 ở đây đo trên chính tập đã dùng để chỉnh bộ tách câu nên luôn cao — chỉ để xem, không dùng để chấm cổng.
            Số chính thức của cổng GĐ3: <b>F1 0,88 trên 42 tin mới, nhãn người độc lập</b> (lần 12, PR #10, chấm trên tập khoá trong <code>backend/data/eval</code>).</p>
          <ul>{v.items.slice().reverse().map((g) => (
            <li key={g.id} style={{ marginBottom: 6 }}><small>{g.text.slice(0, 160)}{g.text.length > 160 ? "…" : ""}</small><br />
              <b>{g.claims.length ? g.claims.map(name).join(", ") : "không câu khẳng định nào"}</b>{g.source_note ? ` · ${g.source_note}` : ""}{" "}
              <button className="ws-link" onClick={() => adminListingGoldDelete(g.id).then(load).catch((e) => setErr(e.message))}>xoá</button></li>))}</ul>
        </>
      )}
    </div>
  );
}

/** Sự thật mặt đất người dùng gửi: xác nhận từng đợt nước + ca mùa lũ v4. Chỉ đọc — đưa vào cổng nào cũng phải đăng ký trước. */
function TruthTab() {
  const [w, setW] = useState<AdminWaterConfirms | null>(null);
  const [s, setS] = useState<AdminSeasonCases | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    adminWaterConfirms().then(setW).catch((e) => setErr(e.message));
    adminSeasonCases().then(setS).catch((e) => setErr(e.message));
  }, []);
  return (
    <div>
      <p className="ws-hint">Người dùng trả lời &quot;ruộng có ngập đợt này không&quot; ngay trên lịch sử nước của thửa. Toạ độ làm tròn 0,01°;
        không hiện ai trả lời gì. Dùng làm ca kiểm cho bộ phát hiện đợt nước và lớp mùa lũ v4 — chỉ sau khi đăng ký trước.</p>
      {err && <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>}
      {w && (
        <>
          <h4>Xác nhận từng đợt nước</h4>
          <p><b>{w.n_answers}</b> câu trả lời · <b>{w.n_events}</b> đợt · có ngập <b>{w.totals.yes}</b> · không <b>{w.totals.no}</b> · không rõ <b>{w.totals.unsure}</b></p>
          <p>Kiểm thực địa (giao thức đăng ký trước):{" "}
            {w.field_check.result
              ? <b>đã chấm {w.field_check.result.scored_at} — P = {w.field_check.result.precision} (95%: {w.field_check.result.wilson95.join("–")}) → {w.field_check.result.outcome}</b>
              : <>đợt có nhãn <b>{w.field_check.have.labelled_events}/{w.field_check.need.labelled_events}</b> · người <b>{w.field_check.have.distinct_users}/{w.field_check.need.distinct_users}</b> · ô 1° <b>{w.field_check.have.distinct_1deg_cells}/{w.field_check.need.distinct_1deg_cells}</b>
                  {w.field_check.ready ? " — ĐỦ cỡ mẫu: chạy ops/water_field_gate.py (một lần) rồi commit kết quả." : " — chưa đủ cỡ mẫu."}</>}</p>
          {w.events.length > 0 && (
            <table className="ws-table">
              <thead><tr><th>Đợt</th><th>Toạ độ ~1 km</th><th>Mùa lũ v1</th><th>Có</th><th>Không</th><th>Không rõ</th></tr></thead>
              <tbody>{w.events.slice(0, 200).map((e) => (
                <tr key={`${e.lat},${e.lon},${e.event_start}`}><td>{e.event_start}</td><td>{e.lat}, {e.lon}</td>
                  <td>{e.v1_label === "in" ? "trong mùa" : e.v1_label === "out" ? "ngoài mùa" : "—"}</td>
                  <td>{e.yes}</td><td>{e.no}</td><td>{e.unsure}</td></tr>))}</tbody>
            </table>
          )}
          <p className="ws-hint">{w.note}</p>
        </>
      )}
      {s && (
        <>
          <h4 style={{ marginTop: 18 }}>Ca mùa lũ v4 (lũ ngoài mùa có người xác nhận): {s.n}</h4>
          {s.cases.length > 0 && (
            <table className="ws-table">
              <thead><tr><th>Đợt radar</th><th>Ngày báo</th><th>Toạ độ ~1 km</th><th>Mùa lũ v1</th><th>Nguồn</th><th>Trạng thái</th></tr></thead>
              <tbody>{s.cases.slice(0, 200).map((c) => (
                <tr key={c.id}><td>{c.event[0]}{c.event[1] !== c.event[0] ? ` → ${c.event[1]}` : ""}</td><td>{c.observed_on}</td>
                  <td>{c.lat}, {c.lon}</td><td>tháng {c.season_months}</td><td>{c.source}</td><td>{c.status}</td></tr>))}</tbody>
            </table>
          )}
          <p className="ws-hint">{s.note}</p>
        </>
      )}
    </div>
  );
}

function BackupTab() {
  const [data, setData] = useState<Awaited<ReturnType<typeof getBackupStatus>> | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getBackupStatus().then((r) => live && setData(r)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, []);

  if (err) return <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>;
  if (!data) return <p className="ws-hint">Đang tải…</p>;

  const num = (v?: number | null) => (v == null ? "—" : v.toLocaleString("vi-VN"));
  return (
    <div>
      <p style={{ color: data.stale ? "var(--warn, #e0a44a)" : "var(--ok, #3ecb83)" }}>
        {data.stale ? <AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> : <CheckCircle2 size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" />} {data.message}
      </p>
      {data.via === "github-actions" && (
        <>
          <ul>
            <li>Lượt gần nhất: <b>{data.last_at ? when(data.last_at) : "—"}</b> (cách đây {data.age_hours} giờ) —{" "}
              {data.ok ? "sao lưu + diễn tập khôi phục ĐẠT" : "THẤT BẠI"}</li>
            {data.ok && <li>Khôi phục thử vào CSDL tạm: <b>{num(data.tables)}</b> bảng, <b>{num(data.rows)}</b> hàng khớp với bản gốc</li>}
            {data.latest && <li>Bản sao lưu: <code>{data.latest}</code> (mã hoá GPG, lưu ở repo riêng tư){data.source ? ` · nguồn: ${data.source}` : ""}</li>}
            {data.run_url && <li><a href={data.run_url} target="_blank" rel="noreferrer">Xem lượt chạy trên GitHub Actions</a></li>}
          </ul>
          {!!data.history?.length && (
            <table className="ws-table">
              <thead><tr><th>Lượt (mới nhất trước)</th><th>Kết quả</th><th>Bảng</th><th>Hàng</th></tr></thead>
              <tbody>
                {data.history.map((h) => (
                  <tr key={h.at}><td>{when(h.at)}</td><td>{h.ok ? "Đạt" : "Thất bại"}</td><td>{num(h.tables)}</td><td>{num(h.rows)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
      {data.via === "local-dir" && (
        <ul>
          <li>Bản mới nhất: <b>{data.latest}</b></li>
          <li>Cách đây: {data.age_hours} giờ</li>
          <li>Tổng số bản: {data.count}</li>
        </ul>
      )}
    </div>
  );
}

// Kiểm 7/11/2026 mục 3: bảng thay cho JSON thô. Số khớp đúng services/drift.py (CSI 30 ngày gần so với 90 ngày trước,
// đếm theo đợt từ sổ điểm, chỉ prod).
const DRIFT_NAME: Record<string, string> = { all: "Tất cả mô-đun", drought: "Hạn & thiếu nước", flood: "Lũ / ngập sớm",
  wildfire: "Cháy rừng", landslide: "Sạt lở" };

function DriftTab() {
  const [data, setData] = useState<Awaited<ReturnType<typeof getDrift>> | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getDrift().then((r) => live && setData(r)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, []);

  if (err) return <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>;
  if (!data) return <p className="ws-hint">Đang tải…</p>;

  const o = data.overall;
  const scored = o.recent_scored + o.prior_scored;
  const pct = (v: number | null) => (v == null ? "—" : `${v.toLocaleString("vi-VN")}%`);
  const rows = [o, ...data.by_module];
  return (
    <div>
      {!o.enough
        ? <p className="ws-hint"><b>Chưa đủ dữ liệu ({scored.toLocaleString("vi-VN")} kết quả chấm).</b> Trôi hiệu năng chỉ đo được khi
            sổ điểm có cảnh báo đã chấm đúng/sai ở CẢ 30 ngày gần đây lẫn 90 ngày trước đó.</p>
        : data.degraded_modules.length
          ? <p style={{ color: "var(--warn, #e0a44a)" }}><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> Kém đi rõ (CSI tụt quá 10 điểm %): {data.degraded_modules.map((m) => DRIFT_NAME[m] ?? m).join(", ")}</p>
          : <p style={{ color: "var(--ok, #3ecb83)" }}><CheckCircle2 size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> Không mô-đun nào kém đi rõ so với 90 ngày trước.</p>}
      <table className="ws-table">
        <thead><tr><th>Mô-đun</th><th>CSI 30 ngày gần</th><th>CSI 90 ngày trước</th><th>Tụt</th><th>Kết quả chấm (gần / trước)</th><th>Trạng thái</th></tr></thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.module_id}>
              <td>{DRIFT_NAME[d.module_id] ?? d.module_id}</td>
              <td>{pct(d.csi_recent_pct)}</td><td>{pct(d.csi_prior_pct)}</td>
              <td>{d.csi_drop_pct == null ? "—" : `${d.csi_drop_pct.toLocaleString("vi-VN")} điểm %`}</td>
              <td>{d.recent_scored} / {d.prior_scored}</td>
              <td>{!d.enough ? `Chưa đủ dữ liệu (${d.recent_scored + d.prior_scored} kết quả chấm)` : d.degraded ? "Kém đi" : "Ổn"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="ws-hint">{data.note}</p>
    </div>
  );
}

function CoopTab({ user }: { user: AuthUser }) {
  const [code, setCode] = useState(user.coop_code || "");
  const [share, setShare] = useState(user.share_with_coop);
  const [data, setData] = useState<{ coop_code: string; members: number; plots: CoopPlot[]; message?: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () => {
    getCoopPlots().then(setData).catch((e) => setErr(e.message));
  };
  useEffect(load, []);

  async function save() {
    setBusy(true); setErr(null);
    try {
      await updateCoop({ coop_code: code.trim(), share_with_coop: share });
      load();
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }

  return (
    <div>
      <p className="ws-hint">
        Đặt cùng một mã với các thành viên khác để "vào cùng nhóm". Đặt mã KHÔNG
        tự động cho ai xem thửa của bạn — phải bật riêng "chia sẻ với nhóm".
      </p>
      <div className="ws-row">
        <input placeholder="Mã hợp tác xã, vd HTX-BEN-TRE-01" value={code}
               onChange={(e) => setCode(e.target.value)} />
        <label className="ws-check" style={{ margin: 0 }}>
          <input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} />
          <span>Chia sẻ thửa của tôi với nhóm</span>
        </label>
        <button onClick={save} disabled={busy}>Lưu</button>
      </div>
      {err && <p className="ws-err"><AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {err}</p>}

      {data && (
        <>
          <h4 style={{ marginTop: 18 }}>
            Nhóm "{data.coop_code || "—"}" — {data.members} thành viên đã chia sẻ
          </h4>
          {data.message && <p className="ws-hint">{data.message}</p>}
          {data.plots.length > 0 && (
            <table className="ws-table">
              <thead><tr><th>Thửa</th><th>Chủ</th><th>Toạ độ</th><th>Diện tích</th><th>Điểm</th></tr></thead>
              <tbody>
                {data.plots.map((p) => (
                  <tr key={p.id}>
                    <td>{p.name}</td>
                    <td>{p.owner_name}</td>
                    <td>{p.lat.toFixed(4)}, {p.lon.toFixed(4)}</td>
                    <td>{p.area_ha != null ? `${p.area_ha} ha` : "—"}</td>
                    <td>{p.score != null ? `${p.score} (${p.grade})` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </div>
  );
}

export default function AdminPage() {
  const { t } = useLang();
  const [user, setUser] = useState<AuthUser | null | undefined>(undefined);
  const [tab, setTab] = useState<Tab>("users");
  // Kiểm 18/11/2026: /api/auth/me chậm lúc máy chủ thức dậy thì trang coi như ĐĂNG XUẤT và hiện hộp đăng nhập dù vẫn đang
  // đăng nhập. Chỉ 401 mới là hết phiên (authed() đã xoá token) — còn token thì là máy chủ chưa sẵn sàng: thử lại.
  const [meTry, setMeTry] = useState(0);          // lần thử đang chạy (>0 = máy chủ chưa trả lời, đang thử lại)
  const [meFail, setMeFail] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let live = true;
    setMeFail(false); setMeTry(0);
    (async () => {
      const WAIT = [3000, 6000, 10000];
      for (let i = 0; i <= WAIT.length; i++) {
        if (!getToken()) { if (live) setUser(null); return; }
        try { const u = await fetchMe(25_000); if (live) { setUser(u); setMeTry(0); } return; }
        catch {
          if (!getToken()) { if (live) setUser(null); return; }           // 401: phiên hết thật
          if (i === WAIT.length) break;
          if (live) setMeTry(i + 1);
          await new Promise((r) => setTimeout(r, WAIT[i]));
          if (!live) return;
        }
      }
      if (live) { setMeTry(0); setMeFail(true); }
    })();
    return () => { live = false; };
  }, [reload]);

  const isAdmin = user?.role === "admin";
  const isCoop = user?.role === "coop" || isAdmin;
  useEffect(() => { if (user && !isAdmin && tab === "users") setTab(isCoop ? "coop" : "health"); }, [user, isAdmin, isCoop, tab]);

  const TABS: { id: Tab; label: string; show: boolean }[] = [
    { id: "users", label: "Người dùng", show: isAdmin },
    { id: "upgrades", label: "Yêu cầu nâng cấp", show: isAdmin },
    { id: "health", label: "Sức khoẻ", show: true },
    { id: "ops", label: "Vận hành", show: isAdmin },
    { id: "funnel", label: "Phễu người dùng", show: isAdmin },
    { id: "pilot", label: "Góp ý thí điểm", show: isAdmin },
    { id: "label", label: "Gán nhãn v3", show: isAdmin },
    { id: "truth", label: "Xác nhận thực địa", show: isAdmin },
    { id: "gold", label: "Tin đăng GĐ3", show: isAdmin },
    { id: "backup", label: "Sao lưu", show: isAdmin },
    { id: "drift", label: "Trôi mô hình", show: isAdmin },
    { id: "coop", label: "Hợp tác xã", show: isCoop },
  ];

  return (
    <AppShell user={user ?? null} onAuth={(u) => setUser(u)}>
      <main className="doc-body" style={{ maxWidth: 900 }}>
        <h1>{t("Quản trị", "Admin")}</h1>

        {user === undefined && !meFail && (
          <p className="ws-hint">{meTry > 0
            ? t(`Máy chủ đang thức dậy — đang thử lại (lần ${meTry + 1}/4). Bạn vẫn đang đăng nhập.`,
                `The server is waking up — retrying (attempt ${meTry + 1}/4). You are still signed in.`)
            : t("Đang tải…", "Loading…")}</p>
        )}
        {user === undefined && meFail && (
          <p className="bat-err" role="status">
            {t("Chưa đọc được tài khoản — máy chủ chưa trả lời. Bạn vẫn đang đăng nhập; thử lại sau ít giây. ",
               "Couldn't read your account — the server hasn't answered. You are still signed in; try again in a few seconds. ")}
            <button type="button" className="bat-btn ghost" onClick={() => setReload((x) => x + 1)}>{t("Thử lại", "Retry")}</button>
          </p>
        )}
        {user === null && (
          <div className="adm-note">
            <b>{t("Chưa đăng nhập.", "Not signed in.")}</b>{" "}
            {t("Bấm nút \"Đăng nhập\" ở góc trên bên phải bằng tài khoản quản trị. Đăng nhập xong trang này tự hiện các mục quản trị.",
               "Press \"Log in\" at the top right with an admin account. The admin sections appear once you are signed in.")}
          </div>
        )}
        {user && (
          <p className="adm-who">{t("Đang đăng nhập", "Signed in as")}: <b>{user.email}</b> · {t("vai trò", "role")}: <b>{user.role ?? "user"}</b>
            {user.totp_enabled ? " · " + t("hai lớp: bật", "2FA: on") : " · " + t("hai lớp: chưa bật", "2FA: off")}</p>
        )}
        {user && !isAdmin && !isCoop && (
          // Quét 23/11/2026 (P2): câu cũ lộ tên biến môi trường + nơi cấu hình trên Render cho MỌI tài khoản thường. Hướng
          // dẫn cấp quyền để trong docs/QUAN_TRI.md.
          <div className="adm-note adm-warn">
            <b>{t("Tài khoản này không có quyền quản trị.", "This account doesn't have admin rights.")}</b>
          </div>
        )}
        {user && isAdmin && (
          <details className="adm-help" open={tab === "health"}>
            <summary>{t("Trang quản trị có gì?", "What is on this page?")}</summary>
            <ul>
              <li><b>Người dùng</b> — {t("tìm tài khoản, xem thửa/hồ sơ/hoạt động, cấp gói hạn mức có thời hạn, cấp vai trò hợp tác xã.", "find accounts, see plots/dossiers/activity, grant time-limited quota plans and the co-op role.")}</li>
              <li><b>Yêu cầu nâng cấp</b> — {t("người dùng xin thêm hạn mức → duyệt & cấp hoặc từ chối kèm ghi chú.", "users ask for more quota → approve & grant or reject with a note.")}</li>
              <li><b>Sức khoẻ</b> — {t("máy chủ, CSDL Neon, khoá ký, hạn mức nguồn dữ liệu, gói Open-Meteo.", "server, Neon DB, signing key, data-source quotas, Open-Meteo plan.")}</li>
              <li><b>Vận hành</b> — {t("lượt gọi, lỗi 5xx, độ trễ p50/p95 theo phút, route chậm nhất (thay Grafana, 0 đồng).", "requests, 5xx errors, p50/p95 latency per minute, slowest routes (Grafana replacement, free).")}</li>
              <li><b>Phễu người dùng</b> — {t("mở app → quét → lưu thửa…; phễu bán hàng mở → chọn thửa → hồ sơ → trả tiền; tỉ lệ quay lại 7 ngày.", "open → scan → save…; sales funnel open → pick plot → dossier → pay; 7-day return rate.")}</li>
              <li><b>Góp ý thí điểm</b> — {t("phiếu góp ý từ hợp tác xã (trực tuyến + phiếu giấy nhập lại), tải CSV.", "pilot feedback from co-ops (online + paper), CSV download.")}</li>
              <li><b>Gán nhãn v3</b> — {t("thêm người gán nhãn (email), xem tiến độ, độ đồng thuận, xuất nhãn để chấm kiểm định v3.", "add labelers, progress, agreement, export labels to score validation v3.")}</li>
              <li><b>Xác nhận thực địa</b> — {t("người dùng xác nhận từng đợt nước radar có ngập thật không; ca lũ ngoài mùa cho lớp mùa lũ v4.", "users confirm whether each radar water event really flooded; out-of-season flood cases for flood-season v4.")}</li>
              <li><b>Sao lưu</b> — {t("lần sao lưu CSDL mã hoá gần nhất.", "latest encrypted DB backup.")}</li>
              <li><b>Trôi mô hình</b> — {t("dữ liệu đầu vào có lệch khỏi lúc huấn luyện không.", "whether inputs drift from training data.")}</li>
              <li><b>Hợp tác xã</b> — {t("thửa của thành viên đã đồng ý chia sẻ.", "members' plots shared with consent.")}</li>
            </ul>
            <p className="ws-hint">{t("Bảo mật: bật xác thực hai lớp ở ", "Security: turn on 2FA at ")}<Link href="/tai-khoan#hai-lop">{t("Tài khoản của tôi → Xác thực hai lớp", "My account → Two-factor")}</Link>
              {t(", rồi đặt TERRATWIN_ADMIN_REQUIRE_2FA=1 trên Render.", ", then set TERRATWIN_ADMIN_REQUIRE_2FA=1 on Render.")}</p>
          </details>
        )}

        {user && (isAdmin || isCoop) && (
          <>
            <div className="ws-tabs" style={{ marginTop: 14 }}>
              {TABS.filter((x) => x.show).map((tb) => (
                <button key={tb.id} className={tab === tb.id ? "on" : ""} onClick={() => setTab(tb.id)}>
                  {tb.label}
                </button>
              ))}
            </div>
            <div style={{ marginTop: 18 }}>
              {tab === "users" && isAdmin && <UsersTab meId={user?.id} />}
              {tab === "upgrades" && isAdmin && <UpgradesTab />}
              {tab === "health" && <HealthTab />}
              {tab === "ops" && isAdmin && <OpsTab />}
              {tab === "funnel" && isAdmin && <FunnelTab />}
              {tab === "pilot" && isAdmin && <PilotTab />}
              {tab === "label" && isAdmin && <LabelTab />}
              {tab === "truth" && isAdmin && <TruthTab />}
              {tab === "gold" && isAdmin && <GoldTab />}
              {tab === "backup" && isAdmin && <BackupTab />}
              {tab === "drift" && isAdmin && <DriftTab />}
              {tab === "coop" && isCoop && <CoopTab user={user} />}
            </div>
          </>
        )}
      </main>
    </AppShell>
  );
}
