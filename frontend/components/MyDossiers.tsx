"use client";
/**
 * HỒ SƠ CỦA TÔI (4/12/2026) — mọi hồ sơ tài khoản đã phát hành, kèm số lượt NGƯỜI KHÁC đã kiểm (người mua, ngân hàng,
 * bên nhập khẩu, trợ lý AI). Khép vòng lan truyền: người bán quay lại thấy hồ sơ của mình được kiểm thật.
 * Trước đây phát hành xong mà mất link là không tìm lại được. API: GET /api/dossiers/mine.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { FileCheck2, Users } from "lucide-react";
import { getMyDossiers, type MyDossier } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function MyDossiers() {
  const { t } = useLang();
  const [items, setItems] = useState<MyDossier[] | null>(null);
  const [total, setTotal] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    getMyDossiers().then((r) => { setItems(r.items); setTotal(r.total_checks); }).catch((e) => setErr((e as Error).message));
  }, []);
  const kindLabel = (k: string) => k === "eudr_plot" ? t("Vườn EUDR", "EUDR plot") : k === "lot_certificate" ? t("Lô hàng", "Lot") : t("Thửa đất", "Land plot");
  const d = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");
  return (
    <section className="tk-card" id="ho-so">
      <h2><FileCheck2 size={18} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Hồ sơ của tôi", "My dossiers")}</h2>
      {err && <p className="bat-err">{err}</p>}
      {!items && !err && <div className="tt-skel" style={{ height: 60 }} />}
      {items && items.length === 0 && (
        <p className="ws-hint">{t("Chưa phát hành hồ sơ nào. Mở một thửa → tab Hồ sơ → \"Phát hành hồ sơ đất\".",
                                  "No dossiers yet. Open a plot → Dossier tab → \"Issue land dossier\".")}</p>
      )}
      {items && items.length > 0 && (
        <>
          <p className="ws-hint">
            <Users size={14} strokeWidth={1.9} aria-hidden="true" className="ui-ic" />{" "}
            {t(`${items.length} hồ sơ · người khác đã kiểm tổng cộng ${total} lần (mỗi thiết bị tính 1 lần/ngày, không tính bạn).`,
               `${items.length} dossiers · checked by others ${total} times in total (each device once a day, you excluded).`)}
          </p>
          <div className="bat-table-wrap">
            <table className="bat-table">
              <thead><tr><th>{t("Hồ sơ", "Dossier")}</th><th>{t("Loại", "Type")}</th><th>{t("Phát hành", "Issued")}</th><th className="num">{t("Người khác kiểm", "Checked by others")}</th></tr></thead>
              <tbody>
                {items.map((x) => (
                  <tr key={x.id}>
                    <td><Link prefetch={false} href={`/h/${x.id}`}>{x.title}</Link><small>#{x.seq} · {x.id}</small></td>
                    <td>{kindLabel(x.kind)}</td>
                    <td className="num">{d(x.issued_at)}</td>
                    <td className="num">{x.checks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
