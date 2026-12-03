"use client";

/**
 * IN THẺ CHO CẢ BỘ HỒ SƠ (3/12/2026) — bộ đón hợp tác xã.
 *
 * Cán bộ HTX tải danh sách hộ (CSV) ở /eudr → "Cả lô" → phát hành hồ sơ cho từng vườn → mở trang này in MỘT LẦN thẻ A6 cho
 * mọi hộ: 4 thẻ trên một tờ A4, cắt theo đường kẻ rồi phát tận tay. Trước đây phải mở và in từng hồ sơ một.
 * Tải hồ sơ với self=1 (asOwner): cán bộ in thẻ cho hộ của mình không được tính là "bên khác kiểm".
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import A6Card from "@/components/A6Card";
import { eudrGetSet, getDossier, type Dossier } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const PARALLEL = 4;          // máy chủ miễn phí 0,1 CPU: không dội 100 yêu cầu cùng lúc

export default function SetCards() {
  const { t } = useLang();
  const [setId, setSetId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [cards, setCards] = useState<Dossier[]>([]);
  const [total, setTotal] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [failed, setFailed] = useState(0);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("set");
    setSetId(id);
    if (!id) return;
    let live = true;
    (async () => {
      try {
        const s = await eudrGetSet(id);
        if (!live) return;
        setTitle(s.title);
        const ids = s.plots.map((p) => s.results[String(p.index)]?.dossier_id).filter((x): x is string => !!x);
        setTotal(ids.length);
        const out: (Dossier | null)[] = new Array(ids.length).fill(null);
        let next = 0, bad = 0;
        await Promise.all(Array.from({ length: Math.min(PARALLEL, ids.length) }, async () => {
          while (live && next < ids.length) {
            const i = next++;
            try { out[i] = await getDossier(ids[i], null, true); } catch { bad++; }
            if (live) { setCards(out.filter((x): x is Dossier => !!x)); setFailed(bad); }
          }
        }));
      } catch (e) {
        if (live) setErr((e as Error).message);
      }
    })();
    return () => { live = false; };
  }, []);

  const done = cards.length + failed >= total && total > 0;
  return (
    <main className="a6-wrap a6-sheet-wrap">
      {/* 4 thẻ A6 trên một tờ A4 dọc — đúng một phần tư, cắt theo đường kẻ. */}
      <style>{"@page { size: A4 portrait; margin: 0; }"}</style>
      <div className="a6-tools a6-sheet-tools no-print">
        <Link prefetch={false} href="/eudr" className="doc-home">← {t("Về hồ sơ EUDR", "Back to EUDR")}</Link>
        <button className="doc-btn" onClick={() => window.print()} disabled={!done || cards.length === 0}>
          {t(`In ${cards.length} thẻ (4 thẻ / tờ A4)`, `Print ${cards.length} cards (4 per A4 sheet)`)}
        </button>
      </div>
      <div className="no-print a6-sheet-head">
        <h1>{title || t("Thẻ cho từng hộ", "Cards for each household")}</h1>
        {!setId && <p className="bat-err">{t("Thiếu mã bộ hồ sơ — mở trang này từ /eudr → Cả lô.", "Missing set ID — open this page from /eudr → Whole lot.")}</p>}
        {err && <p className="bat-err">{err}</p>}
        {setId && !err && total === 0 && <p className="doc-note">{t("Bộ này chưa có hồ sơ nào được phát hành.", "No dossiers issued in this set yet.")}</p>}
        {total > 0 && (
          <p className="doc-note">
            {done ? t(`Đủ ${cards.length}/${total} thẻ.`, `${cards.length}/${total} cards ready.`)
              : t(`Đang tải ${cards.length + failed}/${total} hồ sơ…`, `Loading ${cards.length + failed}/${total} dossiers…`)}
            {failed > 0 && t(` ${failed} hồ sơ không tải được — mở lại trang để thử lần nữa.`, ` ${failed} could not be loaded — reload to retry.`)}
            {" "}{t("In xong cắt theo đường kẻ, phát tận tay từng hộ. Thẻ không in họ tên chủ hộ.",
                   "After printing, cut along the lines and hand each household its card. Names are not printed.")}
          </p>
        )}
      </div>
      <div className="a6-sheet">
        {cards.map((d) => <A6Card key={d.id} d={d} />)}
      </div>
    </main>
  );
}
