"use client";
import { Mic, Square } from "lucide-react";

import { useEffect, useRef, useState } from "react";
import { asrAvailable, runAsk, transcribe, type AskResult } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import { canRecord, getRecognition, startRecording, type Recording, type SpeechRecognitionLike } from "@/lib/speech";

/** C09 Field Mode — hỏi bằng GIỌNG NÓI, dùng được ngay ngoài đồng.
 *
 *  Nông dân đứng giữa ruộng, tay bẩn, nắng chói: gõ phím là rào cản thật.
 *  Dùng Web Speech API có sẵn trong trình duyệt — miễn phí, không cần key,
 *  không gửi âm thanh về máy chủ của chúng tôi.
 *
 *  Trình duyệt không hỗ trợ (Firefox, một số WebView) thì vẫn gõ tay được —
 *  tính năng này là lối tắt, không phải điều kiện bắt buộc.
 */

const EXAMPLES = [
  "nếu mưa gấp đôi thì ruộng tôi có ngập không",
  "mưa giảm 60% thì hạn thế nào",
  "nóng thêm 3 độ có cháy rừng không",
];

export default function FieldMode({
  moduleId,
  lat,
  lon,
}: {
  moduleId: string;
  lat: number;
  lon: number;
}) {
  const { t, lang } = useLang();
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [text, setText] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const recRef = useRef<SpeechRecognitionLike | null>(null);

  // Micro dự phòng (2/12/2026) — như trợ lý (Copilot.tsx): trình duyệt trong Zalo/Facebook không tự nhận giọng nói.
  const [viaServer, setViaServer] = useState<string | null>(null);
  const recording = useRef<Recording | null>(null);
  useEffect(() => {
    if (getRecognition() !== null) setSupported(true);
    else if (canRecord()) asrAvailable().then((a) => { if (a.asr) { setSupported(true); setViaServer(a.vendor ?? "?"); } });
    return () => { recRef.current?.stop(); recording.current?.stop(); };
  }, []);

  async function micViaServer() {
    if (recording.current) { recording.current.stop(); return; }
    setErr(null);
    setResult(null);
    try {
      const r = await startRecording(20_000);
      recording.current = r;
      setListening(true);
      const blob = await r.done;
      recording.current = null;
      setListening(false);
      setBusy(true);
      const said = (await transcribe(blob, lang === "en" ? "en" : "vi")).trim();
      setBusy(false);
      if (said) { setText(said); submit(said); }
      else setErr(t("Không nghe rõ — nói lại gần micro hơn, hoặc gõ tay.", "Didn't catch that — speak closer to the mic, or type."));
    } catch (e: any) {
      recording.current = null;
      setListening(false);
      setBusy(false);
      setErr(e?.name === "NotAllowedError"
        ? t("Trình duyệt chưa được cấp quyền micro.", "The browser hasn't been granted microphone access.")
        : (e?.message || t("Không ghi âm được.", "Could not record.")));
    }
  }

  function toggleMic() {
    if (viaServer) { micViaServer(); return; }
    if (listening) {
      recRef.current?.stop();
      return;
    }
    const r = getRecognition();
    if (!r) return;
    recRef.current = r;
    setErr(null);
    setResult(null);

    r.onresult = (e: any) => {
      let s = "";
      for (let i = 0; i < e.results.length; i++) s += e.results[i][0].transcript;
      setText(s);
      // Kết quả cuối cùng → hỏi luôn, người dùng không phải bấm thêm.
      if (e.results[e.results.length - 1].isFinal) submit(s);
    };
    r.onerror = (e: any) => {
      setErr(
        e?.error === "not-allowed"
          ? t("Trình duyệt chưa được cấp quyền micro.", "The browser hasn't been granted microphone access.")
          : t("Không nghe được — thử lại hoặc gõ tay.", "Couldn't hear you — try again or type instead."),
      );
      setListening(false);
    };
    r.onend = () => setListening(false);

    r.start();
    setListening(true);
  }

  async function submit(q: string) {
    const question = q.trim();
    if (!question) return;
    setBusy(true);
    setErr(null);
    try {
      setResult(await runAsk(question, lat, lon, moduleId));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="field">
      <div className="fm-head"><Mic size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Chế độ ngoài đồng — hỏi bằng lời", "Field mode — ask out loud")}</div>

      <div className="fm-row">
        <button
          className={`fm-mic ${listening ? "on" : ""}`}
          onClick={toggleMic}
          disabled={!supported || busy}
          title={supported ? t("Bấm rồi nói", "Tap and speak") : t("Trình duyệt không hỗ trợ giọng nói", "This browser doesn't support voice input")}
        >
          {listening ? <Square size={18} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> : <Mic size={18} strokeWidth={1.9} aria-hidden="true" className="ui-ic" />}
        </button>
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit(text)}
          placeholder={
            listening ? t("Đang nghe…", "Listening…") : t("Nói hoặc gõ: nếu mưa gấp đôi thì sao?", "Speak or type: what if rain doubles?")
          }
        />
        <button className="fm-go" onClick={() => submit(text)} disabled={busy}>
          {busy ? "…" : t("Hỏi", "Ask")}
        </button>
      </div>

      {viaServer && (
        <p className="fm-note">
          {listening
            ? t("Đang ghi âm (tối đa 20 giây) — bấm nút vuông để gửi.", "Recording (20 s max) — tap the square to send.")
            : t(`Trình duyệt này không tự nhận giọng nói: đoạn ghi âm được gửi qua ${viaServer} để chuyển thành chữ rồi bỏ — không lưu.`,
                `This browser can't recognise speech itself: the clip goes to ${viaServer} to be transcribed, then discarded — nothing stored.`)}
        </p>
      )}
      {!supported && (
        <p className="fm-note">
          {t("Trình duyệt này không hỗ trợ nhập bằng giọng nói — bạn vẫn gõ tay được bình thường. (Chrome và Edge hỗ trợ tốt nhất.)",
             "This browser doesn't support voice input — you can still type normally. (Chrome and Edge support it best.)")}
        </p>
      )}

      {!result && !busy && (
        <div className="fm-examples">
          {EXAMPLES.map((e) => (
            <button key={e} onClick={() => { setText(e); submit(e); }}>
              {e}
            </button>
          ))}
        </div>
      )}

      {err && <p className="err">{err}</p>}

      {result && (
        <div className="fm-answer">
          {!result.understood ? (
            <p className="fm-note">{result.message}</p>
          ) : !result.available ? (
            <p className="fm-note">{result.message}</p>
          ) : (
            <>
              <p className="fm-headline">{result.headline}</p>
              <div className="fm-bars">
                <span>
                  {t("Hiện tại", "Currently")} <b>{result.baseline_peak}</b>
                </span>
                <span className="fm-arrow">→</span>
                <span
                  className={`fm-scen ${result.risk_level}`}
                >
                  {t("Kịch bản", "Scenario")} <b>{result.scenario_peak}</b>
                </span>
              </div>
              <p className="fm-method">{result.method}</p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
