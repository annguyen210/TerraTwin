"use client";

/**
 * /tap TRẦN (không token) — trước trả 404. Trang một chạm chỉ mở từ link trong tin cảnh báo (/tap/<token ký số>), nên
 * ở đây nói rõ vì sao không có câu hỏi và chỉ đường, thay vì trang "không có trang này".
 */
import Link from "next/link";
import { useLang } from "@/lib/i18n";

const wrap: React.CSSProperties = {
  minHeight: "72vh", display: "flex", flexDirection: "column",
  alignItems: "center", justifyContent: "center", textAlign: "center",
  padding: "40px 24px", gap: 14,
};

export default function TapIndex() {
  const { t } = useLang();
  return (
    <main style={wrap}>
      <Link href="/" style={{ fontWeight: 700, fontSize: 18, textDecoration: "none", color: "var(--pine, #1f5137)" }}>
        ◵ TerraTwin
      </Link>
      <h1 style={{ fontSize: 22, fontWeight: 700, margin: 0 }}>
        {t("Liên kết một chạm chưa đủ", "This one-tap link is incomplete")}
      </h1>
      <p style={{ maxWidth: 460, color: "var(--muted, #66716a)", margin: 0 }}>
        {t("Trang này chỉ mở từ đường link đầy đủ trong tin cảnh báo (Zalo, email) — link có kèm mã riêng của thửa. Hãy mở lại đúng tin đã nhận, hoặc về trang đầu để xem thửa của bạn.",
           "This page only opens from the full link in an alert message (Zalo, email), which carries the plot's own code. Open the message you received again, or go home to look up your plot.")}
      </p>
      <Link href="/" style={{
        marginTop: 6, padding: "10px 20px", borderRadius: 6, fontWeight: 600,
        background: "var(--accent, #1f5137)", color: "var(--on-accent, #fff)", textDecoration: "none",
      }}>
        {t("← Về trang đầu", "← Back home")}
      </Link>
    </main>
  );
}
