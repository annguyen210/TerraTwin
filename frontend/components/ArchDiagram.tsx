"use client";

/**
 * SƠ ĐỒ KIẾN TRÚC (/he-thong, 23/12/2026) — ba cột Nguồn đo → Máy chủ → Người dùng. Chỉ ghi thành phần đang chạy thật
 * (đã đối chiếu mã: services/mpc.py, hazard.py Open-Meteo + MET Norway, anchor.py OpenTimestamps, render.yaml, Neon).
 * Không dùng SVG cố định cỡ: trên điện thoại 390 px chữ trong SVG co còn ~6 px — lưới CSS xếp dọc thì vẫn đọc được.
 */
import { Bot, Cloud, Database, FileSignature, Globe, Mountain, Radio, Satellite, Server, Trees } from "lucide-react";
import { useLang } from "@/lib/i18n";

export default function ArchDiagram({ endpoints, modules }: { endpoints?: string; modules?: string }) {
  const { t } = useLang();
  return (
    <div className="arch" role="group" aria-label={t("Sơ đồ kiến trúc TerraTwin", "TerraTwin architecture diagram")}>
      <section className="arch-col">
        <h3>{t("1 · Nguồn đo công khai", "1 · Open measured sources")}</h3>
        <div className="arch-box"><b><Satellite size={15} aria-hidden="true" /> Sentinel-1 · Sentinel-2</b>
          <small>{t("Radar xuyên mây từ 2017, ảnh quang học — qua Planetary Computer", "Cloud-piercing radar since 2017, optical imagery — via Planetary Computer")}</small></div>
        <div className="arch-box"><b><Cloud size={15} aria-hidden="true" /> {t("Mưa, gió, dự báo", "Rain, wind, forecast")}</b>
          <small>{t("Open-Meteo, ERA5; MET Norway dự phòng khi bị chặn", "Open-Meteo, ERA5; MET Norway as fallback when blocked")}</small></div>
        <div className="arch-box"><b><Mountain size={15} aria-hidden="true" /> {t("Độ cao, lớp phủ", "Elevation, land cover")}</b>
          <small>Copernicus DEM, ESA WorldCover</small></div>
        <div className="arch-box"><b><Trees size={15} aria-hidden="true" /> {t("Rừng 2020 (EUDR)", "2020 forest (EUDR)")}</b>
          <small>JRC GFC2020</small></div>
      </section>
      <span className="arch-arrow" aria-hidden="true">→</span>
      <section className="arch-col">
        <h3>{t("2 · Máy chủ TerraTwin", "2 · TerraTwin server")}</h3>
        <div className="arch-box core"><b><Server size={15} aria-hidden="true" /> FastAPI · Render</b>
          {/* Số đếm lúc mở trang; chưa về (máy chủ đang thức) thì bỏ con số chứ không in "—" */}
          <small>{modules && endpoints
            ? t(`${modules} mô-đun hiểm hoạ chạy song song, ${endpoints} đường API, hàng đợi việc bền`,
                `${modules} hazard modules in parallel, ${endpoints} API endpoints, durable job queue`)
            : t("Mô-đun hiểm hoạ chạy song song, API công khai, hàng đợi việc bền", "Hazard modules in parallel, public API, durable job queue")}</small></div>
        <div className="arch-box"><b><Database size={15} aria-hidden="true" /> PostgreSQL · Neon</b>
          <small>{t("Thửa, lịch sử nước, sổ hồ sơ, bộ nhớ đệm — sao lưu mỗi đêm, khôi phục thử tự động", "Plots, water histories, dossier log, cache — nightly backup, automatic restore drill")}</small></div>
        <div className="arch-box"><b><FileSignature size={15} aria-hidden="true" /> {t("Ký số + sổ Merkle", "Signing + Merkle log")}</b>
          <small>{t("Ed25519; đầu cây neo GitHub và Bitcoin (OpenTimestamps)", "Ed25519; tree heads anchored to GitHub and Bitcoin (OpenTimestamps)")}</small></div>
        <div className="arch-box"><b><Bot size={15} aria-hidden="true" /> {t("Trợ lý ngôn ngữ", "Language assistant")}</b>
          <small>{t("Chỉ diễn giải số đã đo; mô hình qua Groq", "Only explains measured figures; model via Groq")}</small></div>
      </section>
      <span className="arch-arrow" aria-hidden="true">→</span>
      <section className="arch-col">
        <h3>{t("3 · Người dùng", "3 · Users")}</h3>
        <div className="arch-box"><b><Globe size={15} aria-hidden="true" /> {t("Web · Next.js trên Vercel", "Web · Next.js on Vercel")}</b>
          <small>{t("Cài như ứng dụng, mở được khi mất sóng", "Installable, opens offline")}</small></div>
        <div className="arch-box"><b><Server size={15} aria-hidden="true" /> API · OGC · MCP</b>
          <small>{t("Cho nhà phát triển, QGIS/ArcGIS, trợ lý AI", "For developers, QGIS/ArcGIS, AI assistants")}</small></div>
        <div className="arch-box"><b><Radio size={15} aria-hidden="true" /> {t("Cảnh báo", "Alerts")}</b>
          <small>SMS · Zalo · Telegram · email</small></div>
      </section>
    </div>
  );
}
