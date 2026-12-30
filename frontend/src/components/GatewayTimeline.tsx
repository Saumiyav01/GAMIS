import { useMemo, useState } from "react";
import { ROLE_LABEL, clock, codeKind, minutesBetween, roleOf, shortId } from "../format";
import type { ActionEntry, GatewayEvent } from "../types";
import { CodeChip, Icon, Panel } from "./ui";

type Kind = "deny" | "fault" | "action" | "ok";

interface Call {
  key: string;
  seq: number;
  at: string;
  worker?: string;
  tool?: string;
  codes: string[];
  denied: boolean;
  status?: string;
  error?: string;
  receipt?: string;
  isAction: boolean;
  kind: Kind;
}

function group(events: GatewayEvent[]): Call[] {
  const calls = new Map<string, Call>();
  for (const e of [...events].sort((a, b) => a.seq - b.seq)) {
    const key = e.request_id ?? `seq-${e.seq}`;
    const c = calls.get(key) ?? { key, seq: e.seq, at: e.at, codes: [], denied: false, isAction: false, kind: "ok" as Kind };
    c.worker ??= e.worker_id;
    c.tool ??= e.tool_id;
    if (e.decision === "DENY") c.denied = true;
    for (const code of e.reason_codes ?? []) if (!c.codes.includes(code)) c.codes.push(code);
    if (e.type === "TOOL_EXECUTION_COMPLETED") {
      c.status = e.execution_status;
      c.error = e.error_code;
      c.receipt = e.receipt_id;
      if (e.error_code && !c.codes.includes(e.error_code)) c.codes.push(e.error_code);
    }
    c.isAction ||= e.tool_id === "case_action" || e.worker_id === "supervisor-local"
      || (e.assignment_id ?? "").startsWith("AGR-") || (e.assignment_id ?? "").startsWith("NO-ACTION")
      || c.codes.some((x) => x.startsWith("ACTION_"));
    calls.set(key, c);
  }
  for (const c of calls.values()) {
    c.kind = c.denied ? "deny" : c.codes.some((x) => codeKind(x) === "fault") ? "fault" : c.isAction ? "action" : "ok";
    if (c.isAction) c.tool = "case_action";
  }
  return [...calls.values()];
}

const KIND_META: Record<Kind, { icon: "block" | "clock" | "bolt" | "check"; color: string; label: string }> = {
  deny: { icon: "block", color: "text-bad", label: "Denied" },
  fault: { icon: "clock", color: "text-warn", label: "Fault / retry" },
  action: { icon: "bolt", color: "text-accent", label: "Case action" },
  ok: { icon: "check", color: "text-good", label: "Allowed" },
};

export function GatewayTimeline({ events, actions }: { events: GatewayEvent[]; actions: ActionEntry[] }) {
  const [focusOnly, setFocusOnly] = useState(false);
  const calls = useMemo(() => group(events), [events]);
  const byReceipt = useMemo(() => Object.fromEntries(
    actions.filter((a) => a.receipt_id).map((a) => [a.receipt_id as string, a])), [actions]);
  const start = calls.length ? new Date(calls[0].at).getTime() : 0;
  const shown = focusOnly ? calls.filter((c) => c.kind !== "ok") : calls;
  const counts = { ok: 0, deny: 0, fault: 0, action: 0 } as Record<Kind, number>;
  calls.forEach((c) => { counts[c.kind] += 1; });

  return (
    <Panel step={4} title="Gateway security and action timeline"
      subtitle="Every request the gateway saw, in order. Denials are refused before any adapter runs; retries are charged to the budget."
      actions={
        <label className="flex cursor-pointer items-center gap-2 text-xs text-muted">
          <input type="checkbox" className="accent-[var(--series-1)]" checked={focusOnly} onChange={(e) => setFocusOnly(e.target.checked)} />
          Denials, faults and actions only
        </label>
      }>
      <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {(Object.keys(KIND_META) as Kind[]).map((k) => (
          <div key={k} className="flex items-center gap-2 rounded-lg bg-sunken px-3 py-2">
            <span className={KIND_META[k].color}><Icon name={KIND_META[k].icon} /></span>
            <span className="text-xs text-muted">{KIND_META[k].label}</span>
            <span className="tabular ml-auto text-sm font-semibold">{counts[k]}</span>
          </div>
        ))}
      </div>

      {shown.length === 0 ? (
        <p className="text-sm text-muted">No events match this filter.</p>
      ) : (
        <ol className="relative space-y-2 border-l border-line pl-4">
          {shown.map((c) => {
            const meta = KIND_META[c.kind];
            const action = c.receipt ? byReceipt[c.receipt] : undefined;
            const role = roleOf(c.worker);
            return (
              <li key={c.key} className="relative">
                <span className={`absolute -left-[1.45rem] top-2.5 rounded-full bg-surface ${meta.color}`}>
                  <Icon name={meta.icon} className="h-3.5 w-3.5" />
                </span>
                <div className={`rounded-lg border px-3 py-2 ${c.kind === "deny" ? "border-bad" : c.kind === "fault" ? "border-warn" : "border-line"}`}>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                    <span className="tabular w-14 shrink-0 text-xs text-muted">+{((new Date(c.at).getTime() - start) / 1000).toFixed(2)}s</span>
                    <span className="font-medium">{ROLE_LABEL[role] ?? role}</span>
                    <span className="font-mono text-xs">{c.tool ?? "tool"}</span>
                    {action && <ActionSummary action={action} />}
                    <span className="ml-auto text-xs text-muted">{meta.label}{c.status ? ` · ${c.status}` : ""}</span>
                  </div>
                  {(c.codes.length > 0 || c.receipt) && (
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      {c.codes.map((code) => <CodeChip key={code} code={code} />)}
                      {c.receipt && <span className="font-mono text-[11px] text-muted" title={c.receipt}>receipt {shortId(c.receipt, 14)}</span>}
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}

      {actions.length > 0 && (
        <div className="mt-5">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">case_action outcomes</h3>
          <div className="grid gap-2 sm:grid-cols-2">
            {actions.map((a, i) => <ActionCard key={a.receipt_id ?? `${a.actor}-${i}`} action={a} />)}
          </div>
        </div>
      )}
    </Panel>
  );
}

function ActionSummary({ action }: { action: ActionEntry }) {
  return (
    <span className="text-xs">
      <span className="font-semibold">{action.action}</span>
      {action.version_before != null && <span className="text-muted"> · v{action.version_before} → v{action.version_after}</span>}
    </span>
  );
}

function ActionCard({ action }: { action: ActionEntry }) {
  const applied = action.outcome === "APPLIED";
  const ttl = minutesBetween(action.applied_at, action.expires_at);
  const policy = action.action === "restrict" ? "automatic, expires 15 min after it is applied"
    : action.action === "isolate" ? "needs explicit human approval" : "low risk, logged via the supervisor";
  return (
    <div className={`rounded-lg border px-3 py-2 ${applied ? "border-line" : "border-bad"}`}>
      <div className="flex items-center gap-2 text-sm">
        <span className={applied ? "text-good" : "text-bad"}><Icon name={applied ? "check" : "block"} className="h-3.5 w-3.5" /></span>
        <span className="font-semibold">{action.action}</span>
        <span className="text-xs text-muted">by {ROLE_LABEL[action.actor ?? "supervisor"] ?? action.actor}</span>
        <span className="ml-auto text-xs font-medium">{action.outcome}</span>
      </div>
      <p className="mt-1 text-xs text-muted">{policy}</p>
      {applied && action.expires_at && (
        <p className="mt-1 text-xs"><Icon name="clock" className="mr-1 inline h-3 w-3" />Expires {clock(action.expires_at)} ({ttl} min after apply)</p>
      )}
      {action.code && <div className="mt-1.5"><CodeChip code={action.code} /></div>}
    </div>
  );
}
