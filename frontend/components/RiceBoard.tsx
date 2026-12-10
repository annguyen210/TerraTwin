"use client";

/**
 * BẢNG LỊCH VỤ LÚA CỦA CẢ DANH MỤC (11/12/2026, trong /danh-muc) — cho hợp tác xã / hồ sơ MRV đề án 1 triệu ha lúa. Mỗi thửa
 * một hàng, mỗi năm một cột: số lần nước mặt ruộng đầu vụ radar thấy. Chỉ từ lịch sử nước đã đọc (backend services/rice_board.py).
 * Nạp khi bấm (mỗi thửa phải chú giải lại), xuất CSV.
 */
import { useState } from "react";
import { Download, Sprout } from "lucide-react";
import { getRiceBoard, type RiceBoard as Board } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const STATE: Record<string, [string, string]> = {
  unread: ["chưa đọc radar — mở thửa để đọc", "radar not read — open the plot"],
  unavailable: ["radar không dựng được lịch sử", "radar could not build a history"],
  urban: ["khu đô thị — không có lịch vụ", "urban — no crop calendar"],
  canopy: ["dưới tán cây — không có lịch vụ", "under canopy — no crop calendar"],
  water: ["mặt nước thường xuyên — không có lịch vụ", "permanent water — no crop calendar"],
  not_rice: ["không phải ruộng (WorldCover < 50% trồng trọt)", "not cropland (WorldCover < 50%)"],
};

function csvCell(v: unknown): string {
  const s = v == null ? "" : String(v);
  const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export default function RiceBoard() {
  const { t, lang } = useLang();
  const [b, setB] = useState<Board | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const st = (k: string) => { const v = STATE[k] ?? [k, k]; return lang === "en" ? v[1] : v[0]; };

  async function load() {
    setBusy(true); setErr(null);
    try { setB(await getRiceBoard()); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  function exportCsv() {
    if (!b) return;
    const head = ["ten", "lat", "lon", "trang_thai", ...b.years.map((y) => `dau_vu_${y}`), "ngay_dau_vu"];
    const lines = b.rows.map((r) => [r.name, r.lat, r.lon, r.state,
      ...b.years.map((y) => (r.years?.[y] ? r.years[y].n : "")),
      Object.values(r.years ?? {}).flatMap((y) => y.starts).join(" ")].map(csvCell).join(","));
    const note = `# ${b.note.replace(/[\r\n]+/g, " ")}`;
    const blob = new Blob(["﻿" + [csvCell(note), head.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "terratwin-lich-vu-danh-muc.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <section className="rb-box">
      <div className="pd-tablehead">
        <h2><Sprout size={20} aria-hidden="true" className="ui-ic" /> {t("Lịch vụ lúa của cả danh mục (hợp tác xã, hồ sơ MRV)", "Rice crop calendar for the whole portfolio (co-ops, MRV)")}</h2>
        <span className="pd-actions">
          {!b && <button className="bat-btn ghost" onClick={load} disabled={busy}>{busy ? t("Đang dựng…", "Building…") : t("Xem lịch vụ lúa", "Show crop calendar")}</button>}
          {b && <button className="bat-btn ghost" onClick={exportCsv}><Download size={15} aria-hidden="true" className="ui-ic" /> {t("Xuất CSV cho MRV", "Export CSV for MRV")}</button>}
        </span>
      </div>
      {err && <p className="bat-err">{err}</p>}
      {b && (
        <>
          <p className="ws-hint">{t(`${b.counts.rice} thửa ruộng có lịch vụ · ${b.counts.unread} chưa đọc radar · ${b.counts.other} không phải ruộng hoặc radar không thấy mặt nước`,
                                    `${b.counts.rice} rice plots with a calendar · ${b.counts.unread} radar not read · ${b.counts.other} not cropland or radar-blind`)}
            {b.truncated && t(` · chỉ xét ${b.rows.length}/${b.n_plots} thửa đầu`, ` · only the first ${b.rows.length}/${b.n_plots} plots`)}</p>
          <div className="pd-tablewrap">
            <table className="mc-table rb-table">
              <thead><tr><th scope="col">{t("Thửa", "Plot")}</th>{b.years.map((y) => <th key={y} scope="col">{y}</th>)}</tr></thead>
              <tbody>{b.rows.map((r) => (
                <tr key={r.id}>
                  <th scope="row"><a href={`/plot/${r.lat.toFixed(5)},${r.lon.toFixed(5)}`}>{r.name}</a>
                    {r.state === "rice" && r.typical != null && <small>{t(`thường ${r.typical} vụ/năm (năm ảnh dày)`, `typically ${r.typical}/yr (dense years)`)}</small>}</th>
                  {r.state === "rice"
                    ? b.years.map((y) => {
                        const c = r.years?.[y];
                        return <td key={y} className={`rb-cell${c?.sparse ? " rb-sparse" : ""}`} title={c ? c.starts.join(", ") : undefined}>
                          {c ? c.n : "—"}{c?.partial && <sup>*</sup>}</td>;
                      })
                    : <td colSpan={Math.max(1, b.years.length)} className="rb-state">{st(r.state)}</td>}
                </tr>))}</tbody>
            </table>
          </div>
          <p className="doc-note">{t("Ô gạch: năm ảnh thưa (12 ngày một lần chụp) — dễ lọt đầu vụ. * năm chưa trọn. Rê chuột vào ô để xem ngày.",
                                     "Hatched: sparse year (12-day revisit) — starts easily missed. * partial year. Hover a cell for dates.")} {b.note}</p>
        </>
      )}
    </section>
  );
}
