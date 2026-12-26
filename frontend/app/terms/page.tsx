"use client";

import AppShell from "@/components/AppShell";
import Link from "next/link";
import { useLang } from "@/lib/i18n";

export default function TermsPage() {
  const { t } = useLang();
  return (
    <AppShell>

      <main className="doc-body">
        <h1>{t("Điều khoản sử dụng", "Terms of Use")}</h1>
        <p className="doc-note">
          {t("BẢN NHÁP cho giai đoạn thử nghiệm — chờ luật sư duyệt trước khi phát hành thương mại. Việc xử lý dữ liệu cá nhân theo Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15, chi tiết ở trang Quyền riêng tư.",
             "DRAFT for the trial phase — pending legal review before commercial release. Personal data is processed under Personal Data Protection Law No. 91/2025/QH15; details on the Privacy page.")}
        </p>

        <h2>{t("TerraTwin là công cụ HỖ TRỢ quyết định", "TerraTwin is a decision-SUPPORT tool")}</h2>
        <p>
          {t("Cảnh báo và dự báo dựa trên dữ liệu và mô hình thật, nhưng thiên nhiên có bất định. TerraTwin cung cấp thông tin để bạn quyết định tốt hơn — KHÔNG thay thế phán đoán của bạn, cơ quan phòng chống thiên tai địa phương, hay chuyên gia. Trong tình huống khẩn cấp, luôn tuân theo hướng dẫn của chính quyền.",
             "Alerts and forecasts are based on real data and models, but nature is uncertain. TerraTwin provides information to help you decide better — it does NOT replace your judgment, local disaster authorities, or experts. In an emergency, always follow official guidance.")}
        </p>

        <h2>{t("Sàng lọc EUDR không phải chứng nhận", "EUDR screening is not certification")}</h2>
        <p>
          {t("Kết quả sàng lọc phá rừng là sàng lọc từ bản đồ và ảnh vệ tinh công khai theo quy tắc công khai — KHÔNG phải chứng nhận tuân thủ Quy định (EU) 2023/1115. TerraTwin không xác nhận quyền sử dụng đất hay tính hợp pháp của sản xuất; giấy tờ đất được đối chiếu, không được xác minh với văn phòng đăng ký đất đai. Tờ khai thẩm định (DDS) do TerraTwin sinh là BẢN NHÁP; người nộp tờ khai chịu trách nhiệm về nội dung. Khối lượng trong lô hàng do doanh nghiệp khai.",
             "Deforestation screening is screening from public satellite maps and imagery under a public rule — NOT certification of compliance with Regulation (EU) 2023/1115. TerraTwin does not confirm land rights or production legality; land documents are cross-checked, not verified with the land registry. The due diligence statement (DDS) TerraTwin produces is a DRAFT; the filer is responsible for its content. Lot quantities are declared by the operator.")}
        </p>
        <h2>{t("Hồ sơ đã phát hành", "Issued dossiers")}</h2>
        <p>
          {t("Hồ sơ và chứng thư đã phát hành được ghi vào sổ chỉ-được-thêm và không thể xoá hay sửa. Nội dung là ảnh chụp tại thời điểm phát hành; kết quả giám sát sau phát hành được hiện kèm như dữ liệu sống. Bạn chịu trách nhiệm về ranh thửa và thông tin mình khai.",
             "Issued dossiers and certificates are written to an append-only log and cannot be deleted or edited. Content is a snapshot at issuance; post-issuance monitoring is shown alongside as live data. You are responsible for the boundary and information you declare.")}
        </p>
        <h2>{t("Cảnh báo thiên tai", "Disaster alerts")}</h2>
        <p>
          {t("Cảnh báo trong công cụ theo dõi thửa đất chỉ để tham khảo, không thay thế bản tin chính thức của Trung tâm Dự báo Khí tượng Thủy văn quốc gia (nchmf.gov.vn) và chỉ đạo của cơ quan phòng chống thiên tai địa phương.",
             "Alerts in the land tools are for reference only and do not replace official bulletins from Vietnam's national forecasting centre (nchmf.gov.vn) or local disaster-prevention authorities.")}
        </p>

        <h2>{t("Độ chính xác & trung thực", "Accuracy & honesty")}</h2>
        <p>
          {t("Chúng tôi gắn cờ rõ đo được / ước lượng / chưa đủ dữ liệu, và công bố sổ điểm tự chấm gồm cả tỉ lệ báo bừa lẫn số lần bỏ sót. Chúng tôi không đảm bảo mọi cảnh báo đều đúng, và cam kết không tô hồng số liệu.",
             "We clearly flag measured / estimated / insufficient data, and publish a self-scorecard including both the false-alarm rate and the miss count. We do not guarantee every alert is correct, and we commit to never gloss over the numbers.")}
        </p>

        {/* G24 (danh sách A–Z, 26/12/2026): ghi rõ TỪ TRƯỚC giới hạn trách nhiệm, chuyện bảo hiểm nghề nghiệp, cách khiếu nại. */}
        <h2>{t("Giới hạn trách nhiệm", "Limitation of liability")}</h2>
        <ul>
          <li>{t("TerraTwin không chịu trách nhiệm về quyết định mua, bán, vay, cho vay, bảo hiểm hay canh tác mà bạn đưa ra dựa trên kết quả trong phần mềm. Kết quả là số đo và ước lượng từ dữ liệu công khai, kèm mức tin cậy — không phải thẩm định giá, đo đạc địa chính hay ý kiến pháp lý.",
                 "TerraTwin is not liable for buying, selling, lending, borrowing, insurance or farming decisions you make based on its results. Results are measurements and estimates from public data with stated confidence — not a valuation, a cadastral survey or legal advice.")}</li>
          <li>{t("Câu \"không đủ dữ liệu\" nghĩa đúng như vậy — không có nghĩa là an toàn. Đất đô thị (radar không nhìn thấy nước giữa nhà cửa), tán cây dày và vùng thiếu ảnh là các giới hạn đã biết, luôn ghi ngay cạnh kết quả.",
                 "\"Insufficient data\" means exactly that — not \"safe\". Urban land (radar cannot see water between buildings), dense canopy and areas without imagery are known limits, always stated next to the result.")}</li>
          <li>{t("Khi dữ liệu nguồn (Copernicus, ESA, Open-Meteo, NASA…) chậm, lỗi hoặc ngừng, kết quả có thể chậm hoặc thiếu; phần mềm báo rõ nguồn nào đang hỏng thay vì đoán.",
                 "When upstream data (Copernicus, ESA, Open-Meteo, NASA…) is late, wrong or unavailable, results can be late or missing; the app says which source is failing instead of guessing.")}</li>
        </ul>

        <h2>{t("Bảo hiểm trách nhiệm nghề nghiệp", "Professional liability insurance")}</h2>
        <p>
          {t("Trong giai đoạn thử nghiệm, TerraTwin CHƯA mua bảo hiểm trách nhiệm nghề nghiệp. Trước khi thu tiền hay ký hợp đồng thương mại, điều khoản này sẽ được cập nhật (tên đơn vị bảo hiểm, hạn mức) và báo trước cho người dùng.",
             "During the trial phase TerraTwin does NOT yet carry professional liability insurance. Before charging or signing commercial contracts, this section will be updated (insurer, limit) and users notified in advance.")}
        </p>

        <h2>{t("Báo sai, khiếu nại và sửa sai", "Reporting errors, complaints and corrections")}</h2>
        <ol>
          <li>{t("Bấm \"Sai\" ngay dưới kết quả, hoặc gửi góp ý ở trang ", "Tap \"Wrong\" right under the result, or send feedback on the ")}
            <Link href="/dung-thu">{t("Dùng thử", "Trial")}</Link>
            {t(" — ghi toạ độ thửa, ngày, và điều bạn thấy ngoài thực tế.", " page — include the plot coordinates, the date and what you saw on the ground.")}</li>
          <li>{t("Mỗi báo sai được ghi lại và chấm vào sổ điểm tự đánh giá công khai (tỉ lệ báo nhầm, số lần bỏ sót) — kể cả khi bất lợi cho TerraTwin.",
                 "Every error report is logged and scored in the public self-assessment scorecard (false-alarm rate, misses) — including when it is unfavourable to TerraTwin.")}</li>
          <li>{t("Hồ sơ ký số đã phát hành không sửa được (sổ chỉ-được-thêm). Trang kiểm tra hồ sơ luôn hiện kèm kết quả giám sát MỚI NHẤT của thửa, nên khi dữ liệu sau này khác với lúc phát hành, người xem hồ sơ thấy được ngay. Chưa có cơ chế gắn bản đính chính vào một hồ sơ cụ thể — sẽ bổ sung trước khi phát hành thương mại.",
                 "Issued signed dossiers cannot be edited (append-only log). The dossier verification page always shows the plot's LATEST monitoring alongside, so if later data differs from issuance, viewers see it at once. There is no mechanism yet to attach a correction to a specific dossier — it will be added before commercial release.")}</li>
        </ol>

        <h2>{t("Tài khoản của bạn", "Your account")}</h2>
        <p>
          {t("Bạn chịu trách nhiệm giữ an toàn thông tin đăng nhập. Không dùng phần mềm để lạm dụng nguồn dữ liệu bên thứ ba (có giới hạn tần suất để bảo vệ các nguồn miễn phí).",
             "You are responsible for keeping your credentials safe. Do not use the app to abuse third-party data sources (rate limits protect the free upstreams).")}
        </p>

        <h2>{t("Gói cước", "Plans")}</h2>
        <p>
          {t("Bảng giá là ĐỀ XUẤT trong giai đoạn thử nghiệm — hiện chưa có cổng thanh toán và chưa thu tiền. Mọi thay đổi sẽ được thông báo trước.",
             "Pricing is PROPOSED during the trial phase — there is no payment gateway yet and no charges. Any changes will be announced in advance.")}
        </p>

        <footer className="doc-foot">
          <Link href="/about">{t("Giới thiệu", "About")}</Link>
          <span>·</span>
          <Link href="/privacy">{t("Quyền riêng tư", "Privacy")}</Link>
          <span>·</span>
          <span>© {new Date().getFullYear()} TerraTwin</span>
        </footer>
      </main>
    </AppShell>
  );
}
