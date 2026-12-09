"use client";
import { FileLock2, Folder, Save, Waves, ScrollText } from "lucide-react";

import { useCallback, useEffect, useState } from "react";
import {
  deletePlot,
  listPlots,
  savePlot,
  renamePlot,
  scanAll,
  setPlotLocationCode,
  signReport,
  trackEvent,
  waterSummary,
  type AuthUser,
  type ServerPlot,
  type SignedReport,
  type TerraScore,
} from "@/lib/api";
import PlotHistory from "@/components/PlotHistory";
import { useLang } from "@/lib/i18n";
import { floodKey, floodLine, useFloodSummaries } from "@/components/FloodCount";

const GRADE_COLOR: Record<string, string> = {
  A: "#2E9E67",
  B: "#3aa0a0",
  C: "#B07A2E",
  D: "#C2412E",
};

export default function Portfolio({
  user,
  coord,
  area,
  terra,
  onLoad,
  label,
}: {
  user: AuthUser | null;
  coord: { lat: number; lon: number } | null;
  area?: number;
  terra: TerraScore | null;
  onLoad: (lat: number, lon: number) => void;
  label?: string;                 // địa danh khi mở từ thửa mẫu / tìm kiếm (vd "Đồng lúa Quảng Điền, Huế")
}) {
  const { t } = useLang();
  const [plots, setPlots] = useState<ServerPlot[]>([]);
  const floods = useFloodSummaries(plots);                 // lịch sử ngập cạnh điểm (kiểm 24/10/2026)
  const [exporting, setExporting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);   // H4 — thửa đang mở lịch sử

  const refresh = useCallback(async () => {
    if (!user) {
      setPlots([]);
      return;
    }
    try {
      setPlots(await listPlots());
      setErr(null);
    } catch (e) {
      setErr((e as Error).message);
    }
  }, [user]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function addCurrent() {
    if (!coord || !terra) return;
    // Báo cáo 12/10/2026, mục 10: lưu từ thửa mẫu từng ra "Thửa (16.575, 107.495)" — dùng địa danh nếu có.
    const fallback = label?.trim() || `Thửa (${coord.lat.toFixed(3)}, ${coord.lon.toFixed(3)})`;
    const name = window.prompt(t("Tên thửa đất:", "Plot name:"), fallback)?.trim() || fallback;
    setBusy(true);
    setErr(null);
    try {
      await savePlot(name, coord.lat, coord.lon, area, terra.score ?? undefined, terra.grade);
      trackEvent("save_plot");                        // N6
      await refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    setBusy(true);
    try {
      await deletePlot(id);
      await refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function exportReport() {
    if (!coord) return;
    setExporting(true);
    try {
      const scan = await scanAll(coord.lat, coord.lon, area);
      // A9/G1 — ký báo cáo (mã băm phía máy chủ) để bên nhận tự kiểm bản in.
      const facts = {
        location: { lat: +coord.lat.toFixed(4), lon: +coord.lon.toFixed(4) },
        area_ha: area ?? null,
        terrascore: { score: scan.terrascore.score, grade: scan.terrascore.grade },
        modules: scan.modules.map((m) => ({ id: m.id, risk: m.risk_level, real: m.is_real })),
        generated_at: scan.generated_at,
      };
      const signed = await signReport(facts).catch(() => null);
      const fl = await waterSummary([coord]).then((r) => (r.enabled ? r.items[0] : undefined)).catch(() => undefined);
      const flood = fl ? floodLine(fl, (v) => v) : null;   // bản in tiếng Việt như phần còn lại
      const w = window.open("", "_blank");
      if (w) {
        w.document.write(buildReportHtml(scan, area, signed, flood));
        w.document.close();
        w.focus();
        setTimeout(() => w.print(), 400);
      }
    } catch {
      alert("Không tạo được báo cáo (kiểm tra backend).");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="portfolio">
      <div className="pf-head"><Folder size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Danh mục thửa đất", "Plot portfolio")}
        {plots.length > 0 && <a className="pf-dash" href="/danh-muc">{t("Bảng điều khiển →", "Dashboard →")}</a>}</div>

      {coord && (
        <div className="pf-actions">
          <button onClick={addCurrent} disabled={!terra || !user || busy}>
            <Save size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Lưu thửa đang xem", "Save current plot")}
          </button>
          <button className="ghost" onClick={exportReport} disabled={exporting}>
            {exporting ? t("Đang tạo…", "Generating…") : t("Xuất báo cáo", "Export report")}
          </button>
        </div>
      )}

      {err && <p className="pf-err">{err}</p>}

      {!user && (
        <p className="pf-empty">
          {t("Đăng nhập để lưu thửa đất — dữ liệu nằm trên máy chủ nên đồng bộ mọi thiết bị, không mất khi xóa trình duyệt.",
             "Log in to save plots — data lives on the server, so it syncs across devices and survives clearing the browser.")}
        </p>
      )}

      {user && plots.length === 0 && (
        <p className="pf-empty">
          {t("Chưa lưu thửa nào. Phân tích một vị trí rồi bấm “Lưu thửa đang xem” để so sánh nhiều mảnh đất.",
             "No saved plots yet. Analyze a location, then tap “Save current plot” to compare multiple plots.")}
        </p>
      )}

      {plots.map((p) => (
        <div key={p.id}>
          <div className="pf-item">
            <button className="pf-load" onClick={() => onLoad(p.lat, p.lon)}>
              <span
                className="pf-grade"
                style={{ background: GRADE_COLOR[p.grade ?? ""] ?? "#5a6b73" }}
                title={t("Hạng TerraScore: hiểm hoạ 7 ngày tới, không phải lịch sử ngập", "TerraScore grade: next-7-day hazards, not flood history")}
              >
                {p.grade ?? "—"}
              </span>
              <span className="pf-info">
                <span className="pf-name">{p.name}</span>
                <span className="pf-meta">
                  {p.score ?? "—"}/100 · {t("hiểm hoạ 7 ngày tới, không phải lịch sử ngập", "next-7-day hazards, not flood history")}
                </span>
                {floods && (
                  <span className={`pf-meta fc-line${(floods.get(floodKey(p.lat, p.lon))?.n_events ?? 0) > 0 ? " has" : ""}`}>
                    <Waves size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {floodLine(floods.get(floodKey(p.lat, p.lon)), t)}
                  </span>
                )}
                <span className="pf-meta">
                  {p.lat.toFixed(3)}, {p.lon.toFixed(3)}
                  {p.area_ha ? ` · ${p.area_ha} ha` : ""}
                  {p.location_code ? ` · ${t("mã", "ID")} ${groupCode(p.location_code)}` : ""}
                </span>
              </span>
            </button>
            {/* H4 — mở/đóng dòng thời gian của thửa này */}
            <button
              className="pf-del"
              onClick={() => setOpenId(openId === p.id ? null : p.id)}
              title={openId === p.id ? "Ẩn lịch sử" : "Lịch sử thửa (đã báo gì, đúng/hụt)"}
              style={{ opacity: openId === p.id ? 1 : 0.75 }}
            >
              <ScrollText size={16} strokeWidth={1.9} aria-hidden="true" />
            </button>
            <button
              className="pf-del"
              onClick={() => remove(p.id)}
              disabled={busy}
              title="Xóa"
            >
              ✕
            </button>
          </div>
          {openId === p.id && <RenameField plot={p} onSaved={refresh} />}
          {openId === p.id && <LocationCodeField plot={p} onSaved={refresh} />}
          {openId === p.id && <PlotHistory plotId={p.id} />}
        </div>
      ))}
    </div>
  );
}

/** Đổi tên thửa đã lưu (9/12/2026) — chỉ tên, không làm mới điểm hay giờ chấm. */
function RenameField({ plot, onSaved }: { plot: ServerPlot; onSaved: () => Promise<void> | void }) {
  const { t } = useLang();
  const [v, setV] = useState(plot.name);
  const [msg, setMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!v.trim() || v.trim() === plot.name) return;
    setSaving(true); setMsg(null);
    try {
      const saved = await renamePlot(plot.id, v);
      setV(saved.name);                                  // hiện đúng tên máy chủ đã lưu (đã gộp khoảng trắng)
      setMsg(t("Đã đổi tên.", "Renamed."));
      await onSaved();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <form className="pf-code" onSubmit={save}>
      <label htmlFor={`pf-name-${plot.id}`}>{t("Tên thửa", "Plot name")}</label>
      <span className="pf-code-row">
        <input id={`pf-name-${plot.id}`} className="bat-input" maxLength={200} value={v} onChange={(e) => setV(e.target.value)} />
        <button className="bat-btn ghost" type="submit" disabled={saving || !v.trim() || v.trim() === plot.name}>
          {saving ? t("Đang lưu…", "Saving…") : t("Đổi tên", "Rename")}</button>
      </span>
      {msg && <small role="status">{msg}</small>}
    </form>
  );
}

const groupCode = (c: string) => c.replace(/(\d{4})(?=\d)/g, "$1 ");

/** Mã định danh địa điểm 12 chữ số (Nghị định 326/2026/NĐ-CP, từ 1/9/2026 — tra trên VNeID). Người dùng KHAI; TerraTwin chưa
 *  đối chiếu được Cơ sở dữ liệu định danh địa điểm nên luôn ghi rõ. Mang theo sang CSV hàng loạt và OGC API. */
function LocationCodeField({ plot, onSaved }: { plot: ServerPlot; onSaved: () => Promise<void> | void }) {
  const { t } = useLang();
  const [v, setV] = useState(plot.location_code ? groupCode(plot.location_code) : "");
  const [msg, setMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true); setMsg(null);
    try {
      await setPlotLocationCode(plot.id, v);
      setMsg(t("Đã lưu.", "Saved."));
      await onSaved();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <form className="pf-code" onSubmit={save}>
      <label htmlFor={`pf-code-${plot.id}`}>{t("Mã định danh địa điểm (12 chữ số, xem trên VNeID)", "Location identifier (12 digits, see VNeID)")}</label>
      <span className="pf-code-row">
        <input id={`pf-code-${plot.id}`} className="bat-input" inputMode="numeric" autoComplete="off" maxLength={20} value={v}
               onChange={(e) => setV(e.target.value)} placeholder="0000 0000 0000" />
        <button className="bat-btn ghost" type="submit" disabled={saving}>{saving ? t("Đang lưu…", "Saving…") : t("Lưu mã", "Save ID")}</button>
      </span>
      <small>{msg ?? t("Nghị định 326/2026/NĐ-CP. Bạn tự khai — TerraTwin chưa đối chiếu với cơ sở dữ liệu quốc gia. Để trống rồi lưu để xoá.",
                       "Decree 326/2026. Self-declared — TerraTwin has not checked it against the national database. Clear and save to remove.")}</small>
    </form>
  );
}

function esc(s: string): string {
  return s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c] as string));
}

function buildReportHtml(scan: any, area?: number, signed?: SignedReport | null, flood?: string | null): string {
  const t = scan.terrascore;
  const rows = scan.modules
    .map(
      (m: any) => `
      <tr>
        <td>${esc(m.icon)} ${esc(m.name)}</td>
        <td class="lvl ${m.risk_level}">${
          { safe: "An toàn", warning: "Cảnh báo", danger: "Nguy hiểm" }[
            m.risk_level as string
          ] ?? "—"
        }</td>
        <td>${
          m.is_real
            ? "Dữ liệu thật"
            : m.risk_level === "unknown"
              ? "Chưa đưa số"
              : "Ước lượng vật lý"
        }</td>
        <td>${esc(m.headline)}</td>
      </tr>`,
    )
    .join("");
  const alerts = scan.alerts
    .map((m: any) => `<li><b>${esc(m.name)}:</b> ${esc(m.headline)} → ${esc(m.recommendation)}</li>`)
    .join("");
  return `<!doctype html><html lang="vi"><head><meta charset="utf-8">
  <title>Báo cáo TerraTwin</title>
  <style>
    body{font-family:system-ui,Segoe UI,Roboto,sans-serif;color:#122;margin:32px;line-height:1.5}
    h1{margin:0 0 2px}.sub{color:#567;margin:0 0 16px}
    .score{display:inline-block;border:3px solid ${GRADE_COLOR[t.grade] ?? "#567"};color:${GRADE_COLOR[t.grade] ?? "#567"};border-radius:50%;width:70px;height:70px;text-align:center;line-height:66px;font-size:24px;font-weight:800;vertical-align:middle}
    .sum{display:inline-block;margin-left:14px;vertical-align:middle}
    table{border-collapse:collapse;width:100%;margin-top:14px;font-size:13px}
    th,td{border:1px solid #dde;padding:6px 8px;text-align:left}th{background:#f3f6f8}
    .lvl.safe{color:#2E9E67}.lvl.warning{color:#B07A2E}.lvl.danger{color:#C2412E;font-weight:700}
    ul{font-size:13px}.foot{color:#789;font-size:11px;margin-top:20px}
    @media print{body{margin:12mm}}
  </style></head><body>
  <h1>◵ Báo cáo TerraTwin — Hồ sơ thửa đất</h1>
  <p class="sub">Vị trí ${scan.location.lat.toFixed(4)}, ${scan.location.lon.toFixed(4)}${
    area ? ` · diện tích ${area} ha` : ""
  } · lập ${new Date(scan.generated_at).toLocaleString("vi-VN")}</p>
  <div><span class="score">${t.score ?? "—"}</span><span class="sum"><b>TerraScore hạng ${t.grade} — hiểm hoạ 7 ngày tới, không phải lịch sử ngập</b><br>${esc(
    t.summary,
  )}${flood ? `<br><b>${esc(flood)}</b>` : ""}</span></div>
  <h3>Cảnh báo cần chú ý (từ dữ liệu thật)</h3>
  <ul>${alerts || "<li>Không có cảnh báo từ dữ liệu thật.</li>"}</ul>
  <h3>Toàn cảnh mọi mũi nhọn</h3>
  <table><thead><tr><th>Module</th><th>Mức</th><th>Nguồn</th><th>Nhận định</th></tr></thead>
  <tbody>${rows}</tbody></table>
  ${signed ? `<div style="margin-top:18px;padding:10px 14px;border:1px solid #cbd;border-radius:6px;background:#f7f9fb;font-size:12px">
    <b><FileLock2 size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> Mã xác thực bản in (SHA-256)</b><br>
    <span style="font-family:monospace;word-break:break-all">${esc(signed.hash)}</span><br>
    <span>Mã ngắn: <b style="font-family:monospace">${esc(signed.short)}</b> · Ký lúc: ${esc(String(signed.signed_at))}</span><br>
    <span style="color:#567">Bên nhận kiểm bản in không bị sửa: gửi lại đúng các trường (toạ độ, TerraScore, danh sách mức rủi ro theo module, thời điểm) tới <span style="font-family:monospace">POST /api/report/verify</span>. Khớp mã băm = bản gốc.</span>
  </div>` : ""}
  <p class="foot">Nguồn dữ liệu thật: Open-Meteo (dự báo + lịch sử ERA5), GloFAS lưu lượng sông,
  Open-Meteo Marine, NASA POWER, DEM Open-Meteo.
  "Ước lượng vật lý": có tham số giải thích được, chờ hiệu chỉnh bằng số đo thực địa.
  "Chưa đưa số": chờ ảnh Sentinel, hoặc vị trí ngoài phạm vi vùng của mô-đun.
  Kết quả kèm sai số, không đảm bảo 100%.</p>
  </body></html>`;
}
