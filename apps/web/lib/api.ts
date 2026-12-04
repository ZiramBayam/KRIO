"use client";

// Same origin in production (Caddy proxies /api). For `next dev`, set
// NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 so the browser calls the local API.
const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";
// The session token lives in an HttpOnly cookie set by the API. Only the
// non-secret user profile is kept here, for the role and the header.
const KEY = "krio.user";
const CREDENTIALS: RequestCredentials = BASE ? "include" : "same-origin";

export type Role = "owner" | "admin" | "viewer";
export type User = { id: string; tenant_id: string; email: string; role: Role };
export type TeamUser = { id: string; email: string; role: Role; created_at: string };
export type Device = {
  id: string; device_id: string; label: string; link_type: "cellular" | "lora";
  last_seen_at: string | null; reading_at: string | null; temp_c: number | null;
  batt_v: number | null; rh_pct: number | null; rssi: number | null;
  temp_min_c: number | null; temp_max_c: number | null;
  lat: number | null; lon: number | null; location_source: "gps" | "static" | null;
  status: "online" | "offline";
};
export type TrackPoint = { ts: string; lat: number; lon: number };
export type Shipment = {
  id: string; device_id: string; device_label: string; product_id: string; product_name: string;
  origin: string; destination: string; handler_name: string | null; status: string;
  started_at: string; ended_at: string | null; temp_min_c: number; temp_max_c: number;
  origin_lat: number | null; origin_lon: number | null;
  destination_lat: number | null; destination_lon: number | null; route_distance_km: number | null;
};
export type Reading = { ts: string; temp_c: number; count: number; buffered: boolean; simulated: boolean };
export type ShipmentReadings = { items: Reading[]; next_cursor: string | null };
export type Product = {
  id: string; name: string; temp_min_c: number; temp_max_c: number; shelf_life_ref_h: number;
  ea_j_per_mol: number; t_ref_k: number;
};
export type RegisteredDevice = Device & { device_key: string };
export type Forecast = {
  issued_at: string; horizon_min: 30 | 60; target_ts: string; predicted_c: number; model_version: string;
};
export type ShipmentForecast = {
  issued_at: string | null; items: Omit<Forecast, "issued_at">[]; stale: boolean;
};
export type Alert = {
  id: string; device_id: string; shipment_id: string | null; kind: string;
  severity: "info" | "warning" | "critical"; message: string; raised_at: string;
  predicted_for: string | null; resolved_at: string | null; acked_by: string | null; simulated: boolean;
};
export type ShelfLife = {
  shipment_id: string; updated_at: string | null; accumulated_decay: number | null;
  remaining_pct: number | null; projected_pct_60m: number | null; mkt_c: number | null;
  projection_model_version: string | null; has_simulated_readings: boolean;
};
export type SimEvent = { sim_s: number; at: string; text: string };
export type Mode = "normal" | "excursion" | "door-open" | "offline";
export type Simulation = {
  id: string; device_id: string; device_code: string; device_label: string; mode: Mode;
  state: "running" | "finished" | "stopped" | "failed"; speed: number; duration_s: number;
  sim_elapsed_s: number; started_at: string; ended_at: string | null; sent: number;
  error: string | null; events: SimEvent[];
};

export type QualityCheck = {
  id: string; stage: "before" | "after"; freshness_class: string | null;
  confidence: number | null; low_confidence: boolean | null; model_version?: string | null; created_at: string;
};
export type PhotoLink = { token: string; url: string; expires_at: string };
export type PacketLoss = { device_id: string; day: string; missing_packets: number };

type Session = { user: User };

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export function session(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? { user: JSON.parse(raw) as User } : null;
  } catch {
    return null;
  }
}

function forget() {
  try { localStorage.removeItem(KEY); } catch { /* storage unavailable */ }
}

export async function signOut() {
  forget();
  try {
    await fetch(`${BASE}/api/auth/logout`, { method: "POST", credentials: CREDENTIALS });
  } catch { /* the cookie expires on its own */ }
  window.location.assign("/login/");
}

export async function signIn(email: string, password: string) {
  const res = await fetch(`${BASE}/api/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json" }, credentials: CREDENTIALS,
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new ApiError(res.status, res.status === 401
    ? "Email atau kata sandi tidak cocok."
    : "Server belum bisa dihubungi. Coba lagi sebentar lagi.");
  const body = await res.json();
  try { localStorage.setItem(KEY, JSON.stringify(body.user)); } catch { /* storage unavailable */ }
}

/** Create a new company account (tenant and owner) and sign it in. */
export async function register(company: string, email: string, password: string) {
  const res = await fetch(`${BASE}/api/auth/register`, {
    method: "POST", headers: { "Content-Type": "application/json" }, credentials: CREDENTIALS,
    body: JSON.stringify({ company, email, password }),
  });
  if (!res.ok) throw new ApiError(res.status, res.status === 409
    ? "Email ini sudah terdaftar. Silakan masuk."
    : res.status === 422 ? "Periksa email dan kata sandi (minimal 8 karakter)."
    : "Server belum bisa dihubungi. Coba lagi sebentar lagi.");
  const body = await res.json();
  try { localStorage.setItem(KEY, JSON.stringify(body.user)); } catch { /* storage unavailable */ }
}

export function apiUrl(path: string) {
  return `${BASE}/api${path}`;
}

const EXPIRED_KEY = "krio.session_expired";
const NEXT_KEY = "krio.login_next";

export function isSafeInternalPath(path: string | null | undefined): path is string {
  if (!path || typeof path !== "string") return false;
  if (!path.startsWith("/") || path.startsWith("//") || path.startsWith("/\\")) return false;
  if (path.includes("://")) return false;
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "") || "/";
  if (clean === "/login") return false;
  return true;
}

export function takeSessionExpiredFlag(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const expired = sessionStorage.getItem(EXPIRED_KEY) === "1";
    if (expired) sessionStorage.removeItem(EXPIRED_KEY);
    return expired;
  } catch {
    return false;
  }
}

export function takeLoginReturnPath(): string {
  if (typeof window === "undefined") return "/dashboard/";
  try {
    const saved = sessionStorage.getItem(NEXT_KEY);
    sessionStorage.removeItem(NEXT_KEY);
    return isSafeInternalPath(saved) ? saved : "/dashboard/";
  } catch {
    return "/dashboard/";
  }
}

export async function apiResponse(path: string, init: RequestInit = {}): Promise<Response> {
  let res: Response;
  try {
    const headers = new Headers(init.headers);
    if (!headers.has("Content-Type") && typeof init.body === "string") {
      headers.set("Content-Type", "application/json");
    }
    res = await fetch(apiUrl(path), {
      ...init,
      credentials: init.credentials ?? CREDENTIALS,
      headers,
    });
  } catch {
    throw new ApiError(0, "Koneksi ke server terputus.");
  }
  if (res.status === 401 && init.credentials !== "omit") {
    forget();
    try {
      sessionStorage.setItem(EXPIRED_KEY, "1");
      const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
      if (isSafeInternalPath(current)) {
        sessionStorage.setItem(NEXT_KEY, current);
      }
    } catch { /* storage unavailable */ }
    window.location.assign("/login/");
    throw new ApiError(401, "Sesi berakhir. Silakan masuk lagi.");
  }
  if (!res.ok) {
    let detail = `Permintaan gagal (HTTP ${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.error?.message === "string") detail = body.error.message;
      else if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) detail = String(body.detail[0].msg).replace(/^Value error, /, "");
    } catch { /* keep default */ }
    throw new ApiError(res.status, detail);
  }
  return res;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await apiResponse(path, init);
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
