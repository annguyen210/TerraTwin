/**
 * Nhận giọng nói ngay trong trình duyệt (Web Speech API) — không gửi âm thanh lên máy chủ TerraTwin, không tốn phí.
 * Chrome/Edge trên Android & máy tính hỗ trợ tiếng Việt (vi-VN); trình duyệt không hỗ trợ thì trả null và nơi gọi ẩn
 * nút micro. Dùng chung cho chế độ thực địa (FieldMode) và trợ lý (Copilot).
 */
export type SpeechRecognitionLike = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((e: any) => void) | null;
  onerror: ((e: any) => void) | null;
  onend: (() => void) | null;
};

export function getRecognition(lang: "vi" | "en" = "vi"): SpeechRecognitionLike | null {
  if (typeof window === "undefined") return null;
  const Ctor = (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;
  if (!Ctor) return null;
  const r: SpeechRecognitionLike = new Ctor();
  r.lang = lang === "en" ? "en-US" : "vi-VN";
  r.continuous = false;
  r.interimResults = true;
  return r;
}

/* MICRO DỰ PHÒNG (2/12/2026) — trình duyệt KHÔNG có Web Speech API (trình duyệt nhúng trong Zalo/Facebook/Messenger,
 * Firefox): ghi một đoạn ngắn bằng MediaRecorder rồi gửi máy chủ chuyển thành chữ (Whisper — backend/app/services/asr.py).
 * Khác đường chính: âm thanh RỜI MÁY (qua nhà cung cấp LLM), nên nơi gọi phải báo trước cho người dùng. */
export function canRecord(): boolean {
  return typeof window !== "undefined" && typeof (window as any).MediaRecorder !== "undefined"
    && !!navigator.mediaDevices?.getUserMedia;
}

export type Recording = { stop: () => void; done: Promise<Blob> };

export async function startRecording(maxMs = 20_000): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const MR = (window as any).MediaRecorder;
  // iPhone (Safari) ghi audio/mp4; Chrome/Android/Zalo ghi audio/webm (opus) — máy chủ nhận cả hai.
  const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find((x) => MR.isTypeSupported?.(x));
  const mr = type ? new MR(stream, { mimeType: type }) : new MR(stream);
  const chunks: Blob[] = [];
  mr.ondataavailable = (e: { data: Blob }) => { if (e.data && e.data.size) chunks.push(e.data); };
  const done = new Promise<Blob>((resolve) => {
    mr.onstop = () => {
      stream.getTracks().forEach((tr) => tr.stop());           // tắt đèn micro ngay khi dừng
      resolve(new Blob(chunks, { type: String(mr.mimeType || type || "audio/webm").split(";")[0] }));
    };
  });
  mr.start();
  const timer = window.setTimeout(() => { if (mr.state !== "inactive") mr.stop(); }, maxMs);
  return { stop: () => { window.clearTimeout(timer); if (mr.state !== "inactive") mr.stop(); }, done };
}

/** Ghép văn bản từ sự kiện onresult (cả phần tạm và phần đã chốt). */
export function transcriptOf(e: any): { text: string; final: boolean } {
  let text = "";
  let final = false;
  for (let i = 0; i < e.results.length; i++) {
    text += e.results[i][0].transcript;
    if (e.results[i].isFinal) final = true;
  }
  return { text: text.trim(), final };
}

/* ĐỌC TO (Text-to-Speech, 29/11/2026) — Web Speech Synthesis của trình duyệt: giọng tiếng Việt có sẵn trên máy
 * (Android, Chrome, Edge, iOS), không gửi chữ lên máy chủ, không tốn phí. Không có giọng vi-VN thì viVoice() trả null và
 * nơi gọi ẩn nút — đọc tiếng Việt bằng giọng tiếng Anh nghe sai, thà không đọc. */
export function viVoice(lang: "vi" | "en" = "vi"): SpeechSynthesisVoice | null {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
  const want = lang === "en" ? "en" : "vi";
  const vs = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith(want));
  // ưu tiên giọng CHẠY TRÊN MÁY (localService) — giọng mạng (vd. "Google tiếng Việt" của Chrome) gửi chữ tới dịch vụ của hãng
  return vs.find((v) => v.localService) ?? vs[0] ?? null;
}

/** Chữ để đọc: bỏ dấu đánh dấu, gạch đầu dòng, ký hiệu khó đọc; số thập phân "79.7" đọc là "79 phẩy 7". */
export function speakable(text: string, lang: "vi" | "en" = "vi"): string {
  let t = (text || "").replace(/\*\*|__|`|#+\s/g, "").replace(/^[\s•\-*–]+/gm, "").replace(/[\u2011\u2212]/g, "-");
  if (lang === "vi") {
    t = t.replace(/(\d)\.(\d)/g, "$1 phẩy $2").replace(/(\d),(\d)/g, "$1 phẩy $2")
         .replace(/°C/g, " độ C").replace(/(\d)\s*%/g, "$1 phần trăm").replace(/(\d)\s*mm\b/g, "$1 mi li mét")
         .replace(/(\d)\s*km\b/g, "$1 ki lô mét").replace(/≥/g, "từ ").replace(/≤/g, "tới ");
  }
  return t.replace(/\s+/g, " ").trim();
}

export function speak(text: string, lang: "vi" | "en", onEnd: () => void): boolean {
  const v = viVoice(lang);
  if (!v) return false;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(speakable(text, lang));
  u.voice = v;
  u.lang = v.lang;
  u.rate = 0.95;
  u.onend = onEnd;
  u.onerror = onEnd;
  window.speechSynthesis.speak(u);
  return true;
}

export function stopSpeaking(): void {
  if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
}
