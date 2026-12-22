/**
 * Browser-side session: the JWT from POST /api/auth/login.
 *
 * The token is kept in localStorage so a page reload keeps you signed in.
 * Trade-off: any script running on this origin could read it (an XSS risk an
 * httpOnly cookie would avoid), but a cookie across the Vercel and Render
 * domains would need cross-site cookie and CSRF handling. Tokens expire after
 * 60 minutes and only allow reviewing and running enrichment.
 */
import { useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";
import { API_BASE } from "@/lib/api";

const STORAGE_KEY = "nexora_session";

export type Role = "viewer" | "reviewer" | "admin";

export interface SessionUser {
  email: string;
  role: Role;
}

interface Session {
  token: string;
  user: SessionUser;
  expiresAt: number; // epoch ms
}

const listeners = new Set<() => void>();
let cached: Session | null | undefined;

function read(): Session | null {
  if (cached !== undefined) return cached;
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    const parsed = raw ? (JSON.parse(raw) as Session) : null;
    cached = parsed && parsed.expiresAt > Date.now() ? parsed : null;
  } catch {
    cached = null;
  }
  return cached;
}

function write(session: Session | null): void {
  cached = session;
  if (typeof window !== "undefined") {
    if (session) window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    else window.localStorage.removeItem(STORAGE_KEY);
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The current session (re-renders on sign-in / sign-out). */
export function useSession(): Session | null {
  return useSyncExternalStore(subscribe, read, () => null);
}

/** Authorization header for protected requests (empty when signed out). */
export function authHeaders(): Record<string, string> {
  const session = read();
  if (session && session.expiresAt <= Date.now()) {
    write(null);
    return {};
  }
  return session ? { Authorization: `Bearer ${session.token}` } : {};
}

async function authenticate(path: string, email: string, password: string): Promise<SessionUser> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const body = (await response.json().catch(() => ({}))) as {
    access_token?: string;
    expires_in?: number;
    user?: SessionUser;
    detail?: unknown;
  };
  if (!response.ok || !body.access_token || !body.user) {
    // FastAPI validation errors (422) come as a list; show a plain sentence instead.
    const detail =
      typeof body.detail === "string"
        ? body.detail
        : response.status === 422
          ? "Please enter a valid email and a password of at least 8 characters."
          : `Sign-in failed (${response.status})`;
    throw new Error(detail);
  }
  write({
    token: body.access_token,
    user: body.user,
    expiresAt: Date.now() + (body.expires_in ?? 3600) * 1000,
  });
  return body.user;
}

export function signIn(email: string, password: string): Promise<SessionUser> {
  return authenticate("/api/auth/login", email, password);
}

/** Create an account (POST /api/auth/signup) and sign straight in. */
export function signUp(email: string, password: string): Promise<SessionUser> {
  return authenticate("/api/auth/signup", email, password);
}

/** Ask for a reset link by email. Resolves with the server's message. */
export async function requestPasswordReset(email: string): Promise<string> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}/api/auth/forgot-password`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email }),
  });
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  const detail = typeof body.detail === "string" ? body.detail : "";
  if (!response.ok) throw new Error(detail || `Request failed (${response.status})`);
  return detail || "If an account exists for that email, a reset link is on its way.";
}

/** Set a new password with the emailed token, then sign straight in. */
export async function resetPassword(token: string, password: string): Promise<SessionUser> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}/api/auth/reset-password`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
  const body = (await response.json().catch(() => ({}))) as {
    access_token?: string;
    expires_in?: number;
    user?: SessionUser;
    detail?: unknown;
  };
  if (!response.ok || !body.access_token || !body.user) {
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : response.status === 422
          ? "Please choose a password of at least 8 characters."
          : `Reset failed (${response.status})`,
    );
  }
  write({
    token: body.access_token,
    user: body.user,
    expiresAt: Date.now() + (body.expires_in ?? 3600) * 1000,
  });
  return body.user;
}

export function signOut(): void {
  write(null);
}

/** If a protected call returns 401, the stored token is stale: drop it. */
export function handleUnauthorized(status: number): void {
  if (status === 401) write(null);
}

export interface AuthConfig {
  auth_enabled: boolean;
  demo_login: { email: string; password: string } | null;
  signup_enabled?: boolean;
  password_reset_enabled?: boolean;
}

/** Whether this backend requires sign-in (from GET /api/config). */
export function useAuthConfig(): AuthConfig | null {
  const query = useQuery({
    queryKey: ["config"],
    queryFn: async () => {
      const response = await fetch(`${API_BASE}/api/config`);
      if (!response.ok) throw new Error(`Request failed (${response.status})`);
      return (await response.json()) as AuthConfig;
    },
    enabled: Boolean(API_BASE),
    staleTime: 5 * 60_000,
  });
  return query.data ?? null;
}
