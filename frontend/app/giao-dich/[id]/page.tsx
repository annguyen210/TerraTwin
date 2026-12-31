"use client";

/**
 * PHÒNG GIAO DỊCH (v1.68.0) — hai bên cùng một trang: từng bước (mỗi bên tự đánh dấu), hỏi – đáp, giấy tờ đối chiếu bằng mã băm,
 * ghi chú, nhật ký nối chuỗi băm + biên bản ký số. Khoá đọc từ phần sau dấu # (không gửi lên máy chủ trong đường dẫn), lưu trên máy.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { CheckCircle2, Circle, FileCheck2, FileDown, Handshake, Link2, MessageCircleQuestion, NotebookPen, ShieldAlert, ShieldCheck } from "lucide-react";
import AppShell from "@/components/AppShell";
import { dealExport, dealGet, dealPost, type DealRole, type DealView } from "@/lib/api";
import { findDeal, keyFromHash, saveDeal, sha256Hex } from "@/lib/dealStore";
import { useLang } from "@/lib/i18n";
import { vnStamp } from "@/lib/vnTime";

const ASK_PRESETS: [string, string][] = [
  ["Sổ có đang thế chấp ngân hàng hay bị kê biên không?", "Is the certificate mortgaged or seized?"],
  ["Có tranh chấp ranh giới với hàng xóm không?", "Any boundary dispute with neighbours?"],
  ["Thửa có nằm trong quy hoạch, kế hoạch thu hồi không?", "Is the plot under a zoning or acquisition plan?"],
  ["Người đứng tên sổ (và vợ / chồng) có cùng ký bán không?", "Will the holder (and spouse) both sign the sale?"],
  ["Mùa mưa nước lên tới đâu, mấy ngày thì rút?", "How high does water rise in the rainy season, and how fast does it drain?"],
];

export default function DealRoomPage() {
  const { t, lang } = useLang();
  const en = lang === "en";
  const { id } = useParams<{ id: string }>();
  const [key, setKey] = useState<string | null>(null);
  const [v, setV] = useState<DealView | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [noKey, setNoKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [ans, setAns] = useState<Record<number, string>>({});
  const [note, setNote] = useState("");
  const [check, setCheck] = useState<{ name: string; sha: string; hit: string | null } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const k = keyFromHash(window.location.hash) ?? findDeal(id)?.key ?? null;
    setKey(k);
    setNoKey(!k);
  }, [id]);

  const load = useCallback(async () => {
    if (!key) return;
    try {
      const r = await dealGet(id, key);
      setV(r); setErr(null);
      saveDeal({ id, key, role: r.role, lat: r.lat, lon: r.lon, title: r.title, at: r.created_at });
    } catch (e) { setErr((e as Error).message); }
  }, [id, key]);
  useEffect(() => {
    void load();
    const tm = setInterval(() => { if (document.visibilityState === "visible") void load(); }, 20_000);   // bên kia vừa ghi → hiện sau ≤ 20 s
    return () => clearInterval(tm);
  }, [load]);

  async function post(kind: string, body: Record<string, unknown>) {
    if (!key) return;
    setBusy(true);
    try { setV(await dealPost(id, key, kind, body)); setErr(null); return true; }
    catch (e) { setErr((e as Error).message); return false; }
    finally { setBusy(false); }
  }

  async function addDoc(f: File) {
    const sha = await sha256Hex(await f.arrayBuffer());
    await post("doc", { name: f.name.slice(0, 120), sha256: sha });
  }
  async function checkFile(f: File) {
    const sha = await sha256Hex(await f.arrayBuffer());
    const hit = v?.docs.find((d) => d.sha256 === sha);
    setCheck({ name: f.name, sha, hit: hit ? `${hit.name} · ${who(hit.role)} · ${vnStamp(hit.at, en)}` : null });
  }
  async function download() {
    if (!key) return;
    try {
      const doc = await dealExport(id, key);
      const url = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url; a.download = `bien-ban-giao-dich-${id}.json`; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) { setErr((e as Error).message); }
  }

  const who = (r: DealRole) => (r === "buyer" ? t("Người mua", "Buyer") : t("Người bán", "Seller"));
  const me = v?.role;

  return (
    <AppShell>
      <main className="bat-wrap eu-wrap dr">
        <div>
          <p className="eu-eyebrow">{t("Phòng giao dịch mua – bán", "Buyer–seller deal room")}</p>
          <h1><Handshake size={24} aria-hidden="true" className="ui-ic" /> {v?.title || t("Phòng giao dịch", "Deal room")}</h1>
          {v && (
            <p className="dr-meta">
              <span className={`dr-role dr-${v.role}`}>{t("Bạn là", "You are the")} {who(v.role).toLowerCase()}</span>
              <Link href={`/plot/${v.lat.toFixed(5)},${v.lon.toFixed(5)}`}><Link2 size={14} aria-hidden="true" /> {t("Bằng chứng của thửa", "The plot's evidence")} {v.lat.toFixed(5)}, {v.lon.toFixed(5)}</Link>
              <span className={`dr-chain ${v.chain.ok ? "ok" : "bad"}`}>
                {v.chain.ok ? <ShieldCheck size={14} aria-hidden="true" /> : <ShieldAlert size={14} aria-hidden="true" />}{" "}
                {v.chain.ok ? t(`Nhật ký ${v.chain.n} mục — chuỗi băm khớp`, `Log of ${v.chain.n} entries — hash chain intact`)
                            : t(`Nhật ký bị sửa từ mục #${v.chain.bad}`, `Log altered from entry #${v.chain.bad}`)}
              </span>
            </p>
          )}
        </div>
        {noKey && <p className="bat-err" role="alert">{t("Link thiếu khoá — mở đúng link người kia gửi cho bạn.", "The link has no key — open the exact link you were sent.")}</p>}
        {err && <p className="bat-err" role="alert">{err}</p>}
        {!v && !err && !noKey && <p className="ws-hint">{t("Đang mở phòng…", "Opening the room…")}</p>}

        {v && (
          <>
            <section className="bat-card">
              <h2><CheckCircle2 size={18} aria-hidden="true" className="ui-ic" /> {t("Từng bước tới sang tên", "Step by step to title transfer")}</h2>
              <p className="ws-hint">{t("Mỗi bên tự đánh dấu bước của mình. Bước chỉ coi là xong khi CẢ HAI cùng xác nhận.", "Each side ticks its own box. A step counts as done only when BOTH confirm.")}</p>
              <ol className="dr-steps">
                {v.steps.map((s) => {
                  const mine = me ? s[me] : null;
                  return (
                    <li key={s.code} className={s.both ? "done" : ""}>
                      <div className="dr-step-h"><b>{s.title}</b>{s.both && <span className="dr-both">{t("Hai bên đã xác nhận", "Both confirmed")}</span>}</div>
                      <small>{s.why}</small>
                      <div className="dr-marks">
                        {(["buyer", "seller"] as DealRole[]).map((r) => (
                          <span key={r} className={s[r] ? "on" : ""}>
                            {s[r] ? <CheckCircle2 size={14} aria-hidden="true" /> : <Circle size={14} aria-hidden="true" />} {who(r)}
                            {s[r] && <em> · {vnStamp(s[r]!.at, en)}</em>}
                          </span>
                        ))}
                      </div>
                      <button type="button" className={`bat-btn${mine ? " ghost" : ""}`} disabled={busy} onClick={() => void post("step", { step: s.code, done: !mine })}>
                        {mine ? t("Bỏ xác nhận của tôi", "Withdraw my confirmation") : t("Tôi xác nhận bước này đã xong", "I confirm this step is done")}
                      </button>
                    </li>
                  );
                })}
              </ol>
            </section>

            <section className="bat-card">
              <h2><MessageCircleQuestion size={18} aria-hidden="true" className="ui-ic" /> {t("Hỏi – đáp", "Questions & answers")}</h2>
              {v.questions.length === 0 && <p className="ws-hint">{t("Chưa có câu hỏi.", "No questions yet.")}</p>}
              <ul className="dr-qa">
                {v.questions.map((x) => (
                  <li key={x.id}>
                    <p><b>{who(x.role)}:</b> {x.text} <small>{vnStamp(x.at, en)}</small></p>
                    {x.answers.map((a, i) => <p key={i} className="dr-a"><b>{who(a.role)}:</b> {a.text} <small>{vnStamp(a.at, en)}</small></p>)}
                    {me && x.role !== me && (
                      <div className="dr-row">
                        <input value={ans[x.id] ?? ""} maxLength={1000} onChange={(e) => setAns({ ...ans, [x.id]: e.target.value })}
                               placeholder={t("Trả lời…", "Answer…")} aria-label={t("Trả lời câu hỏi", "Answer the question")} />
                        <button type="button" className="bat-btn" disabled={busy || !(ans[x.id] ?? "").trim()}
                                onClick={async () => { if (await post("answer", { qid: x.id, text: ans[x.id] })) setAns({ ...ans, [x.id]: "" }); }}>
                          {t("Gửi", "Send")}
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              {me === "buyer" && (
                <div className="dr-presets">
                  {ASK_PRESETS.map(([vi, e]) => <button key={vi} type="button" onClick={() => setQ(en ? e : vi)}>{en ? e : vi}</button>)}
                </div>
              )}
              <div className="dr-row">
                <input value={q} maxLength={500} onChange={(e) => setQ(e.target.value)} placeholder={t("Hỏi bên kia…", "Ask the other side…")} aria-label={t("Câu hỏi", "Question")} />
                <button type="button" className="bat-btn" disabled={busy || q.trim().length < 3}
                        onClick={async () => { if (await post("question", { text: q })) setQ(""); }}>{t("Hỏi", "Ask")}</button>
              </div>
            </section>

            <section className="bat-card">
              <h2><FileCheck2 size={18} aria-hidden="true" className="ui-ic" /> {t("Giấy tờ đã đưa — đối chiếu bằng mã băm", "Documents shown — matched by hash")}</h2>
              <p className="ws-hint">{t("Chọn ảnh sổ, hợp đồng cọc… máy bạn tự tính mã SHA-256; tệp KHÔNG gửi đi đâu, phòng chỉ ghi mã. Đến lúc công chứng, chọn lại tệp bên kia đưa để biết có đúng tệp lúc đầu không.",
                                        "Pick the certificate photo, deposit contract… your device computes its SHA-256; the file is NOT sent anywhere, the room records only the hash. At notarisation, pick the file you're shown to check it's the same one.")}</p>
              <ul className="dr-docs">
                {v.docs.map((d) => <li key={d.id}><b>{d.name}</b> <small>{who(d.role)} · {vnStamp(d.at, en)}</small><code>{d.sha256.slice(0, 16)}…</code></li>)}
              </ul>
              <div className="dr-row">
                <label className="bat-btn">{t("Ghi một giấy tờ", "Record a document")}
                  <input type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void addDoc(f); e.target.value = ""; }} />
                </label>
                <label className="bat-btn ghost">{t("Kiểm một tệp có khớp không", "Check whether a file matches")}
                  <input ref={fileRef} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void checkFile(f); e.target.value = ""; }} />
                </label>
              </div>
              {check && (
                <p className={check.hit ? "dr-match ok" : "dr-match bad"} role="status">
                  {check.hit ? t(`KHỚP: “${check.name}” đúng là tệp đã ghi — ${check.hit}.`, `MATCH: “${check.name}” is the recorded file — ${check.hit}.`)
                             : t(`KHÔNG KHỚP: “${check.name}” khác mọi tệp đã ghi trong phòng (dù chỉ sửa một điểm ảnh).`, `NO MATCH: “${check.name}” differs from every recorded file (even one changed pixel).`)}
                </p>
              )}
            </section>

            <section className="bat-card">
              <h2><NotebookPen size={18} aria-hidden="true" className="ui-ic" /> {t("Ghi chú, hẹn, cam kết", "Notes, appointments, commitments")}</h2>
              <ul className="dr-qa">
                {v.notes.map((n) => <li key={n.id}><p><b>{who(n.role)}:</b> {n.text} <small>{vnStamp(n.at, en)}</small></p></li>)}
              </ul>
              <div className="dr-row">
                <input value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)}
                       placeholder={t("VD: Bên bán cam kết giao đất trống trước 15/2", "e.g. Seller commits to hand over the empty plot before 15 Feb")} aria-label={t("Ghi chú", "Note")} />
                <button type="button" className="bat-btn" disabled={busy || !note.trim()} onClick={async () => { if (await post("note", { text: note })) setNote(""); }}>{t("Ghi", "Add")}</button>
              </div>
            </section>

            <section className="bat-card">
              <h2><ShieldCheck size={18} aria-hidden="true" className="ui-ic" /> {t("Biên bản ký số", "Signed record")}</h2>
              <p className="ws-hint">{v.note}</p>
              <div className="dr-row">
                <button type="button" className="bat-btn" onClick={() => void download()}><FileDown size={15} aria-hidden="true" /> {t("Tải biên bản (JSON ký Ed25519)", "Download the record (Ed25519-signed JSON)")}</button>
                <button type="button" className="bat-btn ghost" onClick={() => window.print()}>{t("In trang này", "Print this page")}</button>
              </div>
            </section>
          </>
        )}
      </main>
    </AppShell>
  );
}
