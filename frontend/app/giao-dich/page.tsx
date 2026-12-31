"use client";

/**
 * PHÒNG GIAO DỊCH — MỞ PHÒNG (v1.68.0). Người mua mở từ trang thửa (/giao-dich?lat&lon): nhận HAI link — link của mình (giữ riêng)
 * và link gửi người bán. Không cần tài khoản; khoá nằm sau dấu # của link và trên máy này (lib/dealStore), máy chủ chỉ giữ mã băm.
 */
import { useEffect, useState } from "react";
import Link from "next/link";
import { Copy, Handshake, MapPinned, Send, ShieldCheck } from "lucide-react";
import AppShell from "@/components/AppShell";
import { dealCreate } from "@/lib/api";
import { dealLink, listDeals, saveDeal, type DealRef } from "@/lib/dealStore";
import { useLang } from "@/lib/i18n";
import { vnStamp } from "@/lib/vnTime";

export default function DealStart() {
  const { t, lang } = useLang();
  const [pt, setPt] = useState<{ lat: number; lon: number } | null>(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [made, setMade] = useState<{ mine: string; seller: string; id: string } | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [mine, setMine] = useState<DealRef[]>([]);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const lat = Number(q.get("lat")), lon = Number(q.get("lon"));
    if (q.get("lat") && Number.isFinite(lat) && Number.isFinite(lon) && lat >= 8 && lat <= 24 && lon >= 102 && lon <= 110.5) setPt({ lat, lon });
    setMine(listDeals());
  }, []);

  async function open() {
    if (!pt) return;
    setBusy(true); setErr(null);
    try {
      const r = await dealCreate(pt.lat, pt.lon, title.trim());
      const ref: DealRef = { id: r.id, key: r.buyer_key, role: "buyer", lat: pt.lat, lon: pt.lon, title: title.trim(), at: new Date().toISOString(),
                             invite: r.seller_key };
      saveDeal(ref);
      setMine(listDeals());
      setMade({ id: r.id, mine: dealLink(location.origin, r.id, r.buyer_key), seller: dealLink(location.origin, r.id, r.seller_key) });
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  function copy(which: string, url: string) {
    navigator.clipboard?.writeText(url).then(() => { setCopied(which); setTimeout(() => setCopied(null), 2000); }).catch(() => {});
  }
  function send(url: string) {
    const text = t("Mời anh/chị vào phòng giao dịch của thửa đất — hai bên cùng xem bằng chứng, hỏi – đáp, đánh dấu từng bước:",
                   "Join the deal room for the plot — both sides see the evidence, ask and answer, tick each step:");
    if (navigator.share) navigator.share({ title: "TerraTwin", text, url }).catch(() => {});
    else copy("seller", url);
  }

  return (
    <AppShell>
      <main className="bat-wrap eu-wrap">
        <div>
          <p className="eu-eyebrow">{t("Mua đất · làm việc với người bán", "Buying land · working with the seller")}</p>
          <h1><Handshake size={24} aria-hidden="true" className="ui-ic" /> {t("Phòng giao dịch mua – bán", "Buyer–seller deal room")}</h1>
          <p className="doc-lede">{t(
            "Một link chung cho hai bên: cùng xem bằng chứng của thửa, hỏi – đáp, đánh dấu từng bước từ xem đất tới sang tên. Mọi mục có giờ và nối chuỗi băm — lời hứa lúc đầu không lặng lẽ đổi được về sau.",
            "One shared link for both sides: see the plot's evidence, ask and answer, tick each step from site visit to title transfer. Every entry is time-stamped and hash-chained — early promises can't quietly change later.")}</p>
        </div>

        {!made && (
          <section className="bat-card">
            {pt ? (
              <>
                <h2><MapPinned size={18} aria-hidden="true" className="ui-ic" /> {t("Mở phòng cho thửa này", "Open a room for this plot")}</h2>
                <p className="ws-hint">{t("Thửa", "Plot")} <Link href={`/plot/${pt.lat.toFixed(5)},${pt.lon.toFixed(5)}`}>{pt.lat.toFixed(5)}, {pt.lon.toFixed(5)}</Link></p>
                <label className="dl-field">{t("Tên gợi nhớ (tuỳ chọn)", "A name to remember it by (optional)")}
                  <input value={title} maxLength={160} onChange={(e) => setTitle(e.target.value)}
                         placeholder={t("VD: Lô 120 m² cạnh trường, anh Hùng bán", "e.g. 120 m² lot by the school, Mr Hung selling")} />
                </label>
                <button type="button" className="bat-btn" onClick={open} disabled={busy}>
                  <Handshake size={16} aria-hidden="true" /> {busy ? t("Đang mở…", "Opening…") : t("Mở phòng giao dịch", "Open the deal room")}
                </button>
                {err && <p className="bat-err">{err}</p>}
              </>
            ) : (
              <p className="ws-hint">{t("Mở phòng từ trang của một thửa: tìm thửa ở trang đầu rồi bấm “Phòng giao dịch với người bán”.",
                                        "Open a room from a plot's page: find the plot on the home page, then tap “Deal room with the seller”.")}{" "}
                <Link href="/">{t("Tìm thửa →", "Find a plot →")}</Link></p>
            )}
            <ul className="dl-why">
              <li><ShieldCheck size={15} aria-hidden="true" /> {t("Không cần tài khoản — mỗi bên một link có khoá riêng; máy chủ chỉ giữ mã băm của khoá.", "No account needed — each side has its own keyed link; the server keeps only a hash of the key.")}</li>
              <li><ShieldCheck size={15} aria-hidden="true" /> {t("Không lưu giấy tờ — máy bạn tự tính mã băm của ảnh sổ, hợp đồng; về sau kiểm được có đúng tệp đó không.", "No documents stored — your device hashes the certificate photo or contract; later you can check it's the same file.")}</li>
              <li><ShieldCheck size={15} aria-hidden="true" /> {t("Nhật ký hai bên tự ghi — không thay hợp đồng công chứng hay thủ tục ở văn phòng đăng ký đất đai.", "A log both sides write — it doesn't replace a notarised contract or the land registry's procedures.")}</li>
            </ul>
          </section>
        )}

        {made && (
          <section className="bat-card dl-made" aria-live="polite">
            <h2>{t("Đã mở phòng — hai link, hai vai", "Room open — two links, two roles")}</h2>
            <div className="dl-link">
              <b>{t("Link của bạn (người mua) — giữ riêng", "Your link (buyer) — keep it private")}</b>
              <code>{made.mine}</code>
              <div className="dl-row">
                <Link className="bat-btn" href={made.mine.replace(location.origin, "")}>{t("Vào phòng", "Enter the room")}</Link>
                <button type="button" className="bat-btn ghost" onClick={() => copy("mine", made.mine)}><Copy size={15} aria-hidden="true" /> {copied === "mine" ? t("Đã chép", "Copied") : t("Chép", "Copy")}</button>
              </div>
            </div>
            <div className="dl-link">
              <b>{t("Link gửi người bán", "Link to send the seller")}</b>
              <code>{made.seller}</code>
              <div className="dl-row">
                <button type="button" className="bat-btn" onClick={() => send(made.seller)}><Send size={15} aria-hidden="true" /> {t("Gửi qua Zalo / tin nhắn", "Send via Zalo / message")}</button>
                <button type="button" className="bat-btn ghost" onClick={() => copy("seller", made.seller)}><Copy size={15} aria-hidden="true" /> {copied === "seller" ? t("Đã chép", "Copied") : t("Chép", "Copy")}</button>
              </div>
            </div>
            <p className="ws-hint">{t("Mất link thì không vào lại được (máy chủ không giữ khoá) — link của bạn đã lưu trên máy này ở mục “Phòng của bạn”.",
                                      "Lose the link and you can't get back in (the server doesn't keep keys) — yours is saved on this device under “Your rooms”.")}</p>
          </section>
        )}

        {mine.length > 0 && (
          <section className="bat-card">
            <h2>{t("Phòng của bạn trên máy này", "Your rooms on this device")}</h2>
            <ul className="dl-list">
              {mine.map((d) => (
                <li key={`${d.id}-${d.role}`}>
                  <Link href={`/giao-dich/${d.id}#k=${encodeURIComponent(d.key)}`}>{d.title || `${d.lat.toFixed(5)}, ${d.lon.toFixed(5)}`}</Link>
                  <small>{d.role === "buyer" ? t("bạn là người mua", "you're the buyer") : t("bạn là người bán", "you're the seller")} · {vnStamp(d.at, lang === "en")}</small>
                  {d.role === "buyer" && d.invite && (
                    <button type="button" className="bat-btn ghost" onClick={() => copy(`inv-${d.id}`, dealLink(location.origin, d.id, d.invite!))}>
                      <Copy size={14} aria-hidden="true" /> {copied === `inv-${d.id}` ? t("Đã chép link mời", "Invite link copied") : t("Chép link mời người bán", "Copy the seller's invite link")}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </AppShell>
  );
}
