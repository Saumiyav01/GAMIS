import { ROLE_DETAIL, ROLE_LABEL, ROLE_ORDER, clock, minutesBetween, shortId } from "../format";
import type { BudgetUsage, WorkOrder } from "../types";
import { Chip, Icon, Panel } from "./ui";

function Meter({ label, detail, value, cap, note }: {
  label: string; detail?: string; value: number; cap: number; note?: string;
}) {
  const pct = Math.min(100, (value / cap) * 100);
  const atCap = value >= cap;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 sm:grid-cols-[9rem_minmax(0,1fr)_auto]">
      <div className="min-w-0">
        <div className="text-sm font-medium">{label}</div>
        {detail && <div className="truncate text-xs text-muted">{detail}</div>}
      </div>
      <div className="tabular order-last col-span-2 sm:order-none sm:col-span-1" role="meter" aria-valuemin={0}
        aria-valuemax={cap} aria-valuenow={value} aria-label={`${label}: ${value} of ${cap} calls`}>
        <div className="relative h-2.5 rounded-full bg-sunken">
          <div className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${pct}%` }} />
          {Array.from({ length: cap - 1 }, (_, i) => (
            <span key={i} className="absolute inset-y-0 w-0.5 bg-surface" style={{ left: `${((i + 1) / cap) * 100}%` }} />
          ))}
        </div>
      </div>
      <div className="tabular text-right text-sm">
        <span className="font-semibold">{value}</span>
        <span className="text-muted"> / {cap}</span>
        {atCap && <div className="text-xs text-muted">cap reached</div>}
        {note && !atCap && <div className="text-xs text-muted">{note}</div>}
      </div>
    </div>
  );
}

export function WorkOrderPanel({ order, usage }: { order: WorkOrder; usage: BudgetUsage }) {
  const callsBy = Object.fromEntries(usage.per_worker.map((w) => [w.role, w.calls]));
  const assignmentBy = Object.fromEntries(order.assignments.map((a) => [a.role, a]));
  return (
    <Panel step={2} title="Signed work order and budgets"
      subtitle="Each role reads only its own sources; every call, including retries, is charged to the caps.">
      <dl className="mb-4 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <div><dt className="text-xs text-muted">Mission grant</dt><dd className="font-mono text-xs" title={order.grant_id}>{shortId(order.grant_id, 14)}</dd></div>
        <div><dt className="text-xs text-muted">Signed by</dt><dd className="font-mono text-xs">{order.signed_by}</dd></div>
        <div><dt className="text-xs text-muted">Target</dt><dd className="font-mono text-xs">{order.host} · {order.indicator}</dd></div>
        <div><dt className="text-xs text-muted">Case</dt><dd className="font-mono text-xs">{order.case_id}</dd></div>
      </dl>

      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Disjoint role sources</h3>
      <ul className="mb-5 divide-y divide-line rounded-lg border border-line">
        {ROLE_ORDER.map((role) => {
          const sources = order.disjoint_role_sources[role] ?? [];
          const assignment = assignmentBy[role];
          return (
            <li key={role} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
              <div className="min-w-0">
                <span className="text-sm font-medium">{ROLE_LABEL[role]}</span>
                <span className="ml-2 text-xs text-muted">{ROLE_DETAIL[role]}</span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {sources.length ? sources.map((s) => <Chip key={s} tone="accent">{s}</Chip>)
                  : <span className="text-xs text-muted">no sources: role skipped, 0 calls</span>}
                {assignment && <span className="text-xs text-muted">· {assignment.status.toLowerCase()}</span>}
              </div>
            </li>
          );
        })}
      </ul>

      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-muted">Calls charged</h3>
      <div className="space-y-3">
        {ROLE_ORDER.map((role) => (
          <Meter key={role} label={ROLE_LABEL[role]} detail={ROLE_DETAIL[role]} value={callsBy[role] ?? 0}
            cap={usage.worker_cap} note={assignmentBy[role] ? `assigned ${assignmentBy[role].max_tool_calls}` : undefined} />
        ))}
        <div className="border-t border-line pt-3">
          <Meter label="Whole case" detail={`${usage.read_calls} reads + ${usage.action_calls} actions`}
            value={usage.case_calls} cap={usage.case_cap} />
        </div>
      </div>

      {order.action_grants.length > 0 && (
        <>
          <h3 className="mb-2 mt-5 text-xs font-semibold uppercase tracking-wide text-muted">ACTION grants (supervisor only)</h3>
          <ul className="space-y-2">
            {order.action_grants.map((g) => (
              <li key={g.grant_id} className="rounded-lg border border-line px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Icon name="lock" className="h-3.5 w-3.5 text-muted" />
                  <span className="font-mono text-xs">{g.grant_id}</span>
                  {g.allowed_actions.map((a) => <Chip key={a}>{a}</Chip>)}
                </div>
                <div className="mt-1 text-xs text-muted">
                  Expires {clock(g.expires_at)} ({minutesBetween(g.issued_at, g.expires_at)} min TTL) ·{" "}
                  {g.approved_by ? `isolate approved by ${g.approved_by}` : "no human approval recorded"}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  );
}
