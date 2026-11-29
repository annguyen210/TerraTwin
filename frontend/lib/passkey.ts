/**
 * PASSKEYS (29/11/2026) — đăng nhập bằng vân tay / khuôn mặt / mã khoá màn hình (WebAuthn). Máy chủ chỉ giữ KHOÁ CÔNG KHAI:
 * vân tay, khuôn mặt không rời điện thoại. Passkey gắn với tên miền nên trang lừa đảo giả TerraTwin không dùng được.
 * Trình duyệt mới có sẵn parseCreationOptionsFromJSON / toJSON; máy cũ (Android Chrome < 129, Safari < 18) dùng bộ chuyển
 * base64url thủ công bên dưới — cùng một định dạng.
 */
import { BASE, apiFetch, errMessage, getToken, type TokenResponse } from "@/lib/api";

const b64uToBuf = (s: string): ArrayBuffer => {
  const b = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (s.length % 4)) % 4));
  const out = new Uint8Array(b.length);
  for (let i = 0; i < b.length; i++) out[i] = b.charCodeAt(i);
  return out.buffer;
};
const bufToB64u = (buf: ArrayBuffer | null | undefined): string => {
  if (!buf) return "";
  const u = new Uint8Array(buf);
  let s = "";
  for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};

type Json = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any

export function passkeySupported(): boolean {
  return typeof window !== "undefined" && !!window.PublicKeyCredential && !!navigator.credentials && window.isSecureContext;
}

function creationOptions(o: Json): CredentialCreationOptions {
  const P = PublicKeyCredential as unknown as { parseCreationOptionsFromJSON?: (j: Json) => PublicKeyCredentialCreationOptions };
  if (P.parseCreationOptionsFromJSON) return { publicKey: P.parseCreationOptionsFromJSON(o) };
  return { publicKey: { ...o, challenge: b64uToBuf(o.challenge), user: { ...o.user, id: b64uToBuf(o.user.id) },
    excludeCredentials: (o.excludeCredentials ?? []).map((c: Json) => ({ ...c, id: b64uToBuf(c.id) })) } as PublicKeyCredentialCreationOptions };
}

function requestOptions(o: Json): CredentialRequestOptions {
  const P = PublicKeyCredential as unknown as { parseRequestOptionsFromJSON?: (j: Json) => PublicKeyCredentialRequestOptions };
  if (P.parseRequestOptionsFromJSON) return { publicKey: P.parseRequestOptionsFromJSON(o) };
  return { publicKey: { ...o, challenge: b64uToBuf(o.challenge),
    allowCredentials: (o.allowCredentials ?? []).map((c: Json) => ({ ...c, id: b64uToBuf(c.id) })) } as PublicKeyCredentialRequestOptions };
}

function credJSON(c: PublicKeyCredential): Json {
  const withJson = c as PublicKeyCredential & { toJSON?: () => Json };
  if (typeof withJson.toJSON === "function") return withJson.toJSON();
  const r = c.response as AuthenticatorAttestationResponse & AuthenticatorAssertionResponse;
  const response: Json = { clientDataJSON: bufToB64u(r.clientDataJSON) };
  if ("attestationObject" in r && r.attestationObject) {
    response.attestationObject = bufToB64u(r.attestationObject);
    response.transports = typeof r.getTransports === "function" ? r.getTransports() : [];
  } else {
    response.authenticatorData = bufToB64u(r.authenticatorData);
    response.signature = bufToB64u(r.signature);
    response.userHandle = bufToB64u(r.userHandle);
  }
  return { id: c.id, rawId: bufToB64u(c.rawId), type: c.type, response,
           clientExtensionResults: c.getClientExtensionResults?.() ?? {}, authenticatorAttachment: c.authenticatorAttachment };
}

async function post<T>(path: string, body: Json | null, auth: boolean, err: string): Promise<T> {
  const t = getToken();
  const r = await apiFetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(auth && t ? { Authorization: `Bearer ${t}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(await errMessage(r, err));
  return r.json();
}

/** Người dùng bấm "Huỷ" trên hộp vân tay — không phải lỗi cần báo đỏ. */
export function isCancel(e: unknown): boolean {
  const n = (e as { name?: string })?.name;
  return n === "NotAllowedError" || n === "AbortError";
}

export type PasskeyInfo = { id: number; name: string; rp_id: string; backed_up: boolean; created_at: string | null; last_used_at: string | null };

export async function addPasskey(name?: string): Promise<PasskeyInfo> {
  const o = await post<{ state: string; options: Json }>("/api/auth/passkey/register/options", null, true, "Không bắt đầu được");
  const cred = (await navigator.credentials.create(creationOptions(o.options))) as PublicKeyCredential | null;
  if (!cred) throw new Error("Thiết bị không tạo được passkey.");
  return post<PasskeyInfo>("/api/auth/passkey/register/verify", { state: o.state, credential: credJSON(cred), name: name ?? null },
                           true, "Không lưu được passkey");
}

export async function loginWithPasskey(): Promise<TokenResponse> {
  const o = await post<{ state: string; options: Json }>("/api/auth/passkey/login/options", null, false, "Không bắt đầu được");
  const cred = (await navigator.credentials.get(requestOptions(o.options))) as PublicKeyCredential | null;
  if (!cred) throw new Error("Không đọc được passkey.");
  return post<TokenResponse>("/api/auth/passkey/login/verify", { state: o.state, credential: credJSON(cred) }, false,
                             "Đăng nhập bằng passkey không thành công");
}
