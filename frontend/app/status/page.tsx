"use client";
import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";

/**
 * P5 — trạng thái hệ thống CÔNG KHAI, không cần đăng nhập. /api/health đã có
 * sẵn từ N1 (banner SMTP ở /forgot) nhưng chưa ai xem được nó ở dạng người đọc
 * được — trang này chỉ trình bày lại, không thêm logic mới phía máy chủ.
 */

import AppShell from "@/components/AppShell";
import { useEffect, useState } from "react";
import Link from "next/link";
import { getHealth, type HealthStatus } from "@/lib/api";
import { useLang } from "@/lib/i18n";

function when(iso: string | null | undefined, lang: "vi" | "en"): string {
  if (!iso) return lang === "vi" ? "chưa từng" : "never";
  return new Date(iso).toLocaleString(lang === "vi" ? "vi-VN" : "en-US", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export default function StatusPage() {
  const { t, lang } = useLang();
  const [h, setH] = useState<HealthStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [at, setAt] = useState<Date | null>(null);

  function load() {
    getHealth().then((r) => { setH(r); setAt(new Date()); setErr(null); })
      .catch((e) => setErr(e.message));
  }
  useEffect(() => {
    load();
    // Tự làm mới mỗi phút — nhưng CHỈ khi tab đang hiện. 28/10/2026: Render tạm ngưng cả web lẫn API vì hết 750 giờ
    // miễn phí/tháng; một tab /status để mở nền gọi API mỗi phút là đủ giữ API thức 24/24 (máy chỉ ngủ sau 15 phút yên).
    const id = setInterval(() => { if (document.visibilityState === "visible") load(); }, 60_000);
    return () => clearInterval(id);
  }, []);

  const ok = h?.status === "ok";
  // Kiểm 25/10/2026: nguồn chính bị chặn mà dự phòng còn chạy → KHÔNG gọi là "suy giảm" (số liệu vẫn thật).
  const fb = h?.status === "fallback";
  const fbVerified = fb && Object.values(h?.quota.fallback ?? {}).every((v) => v.state === "ok");
  const VIA: Record<string, string> = { "api.met.no": "MET Norway" };

  return (
    <AppShell>

      <main className="doc-body" style={{ maxWidth: 640 }}>
        <h1>{t("Trạng thái hệ thống", "System status")}</h1>
        {h?.version && <p className="ws-hint">{t(`TerraTwin phiên bản ${h.version}`, `TerraTwin version ${h.version}`)} · <a href="https://github.com/annguyen210/TerraTwin/blob/main/CHANGELOG.md">{t("ghi chú phát hành", "release notes")}</a></p>}

        {err && (
          <p className="ws-err">
            <AlertTriangle size={15} strokeWidth={1.9} aria-hidden="true" className="ui-ic" /> {t("Không tải được trạng thái — có thể máy chủ đang khởi động lại (gói miễn phí ngủ sau 15 phút không dùng).",
                  "Couldn't load status — the server may be cold-starting (free tier sleeps after 15 min idle).")}
          </p>
        )}
        {!h && !err && <p className="ws-hint">{t("Đang tải…", "Loading…")}</p>}

        {h && (
          <>
            <div style={{
              display: "flex", alignItems: "center", gap: 10, margin: "16px 0",
              padding: "14px 18px", borderRadius: 12,
              background: ok ? "rgba(62,203,131,.08)" : fb ? "rgba(61,143,196,.10)" : "rgba(224,164,74,.08)",
              border: `1px solid ${ok ? "rgba(62,203,131,.3)" : fb ? "rgba(61,143,196,.35)" : "rgba(224,164,74,.3)"}`,
            }}>
              <span aria-hidden="true" style={{ display: "inline-flex", color: ok ? "var(--ok)" : fb ? "var(--water)" : "var(--warn)" }}>{ok ? <CheckCircle2 size={22} strokeWidth={1.9} /> : fb ? <RefreshCw size={22} strokeWidth={1.9} /> : <AlertTriangle size={22} strokeWidth={1.9} />}</span>
              <b style={{ fontSize: "1.05rem" }}>
                {ok ? t("Mọi thứ bình thường", "All systems normal")
                  : fb ? (fbVerified
                      ? t("Đang dùng nguồn dự phòng (MET Norway) — số liệu vẫn thật", "Using the backup source (MET Norway) — data is still real")
                      : t("Nguồn chính bị chặn — dự báo tự chuyển sang nguồn dự phòng (MET Norway)", "Primary source blocked — forecasts switch to the backup source (MET Norway)"))
                  : t("Đang suy giảm — nguồn dữ liệu bị chặn và không có dự phòng chạy được", "Degraded — a data source is blocked with no working backup")}
              </b>
            </div>

            <table className="ws-table">
              <tbody>
                <tr>
                  <td>{t("Rà soát cảnh báo gần nhất", "Last alert sweep")}</td>
                  <td>{when(h.radar.last_sweep_at, lang)}</td>
                </tr>
                <tr>
                  <td>{t("Gửi email (quên mật khẩu, xác thực)", "Email delivery (reset, verification)")}</td>
                  <td>{!h.email.smtp_configured
                    ? t("chưa cấu hình — xem /forgot", "not configured — see /forgot")
                    : h.email.email_verification_works
                      ? t("hoạt động", "working")
                      : t("lần gửi gần nhất bị lỗi", "last send failed")}</td>
                </tr>
                {/* Kiểm A–Z 21/11/2026, P1-2: ghi rõ gói thời tiết đang dùng — gói miễn phí Open-Meteo chỉ cho phi thương mại;
                    phải có khoá thương mại trước khi thu tiền (chủ dự án hoãn mua — không tự mua). */}
                <tr>
                  <td>{t("Gói dữ liệu thời tiết (Open-Meteo)", "Weather data plan (Open-Meteo)")}</td>
                  <td>{h.weather_data_plan?.plan === "commercial"
                    ? t("thương mại (có khoá)", "commercial (key set)")
                    : t("miễn phí, chỉ cho phi thương mại — phải có khoá thương mại trước khi thu tiền",
                        "free, non-commercial only — a commercial key is required before charging users")}</td>
                </tr>
                <tr>
                  <td>{t("Nguồn dữ liệu hết hạn mức", "Data sources over quota")}</td>
                  <td>{h.quota.exhausted.length === 0
                    ? t("không có", "none")
                    : h.quota.exhausted.map((x) => {
                        const f = h.quota.fallback?.[x];
                        return f ? `${x} (${t("đang dùng dự phòng", "using backup")} ${VIA[f.via] ?? f.via})` : x;
                      }).join(", ")}</td>
                </tr>
                <tr>
                  <td>{t("Số mô-đun đang chạy", "Modules running")}</td>
                  <td>{h.modules}</td>
                </tr>
                {h.signing && (
                  <tr>
                    <td>{t("Khoá ký Hồ sơ đất số", "Land dossier signing key")}</td>
                    <td>{h.signing.source === "env"
                      ? t("từ biến môi trường (không nằm trong CSDL)", "from environment (not in the database)")
                      : h.signing.source === "auto-db"
                        ? t("tự sinh, lưu trong CSDL — ai sửa được CSDL cũng ký lại được", "auto-generated, stored in the database — anyone who can edit the database can re-sign")
                        : t("chưa có — hồ sơ đầu tiên sẽ tự sinh khoá trong CSDL", "none yet — the first dossier will auto-generate a key in the database")}</td>
                  </tr>
                )}
                {h.llm && (
                  <tr>
                    <td>{t("Trợ lý LLM", "LLM assistant")}</td>
                    <td>{h.llm.available
                      ? t(`bật · ${h.llm.vendor ?? h.llm.provider} · ${h.llm.model} · đọc ảnh sổ: ${h.llm.vision ? `bật (${h.llm.vision_model ?? h.llm.model})` : "tắt"} · micro dự phòng: ${h.llm.asr ? `bật (${h.llm.asr_model})` : "tắt"}`,
                          `on · ${h.llm.vendor ?? h.llm.provider} · ${h.llm.model} · document photo reading: ${h.llm.vision ? `on (${h.llm.vision_model ?? h.llm.model})` : "off"} · fallback voice input: ${h.llm.asr ? `on (${h.llm.asr_model})` : "off"}`)
                      : t("tắt — trợ lý trả lời theo luật viết sẵn, mọi con số do mô hình đo", "off — rule-based assistant; every number comes from the measured models")}
                      {h.llm.available && h.llm.last_call && (h.llm.last_call.ok
                        ? t(" · lần gọi gần nhất: thành công", " · last call: succeeded")
                        : t(` · lần gọi gần nhất lỗi: ${h.llm.last_call.error ?? ""}`, ` · last call failed: ${h.llm.last_call.error ?? ""}`))}</td>
                  </tr>
                )}
                {h.field_photos && (
                  <tr>
                    <td>{t("Ảnh thực địa trong CSDL", "Field photos in the database")}</td>
                    <td>{h.field_photos.count} {t("ảnh", "photos")} · {(h.field_photos.bytes / 1024 / 1024).toFixed(1)} / {h.field_photos.max_mb} MB
                      {h.field_photos.avg_kb != null && <> · {t("trung bình", "average")} {h.field_photos.avg_kb} KB</>}
                      {" · "}{t(`tối đa ${h.field_photos.per_user_limit} ảnh/tài khoản`, `max ${h.field_photos.per_user_limit} per account`)}</td>
                  </tr>
                )}
              </tbody>
            </table>

            <p className="ws-hint" style={{ marginTop: 14 }}>
              {t("Hạn mức nguồn dữ liệu tự đặt lại sau vài giờ — không phải máy chủ chết.",
                 "Data-source quotas reset within hours on their own — not a server outage.")}
              {" "}{t("Nguồn dữ liệu miễn phí có thể bị chặn tạm thời khi cả hệ thống dùng chung vượt hạn mức ngày.",
                      "Free data sources can be rate-limited temporarily when shared daily quotas are exceeded.")}
            </p>
          </>
        )}

        {at && (
          <p className="ws-hint" style={{ marginTop: 20 }}>
            {t("Cập nhật lúc", "Updated at")} {at.toLocaleTimeString(lang === "vi" ? "vi-VN" : "en-US")}
            {" · "}
            <button className="doc-link-btn" onClick={load}>{t("làm mới", "refresh")}</button>
          </p>
        )}
      </main>
    </AppShell>
  );
}
