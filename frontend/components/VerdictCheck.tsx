"use client";

/**
 * "KẾT LUẬN NÀY CÓ ĐÚNG VỚI THỰC TẾ KHÔNG?" (v1.23.0, 15/12/2026) — đặt ngay dưới một kết luận (ngập, loại đất, lịch vụ, dòng đầu
 * hồ sơ). Người ở đó trả lời Đúng / Sai / Không chắc (+ vì sao sai). Cần đăng nhập (một người một câu, bấm lại = sửa); khách
 * thấy số đếm và lời mời đăng nhập. Tổng công khai ở /mo-hinh — thước đo "sát thực tế" của người dùng thật.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { getToken, verdictCheck, verdictChecks, type VerdictCount, type VerdictKind, type WaterAnswer } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function VerdictCheck({ lat, lon, kind, what }: { lat: number; lon: number; kind: VerdictKind; what: [string, string] }) {
  const { t } = useLang();
  const [count, setCount] = useState<VerdictCount | null>(null);
  const [mine, setMine] = useState<WaterAnswer | null>(null);
  const [noting, setNoting] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [authed, setAuthed] = useState(false);

  useEffect(() => {
    let live = true;
    const load = () => {
      setAuthed(!!getToken());
      verdictChecks(lat, lon).then((r) => { if (live) { setCount(r.kinds[kind]); setMine(r.kinds[kind].mine); } }).catch(() => undefined);
    };
    load();
    window.addEventListener("tt-auth", load);
    return () => { live = false; window.removeEventListener("tt-auth", load); };
  }, [lat, lon, kind]);

  async function send(answer: WaterAnswer, why?: string) {
    setBusy(true); setMsg(null);
    try {
      const r = await verdictCheck(lat, lon, kind, answer, why);
      setMine(answer); setMsg(r.message); setNoting(false);
      verdictChecks(lat, lon).then((x) => setCount(x.kinds[kind])).catch(() => undefined);
    } catch (e) { setMsg((e as Error).message); }
    finally { setBusy(false); }
  }

  const n = count ? count.yes + count.no + count.unsure : 0;
  const ANS: [WaterAnswer, string, string][] = [["yes", "Đúng", "Right"], ["no", "Sai", "Wrong"], ["unsure", "Không chắc", "Not sure"]];

  return (
    <div className="vc" role="group" aria-label={t(`Đối chiếu với thực tế: ${what[0]}`, `Check against reality: ${what[1]}`)}>
      <span className="vc-q">{t(`${what[0]} — đúng với thực tế ở đây không?`, `${what[1]} — does it match reality here?`)}</span>
      {authed ? (
        <span className="vc-btns">
          {ANS.map(([a, vi, en]) => (
            <button key={a} type="button" className={`vc-b vc-${a}${mine === a ? " on" : ""}`} aria-pressed={mine === a} disabled={busy}
                    onClick={() => (a === "no" ? setNoting(true) : send(a))}>{t(vi, en)}</button>
          ))}
        </span>
      ) : (
        <span className="vc-login"><Link href="/tai-khoan">{t("Đăng nhập", "Sign in")}</Link>{t(" để trả lời", " to answer")}</span>
      )}
      {count && n > 0 && (
        <small className="vc-count">{t(`${n} người đã trả lời: ${count.yes} đúng · ${count.no} sai · ${count.unsure} không chắc`,
                                       `${n} answered: ${count.yes} right · ${count.no} wrong · ${count.unsure} not sure`)}</small>
      )}
      {noting && (
        <form className="vc-note" onSubmit={(e) => { e.preventDefault(); send("no", note.trim()); }}>
          <label htmlFor={`vc-${kind}`}>{t("Thực tế ở đây thế nào? (không bắt buộc)", "What is it really like here? (optional)")}</label>
          <input id={`vc-${kind}`} maxLength={280} value={note} onChange={(e) => setNote(e.target.value)}
                 placeholder={t("vd: năm 2024 ruộng tôi không ngập", "e.g. my field did not flood in 2024")} />
          <button type="submit" className="vc-b vc-no on" disabled={busy}>{t("Gửi: Sai", "Send: Wrong")}</button>
          <button type="button" className="vc-b" onClick={() => setNoting(false)}>{t("Huỷ", "Cancel")}</button>
        </form>
      )}
      {msg && <small className="vc-msg" role="status">{msg}</small>}
    </div>
  );
}
