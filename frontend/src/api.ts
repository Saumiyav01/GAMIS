// Live API client. Same-origin by default (the Vite dev server proxies /api to the backend); set VITE_API_BASE_URL
// (or the older VITE_API_BASE) at build time to point a static deployment at a separately hosted API.
// Every request carries the session cookie (credentials: "include"); state-changing requests add the CSRF token.
import type { Trace } from "./types";

const configuredBase = (import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_BASE || "") as string;
export const API_BASE: string = configuredBase.trim().replace(/\/+$/, "");

/** Thrown when the server answers 401: the caller should show the sign-in form. */
export class AuthRequiredError extends Error {
  constructor(message = "Sign in to run live investigations.") {
    super(message);
    this.name = "AuthRequiredError";
  }
}

export interface SessionState {
  required: boolean;       // the server enforces login (production)
  authenticated: boolean;
}

// The CSRF token is derived from the HttpOnly session cookie server-side. It lives only in memory here and is
// re-read from /api/auth/session after a reload, so nothing secret is written to browser storage.
let csrfToken = "";

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { error?: { message?: string; code?: string }; detail?: unknown };
    return body.error?.message ?? body.error?.code ?? JSON.stringify(body.detail ?? body);
  } catch {
    return `HTTP ${response.status}`;
  }
}

export interface Health {
  service?: string;
  provider?: string;
  action_enabled?: boolean;
  storage?: "ephemeral" | "persistent";   // "ephemeral" on the free-tier hosted demo
}

/** Public /health; null when unreachable. Used only for display (provider, storage mode). */
export async function getHealth(): Promise<Health | null> {
  try {
    const response = await fetch(`${API_BASE}/health`, { credentials: "include" });
    return response.ok ? ((await response.json()) as Health) : null;
  } catch {
    return null;
  }
}

export async function getSession(): Promise<SessionState> {
  const response = await fetch(`${API_BASE}/api/auth/session`, { credentials: "include" });
  if (!response.ok) throw new Error(await errorMessage(response));
  const body = (await response.json()) as { authentication_required: boolean; authenticated: boolean; csrf_token: string };
  csrfToken = body.csrf_token ?? "";
  return { required: body.authentication_required, authenticated: body.authenticated };
}

export async function signIn(username: string, password: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST", credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (response.status === 401) throw new Error("The username or password is incorrect.");
  if (response.status === 429) throw new Error("Too many sign-in attempts. Wait a minute and try again.");
  if (!response.ok) throw new Error(await errorMessage(response));
  const body = (await response.json()) as { csrf_token?: string };
  csrfToken = body.csrf_token ?? "";
}

export async function signOut(): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/auth/logout`, {
      method: "POST", credentials: "include", headers: { "X-CSRF-Token": csrfToken },
    });
  } finally {
    csrfToken = "";   // a 401 here means the session had already expired: signed out either way
  }
}

export type CaseId = "ENG-08" | "ENG-07" | "INV-001";
export type Provider = "mock" | "ollama";
export type ActionPolicy = "read_only" | "auto_restrict";

export interface MissionRequest {
  objective: string;
  provider: Provider;
  case_id: CaseId;
  action_policy: ActionPolicy;
}

export interface MissionAccepted {
  mission_id: string;
  grant_id: string;
  status: string;
  provider: string;
  case_id: string;
  action_policy: string;
  stream_url: string | null;
}

export type LiveEventKind = "grant_issued" | "step" | "tool_call" | "fault" | "action" | "complete" | "timeout";
export const LIVE_EVENT_KINDS: LiveEventKind[] = ["grant_issued", "step", "tool_call", "fault", "action", "complete", "timeout"];

export interface LiveEvent {
  id: number;
  event: LiveEventKind;
  data: Record<string, unknown> & { mission_id: string };
}

export interface CompleteData {
  status: string;
  verdict: "ESCALATED" | "ELIGIBLE_NO_ACTION" | "WITHHELD" | "FAILED";
  eligible?: boolean;
  k?: number;
  conflicts?: string[];
  unused_reads?: Record<string, string>;
  withheld?: string | null;
  error?: string | null;
  casework_error?: string | null;
  budget: { read_calls: number; action_calls: number; case_calls: number; case_cap: number; worker_cap: number };
  trace: Trace | null;
}

/** True when the backend answers /health quickly; static deployments fall back to saved traces. */
export async function probeApi(timeoutMs = 2500): Promise<boolean> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}/health`, { signal: controller.signal, credentials: "include" });
    if (!response.ok) return false;
    const body = (await response.json()) as { service?: string };
    return body.service === "GAMIS";
  } catch {
    return false;
  } finally {
    window.clearTimeout(timer);
  }
}

export async function submitMission(request: MissionRequest): Promise<MissionAccepted> {
  const response = await fetch(`${API_BASE}/api/missions`, {
    method: "POST", credentials: "include",
    headers: { "Content-Type": "application/json", ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}) },
    body: JSON.stringify(request),
  });
  if (response.status === 401) throw new AuthRequiredError("Your session has expired. Sign in again to continue.");
  if (!response.ok) throw new Error(await errorMessage(response));
  return (await response.json()) as MissionAccepted;
}

export function streamUrl(accepted: MissionAccepted): string {
  return `${API_BASE}${accepted.stream_url ?? `/api/missions/${accepted.mission_id}/stream`}`;
}
