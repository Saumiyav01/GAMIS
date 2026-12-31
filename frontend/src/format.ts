// Display helpers shared by the panels.

export const ROLE_ORDER = ["evidence-reader", "intel-analyst", "responder"] as const;

export const ROLE_LABEL: Record<string, string> = {
  "evidence-reader": "Reader",
  "intel-analyst": "Analyst",
  responder: "Verifier",
  supervisor: "Supervisor",
};

export const ROLE_DETAIL: Record<string, string> = {
  "evidence-reader": "Research worker",
  "intel-analyst": "Analysis worker",
  responder: "Verification worker",
  supervisor: "Holds the only case_action channel",
};

export const WORKER_ROLE: Record<string, string> = {
  "worker-reader-1": "evidence-reader",
  "worker-intel-1": "intel-analyst",
  "worker-responder-1": "responder",
  "supervisor-local": "supervisor",
};

export function roleOf(workerId?: string): string {
  return (workerId && WORKER_ROLE[workerId]) || "unknown";
}

export function shortId(id?: string | null, keep = 10): string {
  if (!id) return "-";
  return id.length > keep + 4 ? `${id.slice(0, keep)}...` : id;
}

export function clock(iso?: string | null): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function minutesBetween(a?: string | null, b?: string | null): number | null {
  if (!a || !b) return null;
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60000);
}

export function humanize(key: string): string {
  return key.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export function skipReason(reason: string): string {
  const [code, arg] = reason.split(":");
  switch (code) {
    case "dominated_by":
      return `Depends on everything ${arg} does; reading ${arg} instead hits k at least as hard`;
    case "lineage_already_counted":
      return `Already covered: depends on ${arg}, which is counted`;
    // Older saved traces (before lineage-based k) use these two codes.
    case "same_family_as":
      return `Copy in ${arg}'s source family; adds nothing to k`;
    case "family_already_counted":
      return `Family ${arg} is already counted`;
    case "already_read":
      return "Already read";
    case "not_needed_k_satisfied":
      return "Not needed: k already meets the target";
    case "not_needed_smallest_set":
      return "Not needed: a smaller set reaches k";
    case "cannot_support_claim_type":
      return "Cannot support this claim type";
    case "not_read_cannot_raise_k":
      return "Cannot raise k within the budget";
    default:
      return humanize(reason);
  }
}

export type CodeKind = "deny" | "fault" | "ok" | "info";

const DENY_CODES = new Set([
  "ACTION_ROLE_DENIED", "ACTION_NOT_APPROVED", "ACTION_GRANT_MISSING", "ACTION_GRANT_EXPIRED",
  "ACTION_NOT_ALLOWED", "STALE_VERSION", "SOURCE_OUT_OF_SCOPE", "SOURCE_REQUIRED", "OUT_OF_SCOPE",
  "BUDGET_OR_IDEMPOTENCY", "CASE_BUDGET_EXHAUSTED", "TOOL_RETRY_BUDGET_EXHAUSTED", "OPERATION_ID_CONFLICT",
  "INVALID_ARGUMENTS", "TOOL_NOT_PERMITTED", "TOOL_UNAVAILABLE",
]);
const FAULT_CODES = new Set(["TOOL_TIMEOUT", "TOOL_FAILED", "TOOL_RETRY", "MALFORMED_RESULT"]);
const OK_CODES = new Set(["ACTION_GRANT_VERIFIED", "HUMAN_APPROVAL_VERIFIED", "IDEMPOTENT_REPLAY"]);

export function codeKind(code: string): CodeKind {
  if (DENY_CODES.has(code)) return "deny";
  if (FAULT_CODES.has(code)) return "fault";
  if (OK_CODES.has(code)) return "ok";
  return "info";
}

export const CODE_LABEL: Record<string, string> = {
  BUDGET_OR_IDEMPOTENCY: "Budget cap reached",
  TOOL_RETRY: "Counted retry",
  TOOL_TIMEOUT: "Timeout",
  TOOL_FAILED: "Tool failed",
  TOOL_RETRY_BUDGET_EXHAUSTED: "Retry blocked by budget",
  ACTION_GRANT_VERIFIED: "ACTION grant verified",
  HUMAN_APPROVAL_VERIFIED: "Human approval verified",
  IDEMPOTENT_REPLAY: "Idempotent replay",
};
