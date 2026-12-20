"use client";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8001";
const CREDENTIALS_KEY = "oracleresilience_credentials";

export type Credentials = { username: string; password: string };

export function getStoredCredentials(): Credentials | null {
  if (typeof window === "undefined") return null;
  const raw = sessionStorage.getItem(CREDENTIALS_KEY);
  return raw ? (JSON.parse(raw) as Credentials) : null;
}

export function storeCredentials(creds: Credentials) {
  sessionStorage.setItem(CREDENTIALS_KEY, JSON.stringify(creds));
}

export function clearCredentials() {
  sessionStorage.removeItem(CREDENTIALS_KEY);
}

// status 0 means the request never reached the server (DNS/connection
// refused/CORS) — distinct from any real HTTP response. Callers use this
// to tell "backend unreachable" apart from "backend said no".
export class ApiError extends Error {
  status: number;
  detail?: string;
  constructor(status: number, message: string, detail?: string) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export type ApiErrorKind = "unreachable" | "invalid_credentials" | "database_unavailable" | "server_error";

export function classifyApiError(err: unknown): ApiErrorKind {
  if (!(err instanceof ApiError)) return "unreachable";
  if (err.status === 0) return "unreachable";
  if (err.status === 401) return "invalid_credentials";
  if (err.status === 503) return "database_unavailable";
  return "server_error";
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const creds = getStoredCredentials();
  if (!creds) throw new ApiError(401, "Not signed in");

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        ...init?.headers,
        Authorization: "Basic " + btoa(`${creds.username}:${creds.password}`),
      },
    });
  } catch (err) {
    throw new ApiError(0, `Could not reach the API at ${API_BASE}`, (err as Error).message);
  }

  if (!res.ok) {
    if (res.status === 401) clearCredentials();
    let detail: string | undefined;
    try {
      detail = (await res.json())?.detail;
    } catch {
      // response body wasn't JSON — leave detail undefined
    }
    throw new ApiError(res.status, `Request to ${path} failed: ${res.status}`, detail);
  }
  return res.json() as Promise<T>;
}
