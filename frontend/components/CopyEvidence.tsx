"use client";

/**
 * HAI TIN CÓ CHÉP NHAU KHÔNG? (v1.61.0, /so-sanh-tin) — đoạn trùng NGUYÊN VĂN giữa từng cặp tin và con số bị ĐỔI trong đoạn
 * chép (giá, diện tích…): chiêu cò đất đăng một bài cho nhiều mảnh. Máy chủ dùng mảng hậu tố + LCP (services/copy_evidence.py),
 * tính thuần trên chữ, không lưu. Số điện thoại / CCCD đổi chỉ báo "khác", không in ra.
 */
import { useEffect, useState } from "react";
import { Copy } from "lucide-react";
import { listingCopyCheck, type CopyCheck } from "@/lib/api";
import { useLang } from "@/lib/i18n";

type Pair = { a: string; b: string; r: CopyCheck | null; err: string | null };

export default function CopyEvidence({ items, run }: { items: { name: string; text: string }[]; run: number }) {
  const { t } = useLang();
  const [pairs, setPairs] = useState<Pair[]>([]);

  useEffect(() => {
    if (!run) return;
    let live = true;
    const ps: Pair[] = [];
    for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) ps.push({ a: items[i].name, b: items[j].name, r: null, err: null });
    setPairs(ps);
    ps.forEach((p, k) => {
      const A = items.find((x) => x.name === p.a)!, B = items.find((x) => x.name === p.b)!;
      listingCopyCheck(A.text, B.text)
        .then((r) => { if (live) setPairs((s) => s.map((x, n) => (n === k ? { ...x, r } : x))); })
        .catch((e) => { if (live) setPairs((s) => s.map((x, n) => (n === k ? { ...x, err: (e as Error).message } : x))); });
    });
    return () => { live = false; };
    // chỉ chạy lại khi người dùng bấm So sánh (run tăng); sửa chữ tin thì trang gỡ khối này (rà mã PR #155)
  }, [run]);

  if (!pairs.length) return null;
  return (
    <section className="cpy-box" aria-labelledby="cpy-h">
      <h2 id="cpy-h"><Copy size={20} aria-hidden="true" className="ui-ic" /> {t("Các tin có chép nhau không?", "Are the listings copies of each other?")}</h2>
      {pairs.map((p) => {
        const r = p.r;
        const share = r ? Math.round(100 * Math.max(r.share_a, r.share_b)) : 0;
        const nums = r ? r.passages.flatMap((x) => x.numbers) : [];
        return (
          <article key={`${p.a}${p.b}`} className={`cpy-pair${r?.copied ? " cpy-hit" : ""}`}>
            <header>
              <b>{t(`Tin ${p.a} ↔ Tin ${p.b}`, `Listing ${p.a} ↔ Listing ${p.b}`)}</b>
              {r && <span className="cpy-verdict">{r.copied
                ? t(`${share}% chữ trùng nguyên văn — dấu hiệu cùng một bài đăng lại`, `${share}% identical wording — signs of one ad reposted`)
                : r.passages.length ? t(`có ${r.passages.length} đoạn trùng ngắn (${share}%)`, `${r.passages.length} short shared passage(s) (${share}%)`)
                : t("không có đoạn trùng nguyên văn", "no identical passages")}</span>}
              {!r && !p.err && <span className="ws-hint">{t("Đang so…", "Comparing…")}</span>}
              {p.err && <span className="bat-err">{p.err}</span>}
            </header>
            {r && r.passages.length > 0 && <div className="cpy-meter" aria-hidden="true"><span style={{ width: `${share}%` }} /></div>}
            {r?.contact_changed && <p className="cpy-contact">{t("Số điện thoại / thông tin liên hệ của hai tin khác nhau (đã che, không hiện số).",
                                                                  "The two listings carry different phone / contact details (hidden, not shown).")}</p>}
            {nums.length > 0 && (
              <ul className="cpy-nums" aria-label={t("Con số bị đổi trong đoạn chép", "Numbers changed inside the copied text")}>
                {nums.map((n, k) => (
                  <li key={k}><small>{n.before || t("số", "number")}</small><b><s>{n.a}</s> → {n.b}</b></li>
                ))}
              </ul>
            )}
            {r && r.passages.length > 0 && (
              <details className="cpy-detail">
                <summary>{t(`Xem ${r.passages.length} đoạn trùng`, `Show ${r.passages.length} shared passage(s)`)}</summary>
                {r.passages.map((x, k) => <blockquote key={k}>“{x.a}”<small>{t(`${x.words} từ`, `${x.words} words`)}</small></blockquote>)}
              </details>
            )}
          </article>
        );
      })}
      <p className="eu-src">{t(`Đoạn trùng = từ ${pairs[0]?.r?.min_words ?? 6} từ liền nhau giống hệt (không tính dấu, mọi con số coi như nhau để bắt kiểu “chỉ đổi giá”); “đăng lại” khi đoạn trùng chiếm ≥ 50% một tin. Hai người bán khác nhau cũng có thể chép mẫu tin của nhau — đây là dấu hiệu để hỏi lại, không phải kết luận lừa đảo. Số điện thoại, giấy tờ được che trước khi so; chữ tin không được lưu.`,
                                 `Shared passage = ${pairs[0]?.r?.min_words ?? 6}+ identical consecutive words (accents ignored, all numbers treated alike to catch “only the price changed”); “reposted” when shared text is ≥ 50% of one ad. Different sellers can also copy a template — a reason to ask, not proof of fraud. Phone and ID numbers are hidden before comparing; listing text is not stored.`)}</p>
    </section>
  );
}
