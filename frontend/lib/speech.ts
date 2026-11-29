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
  const vs = window.speechSynthesis.getVoices();
  return vs.find((v) => v.lang.toLowerCase().startsWith(want)) ?? null;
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
