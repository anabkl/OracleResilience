"use client";

import { useEffect, useRef, useState } from "react";
import {
  classifyApiError,
  clearCredentials,
  getStoredCredentials,
  storeCredentials,
  apiFetch,
} from "@/lib/api";

// Re-validate stored credentials after this much idle time, so a forgotten
// open tab doesn't hold a working session indefinitely. This is the one
// concrete mitigation for keeping raw Basic-auth credentials in
// sessionStorage (see backend/README.md's threat-model note): it bounds
// the exposure window without the complexity of a server-side session
// store, which is disproportionate for a localhost-only, single-operator
// lab tool with no XSS-prone rendering (no dangerouslySetInnerHTML/eval
// anywhere in this app).
const IDLE_REVALIDATE_MS = 30 * 60 * 1000;

const MESSAGES: Record<string, string> = {
  unreachable: "Cannot reach the dashboard API. Is the backend running on port 8001?",
  invalid_credentials: "Invalid username or password.",
  database_unavailable: "Signed in, but the Oracle database is currently unreachable.",
  server_error: "The dashboard API returned an unexpected error. Check the backend logs.",
};

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [authed, setAuthed] = useState(false);
  const [checked, setChecked] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [dbWarning, setDbWarning] = useState<string | null>(null);
  // Initialized to 0, not Date.now(): reading the clock at render time is
  // an "unstable value" Next.js 16 refuses to bake into a prerendered
  // page. Set for real in the effect below, which only runs client-side.
  const lastActivity = useRef(0);

  async function validateStoredCredentials() {
    const creds = getStoredCredentials();
    if (!creds) {
      setAuthed(false);
      return;
    }
    try {
      await apiFetch("/api/overview/database");
      setAuthed(true);
      setDbWarning(null);
    } catch (err) {
      const kind = classifyApiError(err);
      if (kind === "invalid_credentials") {
        // Expired or rotated credentials: bounce back to the login form
        // rather than leaving a half-authenticated app on screen.
        clearCredentials();
        setAuthed(false);
        setError("Your session's credentials are no longer valid. Please sign in again.");
      } else if (kind === "database_unavailable") {
        // Credentials ARE valid (require_auth runs before the DB query) —
        // let the user into the app; individual pages show their own
        // "database unavailable" state per request.
        setAuthed(true);
        setDbWarning(MESSAGES.database_unavailable);
      } else {
        setAuthed(false);
        setError(MESSAGES[kind]);
      }
    }
  }

  useEffect(() => {
    validateStoredCredentials().finally(() => setChecked(true));
  }, []);

  useEffect(() => {
    lastActivity.current = Date.now();
    const markActivity = () => {
      lastActivity.current = Date.now();
    };
    const interval = setInterval(() => {
      if (authed && Date.now() - lastActivity.current > IDLE_REVALIDATE_MS) {
        validateStoredCredentials();
      }
    }, 60 * 1000);
    window.addEventListener("mousemove", markActivity);
    window.addEventListener("keydown", markActivity);
    return () => {
      clearInterval(interval);
      window.removeEventListener("mousemove", markActivity);
      window.removeEventListener("keydown", markActivity);
    };
  }, [authed]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    storeCredentials({ username, password });
    try {
      await apiFetch("/api/overview/database");
      setAuthed(true);
      setDbWarning(null);
    } catch (err) {
      const kind = classifyApiError(err);
      if (kind === "database_unavailable") {
        // Valid credentials, Oracle just isn't reachable right now.
        setAuthed(true);
        setDbWarning(MESSAGES.database_unavailable);
      } else {
        clearCredentials();
        setAuthed(false);
        setError(MESSAGES[kind]);
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (!checked) return null;

  if (!authed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background px-4">
        <form
          onSubmit={handleSubmit}
          className="w-full max-w-sm space-y-5 rounded border border-border bg-surface p-8"
        >
          <div>
            <div className="mb-2 flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-accent" aria-hidden />
              <h1 className="text-lg font-semibold text-text">OracleResilience</h1>
            </div>
            <p className="font-mono text-xs text-dim">oracle-free · FREEPDB1</p>
          </div>
          <div className="space-y-3">
            <label className="block text-sm text-muted">
              Username
              <input
                className="mt-1 w-full rounded border border-border-strong bg-surface-raised px-3 py-2 text-text outline-none focus:border-accent"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoFocus
              />
            </label>
            <label className="block text-sm text-muted">
              Password
              <input
                className="mt-1 w-full rounded border border-border-strong bg-surface-raised px-3 py-2 text-text outline-none focus:border-accent"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
            </label>
          </div>
          {error && (
            <p className="rounded border border-crit-dim bg-crit-dim/10 px-3 py-2 text-sm text-crit-text">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded bg-accent-strong py-2 font-medium text-text transition-colors hover:bg-accent-dim disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Signing in…" : "Sign in"}
          </button>
          <p className="text-xs text-dim">
            Forgot the password? Run{" "}
            <code className="rounded bg-surface-raised px-1 py-0.5 font-mono">
              scripts/dashboard/manage_credentials.sh show
            </code>{" "}
            in your own terminal.
          </p>
        </form>
      </div>
    );
  }

  return (
    <>
      {dbWarning && (
        <div className="border-b border-warn-dim bg-warn-dim/20 px-6 py-2 text-sm text-warn">
          {dbWarning}
        </div>
      )}
      {children}
    </>
  );
}
