"use client";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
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

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const creds = getStoredCredentials();
  if (!creds) throw new ApiError(401, "Not signed in");

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...init?.headers,
      Authorization: "Basic " + btoa(`${creds.username}:${creds.password}`),
    },
  });

  if (!res.ok) {
    if (res.status === 401) clearCredentials();
    throw new ApiError(res.status, `Request to ${path} failed: ${res.status}`);
  }
  return res.json() as Promise<T>;
}
