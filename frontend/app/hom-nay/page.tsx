"use client";

/**
 * HÔM NAY — trang người dùng mở mỗi sáng. Không phải trang phân tích: là NHẬT KÝ CÁC THỬA của chính họ
 * (mưa, radar, cảnh báo, cảm biến — từ lần mở trước có gì đổi) và DANH SÁCH VIỆC xếp theo độ gấp.
 * Chưa có thửa → nhật ký sống của các thửa mẫu được canh mỗi ngày (số thửa lấy từ CHÍNH bản ghi nhật ký — kiểm 24/10/2026). Phần EUDR (đồng hồ hạn, mức sẵn sàng,
 * điều khoản mỗi ngày) chỉ hiện cho doanh nghiệp đã có bộ vườn / lô hàng (báo cáo 12/10/2026, mục 9).
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertOctagon, ArrowRight, Bell, BookOpen, CheckCircle2, Columns2, Radio, ClipboardCheck, FileSearch, Footprints, Map as MapIcon, Package, ShieldCheck, Sparkles } from "lucide-react";
import AppShell from "@/components/AppShell";
import PageImage from "@/components/PageImage";
import { floodKey, useFloodSummaries } from "@/components/FloodCount";
import TodayBoard from "@/components/TodayBoard";
import { getJournalSamples, getToday, listPlots, type PublicJournal, type ServerPlot, type Today } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { enablePush, pushState } from "@/lib/push";
import { downNote } from "@/lib/retry";
import { useServerPaused } from "@/lib/serverPaused";

function Ring({ days, total, label, date, unit }: { days: number; total: number; label: string; date: string; unit: string }) {
  const r = 34, c = 2 * Math.PI * r;
  const frac = Math.max(0, Math.min(1, days / total));
  return (
    <div className="hn-ring">
      <svg viewBox="0 0 84 84" aria-hidden="true">
        <circle cx="42" cy="42" r={r} className="hn-ring-bg" />
        <circle cx="42" cy="42" r={r} className="hn-ring-fg" strokeDasharray={c} strokeDashoffset={c * (1 - frac)} />
      </svg>
      <div><b>{days}</b><small>{unit}</small></div>
      <p>{label}<span>{date.split("-").reverse().join("/")}</span></p>
    </div>
  );
}

export default function TodayPage() {
  const { t, lang } = useLang();
  const paused = useServerPaused();      // vẽ lại khi phát hiện máy chủ bị đình chỉ / hoạt động lại
  const [d, setD] = useState<Today | null>(null);
  const [push, setPush] = useState<string>("");
  useEffect(() => { pushState().then(setPush).catch(() => {}); }, []);
  async function turnOnPush() {
    setPush("...");
    try { setPush(await enablePush()); } catch { setPush("off"); }
  }
  const [err, setErr] = useState<string | null>(null);
  const [plots, setPlots] = useState<ServerPlot[] | null>(null);
  // Kiểm lại 7/11/2026: API ngủ / lỗi khi tải danh sách thửa KHÔNG có nghĩa là 0 thửa — trước đây catch → [] nên trang
  // khẳng định "Bạn chưa lưu thửa nào" với cả người đã lưu. Lỗi giữ plots = null (chưa biết) và báo riêng, có nút thử lại.
  const [plotsErr, setPlotsErr] = useState(false);
  const [samples, setSamples] = useState<PublicJournal["samples"] | undefined>(undefined);
  const nSamples = samples?.plots.length ?? 0;     // MỘT nguồn số cho câu mở đầu, nhãn và tiêu đề
  const floods = useFloodSummaries((samples?.plots ?? []).filter((p) => p.lat != null && p.lon != null)
    .map((p) => ({ lat: p.lat as number, lon: p.lon as number })));
  const loadPlots = () => {
    setPlotsErr(false);
    listPlots().then(setPlots).catch(() => { setPlots(null); setPlotsErr(true); });
  };
  const load = () => getToday().then((x) => {
    setD(x);
    if (x.signed_in) loadPlots(); else setPlots([]);
  }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [lang]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (plots && plots.length === 0 && samples === undefined) getJournalSamples().then((r) => setSamples(r.samples)).catch(() => setSamples(null));
  }, [plots, samples]);
  const biz = !!d?.readiness;                       // doanh nghiệp đã có bộ vườn EUDR / lô hàng

  // Giờ/ngày tính ở TRÌNH DUYỆT (giờ Việt Nam), không ở máy chủ dựng trang (giờ UTC) —
  // tính cả hai nơi là lệch chữ khi hydrate (lỗi React #418, đã gặp trên Render).
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => { setNow(new Date()); }, []);
  // Ngày & câu chào theo GIỜ VIỆT NAM, không theo múi giờ của máy (kiểm Chrome 14/12/2026: máy đặt −07:00 nên 8 giờ sáng
  // thứ Hai ở Việt Nam hiện "Chủ nhật 13/12, chào buổi tối"). Nhật ký thửa, mưa, cảnh báo đều tính theo ngày Việt Nam.
  const VN = "Asia/Ho_Chi_Minh";
  const h = now ? Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: VN }).format(now)) : 12;
  const hello = !now ? t("Xin chào", "Hello") : h < 11 ? t("Chào buổi sáng", "Good morning") : h < 18 ? t("Chào buổi chiều", "Good afternoon") : t("Chào buổi tối", "Good evening");
  const icon = { urgent: AlertOctagon, action: ClipboardCheck, info: Sparkles };

  return (
    <AppShell onAuth={() => load()}>
      <main className="hn-wrap tt-reveal">
        <section className="hn-hero">
          <div>
            <p className="eu-eyebrow">{now ? now.toLocaleDateString(lang === "en" ? "en-GB" : "vi-VN", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: VN }) : " "}</p>
            <h1>{hello}</h1>
            {/* Đang tải thì CHƯA biết đã đăng nhập hay chưa — trước đây d === null rơi vào nhánh "Đăng nhập và lưu thửa…"
                vài giây rồi mới đổi sang thửa của người đã đăng nhập (góp ý dùng thử 7/11/2026). */}
            <p className="doc-lede">{!d
              ? (err ? "" : t("Đang tải nhật ký sáng nay…", "Loading this morning's journal…"))
              : d.signed_in
              ? (d.items.length ? t(`Có ${d.items.length} việc đang chờ bạn.`, `${d.items.length} things are waiting for you.`)
                // Kiểm 7/11/2026 mục 6: chưa lưu thửa nào thì không có gì "đang được canh" — mời lưu thửa, nói rõ phần dưới là thửa mẫu.
                : plots && plots.length === 0
                  ? t(`Bạn chưa lưu thửa nào nên chưa có gì để canh. Mở một thửa ở mục Thửa đất rồi bấm Lưu — từ hôm sau mỗi sáng sẽ có nhật ký riêng; dưới đây là nhật ký sống của ${nSamples ? `${nSamples} ` : "các "}thửa mẫu.`,
                      `You haven't saved a plot yet, so there's nothing to watch. Open a plot under Land and tap Save — from tomorrow you'll get its own morning journal; below is the live journal of ${nSamples ? `${nSamples} ` : "the "}sample plots.`)
                  : plots
                    ? t(`Không có việc gì gấp. ${plots.length} thửa của bạn đang được canh.`, `Nothing urgent. Your ${plots.length} plot(s) are being watched.`)
                    : t("Không có việc gì gấp.", "Nothing urgent."))
              : t(`Mỗi sáng: thửa đất của bạn đêm qua có gì đổi — mưa, ảnh radar, cảnh báo, cảm biến. Đăng nhập và lưu thửa để có nhật ký riêng; dưới đây là nhật ký sống của ${nSamples ? `${nSamples} ` : "các "}thửa mẫu.`,
                  `Every morning: what changed on your land overnight — rain, radar images, alerts, sensors. Sign in and save a plot for its own journal; below is the live journal of ${nSamples ? `${nSamples} ` : "the "}sample plots.`)}</p>
            {plotsErr && (
              <p className="bat-err" role="status">
                {t(`Chưa tải được danh sách thửa của bạn (${downNote("vi", paused)}) — chưa kết luận gì về thửa đã lưu. `,
                   `Couldn't load your plot list (${downNote("en", paused)}) — nothing is concluded about your saved plots. `)}
                <button type="button" className="bat-btn ghost" onClick={loadPlots}>{t("Thử lại", "Retry")}</button>
              </p>
            )}
          </div>
          {d && biz && <div className="hn-rings">{d.deadlines.map((x, i) => <Ring key={x.date} days={x.days} total={i === 0 ? 450 : 630} label={x.who} date={x.date} unit={t("ngày", "days")} />)}</div>}
        </section>
        {/* 25/12/2026 — trang mở mỗi sáng trước chỉ có chữ + thẻ; thêm một ảnh vệ tinh THẬT của vùng chuyên canh để
            trang có "mặt" ngay từ đầu (ảnh do ops/page_images.py lấy từ Sentinel-2, chú thích ghi nguồn). */}
        <PageImage name="hom-nay-ca-lanh" />

        {/* v1.19 — bảng điều khiển thay 4 khối nhật ký dài: ô số, bản đồ mọi thửa, cần chú ý, thẻ từng thửa (nhật ký gập) */}
        {plots && plots.length > 0 && <TodayBoard tasks={d?.items.length ?? 0} />}
        {plots && plots.length === 0 && samples && samples.plots.length > 0 && (
          <section className="hn-plots" aria-label={t(`Nhật ký sống ${nSamples} thửa mẫu`, `Live journal of ${nSamples} sample plots`)}>
            <h2>{t(`${nSamples} thửa mẫu được canh mỗi ngày — ${samples.n_days} ngày nhật ký sống`, `${nSamples} sample plots watched daily — ${samples.n_days} days of live journal`)}</h2>
            {/* 30/11/2026 — lưới thẻ thay danh sách chữ phẳng: chấm trạng thái + thanh mưa 24 giờ (so với thửa mưa nhiều nhất trong
                nhóm), bấm cả thẻ để mở. Số vẫn lấy nguyên từ nhật ký (không làm tròn, không tô "an toàn"). */}
            {(() => {
              const maxRain = Math.max(1, ...samples.plots.map((p) => p.rain_total_mm ?? 0));
              // 3/12/2026 — chỉ số ngập đo thật của từng thửa mẫu (tóm tắt lịch sử nước, chỉ đọc bộ nhớ đệm).
              const fl = floods;
              return (
                <div className="hn-samples">
                  {samples.plots.map((p) => {
                    const body = (
                      <>
                        <span className={`hn-s-dot ${p.n_significant ? "chg" : "calm"}`} aria-hidden="true" />
                        <span className="hn-s-name">{p.name}</span>
                        <span className={`hn-s-chip ${p.n_significant ? "chg" : "calm"}`}>
                          {p.n_significant ? t(`${p.n_significant} thay đổi thật`, `${p.n_significant} real change(s)`) : t("yên", "quiet")}
                        </span>
                        <span className="hn-s-rain">
                          <span className="hn-s-bar"><i style={{ width: `${Math.round(100 * (p.rain_total_mm ?? 0) / maxRain)}%` }} /></span>
                          <small>{p.rain_total_mm == null ? t("mưa: không lấy được", "rain: unavailable") : t(`mưa 24 giờ ${p.rain_total_mm} mm`, `24 h rain ${p.rain_total_mm} mm`)}</small>
                        </span>
                        {(() => {
                          const a = p.lat != null && p.lon != null ? fl?.get(floodKey(p.lat, p.lon))?.annual : null;
                          return a ? (
                            <span className="hn-s-annual" title={a.note}>
                              <b>{a.years_with_water}/{a.years_observed}</b> {t(`mùa lũ có nước (${a.first_year}–${a.last_year})`, `flood seasons with water (${a.first_year}–${a.last_year})`)}
                            </span>
                          ) : null;
                        })()}
                      </>
                    );
                    return p.lat != null
                      ? <Link key={p.name} prefetch={false} className="hn-sample" href={`/plot/${p.lat},${p.lon}`} aria-label={t(`Mở ${p.name}`, `Open ${p.name}`)}>{body}</Link>
                      : <div key={p.name} className="hn-sample">{body}</div>;
                  })}
                </div>
              );
            })()}
            <small className="pj-note">{t(`Cập nhật ${new Date(samples.at).toLocaleString("vi-VN")} · `, `Updated ${new Date(samples.at).toLocaleString("en-GB")} · `)}
              <a href={samples.branch} target="_blank" rel="noreferrer">{t("nhật ký công khai", "public log")}</a></small>
          </section>
        )}

        {err && <p className="bat-err">{err}</p>}
        {!d && !err && <div className="hn-skel"><div className="tt-skel" /><div className="tt-skel" /><div className="tt-skel" /></div>}

        {d?.readiness && (
          <section className="hn-ready tt-card" aria-label={t("Doanh nghiệp — mức sẵn sàng EUDR", "Business — EUDR readiness")}>
            <div className="hn-ready-head">
              <h2>{t("Mức sẵn sàng EUDR", "EUDR readiness")}</h2>
              <small>{d.readiness.note}</small>
            </div>
            <ol className="hn-funnel">
              {d.readiness.steps.map((s) => (
                <li key={s.key}>
                  <div className="hn-funnel-row">
                    <span>{s.label}</span>
                    <b>{s.pct === null ? "—" : `${s.pct}%`}</b>
                  </div>
                  <div className="hn-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={s.pct ?? 0} aria-label={s.label}>
                    <i style={{ width: `${s.pct ?? 0}%` }} />
                  </div>
                  <small>{s.of ? `${s.n.toLocaleString("vi-VN")} / ${s.of.toLocaleString("vi-VN")}` : t("chưa có dữ liệu", "no data yet")}</small>
                </li>
              ))}
            </ol>
          </section>
        )}

        {d?.signed_in && (
          <section className="hn-list">
            <h2>{t("Việc cần làm", "To do")}</h2>
            {push && push !== "on" && push !== "unsupported" && (
              <div className="hn-push">
                <Bell size={16} aria-hidden="true" />
                <span>
                  {push === "unconfigured" ? t("Máy chủ chưa bật thông báo đẩy — việc mới vẫn hiện ở đây.", "Push isn't enabled on the server yet — new tasks still show here.")
                    : push === "denied" ? t("Trình duyệt đang chặn thông báo của TerraTwin — mở cài đặt trang để cho phép.", "Your browser blocks TerraTwin notifications — allow them in site settings.")
                    : t("Nhận thông báo ngay khi một vườn thay đổi sau phát hành, kể cả lúc không mở ứng dụng.", "Get notified the moment a plot changes after issuance, even when the app is closed.")}
                </span>
                {(push === "off" || push === "...") && (
                  <button className="doc-btn" onClick={turnOnPush} disabled={push === "..."}>{t("Bật thông báo", "Turn on")}</button>
                )}
              </div>
            )}
            {d.items.length === 0 ? (
              <div className="hn-empty"><CheckCircle2 size={22} aria-hidden="true" /> {plots && plots.length === 0
                ? t("Chưa có việc nào — bạn chưa lưu thửa nào. Mở thửa đất của bạn trên bản đồ rồi bấm Lưu ở tab Canh đất.", "Nothing yet — you haven't saved a plot. Open your land on the map, then press Save in the Watch tab.")
                : plots
                  ? t("Mọi thứ ổn. Radar xuyên mây canh thửa của bạn cả mùa mưa; có thay đổi thật sẽ hiện ở đây.", "All clear. Cloud-piercing radar watches your plots through the rainy season; real changes show up here.")
                  : t("Chưa có việc nào đang chờ.", "Nothing waiting right now.")}</div>
            ) : d.items.map((it, i) => {
              const Ic = icon[it.priority];
              return (
                <Link key={i} href={it.link} className={`hn-item tt-card lift p-${it.priority}`}>
                  <span className="hn-ic"><Ic size={18} aria-hidden="true" /></span>
                  <span className="hn-txt"><b>{it.title}</b><small>{it.body}</small></span>
                  <ArrowRight size={16} aria-hidden="true" className="hn-go" />
                </Link>
              );
            })}
          </section>
        )}

        <section className="hn-quick">
          <h2>{t("Lối tắt", "Shortcuts")}</h2>
          <div className="hn-grid">
            <Link href="/" className="tt-card lift hn-tile"><MapIcon size={22} aria-hidden="true" /><b>{t("Mở hồ sơ một thửa đất", "Open a land dossier")}</b><small>{t("Lịch sử nước radar 2017→nay, loại đất, phát hành hồ sơ ký số", "Radar water history 2017→now, land cover, issue a signed dossier")}</small></Link>
            <Link href="/" className="tt-card lift hn-tile"><FileSearch size={22} aria-hidden="true" /><b>{t("Kiểm một tin đăng bán đất", "Check a land listing")}</b><small>{t("Dán tin, đối chiếu từng câu với số đo thật (tab Kiểm chứng)", "Paste a listing, check each claim against measurements (Verify tab)")}</small></Link>
            <Link href="/so-sanh" className="tt-card lift hn-tile"><Columns2 size={22} aria-hidden="true" /><b>{t("So sánh 2–4 thửa", "Compare 2–4 plots")}</b><small>{t("Cùng một bộ số đo, cạnh nhau", "Same measurements, side by side")}</small></Link>
            <Link href="/kiem" className="tt-card lift hn-tile"><ShieldCheck size={22} aria-hidden="true" /><b>{t("Kiểm một hồ sơ", "Verify a dossier")}</b><small>{t("Ngay trong trình duyệt, tắt mạng vẫn kiểm", "In your browser, works offline")}</small></Link>
            <Link href="/thiet-bi" className="tt-card lift hn-tile"><Radio size={22} aria-hidden="true" /><b>{t("Thiết bị tại vườn", "Field devices")}</b><small>{t("Cảm biến ký số Ed25519, gửi bù khi mất sóng", "Ed25519-signed sensors, back-fill offline")}</small></Link>
          </div>
        </section>

        <section className="hn-quick hn-biz">
          <h2>{t("Doanh nghiệp xuất khẩu (EUDR)", "Exporters (EUDR)")}</h2>
          <div className="hn-grid">
            <Link href="/eudr" className="tt-card lift hn-tile"><Footprints size={22} aria-hidden="true" /><b>{t("Lấy ranh một vườn", "Map a plot")}</b><small>{t("Vẽ hoặc đi bộ GPS, sàng lọc, phát hành hồ sơ", "Draw or GPS-walk, screen, issue a dossier")}</small></Link>
            <Link href="/eudr?tab=lo" className="tt-card lift hn-tile"><ClipboardCheck size={22} aria-hidden="true" /><b>{t("Kiểm cả bộ vườn nhà cung cấp", "Check a supplier set")}</b><small>{t("GeoJSON, KML, Excel → chuẩn EU + sàng lọc", "GeoJSON, KML, Excel → EU format + screening")}</small></Link>
            <Link href="/lo" className="tt-card lift hn-tile"><Package size={22} aria-hidden="true" /><b>{t("Ghép lô hàng", "Build a lot")}</b><small>{t("Cân bằng khối lượng, chứng thư Merkle, DDS", "Mass balance, Merkle certificate, DDS")}</small></Link>
          </div>
        </section>

        {biz && d?.tip && (
          <section className="hn-tip tt-card">
            <span className="hn-ic"><BookOpen size={18} aria-hidden="true" /></span>
            <div>
              <p className="eu-eyebrow">{t("Điều khoản EUDR hôm nay", "EUDR provision of the day")}</p>
              <b>{d.tip.title}</b>
              <p>{d.tip.text}</p>
              <a href={d.tip.url} target="_blank" rel="noreferrer">{d.tip.source}</a>
            </div>
          </section>
        )}
        {d && d.log_size > 0 && <p className="eu-stats-line">{t(`Sổ minh bạch công khai: ${d.log_size} hồ sơ đã ký, nhân chứng độc lập kiểm mỗi ngày.`, `Public transparency log: ${d.log_size} signed records, independently witnessed daily.`)}</p>}
      </main>
    </AppShell>
  );
}
