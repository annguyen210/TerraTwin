"use client";

/**
 * ẢNH ĐẦU TRANG — ảnh Sentinel-2 THẬT của một nơi có thật (23/12/2026). Các trang nhiều số (/kiem, /eudr, /danh-muc,
 * /mo-hinh) trước không có tấm ảnh nào. Không dùng ảnh AI hay ảnh kho: chú thích ghi nơi, ngày chụp, % mây của cảnh và
 * nguồn — đọc từ lib/page-images.json do ops/page_images.py ghi, không gõ tay.
 */
import meta from "@/lib/page-images.json";
import { useLang } from "@/lib/i18n";
import { dmy } from "@/lib/vnTime";

export type PageImageName = keyof typeof meta;

export default function PageImage({ name }: { name: PageImageName }) {
  const { t, lang } = useLang();
  const m = meta[name];
  const place = t(m.place_vi, m.place_en);
  const layer = m.layer === "ndvi" ? t("chỉ số NDVI: đỏ = đất trống, xanh = cây khoẻ", "NDVI: red = bare, green = healthy vegetation")
                                   : t("màu thật", "true colour");
  return (
    <figure className="pg-img">
      <img src={m.src} width={m.w} height={m.h} alt={t(`Ảnh vệ tinh Sentinel-2: ${place}`, `Sentinel-2 satellite image: ${place}`)}
           decoding="async" fetchPriority="low" />
      <figcaption>
        <b>{place}</b> · Sentinel-2 {dmy(m.date, lang === "en")} · {layer} · {t("mây cả cảnh", "scene cloud")} {m.cloud_scene_pct.toLocaleString(lang === "en" ? "en" : "vi")}%
        · Copernicus / Planetary Computer
      </figcaption>
    </figure>
  );
}
