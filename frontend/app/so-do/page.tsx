"use client";
/**
 * v1.54.0 — /so-do: CHỤP SỔ ĐỎ. Mở từ phiếu kiểm tin rao (?dt=diện tích tin, ?tc=1 tin nói thổ cư, ?ha=diện tích ranh vẽ)
 * hoặc thẳng từ trang đầu. Mọi thứ chạy trên máy — trang này không gọi máy chủ TerraTwin.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { ScanText } from "lucide-react";
import AppShell from "@/components/AppShell";
import FeatureHero from "@/components/FeatureHero";
import AskRegistry from "@/components/AskRegistry";
import SoDoCoords from "@/components/SoDoCoords";
import SoDoScan from "@/components/SoDoScan";
import { useLang } from "@/lib/i18n";
import type { SoDoFields } from "@/lib/soDo";

export default function SoDoPage() {
  const { t } = useLang();
  const [fields, setFields] = useState<SoDoFields | null>(null);
  const [ctx, setCtx] = useState<{ dt: number | null; tc: boolean; m2: number | null; back: string | null; mau: boolean; key: string | null; lat: number | null; lon: number | null } | null>(null);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const num = (k: string) => { const v = parseFloat(q.get(k) ?? ""); return Number.isFinite(v) && v > 0 ? v : null; };
    const ha = num("ha");
    const lat = num("lat"), lon = num("lon");
    setCtx({ dt: num("dt"), tc: q.get("tc") === "1", m2: ha ? ha * 10_000 : null,
             back: lat && lon ? `/plot/${lat.toFixed(5)},${lon.toFixed(5)}` : null, mau: q.get("mau") === "1",
             key: lat && lon ? `${lat.toFixed(5)},${lon.toFixed(5)}` : null, lat, lon });
  }, []);

  return (
    <AppShell>
      <main className="pd-page sd-page">
        <FeatureHero tone="accent" icon={<ScanText />} eyebrow={t("Mua đất · kiểm giấy tờ", "Buying land · paperwork")}
          title={t("Chụp sổ đỏ, thấy ngay chỗ vênh", "Photograph the certificate, see what doesn't match")}
          lede={t("Máy đọc chữ trên sổ ngay trong điện thoại rồi đặt cạnh tin rao: bao nhiêu m² là đất ở thật, đất gì, còn hạn không, có thế chấp, người bán có phải người đứng tên. Ảnh không rời máy bạn.",
                  "Your phone reads the certificate and puts it next to the listing: how much is really residential, what land type, term left, mortgages, whether the seller is the named holder. The photo never leaves your device.")}
          steps={[
            { title: t("Chụp từng trang", "Shoot each page"), text: t("Lọc nền hồng, dấu đỏ rồi đọc chữ", "Pink background and stamps filtered") },
            { title: t("Kiểm từng ô", "Check each field"), text: t("Ô nào máy đọc chưa chắc được đánh dấu", "Uncertain fields are marked") },
            { title: t("Xem chỗ vênh", "See the gaps"), text: t("Với tin rao, ranh vẽ, người bán", "Against listing, boundary, seller") },
          ]} />
        {ctx?.back && <p className="ws-hint"><Link href={ctx.back}>← {t("Về thửa đang xem", "Back to the plot")}</Link></p>}
        {ctx && <SoDoScan listingAreaM2={ctx.dt} listingThoCu={ctx.tc} measuredAreaM2={ctx.m2} autoSample={ctx.mau} plotKey={ctx.key} onFields={setFields} />}
        {ctx && <SoDoCoords plotLat={ctx.lat} plotLon={ctx.lon} />}
        {ctx && <AskRegistry fields={fields} />}
      </main>
    </AppShell>
  );
}
