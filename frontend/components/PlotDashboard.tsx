"use client";

/**
 * BẢNG ĐIỀU KHIỂN THỬA (v1.17, 14/12/2026) — màn đầu của sổ tay thửa. Kiểm Chrome 14/12 (tài khoản người dùng): trang thửa là
 * một cột chữ 5 500 px, mở ra chỉ thấy toạ độ — đọc như nhật ký. Nay màn đầu trả lời ngay "đây là đâu, đất này thế nào":
 *   • tên thửa đã lưu / tên xã–tỉnh (OpenStreetMap), câu kết luận = câu lời thường máy chủ viết cho lịch sử nước (không tự bịa);
 *   • ảnh vệ tinh của chính thửa + khung đo radar + lớp "giống thửa" AlphaEarth (bật/tắt);
 *   • 4 ô: nước phủ (radar, đo thật) · nơi giống (AlphaEarth) · địa hình · khí hậu 2050 — bấm ô nào mở thẻ chi tiết đó.
 * Số liệu NGHE từ các khối bên dưới (lib/plotFacts) và hồ sơ thửa — không gọi mạng thêm, trừ tên nơi (đệm 30 ngày).
 */
import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { Layers, MapPin, Mountain, ScanSearch, ThermometerSun, Waves } from "lucide-react";
import { getToken, listPlots, placeAt, type Analogs, type Climate2050, type Passport, type WaterHistoryResult } from "@/lib/api";
import { usePlotFact } from "@/lib/plotFacts";
import { AnnualIndex, YearStrip, dmy } from "@/components/PlotSummary";
import { useLang } from "@/lib/i18n";

const PlotHeroMap = dynamic(() => import("@/components/PlotHeroMap"), { ssr: false });

export type PlotTab = "nuoc" | "dat" | "giong" | "khi-hau" | "tin" | "tin-cay";

export default function PlotDashboard({ lat, lon, pp, onTab }: {
  lat: number; lon: number; pp: Passport | null; onTab: (t: PlotTab) => void;
}) {
  const { t, lang } = useLang();
  const en = lang === "en";
  const nf = (x: number, d = 1) => x.toLocaleString(en ? "en-US" : "vi-VN", { maximumFractionDigits: d });
  const [saved, setSaved] = useState<string | null>(null);
  const [place, setPlace] = useState<string | null>(null);
  const [sim, setSim] = useState(false);

  useEffect(() => {                                       // tên thửa đã lưu (đăng nhập) — cách ≤ ~30 m coi là cùng thửa
    setSaved(null);
    if (!getToken()) return;
    let live = true;
    listPlots().then((ps) => {
      const p = ps.find((x) => Math.abs(x.lat - lat) < 3e-4 && Math.abs(x.lon - lon) < 3e-4);
      if (live && p) setSaved(p.name);
    }).catch(() => {});
    return () => { live = false; };
  }, [lat, lon]);

  useEffect(() => {
    setPlace(null);
    let live = true;
    placeAt(lat, lon).then((r) => { if (live && r.available && r.label) setPlace(r.label); }).catch(() => {});
    return () => { live = false; };
  }, [lat, lon]);

  const water = usePlotFact<WaterHistoryResult>("water", lat, lon);
  const clim = usePlotFact<Climate2050>("climate", lat, lon);
  const an = usePlotFact<Analogs>("analogs", lat, lon);
  const w = water?.state === "ok" ? water.data : undefined;
  const lvl = w?.available ? (w.plain?.level ?? (w.n_events ? "water" : "dry")) : undefined;
  const nShown = w ? (w.n_in ?? w.n_events) : 0;
  const tone = !w ? "load" : lvl === "water" ? (nShown >= 3 ? "bad" : "warn") : lvl === "dry" ? "ok" : lvl === "water_body" ? "info" : "muted";
  const verdict = w?.available ? (w.plain?.text ?? null) : null;
  const last = w && w.events.length ? w.events[w.events.length - 1].start : null;
  const a = an?.state === "ok" && an.data?.available ? an.data : undefined;
  const hot = clim?.state === "ok" ? clim.data?.indicators?.find((i) => i.id === "tx35") : undefined;
  const terr = pp?.available !== false ? pp?.terrain : undefined;
  const title = saved ?? place ?? t("Thửa đất", "Plot");

  return (
    <section className="ph" aria-label={t("Bảng điều khiển thửa", "Plot dashboard")}>
      <div className="ph-head">
        <h1>{title}</h1>
        <p className="ph-where">
          <MapPin size={14} aria-hidden="true" />
          {saved && place ? <>{place} · </> : null}
          <span className="ph-coord">{lat.toFixed(5)}, {lon.toFixed(5)}</span>
          {place && <small>{t(" · tên nơi gần nhất theo OpenStreetMap", " · nearest place name, OpenStreetMap")}</small>}
        </p>
        <p className={`ph-verdict tone-${tone}`} aria-live="polite">
          {verdict ?? (water?.state === "error" ? t("Chưa đọc được lịch sử nước radar — thử lại ở thẻ Nước.", "Couldn't read the radar water history — retry in the Water tab.")
                       : water?.state === "off" ? t("Lịch sử nước radar đang tắt trên máy chủ.", "Radar water history is off on the server.")
                       : t("Đang đọc ảnh radar của đúng thửa này từ 2017…", "Reading this exact plot's radar images since 2017…"))}
        </p>
      </div>

      <div className="ph-body">
        <div className="ph-mapcol">
          <PlotHeroMap lat={lat} lon={lon} overlay={a?.local ?? null} showOverlay={sim && !!a?.local}
                       label={t("Ảnh vệ tinh của thửa, khung đo radar 200 m", "Satellite view of the plot, 200 m radar frame")} />
          <div className="ph-maprow">
            <span className="ph-legend"><i className="ph-frame" aria-hidden="true" />{t("khung đo radar 200 × 200 m", "200 × 200 m radar frame")}</span>
            {a?.local ? (
              <button type="button" className={`ph-toggle${sim ? " on" : ""}`} aria-pressed={sim} onClick={() => setSim((v) => !v)}>
                <Layers size={14} aria-hidden="true" />{t("Vùng giống thửa (AlphaEarth)", "Areas like this plot (AlphaEarth)")}
              </button>
            ) : (
              <button type="button" className="ph-toggle" onClick={() => onTab("giong")}>
                <Layers size={14} aria-hidden="true" />{t("Tìm vùng giống thửa →", "Find areas like this plot →")}
              </button>
            )}
          </div>
        </div>

        <div className="ph-tiles">
          <button type="button" className={`qp-tile qp-big tone-${tone}`} onClick={() => onTab("nuoc")}>
            <span className="qp-ic"><Waves size={18} aria-hidden="true" /></span>
            <span className="qp-lab">{t("Nước phủ thửa — radar, đo thật", "Water on the plot — radar, measured")}</span>
            {w?.available ? (
              <>
                <span className="qp-num">{nShown}<small>{w.n_in != null ? t(" đợt trong mùa lũ", " in flood season") : t(" đợt", " events")}</small></span>
                <span className="qp-sub">
                  {t(`từ ${w.first.slice(0, 4)}`, `since ${w.first.slice(0, 4)}`)}
                  {w.n_out ? t(` · thêm ${w.n_out} đợt ngoài mùa`, ` · +${w.n_out} off-season`) : ""}
                  {last ? t(` · gần nhất ${dmy(last, false)}`, ` · latest ${dmy(last, true)}`) : ""}
                </span>
                <YearStrip r={w} />
                {w.annual && <AnnualIndex a={w.annual} />}
              </>
            ) : w ? <span className="qp-sub">{w.message ?? t("Không có ảnh radar cho điểm này.", "No radar imagery here.")}</span>
              : water?.state ? <span className="qp-sub">{t("Xem thẻ Nước.", "See the Water tab.")}</span>
              : <span className="tt-skel qp-skel" />}
          </button>

          <button type="button" className="qp-tile" onClick={() => onTab("giong")}>
            <span className="qp-ic"><ScanSearch size={18} aria-hidden="true" /></span>
            <span className="qp-lab">{t("Nơi giống thửa — AlphaEarth", "Places like this — AlphaEarth")}</span>
            {a?.indicator ? (
              <>
                <span className="qp-num">{a.indicator.water_seen}/{a.indicator.k}</span>
                <span className="qp-sub">{t("nơi giống nhất cả nước từng có nước phủ (radar)", "most similar places nationwide had water (radar)")}</span>
              </>
            ) : a ? <span className="qp-txt">{t(`${a.national.length} nơi giống nhất — xem danh sách →`, `${a.national.length} most similar places — see list →`)}</span>
              : <span className="qp-txt">{t("So với 1 098 điểm đã đo radar toàn quốc →", "Compare with 1,098 radar-measured points →")}</span>}
          </button>

          <button type="button" className="qp-tile" onClick={() => onTab("dat")}>
            <span className="qp-ic"><Mountain size={18} aria-hidden="true" /></span>
            <span className="qp-lab">{t("Địa hình — DEM Copernicus", "Terrain — Copernicus DEM")}</span>
            {terr ? (
              <>
                <span className="qp-num">{nf(terr.elevation_m)}<small> m</small></span>
                <span className="qp-sub">{t(`thấp hơn ${terr.lower_than_pct}% đất trong ${nf(terr.radius_km, 0)} km`,
                                            `lower than ${terr.lower_than_pct}% of land within ${nf(terr.radius_km, 0)} km`)}</span>
              </>
            ) : pp ? <span className="qp-sub">{t("Chưa có địa hình cho điểm này.", "No terrain for this point.")}</span>
              : <span className="tt-skel qp-skel" />}
          </button>

          <button type="button" className="qp-tile" onClick={() => onTab("khi-hau")}>
            <span className="qp-ic"><ThermometerSun size={18} aria-hidden="true" /></span>
            <span className="qp-lab">{t("Khí hậu 2041–2050 — 3 mô hình", "Climate 2041–2050 — 3 models")}</span>
            {hot ? (
              <>
                <span className="qp-num">{Math.round(hot.future)}<small>{t(" ngày ≥ 35 °C/năm", " days ≥ 35 °C/yr")}</small></span>
                <span className="qp-sub">{t(`nay ${Math.round(hot.base)} ngày`, `now ${Math.round(hot.base)} days`)}</span>
              </>
            ) : clim ? <span className="qp-sub">{t("Chưa có số khí hậu cho điểm này.", "No climate figures here.")}</span>
              : <span className="tt-skel qp-skel" />}
          </button>
        </div>
      </div>
    </section>
  );
}
