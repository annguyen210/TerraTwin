"use client";

/**
 * HỎI ĐÚNG NƠI — PHIẾU CHUẨN BỊ ĐI HỎI VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI (v1.64.0, /so-do). Những thứ người mua sợ nhất mà KHÔNG ảnh vệ tinh
 * hay app nào ngoài nhà nước trả lời được: đất đang thế chấp, bị kê biên / ngăn chặn giao dịch, tranh chấp, nằm trong kế hoạch thu
 * hồi, vừa sang tay, hay sổ đã bị thu hồi (sổ giả). Chỉ Văn phòng đăng ký đất đai trả lời được — dữ liệu có sẵn thì trả TRONG NGÀY.
 * Khối này soạn sẵn thông tin thửa (từ sổ vừa đọc) + đúng các câu cần hỏi để người dùng điền vào phiếu yêu cầu cung cấp thông tin,
 * dữ liệu đất đai (Mẫu số 14, Phụ lục II Nghị định 151/2025/NĐ-CP, áp dụng từ 1/7/2025) — KHÔNG thay mẫu chính thức. In được.
 */
import { Building2, Printer } from "lucide-react";
import { useLang } from "@/lib/i18n";
import type { SoDoFields } from "@/lib/soDo";

export default function AskRegistry({ fields }: { fields: Partial<SoDoFields> | null }) {
  const { t } = useLang();
  const f = fields ?? {};
  const val = (v: unknown) => (v === null || v === undefined || v === "" ? "……………" : String(v));
  const Q: [string, string][] = [
    ["Người đứng tên hiện tại của thửa là ai — có đúng là người đang bán không?", "Who is the current registered holder — is it the person selling?"],
    ["Thửa có đang thế chấp (đăng ký biện pháp bảo đảm) ở ngân hàng / tổ chức nào không?", "Is the plot mortgaged (registered security interest) with any bank or lender?"],
    ["Có quyết định kê biên, ngăn chặn giao dịch hoặc đơn tranh chấp nào đang có hiệu lực không?", "Is there any seizure, transaction freeze or dispute currently in force?"],
    ["Thửa có nằm trong quy hoạch, kế hoạch sử dụng đất hằng năm phải thu hồi / chuyển mục đích không?", "Is the plot in a land-use plan or annual plan for acquisition / change of use?"],
    ["Lịch sử biến động gần đây: đã chuyển nhượng, tách thửa, đổi sổ lần nào chưa?", "Recent changes: transfers, subdivision, certificate re-issue?"],
    ["Giấy chứng nhận số phát hành trên có phải là sổ ĐANG CÓ HIỆU LỰC của thửa không (không bị thu hồi, không phải sổ giả)?", "Is the certificate with this serial the plot's CURRENTLY VALID one (not revoked, not forged)?"],
  ];
  return (
    <section className="ar-box" id="hoi-dung-noi" aria-labelledby="ar-h">
      <h2 id="ar-h"><Building2 size={20} aria-hidden="true" className="ui-ic" /> {t("Hỏi đúng nơi: thế chấp, kê biên, tranh chấp, quy hoạch", "Ask the right office: mortgage, seizure, dispute, planning")}</h2>
      <p className="ar-lede">{t("Ảnh vệ tinh hay bất kỳ app nào cũng KHÔNG biết đất có đang thế chấp, bị kê biên, tranh chấp, nằm trong kế hoạch thu hồi hay sổ đã bị thu hồi — chỉ Văn phòng đăng ký đất đai biết, và dữ liệu có sẵn thì trả trong ngày. Phiếu dưới đây điền sẵn thông tin thửa từ sổ bạn vừa đọc và đúng các câu phải hỏi. In ra mang theo, rồi chép vào phiếu yêu cầu chính thức tại quầy.",
                                 "No satellite or app knows whether the plot is mortgaged, seized, disputed, slated for acquisition, or the certificate revoked — only the Land Registration Office does, and data on file is given the same day. This sheet pre-fills the plot from the certificate you just read and lists exactly what to ask. Print it, then copy it onto the official request form at the counter.")}</p>
      <div className="ar-sheet">
        <p className="ar-title">{t("PHIẾU CHUẨN BỊ — HỎI VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI", "PREPARATION SHEET — LAND REGISTRATION OFFICE")}</p>
        <dl className="ar-dl">
          <dt>{t("Thửa đất số", "Parcel no.")}</dt><dd>{val(f.so_thua)}</dd>
          <dt>{t("Tờ bản đồ số", "Map sheet no.")}</dt><dd>{val(f.to_ban_do)}</dd>
          <dt>{t("Địa chỉ thửa", "Plot address")}</dt><dd>{val(f.dia_chi)}</dd>
          <dt>{t("Số phát hành giấy chứng nhận", "Certificate serial no.")}</dt><dd>{val(f.so_phat_hanh)}</dd>
          <dt>{t("Diện tích trên sổ", "Area on certificate")}</dt><dd>{f.dien_tich_m2 ? `${f.dien_tich_m2} m²` : "……………"}</dd>
        </dl>
        <p className="ar-sub">{t("Xin cung cấp thông tin để trả lời các câu sau:", "Please provide information answering:")}</p>
        <ol className="ar-q">{Q.map(([vi, en], i) => <li key={i}>{t(vi, en)}</li>)}</ol>
        <p className="ar-sub">{t("Cách nộp", "How to file")}</p>
        <ul className="ar-how">
          <li>{t("Điền phiếu yêu cầu cung cấp thông tin, dữ liệu đất đai — Mẫu số 14, Phụ lục II Nghị định 151/2025/NĐ-CP (áp dụng từ 1/7/2025; lấy mẫu trắng tại quầy). Phần nội dung yêu cầu: chép thông tin thửa và các câu trên.",
                 "Fill in the land information request form — Form No. 14, Annex II, Decree 151/2025/ND-CP (from 1/7/2025; blank forms at the counter). In the request section, copy the plot details and the questions above.")}</li>
          <li>{t("Nộp trực tiếp tại Văn phòng / Chi nhánh Văn phòng đăng ký đất đai nơi có đất, hoặc trực tuyến trên Cổng dịch vụ công quốc gia (thủ tục “Cung cấp thông tin, dữ liệu đất đai”). Mang căn cước công dân.",
                 "File in person at the Land Registration Office / branch where the land is, or online on the National Public Service Portal (procedure “Provision of land information and data”). Bring your citizen ID.")}</li>
          <li>{t("Thông tin có sẵn trong cơ sở dữ liệu đất đai thường được cung cấp ngay trong ngày; có thể mất phí khai thác theo quy định của tỉnh.",
                 "Data already in the land database is usually provided the same day; a provincial access fee may apply.")}</li>
          <li>{t("Sổ mẫu mới (từ 1/8/2024) có mã QR: quét bằng VNeID hoặc ứng dụng của Bộ để xem thông tin trong cơ sở dữ liệu quốc gia, rồi so với chữ in trên sổ.",
                 "New-format certificates (from 1/8/2024) have a QR code: scan it with VNeID or the Ministry's app to see the national database record, then compare with the printed text.")}</li>
        </ul>
        <p className="ar-note">{t("Phiếu chuẩn bị của TerraTwin — không phải mẫu đơn chính thức, không thay kết quả của Văn phòng đăng ký đất đai. Chưa có câu trả lời bằng văn bản thì chưa đặt cọc.",
                                  "TerraTwin preparation sheet — not an official form and not a substitute for the Land Registration Office's answer. No written answer, no deposit.")}</p>
      </div>
      <p className="gn-actions"><button type="button" className="bat-btn" onClick={() => {
        // chỉ in tờ phiếu (CSS body.print-ar trong v8.css), trả lại trang như cũ sau khi in
        document.body.classList.add("print-ar");
        const done = () => { document.body.classList.remove("print-ar"); window.removeEventListener("afterprint", done); };
        window.addEventListener("afterprint", done);
        window.print();
      }}><Printer size={15} aria-hidden="true" /> {t("In phiếu chuẩn bị", "Print the sheet")}</button></p>
    </section>
  );
}
