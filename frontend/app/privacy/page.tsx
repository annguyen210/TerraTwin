"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import Link from "next/link";
import { getHealth } from "@/lib/api";
import { useLang } from "@/lib/i18n";

const LLM_NAME: Record<string, string> = { anthropic: "Anthropic (Claude)", gemini: "Google (Gemini)", openai: "OpenAI-compatible" };

export default function PrivacyPage() {
  const { t } = useLang();
  // Kiểm 18/11/2026 (chuẩn bị bật LLM): nói đúng tên nhà cung cấp ĐANG được cấu hình trên máy chủ, không ghi cứng.
  const [llm, setLlm] = useState<{ available: boolean; provider: string | null; vendor?: string | null; vision?: boolean; asr?: boolean } | null>(null);
  useEffect(() => { getHealth().then((h) => setLlm(h.llm ?? null)).catch(() => setLlm(null)); }, []);
  // 20/11/2026: máy chủ trả tên nhà cung cấp thật (vd "Groq") — trước chỉ ghi "OpenAI-compatible".
  const who = llm?.available && llm.provider ? (llm.vendor || LLM_NAME[llm.provider] || llm.provider) : null;
  return (
    <AppShell>

      <main className="doc-body">
        <h1>{t("Chính sách quyền riêng tư", "Privacy Policy")}</h1>
        <p className="doc-note">
          {t("Soạn theo Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15 (hiệu lực 01/01/2026) và Nghị định 356/2025/NĐ-CP hướng dẫn. BẢN NHÁP — chờ luật sư duyệt trước khi phát hành thương mại chính thức. Cập nhật lần cuối: 8/12/2026.",
             "Drafted under Vietnam's Personal Data Protection Law No. 91/2025/QH15 (in force 1 January 2026) and guiding Decree 356/2025/ND-CP. DRAFT — pending legal review before a formal commercial release. Last updated: 8 December 2026.")}
        </p>

        <h2>{t("Dữ liệu chúng tôi lưu", "Data we store")}</h2>
        <ul>
          <li>{t("Tài khoản: email, tên bạn đặt và mật khẩu (đã băm Argon2id — chúng tôi KHÔNG thấy mật khẩu gốc). Đăng nhập bằng vân tay / khuôn mặt (passkey): chỉ lưu KHOÁ CÔNG KHAI, dấu vân tay hay khuôn mặt không rời máy bạn. Đăng nhập bằng Google: Google gửi cho chúng tôi email và tên của bạn — chúng tôi không nhận mật khẩu Google.",
                 "Account: email, the name you give and password (Argon2id-hashed — we never see the raw password). Fingerprint / face sign-in (passkey): only the PUBLIC KEY is stored; your fingerprint or face never leaves your device. Sign in with Google: Google sends us your email and name — we never receive your Google password.")}</li>
          <li>{t("Thửa đất bạn lưu: toạ độ GPS, diện tích, tên bạn đặt.",
                 "Plots you save: GPS coordinates, area, the name you give.")}</li>
          <li>{t("Quan sát thực địa bạn gửi (vd 'ruộng có ngập'): dùng để hiệu chỉnh ngưỡng cảnh báo.",
                 "Field observations you submit (e.g. 'the field flooded'): used to calibrate alert thresholds.")}</li>
          <li>{t("Kênh nhận cảnh báo bạn cấu hình: email, Zalo, Telegram, ntfy, webhook, và SỐ ĐIỆN THOẠI nếu bạn bật cảnh báo SMS (số chỉ dùng sau khi bạn nhập đúng mã xác minh gửi tới chính số đó; mã chỉ lưu dạng băm trong 10 phút).",
                 "Alert channels you configure: email, Zalo, Telegram, ntfy, webhook, and your PHONE NUMBER if you turn on SMS alerts (used only after you enter the verification code sent to that number; the code is stored hashed for 10 minutes).")}</li>
          <li>{t("Phiếu góp ý thí điểm (/thi-diem): vai trò, điểm đánh giá, số phút, góp ý và huyện/tỉnh nếu bạn ghi. Không lưu địa chỉ IP, không bắt buộc tên. Số điện thoại hoặc email chỉ được lưu khi bạn đánh dấu đồng ý cho liên hệ lại; chỉ quản trị viên xem được.",
                 "Pilot feedback (/thi-diem): role, ratings, minutes, comment and district if given. No IP address stored, no name required. Phone or email is stored only if you tick consent to be contacted; only administrators can see it.")}</li>
          <li>{t("Đợt thí điểm: nếu bạn mở link mời có mã đợt (vd ?dot=HTX-…), mã đợt được lưu trên máy bạn và gắn vào tài khoản cùng phiếu góp ý, để đếm số liệu TỔNG của đợt (người tham gia, mức hài lòng, số phút tiết kiệm). Báo cáo đợt không có tên hay email.",
                 "Pilot cohorts: if you open an invite link with a cohort code (e.g. ?dot=HTX-…), the code is stored on your device and attached to your account and feedback, to count the cohort's TOTALS (participants, satisfaction, minutes saved). Cohort reports contain no names or emails.")}</li>
        </ul>

        <h2>{t("Hồ sơ vườn EUDR, giấy tờ đất và sổ minh bạch", "EUDR plot dossiers, land documents and the transparency log")}</h2>
        <ul>
          <li>{t("Hồ sơ vườn chứa RANH THỬA (toạ độ) và kết quả sàng lọc. Ai có mã hồ sơ hoặc quét QR đều xem được — đó là mục đích của hồ sơ (người mua tự kiểm). Chỉ chia sẻ mã/QR với người bạn muốn.",
                 "A plot dossier contains the BOUNDARY (coordinates) and the screening result. Anyone with the dossier ID or QR can view it — that's its purpose (buyers verify it themselves). Share the ID/QR only with whom you choose.")}</li>
          <li>{t("Họ tên chủ hộ và tên trên sổ đỏ mặc định KHÔNG công khai: nội dung đã ký chỉ chứa mã băm có muối. Muối và tên thật (\"phần riêng\") chỉ nằm trong đường link đầy đủ bạn giữ, và trong tài khoản của người phát hành nếu đã đăng nhập.",
                 "The producer's name and the name on the land certificate are NOT public by default: signed content holds only a salted hash. The salt and real name (the \"private part\") live only in the full link you keep, and in the issuer's account if signed in.")}</li>
          <li>{t("Ảnh sổ đỏ KHÔNG được lưu: chỉ lưu các trường đã đọc và mã SHA-256 của ảnh. Khi dùng AI đọc ảnh, ảnh được gửi tới nhà cung cấp mô hình đã cấu hình để trích trường, rồi bỏ đi.",
                 "Land certificate photos are NOT stored: only the extracted fields and the photo's SHA-256. When AI reading is used, the photo is sent to the configured model provider to extract fields, then discarded.")}</li>
          <li>{t("Ảnh thực địa: chỉ lưu ảnh thu nhỏ đã XOÁ EXIF (toạ độ, máy ảnh) cùng mã băm của ảnh gốc.",
                 "Field photos: only an EXIF-STRIPPED thumbnail (no coordinates, no camera data) plus the original's hash are stored.")}</li>
          <li>{t("Sổ minh bạch công khai chỉ chứa mã băm, chữ ký và thời điểm — không có nội dung, toạ độ hay tên.",
                 "The public transparency log holds only hashes, signatures and timestamps — no content, coordinates or names.")}</li>
          <li>{t("Lô hàng: danh sách nhà cung cấp chỉ doanh nghiệp tạo lô xem được; chứng thư lô công khai chỉ có gốc Merkle, tổng khối lượng, số vườn.",
                 "Lots: the supplier list is visible only to the company that built the lot; the public certificate shows only the Merkle root, total quantity and plot count.")}</li>
          <li>{t("HỒ SƠ ĐÃ PHÁT HÀNH LÀ BẤT BIẾN: không xoá hay sửa được khỏi sổ (xoá một hồ sơ là gãy cả chuỗi). Vì thế tên luôn ẩn mặc định. Xoá tài khoản sẽ xoá phần riêng (tên thật, muối), lô thửa, lô hàng nháp — hồ sơ chỉ còn mã băm, không dò ngược ra tên được.",
                 "ISSUED DOSSIERS ARE IMMUTABLE: they can't be deleted or edited from the log (removing one breaks the chain). That's why names are hidden by default. Deleting your account erases the private part (real names, salts), supplier sets and draft lots — dossiers keep only hashes that can't be reversed to a name.")}</li>
        </ul>

        <h2>{t("Chúng tôi KHÔNG làm gì", "What we do NOT do")}</h2>
        <ul>
          <li>{t("KHÔNG bán, cho thuê, hay chia sẻ dữ liệu cá nhân của bạn cho bên thứ ba.",
                 "We do NOT sell, rent, or share your personal data with third parties.")}</li>
          <li>{t("KHÔNG gửi dữ liệu của bạn cho bên nào ngoài các bên xử lý liệt kê ở mục \"Bên xử lý dữ liệu và nơi đặt máy chủ\" bên dưới — và mỗi bên chỉ nhận đúng phần cần cho việc đó.",
                 "We do NOT send your data to anyone other than the processors listed under \"Processors and server locations\" below — and each receives only what its job needs.")}</li>
          <li>{t("Quan sát dùng cho hiệu chỉnh được ẩn danh và làm tròn về ô lưới ~55 km — không lộ vị trí thửa.",
                 "Observations used for calibration are anonymized and rounded to a ~55 km grid cell — your plot location is never exposed.")}</li>
        </ul>

        <h2>{t("Nguồn dữ liệu bên ngoài", "External data sources")}</h2>
        <p>
          {t("Để phân tích một toạ độ hay ranh thửa, phần mềm gọi các dịch vụ công khai (Microsoft Planetary Computer, Open-Meteo, GloFAS, NASA POWER, OpenStreetMap). Chỉ toạ độ điểm được gửi đi để lấy dữ liệu thời tiết/ảnh — không kèm danh tính của bạn.",
             "To analyze a coordinate or boundary, the app calls public services (Microsoft Planetary Computer, Open-Meteo, GloFAS, NASA POWER, OpenStreetMap). Only the point coordinate is sent to fetch weather/imagery — never your identity.")}
        </p>
        <p>
          {who
            ? t(`Trợ lý LLM đang BẬT, nhà cung cấp: ${who}. Khi bạn hỏi trợ lý, dùng ô "nếu… thì sao", hay đọc câu chuyện của thửa, câu hỏi bạn gõ và số đo của thửa đang xem được gửi tới nhà cung cấp đó để soạn câu trả lời. KHÔNG gửi email, mật khẩu hay tên tài khoản. ${llm?.vision ? "Ảnh sổ đỏ chỉ được gửi khi bạn chủ động bấm đọc bằng AI (xem mục trên)." : "Đọc ảnh sổ đỏ bằng AI đang TẮT: ảnh sổ không được gửi tới nhà cung cấp này."}`,
                `The LLM assistant is ON, provider: ${who}. When you ask the assistant, use the "what if" box or read a plot's story, the question you type and the measurements of the plot in view are sent to that provider to write the answer. Your email, password and account name are NOT sent. ${llm?.vision ? "A land-certificate photo is sent only when you choose AI reading (see above)." : "AI reading of land-certificate photos is OFF: no certificate photo is sent to this provider."}`)
            : t("Trợ lý LLM đang TẮT: trợ lý trả lời theo luật viết sẵn trên máy chủ của TerraTwin, không gửi câu hỏi ra ngoài. Nếu sau này bật, trang này sẽ ghi tên nhà cung cấp, và chỉ câu hỏi bạn gõ cùng số đo của thửa được gửi đi — không gửi email, mật khẩu hay tên tài khoản. Trạng thái hiện tại xem ở ",
                "The LLM assistant is OFF: it answers with rules written on TerraTwin's own server and sends no question outside. If it is turned on later, this page will name the provider, and only the question you type plus the plot's measurements are sent — never your email, password or account name. Current status: ")}
          {!who && <Link href="/status">/status</Link>}{!who && "."}
        </p>
        {/* 2/12/2026: micro dự phòng (backend/app/services/asr.py) — âm thanh rời máy, phải nói rõ. */}
        <p>
          {who && llm?.asr
            ? t(`Nói bằng micro: trên Chrome, Edge, Safari, giọng nói được nhận NGAY TRONG TRÌNH DUYỆT, không gửi âm thanh đi đâu. Chỉ khi trình duyệt không tự nhận được (trình duyệt trong Zalo, Facebook, Messenger, Firefox), đoạn ghi âm bạn chủ động bấm (tối đa 20 giây) mới được gửi qua TerraTwin tới ${who} để chuyển thành chữ. TerraTwin không lưu âm thanh lẫn chữ; trang báo trước khi ghi.`,
                `Voice input: on Chrome, Edge and Safari speech is recognised INSIDE THE BROWSER and no audio leaves your device. Only when the browser can't do this (in-app browsers of Zalo, Facebook, Messenger; Firefox) is a clip you choose to record (20 s max) sent through TerraTwin to ${who} to be transcribed. TerraTwin stores neither the audio nor the text; the page tells you before recording.`)
            : t("Nói bằng micro: giọng nói được nhận ngay trong trình duyệt, không gửi âm thanh đi đâu; trình duyệt không hỗ trợ thì nút micro ẩn đi.",
                "Voice input: speech is recognised inside the browser and no audio leaves your device; browsers without support simply hide the mic button.")}
        </p>

        {/* 8/12/2026 — liệt kê ĐỦ bên xử lý dữ liệu và nơi đặt máy chủ (trước chỉ nêu nguồn dữ liệu công khai + LLM). */}
        <h2>{t("Bên xử lý dữ liệu và nơi đặt máy chủ", "Processors and server locations")}</h2>
        <ul>
          <li>{t("Render — máy chủ ứng dụng (vùng Oregon, Hoa Kỳ): mọi yêu cầu tới TerraTwin đi qua đây để xử lý.",
                 "Render — application server (Oregon region, United States): every request to TerraTwin is processed here.")}</li>
          <li>{t("Neon — cơ sở dữ liệu PostgreSQL (máy chủ ở nước ngoài): nơi lưu dữ liệu ở mục \"Dữ liệu chúng tôi lưu\", kèm bản sao lưu mã hoá.",
                 "Neon — PostgreSQL database (servers abroad): stores the data under \"Data we store\", plus encrypted backups.")}</li>
          <li>{t("Vercel — trang web (mạng phân phối toàn cầu): phục vụ giao diện; giữ tạm phần CÔNG KHAI của hồ sơ đã phát hành để người quét QR thấy ngay.",
                 "Vercel — website (global delivery network): serves the interface; caches the PUBLIC part of issued dossiers so a QR scan shows at once.")}</li>
          <li>{t("Brevo — gửi email: địa chỉ email và nội dung thư (xác thực email, đặt lại mật khẩu, cảnh báo nếu bạn chọn kênh email).",
                 "Brevo — email delivery: your email address and the message (verification, password reset, alerts if you choose the email channel).")}</li>
          <li>{t("Cổng SMS — chỉ khi bạn bật kênh SMS: eSMS.vn, hoặc SMS Gateway for Android (máy chủ api.sms-gate.app chuyển tin tới điện thoại làm trạm gửi của TerraTwin). Nhận: số điện thoại và nội dung tin.",
                 "SMS gateway — only if you turn on SMS: eSMS.vn, or SMS Gateway for Android (server api.sms-gate.app relays the message to TerraTwin's sending phone). Receives: the phone number and message text.")}</li>
          <li>{t("Google — chỉ khi bạn chọn \"Tiếp tục với Google\": Google xác nhận danh tính rồi gửi email và tên cho TerraTwin.",
                 "Google — only if you choose \"Continue with Google\": Google confirms your identity and sends your email and name to TerraTwin.")}</li>
          <li>{t("ntfy.sh, Telegram, Zalo, webhook — chỉ kênh bạn tự cài: nội dung cảnh báo gửi tới đúng địa chỉ bạn nhập.",
                 "ntfy.sh, Telegram, Zalo, webhook — only channels you set up: the alert text, sent to the address you entered.")}</li>
          <li>{t("GitHub và OpenTimestamps (neo vào Bitcoin): chỉ gốc của sổ minh bạch — một mã băm mỗi ngày, không có dữ liệu cá nhân.",
                 "GitHub and OpenTimestamps (anchored to Bitcoin): only the transparency log root — one hash a day, no personal data.")}</li>
          <li>{t("Nhà cung cấp mô hình ngôn ngữ và các nguồn dữ liệu công khai: xem mục \"Nguồn dữ liệu bên ngoài\" ở trên.",
                 "Language-model provider and public data sources: see \"External data sources\" above.")}</li>
        </ul>
        <p className="doc-note">{t("Phần lớn máy chủ đặt ngoài Việt Nam. Theo Luật 91/2025/QH15, chuyển dữ liệu cá nhân ra nước ngoài cần hồ sơ đánh giá tác động (trừ trường hợp luật miễn) — TerraTwin hoàn tất việc này cùng luật sư trước khi phát hành thương mại.",
                                   "Most servers are outside Vietnam. Under Law 91/2025/QH15, transferring personal data abroad requires a transfer impact assessment (unless exempted) — TerraTwin will complete this with counsel before a commercial release.")}</p>

        <h2>{t("Đồng ý theo mục đích", "Purpose-separated consent")}</h2>
        <p>
          {t("Trong Khu làm việc, bạn bật/tắt riêng ba mục đích: nhận cảnh báo, góp quan sát (được hỏi một-chạm), và phục vụ nghiên cứu (dữ liệu ẩn danh cải thiện mô hình chung — mặc định TẮT, bạn chủ động bật). Tắt một mục đích không ảnh hưởng hai mục còn lại.",
             "In the Workspace, you toggle three purposes independently: receiving alerts, contributing observations (one-tap prompts), and research use (anonymized data to improve the shared model — OFF by default, opt-in only). Turning one off does not affect the others.")}
        </p>

        <h2>{t("Thời gian lưu trữ", "Retention")}</h2>
        <p>
          {t("Dữ liệu tài khoản/thửa/quan sát/cảnh báo được giữ trong lúc tài khoản còn hoạt động. Xoá tài khoản xoá NGAY khỏi ứng dụng đang chạy. Vì hệ thống có sao lưu mã hoá định kỳ để chống mất dữ liệu do sự cố, một bản sao có thể còn tồn tại thêm tối đa 7 ngày (sao lưu hằng ngày) hoặc 4 tuần (sao lưu hằng tuần) trước khi tự động bị ghi đè/hết hạn.",
             "Account/plot/observation/alert data is kept while the account is active. Deleting your account removes it from the running app IMMEDIATELY. Because the system keeps encrypted periodic backups to protect against data loss, a copy may persist for up to 7 days (daily backups) or 4 weeks (weekly backups) before being automatically overwritten/expired.")}
        </p>

        <h2>{t("Quyền của bạn theo Luật 91/2025/QH15 — và cách thực hiện ngay trong ứng dụng", "Your rights under Law 91/2025/QH15 — and how to exercise them in the app")}</h2>
        <ul>
          <li>{t("Được biết: trang này liệt kê đủ loại dữ liệu, mục đích, nơi gửi đi và thời hạn lưu.",
                 "To be informed: this page lists every data type, purpose, where it is sent and how long it is kept.")}</li>
          <li>{t("Đồng ý và rút lại đồng ý: ba công tắc mục đích trong Khu làm việc (cảnh báo, góp quan sát, nghiên cứu — mặc định TẮT). Rút lại không làm mất dữ liệu đã xử lý trước đó một cách hợp lệ.",
                 "To consent and withdraw consent: three purpose toggles in the Workspace (alerts, observations, research — OFF by default). Withdrawal does not undo processing lawfully done before.")}</li>
          <li>{t("Truy cập, sao chép: nút \"Tải toàn bộ dữ liệu của tôi (JSON)\" trong Khu làm việc trả mọi bảng thuộc tài khoản, gồm cả góp ý thí điểm và nhãn kiểm định.",
                 "To access and copy: the \"Download all my data (JSON)\" button in the Workspace returns every table tied to your account, including pilot feedback and validation labels.")}</li>
          <li>{t("Chỉnh sửa: sửa tên, ranh, ghi chú thửa trong Khu làm việc. Hồ sơ đã ký số không sửa được (sửa là gãy chữ ký) — phát hành hồ sơ mới thay thế.",
                 "To correct: edit names, boundaries and notes in the Workspace. A signed dossier cannot be edited (that would break the signature) — issue a new one instead.")}</li>
          <li>{t("Xoá: nút \"Xoá tài khoản\" xoá ngay phần riêng (tên thật, muối, thửa, lô nháp, góp ý của bạn). Hồ sơ đã phát hành chỉ còn mã băm trong sổ công khai — không dò ngược ra tên.",
                 "To erase: the \"Delete account\" button immediately removes your private data (real name, salts, plots, draft lots, your feedback). Issued dossiers keep only hashes in the public log — they cannot be traced back to your name.")}</li>
          <li>{t("Không mua bán dữ liệu cá nhân — điều luật cấm và TerraTwin không làm.",
                 "No buying or selling of personal data — prohibited by law and never done by TerraTwin.")}</li>
        </ul>
        <p>
          {t("Yêu cầu khác (khiếu nại, hỏi về xử lý dữ liệu): gửi qua phiếu góp ý tại /thi-diem và đánh dấu đồng ý liên hệ lại. Đầu mối bảo vệ dữ liệu chính thức sẽ được ghi tại đây khi TerraTwin có pháp nhân.",
             "Other requests (complaints, questions about processing): send them via the feedback form at /thi-diem with consent to be contacted. An official data-protection contact will be listed here once TerraTwin is a legal entity.")}
        </p>

        <footer className="doc-foot">
          <Link href="/about">{t("Giới thiệu", "About")}</Link>
          <span>·</span>
          <Link href="/terms">{t("Điều khoản", "Terms")}</Link>
          <span>·</span>
          <span>© {new Date().getFullYear()} TerraTwin</span>
        </footer>
      </main>
    </AppShell>
  );
}
