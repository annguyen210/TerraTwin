import { computeRetry, getRetry, isComputePost, NetworkError, offlineMessage } from "./retry";
import { browserTrackEnv, rememberRole, shouldTrack } from "./track";
export const BASE = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";

// Lệnh ghi (POST…) không thử lại (gửi lại có thể làm hai lần) nhưng lỗi mạng vẫn phải là câu người đọc hiểu — trước đây
// ô "Danh mục thửa" hiện nguyên "Failed to fetch" tiếng Anh lúc máy chủ khởi động lại (góp ý dùng thử 7/11/2026).
// POST CHỈ TÍNH TOÁN (retry.COMPUTE_POST) thì chờ máy chủ thức ~75 giây rồi mới báo (kiểm A–Z 21/11/2026, P0-2).
export async function apiFetch(input: string, init?: RequestInit): Promise<Response> {
  if (init && isComputePost(input, init.method)) return computeRetry(input, init, { lang: curLang() });
  try {
    return await fetch(input, init);
  } catch (e) {
    if ((e as Error)?.name === "AbortError") throw e;
    throw new NetworkError(offlineMessage(curLang()));
  }
}

// Đánh thức máy chủ ngay khi mở trang (kiểm A–Z 21/11/2026, P0-2): lúc người dùng đọc xong trang đầu và bấm nút đầu
// tiên thì máy chủ đã thức. Gọi /api/live (async, không CSDL, không gọi ra ngoài) — nhẹ hơn /api/health mà vẫn đánh thức
// như nhau. Nuốt mọi lỗi: đánh thức là việc phụ, không được làm hỏng trang.
export async function wakeServer(): Promise<boolean> {
  try {
    const r = await getRetry(`${BASE}/api/live`, { cache: "no-store" }, { lang: curLang() });
    return r.ok;
  } catch {
    return false;
  }
}

// Ngôn ngữ hiện tại để gửi cho máy chủ (nội dung động: tên mô-đun, headline,
// recommendation…). LangProvider lưu vào localStorage "terratwin_lang".
export function curLang(): string {
  if (typeof window === "undefined") return "vi";
  try { return localStorage.getItem("terratwin_lang") === "en" ? "en" : "vi"; }
  catch { return "vi"; }
}
const _lp = (extra = ""): string => `${extra ? extra + "&" : "?"}lang=${curLang()}`;

// N6 — đếm sự kiện ẨN DANH. Fire-and-forget: không await, không chặn UI, nuốt
// mọi lỗi (đo lường KHÔNG bao giờ được làm hỏng luồng chính), không gửi gì định
// danh. Backend chỉ nhận sáu tên hợp lệ; tên lạ bị bỏ qua.
export function trackEvent(name: string, meta?: Record<string, unknown>) {
  // Kiểm A–Z lần 2 (22/11/2026): không đếm máy chạy thử, cờ E2E, tài khoản quản trị (lib/track.ts).
  if (!shouldTrack(browserTrackEnv())) return;
  try {
    void fetch(`${BASE}/api/events`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, meta }),
      keepalive: true,
    }).catch(() => {});
  } catch {
    /* im lặng */
  }
}

// Trích thông điệp lỗi dễ hiểu từ phản hồi FastAPI:
//  - HTTPException  → { detail: "..." }
//  - Lỗi validate   → { detail: [{ msg, loc }] }  (vd toạ độ ngoài Việt Nam)
export async function errMessage(r: Response, fallback: string): Promise<string> {
  try {
    const d = await r.json();
    if (typeof d?.detail === "string") return d.detail;
    if (typeof d?.detail?.message === "string") return d.detail.message;
    if (Array.isArray(d?.detail) && d.detail[0]?.msg) {
      return d.detail[0].msg.replace(/^Value error,\s*/, "");
    }
  } catch {
    /* ignore */
  }
  return fallback;
}

export type ModuleInfo = {
  id: string;
  name: string;
  group: string;
  status: string;
  icon: string;
  data_sources: string[];
  users: string[];
  description: string;
  heavy?: boolean;
  // false = mô-đun thông tin/cơ hội (điện mặt trời, năng suất, carbon…): risk_level
  // là mức trên thang RIÊNG của nó, không phải nguy hiểm — xem lib/riskScale.ts.
  threat?: boolean;
};

export type ForecastPoint = {
  day: number;
  date: string;
  value: number;
  unit: string;
  risk: string;
};

export type Assessment = {
  module_id: string;
  module_name: string;
  location: { lat: number; lon: number };
  status: string;
  risk_level: string;
  headline: string;
  detail: string;
  recommendation: string;
  confidence?: number;
  confidence_low?: number;
  confidence_high?: number;
  is_real?: boolean;
  score?: number;
  metrics?: Record<string, number>;
  forecast: ForecastPoint[];
  data_sources: string[];
};

export type TerraScore = { scope?: string;
  location: { lat: number; lon: number };
  region?: RegionInfo;
  score: number | null;           // null = không chấm (mặt nước, ngoài phạm vi, thiếu dữ liệu thật)
  grade: string;
  summary: string;
  breakdown: Record<string, number>;
  real_data_ratio?: number;
  // Mối đe doạ ngoài 5 hiểm hoạ thời tiết (vd lũ từ thượng nguồn), nguy hiểm trước — kiểm A–Z lần 2, 22/11/2026
  other_threats?: { id: string; name: string; risk_level: "danger" | "warning" }[];
  // Kiểm A–Z lần 3: mối quan sát/cố định (dòng riêng) + hiểm hoạ thời tiết đang cảnh báo (thẻ không được "yên").
  observed_threats?: { id: string; name: string; risk_level: string; kind: string; headline: string }[];
  hazard_alerts?: { id: string; name: string; risk_level: string }[];
  // Hiểm hoạ chỉ có ƯỚC LƯỢNG chưa hiệu chỉnh (mặn) đang ở mức cảnh báo — không vào điểm (kiểm A–Z 24/11/2026).
  estimate_alerts?: { id: string; name: string; risk_level: string }[];
};

export type BacktestEvent = {
  id: string;
  label: string;
  module: string;
  note: string;
};

export type BacktestPoint = {
  date: string;
  value: number;
  precip: number;
  warning?: boolean;
  danger: boolean;
};

export type AlarmRate = {
  windows: number;
  alarms: number;
  alarm_rate_pct: number;
  threshold: number;
};

export type BacktestResult = {
  event_id: string;
  label: string;
  module: string;
  note: string;
  available: boolean;
  message?: string;
  location?: { lat: number; lon: number };
  event_date?: string;
  terrain?: string;
  threshold?: number;
  threshold_warning?: number;
  lead_days?: number | null;
  lead_days_warning?: number | null;
  success?: boolean;
  verdict?: string;
  peak?: BacktestPoint;
  first_danger?: BacktestPoint | null;
  first_warning?: BacktestPoint | null;
  series?: BacktestPoint[];
  alarm_rate?: AlarmRate | null;
  alarm_rate_warning?: AlarmRate | null;
  honesty_note?: string;
  data_source?: string;
};

export type KnowledgeCitation = {
  id: number;
  title: string;
  author_name: string;
  similarity_pct: number;
  distance_km: number;
};
export type CopilotAnswer = {
  answer: string;
  used_modules: string[];
  llm?: boolean;
  knowledge_used?: KnowledgeCitation[];
  // Công cụ trợ lý tự gọi (nâng cấp 25/11/2026).
  tools?: { tool: string; label: string; args?: Record<string, unknown>; ok: boolean; ms?: number | null }[];
};

export async function getModules(): Promise<ModuleInfo[]> {
  return publicJson<ModuleInfo[]>(`/api/modules${_lp()}`, "Không tải được danh sách mô-đun");
}

export async function assess(
  moduleId: string,
  lat: number,
  lon: number,
  areaHa?: number,
): Promise<Assessment> {
  const body: Record<string, number> = { lat, lon };
  if (areaHa != null) body.area_ha = areaHa;
  const r = await apiFetch(`${BASE}/api/assess/${moduleId}${_lp()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không lấy được đánh giá"));
  return r.json();
}

export async function getTerraScore(lat: number, lon: number): Promise<TerraScore> {
  const r = await apiFetch(`${BASE}/api/terrascore${_lp()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lat, lon }),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không lấy được TerraScore"));
  return r.json();
}

export async function askCopilot(
  question: string,
  lat: number,
  lon: number,
): Promise<CopilotAnswer> {
  const r = await apiFetch(`${BASE}/api/copilot${_lp()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, location: { lat, lon } }),
  });
  if (!r.ok) throw new Error("Không hỏi được trợ lý");
  return r.json();
}

export type ScanModule = {
  id: string;
  // "ok" | "need_data" | "out_of_scope" | "pending"
  status?: string;
  confidence?: number | null;
  name: string;
  icon: string;
  group: string;
  risk_level: string;
  headline: string;
  recommendation: string;
  is_real: boolean;
  threat?: boolean;
  score?: number;
  spark?: number[];
  unit?: string | null;
  peak?: number | null;
};

export type RegionInfo = {
  kind: "land" | "sea" | "inland_water" | "foreign" | "unknown";
  serviceable: boolean;
  elevation_m?: number | null;
  land_neighbours?: number | null;
  country?: string | null;
  in_vietnam?: boolean | null;
  note?: string | null;
  caveat?: string | null;
  water?: { worldcover_water_pct?: number; radar_baseline_db?: Record<string, number>; why: string[] } | null;
};

export type ScanResult = {
  location: { lat: number; lon: number };
  region?: RegionInfo;
  terrascore: TerraScore;
  modules: ScanModule[];
  alerts: ScanModule[];
  real_data_ratio: number;
  generated_at: string;
  // Mô-đun "nặng" (quét cả một vùng) bị bỏ qua trong lượt toàn cảnh — khai báo
  // ra chứ không giấu, để người dùng biết còn thứ gì cần mở riêng.
  skipped_heavy?: string[];
};

export type ScenarioPoint = {
  day: number;
  date: string;
  value: number;
  risk: string;
};

export type ScenarioResult = {
  label: string;
  rain_mult: number;
  temp_delta: number;
  peak: number;
  first_danger_date?: string | null;
  series: ScenarioPoint[];
};

export type WhatIfResult = {
  module_id: string;
  module_name: string;
  location: { lat: number; lon: number };
  unit: string;
  safe: number;
  warning: number;
  is_real: boolean;
  note: string;
  scenarios: ScenarioResult[];
};

export const WHATIF_MODULES = ["drought", "flood", "wildfire", "landslide"];

export async function scanAll(
  lat: number,
  lon: number,
  areaHa?: number,
  deep = false,
): Promise<ScanResult> {
  const body: Record<string, number> = { lat, lon };
  if (areaHa != null) body.area_ha = areaHa;
  const r = await apiFetch(`${BASE}/api/scan${_lp(deep ? "?deep=true" : "")}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không quét được toàn cảnh"));
  return r.json();
}

export async function runWhatIf(
  moduleId: string,
  lat: number,
  lon: number,
): Promise<WhatIfResult> {
  const r = await apiFetch(`${BASE}/api/whatif/${moduleId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lat, lon }),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không chạy được kịch bản what-if"));
  return r.json();
}

// ---- S07 Causal Explain ----
export type ExplainFactor = {
  factor: string;
  peak_without: number;
  contribution: number;
  share_pct: number;
  note: string;
};

export type ExplainResult = {
  module_id: string;
  module_name: string;
  unit: string;
  available: boolean;
  message?: string;
  peak?: number;
  peak_date?: string | null;
  terrain?: string;
  headline?: string;
  factors: ExplainFactor[];
  wettest_day?: { date: string; precip_mm: number };
  method?: string;
};

// ---- S03 Goal-Seek ----
export type GoalLever = {
  lever: string;
  kind: string;
  feasible: boolean;
  answer: string;
  value: number | null;
};

export type GoalSeekResult = {
  module_id: string;
  module_name: string;
  unit: string;
  available: boolean;
  message?: string;
  current_peak?: number;
  target?: number;
  safe_now?: boolean;
  headline?: string;
  levers: GoalLever[];
  combined?: { answer: string } | null;
  method?: string;
};

// ---- S02 Time Machine ----
export type TimeMachineMember = {
  year: number;
  peak: number;
  rain_total_mm: number;
  danger: boolean;
  warning: boolean;
};

export type TimeMachineResult = {
  module_id: string;
  module_name: string;
  unit: string;
  available: boolean;
  message?: string;
  years?: number;
  from_year?: number;
  to_year?: number;
  prob_danger_pct?: number;
  prob_warning_pct?: number;
  p10?: number;
  p50?: number;
  p90?: number;
  current_peak?: number | null;
  current_rank_pct?: number | null;
  worst_year?: { year: number; peak: number; rain_total_mm: number };
  best_year?: { year: number; peak: number; rain_total_mm: number };
  headline?: string;
  members: TimeMachineMember[];
  threshold_warning?: number;
  method?: string;
};

// ---- C10 Anomaly ----
export type AnomalyMetric = {
  key: string;
  label: string;
  unit: string;
  current: number;
  normal_mean: number;
  normal_std: number;
  z_score: number | null;
  percentile: number;
  level: string;
  verdict: string;
  alert: boolean;
};

export type AnomalyResult = {
  available: boolean;
  message?: string;
  years?: number;
  from_year?: number;
  to_year?: number;
  headline?: string;
  metrics: AnomalyMetric[];
  method?: string;
};

// ---- Tài khoản & thửa đất (thay localStorage) ----
// N8 — ba mục đích tách riêng: nhận cảnh báo · góp quan sát · phục vụ nghiên cứu.
export type AuthUser = {
  id: number; email: string; name: string; role?: string; email_verified?: boolean;
  totp_enabled?: boolean;
  consent_alerts?: boolean; consent_observations?: boolean; consent_research?: boolean;
  coop_code?: string; share_with_coop?: boolean;   // Đ11
};
export type TokenResponse = { access_token: string; user: AuthUser };

export type ServerPlot = {
  id: number;
  name: string;
  /** Mã định danh địa điểm 12 chữ số (Nghị định 326/2026) do người dùng khai — "" nếu chưa khai. */
  location_code?: string;
  /** Sổ tay thửa (23/12/2026): false = không gửi cảnh báo của thửa này ra kênh ngoài (vẫn lưu trong app). */
  alerts_on?: boolean;
  lat: number;
  lon: number;
  area_ha: number | null;
  score: number | null;
  grade: string | null;
  // P1-6: giờ chấm hạng (rà soát nền chấm lại); null = chưa chấm
  scored_at?: string | null;
  created_at: string;
};

const TOKEN_KEY = "terratwin_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(t: string | null) {
  if (typeof window === "undefined") return;
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event("tt-auth"));     // đăng nhập ngay trong trang (vd. xác nhận đợt nước) → thanh trên cập nhật theo
}

function authHeaders(): Record<string, string> {
  const t = getToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
}

async function authed<T>(
  path: string,
  init: RequestInit,
  err: string,
): Promise<T> {
  const r = await apiFetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(init.headers as Record<string, string> | undefined),
    },
  });
  if (r.status === 401) {
    setToken(null);
    throw new Error("Phiên đăng nhập đã hết hạn — vui lòng đăng nhập lại.");
  }
  if (!r.ok) throw new Error(await errMessage(r, err));
  return r.status === 204 ? (undefined as T) : r.json();
}

export function register(email: string, password: string, name: string) {
  return authed<TokenResponse>("/api/auth/register",
    { method: "POST", body: JSON.stringify({ email, password, name }) },
    "Không đăng ký được");
}

/** GĐ7 — tài khoản bật hai lớp: lỗi mang cờ otpRequired để form hiện ô nhập mã 6 số. */
export type LoginError = Error & { otpRequired?: boolean };
export async function login(email: string, password: string, otp?: string): Promise<TokenResponse> {
  const r = await apiFetch(`${BASE}/api/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(otp ? { email, password, otp } : { email, password }),
  });
  if (!r.ok) {
    const e: LoginError = new Error(await errMessage(r, "Không đăng nhập được"));
    e.otpRequired = r.status === 401 && r.headers.get("x-otp-required") === "1";
    throw e;
  }
  return r.json();
}

/** 6/12/2026 — đăng nhập bằng Google (OIDC). Client ID là thông tin công khai; nút chỉ hiện khi máy chủ đã cấu hình. */
export async function googleConfig(): Promise<{ enabled: boolean; client_id: string | null }> {
  const r = await apiFetch(`${BASE}/api/auth/google/config`);
  if (!r.ok) return { enabled: false, client_id: null };
  return r.json();
}
export async function loginGoogle(credential: string, otp?: string): Promise<TokenResponse> {
  const r = await apiFetch(`${BASE}/api/auth/google`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(otp ? { credential, otp } : { credential }),
  });
  if (!r.ok) {
    const e: LoginError = new Error(await errMessage(r, "Không đăng nhập được bằng Google"));
    e.otpRequired = r.status === 401 && r.headers.get("x-otp-required") === "1";
    throw e;
  }
  return r.json();
}

export type TwoFaSetup = { secret: string; otpauth_uri: string; qr: string | null };
export function twoFaSetup() {
  return authed<TwoFaSetup>("/api/auth/2fa/setup", { method: "POST" }, "Không bắt đầu được thiết lập hai lớp");
}
export function twoFaEnable(code: string) {
  return authed<{ enabled: boolean; recovery_codes: string[]; note: string }>("/api/auth/2fa/enable",
    { method: "POST", body: JSON.stringify({ code }) }, "Không bật được xác thực hai lớp");
}
export function twoFaDisable(password: string, code: string) {
  return authed<{ enabled: boolean }>("/api/auth/2fa/disable",
    { method: "POST", body: JSON.stringify({ password, code }) }, "Không tắt được xác thực hai lớp");
}

export function fetchMe(timeoutMs?: number) {
  // timeoutMs: máy chủ đang thức dậy thì /api/auth/me có thể treo cả phút (kiểm 18/11/2026) — cắt để người gọi thử lại.
  return authed<AuthUser>("/api/auth/me",
    { method: "GET", ...(timeoutMs ? { signal: AbortSignal.timeout(timeoutMs) } : {}) }, "Không lấy được tài khoản")
    .then((u) => { rememberRole((u as { role?: string }).role); return u; });   // quản trị viên không vào phễu (lib/track.ts)
}

/** Đọc tài khoản, THỬ LẠI khi máy chủ miễn phí đang thức (mạng lỗi / 5xx / hết giờ) — tối đa ~90 s (29/11/2026).
 *  Kiểm trên Chrome: đã đăng nhập mà trang đầu hiện "Đăng nhập" vì /api/auth/me hỏng đúng một lần lúc máy chủ ngủ.
 *  401 thì dừng ngay: authed() đã xoá token (phiên hết hạn thật). */
export async function fetchMeRetry(maxMs = 90_000): Promise<AuthUser> {
  const t0 = Date.now();
  let wait = 3000;
  for (;;) {
    try {
      return await fetchMe(20_000);
    } catch (e) {
      if (!getToken() || Date.now() - t0 > maxMs) throw e;
      await new Promise((r) => setTimeout(r, wait));
      wait = Math.min(wait * 1.6, 15_000);
    }
  }
}

export function listPlots() {
  return authed<ServerPlot[]>("/api/plots", { method: "GET" },
    "Không tải được danh mục thửa đất");
}

export function savePlot(
  name: string,
  lat: number,
  lon: number,
  areaHa?: number,
  score?: number,
  grade?: string,
) {
  const location: Record<string, number> = { lat, lon };
  if (areaHa != null) location.area_ha = areaHa;
  return authed<ServerPlot>("/api/plots",
    { method: "POST", body: JSON.stringify({ name, location, score, grade }) },
    "Không lưu được thửa đất");
}

/** Đổi tên một thửa đã lưu (chỉ tên — không đụng điểm, hạng, giờ chấm). */
export function renamePlot(id: number, name: string) {
  return authed<ServerPlot>(`/api/plots/${id}/name`, { method: "PATCH", body: JSON.stringify({ name }) }, "Không đổi được tên thửa");
}

// Việc đồng 7 ngày tới (24/12/2026) — backend services/field_week.py
export type FieldWeekDay = { date: string; label: string; precip_mm: number | null; tmax_c: number | null;
  spray: "ok" | "avoid" | "cool" | "unknown"; spray_why: string; fertilize: "ok" | "avoid" | "unknown"; fertilize_why: string;
  irrigate: boolean | null };
export type FieldWeek = { available: boolean; message?: string; n_days?: number; days: FieldWeekDay[]; summary: string[]; note: string;
  source?: string; rules?: { spray_rain_mm: number; hot_c: number; fertilize_rain_2d_mm: number; harvest_rain_mm: number; irrigate_balance_mm: number } };
export function getFieldWeek(lat: number, lon: number) {
  return getJson<FieldWeek>(`/api/field-week?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được việc đồng 7 ngày");
}

/** Bật / tắt gửi cảnh báo của một thửa ra kênh ngoài (sổ tay thửa, 23/12/2026). */
export function setPlotAlerts(id: number, on: boolean) {
  return authed<ServerPlot>(`/api/plots/${id}/alerts`, { method: "PATCH", body: JSON.stringify({ on }) }, "Không đổi được cài đặt cảnh báo");
}

/** Khai / sửa / xoá ("") mã định danh địa điểm 12 chữ số của một thửa đã lưu. */
export function setPlotLocationCode(id: number, code: string) {
  return authed<ServerPlot>(`/api/plots/${id}/location-code?lang=${curLang()}`,
    { method: "PATCH", body: JSON.stringify({ location_code: code }) }, "Không lưu được mã định danh");
}

export function deletePlot(id: number) {
  return authed<void>(`/api/plots/${id}`, { method: "DELETE" },
    "Không xóa được thửa đất");
}

// N1 — quên / đặt lại / đổi mật khẩu.
export function forgotPassword(email: string) {
  return postJson<{ message: string; dev_link?: string }>(
    "/api/auth/forgot", { email }, "Không gửi được yêu cầu");
}
export function resetPassword(token: string, password: string) {
  return postJson<{ message: string }>(
    "/api/auth/reset", { token, password }, "Không đặt lại được mật khẩu");
}
export function changePassword(oldPassword: string, newPassword: string) {
  return authed<{ message: string }>("/api/auth/change-password",
    { method: "POST", body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }) },
    "Không đổi được mật khẩu");
}

// N8 — đổi lựa chọn đồng ý theo từng mục đích. Chỉ gửi trường muốn đổi.
export function updateConsent(consent: {
  consent_alerts?: boolean; consent_observations?: boolean; consent_research?: boolean;
}) {
  return authed<AuthUser>("/api/account/consent",
    { method: "PUT", body: JSON.stringify(consent) },
    "Không lưu được lựa chọn đồng ý");
}

// N1 — xác thực email.
export function verifyEmail(token: string) {
  return postJson<{ message: string; already_verified: boolean }>(
    "/api/auth/verify-email", { token }, "Không xác thực được email");
}
export function resendVerification() {
  return authed<{ message: string; sent: boolean }>("/api/auth/resend-verification",
    { method: "POST" }, "Không gửi lại được liên kết xác thực");
}

// M5 — "bạn đã góp N quan sát · khu vực của bạn đã được xác minh M lần" trên
// trang cá nhân. Số thật lấy từ Observation/Alert của chính người dùng.
export type Contribution = { observations_contributed: number; alerts_verified: number; alerts_hit: number };
export function getContribution() {
  return authed<Contribution>("/api/account/contribution", { method: "GET" },
    "Không tải được đóng góp của bạn");
}

// Quyền riêng tư: xuất toàn bộ dữ liệu / xoá tài khoản.
export function exportMyData() {
  return authed<Record<string, unknown>>("/api/account/export", { method: "GET" },
    "Không xuất được dữ liệu");
}
export function deleteMyAccount() {
  return authed<void>("/api/account", { method: "DELETE" },
    "Không xoá được tài khoản");
}

// Đ12 — nhật ký kiểm toán: hoạt động nhạy cảm gần đây trên CHÍNH tài khoản này.
export type AuditEntry = {
  at: string; action: string; label: string; detail: string;
};
export function getAccountAudit(limit = 50) {
  return authed<{ entries: AuditEntry[] }>(
    `/api/account/audit?limit=${limit}`, { method: "GET" },
    "Không tải được nhật ký tài khoản");
}

// Trang "Tài khoản của tôi" — thông tin, vai trò bằng lời, dữ liệu đang có, mục gần đây.
export type AccountSummary = {
  account: AuthUser & { created_at: string | null; morning_brief: boolean };
  role: { id: string; name: string; can: string };
  counts: Record<string, number>;
  recent_dossiers: { id: string; seq: number; issued_at: string; kind: string; where: string }[];
  recent_plots: { id: number; name: string; lat: number; lon: number; created_at: string }[];
};
export function getAccountSummary() {
  return authed<AccountSummary>("/api/account/summary", { method: "GET" }, "Không tải được thông tin tài khoản");
}

// ---- C06 Heatmap ----
export type HeatCell = {
  lat: number;
  lon: number;
  value: number | null;
  risk: string;
  // Màu do người gọi chỉ định — bản đồ NGÀY ĐẾN mã hoá thời điểm bằng màu,
  // không phải mức độ, nên không dùng được thang màu rủi ro.
  color?: string;
};

export type HeatmapResult = {
  module_id: string;
  module_name: string;
  unit: string;
  center: { lat: number; lon: number };
  radius_km: number;
  side: number;
  cells: HeatCell[];
  cell_dlat: number;
  cell_dlon: number;
  calibrated: boolean;
  safe: number;
  warning: number;
  n_danger: number;
  n_warning: number;
  hottest: HeatCell | null;
  headline: string;
  cached: boolean;
  caveat: string;
  method: string;
};

export function runHeatmap(
  moduleId: string,
  lat: number,
  lon: number,
  side = 7,
  radiusKm = 8,
) {
  return postJson<HeatmapResult>(
    `/api/heatmap/${moduleId}?side=${side}&radius_km=${radiusKm}`,
    { lat, lon },
    "Không dựng được bản đồ nhiệt",
  );
}

// ---- C02 + C06 Dòng thời gian rủi ro trên lưới ----
export type TimelineCell = {
  lat: number;
  lon: number;
  values: number[] | null;
  arrival_day: number | null;
  days_over: number;
};
export type TimelineScenario = {
  label: string;
  rain_mult: number;
  temp_delta: number;
  cells: TimelineCell[];
  n_over_by_day: number[];
  first_arrival_day: number | null;
  cells_affected: number;
  max_days_over: number;
};
export type TimelineResolution = {
  cell_km: number;
  effective_km: number;
  native_weather_km: number;
  oversampled: boolean;
  cells_per_data_pixel: number | null;
  note: string;
  why: string;
};
export type TimelineResult = {
  available: boolean;
  message?: string;
  module_id?: string;
  module_name?: string;
  unit?: string;
  center?: { lat: number; lon: number };
  radius_km?: number;
  side?: number;
  cell_dlat?: number;
  cell_dlon?: number;
  dates?: string[];
  scenarios?: TimelineScenario[];
  safe?: number;
  warning?: number;
  calibrated?: boolean;
  headline?: string;
  resolution?: TimelineResolution;
  caveat?: string;
};

export function runTimeline(
  moduleId: string, lat: number, lon: number, side = 7, radiusKm = 8,
) {
  return postJson<TimelineResult>(
    `/api/heatmap/${moduleId}/timeline?side=${side}&radius_km=${radiusKm}`,
    { lat, lon }, "Không dựng được dòng thời gian");
}

// ---- C03 / C09 hỏi bằng lời ----
export type AskResult = {
  understood: boolean;
  available?: boolean;
  question: string;
  message?: string;
  module_id?: string;
  module_name?: string;
  unit?: string;
  rain_mult?: number;
  temp_delta?: number;
  parsed_by?: string;
  baseline_peak?: number;
  scenario_peak?: number;
  delta?: number;
  risk_level?: string;
  headline?: string;
  method?: string;
  llm_available?: boolean;
};

export function runAsk(
  question: string,
  lat: number,
  lon: number,
  moduleId = "flood",
) {
  return postJson<AskResult>(`/api/ask${_lp()}`,
    { question, location: { lat, lon }, module_id: moduleId },
    "Không hỏi được");
}

// ---- C05 Proactive Radar ----
export type AlertRow = {
  id: number;
  plot_id: number | null;
  module_id: string;
  risk_level: string;
  headline: string;
  recommendation: string;
  created_at: string;
  acknowledged: boolean;
  // Quét 23/11/2026: còn hiệu lực theo lượt rà soát gần nhất + mức/tiêu đề HIỆN TẠI (bản ghi cũ giữ mức lúc ghi).
  current?: boolean;
  current_level?: string | null;
  current_headline?: string | null;
};

export type RadarRun = {
  plots_scanned: number;
  new_alerts: number;
  dedup_window_hours?: number;
  message?: string;
};

export type RadarProgress = { done: number; total: number; current: string };

type RadarJob = {
  job_id?: string;
  state?: "queued" | "running" | "done" | "error";
  progress?: RadarProgress;
  result?: RadarRun;
  message?: string;
};

// "Rà soát ngay" CHẠY NỀN: máy chủ trả job_id ngay rồi quét ở worker (3 thửa
// đo được 196–519 giây — giữ một kết nối ngần ấy thì proxy cắt). Hàm này đẩy
// việc, rồi hỏi tiến độ mỗi 3 giây cho tới khi xong; `onProgress` để giao diện
// hiện "thửa 2/3" thay vì một vòng xoay vô định mà người dùng tưởng treo.
export async function runRadar(onProgress?: (p: RadarProgress) => void): Promise<RadarRun> {
  const first = await authed<RadarRun & RadarJob>(`/api/radar/run${_lp()}`,
    { method: "POST" }, "Không chạy được rà soát");
  if (!first.job_id) return first;          // chưa có thửa / máy chủ chạy tại chỗ

  const deadline = Date.now() + 20 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 3000));
    const st = await authed<RadarJob>(`/api/radar/run/${first.job_id}`,
      { method: "GET" }, "Không hỏi được tiến độ rà soát");
    if (st.progress && onProgress) onProgress(st.progress);
    if (st.state === "done" && st.result) return st.result;
    if (st.state === "error") throw new Error(st.message || "Rà soát gặp lỗi");
  }
  throw new Error("Rà soát chạy quá lâu — kết quả vẫn sẽ hiện trong danh sách cảnh báo khi xong.");
}

export function listAlerts(unreadOnly = false, currentOnly = false) {
  return authed<AlertRow[]>(`/api/alerts?unread_only=${unreadOnly}${currentOnly ? "&current_only=true" : ""}&lang=${curLang()}`,
    { method: "GET" }, "Không tải được cảnh báo");
}

export function ackAlert(id: number) {
  return authed<AlertRow>(`/api/alerts/${id}/ack`, { method: "POST" },
    "Không đánh dấu được");
}

// ---- KHÍ HẬU 2050 (nâng cấp 24/11/2026): CMIP6 HighResMIP, 3 mô hình, delta so với 1995–2014 ----
export type ClimateIndicator = {
  id: string; name: string; unit: "days" | "mm"; how: "abs" | "pct"; base: number; future: number; delta: number;
  delta_min: number; delta_max: number; agree: boolean; change: string; trend: string; base_txt: string; future_txt: string;
};
export type Climate2050 = {
  available: boolean; message?: string; cell?: { lat: number; lon: number; size_deg: number };
  base?: string[]; future?: string[]; scenario?: string; model_names?: string[]; indicators?: ClimateIndicator[];
  sea_level?: { median_m: number; low_m: number; high_m: number; coast_km: number; elevation_m: number; text: string; source: string };
  caveats?: string[]; sources?: string[];
};
export type HighGround = {
  available: boolean; found?: boolean; message?: string; text?: string; caveat?: string; rise_m?: number; dist_m?: number;
  plot_elev?: number; target_elev?: number; target?: { lat: number; lon: number }; path?: [number, number][];
};
export function highGround(lat: number, lon: number, rise = 3) {
  // Chỗ cao gần nhất (25/11/2026): lưới 25×25 độ cao quanh thửa + Dijkstra; thửa mới ~2–5 s, đã tính thì trả ngay.
  return getJson<HighGround>(`/api/high-ground?lat=${lat}&lon=${lon}&rise=${rise}&lang=${curLang()}`, "Không tìm được chỗ cao gần nhất", 60_000);
}

export function climate2050(lat: number, lon: number) {
  // Vùng mới: hai lượt tải CMIP6 (~15–30 s); vùng đã tính trả ngay.
  return getJson<Climate2050>(`/api/climate2050?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không lấy được khí hậu 2050", 90_000);
}

async function getJson<T>(path: string, err: string, timeoutMs?: number): Promise<T> {
  const r = await getRetry(`${BASE}${path}`, { headers: authHeaders() }, { lang: curLang(), timeoutMs });
  // Kèm mã HTTP: thẻ nào gọi endpoint mới có thể tự ẩn khi máy chủ đang chạy bản CŨ chưa có endpoint đó (404) — web
  // (Vercel) và API (Render) triển khai riêng, có lúc lệch nhau (24/11/2026: web lên, API kẹt bản cũ).
  if (!r.ok) throw Object.assign(new Error(await errMessage(r, err)), { status: r.status });
  return r.json();
}

// 5/12/2026: số liệu TỔNG HỢP CÔNG KHAI đi qua bộ đệm của web (app/c/[...path]/route.ts) — trả ngay cả lúc máy chủ API
// đang ngủ (~45 giây để thức); bộ đệm lỗi thì gọi thẳng máy chủ như cũ. Chỉ dùng cho endpoint có trong ALLOW của route đó.
// Kiểm production 1/1/2027: NGAY SAU mỗi lần triển khai, bộ đệm web còn trống → lời gọi /c chờ tới 60 giây mới rơi về gọi thẳng máy chủ,
// người mở đầu tiên thấy "—" ở mọi ô số liệu (/he-thong) hơn 40 giây. Nay: bộ đệm chưa về sau PUBLIC_HEDGE_MS thì gọi thẳng máy chủ SONG
// SONG, bên nào về trước (và đúng) thì dùng.
const PUBLIC_HEDGE_MS = 5000;
async function publicJson<T>(path: string, err: string): Promise<T> {
  if (typeof window === "undefined") return getJson<T>(path, err);
  const viaCache = (async () => {
    const r = await fetch(`/c${path}`, { signal: AbortSignal.timeout(60_000) });
    if (!r.ok) throw new Error(`cache ${r.status}`);
    return (await r.json()) as T;
  })();
  const direct = new Promise<T>((resolve, reject) => {
    let started = false;                // gọi thẳng đúng MỘT lần — hết giờ chờ HOẶC bộ đệm hỏng, cái nào trước (rà mã PR #171)
    const go = () => { if (started) return; started = true; getJson<T>(path, err).then(resolve, reject); };
    const tm = setTimeout(go, PUBLIC_HEDGE_MS);
    viaCache.then(() => clearTimeout(tm), () => { clearTimeout(tm); go(); });
  });
  // cả hai hỏng → báo lỗi của lần gọi thẳng máy chủ (có lời giải thích), không gọi lần thứ ba
  return Promise.any([viaCache, direct]).catch((e: AggregateError) => { throw e.errors?.[1] ?? e; });
}

async function postJson<T>(path: string, body: unknown, err: string): Promise<T> {
  const r = await apiFetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errMessage(r, err));
  return r.json();
}

export function runExplain(moduleId: string, lat: number, lon: number) {
  return postJson<ExplainResult>(`/api/explain/${moduleId}${_lp()}`, { lat, lon },
    "Không phân tích được nguyên nhân");
}

export function runGoalSeek(moduleId: string, lat: number, lon: number) {
  return postJson<GoalSeekResult>(`/api/goalseek/${moduleId}${_lp()}`, { lat, lon },
    "Không chạy được mô phỏng ngược");
}

export function runTimeMachine(moduleId: string, lat: number, lon: number) {
  return postJson<TimeMachineResult>(`/api/timemachine/${moduleId}${_lp()}`, { lat, lon },
    "Không chạy được cỗ máy thời gian");
}

// A7 — phát hiện mất tán cây bền vững trên chuỗi NDVI theo tháng (BFAST/CUSUM).
export type ChangeDetectResult = {
  available: boolean;
  reason?: string;
  message: string;
  n_scenes?: number;
  window?: [string, string];
  change_detected?: boolean;
  change_date?: string | null;
  level_shift_ndvi?: number;
  test_statistic?: number;
  threshold?: number;
};
export function changeDetect(lat: number, lon: number, months = 24) {
  return postJson<ChangeDetectResult>(`/api/change-detect?${_lp(`months=${months}`)}`, { lat, lon },
    "Không phát hiện được biến động");
}

// A8 — tự vẽ ranh thửa bằng watershed trên độ dốc NDVI quanh điểm bấm.
export type AutoBoundaryResult = {
  available: boolean;
  reason?: string;
  message: string;
  area_ha?: number;
  pixel_size_m?: number;
  grid_size?: number;
  bbox?: [number, number, number, number];
  scene?: string;
  scene_date?: string;
  outline_rows?: [number, number, number][];
  // P1-3: khi không tách được ranh — vì sao + bước tiếp theo (vẽ tay / đi bộ GPS)
  why?: string;
  next_steps?: string[];
};
export function autoBoundary(lat: number, lon: number, bufferM = 500) {
  return postJson<AutoBoundaryResult>(`/api/auto-boundary?${_lp(`buffer_m=${bufferM}`)}`, { lat, lon },
    "Không tự vẽ được ranh thửa");
}

export function runAnomaly(lat: number, lon: number) {
  return postJson<AnomalyResult>(`/api/anomaly${_lp()}`, { lat, lon },
    "Không so sánh được với khí hậu nền");
}

export async function getBacktests(): Promise<BacktestEvent[]> {
  const r = await apiFetch(`${BASE}/api/backtest${_lp()}`);
  if (!r.ok) throw new Error("Không tải được danh sách backtest");
  return r.json();
}

export async function runBacktest(eventId: string): Promise<BacktestResult> {
  const r = await apiFetch(`${BASE}/api/backtest/${eventId}${_lp()}`);
  if (!r.ok) throw new Error("Không chạy được backtest");
  return r.json();
}

// =====================================================================
//  Các luồng trước đây chỉ có backend mà không có đường nào chạm tới từ
//  giao diện. Một luồng người dùng không bấm được thì với họ nó không tồn
//  tại — và với vòng học của phần mềm thì nó còn tệ hơn thế: S05/S09 chỉ
//  sống được nếu U04 có chỗ để người dùng gửi quan sát về.
// =====================================================================

// ---- S04 Twin Genome ----
export type GenomeFeature = { label: string; unit: string };
export type GenomeCompare = {
  feature: string;
  label: string;
  unit: string;
  yours: number;
  theirs: number;
  diff: number;
};
export type GenomeTwin = {
  lat: number;
  lon: number;
  similarity_pct: number;
  distance_km: number;
  genome: Record<string, number>;
  comparison: GenomeCompare[];
};
export type GenomeResult = {
  available: boolean;
  message?: string;
  location?: { lat: number; lon: number };
  your_genome?: Record<string, number>;
  feature_labels?: Record<string, GenomeFeature>;
  twins?: GenomeTwin[];
  reference?: {
    land_cells: number;
    grid_step_deg: number;
    reference_year: number;
    cached: boolean;
  };
  headline?: string;
  why_useful?: string;
  caveat?: string;
  method?: string;
};

export function runGenome(lat: number, lon: number, k = 5) {
  return postJson<GenomeResult>(`/api/genome?k=${k}&lang=${curLang()}`, { lat, lon },
    "Không tìm được vùng tương đồng");
}

// ---- C04 Time-Lapse ----
export type TimeLapseFrame = {
  year: number;
  peak: number;
  date: string;
  risk_level: string;
};
export type TimeLapseResult = {
  available: boolean;
  module_id?: string;
  module_name?: string;
  unit?: string;
  from_year?: number;
  to_year?: number;
  frames?: TimeLapseFrame[];
  trend?: string;
  trend_change?: number;
  early_mean?: number;
  late_mean?: number;
  danger_years?: number;
  worst_year?: TimeLapseFrame;
  safe?: number;
  warning?: number;
  headline?: string;
  caveat?: string;
  method?: string;
};

export function runTimeLapse(moduleId: string, lat: number, lon: number, years = 10) {
  return postJson<TimeLapseResult>(
    `/api/timelapse/${moduleId}?years=${years}`, { lat, lon },
    "Không dựng được time-lapse");
}

// ---- U03 Generative Design Studio ----
export type DesignOption = {
  code: string;
  name: string;
  icon: string;
  score: number;
  reasons: string[];
  warnings: string[];
};
export type DesignInfra = { priority: string; priority_code?: string; item: string; why: string };
export type DesignResult = {
  location: { lat: number; lon: number };
  site: Record<string, unknown>;
  recommended: DesignOption;
  options: DesignOption[];
  infrastructure: DesignInfra[];
  headline: string;
  generative_note: string;
  caveat: string;
};

export function runDesign(lat: number, lon: number) {
  return postJson<DesignResult>("/api/design", { lat, lon },
    "Không sinh được phương án");
}

// ---- U02 Chợ tri thức ----
export type KnowledgeNote = {
  id: number;
  lat: number;
  lon: number;
  title: string;
  body: string;
  topic: string;
  author_name: string;
  helpful_count: number;
  created_at: string;
  similarity_pct?: number;
};
export type KnowledgeResult = {
  available: boolean;
  matched_by: string | null;
  notes: KnowledgeNote[];
  message?: string;
  why?: string;
  note?: string;
};

export function findKnowledge(lat: number, lon: number, topic?: string, k = 5) {
  const q = new URLSearchParams({ lat: String(lat), lon: String(lon), k: String(k) });
  if (topic) q.set("topic", topic);
  return getJson<KnowledgeResult>(`/api/knowledge?${q}`,
    "Không tải được kinh nghiệm chia sẻ");
}

export function shareKnowledge(
  lat: number, lon: number, title: string, body: string, topic: string,
) {
  return authed<KnowledgeNote>("/api/knowledge", {
    method: "POST",
    body: JSON.stringify({ location: { lat, lon }, title, body, topic }),
  }, "Không chia sẻ được");
}

export function markHelpful(id: number) {
  return authed<KnowledgeNote>(`/api/knowledge/${id}/helpful`, { method: "POST" },
    "Không đánh dấu được");
}

// ---- U04 Vòng khép kín: hành động + kết quả ----
export type ActionRow = {
  id: number;
  module_id: string;
  recommendation: string;
  status: string;
  acted_on: string;
  note: string;
  outcome: string | null;
  outcome_note: string;
  created_at: string;
};
export type LoopStage = { stage: string; count: number };
export type LoopStatus = {
  closed: boolean;
  stages: LoopStage[];
  actions_taken: number;
  outcomes_verified: number;
  helped_count: number;
  help_rate: number | null;
  headline: string;
  note: string;
};

export function logAction(
  moduleId: string, recommendation: string, actedOn: string,
  status = "done", note = "", alertId?: number,
) {
  return authed<ActionRow>("/api/actions", {
    method: "POST",
    body: JSON.stringify({
      module_id: moduleId, recommendation, acted_on: actedOn,
      status, note, alert_id: alertId ?? null,
    }),
  }, "Không ghi được hành động");
}

export function recordOutcome(id: number, outcome: string, note = "") {
  return authed<ActionRow>(`/api/actions/${id}/outcome`, {
    method: "POST",
    body: JSON.stringify({ outcome, outcome_note: note }),
  }, "Không ghi được kết quả");
}

export function listActions() {
  return authed<ActionRow[]>("/api/actions", { method: "GET" },
    "Không tải được nhật ký hành động");
}

export function getLoop() {
  return authed<LoopStatus>("/api/loop", { method: "GET" },
    "Không tải được trạng thái vòng học");
}

// ---- S05 Quan sát thực địa (nguồn nuôi cả S04/S05/S09) ----
export type ObservationRow = {
  id: number;
  lat: number;
  lon: number;
  module_id: string;
  observed_on: string;
  outcome: string;
  severity: string | null;
  note: string;
  model_index: number | null;
  created_at: string;
};

/** v1.51.0 — bản tin sáng hôm nay theo từng thửa (services/brief_plan.py). */
export type BriefToday = { title: string; text: string; push_body: string; note: string; empty?: boolean;
  lines: { plot: string; plot_id: number; top: number; items: { kind: string; score: number; text: string }[] }[] };
export function getBriefToday() {
  return authed<BriefToday>(`/api/brief/today?lang=${curLang()}`, { method: "GET" }, "Không tải được bản tin sáng");
}

/** v1.50.0 — Hồ sơ thiệt hại thiên tai (services/damage_report.py): một đợt nước radar + mưa ERA5 + cây trồng + báo chí, ký Ed25519. */
export type DamageEvent = { start: string; end: string; n_scenes: number; flag_pct: number | null; cover: string | null };
export type DamageReport = { available: boolean; message?: string; kind?: string; location?: { lat: number; lon: number }; area_ha?: number | null;
  event: { start: string; end: string; n_scenes: number; flag_pct: number | null; affected_ha?: number; text: string };
  rain: { available: boolean; text: string; total_mm?: number; max_mm?: number };
  crop: { available: boolean; text: string; drop_pct?: number | null; before?: number; after?: number;
    // v1.58.0 — kết quả đo độc lập (cổng UNOSAT): mức sụt điểm ngập vs không ngập, AUC
    validation?: { auc: number; auc_ci95: [number, number]; median_drop_flooded: number; median_drop_dry: number; n_flooded: number; n_dry: number;
      read_pct: number | null; run_at: string; labels: string; passed?: boolean } | null };
  press: { level: string; n: number; reports: { title: string; source: string; date: string; url?: string }[] } | null;
  blind_note: string | null; limits: string; sources: string[]; issued_at: string; sha256?: string; signature?: string; key_id?: string };
export function getDamageEvents(lat: number, lon: number) {
  return getJson<{ read: boolean; events: DamageEvent[] }>(`/api/damage-report/events?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được các đợt nước");
}
export function createDamageReport(lat: number, lon: number, start: string | null, areaHa: number | null) {
  return authed<DamageReport>(`/api/damage-report?lang=${curLang()}`, { method: "POST", body: JSON.stringify({ lat, lon, start, area_ha: areaHa }) },
    "Không lập được hồ sơ thiệt hại");
}
export function verifyDamageReport(report: unknown) {
  return postJson<{ valid: boolean; message: string; key_id?: string }>(`/api/damage-report/verify?lang=${curLang()}`, { report }, "Không kiểm được chữ ký");
}

/** v1.49.0 — Canh đất từ xa: đổi khác theo năm (AlphaEarth, phân vị so với đất quanh) + 60 ngày gần nhất (Sentinel-2). */
export type LandWatchResult = { alert: boolean; headline: string; method: string; note: string; attribution: string;
  yearly: { years: { year: number; change: number; pct: number; area_median: number; unusual: boolean }[]; n_unusual: number } | null;
  recent: { label: "built" | "cleared" | "greener" | "stable" | null; text: string; d_ndvi?: number; d_ndbi?: number } | null;
  // v1.56.0 — độ chính xác ĐÃ ĐO của lớp theo năm (cổng Hansen GFC); lớp gần đây chưa đo = null
  accuracy?: { yearly: { passed: boolean; T?: number; recall?: number; hits?: number; n_pos?: number; false_alarm_per_year?: number;
    false_alarms?: number; neg_years?: number; run_at?: string; labels?: string }; recent: null;
    by_class?: Record<string, { n: number; read: number; false_alarms: number; rate: number; passed: boolean }>; plot_class?: string | null;
    crop_threshold?: { T: number; false_alarms: number; read: number; rate: number; passed: boolean } | null;
    crop_sensitivity?: { T: number; hits: number; n: number; recall: number; passed: boolean;
                         p90?: { hits: number; n: number; recall: number }; run_at?: string; labels?: string } | null };
  alert_blocked?: string | null };
export function getLandChange(lat: number, lon: number) {
  return getJson<LandWatchResult>(`/api/land-change?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được phần canh đất", 120_000);
}

/** v1.48.0 — Đi xem đất: đường mặt trời NOAA, tiện ích gần nhất (OSM), địa hình, nước (chỉ bộ đệm). */
export type SunDay = { rise: string; set: string; rise_az: number; set_az: number; noon: string; noon_alt: number; pm_az: number; pm_alt: number };
export type SiteBrief = { lat: number; lon: number;
  sun: { today: SunDay; june: SunDay; december: SunDay; afternoon: string; method: string } | null;
  amenities: { items: { kind: string; label: string; km: number | null; name: string }[]; radius_km: number; note: string } | null;
  water: { read: boolean; text: string; n_events?: number; last?: string | null } | null;
  terrain: { elevation_m: number; lower_than_pct: number; meaning: string; verdict?: string; text?: string } | null };
export function getSiteBrief(lat: number, lon: number) {
  return getJson<SiteBrief>(`/api/site-brief?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được thông tin hiện trường", 60_000);
}

/** Điểm chặn 5 (26/12/2026): xem nhanh trong lúc radar đọc thửa mới — radar mù + ngữ cảnh có nguồn, chưa phải kết luận. */
export type WaterQuick = { blind: { kind: "urban" | "canopy"; note: string } | null; context: string; sources: string; note: string };
export function getWaterQuick(lat: number, lon: number) {
  return getJson<WaterQuick>(`/api/water/quick?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được phần xem nhanh");
}

/** Điểm chặn 1 (26/12/2026): người dân báo ngập quanh điểm — số chỉ công bố khi ≥ min_users người khác nhau. */
export type GroundFlood = { radius_km: number; min_users: number; enough: boolean; mine: boolean; n_users: number | null;
  latest: string | null; worst: number | null; text: string };
export function getGroundFlood(lat: number, lon: number) {
  return getJson<GroundFlood>(`/api/ground-flood?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được báo ngập của người dân");
}

export function addObservation(
  lat: number, lon: number, moduleId: string, observedOn: string,
  outcome: "occurred" | "none", severity?: string | null, note = "", share = false,
) {
  return authed<ObservationRow>("/api/observations", {
    method: "POST",
    body: JSON.stringify({
      location: { lat, lon }, module_id: moduleId, observed_on: observedOn,
      outcome, severity: severity ?? null, note, share,
    }),
  }, "Không gửi được quan sát");
}

export function listObservations() {
  return authed<ObservationRow[]>("/api/observations", { method: "GET" },
    "Không tải được quan sát");
}

// ---- S05 Bảng hiệu chỉnh tổng hợp (công khai, đã ẩn danh) ----
export type FederatedAdjustment = {
  cell: string;
  module_id: string;
  threshold_shift: number;
  observations: number;
  hit: number;
  missed: number;
  false_alarm: number;
  correct_quiet: number;
  direction: string;
};
export type FederatedStatus = {
  grid_deg: number;
  min_observations: number;
  max_shift: number;
  total_observations: number;
  contributors: number;
  cells_published: number;
  cells_pending: number;
  adjustments: FederatedAdjustment[];
  privacy: string;
  headline?: string;
};

export function getFederated() {
  return getJson<FederatedStatus>("/api/federated",
    "Không tải được bảng hiệu chỉnh");
}

// ---- S09 Chấm điểm mô hình ----
export type ModelMetrics = {
  hit: number;
  false_alarm: number;
  miss: number;
  correct_negative: number;
  samples: number;
  pod: number | null;
  far: number | null;
  csi: number | null;
  bias: number | null;
};
export type ModelEval = {
  dataset: {
    observations: number;
    modules_covered: number;
    cells_covered: number;
    warn_threshold: number;
  };
  overall: ModelMetrics;
  overall_verdict: string;
  by_module: Record<string, ModelMetrics & { verdict?: string }>;
  weakest_cells: unknown[];
  headline: string;
  metric_guide: Record<string, string>;
  why_csi_first?: string;
};

export function getModelEval() {
  return getJson<ModelEval>("/api/model/evaluate", "Không chấm được mô hình");
}

// ---- C01 Twin đã lưu ----
export type TwinSummary = {
  id: number;
  name: string;
  lat: number;
  lon: number;
  area_ha: number | null;
  score: number | null;
  grade: string | null;
  built_at: string;
};

export function listTwins() {
  return authed<TwinSummary[]>("/api/twins", { method: "GET" },
    "Không tải được danh sách Twin");
}

export function buildTwin(name: string, lat: number, lon: number, areaHa?: number) {
  const location: Record<string, number> = { lat, lon };
  if (areaHa != null) location.area_ha = areaHa;
  return authed<{ id: number; name: string }>("/api/twins", {
    method: "POST", body: JSON.stringify({ name, location }),
  }, "Không dựng được Twin");
}

export function getTwin(id: number) {
  return authed<Record<string, unknown>>(`/api/twins/${id}`, { method: "GET" },
    "Không mở được Twin");
}

export function deleteTwin(id: number) {
  return authed<void>(`/api/twins/${id}`, { method: "DELETE" },
    "Không xoá được Twin");
}

// ---- C11 Bring-Your-Own-Data ----
export type DatasetRow = {
  id: number;
  name: string;
  kind: string;
  row_count: number;
  created_at: string;
};

export function listDatasets() {
  return authed<DatasetRow[]>("/api/datasets", { method: "GET" },
    "Không tải được dữ liệu đã tải lên");
}

export function uploadDataset(name: string, kind: "csv" | "geojson", content: string) {
  return authed<DatasetRow>("/api/datasets", {
    method: "POST", body: JSON.stringify({ name, kind, content }),
  }, "Không tải lên được");
}

export function scoreDataset(id: number, limit = 50) {
  return authed<Record<string, unknown>>(
    `/api/datasets/${id}/score?limit=${limit}`, { method: "POST" },
    "Không chấm điểm được");
}

export function deleteDataset(id: number) {
  return authed<void>(`/api/datasets/${id}`, { method: "DELETE" },
    "Không xoá được");
}

// ---- C12 Khoá API ----
export type ApiKeyRow = {
  id: number;
  label: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked: boolean;
  calls_total: number;
  calls_period: number;
  period: string;
  monthly_quota: number;
  plan: string;
};

export function listKeys() {
  return authed<ApiKeyRow[]>("/api/keys", { method: "GET" }, "Không tải được khoá");
}

export function createKey(label: string, plan = "free") {
  return authed<ApiKeyRow & { key: string }>(
    `/api/keys?label=${encodeURIComponent(label)}&plan=${encodeURIComponent(plan)}`,
    { method: "POST" }, "Không tạo được khoá");
}

// ---- Đối chứng: ngưỡng chung vs hiệu chuẩn ----
// ---- Hồ sơ riêng của thửa đất ----
export type PassportHazard = {
  name: string; events: number; peak_month: number | null;
  peak_month_events?: number; latest: string | null;
  worst_value: number; worst_date: string | null;
  national_threshold: number; note: string; basis?: string;
};

export type Passport = {
  available: boolean;
  message?: string;
  terrain?: {
    elevation_m: number; neighbours_sampled: number; radius_km: number;
    lower_than_pct: number; around_min_m: number; around_max_m: number;
    slope_deg: number | null; meaning: string;
  } | null;
  history?: Record<string, PassportHazard> | null;
  history_note?: string | null;
  headline?: string | null;
  why_unique: string;
  caveat: string;
  method?: { counting: string; cross_module: string };
};

export function getPassport(lat: number, lon: number) {
  // v1.23.0: GET qua lớp đệm /c — thửa đã có ai xem gần đây hiện NGAY cả khi máy chủ miễn phí đang ngủ (30–60 giây),
  // rồi tự làm mới ngầm; toạ độ làm tròn 5 chữ số (~1 m) để cùng thửa trúng cùng một khoá đệm
  return publicJson<Passport>(`/api/passport/at?lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}&lang=${curLang()}`,
    "Không dựng được hồ sơ thửa đất");
}

// ---- Ảnh vệ tinh thật của thửa đất ----
export type ImageryLayer = {
  item: string;
  date: string;
  cloud_scene_pct: number;
  true_color: string;
  ndvi: string;
};

export type Imagery = {
  available: boolean;
  message?: string;
  center?: { lat: number; lon: number };
  span_m: number;
  now: ImageryLayer;
  then?: ImageryLayer;
  source: string;
  resolution_m: number;
  caveat: string;
  compare_note: string;
};

export function getImagery(lat: number, lon: number, bufferM = 1200) {
  return postJson<Imagery>(`/api/imagery${_lp()}`,
    { location: { lat, lon }, buffer_m: bufferM },
    "Không lấy được ảnh vệ tinh");
}

// ---- S10 ③ Ảnh "tương lai": ảnh thật + lớp phủ dự phóng theo kịch bản ----
export type FutureScenario = {
  label: string;
  rain_mult: number;
  temp_delta: number;
  peak: number;
  risk: string;
  risk_vi: string;
  first_danger_date?: string | null;
  intensity: number;
  opacity: number;
  caption: string;
};

export type FutureResult = {
  available: boolean;
  reason?: string;
  message?: string;
  module_id?: string;
  module_name?: string;
  unit?: string;
  safe?: number;
  warning?: number;
  is_real?: boolean;
  confidence?: number;
  confidence_low?: number;
  confidence_high?: number;
  overlay_color?: string;
  layer_label?: string;
  scenarios?: FutureScenario[];
  is_projection?: boolean;
  disclaimer?: string;
  note?: string;
  base_image?: {
    true_color: string;
    date: string;
    cloud_scene_pct?: number;
  } | null;
  base_message?: string;
  span_m?: number;
  resolution_m?: number;
  source?: string;
};

export const FUTURE_MODULES = ["drought", "flood", "wildfire", "landslide"];

export function runFuture(moduleId: string, lat: number, lon: number) {
  return postJson<FutureResult>(`/api/future/${moduleId}`, { lat, lon },
    "Không dựng được ảnh tương lai");
}

export type ModuleContrast = {
  module_id: string;
  windows: number;
  years: number;
  fixed_threshold: number;
  fixed_alarms: number;
  fixed_days_per_year: number;
  calibrated_alarms: number;
  calibrated_days_per_year: number;
  method: string;
};

export function getContrast(lat: number, lon: number) {
  return postJson<{ available: boolean; modules: ModuleContrast[]; message?: string }>(
    `/api/contrast${_lp()}`, { location: { lat, lon } }, "Không tính được đối chứng");
}

// ---- Tìm địa điểm theo tên ----
export type PlaceHit = { label: string; lat: number; lon: number; kind: string };

export function searchPlace(q: string) {
  return getJson<{ query: string; results: PlaceHit[]; message?: string }>(
    `/api/place?q=${encodeURIComponent(q)}`, "Không tìm được địa điểm");
}

// ---- Gói cước & bảng kê ----
export type Plan = {
  id: string; name: string; quota: number; price_vnd: number;
  for: string; features: string[];
};

export type PlanCatalogue = { billing?: boolean;
  plans: Plan[]; currency: string; billing_period: string;
  status: string; disclaimer: string;
};

export type PilotFeedbackIn = {
  role: "farmer" | "coop" | "exporter" | "buyer" | "broker" | "other"; ease: number; trust: number;
  would_use: "yes" | "maybe" | "no";
  hardest: "boundary" | "screen" | "dossier" | "lot" | "verify" | "listing" | "water" | "none";
  minutes: number | null; region: string; comment: string; contact: string;
  consent_contact: boolean; source: "web" | "paper";
  // 7/12/2026 — đợt thí điểm (mã từ link mời) + "trước khi có TerraTwin mất bao nhiêu phút" (tuỳ chọn).
  cohort?: string; minutes_before?: number | null;
};

export function sendPilotFeedback(body: PilotFeedbackIn) {
  return authed<{ ok: boolean; id: number; message: string }>(`/api/pilot/feedback?lang=${curLang()}`,
    { method: "POST", body: JSON.stringify(body) }, "Không gửi được góp ý");
}

// ---------- Gán nhãn kiểm định EUDR v3 (người giải đoán ảnh 2020) ----------
export type LabelBox = { left: number; top: number; width: number; height: number };
export type LabelView = {
  cell: number; center: { lat: number; lon: number }; bounds: number[]; area_ha: number; mosaic_box: LabelBox;
  wayback: Record<"before" | "after", { release_date: string; acquired: string | null; resolution_m: number | null;
                                        source: string | null; tiles: string[][] }>;
  s2: Record<string, { date: string; cloud_pct: number; url: string; box: LabelBox } | null>;
};
export type LabelCover = "natural_forest" | "planted_forest" | "tree_crop" | "no_trees" | "unclear";
export type LabelIn = { cover2020: LabelCover; loss: "yes" | "no" | "unclear"; confidence: number;
                        seconds?: number | null; note: string };
export type LabelNext = { done: boolean; labeled: number; n_cells: number; position?: number;
                          view?: LabelView; mine?: LabelIn | null };
export type LabelSummary = { n_cells: number; per_labeler: { email: string; labeled: number }[];
  truth_counts: Record<"T_lost" | "T_forest" | "T_clean", number>; cells_2plus: number;
  excluded: Record<string, number>; kappa_forest: number | null; agree_forest: number | null; min_n_per_set: number };

export function labelMe() {
  return authed<{ can_label: boolean; n_cells: number; done: number; sample_ready: boolean }>(
    "/api/label/v3/me", { method: "GET" }, "Không tải được trạng thái gán nhãn");
}
export function labelNext(after?: number) {
  return authed<LabelNext>(`/api/label/v3/next?lang=${curLang()}${after != null ? `&after=${after}` : ""}`,
    { method: "GET" }, "Không tải được ô tiếp theo");
}
export function labelCell(k: number) {
  return authed<LabelNext>(`/api/label/v3/cell/${k}`, { method: "GET" }, "Không tải được ô");
}
export function labelSave(k: number, body: LabelIn) {
  return authed<{ ok: boolean; labeled: number }>(`/api/label/v3/cell/${k}`,
    { method: "POST", body: JSON.stringify(body) }, "Không lưu được nhãn");
}
export function adminLabelers() {
  return authed<{ labelers: { email: string; created_at: string | null }[] }>(
    "/api/admin/label/v3/labelers", { method: "GET" }, "Không tải được danh sách người gán nhãn");
}
export function adminAddLabeler(email: string) {
  return authed<{ ok: boolean }>("/api/admin/label/v3/labelers",
    { method: "POST", body: JSON.stringify({ email }) }, "Không thêm được người gán nhãn");
}
export function adminRemoveLabeler(email: string) {
  return authed<{ ok: boolean }>(`/api/admin/label/v3/labelers/${encodeURIComponent(email)}`,
    { method: "DELETE" }, "Không gỡ được người gán nhãn");
}
export type AdminWaterConfirms = { n_answers: number; n_events: number; totals: { yes: number; no: number; unsure: number };
  events: { lat: number; lon: number; event_start: string; v1_label: string | null; yes: number; no: number; unsure: number }[];
  field_check: { have: Record<string, number>; need: Record<string, number>; ready: boolean;
                 result: { precision: number | null; wilson95: [number, number]; outcome: string | null; scored_at: string } | null };
  note: string };
export type AdminSeasonCases = { n: number; note: string; cases: { id: number; created_at: string | null; lat: number; lon: number;
  observed_on: string; event: [string, string]; v1_label: string; season_months: string; source: string; status: string }[] };
export type ListingGoldItem = { id: number; text: string; claims: string[]; source_note: string };
export type ListingGoldView = { items: ListingGoldItem[]; claim_types: { id: string; vi: string; en: string }[];
  score: { n: number; enough: boolean; macro_f1: number | null;
           per_type: { type: string; precision: number; recall: number; f1: number; tp: number; fp: number; fn: number }[] } };
export function adminListingGold() {
  return authed<ListingGoldView>("/api/admin/listing-gold", { method: "GET" }, "Không tải được tập vàng tin đăng");
}
export function adminListingGoldAdd(text: string, claims: string[], source_note: string) {
  return authed<{ id: number; text: string }>("/api/admin/listing-gold", { method: "POST", body: JSON.stringify({ text, claims, source_note }) },
    "Không thêm được tin");
}
export function adminListingGoldDelete(id: number) {
  return authed<void>(`/api/admin/listing-gold/${id}`, { method: "DELETE" }, "Không xoá được tin");
}
export function adminWaterConfirms() {
  return authed<AdminWaterConfirms>("/api/admin/water-confirms", { method: "GET" }, "Không tải được xác nhận đợt nước");
}
export function adminSeasonCases() {
  return authed<AdminSeasonCases>("/api/admin/season-cases", { method: "GET" }, "Không tải được ca mùa lũ v4");
}
export function adminLabelSummary() {
  return authed<LabelSummary>("/api/admin/label/v3/summary", { method: "GET" }, "Không tải được tiến độ gán nhãn");
}
export async function adminLabelExport() {
  const data = await authed<unknown>("/api/admin/label/v3/export", { method: "GET" }, "Không xuất được nhãn");
  const blob = new Blob([JSON.stringify(data, null, 1)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "eudr-labels-v3.json";
  a.click();
  URL.revokeObjectURL(url);
}

export type PilotBlock = { n: number; ease_mean: number | null; trust_mean: number | null; minutes_median: number | null;
  minutes_saved_median?: number | null; minutes_saved_n?: number;
  would_use: Record<"yes" | "maybe" | "no", number>; hardest: Record<string, number> };
export type PilotSummary = { all: PilotBlock; by_role: Record<string, PilotBlock>; note: string;
  latest: { id: number; created_at: string | null; source: string; role: string; region: string; ease: number; trust: number;
            minutes: number | null; would_use: string; hardest: string; comment: string; contact: string;
            cohort?: string; minutes_before?: number | null }[];
  excluded?: { n: number; by_reason: { reason: string; n: number }[]; note: string };
  excluded_latest?: { id: number; created_at: string | null; excluded_at: string | null; reason: string; role: string }[] };

// Kiểm A–Z lần 2: LOẠI khỏi số liệu (xoá mềm, bắt buộc lý do) thay cho xoá cứng.
export function excludePilotFeedback(id: number, reason: string) {
  return authed<{ ok: boolean; excluded: number; reason: string }>(`/api/admin/pilot/feedback/${id}/exclude`,
    { method: "POST", body: JSON.stringify({ reason }) }, "Không loại được phiếu");
}

// ---- ĐỢT THÍ ĐIỂM (7/12/2026) — backend/app/routes_pilot.py + services/pilot_report.py
export type PilotCohortInfo = { code: string; name: string; region: string; report_public: boolean };
export async function pilotCohortInfo(code: string): Promise<PilotCohortInfo | null> {
  const r = await apiFetch(`${BASE}/api/pilot/cohorts/${encodeURIComponent(code)}`);
  return r.ok ? r.json() : null;
}
export function joinPilot(code: string) {
  return authed<{ joined: boolean; code: string }>("/api/pilot/join", { method: "POST", body: JSON.stringify({ code }) },
    "Không gắn được vào đợt thí điểm");
}
export type PilotReport = {
  cohort: { code: string; name: string; region: string; since: string | null; public: boolean };
  generated_at: string;
  usage: { accounts: number; returned: number; dossiers: number; plots_saved: number; plots_batch: number; lots: number;
           alert_channels: Record<string, number> };
  feedback: { n: number; ease_mean: number | null; trust_mean: number | null; would_use: Record<"yes" | "maybe" | "no", number>;
              minutes_median: number | null; minutes_before_median: number | null; minutes_saved_median: number | null;
              minutes_saved_n: number };
  notes: string[]; method: string;
};
export async function pilotReport(code: string): Promise<PilotReport> {
  const r = await apiFetch(`${BASE}/api/pilot/cohorts/${encodeURIComponent(code)}/report`, { headers: authHeaders() });
  if (!r.ok) throw new Error(await errMessage(r, "Không tải được báo cáo đợt thí điểm"));
  return r.json();
}
export type AdminCohort = { code: string; name: string; region: string; public: boolean; created_at: string | null;
  accounts: number; feedback: number };
export function adminCohorts() {
  return authed<{ cohorts: AdminCohort[] }>("/api/admin/pilot/cohorts", { method: "GET" }, "Không tải được danh sách đợt thí điểm");
}
export function adminCreateCohort(code: string, name: string, region: string) {
  return authed<{ code: string }>("/api/admin/pilot/cohorts", { method: "POST", body: JSON.stringify({ code, name, region }) },
    "Không tạo được đợt thí điểm");
}
export function adminCohortPublic(code: string, pub: boolean) {
  return authed<{ code: string; public: boolean }>(`/api/admin/pilot/cohorts/${encodeURIComponent(code)}/public`,
    { method: "POST", body: JSON.stringify({ public: pub }) }, "Không đổi được chế độ công khai");
}

export function getPilotSummary() {
  return authed<PilotSummary>("/api/admin/pilot/feedback", { method: "GET" }, "Không tải được góp ý thí điểm");
}

export async function downloadPilotCsv() {
  const r = await apiFetch(`${BASE}/api/admin/pilot/feedback.csv`, { headers: authHeaders() });
  if (!r.ok) throw new Error(await errMessage(r, "Không tải được tệp CSV"));
  const blob = await r.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "gop-y-thi-diem.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export function getPlans() {
  return getJson<PlanCatalogue>("/api/plans", "Không tải được bảng giá");
}

export type UsageRow = {
  period: string; plan: string; plan_name: string;
  quota: number | null; used: number; remaining: number | null;
  over_quota: number; calls_total_all_time: number; prefix: string;
  upstream_calls_estimate: number; cash_cost_vnd: number;
  cost_note: string; billing_status: string;
};

export function getUsage() {
  return authed<{
    keys: UsageRow[]; total_calls_this_period: number;
    billing_status: string; next_step: string;
  }>("/api/usage", { method: "GET" }, "Không tải được bảng kê");
}

// ---- Mô hình đã huấn luyện ----
export type ModelEvent = {
  label: string; site: string; detected: boolean;
  in_scope: boolean; lead_days: number | null;
};

export type ModelCard = {
  available: boolean;
  message?: string;
  enabled?: boolean;
  trained_at?: string;
  train_period?: [string, string];
  test_period?: [string, string];
  sites?: number;
  train_days?: number;
  test_days?: number;
  features?: string[];
  regimes?: { id: number; days: number; sites: string[] }[];
  comparison?: {
    alarm_rate: number;
    joint_detected: number; baseline_detected: number;
    joint_events: ModelEvent[]; baseline_events: ModelEvent[];
  }[];
  leave_one_out?: { site: string; label: string; detected: boolean; lead: number | null }[];
  verdict?: string;
  role?: string;
  method?: string;
};

export function getModelCard() {
  return getJson<ModelCard>("/api/model", "Không tải được thẻ mô hình");
}

export type AnomalyMl = {
  available: boolean;
  message?: string;
  date?: string;
  percentile?: number;
  verdict?: string;
  regime?: number;
  top_drivers?: { feature: string; share: number }[];
  role?: string;
  caveat?: string;
};

export function runAnomalyMl(lat: number, lon: number) {
  return postJson<AnomalyMl>(`/api/anomaly-ml${_lp()}`, { location: { lat, lon } },
    "Không chấm được độ hiếm tổ hợp");
}

export function revokeKey(id: number) {
  return authed<void>(`/api/keys/${id}`, { method: "DELETE" },
    "Không thu hồi được khoá");
}

// ---- U01 Kênh gửi cảnh báo ----
export type ChannelRow = {
  id: number;
  kind: string;
  target: string;
  min_level: string;
  enabled: boolean;
  created_at: string;
  last_sent_at: string | null;
  last_error: string | null;
};

export function listChannels() {
  return authed<ChannelRow[]>("/api/channels", { method: "GET" },
    "Không tải được kênh gửi");
}

export function createChannel(
  kind: "webhook" | "email" | "ntfy" | "sms", target: string, minLevel: "warning" | "danger",
) {
  return authed<ChannelRow>("/api/channels", {
    method: "POST",
    body: JSON.stringify({ kind, target, min_level: minLevel }),
  }, "Không thêm được kênh");
}

export function testChannel(id: number) {
  return authed<Record<string, unknown>>(`/api/channels/${id}/test`,
    { method: "POST" }, "Không gửi thử được");
}

/** v1.70.0 — bật / tắt một kênh nhận cảnh báo (người đã tắt email bằng link trong thư bật lại được). */
export function setChannelEnabled(id: number, enabled: boolean) {
  return authed<unknown>(`/api/channels/${id}/enable`, { method: "POST", body: JSON.stringify({ enabled }),
    headers: { "Content-Type": "application/json" } }, "Không đổi được trạng thái kênh");
}

export function deleteChannel(id: number) {
  return authed<void>(`/api/channels/${id}`, { method: "DELETE" },
    "Không xoá được kênh");
}

// H5 — kênh nào đã cấu hình xong PHÍA MÁY CHỦ. Công khai, không lộ token: giao
// diện cần biết trước khi người dùng gõ số vào một kênh chưa bao giờ gửi được.
export type ChannelStatus = {
  ready: { zalo: boolean; telegram: boolean; email: boolean; webhook: boolean; ntfy?: boolean; sms?: boolean };
  note: Record<string, string>;
};
/** v1.72.0 — nối Telegram một chạm: link mở bot kèm mã nối có chữ ký (30 phút), rồi hỏi lặp xem đã bấm Start chưa. */
export function getTelegramLink() {
  return authed<{ url: string; code: string; bot: string; ttl_min: number }>(`/api/channels/telegram/link?lang=${curLang()}`, {}, "Chưa lấy được link Telegram");
}
export function claimTelegram(code: string) {
  return authed<{ linked: boolean; telegram_ok: boolean; channels: ChannelRow[] }>(`/api/channels/telegram/claim?lang=${curLang()}`,
    { method: "POST", body: JSON.stringify({ code }), headers: { "Content-Type": "application/json" } }, "Chưa kiểm được Telegram");
}

export function getChannelStatus() {
  return getJson<ChannelStatus>("/api/channels/status",
    "Không tải được trạng thái kênh");
}

// P5/N1 — sức khoẻ máy chủ công khai (trang /status + banner SMTP ở /forgot).
export type HealthStatus = {
  // fallback (25/10/2026): nguồn chính bị chặn nhưng nguồn dự phòng (MET Norway) còn chạy — số liệu vẫn thật.
  status: "ok" | "fallback" | "degraded";
  service: string;
  version?: string;
  modules: number;
  quota: {
    exhausted: string[];
    fallback?: Record<string, { via: string; state: "ok" | "unknown" }>;
    degraded?: string[];
    minutes_since_detected: Record<string, number>;
    count_429_24h: Record<string, number>;
    message: string;
  };
  jobs: Record<string, unknown>;
  email: {
    smtp_configured: boolean;
    transport?: "brevo" | "resend" | "smtp" | null;
    last_send?: { at: string; transport: string | null; error: string | null } | null;
    forgot_password_works: boolean;
    email_verification_works: boolean;
    message: string | null;
  };
  calls: { total: number; cache_hits: number; hit_rate_pct: number | null };
  radar: { last_sweep_at: string | null; last_sweep: Record<string, unknown> | null };
  database?: { kind: string; provider: string | null; message: string | null };
  // Khoá ký Hồ sơ đất số: "env" (an toàn) / "auto-db" (tự sinh, nằm trong CSDL) / "none".
  signing?: { source: "env" | "auto-db" | "none"; key_id?: string; message: string | null } | null;
  weather_data_plan?: { plan: "commercial" | "free_non_commercial"; key_configured: boolean; note: string | null };
  llm?: { available: boolean; provider: string | null; vendor?: string | null; model: string | null; vision?: boolean; vision_model?: string | null; asr?: boolean; asr_model?: string | null;
          last_call?: { at: string; ok: boolean; error: string | null } | null };
  field_photos?: { count: number; bytes: number; avg_kb: number | null; max_mb: number;
                   used_pct: number | null; per_user_limit: number } | null;
};
export function getHealth() {
  return getJson<HealthStatus>("/api/health", "Không tải được trạng thái hệ thống");
}

// Đ11 — trang quản trị. Bốn endpoint này đòi role='admin' (403 nếu không) —
// kiểu trả về giữ lỏng (dict) vì đây là dữ liệu vận hành nội bộ, không phải
// hợp đồng công khai cần khoá kiểu chặt.
export function getFunnel(days = 30) {
  return authed<{ window_days: number; counts: Record<string, number>;
    steps: { step: string; count: number; pct_of_open: number | null }[]; note: string;
    sales?: { step: string; count: number; pct_of_open: number | null }[];
    return_7d?: { cohort: number; returned: number; rate_pct: number | null; note: string };
    return_from_alert?: number;   // v1.70.0 — lượt mở lại TerraTwin từ link trong tin cảnh báo
    // 26/11/2026: số người khác nhau (HyperLogLog, không IP) + nơi được tìm nhiều nhất tháng (Count-Min Sketch).
    unique_visitors?: { daily: { date: string; unique: number }[]; unique_7d: number; std_error_pct: number; [k: string]: unknown };
    top_places?: { place: string; searches: number }[];
    filter_since?: string; filter_note?: string }>(
    `/api/admin/funnel?days=${days}`, { method: "GET" }, "Không tải được phễu người dùng");
}
export type OpsRoute = { route: string; n: number; c5: number; mean_ms: number | null; p95_le_s: number | null; p95_over_max: boolean };
export type OpsMetrics = {
  since: number; uptime_s: number; minutes: number; note: string;
  series: { t: number; n: number; c4: number; c5: number; p50_ms: number | null; p95_ms: number | null }[];
  totals: { requests: number; errors_5xx: number; error_rate_pct: number | null; p95_ms_median_minute: number | null };
  top_routes: OpsRoute[]; slow_routes: OpsRoute[];
};
/** Bảng giám sát vận hành (29/11/2026) — chuỗi theo phút từ lần khởi động máy chủ gần nhất. */
export function adminOpsMetrics(minutes = 180) {
  return authed<OpsMetrics>(`/api/admin/ops-metrics?minutes=${minutes}`, { method: "GET" }, "Không tải được số đo vận hành");
}
export function getBackupStatus() {
  return authed<{ configured: boolean; stale: boolean; message: string;
    latest?: string | null; age_hours?: number; count?: number;
    // 7/11/2026 — nhịp từ backup.yml (GitHub Actions) sau diễn tập khôi phục
    via?: "github-actions" | "local-dir"; ok?: boolean; last_at?: string; tables?: number | null; rows?: number | null;
    source?: string | null; run_url?: string | null;
    history?: { at: string; ok: boolean; tables: number | null; rows: number | null }[] }>(
    "/api/admin/backup-status", { method: "GET" }, "Không tải được trạng thái sao lưu");
}
export type DriftRow = { module_id: string; csi_recent_pct: number | null; csi_prior_pct: number | null;
  csi_drop_pct: number | null; recent_scored: number; prior_scored: number; degraded: boolean; enough: boolean };
export function getDrift() {
  return authed<{ overall: DriftRow; by_module: DriftRow[]; degraded_modules: string[]; note: string;
    climate_drift?: { available: boolean; psi?: number; drifting?: boolean; message: string } }>(
    "/api/admin/drift", { method: "GET" }, "Không tải được báo cáo trôi");
}

// Đ11 — vai trò coop: xem thửa của thành viên cùng mã nhóm đã bật share_with_coop.
export type CoopPlot = { id: number; name: string; lat: number; lon: number;
  area_ha: number | null; score: number | null; grade: string | null; owner_name: string };
export function getCoopPlots() {
  return authed<{ coop_code: string; members: number; plots: CoopPlot[]; message?: string }>(
    "/api/coop/plots", { method: "GET" }, "Không tải được thửa hợp tác xã");
}
export function updateCoop(body: { coop_code?: string; share_with_coop?: boolean }) {
  return authed<AuthUser>("/api/account/coop",
    { method: "PUT", body: JSON.stringify(body) },
    "Không lưu được cài đặt hợp tác xã");
}

// H4 — dòng thời gian của MỘT thửa: đã báo gì, hoá ra đúng/hụt/đang chờ, và câu
// nào đang chờ trả lời. Kể cả lần BỎ SÓT (was_warned=false) — không giấu.
export type PlotTimelineEvent = {
  alert_id: number;
  at: string;
  module_id: string;
  risk_level: string;
  headline: string;
  recommendation: string;
  was_warned: boolean;
  outcome: string | null;
  observed_peak: number | null;
  verify_source: string;
  verify_note: string;
};
export type PlotTimeline = {
  plot: {
    id: number; name: string; lat: number; lon: number;
    area_ha: number | null; score: number | null; grade: string | null;
    saved_at: string;
  };
  window_days: number;
  events: PlotTimelineEvent[];
  tally: Record<string, number>;
  questions: TapQuestion[];
  watching_since: string;
};
export function getPlotTimeline(plotId: number, days = 90, limit = 30) {
  return authed<PlotTimeline>(
    `/api/plots/${plotId}/timeline?days=${days}&limit=${limit}&lang=${curLang()}`,
    { method: "GET" }, "Không tải được dòng thời gian thửa");
}

// ---- C07 Báo cáo MRV carbon ----
export type MrvReport = {
  available: boolean;
  is_forest?: boolean;   // quét 23/11/2026: tán < 10% → không phải rừng (FAO), tiêu đề "Không áp dụng"
  reason?: string;
  message?: string;
  project_name?: string;
  generated_at?: string;
  measured?: Record<string, unknown>;
  estimated?: Record<string, unknown>;
  change_vs_last_year?: Record<string, unknown> | null;
  headline?: string;
  methodology?: Record<string, string>;
  limitations?: string[];
  to_reach_credit_grade?: string[];
  integrity?: Record<string, unknown>;
};

export function runMrv(lat: number, lon: number, projectName = "", agbTHa?: number) {
  return postJson<MrvReport>(`/api/mrv${_lp()}`, {
    location: { lat, lon }, project_name: projectName,
    agb_t_ha: agbTHa ?? null,
  }, "Không lập được báo cáo MRV");
}

// ---- Trạng thái vệ tinh & 26 luồng ----
export type SatelliteStatus = {
  configured: boolean;
  client_id_hint: string | null;
  provider: string;
  indices: Record<string, string>;
  message: string;
  unlocks: string[];
};

export function getSatellite() {
  return getJson<SatelliteStatus>("/api/satellite",
    "Không đọc được trạng thái vệ tinh");
}

export type RoadmapFlow = {
  id: string;
  name: string;
  tier: string;
  tier_name: string;
  status: string;
  note: string;
  requires: string | null;
  awaiting_config: boolean;
  awaiting_note: string | null;
};
export type Principle = { name: string; status: string; note: string };
export type Roadmap = {
  total: number;
  done: number;
  partial: number;
  blocked: number;
  live: number;
  awaiting_config: number;
  satellite_configured: boolean;
  flows: RoadmapFlow[];
  by_tier: Record<string, { name: string; total: number; done: number; live: number }>;
  principles: Principle[];
  sectors: { planned: number; covered: number; note: string };
  modules: { total: number; active: number; awaiting_satellite: number };
  headline: string;
  honesty_note: string;
};

// ---- SUP-12 Hồ sơ truy xuất nguồn gốc ----
export type Provenance = {
  available: boolean;
  message?: string;
  product?: string;
  grower?: string;
  generated_at?: string;
  measured?: Record<string, unknown>;
  context?: Record<string, unknown>;
  headline?: string;
  integrity?: Record<string, unknown>;
  scope?: string;
};

export function runProvenance(
  lat: number, lon: number, start: string, end: string,
  product = "", grower = "",
) {
  return postJson<Provenance>("/api/provenance", {
    location: { lat, lon }, start, end, product, grower,
  }, "Không lập được hồ sơ truy xuất");
}

// ---- Hàng đợi việc chạy nền ----
export type JobStatus = {
  id: string;
  kind: string;
  label: string;
  state: "queued" | "running" | "done" | "error";
  queued_s: number;
  elapsed_s: number;
  result?: unknown;
  error?: string;
  message?: string;
};

export function getJob(id: string) {
  return getJson<JobStatus>(`/api/jobs/${id}`, "Không đọc được trạng thái việc");
}

// ---- C08 Tổng quan danh mục theo vùng ----
export type PortfolioDriver = {
  id: string;
  name: string;
  icon: string;
  risk_level: string;
  headline: string;
};
export type PortfolioPlot = {
  plot_id: number;
  name: string;
  lat: number;
  lon: number;
  area_ha: number | null;
  risk_level: string;
  score: number | null;
  grade: string | null;
  drivers: PortfolioDriver[];
};
export type PortfolioCell = {
  cell: string;
  plots: number;
  area_ha: number;
  danger: number;
  warning: number;
  safe: number;
  unknown: number;
  at_risk_pct: number;
  top_driver: string | null;
};
export type PortfolioOverview = {
  available: boolean;
  message?: string;
  plots_scanned?: number;
  plots_total?: number;
  truncated?: boolean;
  counts?: Record<string, number>;
  total_ha?: number;
  at_risk_ha?: number;
  bbox?: { min_lat: number; max_lat: number; min_lon: number; max_lon: number };
  cells?: PortfolioCell[];
  cell_deg?: number;
  plots?: PortfolioPlot[];
  headline?: string;
  method?: string;
  caveat?: string;
};

/** Bảng điều khiển danh mục (/danh-muc, 9/12/2026) — mở tức thì từ dữ liệu đã có, không quét lại. */
export type DashboardPlot = { id: number; name: string; lat: number; lon: number; area_ha: number | null; score: number | null;
  grade: string | null; scored_at: string | null; stale: boolean; level: "danger" | "warning" | "safe" | "unknown" | string;
  headline: string | null; location_code: string; alerts_on?: boolean;
  water: { cached: boolean; available?: boolean; n_events?: number | null; n_in?: number | null; n_out?: number | null;
           last_event?: string | null; years: string[]; p_year?: number | null;
           blind?: { kind: "urban" | "canopy"; pct: number } | null } };
export type PlotsDashboard = { available: boolean; message?: string; headline: string;
  kpis: { plots: number; area_ha: number | null; at_risk: number; at_risk_pct: number; avg_score: number | null; radar_read: number;
          radar_wet: number; codes: number; stale: number };
  levels: Record<"danger" | "warning" | "safe" | "unknown", number>; grades: Record<string, number>;
  flood_years: { year: number; plots: number; share_pct: number }[]; worst_year: { year: number; plots: number; share_pct: number } | null;
  clusters: { n: number; share_pct: number; center: { lat: number; lon: number }; radius_km: number; at_risk: number; with_water: number;
              names: string[] }[];
  eps_km: number; min_pts: number; clusters_skipped?: boolean; cells: { cell: string; plots: number; at_risk: number }[]; plots: DashboardPlot[];
  notes: { radar: string; level: string; clusters: string } };
export function getPlotsDashboard() {
  return authed<PlotsDashboard>(`/api/plots/dashboard?lang=${curLang()}`, { method: "GET" }, "Không tải được bảng điều khiển danh mục");
}

/** Lịch vụ lúa của cả danh mục (10/12/2026) — chỉ từ lịch sử nước đã đọc. */
/** Rủi ro tương quan của danh mục (11/12/2026) — mạng ngập cùng nhau, Markov, chế độ nước. */
export type RiskNetwork = { n_plots: number; evaluated: number; truncated: boolean; note: string; modularity?: number;
  skipped: { unread: number; unavailable: number; no_landcover: number; blind: number };
  nodes: { id: number; name: string; lat: number; lon: number; n_events: number; flood_years: number[]; observed_years: number[];
           community?: number; pagerank?: number; next_year_wet?: number }[];
  edges: { a: number; b: number; weight: number; years: number[] }[];
  communities: { community: number; members: number[]; size: number; shared_years: number[]; worst: { year: number; flooded: number; observed: number } | null }[];
  markov: { pairs: number; counts: Record<string, number>; lift: number | null; stationary_wet: number | null;
            p_wet_after_wet: { mean: number; ci90: [number, number]; n: number }; p_wet_after_dry: { mean: number; ci90: [number, number]; n: number } } | null;
  spectral: { eigenvalues: number[]; k: number; labels: number[] } | null;
  regimes: { pca?: { xy: number[][]; explained: number[] }; tsne?: number[][];
             clustering?: { method: string; k: number; silhouette: number | null }[];
             best?: { method: string; k: number; silhouette: number; labels: number[]; profiles: number[][] };
             nmf?: { components: number[][]; error: number; shares: number[][] } } };
export function getRiskNetwork() {
  return authed<RiskNetwork>(`/api/plots/risk-network?lang=${curLang()}`, { method: "GET" }, "Không phân tích được rủi ro tương quan");
}

/** Kế hoạch đi thực địa (10/12/2026) — chọn thửa (Neyman / Thompson Sampling) + lộ trình nhiều bộ giải. */
export type FieldQuestion = { kind: "event" | "control"; stratum: string; event_start?: string; event_end?: string; cover?: string; since?: string };
// v1.26.0 (đợt G3): cách chia đội — "balanced" = luồng chi phí nhỏ nhất (Bellman-Ford) + Dinic cho bán kính tối đa
export type FieldSplitFull = { method: "nearest" | "balanced"; cap: number; max_km: number | null; iterations: number;
  sizes: number[]; sum_km: number; sizes_nearest: number[]; sum_km_nearest: number; out_of_reach: string[]; over_capacity: string[] };
export type FieldSplit = { method: "nearest"; sizes: number[]; cap?: undefined } | FieldSplitFull;
export type FieldPlan = { mode: "estimate" | "hunt"; seed: number; years: number; n_candidates: number; total_km: number; note: string;
  split?: FieldSplit | null;
  skipped: { unread: number; unavailable: number; blind: number; no_landcover: number; answered: number };
  strata: { key: string; label: string; candidates: number; chosen_questions: number; radar_wrong: number; radar_right: number; posterior_error_mean: number }[];
  stops: { plot_id: number; name: string; lat: number; lon: number; state: string; questions: FieldQuestion[] }[];
  teams: { team: number; order: number[]; length_km: number; best_solver: string; optimal: boolean; lower_bound_km: number; gap_pct: number | null;
           depot: { lat: number; lon: number; method: string; agree_m?: number; sum_km?: number };
           solvers: { solver: string; length_km: number; ms: number; optimal: boolean }[] }[];
  selection_log: unknown[] };
/** Đồng bộ phiếu thực địa ngoại tuyến (13/12/2026) — lô rỗng = chỉ kéo trạng thái. */
export function fieldSync(device: string, entries: import("@/lib/fieldOutbox").OutboxEntry[]) {
  return authed<{ results: { key: string; status: string; error?: string }[]; state: import("@/lib/fieldOutbox").ServerEntry[]; lamport: number }>(
    `/api/field/sync?lang=${curLang()}`, { method: "POST", body: JSON.stringify({ device, entries }) }, "Không đồng bộ được phiếu thực địa");
}

export function planField(o: { mode: "estimate" | "hunt"; stops: number; teams: number; years: number; seed: number; base: [number, number] | null;
                                split?: "nearest" | "balanced"; maxKm?: number | null }) {
  return authed<FieldPlan>(`/api/field/plan?lang=${curLang()}`, { method: "POST", body: JSON.stringify({
    mode: o.mode, stops: o.stops, teams: o.teams, years: o.years, seed: o.seed, split: o.split ?? "nearest",
    ...(o.maxKm ? { max_km: o.maxKm } : {}),
    ...(o.base ? { base_lat: o.base[0], base_lon: o.base[1] } : {}) }) }, "Không lập được kế hoạch thực địa");
}

/** Lịch nước theo tháng của cả danh mục (10/12/2026) — chỉ đọc lịch sử nước đã có. */
export type MonthBoardRow = { id: number; name: string; lat: number; lon: number; state: string;
  months?: { wet: number; seen: number }[]; first?: string; last?: string; n_years?: number; n_events?: number };
export type MonthBoard = { n_plots: number; truncated: boolean; max_plots: number; evaluated: number; rows: MonthBoardRow[];
  months: { month: number; plot_years_wet: number; plot_years_seen: number; plots_wet: number; share_pct: number | null }[];
  peak_months: number[]; counts: Record<string, number>; note: string };
export function getMonthBoard() {
  return authed<MonthBoard>(`/api/plots/month-board?lang=${curLang()}`, { method: "GET" }, "Không tải được lịch nước theo tháng");
}

export type RiceBoardRow = { id: number; name: string; lat: number; lon: number;
  state: "rice" | "unread" | "unavailable" | "urban" | "canopy" | "water" | "not_rice" | string;
  years?: Record<string, { n: number; starts: string[]; sparse: boolean; partial: boolean }>; typical?: number | null;
  max?: number | null; n_seasons?: number };
export type RiceBoard = { rows: RiceBoardRow[]; years: string[]; truncated: boolean; n_plots: number;
  counts: { rice: number; unread: number; other: number }; note: string };
export function getRiceBoard() {
  return authed<RiceBoard>(`/api/plots/rice-calendar?lang=${curLang()}`, { method: "GET" }, "Không tải được lịch vụ lúa");
}

/** Thử ngược chỉ số cho cả danh mục (10/12/2026) — chỉ đọc lịch sử nước đã có. */
export type IndexPortfolio = { n_plots: number; evaluated: number; truncated: boolean; max_plots: number; unread: number; unavailable: number;
  blind: number; skipped: number; no_season: number; no_landcover: number;
  trigger: { cover: string; min_scenes: number; months: number[] | null; exclude_crop_starts: boolean };
  seasons: { label: string; year: number; observed: number; triggered: number; share_pct: number; payout?: number }[];
  worst: { label: string; year: number; observed: number; triggered: number; share_pct: number; payout?: number } | null;
  plots: { id: number; name: string; lat: number; lon: number; state: string; freq?: number; years_observed?: number;
            years_triggered?: number; crop_only_seasons?: number; message?: string }[];
  crop_warning_plots: number; note: string; sum_insured?: number; expected_payout_per_year?: number; total_insured?: number };
export function getIndexPortfolio(o: { cover: string; minScenes: number; months: number[]; sumInsured?: number | null; excludeCrop: boolean }) {
  const q = new URLSearchParams({ cover: o.cover, min_scenes: String(o.minScenes), months: o.months.join(","),
    exclude_crop_starts: String(o.excludeCrop), lang: curLang() });
  if (o.sumInsured) q.set("sum_insured", String(o.sumInsured));
  return authed<IndexPortfolio>(`/api/plots/index-portfolio?${q}`, { method: "GET" }, "Không thử ngược được cả danh mục");
}

export function getPortfolioOverview() {
  return authed<PortfolioOverview>("/api/plots/overview", { method: "GET" },
    "Không quét được danh mục");
}

export function getRoadmap() {
  return getJson<Roadmap>("/api/roadmap", "Không tải được trạng thái luồng");
}

// ---- KẾ HOẠCH THỬA CỦA BẠN (gom 4 hướng: việc cần làm · ngày an toàn ·
//      giá trị chịu rủi ro · tự canh) ----
export type PlanAction = {
  id: string;
  name: string;
  icon: string;
  risk_level: string;
  headline: string;
  do: string;
  when: string | null;
  when_weekday: string;
  lead_days: number | null;
  peak: number | null;
  unit: string | null;
  can_ask: boolean;
};
export type PlanDay = {
  date: string;
  weekday: string;
  safe: boolean;
  // 8/11/2026: không cảnh báo NHƯNG có hiểm hoạ thời tiết chưa kết luận được — không phải "an toàn".
  unknown?: boolean;
  hazards: string[];
};
export type PlanValueItem = {
  id: string;
  name: string;
  icon: string;
  loss_pct: [number, number];
  stake_lo: number;
  stake_hi: number;
  stake_text: string;
  lead_days: number | null;
};
// Loại đất THẬT tại thửa — ESA WorldCover 10 m (backend services/landuse.py).
export type LandUseClass = { code: number; name: string; group: string; pct: number };
export type LandUse = {
  source: string;
  year: string | null;
  pixels: number;
  classes: LandUseClass[];
  group_pct: Record<string, number>;
  dominant_group: "tree" | "open" | "crop" | "built" | "water" | "mixed";
  dominant_pct: number;
  label: string;
};
export type PlanValue = {
  available: boolean;
  // false = không quy ra tiền theo cây trồng (đất xây dựng, mặt nước, chưa rõ
  // cây gì) — `assumption` nói lý do, người dùng có thể tự chọn loại cây.
  applicable: boolean;
  at_risk: boolean;
  crop: string | null;
  crop_label: string | null;
  crop_value_range?: [number, number];
  area_ha?: number | null;
  per_unit?: boolean;
  items: PlanValueItem[];
  worst_lo: number;
  worst_hi: number;
  plot_lo?: number;
  plot_hi?: number;
  plot_text?: string;
  headline: string;
  assumption: string;
  land_use: LandUse | null;
  land_use_note?: string | null;
};
export type PlanWatch = {
  grade: string;
  score: number;
  n_alerts: number;
  real_data_ratio: number;
  headline: string;
  capability: string;
};
export type PlanCrop = { id: string; label: string };
export type PlotPlan = {
  serviceable: boolean;
  message?: string;
  location?: { lat: number; lon: number };
  generated_at?: string;
  n_alerts?: number;
  actions?: PlanAction[];
  safe_window?: { days: PlanDay[]; safe_dates: string[]; headline: string };
  value?: PlanValue;
  watch?: PlanWatch;
  crops?: PlanCrop[];
};

// crop bỏ trống → máy chủ tự chọn theo loại đất thật (chỉ giả định lúa ở đất
// trồng trọt). Có crop → người dùng chủ động chọn.
export function getPlan(lat: number, lon: number, areaHa?: number, crop?: string | null) {
  const body: Record<string, number> = { lat, lon };
  if (areaHa != null) body.area_ha = areaHa;
  const q = crop ? `crop=${encodeURIComponent(crop)}&` : "";
  return postJson<PlotPlan>(`/api/plan?${q}lang=${curLang()}`, body,
    "Không dựng được kế hoạch thửa");
}

// ---- VÒNG LẶP TIN CẬY: sổ điểm tự chấm + một chạm (moat) ----
export type ScorecardRates = {
  pod_pct: number | null;   // bắt được bao nhiêu % số đợt thực tế
  far_pct: number | null;   // báo bừa
  csi_pct: number | null;   // điểm tổng hợp
};
export type ScorecardModule = ScorecardRates & {
  module_id: string;
  name: string;
  scored: number;
  counts: Record<string, number>;
  enough: boolean;
};
export type GroundTruth = {
  observations: number;
  by_source: Record<string, number>;
  by_onetap: number;
  cells_covered: number;
  note: string;
};
export type ScorecardRegime = ScorecardRates & {
  id: string; label: string; from: string; to: string | null;
  counts: Record<string, number>; scored: number; enough: boolean;
};
export type Scorecard = ScorecardRates & {
  window_days: number;
  module_id: string | null;
  regimes?: ScorecardRegime[];
  forecast_sources?: Record<string, number>;
  counts: Record<string, number>;
  scored: number;
  pending: number;
  verified_by_people: number;
  enough: boolean;
  min_sample: number;
  headline: string;
  method: string;
  by_module: ScorecardModule[];
  ground_truth: GroundTruth;
};

export function getScorecard(days = 90) {
  // 25 s mỗi lần × 3 lần (kiểm 18/11/2026): máy chủ vừa thức dậy thì lần đầu có thể treo — cắt và thử lại thay vì kẹt "Đang tải".
  return getJson<Scorecard>(`/api/scorecard?days=${days}&lang=${curLang()}`,
    "Không tải được sổ điểm", 25_000);
}

// M4 — bản tin sáng.
export function getBriefStatus() {
  return authed<{ enabled: boolean }>("/api/brief/status", { method: "GET" },
    "Không tải được trạng thái bản tin");
}
export function toggleBrief(on: boolean) {
  return authed<{ enabled: boolean }>(`/api/brief/toggle?on=${on}`,
    { method: "POST" }, "Không đổi được bản tin");
}
export function previewBrief() {
  return authed<{ sent: number; title?: string; body?: string; message?: string }>(
    "/api/brief/preview", { method: "POST" }, "Không gửi thử được bản tin");
}

// M1 — Web Push.
export function getPushKey() {
  return getJson<{ configured: boolean; public_key: string | null }>(
    "/api/push/key", "Không tải được khoá push");
}
export function subscribePush(sub: unknown) {
  return authed<void>("/api/push/subscribe",
    { method: "POST", body: JSON.stringify(sub) }, "Không đăng ký được push");
}
export function testPush() {
  return authed<{ sent: number }>("/api/push/test", { method: "POST" },
    "Không gửi thử được");
}

// A5 — nguồn gốc dữ liệu + công thức tái lập cho một cảnh báo.
export type AlertLineage = {
  alert_id: number;
  inputs: Record<string, unknown>;
  model: { thresholds: { safe: number; warning: number }; note: string;
           calibration: Record<string, unknown> };
  sources: string[];
  reproduce: { steps: string[]; verify_api: string; backtest_api: string } | null;
  verification: Record<string, unknown>;
  lineage_hash: string;
  lineage_short: string;
};
export function getAlertLineage(alertId: number) {
  return authed<AlertLineage>(`/api/explain/${alertId}/lineage`, { method: "GET" },
    "Không tải được nguồn gốc");
}

// A9/G1 — ký tờ trình rủi ro bằng mã băm để bên nhận tự kiểm bản in không bị sửa.
export type SignedReport = {
  hash: string; short: string; signed_at: string; verify_note: string;
  [k: string]: unknown;
};
export function signReport(facts: Record<string, unknown>) {
  return postJson<SignedReport>("/api/report/sign", facts,
    "Không ký được báo cáo");
}

// A3 — dự báo xác suất 7 ngày tới từ tổ hợp vật lý (P10/P50/P90 + % vượt ngưỡng).
export type ProbForecast = {
  available: boolean;
  message?: string;
  module_id?: string;
  members?: number;
  p10?: number; p50?: number; p90?: number;
  prob_exceed_warning?: number;
  prob_exceed_watch?: number;
  sentence?: string;
};
export function getProbability(moduleId: string, lat: number, lon: number) {
  return postJson<ProbForecast>(`/api/probability/${encodeURIComponent(moduleId)}`,
    { lat, lon }, "Không tính được xác suất");
}

// A2 — rào chắn số: đã chặn bao nhiêu lần LLM bịa số (công bố như sổ điểm).
export type GuardStats = {
  checked: number; redacted_answers: number; numbers_removed: number; note: string;
};
export function getGuardStats() {
  return publicJson<GuardStats>("/api/guard/stats", "Không tải được thống kê rào chắn");
}

export type ScorecardBucket = ScorecardRates & {
  from: string; to: string; counts: Record<string, number>; scored: number;
};
export function getScorecardTimeline(days = 180, buckets = 12) {
  return getJson<{ buckets: ScorecardBucket[] }>(
    `/api/scorecard/timeline?days=${days}&buckets=${buckets}`,
    "Không tải được xu hướng sổ điểm");
}

// Bản đồ độ tin cậy — phần mềm ĐÃ được kiểm chứng ở ĐÂU (theo ô lưới ~55 km).
export type ReliabilityCell = ScorecardRates & {
  cell: string;
  lat: number;
  lon: number;
  scored: number;
  hit: number;
  miss: number;
  false_alarm: number;
  enough: boolean;
  label: string;
  grid_deg: number;
};
export type ReliabilityResult = {
  cells: ReliabilityCell[];
  window_days: number;
  module_id: string | null;
  min_cell_sample: number;
  grid_deg: number;
  note: string;
};
export function getReliability(days = 365, moduleId?: string) {
  const q = new URLSearchParams({ days: String(days) });
  if (moduleId) q.set("module_id", moduleId);
  return publicJson<ReliabilityResult>(`/api/reliability?${q}`,
    "Không tải được bản đồ độ tin cậy");
}

// ---- Một chạm: câu hỏi công khai sau link cảnh báo (KHÔNG cần đăng nhập) ----
export type TapOption = { value: "yes" | "no" | "unsure"; label: string };
export type TapQuestion = {
  alert_id: number;
  module_id: string;
  asked_on: string;
  headline: string;
  question: string;
  options: TapOption[];
  answered: boolean;
  outcome: string | null;
  why: string;
  token?: string;
  plot_id?: number | null;     // chỉ có ở /api/questions (đã đăng nhập) — để trang thửa lọc câu của đúng thửa
  plot_lat?: number | null;
  plot_lon?: number | null;
};
export type TapResult = {
  already: boolean;
  outcome: string | null;
  message: string;
  // M5 — đóng góp vừa rồi có ích thế nào (quan sát thứ mấy ở vùng, còn mấy lần).
  contribution?: {
    count_in_region: number;
    min_needed: number;
    remaining: number;
    enough: boolean;
    message: string;
  };
};

export function getTapQuestion(token: string) {
  return getJson<TapQuestion>(`/api/tap/${encodeURIComponent(token)}?lang=${curLang()}`,
    "Liên kết không hợp lệ hoặc đã hết hạn");
}
export function sendTapAnswer(token: string, answer: "yes" | "no" | "unsure") {
  return postJson<TapResult>(`/api/tap/${encodeURIComponent(token)}?lang=${curLang()}`, { answer },
    "Không gửi được câu trả lời");
}

// Câu hỏi đang chờ CHÍNH người này trả lời — để đóng vòng ngay trong app.
export function getMyQuestions(limit = 5) {
  return authed<{ questions: TapQuestion[]; count: number }>(
    `/api/questions${_lp(`?limit=${limit}`)}`, { method: "GET" },
    "Không tải được câu hỏi cần bạn xác nhận");
}

// ---- HỒ SƠ ĐẤT SỐ: phát hành một lần, ký Ed25519, móc xích sổ đăng ký công khai ----
export type DossierCheck = { id: "content" | "entry" | "signature" | "chain" | "evidence"; ok: boolean; label: string };
export type DossierVerification = { valid: boolean; checks: DossierCheck[] };
export type DossierModule = {
  id: string; name: string; risk_level: string; status: string; is_real: boolean;
  threat?: boolean; headline: string;
};
// Ảnh thực địa ĐÃ KIỂM (backend services/evidence.py) — không bao giờ kèm toạ độ GPS gốc.
export type EvidenceCheck = { id: "gps" | "location" | "time" | "edited" | "duplicate"; ok: boolean | null; label: string };
export type FieldEvidence = {
  id: string;
  verdict: "match" | "review" | "mismatch";
  verdict_label: string;
  checks: EvidenceCheck[];
  distance_m: number | null;
  taken_at: string | null;
  sha256: string;
  phash: string;
  thumb_sha256: string;
  thumb_url: string;
  caveat: string;
  name?: string;
};
export const evidenceThumbSrc = (e: { thumb_url: string }) => `${BASE}${e.thumb_url}`;

async function fileToB64(f: File): Promise<string> {
  // Gửi ẢNH GỐC (còn EXIF). Không thu nhỏ bằng canvas — canvas xoá sạch EXIF.
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) {
    bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}

export async function uploadEvidence(lat: number, lon: number, areaHa: number | null | undefined, file: File) {
  const body: Record<string, unknown> = { lat, lon, name: file.name, data_b64: await fileToB64(file) };
  if (areaHa != null) body.area_ha = areaHa;
  const r = await apiFetch(`${BASE}/api/evidence?lang=${curLang()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${file.name}: ${await errMessage(r, "Không kiểm được ảnh")}`);
  return (await r.json()) as FieldEvidence;
}

export type DossierFacts = {
  // GĐ3 — kết quả kiểm chứng tin đăng đóng băng vào hồ sơ (không có nguyên văn tin).
  listing_check?: { checked_at: string; note: string; counts: Record<string, number>;
                    claims: { type: string; label: string; verdict: "consistent" | "contradicted" | "insufficient"; evidence: string; source: string }[] };
  schema: string;
  lang: string;
  // "eudr_plot" = Hồ sơ vườn chuẩn EUDR (xem EudrDossierFacts); vắng = hồ sơ đất số.
  kind?: "eudr_plot";
  location: { lat: number; lon: number; area_ha: number | null };
  land_use: LandUse | null;
  terrain: NonNullable<Passport["terrain"]> | null;
  history_10y: Record<string, PassportHazard> | null;
  water_history_radar?: { n_scenes: number; first: string; last: string; n_events: number;
    events: { start: string; end: string; peak_cover: string; n_scenes: number; min_p50_db: number; flag_pct?: number; min_flag_db?: number }[];
    method: string; limits: string } | null;
  history_caveat: string | null;
  // Từ 3/10/2026 hồ sơ KHÔNG ký dự báo (predictions_included=false); hồ sơ cũ vẫn có.
  predictions_included?: boolean;
  predictions_note?: string;
  evidence_classes?: Record<string, string>;
  current_risk?: {
    assessed_at: string;
    terrascore: { score: number; grade: string; summary: string };
    real_data_ratio: number;
    modules: DossierModule[];
    not_assessed_in_dossier: string[];
  } | null;
  track_record?: {
    window_days?: number; scored?: number; pending?: number; enough?: boolean;
    min_sample?: number; headline?: string;
    pod_pct?: number | null; far_pct?: number | null; csi_pct?: number | null;
  } | null;
  sources: string[];
  missing: string[];
  disclaimer: string;
  field_evidence?: FieldEvidence[];
  // Mô hình học sâu TerraTwin trên ảnh Sentinel-2 mới nhất vs WorldCover 2021.
  land_change?: {
    changed: boolean; flags: string[]; headline: string;
    before: { source: string; groups_pct: Record<string, number> };
    now: { source: string; groups_pct: Record<string, number>;
           image: { item: string; date: string; clear_pct_at_plot: number; offset_removed: boolean } };
    delta_pts: Record<string, number>;
    model: { miou_holdout: number | null; holdout_provinces?: string[] };
    caveat: string;
  } | null;
};
export type DossierProof = {
  schema: string; facts_hash: string; prev_hash: string; entry_hash: string;
  algorithm: string; key_id: string; signature: string;
};
export type DossierDoc = { id: string; seq: number; issued_at: string; facts: DossierFacts & Partial<EudrDossierFacts>; proof: DossierProof };
export type Dossier = DossierDoc & {
  checks?: { others: number; by_via: { web: number; file: number; ai: number }; last: string | null };
  water_annual?: FloodAnnualIndex | null;    // chỉ số ngập đo thật, tính lại từ phần nước ĐÃ KÝ (3/12/2026)
  url: string; qr: string | null; verification: DossierVerification;
  facts_canonical?: string;
  revealed?: Record<string, { value: string; ok: boolean }>;
  disclosure?: { token: string; url: string; stored: boolean };
  transparency?: { seq: number; leaf_index: number; tree_size: number; leaf_hash: string; root_hash: string; proof: string[];
                   head: { tree_size: number; root_hash: string; timestamp: string; key_id: string; signature: string } } | null;
  monitor?: { checked_at: string; level: string; issued_level: string; changed: boolean; why?: string[];
              reasons?: string[]; s2_after?: string | null } | null;
  narrative?: DossierNarrative | null;
  anchor?: DossierAnchor | null;
};
// GĐ4 — lời diễn giải: mỗi câu dẫn id bằng chứng; bằng chứng dựng thẳng từ nội dung đã ký.
export type EvidenceItem = { label: string; value: string; source: string; measured: string; reproduce: string; url?: string | null };
export type DossierNarrative = {
  mode: "template" | "llm"; blocked_sentences: number; note: string;
  sentences: { id: string; text: string; evidence: string[]; by?: "llm" }[];
  evidence: Record<string, EvidenceItem>;
};
// GĐ4 — neo gốc cây vào Bitcoin bằng OpenTimestamps (mục lục trên nhánh transparency-log).
export type DossierAnchor = {
  status: "confirmed" | "pending" | "not_yet" | "root_mismatch" | "unavailable";
  tree_size?: number; root_hash?: string; sth_timestamp?: string; submitted_at?: string | null;
  bitcoin_height?: number | null; bitcoin_time?: string | null;
  leaf_index?: number; leaf_hash?: string; proof?: string[];
  sth_url?: string | null; ots_url?: string | null; branch: string; latest_anchor_size?: number | null;
};
export type DossierFileCheck = {
  valid: boolean; found: boolean; matches_registry?: boolean;
  registry?: DossierVerification; message: string;
};

/* Hồ sơ TRÌNH DUYỆT NÀY đã phát hành (3/12/2026) — mở lại thì gửi self=1 để máy chủ không đếm chủ hồ sơ là "bên khác kiểm"
 * (backend/app/services/dossier_checks.py). Chỉ là danh sách mã trên máy; xoá đi thì chỉ làm số đếm hơi cao hơn, không mất gì. */
const MY_DOSSIERS = "tt-my-dossiers";
export function rememberMyDossiers(ids: string[]) {
  try {
    const cur: string[] = JSON.parse(localStorage.getItem(MY_DOSSIERS) || "[]");
    const next = [...ids.filter((i) => i && !cur.includes(i)), ...cur].slice(0, 500);
    localStorage.setItem(MY_DOSSIERS, JSON.stringify(next));
  } catch { /* trình duyệt chặn bộ nhớ: bỏ qua */ }
}
export function isMyDossier(id: string): boolean {
  try { return (JSON.parse(localStorage.getItem(MY_DOSSIERS) || "[]") as string[]).includes(id); } catch { return false; }
}

export async function issueDossier(lat: number, lon: number, areaHa?: number | null, evidenceIds: string[] = [],
                                   listingText?: string) {
  // Không bắt buộc đăng nhập (người mua đất thường chưa có tài khoản); có token
  // thì gửi kèm để hồ sơ gắn với tài khoản.
  const body: Record<string, unknown> = { lat, lon, evidence_ids: evidenceIds };
  if (areaHa != null) body.area_ha = areaHa;
  if (listingText) body.listing_text = listingText;   // GĐ3 — máy chủ đối chiếu lại, không lưu nguyên văn
  const r = await apiFetch(`${BASE}/api/dossier?lang=${curLang()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không phát hành được hồ sơ đất số"));
  const d = (await r.json()) as Dossier;
  rememberMyDossiers([d.id]);
  return d;
}

/** Chỉ dấu neo Bitcoin + đường kiểm toán của một hồ sơ (cho /kiem) — không đếm là một lượt xem hồ sơ. */
export function getDossierAnchor(id: string) {
  return getJson<{ id: string; seq: number; anchor: DossierAnchor | null }>(`/api/dossier/${encodeURIComponent(id)}/anchor`, "Không đọc được dấu neo");
}

export function getDossier(id: string, token?: string | null, asOwner = false) {
  // asOwner: cán bộ HTX in thẻ cho hộ của mình — không được tính là "bên khác kiểm".
  const self = asOwner || (typeof window !== "undefined" && isMyDossier(id)) ? "&self=1" : "";
  return getJson<Dossier>(`/api/dossier/${encodeURIComponent(id)}?lang=${curLang()}${token ? `&d=${encodeURIComponent(token)}` : ""}${self}`,
    "Không tải được hồ sơ");
}

export function verifyDossierFile(doc: unknown) {
  return postJson<DossierFileCheck>(`/api/dossier/verify?lang=${curLang()}`, doc,
    "Không kiểm được tệp hồ sơ");
}

// ---- THẨM ĐỊNH HÀNG LOẠT: CSV nhiều thửa → bảng rủi ro danh mục (cần đăng nhập) ----
export type BatchRow = {
  ref: string; lat: number; lon: number; area_ha: number | null;
  land_group: string | null; land_label: string | null;
  risk_level: "danger" | "warning" | "safe" | "unknown";
  score: number | null; grade: string | null; drivers: string[];
  history_10y: Record<string, number>; real_data_ratio: number | null; error: string | null;
};
export type BatchSummary = {
  n: number; n_ok: number; n_failed: number;
  by_risk: Record<string, number>; by_land: Record<string, number>; grades: Record<string, number>;
  top_drivers: [string, number][]; history_10y_plots: Record<string, number>;
  total_ha: number; at_risk_ha: number; at_risk_pct: number | null;
  watchlist: string[]; headline: string;
  // 7/12/2026 — rủi ro tập trung theo vị trí (backend services/concentration.py: DBSCAN + Union-Find)
  concentration?: PortfolioConcentration;
};
export type ConcentrationCluster = { n: number; share_pct: number; refs: string[]; center: { lat: number; lon: number };
  radius_km: number; at_risk: number; flood_history: number; area_ha: number | null; flagged: boolean };
export type PortfolioConcentration = { available: boolean; eps_km: number; min_pts: number; n_plots?: number; n_isolated?: number;
  clusters: ConcentrationCluster[]; flagged?: boolean; headline: string; method: string; note: string };
export type BatchRowError = { line: number; message: string };
export type BatchState = {
  id: string; state: "queued" | "running" | "done" | "error" | null;
  title?: string; created_at?: string;
  // phase "paused_quota": nguồn dữ liệu đang chặn vì quá hạn mức — lô TẠM DỪNG chờ.
  progress?: { done: number; total: number; current: string; phase?: string; detail?: unknown };
  summary?: BatchSummary; rows?: BatchRow[]; error?: string; message?: string;
};
export type BatchRunInfo = { id: string; title: string; n_rows: number; created_at: string; headline: string | null };

export const batchTemplateUrl = () => `${BASE}/api/batch/template`;

export async function submitBatch(csv: string, title: string) {
  const r = await apiFetch(`${BASE}/api/batch?lang=${curLang()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ csv, title }),
  });
  if (r.ok) return (await r.json()) as { job_id: string; rows: number; errors: BatchRowError[] };
  let rowErrors: BatchRowError[] = [];
  try {
    const d = await r.clone().json();
    rowErrors = d?.detail?.errors ?? [];
  } catch { /* ignore */ }
  const e = new Error(await errMessage(r, "Không gửi được lô thẩm định")) as Error & { rowErrors?: BatchRowError[] };
  e.rowErrors = rowErrors;
  throw e;
}

export function getBatch(id: string) {
  return authed<BatchState>(`/api/batch/${encodeURIComponent(id)}`, {}, "Không tải được lần thẩm định");
}

/** 8/12/2026 — tiến độ ĐẨY VỀ bằng Server-Sent Events (backend routes_batch.batch_events). Đọc luồng bằng fetch (gửi được
 *  header đăng nhập — EventSource buộc đưa mã vào đường dẫn). Trả "done" khi lô xong/lỗi, "reconnect" khi máy chủ muốn mở
 *  lượt mới (giữ máy chủ miễn phí không ngủ); ném lỗi nếu luồng hỏng → nơi gọi quay về hỏi lặp. */
export async function streamBatch(id: string, onState: (s: BatchState) => void, signal: AbortSignal): Promise<"done" | "reconnect"> {
  const r = await fetch(`${BASE}/api/batch/${encodeURIComponent(id)}/events`, { headers: authHeaders(), signal });
  if (!r.ok || !r.body) throw new Error(`SSE ${r.status}`);
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return "reconnect";
    buf += dec.decode(value, { stream: true });
    let cut: number;
    while ((cut = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, cut);
      buf = buf.slice(cut + 2);
      const ev = /^event: (.+)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (ev === "progress" && data) {
        const s = JSON.parse(data) as BatchState;
        onState(s);
        if (s.state === "done" || s.state === "error") return "done";
      } else if (ev === "reconnect") return "reconnect";
      else if (ev === "gone") throw new Error("SSE gone");
    }
  }
}

export function listBatches() {
  return authed<{ max_rows: number; active: { id: string; state: string; progress?: BatchState["progress"] } | null; runs: BatchRunInfo[] }>(
    "/api/batch", {}, "Không tải được lịch sử thẩm định");
}

export function deleteBatch(id: string) {
  return authed<void>(`/api/batch/${encodeURIComponent(id)}`, { method: "DELETE" }, "Không xoá được");
}

export async function downloadBatchCsv(id: string) {
  const r = await apiFetch(`${BASE}/api/batch/${encodeURIComponent(id)}/csv`, { headers: authHeaders() });
  if (!r.ok) throw new Error(await errMessage(r, "Không tải được CSV"));
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `terratwin-tham-dinh-${id.slice(0, 8)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

// ---- HỒ SƠ VƯỜN CHUẨN EUDR: ranh thửa chuẩn GeoJSON EU + sàng lọc phá rừng sau 31/12/2020 ----
export type GeoGeometry = { type: "Point" | "MultiPoint" | "Polygon" | "MultiPolygon"; coordinates: unknown };
export type EudrIssue = { code: string; level: "error" | "warning" | "fixed"; message: string; other?: string; line?: number };
export type EudrPlot = {
  index: number; ref: string; src: string | null; producer: string | null; country: string | null;
  area_declared_ha: number | null; kind: "point" | "polygon" | null; geometry: GeoGeometry | null;
  area_ha: number | null; area_source: "polygon" | "declared" | "eu_default" | null;
  centroid: { lat: number; lon: number } | null; bbox: number[] | null; n_vertices: number;
  issues: EudrIssue[]; valid: boolean;
};
export type EudrValidation = {
  format: string; file_errors: EudrIssue[]; plots: EudrPlot[];
  summary: { n: number; n_valid: number; n_errors: number; n_warnings: number; n_fixed: number;
             n_polygons: number; n_points: number; total_ha: number; by_code: Record<string, number>;
             eu_ready: boolean; headline: string };
};
export type EudrLevel = "low" | "review" | "high" | "unknown";
export type EudrMap = { id: string; name: string; collection: string; res_m: number; pct: number | null;
                        pixels?: number; items?: string[]; buffered_m?: number; years?: number[] };
export type EudrS2 = { item: string; date: string; clear_pct: number; ndvi_mean: number;
                       processing_baseline: string | null; image: { url: string; bbox: number[] } } | null;
export type EudrTmf = {
  id: string; name: string; name_en?: string; source?: string; pixels: number; base_year: number; last_year: number;
  forest2020_pct: number; undisturbed2020_pct: number; lost_after_2020_pct: number; lost_after_2020_ha: number;
  degraded_after_2020_pct: number; lost_by_year: Record<string, number>; degraded_by_year: Record<string, number>;
  buffered_m?: number;
};
export type EudrHansen = {
  id: string; name: string; name_en?: string; source?: string; pixels: number; version: string; canopy_min: number;
  treecover2000_pct: number; loss_2001_2020_pct: number; loss_after_2020_pct: number; loss_after_2020_ha: number;
  loss_by_year: Record<string, number>; last_year: number; buffered_m?: number;
};
export type EudrScreening = {
  method: string; cutoff: string; computed_at: string; level: EudrLevel; label: string; reasons: string[];
  plot: { area_ha: number | null; kind: string | null; geometry_used: "polygon" | "circle_from_point";
          centroid: { lat: number; lon: number } | null };
  forest_2020: EudrMap[];
  wc2021: (EudrMap & { pct: number }) | null;
  io_trajectory: { year: number; tree_pct: number | null; item?: string | null }[];
  s2: { before: EudrS2; after: EudrS2; windows?: { before: string[]; after: string[] } };
  protected: { checked: boolean; inside: string[]; source?: string };
  // Bản đồ rừng 2020 của chính EU (JRC GFC2020 v4) — THAM CHIẾU, không bỏ phiếu ở quy tắc v1 (nâng cấp 24/11/2026).
  eu_reference?: { id: string; name: string; name_en?: string; source?: string; pct: number | null; pixels?: number;
                   layer?: string; buffered_m?: number } | null;
  // Hai bản đồ MẤT RỪNG SAU MỐC theo năm — THAM CHIẾU, không bỏ phiếu ở quy tắc v1 (nâng cấp 25/11/2026).
  loss_reference?: { tmf: EudrTmf | null; hansen: EudrHansen | null };
  signals: { votes?: string[]; strong?: string[]; io_before_pct?: number | null; io_after_pct?: number | null;
             io_drop_pts?: number | null; ndvi_drop?: number | null; loss?: boolean; loss_by?: string[] };
  thresholds: Record<string, number>;
  caveats: string[];
  dossier_id?: string;
};
export type EudrDossierFacts = {
  schema: string; kind: "eudr_plot"; lang: string;
  plot: { ref: string; producer: string | null; country: string; commodity: string | null; commodity_label: string | null;
          kind: "point" | "polygon"; geometry: GeoGeometry; area_ha: number; area_source: string;
          centroid: { lat: number; lon: number }; n_vertices: number };
  eu_format: { valid: boolean; issues: EudrIssue[]; rules: string };
  screening: EudrScreening;
  evidence_classes: Record<string, string>;
  predictions_included: boolean;
  sources: string[]; reproduce: string; disclaimer: string;
  disclosure?: { scheme: string; fields: Record<string, string> };
  land_document?: { fields: LandDocFields; checks: { id: string; ok: boolean | null; label: string }[];
                    verdict: "ok" | "review" | "red_flag"; label: string; image_sha256: string | null; source: string };
};
export type EudrMethod = {
  rule_version: string; cutoff: string; thresholds: Record<string, number>; sources: string[];
  levels: Record<EudrLevel, string>;
  eu_rules: { min_decimals: number; point_max_ha: number; default_point_ha: number; max_file_mb: number };
  max_screen_per_set: number;
  validation: { run_at: string; rule_version: string; n: number; metrics: Record<string, number | null>;
                pass_thresholds: Record<string, number>; passed: boolean;
                counts: Record<string, Record<EudrLevel, number>> } | null;
  validation_protocol: { registered: string; reference: string; sets: Record<string, { criteria: string; expected: string }>;
                         pass_thresholds: Record<string, number>; per_set: number; region: { note: string } } | null;
  validation_history?: {
    rule_version: string; sample: string; n: number; run_at?: string; passed: boolean;
    metrics: Record<string, number | null>; metrics_v1_same_sample?: Record<string, number | null>;
    pass_thresholds?: Record<string, number>; decision: string | null;
    by_region?: Record<string, Record<string, { n: number; ok_v2: number }>>;
    post_hoc_diagnosis: { label: string; finding: string; next_step: string;
                          never_forest_not_low: number; of_which_all_3_maps_ge_50pct_2020: number } | null;
  }[];
};
export type EudrPlotInput = { geometry: GeoGeometry; ref?: string; producer?: string; area_ha?: number | null;
                              gps_accuracy_m?: number | null };

export function eudrValidate(text: string, filename = "") {
  return postJson<EudrValidation>(`/api/eudr/validate?lang=${curLang()}`, { text, filename },
    "Không kiểm được tệp ranh thửa");
}

export function eudrScreen(p: EudrPlotInput) {
  return postJson<{ plot: EudrPlot; screening: EudrScreening | null }>(`/api/eudr/screen?lang=${curLang()}`, p,
    "Không sàng lọc được thửa này");
}

export function eudrMethod() {
  return getJson<EudrMethod>(`/api/eudr/method?lang=${curLang()}`, "Không tải được phương pháp");
}

function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export async function eudrExport(body: { text?: string; filename?: string; geometry?: GeoGeometry; ref?: string;
                                         producer?: string; area_ha?: number | null }) {
  const r = await apiFetch(`${BASE}/api/eudr/export?lang=${curLang()}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không xuất được tệp GeoJSON"));
  saveBlob(await r.blob(), "terratwin-eudr.geojson");
}

export async function eudrIssueDossier(p: EudrPlotInput & { commodity: string; evidence_ids?: string[];
                                                              hide_producer?: boolean; land_document?: LandDocInput | null }) {
  const r = await apiFetch(`${BASE}/api/eudr/dossier?lang=${curLang()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(p),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không phát hành được hồ sơ vườn"));
  const d = (await r.json()) as Dossier;
  rememberMyDossiers([d.id]);
  return d;
}

export type EudrSetInfo = { id: string; title: string; commodity: string; n_plots: number; state: string;
                            created_at: string; headline: string | null;
                            progress: { done: number; total: number; current: string; phase: string } | null };
export type EudrSetSummary = { n: number; n_valid: number; n_invalid: number; n_screened: number;
                               by_level: Record<EudrLevel, number>; ha_by_level: Record<EudrLevel, number>;
                               headline: string; flagged: number };
export type EudrSet = {
  id: string; state: "queued" | "running" | "done"; title: string; commodity: string; producer: string;
  created_at: string; plots: EudrPlot[]; results: Record<string, EudrScreening>; summary: EudrSetSummary;
  progress?: { done: number; total: number; current: string; phase: string }; error?: string;
  checks?: Record<string, number>;     // mã hồ sơ → số lượt bên khác đã kiểm (bảng tiến độ HTX, 3/12/2026)
};

export async function eudrSubmitSet(body: { text: string; filename: string; title: string; commodity: string;
                                            producer: string }) {
  const r = await apiFetch(`${BASE}/api/eudr/sets?lang=${curLang()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errMessage(r, "Không gửi được lô thửa"));
  return (await r.json()) as { set_id: string; screening: number; warning: string | null };
}

export function eudrListSets() {
  return authed<{ max_screen: number; sets: EudrSetInfo[] }>("/api/eudr/sets", {}, "Không tải được các lô thửa");
}

export function eudrGetSet(id: string) {
  return authed<EudrSet>(`/api/eudr/sets/${encodeURIComponent(id)}?lang=${curLang()}`, {}, "Không tải được lô thửa");
}

export function eudrDeleteSet(id: string) {
  return authed<void>(`/api/eudr/sets/${encodeURIComponent(id)}`, { method: "DELETE" }, "Không xoá được");
}

export async function eudrSetDossiers(id: string) {
  const r = await authed<{ n: number; issued: { ref: string; id: string; url: string }[] }>(
    `/api/eudr/sets/${encodeURIComponent(id)}/dossiers?lang=${curLang()}`, { method: "POST" },
    "Không phát hành được hồ sơ");
  rememberMyDossiers(r.issued.map((x) => x.id));     // cán bộ HTX mở hồ sơ của hộ không tính là "bên khác kiểm"
  return r;
}

export async function eudrDownloadSet(id: string, what: "csv" | "geojson-valid" | "geojson-passed") {
  const path = what === "csv" ? `csv?lang=${curLang()}`
    : `geojson?which=${what === "geojson-passed" ? "passed" : "valid"}`;
  const r = await apiFetch(`${BASE}/api/eudr/sets/${encodeURIComponent(id)}/${path}`, { headers: authHeaders() });
  if (!r.ok) throw new Error(await errMessage(r, "Không tải được tệp"));
  saveBlob(await r.blob(), `terratwin-eudr-${id.slice(0, 8)}-${what}.${what === "csv" ? "csv" : "geojson"}`);
}

// ---- HẠ TẦNG NIỀM TIN ĐỢT 3: sổ đỏ, trợ lý EUDR, lô hàng + chứng thư Merkle, sổ minh bạch ----
export type LandDocFields = {
  so_thua?: string | null; to_ban_do?: string | null; dien_tich_m2?: number | string | null; ma_muc_dich?: string | null;
  muc_dich?: string | null; thoi_han?: string | null; dia_chi_thua?: string | null; so_phat_hanh?: string | null;
  ten_chu?: string | null; confidence?: number | null;
};
export type LandDocCheck = { fields: LandDocFields; checks: { id: string; ok: boolean | null; label: string }[];
                             verdict: "ok" | "review" | "red_flag"; label: string };
export type LandDocInput = { fields: LandDocFields; image_sha256?: string | null; source?: string };

export async function landdocExtract(file: File) {
  const buf = new Uint8Array(await file.arrayBuffer());
  let bin = "";
  for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  const media = /png$/i.test(file.type) ? "image/png" : /webp$/i.test(file.type) ? "image/webp" : "image/jpeg";
  const r = await apiFetch(`${BASE}/api/landdoc/extract?lang=${curLang()}`, {
    method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ data_b64: btoa(bin), media_type: media }),
  });
  if (r.ok) return (await r.json()) as { fields: LandDocFields; image_sha256: string; source: string };
  let sha: string | undefined;
  try { sha = (await r.clone().json())?.detail?.image_sha256; } catch { /* bỏ qua */ }
  const e = new Error(await errMessage(r, "Không đọc được ảnh sổ")) as Error & { imageSha256?: string };
  e.imageSha256 = sha;
  throw e;
}

export function landdocCheck(fields: LandDocFields, areaHa: number | null, producer: string) {
  return postJson<LandDocCheck>(`/api/landdoc/check?lang=${curLang()}`, { fields, area_ha: areaHa ?? undefined, producer },
    "Không đối chiếu được giấy tờ");
}

export type AskCitation = { id: string; title: string; source: string; url: string; text: string; score: number; coverage: number };
export function eudrAsk(q: string) {
  return postJson<{ mode: "llm" | "extractive" | "none"; answer: string; citations: AskCitation[] }>(
    `/api/eudr/ask?lang=${curLang()}`, { q }, "Không hỏi được trợ lý");
}

export type LotDelivery = { dossier_id: string; kg: number; date?: string | null; review_ack?: string | null; entry_hash?: string };
export type LotCheckRow = { dossier_id: string; kg: number; status: "ok" | "warning" | "blocked"; notes: string[]; ref?: string;
                            area_ha?: number; level?: string; issued_at?: string; cap_kg?: number; season_kg?: number; other_lots_kg?: number };
export type LotChecks = { rows: LotCheckRow[]; n: number; n_blocked: number; n_warning: number; quantity_kg: number;
                          area_ha: number; by_level: Record<string, number>; certifiable: boolean; headline: string };
export type Lot = { id: string; ref: string; commodity: string; season: string; operator: string; state: "draft" | "certified";
                    certificate_id: string | null; certificate_url: string | null; created_at: string;
                    deliveries: LotDelivery[]; checks: LotChecks; errors?: string[] };
export type LotIn = { ref: string; commodity: string; season: string; operator: string; deliveries: LotDelivery[] };

export function lotsList() { return authed<{ lots: Lot[] }>("/api/lots", {}, "Không tải được lô hàng"); }
export function lotGet(id: string) { return authed<Lot>(`/api/lots/${encodeURIComponent(id)}`, {}, "Không tải được lô hàng"); }
export function lotCreate(b: LotIn) {
  return authed<Lot>(`/api/lots?lang=${curLang()}`, { method: "POST", body: JSON.stringify(b) }, "Không tạo được lô hàng");
}
export function lotUpdate(id: string, b: LotIn) {
  return authed<Lot>(`/api/lots/${encodeURIComponent(id)}?lang=${curLang()}`, { method: "PUT", body: JSON.stringify(b) },
    "Không cập nhật được lô hàng");
}
export function lotCertify(id: string) {
  return authed<{ lot: Lot; certificate: Dossier }>(`/api/lots/${encodeURIComponent(id)}/certify?lang=${curLang()}`,
    { method: "POST" }, "Không phát hành được chứng thư");
}
export function lotDelete(id: string) { return authed<void>(`/api/lots/${encodeURIComponent(id)}`, { method: "DELETE" }, "Không xoá được"); }
export function lotFromSet(setId: string) {
  return authed<{ commodity: string; operator: string; ref: string; rows: { dossier_id: string; ref: string; level: string; area_ha: number }[] }>(
    `/api/lots/from-set/${encodeURIComponent(setId)}?lang=${curLang()}`, { method: "POST" }, "Không lấy được lô thửa");
}
export async function lotDownload(id: string, what: "dds" | "geojson") {
  const r = await apiFetch(`${BASE}/api/lots/${encodeURIComponent(id)}/${what === "dds" ? `dds?lang=${curLang()}` : "geojson"}`, { headers: authHeaders() });
  if (!r.ok) throw new Error(await errMessage(r, "Không tải được tệp"));
  const blob = what === "dds" ? new Blob([JSON.stringify(await r.json(), null, 2)], { type: "application/json" }) : await r.blob();
  saveBlob(blob, `terratwin-lo-${id}-${what === "dds" ? "dds-nhap.json" : "vi-tri.geojson"}`);
}
export type LotProof = { lot_certificate: string; leaf: { dossier_id: string; entry_hash: string; kg: number }; leaf_data: string;
                         leaf_index: number; tree_size: number; root: string; proof: string[] };
export function lotProof(certId: string, dossierId: string) {
  return getJson<LotProof>(`/api/lot-proof/${encodeURIComponent(certId)}/${encodeURIComponent(dossierId)}?lang=${curLang()}`,
    "Không lấy được bằng chứng thuộc lô");
}
export function dossierDisclosure(id: string) {
  return authed<{ token: string; url: string }>(`/api/dossier/${encodeURIComponent(id)}/disclosure`, {}, "Không lấy được đường link đầy đủ");
}
export type LotCertificateFacts = {
  schema: string; kind: "lot_certificate";
  lot: { ref: string; commodity: string; commodity_label: string; hs_code: string; hs_description: string; season: string;
         operator: string; quantity_kg: number; n_plots: number; area_ha: number; country_of_production: string };
  merkle: { algorithm: string; root: string; size: number; leaf: string };
  mass_balance: { yield_cap_t_ha: number | null; rule: string };
  checks: { by_level: Record<string, number>; n_warning: number; n_blocked: number };
  disclaimer: string;
};

export type FocRun = { date: string; chosen?: string; status: "accepted" | "rejected"; val?: Record<string, number>;
                       test: { balanced_accuracy: number; forest_recall: number; tree_crop_recall?: number; n?: number };
                       pass_thresholds?: Record<string, number>; n?: Record<string, number> };
// ---------- Lịch sử nước nhìn xuyên mây (radar Sentinel-1) ----------
export type WaterEvent = { start: string; end: string; n_scenes: number; dates: string[]; peak_cover: string; min_p50_db: number;
  flag_pct?: number; min_flag_db?: number; flag_date?: string; season?: "in" | "out"; press?: PressMatch | null };
// Sổ lũ công khai (14/11/2026) — backend flood_reports: bài báo ghi ngập đúng huyện cũ / tỉnh trùng đợt radar
export type PressReport = { id: string; publisher: string; published: string; url: string; summary: string;
  area: string | null; via?: string | null };
export type PressMatch = { level: "district" | "province"; reports: PressReport[]; n_reports: number };
export type PressSummary = { n_district: number; n_province: number; n_events: number; province: string;
  registry_size: number; text: string; limits: string };
/** Chỉ số ngập đo thật (backend water_history.annual_index, 3/12/2026): số mùa lũ radar thấy nước / số mùa quan sát đủ. */
export type FloodAnnualIndex = { basis: "season" | "any"; years_observed: number; years_with_water: number; wet_years: number[];
  first_year: number; last_year: number; p_year: number; p_year_ci95: [number, number];
  p_10y: number; p_10y_ci95: [number, number]; p_30y: number; p_30y_ci95: [number, number]; note: string };
/** Lịch vụ lúa đo bằng radar (backend rice_calendar.py, 8/12/2026) — lần cho nước đầu vụ; CẬN DƯỚI. */
export type RiceSeason = { start: string; end: string; n_scenes: number; min_p25_db: number };
export type RiceCalendar = { rule_v: number; crop_pct: number; seasons: RiceSeason[];
  years: { year: number; n_starts: number; starts: string[]; n_scenes: number; median_gap_days: number | null; sparse: boolean; partial: boolean }[];
  max_per_year: number; typical_per_year: number | null; start_months: number[]; text: string; method: string; awd_note: string; limits: string };
export type WaterHistoryResult = { available: boolean; message?: string; n_scenes: number; first: string; last: string;
  annual?: FloodAnnualIndex | null;
  rice_calendar?: RiceCalendar | null;
  // P2-1: ba gạch đầu dòng lời thường (đã từng có nước mấy lần · lần nặng nhất · nên hỏi ai)
  plain_points?: string[] | null;
  track: { orbit: string; relative_orbit: number; collection: string }; events: WaterEvent[]; n_events: number;
  baseline_db: Record<string, number>; series: [string, number, number][]; method: string; limits: string; computed: string;
  water_surface?: { share: string; pct: number; baseline_db: number; note: string } | null;
  n_failed?: number; failed_dates?: string[]; failed_note?: string;
  urban?: { built_pct: number; note: string } | null;
  canopy?: { tree_pct: number; note: string } | null;
  cropland?: { crop_pct: number; note: string } | null;
  n_in?: number; n_out?: number; out_note?: string | null; out_kind?: "irrigation" | "weather" | null;
  flood_season?: { months: number[]; core: number[]; text: string; window?: string; source?: string; rule_v?: number;
                   monthly_mm?: number[] | null };
  rain_monthly?: { monthly_mm: number[]; window?: string } | null;
  // Một câu lời thường (việc b, 2/11/2026) — backend water_history.plain
  plain?: { level: "water" | "dry" | "blind" | "water_body"; count: number; text: string; short: string } | null;
  press?: PressSummary };
export type WaterJob = { state: "queued" | "running" | "done" | "error"; job_id?: string; id?: string;
  progress?: { done: number; total: number }; result?: WaterHistoryResult; message?: string;
  elapsed_s?: number; queued_s?: number };
// Số đợt nước radar của nhiều thửa, CHỈ từ bộ nhớ đệm máy chủ (không chạy radar) — đặt cạnh điểm hiểm hoạ 7 ngày.
export type WaterSummary = { lat: number; lon: number; cached: boolean; available?: boolean; n_events?: number;
  events?: { start: string; end: string; cover: string | null }[];   // từng đợt (backend water_history.summary, 24/11/2026)
  n_in?: number; n_out?: number; first?: string | null; last?: string | null; last_event?: string | null;
  annual?: FloodAnnualIndex | null;
  /** v1.23.0: radar mù ở khung đo (nhà cửa / tán cây dày) — "0 đợt" ở đó không có nghĩa là không ngập */
  blind?: { kind: "urban" | "canopy"; pct: number } | null };
export function waterSummary(points: { lat: number; lon: number }[]) {
  const q = points.map((p) => `${p.lat.toFixed(5)},${p.lon.toFixed(5)}`).join(";");
  return getJson<{ enabled: boolean; items: WaterSummary[] }>(`/api/water/summary?points=${encodeURIComponent(q)}&lang=${curLang()}`,
    "Không tải được lịch sử nước");
}
export function waterStatus() {
  return getJson<{ enabled: boolean; gate: { passed: boolean; run_at: string | null } }>(`/api/water/status?lang=${curLang()}`,
    "Không tải được trạng thái lịch sử nước");
}
export function waterStart(lat: number, lon: number) {
  return postJson<WaterJob>(`/api/water/history?lang=${curLang()}`, { lat, lon }, "Không bắt đầu được lịch sử nước");
}
export function waterPoll(jobId: string) {
  return getJson<WaterJob>(`/api/water/history/${encodeURIComponent(jobId)}`, "Không hỏi được tiến độ");
}
/** Tệp CSV lịch vụ lúa (đính hồ sơ MRV / hợp tác xã) — chỉ có khi thửa đã được đọc radar và khung đo là ruộng. */
export function riceCalendarCsvUrl(lat: number, lon: number) {
  return `${BASE}/api/water/rice-calendar.csv?lat=${lat}&lon=${lon}&lang=${curLang()}`;   // toạ độ nguyên: máy chủ làm tròn MỘT lần như lúc đọc radar
}
// Chỉ số ngập viễn thám cho bảo hiểm (backend flood_index.py, 8/12/2026) — thử ngược một ngưỡng trên lịch sử radar.
export type IndexEvent = { start: string; end: string; cover: string; n_scenes: number; crop_start: boolean };
export type IndexMode = "radar" | "rain" | "both" | "either";
export type IndexRainYear = { max3_mm: number; date: string; triggered: boolean };
export type IndexBacktest = { cached: boolean; ok?: boolean; message?: string; blind?: boolean; mode?: IndexMode;
  radar_years_triggered?: number;
  rain?: { threshold_mm: number; auto: boolean; source: string; years_triggered: number; note: string; in_sample_note?: string | null;
           agreement: { both: number; radar_only: number; rain_only: number; neither: number } | null };
  radar_available?: boolean;
  trigger?: { cover: string; min_scenes: number; months: number[] }; season_months?: number[]; outside_season?: boolean;
  years_observed?: number; years_triggered?: number;
  rows?: { year: number; label?: string; triggered: boolean; radar?: boolean; event: IndexEvent | null; rain?: IndexRainYear | null }[];
  season_start?: number; season_wraps?: boolean;
  freq?: number; freq_ci95?: [number, number]; return_period_years?: number | null; first?: string; last?: string;
  has_crop_calendar?: boolean; exclude_crop_starts?: boolean; years_triggered_on_crop_start?: number; events_excluded_crop_start?: number;
  crop_warning?: string; irrigation_warning?: string; exclusion_note?: string; basis_risk?: string; note?: string;
  sum_insured?: number; expected_payout_per_year?: number; expected_payout_ci95?: [number, number] };
export function indexBacktest(lat: number, lon: number, o: { cover: string; minScenes: number; months: number[];
                              sumInsured?: number | null; excludeCrop: boolean; mode?: IndexMode; rainMm?: number | null }) {
  const q = new URLSearchParams({ lat: String(lat), lon: String(lon), cover: o.cover, min_scenes: String(o.minScenes),
    months: o.months.join(","), exclude_crop_starts: String(o.excludeCrop), mode: o.mode ?? "radar", lang: curLang() });
  if (o.sumInsured) q.set("sum_insured", String(o.sumInsured));
  if (o.rainMm) q.set("rain_mm", String(o.rainMm));
  return getJson<IndexBacktest>(`/api/water/index-backtest?${q}`, "Không thử ngược được chỉ số");
}

export type ListingClaim = { type: string; label: string; sentence: string;
  verdict: "consistent" | "contradicted" | "insufficient"; evidence: string; source: string };
// P2-2: câu thổ cư/quy hoạch "Không đủ dữ liệu" → cổng tra quy hoạch chính thức của tỉnh (hoặc hướng dẫn hỏi VP đăng ký đất đai)
export type ZoningPortal = { province: string | null; portal: { url: string; name: string; checked: string } | null; note: string };
export type ListingFingerprint = {
  reuse: { similarity: number; province: string; date: string; km: number }[];
  anomaly: { score: number; unusual: boolean; n: number } | null; n_prints?: number;
} | null;
// v1.25.0 (đợt G2): dấu hiệu rủi ro giấy tờ trong chữ tin rao — Aho-Corasick, services/listing_risk.py
export type PaperRisk = { id: string; severity: "high" | "medium" | "low"; label: string; why: string; check: string;
  quotes: string[]; phrases: string[]; prevalence_pct?: number | null };
export type PaperRisks = { items: PaperRisk[]; clean_claims: string[]; denied_clean?: string[]; n_patterns: number; algorithm: string; note: string;
  corpus_n?: number | null; n_learned?: number };
// v1.27.0 (đợt G4): các bước mua đất an toàn — sắp xếp tô-pô theo dấu hiệu của tin (services/buy_steps.py)
export type BuyStep = { n: number; id: string; text: string; why: string; added: boolean; after: string[] };
export type BuySteps = { steps: BuyStep[]; added: number; note: string };
// v1.29.0 (đợt G6): giá trong tin so với giá rao đất cùng cỡ cùng huyện — backend services/price_ref.py
export type PriceRead = { price_vnd: number | null; price_said: string | null; area_m2: number | null; area_said: string | null;
  ppm2: number | null; ppm2_said: string | null };
export type PriceCompare = { available: boolean; verdict: "very_low" | "low" | "typical" | "high" | "very_high" | "unread" | "no_data";
  read: PriceRead; message: string; advice?: string; note?: string; assumed_note?: string | null; linked?: string[];
  ppm2?: number; percentile?: number; band?: "nho" | "lon"; band_label?: string; level?: "district" | "province"; place?: string;
  n?: number; q?: number[]; quantiles?: number[]; median_text?: string; ppm2_text?: string; period?: string; source?: string };
export type PriceBand = { band: "nho" | "lon"; label: string; level: "district" | "province"; place: string; n: number;
  p25: number; p50: number; p75: number; median: string; range: string };
export type PriceAt = { available: boolean; bands?: PriceBand[]; period?: string; source?: string; note?: string; message?: string };
export function priceAt(lat: number, lon: number) {
  return getJson<PriceAt>(`/api/price/at?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tra được giá tham chiếu");
}
// v1.30.0 (đợt G6): câu nên hỏi người bán — backend services/seller_questions.py
export type SellerQuestions = { questions: { q: string; why: string }[]; text: string; note: string };
// v1.32.0 (đợt G7): thẻ thông tin đọc bằng CRF + khu vực thay thế — backend services/listing_fields.py, alternatives.py
export type ListingFields = { fields: Record<string, { value: number | string; label: string; said: string; by?: string }>;
  checks: { level: string; text: string }[] };
export type AltArea = { key: string; district: string; province: string; km: number; median_m: number; n?: number;
  radar_points: number; radar_wet: number; lat: number; lon: number; text: string };
export type Alternatives = { available: boolean; items: AltArea[]; here?: string | null; method?: string; note?: string };
/** v1.47.0 — phiếu kiểm đất 30 giây (services/land_card.py). */
export type LandFlag = { area: "place" | "flood" | "price" | "paper" | "zoning" | "hype"; area_label: string; level: "red" | "amber" | "green";
  title: string; why: string; source: string };
export type LandNegotiate = { ask_ppm2: number; p25: number; p50: number; p75: number; q: number[]; percentile: number; area_m2: number | null;
  place: string; n: number; band_label: string; ask_total: number | null; range_total: [number, number] | null; anchor_total: number | null;
  reasons: string[]; stance: "negotiate" | "too_cheap" | "typical"; message: string; note: string };
export type LandCard = { signal: "stop" | "check" | "clear"; title: string; subtitle: string; flags: LandFlag[];
  coverage: { checked: number; total: number; pct: number | null }; negotiate: LandNegotiate | null; questions: string[]; steps: string[]; note: string };
export type ListingCheckResult = { needs_water?: boolean; claims: ListingClaim[]; counts: Record<string, number>; note: string;
  card?: LandCard | null;
  fingerprint?: ListingFingerprint;
  paper?: PaperRisks;
  price?: PriceCompare;
  questions?: SellerQuestions;
  fields?: ListingFields | null;
  alternatives?: Alternatives | null;
  hype?: { level: "low" | "mid" | "high"; percentile: number; phrases: string[]; bang: number; caps: number; emoji: number;
           message: string; note: string; n_corpus?: number } | null;
  buy_steps?: BuySteps;
  zoning?: ZoningPortal | null;
  headline?: { level: "bad" | "wait" | "ok" | "na"; text: string } | null };
// ---- v1.61.0: tin chép (mảng hậu tố) + khả năng ngập theo độ cao kèm khoảng 95 % (Hessian + Jacobian) ----
export type CopyCheck = { passages: { words: number; a: string; b: string; a_span: number[]; b_span: number[];
    numbers: { before: string; a: string; b: string }[] }[];
  share_a: number; share_b: number; changed_numbers: number; copied: boolean; words_a: number; words_b: number; min_words?: number;
  contact_changed?: boolean };
export function listingCopyCheck(a: string, b: string) {
  return postJson<CopyCheck>(`/api/listing/copy-check?lang=${curLang()}`, { a, b }, "Không so được hai tin");
}
export type FloodSusceptibility = { score: number; top_pct: number; auc_test: number; n_ref: number; elev_only: boolean;
  score_lo?: number; score_hi?: number; top_lo?: number; top_hi?: number; n_train?: number; elev_m?: number; sentence: string };
export function floodSusceptibility(lat: number, lon: number) {
  return getJson<FloodSusceptibility>(`/api/flood-susceptibility?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Chưa đọc được độ cao thửa");
}

// ---- v1.65.0: Hỏi TerraTwin (một ô cho mọi thứ — services/ask.py) ----
export type TerraAsk = { kind: "so_do_coords" | "plot_answer" | "eudr_answer" | "tools" | "unknown" | "refused";
  say?: string; answer?: string | null; next?: string; lat?: number; lon?: number; llm?: boolean; needs_plot?: boolean;
  citations?: unknown[]; tools?: { code: string; href: string; title: string; why: string }[];
  /** v1.66.0 — trả lời NGAY TRÊN MÁY khi máy chủ tạm ngừng (lib/askLocal.ts): chỉ đúng công cụ, chưa có số đo. */
  offline?: boolean };
export function askTerraTwin(text: string, lat?: number, lon?: number) {
  return postJson<TerraAsk>(`/api/hoi?lang=${curLang()}`, { text, lat, lon }, "TerraTwin chưa trả lời được — thử lại");
}

// ---- v1.68.0: Phòng giao dịch mua – bán (services/deal_room.py) — khoá từng bên đi trong tiêu đề X-Deal-Key ----
export type DealMark = { at: string; note: string } | null;
export type DealStep = { code: string; title: string; why: string; buyer: DealMark; seller: DealMark; both: boolean };
export type DealRole = "buyer" | "seller";
export type DealView = { id: string; role: DealRole; lat: number; lon: number; title: string; created_at: string; steps: DealStep[];
  questions: { id: number; at: string; role: DealRole; text: string; answers: { at: string; role: DealRole; text: string }[] }[];
  docs: { id: number; at: string; role: DealRole; name: string; sha256: string; note: string }[];
  notes: { id: number; at: string; role: DealRole; text: string }[];
  log: { id: number; at: string; role: DealRole; kind: string; hash: string }[];
  chain: { ok: boolean; bad: number | null; n: number; head?: string; missing?: number }; max_events: number; note: string };
export async function dealCreate(lat: number, lon: number, title: string): Promise<{ id: string; buyer_key: string; seller_key: string }> {
  // kèm đăng nhập (nếu có): lời báo hết hạn mức khuyên "đăng nhập" thì đăng nhập phải thật sự nâng hạn mức (rà mã PR #167)
  const r = await apiFetch(`${BASE}/api/deal?lang=${curLang()}`, {
    method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() }, body: JSON.stringify({ lat, lon, title }) });
  if (!r.ok) throw new Error(await errMessage(r, "Chưa mở được phòng giao dịch — thử lại"));
  return r.json();
}
export async function dealGet(id: string, key: string): Promise<DealView> {
  const r = await getRetry(`${BASE}/api/deal/${encodeURIComponent(id)}?lang=${curLang()}`, { headers: { "X-Deal-Key": key } }, { lang: curLang() });
  if (!r.ok) throw Object.assign(new Error(await errMessage(r, "Không mở được phòng")), { status: r.status });
  return r.json();
}
export async function dealPost(id: string, key: string, kind: string, body: Record<string, unknown>): Promise<DealView> {
  const r = await apiFetch(`${BASE}/api/deal/${encodeURIComponent(id)}/event?lang=${curLang()}`, {
    method: "POST", headers: { "Content-Type": "application/json", "X-Deal-Key": key }, body: JSON.stringify({ kind, body }) });
  if (!r.ok) throw new Error(await errMessage(r, "Chưa ghi được — thử lại"));
  return r.json();
}
export async function dealExport(id: string, key: string): Promise<unknown> {
  const r = await apiFetch(`${BASE}/api/deal/${encodeURIComponent(id)}/export?lang=${curLang()}`, { headers: { "X-Deal-Key": key } });
  if (!r.ok) throw new Error(await errMessage(r, "Chưa xuất được biên bản"));
  return r.json();
}

/** v1.70.0 — tắt email cảnh báo bằng token trong chính email (không cần đăng nhập). */
export function channelUnsubscribe(t: string) {
  return postJson<{ disabled: boolean; was_enabled: boolean; kind: string; message: string }>(
    `/api/channels/unsubscribe?lang=${curLang()}`, { t }, "Chưa tắt được — thử lại");
}

export function listingCheck(text: string, lat: number, lon: number) {
  return postJson<ListingCheckResult>(`/api/listing/check?lang=${curLang()}`, { text, lat, lon }, "Không kiểm được tin đăng");
}

export type AefRun = { date: string; status: "accepted" | "rejected"; lambda?: number;
  test: { balanced_accuracy: number; forest_recall: number; tree_crop_recall?: number; n?: number };
  n?: Record<string, number>; comparator_s2_test?: { balanced_accuracy: number; forest_recall: number } };
export type AefStatus = { available: boolean; message?: string; runs: AefRun[]; attribution: string; source: string;
  protocol: { registered: string; h1_weak_labels: { pass: Record<string, number> } } };
export type AefPredict = { available: boolean; probability_forest: number | null; pixels?: number; message?: string;
  label?: string; attribution: string; model?: { kind: string; date: string; test: AefRun["test"] };
  change?: { cosine_2020_2025: number; status: "experimental"; label: string } | null };
export function eudrAefStatus() {
  return getJson<AefStatus>(`/api/eudr/ai/aef/status?lang=${curLang()}`, "Không tải được trạng thái AlphaEarth");
}
export function eudrAefPredict(geometry: GeoGeometry) {
  return postJson<AefPredict>(`/api/eudr/ai/aef?lang=${curLang()}`, { geometry }, "Không đọc được AlphaEarth");
}

export function eudrAiStatus() {
  return getJson<{ available: boolean; message?: string; runs: FocRun[]; kind?: string }>(`/api/eudr/ai/status?lang=${curLang()}`,
    "Không tải được trạng thái mô hình");
}

export type PendingDelivery = { lot_id: string; lot_ref: string; operator: string; season: string; commodity: string; kg: number;
                                date: string | null; lot_state: string; confirmation: { status: "confirmed" | "rejected"; at: string } | null };
export function dossierDeliveries(id: string, token: string) {
  return getJson<{ deliveries: PendingDelivery[] }>(`/api/dossier/${encodeURIComponent(id)}/deliveries?d=${encodeURIComponent(token)}&lang=${curLang()}`,
    "Không tải được các đợt giao hàng");
}
export function confirmDelivery(id: string, lotId: string, token: string, action: "confirm" | "reject") {
  return postJson<{ ok: boolean }>(`/api/dossier/${encodeURIComponent(id)}/deliveries/${encodeURIComponent(lotId)}?lang=${curLang()}`,
    { d: token, action }, "Không ghi được xác nhận");
}

export type EudrOverview = { plots: number; invalid: number; by_level: Record<EudrLevel, number>; ha_by_level: Record<EudrLevel, number>;
                             dossiers: number; lots: number; lots_certified: number; kg_certified: number;
                             deliveries_pending_confirmation: number;
                             attention: { set: string; ref: string; level: EudrLevel; dossier_id: string | null }[] };
export function eudrOverview() { return authed<EudrOverview>(`/api/eudr/overview?lang=${curLang()}`, {}, "Không tải được tổng quan"); }
export function eudrPublicStats() {
  return publicJson<{ log_size: number; plot_dossiers: number; lot_certificates: number }>("/api/eudr/public-stats", "Không tải được số liệu");
}

export type TodayItem = { kind: string; priority: "urgent" | "action" | "info"; title: string; body: string; link: string };
export type Today = { date: string; deadlines: { date: string; days: number; who: string }[];
                      tip: { id: string; title: string; text: string; source: string; url: string } | null;
                      log_size: number; items: TodayItem[]; signed_in: boolean;
                      counts?: { plots_saved: number; dossiers: number; eudr_dossiers: number };
                      readiness?: Readiness | null };
export type ReadinessStep = { key: string; label: string; n: number; of: number; pct: number | null };
export type Readiness = { steps: ReadinessStep[]; levels: Record<string, { n: number; label: string }>;
                          eudr_dossiers: number; note: string };
export function getToday() { return getJson<Today>(`/api/today?lang=${curLang()}`, "Không tải được bảng tin"); }

// ── IoT ký số: thiết bị là khoá Ed25519, mọi số đo mang chữ ký kiểm được ──────────
export type IotDevice = {
  id: string; name: string; kind: "sensor" | "simulator"; public_key: string;
  lat: number | null; lon: number | null; dossier_id: string | null; revoked: boolean;
  created_at: string; last_seen: string | null; last_seq: number;
  latest: { measured_at: string; metrics: Record<string, number> } | null;
};
export type IotSeries = {
  device: IotDevice;
  series: ({ t: string } & Record<string, number | string>)[];
  catalog: Record<string, { unit: string; label: string }>;
};
export function iotDevices() {
  return authed<{ devices: IotDevice[] }>(`/api/iot/devices?lang=${curLang()}`, { method: "GET" }, "Không tải được thiết bị");
}
export function iotRegister(body: { name: string; public_key: string; kind: "sensor" | "simulator"; dossier_id?: string | null }) {
  return authed<IotDevice>(`/api/iot/devices?lang=${curLang()}`, { method: "POST", body: JSON.stringify(body) }, "Không đăng ký được thiết bị");
}
export function iotRevoke(id: string) {
  return authed<{ id: string; revoked: boolean }>(`/api/iot/devices/${id}`, { method: "DELETE" }, "Không thu hồi được thiết bị");
}
export function iotReadings(id: string, hours = 168) {
  return authed<IotSeries>(`/api/iot/devices/${id}/readings?hours=${hours}&lang=${curLang()}`, { method: "GET" }, "Không tải được số đo");
}
export function iotExport(id: string) {
  return authed<Record<string, unknown>>(`/api/iot/devices/${id}/export`, { method: "GET" }, "Không xuất được số đo");
}

// AI "rừng hay vườn cây?" — THAM KHẢO, không vào hồ sơ ký; chỉ bật khi đã qua ngưỡng đặt trước.
export type ForestOrCrop = {
  available: boolean; probability_forest: number | null; label?: string; message?: string;
  evidence_class?: string;
  model?: { kind: string; date: string; test: { balanced_accuracy: number; forest_recall: number; tree_crop_recall: number; n: number } };
};
export function eudrForestOrCrop(geometry: GeoGeometry) {
  return postJson<ForestOrCrop>(`/api/eudr/ai/forest-or-crop?lang=${curLang()}`, { geometry }, "AI chưa trả lời được");
}

// ---- GĐ6: nhật ký thửa ("từ lần mở trước có gì đổi") + so sánh 2–4 thửa ----
export type JournalEvent = {
  at: string; kind: "alert" | "graded" | "answer" | "photo" | "sensor" | "rain" | "water" | "radar";
  significant: boolean; text: string; source: string;
  metrics?: Record<string, number>; simulated?: boolean; device_id?: string; received_at?: string;
  reconcile?: { verdict: "match" | "partial" | "mismatch" | "insufficient"; radar_water: boolean | null;
                radar_dates: string[]; rain_3d_mm: number | null; user_says: string };
};
export type PlotJournal = {
  plot_id: number; since: string; first_open: boolean; fast: boolean; changed: boolean; n_significant: number;
  summary: string | null; summary_short?: string | null; events: JournalEvent[]; rule: string;
  context: { rain_total_mm?: number | null; rain_ok?: boolean; radar_ok?: boolean };
};
export function getPlotJournal(plotId: number, fast = false) {
  return authed<PlotJournal>(`/api/plots/${plotId}/journal?fast=${fast ? 1 : 0}&lang=${curLang()}`,
    { method: "GET" }, "Không tải được nhật ký thửa");
}
export type LiveSample = { name: string; lat: number | null; lon: number | null; rain_total_mm: number | null;
  n_significant: number; significant: { text?: string }[]; rain_ok: boolean; radar_ok: boolean };
export type PublicJournal = {
  lat: number; lon: number; since: string; days: number; changed: boolean; n_significant: number; summary: string; summary_short?: string;
  events: JournalEvent[]; rule: string; context: { rain_total_mm?: number | null; rain_ok?: boolean; radar_ok?: boolean };
  samples: { at: string; days: number; n_days: number; branch: string; plots: LiveSample[] } | null;
};
export function getJournalSamples() {
  return getJson<{ samples: PublicJournal["samples"] }>(`/api/journal/samples`, "Không tải được nhật ký mẫu");
}
export function getPublicJournal(lat: number, lon: number) {
  return getJson<PublicJournal>(`/api/journal/public?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được nhật ký");
}
export function markJournalSeen(plotId: number) {
  return authed<{ seen_at: string }>(`/api/plots/${plotId}/journal/seen`, { method: "POST" },
    "Không đánh dấu được");
}
export type CompareResult = {
  columns: { name: string; lat: number; lon: number; water_read: boolean; on_water?: boolean }[];
  rows: { key: string; label: string; unit: string; values: (number | string | null)[]; best: number[] | null; source: string }[];
  note: string;
};
export function comparePlots(points: { lat: number; lon: number; name?: string }[]) {
  return postJson<CompareResult>(`/api/compare?lang=${curLang()}`, { points }, "Không so sánh được");
}

// ---- GĐ2: cảnh radar của một ngày để vẽ lên bản đồ (thanh thời gian nước) ----
export type WaterScene = { item: string; date: string; orbit: string | null; relative_orbit: number | null;
  radar_tiles: string; water_tiles: string; legend: string; attribution: string };
export function waterScene(lat: number, lon: number, date: string) {
  return getJson<WaterScene>(`/api/water/scene?lat=${lat}&lon=${lon}&date=${date}&lang=${curLang()}`,
    "Không lấy được cảnh radar ngày này");
}

// ---- U-Net radar: ý kiến thứ hai cho cảnh của một đợt nước (chỉ có khi phép kiểm đăng ký trước đạt) ----
export type WaterUnet = { available: boolean; reason?: string; date?: string; share?: number; confirmed?: boolean; rule?: string;
  baseline?: number; excess?: number; pending?: boolean; retry_after_s?: number };   // pending: máy chủ đang chạy nền (bản 3)
export function waterUnet(lat: number, lon: number, date: string) {
  return getJson<WaterUnet>(`/api/water/unet?lat=${lat}&lon=${lon}&date=${date}&lang=${curLang()}`, "Không chạy được U-Net");
}

// ---- Ảnh nền độ phân giải cao THẬT dưới thửa: ngày chụp, độ phân giải, nguồn (Esri World Imagery) ----
export type BasemapMeta = { available: boolean; date?: string | null; resolution_m?: number | null; source?: string | null;
  product?: string | null; service?: string; age_years?: number };
export function basemapMeta(lat: number, lon: number) {
  return getJson<BasemapMeta>(`/api/basemap/meta?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không đọc được thông tin ảnh nền");
}

// ---- S10 ①: NDMI 10 m trong thửa (B11 20 m làm sắc bằng băng 10 m đã đo; chỉ có khi phép kiểm Wald đạt) ----
export type Ndmi10 = { available: boolean; reason?: string; found?: boolean; message?: string; date?: string; item?: string;
  clear_pct?: number; method?: string; ndmi_10m?: (number | null)[][]; ndmi_20m?: (number | null)[][];
  center_ndmi_10m?: number | null; center_spread_10m?: number | null; note?: string;
  gate?: Record<string, [number, boolean] | null> };
export function ndmi10(lat: number, lon: number) {
  return getJson<Ndmi10>(`/api/optical/ndmi10?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được bản đồ độ ẩm tán lá");
}

// ---- Xác nhận TỪNG đợt nước: "ruộng tôi có ngập đợt này không" (bảng riêng, không lẫn vào quan sát cảnh báo) ----
export type WaterAnswer = "yes" | "no" | "unsure";
export type WaterConfirmCount = { yes: number; no: number; unsure: number; mine: WaterAnswer | null };
export function waterConfirmations(lat: number, lon: number) {
  return getJson<{ events: Record<string, WaterConfirmCount> }>(`/api/water/confirmations?lat=${lat}&lon=${lon}`,
    "Không đọc được xác nhận của người dùng");
}
export function waterConfirm(lat: number, lon: number, event_start: string, answer: WaterAnswer) {
  return authed<{ ok: boolean; answer: WaterAnswer; v1_label: "in" | "out" | null; season_case: boolean; message: string }>(
    `/api/water/confirm?lang=${curLang()}`, { method: "POST", body: JSON.stringify({ lat, lon, event_start, answer }) },
    "Không ghi được xác nhận");
}

// ---- v1.23.0: "Kết luận này có đúng với thực tế không?" — người dùng thật đối chiếu từng kết luận ở thửa của họ ----
export type VerdictKind = "flood" | "land" | "crop" | "headline";
export type VerdictCount = { yes: number; no: number; unsure: number; mine: WaterAnswer | null };
export function verdictChecks(lat: number, lon: number) {
  const path = `/api/verdict/checks?lat=${lat}&lon=${lon}`;
  return getToken() ? authed<{ kinds: Record<VerdictKind, VerdictCount> }>(path, { method: "GET" }, "Không đọc được đối chiếu")
                    : getJson<{ kinds: Record<VerdictKind, VerdictCount> }>(path, "Không đọc được đối chiếu");
}
export function verdictCheck(lat: number, lon: number, kind: VerdictKind, answer: WaterAnswer, note?: string) {
  return authed<{ ok: boolean; message: string }>(`/api/verdict/check?lang=${curLang()}`,
    { method: "POST", body: JSON.stringify({ lat, lon, kind, answer, note: note || null }) }, "Không ghi được câu trả lời");
}
export type VerdictStats = { kinds: Record<VerdictKind, { label: string; yes: number; no: number; unsure: number; users: number;
  plots: number; agree_rate: number | null }>; min_for_rate: number; total: number };
export function verdictStats() {
  return getJson<VerdictStats>(`/api/verdict/stats?lang=${curLang()}`, "Không đọc được thống kê đối chiếu");
}

// ---- GĐ5: loại đất 2021 so với năm mới nhất (AlphaEarth + bộ phân loại đã qua kiểm định) ----
export type LandChange = { available: boolean; message?: string; evidence_class?: "predicted"; changed: boolean; headline: string;
  base_year: number; latest_year: number; delta_pts: Record<string, number>;
  years: Record<string, { pixels: number; groups_pct: Record<string, number>; classes: { name: string; pct: number }[] }>;
  model: { miou_holdout: number; protocol: string; holdout: string }; caveat: string; attribution: string };
export function landcoverChange(lat: number, lon: number) {
  return getJson<LandChange>(`/api/landcover/change?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không đọc được loại đất AlphaEarth");
}

// ---- v1.17: tên nơi gần toạ độ (xã/phường, tỉnh sau sáp nhập — OpenStreetMap) cho đầu sổ tay thửa ----
export type PlaceAt = { available: boolean; commune?: string | null; province?: string | null; label?: string; source?: string };
export function placeAt(lat: number, lon: number) {
  return getJson<PlaceAt>(`/api/place/at?lat=${lat}&lon=${lon}`, "Không tra được tên nơi");
}

// ---- Đợt E: Nơi giống thửa này (AlphaEarth 2025 × 1 098 điểm đã đo radar, giao thức analog_v1) ----
export type AnalogPlace = { key: string; province: string; district: string; lat: number; lon: number; similarity: number; km: number;
  n_events: number; n_scenes: number; water_seen: boolean };
export type Analogs = { available: boolean; message?: string; year: number; n_corpus: number; n_px: number;
  national: AnalogPlace[]; nearest: AnalogPlace[];
  local: { png: string; bounds: [number, number, number, number]; size: [number, number]; scale: [number, number];
           share_ge_0_9: number; share_ge_0_8: number; valid_share: number } | null;
  indicator: { k: number; water_seen: number; auc: number; sentence: string } | null;
  evaluation: { passed: boolean; k: number | null; auc: number | null; brier_skill: number | null; auc_elevation: number | null } | null;
  note: string; attribution: string };
export function analogsNear(lat: number, lon: number) {
  return getJson<Analogs>(`/api/analogs?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tìm được nơi giống thửa");
}

// ---- GĐ5: thẻ mô hình (đọc thẳng từ tệp kiểm định đã commit) ----
export type AiModelCard = { id: string; kind: string; name: string; status: string; status_label: string; task: string;
  data: string | null; split: string; limits: string | null; not_for: string; code: string;
  metrics: { label: string; value: string | null; threshold: string; passed: boolean | null }[];
  leaderboard?: { model: string; name: string; cv_auc: number; cv_sd: number; test_auc: number; test_brier: number; seconds: number }[];
  index_bench?: { n_corpus: number; n_query: number; dim: number; k: number;
                  rows: { method: string; name: string; exact: boolean; recall_at_10: number; query_ms: number; build_s: number;
                          bytes_per_vector: number }[] };
  rain_board?: { model: string; name: string; baseline: boolean; validation_h1_skill: number; test_h1_skill: number; test_h3_skill: number;
                 test_h1_mae: number }[];
  side?: { encodings: { encoding: string; cv_auc: number; test_auc: number }[]; scaling: { scaling: string; cv_auc: number; test_auc: number }[];
           data_quality: { lof_flagged: number; ocsvm_flagged: number; both: number } } };
export type AiModelCards = { cards: AiModelCard[]; rule: string };
/** Hồ sơ của tôi (4/12/2026): hồ sơ tài khoản đã phát hành + số lượt người khác đã kiểm. */
export type MyDossier = { id: string; seq: number; issued_at: string; kind: string; title: string; checks: number; url: string };
export function getMyDossiers() {
  return authed<{ items: MyDossier[]; total_checks: number }>(`/api/dossiers/mine?lang=${curLang()}`, {}, "Không tải được hồ sơ của tôi");
}

/** Micro dự phòng: máy chủ có bật chuyển giọng nói thành chữ không (/api/llm → asr). */
export async function asrAvailable(): Promise<{ asr: boolean; vendor: string | null }> {
  try {
    const r = await fetch(`${BASE}/api/llm`);
    if (!r.ok) return { asr: false, vendor: null };
    const j = await r.json();
    return { asr: !!j.asr, vendor: j.vendor ?? null };
  } catch {
    return { asr: false, vendor: null };
  }
}

/** Gửi đoạn ghi âm ngắn → chữ (POST /api/asr, thân là âm thanh thô). Máy chủ không lưu âm thanh lẫn chữ. */
export async function transcribe(blob: Blob, lang: "vi" | "en"): Promise<string> {
  const r = await fetch(`${BASE}/api/asr?lang=${lang}`, {
    method: "POST", body: blob, headers: { "Content-Type": blob.type || "audio/webm", ...authHeaders() },
  });
  if (!r.ok) throw new Error(await errMessage(r, lang === "en" ? "Could not transcribe" : "Không chuyển được giọng nói thành chữ"));
  return String((await r.json()).text ?? "");
}

export type TechMapItem = { part: string; section: string; category: string; item: string;
                            status: "used" | "platform" | "plan" | "no"; note: string;
                            /** 8/12/2026 — mục "không dùng": KHI NÀO cần (quy mô / dữ liệu), đã có cách khác, hay không bao giờ. */
                            roadmap?: { kind: "scale" | "data" | "replaced" | "never"; when: string } };
export type TechMap = { source: string; updated: string; legend: Record<string, string>; counts: Record<string, number>;
                        items: TechMapItem[]; roadmap_counts?: Record<string, number>; retriage?: string };
export function getTechMap() {
  return publicJson<TechMap>(`/api/tech-map`, "Không tải được bản đồ công nghệ");
}

/** Kiểm kê hệ thống (/he-thong, 9/12/2026) — số liệu sống của phần phía sau, chỉ số tổng. */
export type SystemInventory = { version: string; commit: string | null;
  api: { endpoints: number; groups: number; top_groups: [string, number][] }; mcp_tools: number; tests_backend: number | null;
  radar: { scenes_read: number | null; histories: number | null }; cache_entries: number | null;
  records: { dossiers: number | null; flood_reports: number | null } };
/** Sổ lũ công khai dạng GeoJSON (OGC API – Features `flood-reports`) cho trang /ban-do-lu (10/12/2026). */
export function getFloodRegistry() {
  return publicJson<{ type: "FeatureCollection"; features: unknown[]; numberMatched?: number }>(
    "/api/ogc/collections/flood-reports/items?limit=200", "Không tải được sổ lũ");
}
export function getSystemInventory() {
  return publicJson<SystemInventory>("/api/system/inventory", "Không tải được kiểm kê hệ thống");
}
export function getModelCards() {
  return publicJson<AiModelCards>(`/api/models/cards?lang=${curLang()}`, "Không tải được thẻ mô hình");
}

// ---- Gói = HẠN MỨC (mọi tài khoản đủ mọi tính năng), quản trị cấp; yêu cầu nâng cấp ----
export type UpgradeReq = { id: number; user_id: number; email: string | null; created_at: string; plan_wanted: string;
  plan_wanted_name: string; reason: string; status: "pending" | "approved" | "rejected"; decided_at: string | null; admin_note: string;
  payment?: { available: boolean; amount_vnd: number; memo: string; note: string; qr_svg?: string | null; bank_bin?: string; auto_confirm?: boolean;
              account_tail?: string; account_name?: string } };
export type MyPlan = { billing?: boolean; plan: string; effective: string; name: string; until: string | null; note: string; mult: number; api_month: number;
  limits: { dossier_per_day: number; screen_per_hour: number; api_per_month: number }; principle: string;
  catalogue: { id: string; name: string; mult: number; api_month: number; for: string }[]; requests: UpgradeReq[] };
export function getMyPlan() {
  return authed<MyPlan>("/api/account/plan", { method: "GET" }, "Không tải được gói");
}
export function requestUpgrade(plan_wanted: "pro" | "enterprise", reason: string) {
  return authed<UpgradeReq>("/api/account/upgrade-request", { method: "POST", body: JSON.stringify({ plan_wanted, reason }) },
    "Không gửi được yêu cầu");
}
export type AdminUser = { id: number; email: string; name: string; role: string; created_at: string | null; email_verified: boolean;
  totp_enabled: boolean; plots: number; dossiers: number; last_active: string | null; plan_plan: string; plan_effective: string;
  plan_name: string; plan_until: string | null; plan_note: string };
export function adminUsers(q = "") {
  return authed<{ total: number; pending_requests: number; users: AdminUser[] }>(`/api/admin/users?q=${encodeURIComponent(q)}`,
    { method: "GET" }, "Không tải được danh sách tài khoản");
}
export function adminUpdateUser(id: number, body: { role?: "user" | "coop" | "admin"; plan?: "free" | "pro" | "enterprise"; months?: number; note?: string }) {
  return authed<{ ok: boolean; changed: string[] }>(`/api/admin/users/${id}`, { method: "POST", body: JSON.stringify(body) },
    "Không cập nhật được tài khoản");
}
/** Xoá VĨNH VIỄN một tài khoản (vd tài khoản thử e2e… còn sót) — phải gõ lại đúng email; máy chủ chặn xoá chính mình/quản trị. */
export function adminDeleteUser(id: number, confirmEmail: string) {
  return authed<{ ok: boolean; deleted: string }>(`/api/admin/users/${id}/delete`,
    { method: "POST", body: JSON.stringify({ confirm_email: confirmEmail }) }, "Không xoá được tài khoản");
}
export type AdminPayment = { id: number; created_at: string | null; txn: string; amount_vnd: number; content: string;
  request_id: number | null; status: "matched" | "underpaid" | "unmatched" | "ignored"; note: string };
export function adminPayments() {
  return authed<{ sepay_configured: boolean; payments: AdminPayment[] }>("/api/admin/payments", { method: "GET" }, "Không tải được giao dịch");
}
export function adminUpgradeRequests(status = "pending") {
  return authed<{ requests: UpgradeReq[] }>(`/api/admin/upgrade-requests?status=${status}`, { method: "GET" }, "Không tải được yêu cầu");
}
export function adminDecideUpgrade(id: number, body: { approve: boolean; plan?: "pro" | "enterprise"; months?: number; note?: string }) {
  return authed<UpgradeReq>(`/api/admin/upgrade-requests/${id}`, { method: "POST", body: JSON.stringify(body) }, "Không xử lý được yêu cầu");
}

// ---- BÁO CÁO THẨM ĐỊNH THỬA cho ngân hàng, bảo hiểm (6/12/2026) — backend services/plot_report.py ----
export type PlotReport = {
  available: boolean; message?: string; generated_at: string; fingerprint: string; lat: number; lon: number;
  appraisal: { land_group: string | null; land_label: string | null; risk_level: string; score: number | null; grade: string | null;
               drivers: string[]; history_10y: Record<string, number>; real_data_ratio: number | null; error: string | null };
  measurements: { key: string; label: string; unit: string; value: number | string | null; source: string }[];
  water: { scenes: number | null; first: string | null; last: string | null;
           events: { start: string; end: string | null; season: string | null }[];
           annual: (FloodAnnualIndex & { p_year?: number }) | null } | null;
  caveats: string[]; method: string; url?: string; qr?: string | null;
};
export function getPlotReport(lat: number, lon: number) {
  return getJson<PlotReport>(`/api/report/plot?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không lập được báo cáo", 120_000);
}

// ---- GIÁM SÁT DANH MỤC ĐỊNH KỲ (6/12/2026) — backend services/batch_watch.py ----
export type BatchWatchChange = { ref: string; lat: number; lon: number; from_level: string; to_level: string; notes: string[]; worse?: boolean };
export type BatchWatch = { id: number; source_run_id: string; title: string; active: boolean; created_at: string | null;
  last_checked_at: string | null; last_run_id: string | null; pending_run_id: string | null;
  last_diff: { headline: string | null; n_changed: number; worse: number; changed: BatchWatchChange[] } | null };
export function watchBatch(runId: string) {
  return authed<BatchWatch>(`/api/batch/${encodeURIComponent(runId)}/watch?lang=${curLang()}`, { method: "POST" }, "Không bật được theo dõi");
}
export function listBatchWatches() {
  return authed<{ items: BatchWatch[]; period_days: number }>(`/api/batch-watches`, {}, "Không tải được danh mục theo dõi");
}
export function unwatchBatch(id: number) {
  return authed<{ ok: boolean }>(`/api/batch-watches/${id}`, { method: "DELETE" }, "Không bỏ theo dõi được");
}

// ---- GÓI SẴN SÀNG THIÊN TAI dùng khi mất sóng (6/12/2026) — backend services/ready_pack.py ----
export type ReadyPack = {
  available: boolean; message?: string; lat: number; lon: number; generated_at: string; forecast_valid_until: string;
  refresh_url?: string; qr?: string | null;
  hazards: { id: string; name: string; risk_level: string; headline: string; recommendation: string; measured: boolean }[];
  high_ground: { found: boolean; text: string; caveat: string; target?: { lat: number; lon: number }; dist_m?: number; rise_m: number; radius_m: number } | null;
  terrain: { elevation_m: number | null; slope_deg: number | null; lower_than_pct: number | null; meaning: string | null } | null;
  history_10y: Record<string, number | null> | null;
  signs: { landslide: string[]; flash_flood: string[]; do: string[] };
  emergency: { number: string; label: string }[];
  note: string;
};
export function getReadyPack(lat: number, lon: number) {
  return getJson<ReadyPack>(`/api/ready-pack?lat=${lat}&lon=${lon}&lang=${curLang()}`, "Không tải được gói", 120_000);
}

// 6/12/2026 — kênh SMS: xác minh số bằng mã 6 số gửi qua SMS (backend routes_data verify/resend)
export function verifySmsChannel(id: number, code: string) {
  return authed<ChannelRow>(`/api/channels/${id}/verify`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) }, "Không xác nhận được");
}
export function resendSmsCode(id: number) {
  return authed<{ ok: boolean }>(`/api/channels/${id}/resend`, { method: "POST" }, "Không gửi lại được mã");
}
