"use client";

/**
 * ĐỢT G7 (v1.32.0, 20/12/2026) — hai khối thêm vào kết quả kiểm tin rao.
 *
 * FieldsBlock — "Máy đọc tin thành thẻ": diện tích, mặt tiền, chiều sâu, đường trước đất, giá, hướng do mô hình CRF đọc
 * (backend services/listing_fields.py; chỉ trường đã ĐẠT ngưỡng đăng ký trước) + cảnh báo tin TỰ MÂU THUẪN (ngang × sâu ≠ diện tích).
 * AlternativesBlock — "Khu vực thay thế cùng tầm giá, ít thấy nước hơn" (backend services/alternatives.py, gợi ý theo nội dung).
 */
import Link from "next/link";
import { MapPinned, Megaphone, ScanText } from "lucide-react";
import type { Alternatives, ListingCheckResult, ListingFields } from "@/lib/api";
import { useLang } from "@/lib/i18n";

function show(k: string, v: number | string, en: boolean): string {
  if (typeof v === "string") return v;
  const nf = (x: number, d = 1) => x.toLocaleString(en ? "en-GB" : "vi-VN", { maximumFractionDigits: d });
  if (k === "PRICE") return v >= 1e9 ? `${nf(v / 1e9, 3)} ${en ? "billion VND" : "tỷ"}` : `${nf(v / 1e6, 0)} ${en ? "million VND" : "triệu"}`;
  if (k === "AREA") return `${nf(v)} m²`;
  return `${nf(v)} m`;
}

export function FieldsBlock({ f }: { f: ListingFields }) {
  const { t, lang } = useLang();
  const keys = Object.keys(f.fields);
  if (!keys.length && !f.checks.length) return null;
  return (
    <section className="pr lf" aria-labelledby="lf-h">
      <h3 id="lf-h"><ScanText size={18} aria-hidden /> {t("Máy đọc tin thành thẻ thông tin", "The listing, read into a fact card")}</h3>
      {keys.length > 0 && (
        <dl className="lf-grid">
          {keys.map((k) => (
            <div key={k}><dt>{f.fields[k].label}{f.fields[k].by === "rule" && <span className="lf-by">{t(" (luật)", " (rule)")}</span>}</dt>
              <dd>{show(k, f.fields[k].value, lang === "en")}</dd>
              <small title={t("Chỗ máy đọc trong tin", "Where it was read")}>“…{f.fields[k].said}…”</small></div>
          ))}
        </dl>
      )}
      {f.checks.map((c, i) => <p key={i} className="px-msg px-msg-warn" role="status">{c.text}</p>)}
      <p className="eu-src">{t("Đọc bằng mô hình CRF học từ 40.000 tin đất thật (nhãn lấy từ chính các cột có cấu trúc của tin, không gán tay), chỉ hiện trường đã đạt ngưỡng đăng ký trước — xem thẻ mô hình ở /mo-hinh.",
                               "Read by a CRF model trained on 40,000 real land listings (labels from the listings' own structured columns, not hand-labelled); only fields that passed a pre-registered threshold are shown — see the model card at /mo-hinh.")}</p>
    </section>
  );
}

/** "Độ nổ" của lời rao — phân tích cảm xúc theo từ điển (backend services/listing_hype.py), so với ~60.000 tin đất thật. */
export function HypeBlock({ h }: { h: NonNullable<ListingCheckResult["hype"]> }) {
  const { t } = useLang();
  const tone = h.level === "high" ? "bad" : h.level === "mid" ? "warn" : "ok";
  const extra = [h.bang ? t(`${h.bang} dấu chấm than`, `${h.bang} exclamation marks`) : "", h.caps ? t(`${h.caps} từ IN HOA`, `${h.caps} ALL-CAPS words`) : "",
                 h.emoji ? t(`${h.emoji} biểu tượng`, `${h.emoji} emoji`) : ""].filter(Boolean);
  return (
    <section className="pr hy" aria-labelledby="hy-h">
      <h3 id="hy-h"><Megaphone size={18} aria-hidden /> {t("Lời rao “nổ” tới đâu", "How hyped is the ad")}</h3>
      <p className={`px-msg px-msg-${tone}`} role="status">{h.message}</p>
      {(h.phrases.length > 0 || extra.length > 0) && (
        <p className="px-read">{t("Máy thấy: ", "Found: ")}{h.phrases.map((p, i) => <q key={i} className="pr-q">{p}</q>)}{extra.join(" · ")}</p>
      )}
      <p className="eu-src">{h.note}</p>
    </section>
  );
}

export function AlternativesBlock({ a }: { a: Alternatives }) {
  const { t } = useLang();
  if (!a.available || !a.items.length) return null;
  return (
    <section className="pr alt" aria-labelledby="alt-h">
      <h3 id="alt-h"><MapPinned size={18} aria-hidden /> {t("Khu vực thay thế cùng tầm giá, ít thấy nước hơn", "Nearby areas at a similar price, with less water seen")}</h3>
      {a.here && <p className="pr-sum">{a.here}</p>}
      <ul className="alt-list">
        {a.items.map((x) => (
          <li key={x.key}><span>{x.text}</span>{" "}
            <Link href={`/plot/${x.lat},${x.lon}`}>{t("Mở hồ sơ một thửa ở đó →", "Open a plot record there →")}</Link></li>
        ))}
      </ul>
      <p className="eu-src">{a.method} {a.note}</p>
    </section>
  );
}
