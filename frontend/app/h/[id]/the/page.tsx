"use client";

/**
 * THẺ VƯỜN A6 — bản giấy của Hồ sơ vườn, để nông hộ giữ và người mua quét.
 *
 * Vì sao cần bản giấy: thương lái và cán bộ HTX đến tận vườn, nhiều nơi không có sóng.
 * Thẻ in gọn khổ A6 (105×148 mm), QR to dẫn tới trang kiểm chứng; mã hồ sơ và dấu vân
 * tay khoá ký in rõ để đối chiếu tay. KHÔNG in họ tên chủ hộ — cùng mặc định ẩn danh
 * với hồ sơ số (tên chỉ lộ qua đường link đầy đủ do chính chủ hộ đưa).
 */
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import A6Card from "@/components/A6Card";
import { getDossier, type Dossier } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function PlotCard() {
  const params = useParams();
  const id = String(Array.isArray(params.id) ? params.id[0] : params.id ?? "");
  const { t } = useLang();
  const [d, setD] = useState<Dossier | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getDossier(id, null).then((x) => live && setD(x)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, [id]);

  if (err) return <main className="a6-wrap"><p className="bat-err">{err}</p></main>;
  if (!d) return <main className="a6-wrap"><div className="tt-skel" style={{ height: 420 }} /></main>;

  return (
    <main className="a6-wrap">
      {/* Chỉ trang này in khổ A6; rời trang là thẻ <style> biến mất cùng component. */}
      <style>{"@page { size: 105mm 148mm; margin: 0; }"}</style>
      <div className="a6-tools no-print">
        <Link prefetch={false} href={`/h/${id}`} className="doc-home">← {t("Về hồ sơ", "Back to dossier")}</Link>
        <button className="doc-btn" onClick={() => window.print()}>{t("In thẻ A6", "Print A6 card")}</button>
      </div>

      <A6Card d={d} />
    </main>
  );
}
