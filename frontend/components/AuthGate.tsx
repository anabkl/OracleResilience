"use client";

import { useEffect, useState } from "react";
import { getStoredCredentials, storeCredentials, apiFetch } from "@/lib/api";

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [authed, setAuthed] = useState(false);
  const [checked, setChecked] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const creds = getStoredCredentials();
    if (!creds) {
      setChecked(true);
      return;
    }
    apiFetch("/api/health")
      .then(() => setAuthed(true))
      .catch(() => setAuthed(false))
      .finally(() => setChecked(true));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    storeCredentials({ username, password });
    try {
      await apiFetch("/api/overview/database");
      setAuthed(true);
    } catch {
      setError("Invalid credentials or API unreachable.");
      setAuthed(false);
    }
  }

  if (!checked) return null;

  if (!authed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950">
        <form
          onSubmit={handleSubmit}
          className="w-80 space-y-4 rounded-lg border border-slate-800 bg-slate-900 p-6"
        >
          <h1 className="text-lg font-semibold text-slate-100">OracleResilience</h1>
          <p className="text-sm text-slate-400">Sign in to the dashboard API.</p>
          <input
            className="w-full rounded border border-slate-700 bg-slate-800 px-3 py-2 text-slate-100"
            placeholder="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
          />
          <input
            className="w-full rounded border border-slate-700 bg-slate-800 px-3 py-2 text-slate-100"
            placeholder="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
          {error && <p className="text-sm text-red-400">{error}</p>}
          <button
            type="submit"
            className="w-full rounded bg-sky-600 py-2 font-medium text-white hover:bg-sky-500"
          >
            Sign in
          </button>
        </form>
      </div>
    );
  }

  return <>{children}</>;
}
