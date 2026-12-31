"use client";
/**
 * NÓI THAY GÕ (v1.66.0) — một hook dùng chung cho ô trang đầu: nghe một câu, trả về chữ. Đường chính là nhận giọng nói NGAY TRONG
 * trình duyệt (Web Speech API, âm thanh không rời máy); trình duyệt nhúng (Zalo/Facebook) không có thì ghi ≤ 20 giây gửi máy chủ chuyển
 * chữ (Whisper) — khi đó `viaServer` có tên nhà cung cấp để nơi gọi báo trước. Không nghe được gì → `err`, không tự gửi câu rỗng.
 */
import { useEffect, useRef, useState } from "react";
import { asrAvailable, transcribe } from "@/lib/api";
import { canRecord, getRecognition, startRecording, transcriptOf, type Recording, type SpeechRecognitionLike } from "@/lib/speech";

export function useVoice(lang: "vi" | "en", onText: (text: string, final: boolean) => void) {
  const [can, setCan] = useState(false);
  const [viaServer, setViaServer] = useState<string | null>(null);
  const [listening, setListening] = useState(false);
  const [working, setWorking] = useState(false);
  const [err, setErr] = useState("");
  const rec = useRef<SpeechRecognitionLike | null>(null);
  const recording = useRef<Recording | null>(null);
  const cb = useRef(onText);
  useEffect(() => { cb.current = onText; });

  useEffect(() => {
    let live = true;
    if (getRecognition() !== null) setCan(true);
    else if (canRecord()) asrAvailable().then((a) => { if (live && a.asr) { setCan(true); setViaServer(a.vendor ?? "?"); } }).catch(() => {});
    return () => { live = false; rec.current?.stop(); recording.current?.stop(); };
  }, []);

  async function viaServerOnce() {
    if (recording.current) { recording.current.stop(); return; }
    setErr("");
    try {
      const r = await startRecording(20_000);
      recording.current = r;
      setListening(true);
      const blob = await r.done;
      recording.current = null;
      setListening(false);
      setWorking(true);
      const text = (await transcribe(blob, lang)).trim();
      setWorking(false);
      if (text) cb.current(text, true);
      else setErr(lang === "en" ? "Didn't catch that — speak closer to the mic, or type." : "Không nghe rõ — nói lại gần micro hơn, hoặc gõ.");
    } catch (e: any) {
      recording.current = null;
      setListening(false);
      setWorking(false);
      setErr(e?.name === "NotAllowedError"
        ? (lang === "en" ? "Microphone not allowed — enable it for this page, or type." : "Chưa cho phép dùng micro — mở quyền micro cho trang này, hoặc gõ.")
        : (e?.message || (lang === "en" ? "Could not record." : "Không ghi âm được.")));
    }
  }

  function toggle() {
    if (viaServer) { void viaServerOnce(); return; }
    if (listening) { rec.current?.stop(); return; }
    const r = getRecognition(lang);
    if (!r) return;
    setErr("");
    rec.current = r;
    r.onresult = (e) => {
      const { text, final } = transcriptOf(e);
      if (text) cb.current(text, final);
      if (final) r.stop();
    };
    r.onerror = (e) => {
      setListening(false);
      if (e?.error === "not-allowed") setErr(lang === "en" ? "Microphone not allowed — enable it for this page, or type." : "Chưa cho phép dùng micro — mở quyền micro cho trang này, hoặc gõ.");
    };
    r.onend = () => setListening(false);
    setListening(true);
    r.start();
  }

  return { can, viaServer, listening, working, err, toggle };
}
