import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  AuthRequiredError, LIVE_EVENT_KINDS, getHealth, getSession, signIn, signOut, streamUrl, submitMission, type ActionPolicy,
  type CaseId, type CompleteData, type LiveEvent, type Provider,
} from "../api";
import { ROLE_LABEL, ROLE_ORDER, clock, shortId } from "../format";
import type { Baselines } from "../types";
import { BaselineChart } from "./BaselineChart";
import { BundlePanel } from "./BundlePanel";
import { EvidenceGraph } from "./EvidenceGraph";
import { GatewayTimeline } from "./GatewayTimeline";
import { Chip, CodeChip, Icon, Panel } from "./ui";
import { WorkOrderPanel } from "./WorkOrderPanel";

const EXAMPLES: { label: string; caseId: CaseId; objective: string; note: string }[] = [
  { label: "Clean case: escalate", caseId: "ENG-08", note: "two witnessed families, no change window",
    objective: "Assess whether the impossible-travel login for frank on ws-08 is a genuine incident and escalate if justified." },
  { label: "Disputed case: pen-test window", caseId: "ENG-07", note: "a scheduled change covers the activity",
    objective: "Assess whether the impossible-travel login for erin on ws-07 is a genuine incident." },
  { label: "Legacy web-01 brute force", caseId: "INV-001", note: "original unscoped investigation",
    objective: "Investigate suspicious authentication activity on host web-01 around 2026-01-10T08:15Z." },
];

const CASE_LABEL: Record<CaseId, string> = {
  "ENG-08": "ENG-08 · ws-08 (clean)", "ENG-07": "ENG-07 · ws-07 (disputed)", "INV-001": "INV-001 · web-01 (legacy)",
};

type Phase = "idle" | "submitting" | "streaming" | "done" | "error";

type Auth =
  | { state: "checking" }
  | { state: "open" }                                    // the server does not require login (local / dev)
  | { state: "signed_in" }
  | { state: "signed_out"; notice?: string }
  | { state: "unreachable"; message: string };

/** Live Run behind the server's session login. Saved Traces never comes through here, so it needs no login. */
export function LiveRun({ baselines }: { baselines: Baselines | null }) {
  const [auth, setAuth] = useState<Auth>({ state: "checking" });
  const [ephemeral, setEphemeral] = useState(false);
  useEffect(() => { void getHealth().then((h) => setEphemeral(h?.storage === "ephemeral")); }, []);

  const refresh = async (notice?: string) => {
    try {
      const session = await getSession();
      if (!session.required) setAuth({ state: "open" });
      else setAuth(session.authenticated ? { state: "signed_in" } : { state: "signed_out", notice });
    } catch (exc) {
      setAuth({ state: "unreachable", message: exc instanceof Error ? exc.message : String(exc) });
    }
  };
  useEffect(() => { void refresh(); }, []);

  if (auth.state === "checking") return <p className="text-sm text-muted">Checking your session...</p>;
  if (auth.state === "unreachable") {
    return (
      <div className="rounded-xl border border-bad bg-surface p-5 text-sm">
        <p className="font-semibold">Could not reach the GAMIS API.</p>
        <p className="mt-1 text-muted">{auth.message}</p>
        <button onClick={() => void refresh()} className="mt-3 rounded-md border border-line px-3 py-1 text-xs hover:border-muted">Try again</button>
      </div>
    );
  }
  if (auth.state === "signed_out") {
    return <SignIn notice={auth.notice} onSignedIn={() => setAuth({ state: "signed_in" })} />;
  }
  const signOutButton = auth.state === "signed_in" ? (
    <button type="button" onClick={() => { void signOut().finally(() => setAuth({ state: "signed_out" })); }}
      className="rounded-md border border-line px-2.5 py-1 text-xs hover:border-muted">
      Sign out
    </button>
  ) : undefined;
  return <LiveRunner baselines={baselines} accountAction={signOutButton} ephemeral={ephemeral}
    onAuthLost={(message) => void refresh(message)} />;
}

function SignIn({ notice, onSignedIn }: { notice?: string; onSignedIn: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true); setError(null);
    try {
      await signIn(username.trim(), password);
      setPassword("");
      onSignedIn();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-sm">
      <Panel title="Sign in" subtitle="This server protects live investigations. Saved Traces stays available without signing in.">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
          {notice && <p className="rounded-lg bg-sunken px-3 py-2 text-xs">{notice}</p>}
          <Field label="Username">
            <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required
              className="w-full rounded-lg border border-line bg-sunken px-3 py-2 text-sm outline-none focus:border-accent" />
          </Field>
          <Field label="Password">
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required
              className="w-full rounded-lg border border-line bg-sunken px-3 py-2 text-sm outline-none focus:border-accent" />
          </Field>
          <button type="submit" disabled={busy || !username.trim() || !password}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
            <Icon name="lock" className="h-3.5 w-3.5" />{busy ? "Signing in..." : "Sign in"}
          </button>
          {error && <p role="alert" className="rounded-lg border border-bad px-3 py-2 text-sm">{error}</p>}
        </form>
      </Panel>
    </div>
  );
}

function LiveRunner({ baselines, accountAction, ephemeral, onAuthLost }: {
  baselines: Baselines | null; accountAction?: ReactNode; ephemeral: boolean; onAuthLost: (message: string) => void;
}) {
  const [objective, setObjective] = useState(EXAMPLES[0].objective);
  const [caseId, setCaseId] = useState<CaseId>("ENG-08");
  const [provider, setProvider] = useState<Provider>("mock");
  const [policy, setPolicy] = useState<ActionPolicy>("auto_restrict");
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<string | null>(null);
  const [missionId, setMissionId] = useState<string | null>(null);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [complete, setComplete] = useState<CompleteData | null>(null);
  const source = useRef<EventSource | null>(null);

  useEffect(() => () => source.current?.close(), []);

  const run = async () => {
    source.current?.close();
    setEvents([]); setComplete(null); setError(null); setMissionId(null); setPhase("submitting");
    try {
      const accepted = await submitMission({ objective, provider, case_id: caseId, action_policy: policy });
      setMissionId(accepted.mission_id);
      setPhase("streaming");
      const es = new EventSource(streamUrl(accepted), { withCredentials: true });
      source.current = es;
      for (const kind of LIVE_EVENT_KINDS) {
        es.addEventListener(kind, (message) => {
          const event: LiveEvent = { id: Number((message as MessageEvent).lastEventId), event: kind,
            data: JSON.parse((message as MessageEvent).data as string) };
          setEvents((prev) => [...prev, event]);
          if (kind === "complete" || kind === "timeout") {
            es.close();
            if (kind === "complete") setComplete(event.data as unknown as CompleteData);
            setPhase(kind === "complete" ? "done" : "error");
            if (kind === "timeout") setError("The stream reached its time limit before the mission finished.");
          }
        });
      }
      es.onerror = () => {
        if (es.readyState === EventSource.CLOSED || source.current !== es) return;
        es.close();   // avoid an automatic reconnect replaying the stream into the same log
        setPhase((p) => (p === "done" ? p : "error"));
        setError((e) => e ?? "The event stream was interrupted. The mission keeps running on the server; run again or check Saved Traces.");
        // EventSource hides the HTTP status, so ask the server whether the session lapsed (a 401 on /stream).
        void getSession().then((session) => {
          if (session.required && !session.authenticated) onAuthLost("Your session has expired. Sign in again to continue.");
        }).catch(() => { /* keep the stream error shown above */ });
      };
    } catch (exc) {
      if (exc instanceof AuthRequiredError) { setPhase("idle"); onAuthLost(exc.message); return; }
      setPhase("error");
      setError(exc instanceof Error ? exc.message : String(exc));
    }
  };

  const busy = phase === "submitting" || phase === "streaming";
  const trace = complete?.trace ?? null;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Panel title="Run an investigation" subtitle="Submits a real mission to the governed runtime and streams every gateway decision as it happens."
          actions={accountAction}>
          {ephemeral && (
            <p className="mb-3 flex items-center gap-1.5 text-xs text-muted" title="Free-tier hosting: missions, receipts and keys are discarded when the server restarts, redeploys or sleeps.">
              <Icon name="clock" className="h-3.5 w-3.5" />Ephemeral demo storage — resets on restart
            </p>
          )}
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (!busy) void run(); }}>
            <div>
              <label htmlFor="objective" className="mb-1 block text-xs font-semibold uppercase tracking-wide text-muted">Investigation objective</label>
              <textarea id="objective" value={objective} onChange={(e) => setObjective(e.target.value)} rows={3} minLength={8} maxLength={4000}
                className="w-full resize-y rounded-lg border border-line bg-sunken px-3 py-2 text-sm outline-none focus:border-accent" />
              <div className="mt-2 flex flex-wrap gap-2">
                {EXAMPLES.map((ex) => (
                  <button key={ex.caseId} type="button" title={ex.note}
                    onClick={() => { setObjective(ex.objective); setCaseId(ex.caseId); }}
                    className={`rounded-full border px-2.5 py-1 text-xs ${caseId === ex.caseId ? "border-accent" : "border-line hover:border-muted"}`}>
                    {ex.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Case">
                <select value={caseId} onChange={(e) => setCaseId(e.target.value as CaseId)} className="w-full rounded-lg border border-line bg-sunken px-2 py-1.5 text-sm">
                  {(Object.keys(CASE_LABEL) as CaseId[]).map((c) => <option key={c} value={c}>{CASE_LABEL[c]}</option>)}
                </select>
              </Field>
              <Field label="Provider">
                <select value={provider} onChange={(e) => setProvider(e.target.value as Provider)} className="w-full rounded-lg border border-line bg-sunken px-2 py-1.5 text-sm">
                  <option value="mock">mock (deterministic)</option>
                  <option value="ollama">ollama (local model)</option>
                </select>
              </Field>
            </div>

            <fieldset>
              <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Action policy</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                <PolicyOption checked={policy === "read_only"} onChange={() => setPolicy("read_only")} title="READ-only"
                  detail="Investigate and report the verdict. No case action is requested." />
                <PolicyOption checked={policy === "auto_restrict"} onChange={() => setPolicy("auto_restrict")} title="Restrict auto-allowed"
                  detail="If the gate clears: review + a 15-minute restrict. Isolate waits for human approval." />
              </div>
            </fieldset>

            <div className="flex flex-wrap items-center gap-3 rounded-lg bg-sunken px-3 py-2 text-xs">
              <Icon name="lock" className="h-3.5 w-3.5 text-muted" />
              <span>Hard caps: <span className="font-semibold">3</span> tool calls per worker · <span className="font-semibold">8</span> per case (retries included)</span>
            </div>

            <button type="submit" disabled={busy || objective.trim().length < 8}
              className="w-full rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
              {phase === "submitting" ? "Submitting..." : phase === "streaming" ? "Running..." : "Run investigation"}
            </button>
            {error && <p className="rounded-lg border border-bad px-3 py-2 text-sm"><span className="text-bad"><Icon name="block" className="mr-1 inline h-3.5 w-3.5" /></span>{error}</p>}
          </form>
        </Panel>

        <ExecutionLog events={events} phase={phase} missionId={missionId} complete={complete} />
      </div>

      {trace && (
        <>
          <VerdictBanner complete={complete!} />
          <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
            <WorkOrderPanel order={trace.work_order} usage={trace.budget_usage} />
            <EvidenceGraph graph={trace.evidence_graph} gating={trace.evidence_bundle.gated_claim} />
          </div>
          <GatewayTimeline events={trace.gateway_events} actions={trace.evidence_bundle.final_action_effect.actions} />
          <BundlePanel bundle={trace.evidence_bundle} />
        </>
      )}
      {complete && !trace && (
        <p className="rounded-xl border border-bad bg-surface p-4 text-sm">The mission ended without a report: {complete.error ?? complete.status}</p>
      )}
      {baselines && phase === "done" && <BaselineChart baselines={baselines} />}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-muted">{label}</span>
      {children}
    </label>
  );
}

function PolicyOption({ checked, onChange, title, detail }: { checked: boolean; onChange: () => void; title: string; detail: string }) {
  return (
    <label className={`flex cursor-pointer gap-2 rounded-lg border p-2.5 ${checked ? "border-accent" : "border-line hover:border-muted"}`}>
      <input type="radio" name="policy" checked={checked} onChange={onChange} className="mt-0.5 accent-[var(--series-1)]" />
      <span>
        <span className="block text-sm font-medium">{title}</span>
        <span className="block text-xs text-muted">{detail}</span>
      </span>
    </label>
  );
}

const VERDICT: Record<CompleteData["verdict"], { icon: "check" | "partial" | "block"; color: string; label: string }> = {
  ESCALATED: { icon: "check", color: "text-good", label: "Escalated: actions applied through the gateway" },
  ELIGIBLE_NO_ACTION: { icon: "partial", color: "text-warn", label: "Gate cleared, no action taken" },
  WITHHELD: { icon: "block", color: "text-bad", label: "Escalation withheld" },
  FAILED: { icon: "block", color: "text-bad", label: "Mission failed" },
};

function VerdictBanner({ complete }: { complete: CompleteData }) {
  const v = VERDICT[complete.verdict] ?? VERDICT.FAILED;
  return (
    <section className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-4">
      <span className={v.color}><Icon name={v.icon} className="h-5 w-5" /></span>
      <span className="text-base font-semibold">{v.label}</span>
      <span className="tabular text-sm text-muted">k = {complete.k ?? 0} · {complete.budget.case_calls} / {complete.budget.case_cap} calls</span>
      {complete.withheld && <span className="text-sm text-muted">· {complete.withheld}</span>}
      {complete.casework_error && <span className="text-sm text-bad">· {complete.casework_error}</span>}
    </section>
  );
}

type Tone = "good" | "bad" | "warn" | "accent" | "muted";
const TONE_TEXT: Record<Tone, string> = { good: "text-good", bad: "text-bad", warn: "text-warn", accent: "text-accent", muted: "text-muted" };
const TONE_ICON: Record<Tone, "check" | "block" | "clock" | "bolt" | "dot"> = { good: "check", bad: "block", warn: "clock", accent: "bolt", muted: "dot" };

function describe(e: LiveEvent): { tone: Tone; title: string; detail?: string; codes?: string[] } {
  const d = e.data as Record<string, any>;
  const who = ROLE_LABEL[d.role as string] ?? d.role ?? "";
  switch (e.event) {
    case "grant_issued": {
      const roles = Object.entries((d.role_sources ?? {}) as Record<string, string[]>)
        .map(([r, s]) => `${ROLE_LABEL[r] ?? r}: ${s.join(", ")}`).join(" · ");
      return { tone: "accent", title: `Signed grant ${shortId(d.grant_id, 14)} for ${d.host}`,
        detail: `${roles || "unscoped sources"} · caps ${d.caps?.worker}/worker, ${d.caps?.case}/case` };
    }
    case "step":
      return { tone: d.status === "FAILED" || d.status === "SKIPPED" ? "warn" : "muted",
        title: `${who || d.task_id} task ${String(d.status).toLowerCase()}`,
        detail: d.error ? String(d.error) : d.sources?.length ? `sources ${d.sources.join(", ")} · ${d.max_tool_calls} calls assigned` : undefined };
    case "tool_call":
      if (d.phase === "denied") return { tone: "bad", title: `${who} ${d.tool ?? "tool"} denied`, codes: d.reason_codes };
      if (d.phase === "completed") return { tone: "good", title: `${who} ${d.tool} ${String(d.status ?? "").toLowerCase()}`, detail: d.receipt_id ? `receipt ${shortId(d.receipt_id, 14)}` : undefined };
      return { tone: "good", title: `${who} ${d.tool} authorized`, codes: d.reason_codes?.length ? d.reason_codes : undefined };
    case "fault":
      return { tone: "warn", title: `${who} ${d.tool ?? "tool"}: ${d.code}`,
        detail: d.final ? "final attempt failed; task stops" : d.retry_blocked ? "retry blocked: budget cannot pay for it" : d.retry ? "one counted retry, charged to the budget" : undefined,
        codes: d.reason_codes };
    case "action": {
      const applied = d.outcome === "APPLIED";
      return { tone: applied ? "accent" : "bad", title: `case_action ${d.action}: ${String(d.outcome).toLowerCase().replace("_", " ")}`,
        detail: applied && d.expires_at ? `expires ${clock(d.expires_at)} (15 min after apply)` : applied ? `case v${d.version_before} → v${d.version_after}` : undefined,
        codes: d.code ? [d.code] : undefined };
    }
    case "complete":
      return { tone: d.verdict === "ESCALATED" ? "good" : d.verdict === "WITHHELD" || d.verdict === "FAILED" ? "bad" : "warn",
        title: `Mission ${String(d.status).toLowerCase()} · verdict ${String(d.verdict).toLowerCase().replace(/_/g, " ")}`,
        detail: `k = ${d.k ?? 0}${d.conflicts?.length ? ` · conflicts ${d.conflicts.join(", ")}` : ""} · ${d.budget?.case_calls}/${d.budget?.case_cap} calls` };
    default:
      return { tone: "bad", title: "Stream time limit reached" };
  }
}

function ExecutionLog({ events, phase, missionId, complete }: {
  events: LiveEvent[]; phase: Phase; missionId: string | null; complete: CompleteData | null;
}) {
  const end = useRef<HTMLLIElement | null>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [events.length]);
  const usage = useMemo(() => {
    const calls: Record<string, number> = {};
    for (const e of events) {
      const d = e.data as Record<string, any>;
      const charged = (e.event === "tool_call" && d.phase === "authorized") || (e.event === "fault" && d.retry && !d.final);
      if (charged && d.role && d.role !== "supervisor") calls[d.role] = (calls[d.role] ?? 0) + 1;
    }
    return calls;
  }, [events]);
  const caseCalls = complete?.budget.case_calls ?? Object.values(usage).reduce((a, b) => a + b, 0);

  return (
    <Panel title="Execution log and step stream"
      subtitle={missionId ? `Mission ${missionId} · live from the audit ledger` : "Events appear here as the gateway records them."}
      actions={phase === "streaming" ? <span className="flex items-center gap-1.5 text-xs text-muted"><span className="h-2 w-2 animate-pulse rounded-full bg-accent" />streaming</span> : undefined}>
      <div className="mb-3 flex flex-wrap gap-2 text-xs">
        {ROLE_ORDER.map((r) => <Chip key={r}>{ROLE_LABEL[r]} {usage[r] ?? 0}/3</Chip>)}
        <Chip tone="accent">case {caseCalls}/8</Chip>
      </div>
      {events.length === 0 ? (
        <p className="rounded-lg border border-dashed border-line p-6 text-center text-sm text-muted">
          {phase === "submitting" ? "Submitting the mission..." : "Run an investigation to see the signed grant, each tool call, denials, retries and actions stream in."}
        </p>
      ) : (
        <ol className="max-h-[32rem] space-y-1.5 overflow-y-auto pr-1" aria-live="polite">
          {events.map((e) => {
            const v = describe(e);
            return (
              <li key={`${e.id}-${e.event}`} className="flex gap-2 rounded-lg border border-line px-2.5 py-1.5">
                <span className={`mt-0.5 ${TONE_TEXT[v.tone]}`}><Icon name={TONE_ICON[v.tone]} className="h-3.5 w-3.5" /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className="font-mono text-[11px] text-muted">{e.event}</span>
                    <span className="text-sm font-medium">{v.title}</span>
                  </div>
                  {v.detail && <p className="text-xs text-muted">{v.detail}</p>}
                  {v.codes && v.codes.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{v.codes.map((c) => <CodeChip key={c} code={c} />)}</div>}
                </div>
              </li>
            );
          })}
          <li ref={end} aria-hidden className="h-0" />
        </ol>
      )}
    </Panel>
  );
}
