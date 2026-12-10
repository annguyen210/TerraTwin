"use client";

/**
 * SỐ LIỆU SỐNG TRÊN TRANG ĐẦU (12/12/2026) — phần phía sau đếm từ máy chủ đang chạy (/api/system/inventory, qua lớp lưu sẵn /c
 * nên hiện ngay cả lúc máy chủ ngủ). Không con số nào ghi tay; chưa tải được thì không hiện khối (không bày số giả).
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { getSystemInventory, type SystemInventory } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function LiveStats() {
  const { t, lang } = useLang();
  const [inv, setInv] = useState<SystemInventory | null>(null);
  useEffect(() => { getSystemInventory().then(setInv).catch(() => setInv(null)); }, []);
  if (!inv) return null;
  const n = (v: number | null | undefined) => (v == null ? "—" : v.toLocaleString(lang === "en" ? "en-GB" : "vi-VN"));
  const items = [
    { b: n(inv.radar.scenes_read), vi: "lượt máy chủ đã đọc cảnh radar Sentinel-1 (gồm cả lượt không ra số đo)", en: "Sentinel-1 radar scene reads (including reads with no valid pixels)" },
    { b: n(inv.api.endpoints), vi: "đường API cho ngân hàng, bảo hiểm, nhà phát triển", en: "API endpoints for banks, insurers, developers" },
    { b: n(inv.tests_backend), vi: "bài kiểm thử tự động chạy mỗi lần cập nhật", en: "automated tests run on every update" },
    { b: n(inv.records.flood_reports), vi: "bài báo ghi ngập trong sổ lũ công khai", en: "articles in the public flood log" },
  ];
  return (
    <section className="lp3-sec">
      <p className="eu-eyebrow">{t("Đang chạy lúc này", "Running right now")}</p>
      <h2 className="lp3-h2">{t("Phía sau mỗi câu trả lời — đếm từ máy chủ, không ghi tay", "Behind every answer — counted from the server, not typed")}</h2>
      <div className="lp3-stats">{items.map((x, i) => <div key={i}><b>{x.b}</b><span>{t(x.vi, x.en)}</span></div>)}</div>
      <p className="lp3-note"><Link href="/he-thong">{t("Xem trung tâm hệ thống: mô hình AI, nguồn dữ liệu, vận hành →", "See the system centre: AI models, data sources, operations →")}</Link>
        {" · "}<Link href="/ban-do-lu">{t("Bản đồ sổ lũ →", "Flood log map →")}</Link></p>
    </section>
  );
}
