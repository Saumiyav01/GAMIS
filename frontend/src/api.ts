// Live API client. Same-origin by default (the Vite dev server proxies /api to the backend); set VITE_API_BASE
// to point a static deployment at a separately hosted API.
import type { Trace } from "./types";

export const API_BASE: string = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, "") ?? "";

export type CaseId = "ENG-08" | "ENG-07" | "ENG-09" | "ENG-10" | "INV-001";
export type Provider = "mock" | "ollama";
export type ActionPolicy = "read_only" | "auto_restrict";

export interface MissionRequest {
  objective: string;
  provider: Provider;
  case_id: CaseId;
  action_policy: ActionPolicy;
  max_tool_calls?: number;
  max_tokens?: number;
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
  evidence_decision?: {
    decision_ref: string;
    case_version: number;
    evidence_revision: number;
    eligible: boolean;
    before: { qualifying_families: string[]; blockers: string[] };
    after: { qualifying_families: string[]; blockers: string[] };
    read_plan: { selected_query_id: string | null; candidates: { query_id: string; addressed_premises: string[] }[] };
    read_outcome: string;
    sensitivity: { kind: string; removed_id: string; changed_premises: string[] }[];
  } | null;
  budget: { read_calls: number; action_calls: number; case_calls: number; case_cap: number; worker_cap: number };
  trace: Trace | null;
  dataset?: boolean;
}

export interface Session {
  authentication_required: boolean;
  authenticated: boolean;
  csrf_token: string;
}

let csrfToken = "";
export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.method && init.method !== "GET" && csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.error?.message ?? `HTTP ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function postJson<T>(path: string, payload: unknown, bearer?: string): Promise<T> {
  return apiRequest<T>(path, { method: "POST", body: JSON.stringify(payload),
    headers: { "Content-Type": "application/json", ...(bearer ? { Authorization: `Bearer ${bearer}` } : {}) } });
}

export async function session(): Promise<Session> {
  const value = await apiRequest<Session>("/api/auth/session");
  csrfToken = value.csrf_token;
  return value;
}

export async function signIn(username: string, password: string): Promise<Session> {
  await postJson("/api/auth/login", { username, password });
  return session();
}

export function missionPath(id: string, dataset = false) {
  return `/api/${dataset ? "datasets/" : ""}missions/${encodeURIComponent(id)}`;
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
  return postJson<MissionAccepted>("/api/missions", request);
}
