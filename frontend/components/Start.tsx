"use client";

/**
 * Màn hình đầu — hỏi "ruộng của bạn ở đâu" bằng tiếng người.
 *
 * VÌ SAO VIẾT LẠI. Trước đây mở app lên là một bản đồ trống, một dãy nút tên
 * "Nhóm A · Quang học", "Nhóm B · Radar & địa hình", và dòng hướng dẫn bảo bấm
 * một nút "Phân tích" KHÔNG TỒN TẠI. Người dùng phải đoán đúng ba bước mới thấy
 * được thứ gì, và nếu chọn nhầm mô-đun thì kết quả vô nghĩa. Phần mềm bắt người
 * ta học cấu trúc bên trong của nó trước khi cho họ bất kỳ giá trị nào.
 *
 * BA ĐƯỜNG VÀO, XẾP THEO ĐÚNG THỰC TẾ NGƯỜI DÙNG:
 *
 * ① ĐỊNH VỊ đứng đầu, không phải ô tìm kiếm. Người cần phần mềm này thường
 *    đang ĐỨNG NGAY TRÊN thửa đất của mình. Một chạm là xong, không phải gõ,
 *    không phải biết tên hành chính xã mình — thứ mà nhiều người thật sự không
 *    nhớ chính xác, nhất là sau các đợt sáp nhập đơn vị hành chính.
 *
 * ② GÕ TÊN là phụ, và có thể HỎNG. Nominatim là dịch vụ cộng đồng miễn phí và
 *    thực tế đã bị chặn khi thử từ máy phát triển. Vì vậy nó không bao giờ được
 *    làm đường vào duy nhất, và khi hỏng thì nói thẳng là đang hỏng rồi chỉ sang
 *    cách khác — chứ không để ô tìm kiếm im lặng không ra kết quả.
 *
 * ③ BẤM THẲNG BẢN ĐỒ luôn chạy được, không phụ thuộc gì cả.
 *
 * Danh sách chọn nhanh lấy đúng 16 toạ độ đã dùng để huấn luyện mô hình — đã
 * kiểm chứng là tải được dữ liệu thật. Cố ý KHÔNG dựng danh sách tỉnh/huyện
 * đầy đủ: bản đồ hành chính Việt Nam vừa thay đổi lớn, một danh sách sai còn
 * tệ hơn không có danh sách.
 */

import { useEffect, useRef, useState } from "react";
import { searchPlace, type PlaceHit } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { CirclePlay, LocateFixed, MapPin, Mic, Search, Square } from "lucide-react";
import { useVoice } from "@/lib/useVoice";
import { localAsk } from "@/lib/askLocal";
import { findCoordInText, inVietnam, isListingSite, looksLikeUrl, outsideMessage, parseCoord, parseMapLink } from "@/lib/geo";
import { saveListingDraft } from "@/lib/listingDraft";
import { parsePoints } from "@/lib/vn2000";
import AskAnswer from "@/components/AskAnswer";
import { askTerraTwin, type TerraAsk } from "@/lib/api";

// v1.65.0 — câu HỎI (không phải tên nơi / toạ độ / tin rao): có dấu "?", mở đầu bằng từ hỏi, hoặc kết bằng "không"
const Q_START = ["lam sao", "lam the nao", "co nen", "co phai", "bao nhieu", "the nao", "o dau", "tai sao", "vi sao", "can gi",
  "nen ", "khi nao", "co ", "dat nay", "thua nay", "mua dat", "kiem tra", "giup", "toi muon", "how", "what", "is ", "does ", "can i"];
function looksLikeQuestion(s: string): boolean {
  const f = s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
  if (f.length < 8) return false;
  return f.includes("?") || Q_START.some((w) => f.startsWith(w)) || ASKS_END.test(f);
}
const ASKS_END = / (khong|chua|gi|nao)$/;
// Câu HỎI RÕ (dấu "?" / kết bằng "không, chưa, gì, nào") — thắng cả khi trùng tên nơi ("Hà Nội có ngập không")
function clearlyQuestion(s: string): boolean {
  const f = s.toLowerCase().replace(/đ/g, "d").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[.!\s]+$/, "").trim();
  return f.includes("?") || ASKS_END.test(f);
}

// 16 điểm đã kiểm chứng — cùng bộ dùng để huấn luyện mô hình khí hậu.
// ĐẤT NÔNG NGHIỆP / ven đô, nơi radar đọc được (17/10/2026): trước đây 7/8 điểm là TRUNG TÂM thành phố (WorldCover xây
// dựng 63–99,8%) nên lịch sử nước đều "0 đợt" — radar không thấy ngập giữa nhà. Chọn bằng số đo WorldCover trong khung
// radar 200 m + lịch sử nước thật; ưu tiên điểm có đợt nước rơi vào mùa lũ, không phải lịch cho nước vào ruộng.
// Giữ backend/app/services/demo_plots.py và backend/app/warm.py khớp danh sách này.
const QUICK: { name: string; lat: number; lon: number; note: string; note_en: string }[] = [
  { name: "Bến Tre", lat: 10.07, lon: 106.57, note: "ruộng lúa, đồng bằng sông Cửu Long", note_en: "rice fields, Mekong Delta" },
  { name: "Cà Mau", lat: 9.18, lon: 105.09, note: "ruộng lúa–tôm, cực Nam ngập mặn", note_en: "rice–shrimp fields, saline south" },
  { name: "Trà Leng (Quảng Nam cũ), Đà Nẵng", lat: 15.33, lon: 108.05, note: "rừng núi dốc, từng sạt lở", note_en: "steep forested hills, past landslide" },
  { name: "Huế", lat: 16.52, lon: 107.59, note: "đồng lúa, mùa lũ tháng 10–1 (ERA5)", note_en: "rice fields, Oct–Jan flood season (ERA5)" },
  { name: "Phan Rang", lat: 11.56, lon: 108.93, note: "ruộng ở vùng khô hạn nhất nước", note_en: "fields in the driest region" },
  { name: "Buôn Ma Thuột", lat: 12.73, lon: 108.05, note: "vườn cà phê, cao nguyên bazan", note_en: "coffee farms, basalt highlands" },
  { name: "Hà Nội", lat: 21.12, lon: 105.89, note: "ruộng ven đô, đồng bằng Bắc Bộ", note_en: "peri-urban rice, Red River Delta" },
  { name: "Lai Châu", lat: 22.36, lon: 103.59, note: "nương ruộng núi cao Tây Bắc", note_en: "upland fields, high NW mountains" },
];

export default function Start({
  onPick,
  onStory,
  onListing,
  initialQuery,
}: {
  /** area = điểm giữa của một ĐỊA DANH (kết quả tìm kiếm / nơi có sẵn), chưa phải thửa của người dùng. */
  onPick: (lat: number, lon: number, label?: string, area?: boolean) => void;
  onStory?: () => void;
  /** Người dùng vừa dán NỘI DUNG TIN ĐĂNG (không phải địa danh) — trang đầu chuyển sẵn sang mở tab Kiểm chứng. */
  onListing?: () => void;
  /** Nội dung điền sẵn vào ô tìm (vd. tin rao gửi từ tiện ích trình duyệt qua #tin=…) — ô tự xử lý như khi người dùng dán. */
  initialQuery?: string;
}) {
  const { t, lang } = useLang();
  const [q, setQ] = useState(initialQuery ?? "");
  // Tin chuyển từ tiện ích (#tin=) coi là tin rao cho tới khi người dùng xoá trắng ô — kể cả sau khi sửa vài chữ (rà mã PR #137).
  const fromExt = useRef(!!initialQuery);
  const [hits, setHits] = useState<PlaceHit[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [soDo, setSoDo] = useState(false);
  const [ans, setAns] = useState<TerraAsk | null>(null);
  const [asking, setAsking] = useState(false);
  const [askErr, setAskErr] = useState<string | null>(null);
  const askGen = useRef(0);
  function clearAsk() { askGen.current++; setAns(null); setAskErr(null); setAsking(false); }
  // Câu hỏi CẦN ĐÚNG THỬA ("đất này có ngập không?") mà chưa có thửa → GIỮ câu hỏi; người dùng chọn đúng điểm (toạ độ, link bản đồ,
  // vị trí GPS chính xác) là trả lời luôn bằng số đo, không phải gõ lại. Địa danh (điểm giữa xã/huyện) không tính là thửa.
  const [waitQ, setWaitQ] = useState<string | null>(null);
  async function ask(s: string, lat?: number, lon?: number) {
    const my = ++askGen.current;
    setAsking(true); setAskErr(null); setAns(null); setMsg(null);   // câu hỏi ≠ địa danh: bỏ dòng "chưa tìm được nơi này"
    try {
      const r = await askTerraTwin(s, lat, lon);
      if (my !== askGen.current) return;
      setAns(r);
      setWaitQ(r.kind === "tools" && r.needs_plot ? s : null);
    }
    catch (e) {
      if (my !== askGen.current) return;
      // Máy chủ tạm ngừng / mất mạng: phần chỉ đúng công cụ vẫn chạy ngay trên máy (cùng bảng chủ đề) — chỉ câu cần số đo mới báo lỗi
      const local = lat == null ? localAsk(s, lang === "en" ? "en" : "vi") : null;
      if (local) { setAns(local); setWaitQ(local.needs_plot ? s : null); }
      else setAskErr((e as Error).message);
    }
    finally { if (my === askGen.current) setAsking(false); }
  }
  function pick(lat: number, lon: number, label?: string, area?: boolean) {
    if (waitQ && !area) { const w = waitQ; setWaitQ(null); setHits([]); void ask(w, lat, lon); return; }
    onPick(lat, lon, label, area);
  }
  // v1.66.0 — NÓI THAY GÕ (chỉ câu ĐÃ CHỐT): câu hỏi RÕ ("đất này có ngập không") → hỏi luôn; còn lại (tên nơi — "Cổ Loa…" mở đầu
  // giống từ hỏi "có") → điền vào ô để chọn kết quả như khi gõ, Enter vẫn đi đúng luồng gõ tay. Câu hỏi dài ≥ 80 ký tự không điền vào ô
  // (ô coi đó là tin rao, ghi đè bản nháp tin) — rà mã PR #164.
  const voice = useVoice(lang === "en" ? "en" : "vi", (text) => {
    clearAsk(); setPastedTable(false);
    if (clearlyQuestion(text)) { if (text.length < 80) setQ(text); void ask(text); }
    else setQ(text);
  });
  const [pastedTable, setPastedTable] = useState(false);   // vừa dán bảng toạ độ sổ đỏ (đọc lúc dán, xem onPaste)
  const [busy, setBusy] = useState(false);
  const [locating, setLocating] = useState(false);
  const [geoErr, setGeoErr] = useState<string | null>(null);
  const qRef = useRef<HTMLInputElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // v1.38.0 (rà mã PR #130): Enter chỉ được dùng kết quả của ĐÚNG câu đang gõ — tìm địa danh trễ 600 ms, kết quả câu cũ còn
  // nằm trong hits; một lượt tìm cũ về muộn cũng không được ghi đè kết quả câu mới.
  const [hitsFor, setHitsFor] = useState("");
  const latest = useRef("");

  function coordLabel(c: { lat: number; lon: number; swapped: boolean; source?: string }) {
    const where = c.source ? t(` (${c.source})`, c.source === "trong nội dung" ? " (in the text)" : ` (${c.source})`) : "";
    return t(`Toạ độ ${c.lat.toFixed(4)}, ${c.lon.toFixed(4)}`, `Coordinates ${c.lat.toFixed(4)}, ${c.lon.toFixed(4)}`) + where
      + (c.swapped ? t(" (đã tự sửa thứ tự)", " (order fixed)") : "");
  }

  /** Link không dùng được → lời giải thích (null nếu không phải link). Không tải trang nào. */
  function linkProblem(s: string): string | null {
    if (!looksLikeUrl(s)) return null;
    if (isListingSite(s)) return t("TerraTwin không tải nội dung trang rao bất động sản. Chép phần CHỮ của tin rồi dán vào ô tìm kiếm phía trên: nếu tin có toạ độ hoặc link bản đồ thì dùng luôn, nội dung được giữ sẵn để đối chiếu ở tab Kiểm chứng.",
                                   "TerraTwin doesn't download real-estate listing pages. Copy the listing TEXT and paste it in the search box above: coordinates or a map link inside are used directly, and the text is kept ready for the Check tab.");
    const m = parseMapLink(s);
    if (m && "short" in m) return t("Link rút gọn (maps.app.goo.gl) không chứa toạ độ. Mở link, nhấn giữ vào ghim để hiện toạ độ rồi chép vào đây — hoặc dán link đầy đủ từ thanh địa chỉ trình duyệt.",
                                    "Short links (maps.app.goo.gl) carry no coordinates. Open it, long-press the pin to show the coordinates and copy them here — or paste the full link from the browser address bar.");
    return t("Link này không có toạ độ. Dán link Google Maps / OpenStreetMap có vị trí, hoặc toạ độ.",
             "This link has no coordinates. Paste a Google Maps / OpenStreetMap link with a location, or coordinates.");
  }

  // Chờ người dùng ngừng gõ rồi mới hỏi. Nominatim giới hạn 1 lần/giây, gọi
  // theo từng phím là vừa vi phạm chính sách vừa chậm.
  //
  // KHÔNG gửi Nominatim những thứ không phải địa danh (17/10/2026): link bản đồ → đọc toạ độ trong link; toạ độ gõ
  // vào ô này → dùng luôn; đoạn chữ dài (nội dung tin đăng dán vào) → tìm toạ độ trong tin + giữ nội dung cho tab
  // Kiểm chứng. Không tải trang nào, không lưu tin lên máy chủ.
  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    const s = q.trim();
    latest.current = s;
    const show = (h: PlaceHit[]) => { setHits(h); setHitsFor(s); };
    if (!s) fromExt.current = false;
    setSoDo(false);
    if (pastedTable) { show([]); setMsg(null); setSoDo(true); return; }
    if (s.length < 2) {
      show([]);
      setMsg(null);
      return;
    }
    const asHit = (c: { lat: number; lon: number; swapped: boolean; source?: string }) =>
      ({ label: coordLabel(c), lat: c.lat, lon: c.lon, kind: "coord" });
    if (looksLikeUrl(s)) {
      const c = isListingSite(s) ? null : parseCoord(s);
      if (c && inVietnam(c.lat, c.lon)) { show([asHit(c)]); setMsg(null); }
      else { show([]); setMsg(c ? outsideMessage(c.lat, c.lon) : linkProblem(s)); }
      return;
    }
    // v1.63.x — bảng toạ độ góc thửa trên sổ đỏ (VN-2000, ≥ 3 cặp X–Y) → mục "Sổ ghi thửa này ở đâu?" ở /so-do, bảng chuyển qua
    // sessionStorage (không lên URL, không lên máy chủ)
    const vnPairs = parsePoints(s).length, vnLines = s.split(/\r?\n/).filter((l) => l.trim()).length;
    if (vnPairs >= 3 && vnPairs >= vnLines * 0.5) {          // ≥ nửa số dòng là cặp X–Y: tin rao nhiều con số giá không bị nhận nhầm
      try { sessionStorage.setItem("tt-sodo-toado", s); } catch { /* chế độ riêng tư — người dùng dán lại ở /so-do */ }
      show([]); setMsg(null); setSoDo(true);
      return;
    }
    // Tin chuyển từ tiện ích trình duyệt (#tin=) luôn coi là tin rao, kể cả khi ngắn — không gửi lên ô tìm địa danh.
    if (s.length >= 80 || fromExt.current) {
      saveListingDraft(s);
      onListing?.();
      const c = findCoordInText(s);
      show(c ? [asHit(c)] : []);
      setMsg(c ? t("Đã giữ nội dung tin — chọn toạ độ dưới đây rồi mở tab Kiểm chứng để đối chiếu từng câu với số đo.",
                   "Listing text kept — pick the coordinates below, then open the Check tab to compare each claim with measurements.")
               : t("Có vẻ đây là nội dung tin đăng: đã giữ sẵn để kiểm. Tin không ghi toạ độ — chọn thửa (bấm bản đồ, định vị, hoặc gõ tên xã) rồi mở tab Kiểm chứng.",
                   "This looks like listing text: kept ready to check. It has no coordinates — pick the plot (tap the map, locate, or type the commune), then open the Check tab."));
      return;
    }
    if (/^\s*-?\d/.test(s)) {
      const c = parseCoord(s);
      if (c && inVietnam(c.lat, c.lon)) { show([asHit(c)]); setMsg(null); return; }
      // Toạ độ đọc được nhưng ngoài Việt Nam / sai khoảng: báo lỗi toạ độ như ô toạ độ cũ, KHÔNG gửi đi tìm địa danh
      if (c) {
        show([]);
        setMsg(Math.abs(c.lat) > 90 || Math.abs(c.lon) > 180
          ? t("Toạ độ không hợp lệ (vĩ độ ≤ 90, kinh độ ≤ 180).", "Invalid coordinates (latitude ≤ 90, longitude ≤ 180).")
          : outsideMessage(c.lat, c.lon));
        return;
      }
    }
    timer.current = setTimeout(async () => {
      setBusy(true);
      try {
        const r = await searchPlace(s);
        if (latest.current !== s) return;  // người dùng đã gõ câu khác trong lúc chờ
        show(r.results);
        setMsg(r.message ?? null);          // có kết quả mà vẫn có lời nhắn (vd. trùng tên, không khớp nơi) thì vẫn hiện
      } catch {
        if (latest.current !== s) return;
        show([]);
        setMsg(t("Chưa tìm được — bạn có thể bấm thẳng lên bản đồ.", "Not found — you can tap the map directly."));
      } finally {
        setBusy(false);
      }
    }, 600);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [q, pastedTable]);

  function locate() {
    setGeoErr(null);
    if (!navigator.geolocation) {
      setGeoErr(t("Thiết bị này không hỗ trợ định vị. Bấm thẳng lên bản đồ nhé.", "This device can't locate you. Tap the map instead."));
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setLocating(false);
        const { latitude: la, longitude: lo, accuracy } = p.coords;
        // Máy tính không có GPS: trình duyệt ĐOÁN theo mạng — có thể ra nước khác (mạng
        // trường, VPN) hoặc lệch nhiều km. Không gửi toạ độ ngoài Việt Nam đi; sai số lớn
        // thì nói rõ để người dùng kéo bản đồ cho đúng thửa trước khi tin kết quả.
        if (!inVietnam(la, lo)) {
          setGeoErr(outsideMessage(la, lo, "gps"));
          // 21/12/2026: người dùng ở trường học tại Việt Nam, trình duyệt đoán ra Colorado (mạng/VPN) — đừng bỏ họ đứng đó:
          // đưa ngay con trỏ vào ô gõ tên xã để đi tiếp bằng một thao tác
          window.setTimeout(() => { qRef.current?.focus(); qRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); }, 50);
          return;
        }
        const km = accuracy ? accuracy / 1000 : 0;
        // vị trí ước lượng theo mạng (sai số > 1,5 km) không phải thửa → không trả lời câu hỏi đang giữ bằng điểm đó
        (km > 1.5 ? onPick : pick)(la, lo, km > 1.5
          ? t(`Vị trí ƯỚC LƯỢNG theo mạng (sai số ~${km.toFixed(0)} km) — kéo bản đồ cho đúng thửa rồi bấm phân tích ô ngắm`,
              `Network-ESTIMATED location (~${km.toFixed(0)} km error) — drag the map onto the plot, then analyse the crosshair`)
          : t("Vị trí của bạn", "Your location"));
      },
      (e) => {
        setLocating(false);
        setGeoErr(
          e.code === e.PERMISSION_DENIED
            ? t("Bạn chưa cho phép truy cập vị trí. Gõ tên xã hoặc bấm bản đồ cũng được.", "Location permission was denied. Type a commune or tap the map instead.")
            : t("Chưa lấy được vị trí. Gõ tên xã hoặc bấm bản đồ cũng được.", "Couldn't get your location. Type a commune or tap the map instead."),
        );
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
    );
  }

  // Enter trong ô tìm: lấy kết quả đầu (toạ độ / link đã đọc ra toạ độ / địa danh) — chỉ khi kết quả thuộc ĐÚNG câu đang gõ.
  // Ô toạ độ riêng cũ đã gộp vào đây (v1.38.0). Tin rao dán vào (≥ 80 ký tự) chỉ dùng toạ độ tìm thấy TRONG tin, không đoán số.
  function onEnter() {
    const s = q.trim();
    if (!s) return;
    // v1.65.0 — câu hỏi → Hỏi TerraTwin (trả lời bằng số đo khi có thửa, hoặc đưa tới đúng công cụ)
    // Câu chỉ MỞ ĐẦU bằng từ hỏi ("Cổ Loa…" bắt đầu "co ") mà đã có kết quả địa danh → chọn địa danh; câu ≥ 6 chữ không tìm ra nơi nào
    // → hỏi; tin rao 80–299 ký tự không có "?" vẫn đi luồng kiểm tin.
    const ready = hitsFor === s, placeHit = ready && hits.length > 0, coordHit = placeHit && hits[0].kind === "coord";
    const isQ = clearlyQuestion(s) || (looksLikeQuestion(s) && !placeHit)
      || (ready && !hits.length && s.split(/\s+/).length >= 6);
    // "20.9716, 106.2834 có ngập không?" — toạ độ KÈM câu hỏi → trả lời bằng số đo của đúng điểm đã đọc ra (rà mã PR #163)
    if (coordHit && clearlyQuestion(s) && s.length < 300) { void ask(s, hits[0].lat, hits[0].lon); return; }
    if (isQ && (s.length < 80 || s.includes("?")) && s.length < 300 && !looksLikeUrl(s) && !coordHit) { void ask(s); return; }
    if (hits.length && hitsFor === s) { const h = hits[0]; pick(h.lat, h.lon, h.label, h.kind !== "coord"); return; }
    if (busy || (s.length >= 2 && hitsFor !== s && !looksLikeUrl(s) && s.length < 80 && !fromExt.current)) {
      setMsg(t("Đang tìm… chờ một chút rồi chọn kết quả.", "Searching… wait a moment, then pick a result."));
      return;
    }
    if (msg) return;                                 // đã có lời giải thích (link không có toạ độ, ngoài Việt Nam, tin rao…)
    setMsg(linkProblem(s) ?? t("Chưa thấy nơi này. Gõ tên xã/huyện, toạ độ dạng 21.0278, 105.8342 — hoặc bấm một nơi có sẵn bên dưới.",
                               "Place not found. Type a commune/district, coordinates like 21.0278, 105.8342 — or tap a ready-made spot below."));
  }

  return (
    <div className="start">
      <h2 className="start-h">{t("Thửa đất của bạn ở đâu?", "Where is your plot?")}</h2>

      <div className={`start-box${busy ? " busy" : ""}${voice.can ? " has-mic" : ""}`}>
        <Search size={18} strokeWidth={2} aria-hidden="true" className="start-box-ic" />
        <input
          ref={qRef}
          className="start-q"
          aria-label={t("Tìm thửa hoặc hỏi về mảnh đất: tên xã, toạ độ, link Google Maps, tin rao hoặc câu hỏi", "Find a plot or ask about it: commune, coordinates, Google Maps link, listing text or a question")}
          placeholder={t("Tên xã, toạ độ, link bản đồ, tin rao — hoặc hỏi bất cứ gì về mảnh đất", "Commune, coordinates, maps link, a listing — or ask anything about a plot")}
          value={q}
          onChange={(e) => { setPastedTable(false); clearAsk(); voice.cancel(); setQ(e.target.value); }}
          // Ô một dòng GỘP mất xuống dòng khi dán ("603797.26" + "2" thành "603797.262") → bảng toạ độ sổ đỏ phải đọc từ clipboard
          // lúc dán, trước khi ô nhập ép thành một dòng (kiểm trên bản xem trước v1.64.0)
          onPaste={(e) => {
            const raw = e.clipboardData?.getData("text") ?? "";
            const pairs = parsePoints(raw).length, lines = raw.split(/\r?\n/).filter((l) => l.trim()).length;
            if (pairs >= 3 && pairs >= lines * 0.5) {
              e.preventDefault();
              try { sessionStorage.setItem("tt-sodo-toado", raw); } catch { /* chế độ riêng tư */ }
              clearAsk(); voice.cancel();
              setQ(raw.replace(/\s+/g, " ").trim());
              setPastedTable(true);
            }
          }}
          // Enter lúc đang chọn chữ bằng bộ gõ (IME) là để xác nhận chữ, không phải mở thửa
          onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing && e.keyCode !== 229) onEnter(); }}
          autoComplete="off"
        />
        {busy && <span className="start-spin" aria-label={t("Đang tìm…", "Searching…")} />}
        {voice.can && (
          <button type="button" className={`start-mic${voice.listening ? " on" : ""}`} onClick={voice.toggle} disabled={voice.working}
                  aria-label={voice.listening ? t("Dừng nghe", "Stop listening") : t("Nói thay gõ: hỏi hoặc đọc tên nơi", "Speak instead of typing")}
                  title={voice.listening ? t("Đang nghe… bấm để dừng", "Listening… tap to stop") : t("Nói thay gõ", "Speak instead of typing")}>
            {voice.listening ? <Square size={16} strokeWidth={2} aria-hidden="true" /> : <Mic size={17} strokeWidth={2} aria-hidden="true" />}
          </button>
        )}
      </div>
      {/* đang hỏi / đã có thẻ trả lời → không hiện lời của ô tìm địa danh (kết quả tìm nơi có thể về SAU câu trả lời — kiểm bản xem trước v1.66.0) */}
      {msg && !ans && !asking && <p className="start-warn">{msg}</p>}
      {/* Báo TRƯỚC khi bấm nơi âm thanh đi (rà mã PR #164): đường dự phòng gửi qua máy chủ TerraTwin tới nhà cung cấp chuyển chữ */}
      {voice.can && voice.viaServer && !voice.listening && !voice.working && (
        <p className="start-mic-note">{t(`Micro: trình duyệt này không tự nhận giọng nói — bấm micro để ghi âm (tối đa 20 giây); đoạn ghi được gửi qua ${voice.viaServer} để chuyển thành chữ, TerraTwin không lưu.`,
                                         `Mic: this browser can't recognise speech — tap to record (20 s max); the clip goes to ${voice.viaServer} for transcription, TerraTwin doesn't keep it.`)}</p>
      )}
      {voice.listening && (
        <p className="start-mic-note" role="status">{voice.viaServer
          ? t("Đang ghi âm — bấm nút vuông để gửi.", "Recording — tap the square to send.")
          : <>{voice.interim ? <b>“{voice.interim}”</b> : t("Đang nghe… nói câu hỏi về mảnh đất, hoặc tên xã / huyện.", "Listening… ask about the plot, or say a commune / district.")}
              {" "}<small>{t("(Trình duyệt chuyển giọng thành chữ — Chrome dùng dịch vụ của Google; TerraTwin chỉ nhận chữ.)",
                             "(Your browser turns speech into text — Chrome uses Google's service; TerraTwin only receives the text.)")}</small></>}</p>
      )}
      {voice.working && <p className="start-mic-note" role="status">{t("Đang chuyển giọng nói thành chữ…", "Transcribing…")}</p>}
      {voice.err && <p className="start-warn" role="alert">{voice.err}</p>}
      <AskAnswer r={ans} busy={asking} err={askErr} />
      {waitQ && !ans && !asking && (
        <p className="aa-wait" role="status">
          {t(`Đang giữ câu hỏi “${waitQ}” — gõ toạ độ / dán link Google Maps của thửa, hoặc bấm “Vị trí của tôi” khi đứng tại thửa: TerraTwin trả lời luôn bằng số đo.`,
             `Holding your question “${waitQ}” — type the plot's coordinates / paste a Google Maps link, or tap “My location” while standing on it: TerraTwin answers with measurements.`)}
          {" "}<button type="button" className="aa-wait-x" onClick={() => setWaitQ(null)}>{t("Bỏ", "Drop")}</button>
        </p>
      )}
      {soDo && <p className="start-warn">{t("Đây là bảng toạ độ góc thửa trên sổ đỏ. ", "This is a certificate corner-coordinate table. ")}
        <a href="/so-do#toa-do">{t("Xem thửa này thật sự nằm ở đâu →", "See where this plot really is →")}</a></p>}
      {hits.length > 0 && (
        <ul className="start-hits">
          {hits.map((h, i) => (
            <li key={i}>
              <button onClick={() => pick(h.lat, h.lon, h.label, h.kind !== "coord")}>
                <MapPin size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {h.label}
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="start-row">
        <button className="start-gps" onClick={locate} disabled={locating}>
          <LocateFixed size={16} strokeWidth={2} aria-hidden="true" className="ui-ic" /> {locating ? t("Đang định vị…", "Locating…") : t("Dùng vị trí của tôi", "Use my location")}
        </button>
        {onStory && (
          <button className="start-story" onClick={onStory} title={t("Câu chuyện thật: lũ Huế 2020, có bằng chứng backtest", "A real story: the 2020 Huế flood, backtested")}>
            <CirclePlay size={16} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Xem 90 giây", "90-second tour")}
          </button>
        )}
      </div>
      {/* rà mã PR #115: role="alert" để trình đọc màn hình đọc lý do TRƯỚC khi con trỏ được đưa vào ô tên xã */}
      {geoErr && <p className="start-warn" role="alert">{geoErr}</p>}

      <p className="start-quick-h">{t("Hoặc thử nơi có sẵn", "Or try a ready-made spot")}</p>
      <div className="start-quick">
        {QUICK.map((p) => (
          <button key={p.name} onClick={() => onPick(p.lat, p.lon, p.name, true)} title={t(p.note, p.note_en)}>
            <b>{p.name.replace(/ \(.*\)/, "")}</b>
            <small>{t(p.note, p.note_en)}</small>
          </button>
        ))}
      </div>

      {/* Kiểm A–Z 24/11/2026: trang này CHƯA có bản đồ — bản đồ ảnh vệ tinh mở ra sau khi chọn một nơi. */}
      <p className="start-foot">{t("Tới nơi rồi, bấm đúng thửa trên bản đồ vệ tinh — hoặc chạm từng góc để tính cả thửa.",
                                   "Once there, click your plot on the satellite map — or tap each corner for the whole plot.")}</p>
    </div>
  );
}
