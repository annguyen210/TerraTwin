"use client";
/**
 * NÓI THAY GÕ (v1.66.0) — hook dùng chung cho ô trang đầu: nghe một câu, trả về CHỮ ĐÃ CHỐT (phần tạm chỉ để hiển thị, không đưa vào
 * ô tìm → không gửi câu dở dang đi tìm địa danh). Hai đường, nói thật nơi âm thanh đi:
 *  - Nhận giọng nói của TRÌNH DUYỆT (Web Speech API): TerraTwin không nhận âm thanh, nhưng trình duyệt có thể gửi tới dịch vụ nhận
 *    giọng của hãng (Chrome → Google) — nơi gọi báo điều đó.
 *  - Trình duyệt nhúng (Zalo/Facebook) không có: ghi ≤ 20 giây gửi máy chủ TerraTwin → nhà cung cấp chuyển chữ (`viaServer`), TerraTwin
 *    không lưu đoạn ghi — nơi gọi báo TRƯỚC khi bấm.
 * Không nghe được gì → `err`. Rời trang giữa chừng / người dùng sửa ô → bỏ kết quả cũ, không tải đoạn ghi lên.
 */
import { useEffect, useRef, useState } from "react";
import { asrAvailable, transcribe } from "@/lib/api";
import { canRecord, getRecognition, startRecording, transcriptOf, type Recording, type SpeechRecognitionLike } from "@/lib/speech";

export function useVoice(lang: "vi" | "en", onFinal: (text: string) => void) {
  const [can, setCan] = useState(false);
  const [viaServer, setViaServer] = useState<string | null>(null);
  const [listening, setListening] = useState(false);
  const [working, setWorking] = useState(false);
  const [interim, setInterim] = useState("");
  const [err, setErr] = useState("");
  const rec = useRef<SpeechRecognitionLike | null>(null);
  const recording = useRef<Recording | null>(null);
  const starting = useRef(false);
  const alive = useRef(true);
  const gen = useRef(0);                                  // mỗi lần nghe / huỷ tăng 1 — kết quả của lần cũ bị bỏ
  const cb = useRef(onFinal);
  useEffect(() => { cb.current = onFinal; });

  const vi = lang !== "en";
  const msg = {
    none: vi ? "Không nghe rõ — nói lại gần micro hơn, hoặc gõ." : "Didn't catch that — speak closer to the mic, or type.",
    denied: vi ? "Chưa cho phép dùng micro — mở quyền micro cho trang này, hoặc gõ." : "Microphone not allowed — enable it for this page, or type.",
    net: vi ? "Trình duyệt không kết nối được dịch vụ nhận giọng nói — thử lại, hoặc gõ." : "The browser couldn't reach its speech service — retry, or type.",
    rec: vi ? "Không ghi âm được." : "Could not record.",
  };

  useEffect(() => {
    alive.current = true;
    if (getRecognition() !== null) setCan(true);
    else if (canRecord()) asrAvailable().then((a) => { if (alive.current && a.asr) { setCan(true); setViaServer(a.vendor ?? "?"); } }).catch(() => {});
    return () => { alive.current = false; gen.current++; rec.current?.stop(); recording.current?.stop(); };
  }, []);

  /** Người dùng tự gõ / sửa ô: bỏ mọi kết quả giọng nói đang chờ (không ghi đè chữ họ vừa gõ). */
  function cancel() {
    gen.current++;
    rec.current?.stop();
    recording.current?.stop();
    setInterim("");
  }

  async function viaServerOnce() {
    if (recording.current) { recording.current.stop(); return; }
    if (starting.current) return;                         // đang chờ quyền micro — chạm lần hai không mở bản ghi thứ hai
    starting.current = true;
    setErr("");
    const my = ++gen.current;
    try {
      const r = await startRecording(20_000);
      starting.current = false;
      if (!alive.current || my !== gen.current) { r.stop(); return; }
      recording.current = r;
      setListening(true);
      const blob = await r.done;
      recording.current = null;
      if (!alive.current) return;
      setListening(false);
      if (my !== gen.current) return;                      // đã huỷ (rời trang / gõ tay) → KHÔNG tải đoạn ghi lên
      setWorking(true);
      const text = (await transcribe(blob, lang)).trim();
      if (!alive.current) return;
      setWorking(false);
      if (my !== gen.current) return;
      if (text) cb.current(text);
      else setErr(msg.none);
    } catch (e: any) {
      starting.current = false;
      recording.current = null;
      if (!alive.current) return;
      setListening(false);
      setWorking(false);
      setErr(e?.name === "NotAllowedError" ? msg.denied : (e?.message || msg.rec));
    }
  }

  function toggle() {
    if (viaServer) { void viaServerOnce(); return; }
    if (listening) { rec.current?.stop(); return; }
    const r = getRecognition(lang);
    if (!r) return;
    setErr(""); setInterim("");
    const my = ++gen.current;
    let got = false, failed = false;
    rec.current = r;
    r.onresult = (e) => {
      if (my !== gen.current) return;
      const { text, final } = transcriptOf(e);
      if (!final) { setInterim(text); return; }
      setInterim("");
      if (text) { got = true; r.stop(); cb.current(text); }
    };
    r.onerror = (e) => {
      failed = true;
      if (!alive.current) return;
      setListening(false); setInterim("");
      const code = e?.error;
      if (code === "aborted") return;                     // tự dừng (huỷ / rời trang) — không phải lỗi
      setErr(code === "not-allowed" || code === "service-not-allowed" ? msg.denied : code === "network" ? msg.net : msg.none);
    };
    r.onend = () => {
      if (!alive.current) return;
      setListening(false); setInterim("");
      if (!got && !failed && my === gen.current) setErr(msg.none);   // dừng mà không có câu nào → nói rõ, đừng im lặng
    };
    setListening(true);
    r.start();
  }

  return { can, viaServer, listening, working, interim, err, toggle, cancel };
}
