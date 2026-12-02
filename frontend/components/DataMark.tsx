/**
 * Ký hiệu NGUỒN SỐ LIỆU dùng chung (2/12/2026, hệ thiết kế v7 — thay emoji 🛰️ / 🧪 / ⏳):
 *   real  = đo thật từ vệ tinh / trạm (biểu tượng vệ tinh)
 *   est   = ước lượng vật lý có tham số giải thích được, chờ hiệu chỉnh thực địa (bình thí nghiệm)
 *   wait  = chưa đưa con số (chờ ảnh, hoặc ngoài phạm vi vùng) (đồng hồ cát)
 * Có nhãn cho trình đọc màn hình; màu theo biến của giao diện đang dùng.
 */
import { FlaskConical, Hourglass, Satellite } from "lucide-react";
import { useLang } from "@/lib/i18n";

export type DataKind = "real" | "est" | "wait";

const META: Record<DataKind, { Icon: typeof Satellite; vi: string; en: string; color: string }> = {
  real: { Icon: Satellite, vi: "Dữ liệu thật", en: "Real data", color: "var(--water)" },
  est: { Icon: FlaskConical, vi: "Ước lượng vật lý", en: "Physical estimate", color: "var(--warn)" },
  wait: { Icon: Hourglass, vi: "Chưa đưa số", en: "No number yet", color: "var(--dim)" },
};

export default function DataMark({ kind, label = false, size = 14 }: { kind: DataKind; label?: boolean; size?: number }) {
  const { t } = useLang();
  const m = META[kind];
  const text = t(m.vi, m.en);
  return (
    <span className="dmark" style={{ color: m.color }} title={text}>
      <m.Icon size={size} strokeWidth={1.9} aria-hidden={label ? "true" : undefined} aria-label={label ? undefined : text} role={label ? undefined : "img"} />
      {label && <span>{text}</span>}
    </span>
  );
}
