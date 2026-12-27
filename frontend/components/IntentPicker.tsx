"use client";
/**
 * v1.53.0 — "BẠN CẦN GÌ HÔM NAY?" Năm ý định thay cho ba nút tab nhỏ. Chọn một ý định rồi tìm / chạm thửa MỘT lần → vào thẳng
 * đúng luồng: Mua đất → phiếu kiểm tin rao · Đi xem đất → /di-xem · Canh đất từ xa → tab canh đất · Làm nông → kế hoạch thửa
 * (việc đồng, bản tin) · Sau lũ → /thiet-hai. Mỗi thẻ nói người dùng NHẬN được gì, không nói tên tính năng.
 */
import { CloudRain, Footprints, Satellite, ShieldCheck, Sprout } from "lucide-react";
import { useLang } from "@/lib/i18n";

export type Intent = "buy" | "visit" | "watch" | "farm" | "flood";

const ITEMS: { id: Intent; icon: typeof ShieldCheck; tone: string; vi: [string, string]; en: [string, string] }[] = [
  { id: "buy", icon: ShieldCheck, tone: "accent", vi: ["Mua đất", "Phiếu kiểm tin rao: cờ đỏ, giá để trả, câu phải hỏi"], en: ["Buying land", "Listing check card: red flags, price to offer, questions"] },
  { id: "visit", icon: Footprints, tone: "water", vi: ["Đi xem đất", "Mũi tên GPS tới đúng thửa, hướng nắng, nhật ký ảnh"], en: ["Site visit", "GPS arrow to the plot, sun path, photo journal"] },
  { id: "watch", icon: Satellite, tone: "ok", vi: ["Canh đất từ xa", "Báo khi có xây dựng, chặt cây, san lấp, ngập"], en: ["Watch my land", "Alerts on construction, clearing, filling, flooding"] },
  { id: "farm", icon: Sprout, tone: "gold", vi: ["Làm nông", "Việc đồng 7 ngày, bản tin sáng, mặn – hạn – lũ"], en: ["Farming", "7-day field work, morning brief, salinity – drought – flood"] },
  { id: "flood", icon: CloudRain, tone: "bad", vi: ["Sau lũ", "Hồ sơ thiệt hại ký số để xin hỗ trợ, đòi bảo hiểm"], en: ["After a flood", "Signed damage report for aid and insurance claims"] },
];

export default function IntentPicker({ value, onChange }: { value: Intent; onChange: (v: Intent) => void }) {
  const { t, lang } = useLang();
  const en = lang === "en";
  return (
    <div className="ip" role="radiogroup" aria-label={t("Bạn cần gì hôm nay?", "What do you need today?")}>
      <p className="ip-q">{t("Bạn cần gì hôm nay?", "What do you need today?")}</p>
      <div className="ip-grid">
        {ITEMS.map((it, i) => {
          const I = it.icon, on = value === it.id, [title, sub] = en ? it.en : it.vi;
          return (
            <button key={it.id} type="button" role="radio" aria-checked={on} className={`ip-card ip-${it.tone}${on ? " on" : ""}`}
                    style={{ ["--i" as string]: i }} onClick={() => onChange(it.id)}>
              <span className="ip-ic" aria-hidden="true"><I size={20} strokeWidth={2} /></span>
              <span className="ip-txt"><b>{title}</b><small>{sub}</small></span>
              <span className="ip-check" aria-hidden="true" />
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** Dòng "bạn nhận được gì" của ý định đang chọn — hiện đầy đủ dưới lưới thẻ (thẻ trong ô hẹp chỉ có tên). */
export function intentSub(v: Intent, en: boolean): string {
  const it = ITEMS.find((x) => x.id === v)!;
  return (en ? it.en : it.vi)[1];
}

/** Câu gợi ý cho ô tìm theo ý định đang chọn. */
export function intentHint(v: Intent, en: boolean): string {
  const m: Record<Intent, [string, string]> = {
    buy: ["Dán tin rao, link bản đồ hoặc gõ tên xã của mảnh đất định mua", "Paste the listing, a map link or the commune of the land you plan to buy"],
    visit: ["Gõ tên xã hoặc dán toạ độ mảnh đất sắp đi xem", "Type the commune or paste the coordinates of the plot you will visit"],
    watch: ["Tìm mảnh đất của bạn để TerraTwin canh hộ", "Find your plot so TerraTwin can watch it"],
    farm: ["Tìm ruộng / vườn của bạn", "Find your field / garden"],
    flood: ["Tìm thửa bị ngập để lập hồ sơ thiệt hại", "Find the flooded plot to build a damage report"],
  };
  return m[v][en ? 1 : 0];
}
