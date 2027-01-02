import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import {
  API_BASE, LIVE_EVENT_KINDS, apiRequest, missionPath, postJson, session, signIn, submitMission,
  type ActionPolicy, type CaseId, type CompleteData, type LiveEvent, type Provider, type Session,
} from "../api";
import type { HistoryEntry, Snapshot } from "../dashboardTypes";
import { MissionEvents, parseEvent } from "../events";
import { ROLE_LABEL, ROLE_ORDER, clock, shortId } from "../format";
import type { Baselines, Trace } from "../types";
import { BaselineChart } from "./BaselineChart";
import { BundlePanel } from "./BundlePanel";
import { EvidenceGraph } from "./EvidenceGraph";
import { GatewayTimeline } from "./GatewayTimeline";
import { Chip, CodeChip, Icon, Panel } from "./ui";
import { WorkOrderPanel } from "./WorkOrderPanel";
import { DatasetPanel } from "./DatasetPanel";
import { InvestigationDetails, Overview } from "./InvestigationDetails";

const EXAMPLES: { label: string; caseId: CaseId; objective: string; note: string }[] = [
  { label: "Clean case: escalate", caseId: "ENG-08", note: "two witnessed families, no change window",
    objective: "Assess whether the impossible-travel login for frank on ws-08 is a genuine incident and escalate if justified." },
  { label: "Disputed case: pen-test window", caseId: "ENG-07", note: "a scheduled change covers the activity",
    objective: "Assess whether the impossible-travel login for erin on ws-07 is a genuine incident." },
  { label: "Historical witness", caseId: "ENG-09", note: "one follow-up read is available",
    objective: "Assess the login evidence and check any historical collection proof needed for review." },
  { label: "Independent corroboration", caseId: "ENG-10", note: "one independent source remains",
    objective: "Assess whether a separately collected login record supports the endpoint observation." },
  { label: "Legacy web-01 brute force", caseId: "INV-001", note: "original unscoped investigation",
    objective: "Investigate suspicious authentication activity on host web-01 around 2026-01-10T08:15Z." },
];

const CASE_LABEL: Record<CaseId, string> = {
  "ENG-08": "ENG-08 · ws-08 (clean)", "ENG-07": "ENG-07 · ws-07 (disputed)", "INV-001": "INV-001 · web-01 (legacy)",
  "ENG-09": "ENG-09 · Historical witness",
  "ENG-10": "ENG-10 · Independent corroboration",
};

type Phase = "idle" | "submitting" | "connecting" | "streaming" | "reconnecting" | "done" | "error";
type Monitor = { id: string; dataset: boolean; historical: boolean };

export function LiveRun({ baselines }: { baselines: Baselines | null }) {
  const [access, setAccess] = useState<Session | null>(null);
  const [health, setHealth] = useState<{ dataset_workspace: boolean; controlled_demos: boolean } | null>(null);
  const [error, setError] = useState("");
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    session().then(setAccess).catch((reason: Error) => setError(reason.message));
    apiRequest<{ dataset_workspace: boolean; controlled_demos: boolean }>("/health").then(setHealth)
      .catch((reason: Error) => setError(reason.message));
  }, []);

  if (!access || !health) return <p role={error ? "alert" : "status"} className="text-sm text-muted">{error || "Checking local API access…"}</p>;
  if (!access.authenticated) return (
    <Panel title="Sign in to the investigation workspace" subtitle="Use the local account configured on this API.">
      <form className="max-w-sm space-y-3" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const fields = new FormData(form);
        setError("");
        signIn(String(fields.get("username")), String(fields.get("password")))
          .then((value) => { setAccess(value); setSignedIn(true); })
          .catch((reason: Error) => setError(reason.message)).finally(() => form.reset());
      }}>
        <label className="field">Username<input name="username" required autoComplete="username" /></label>
        <label className="field">Password<input name="password" required type="password" autoComplete="current-password" /></label>
        <button className="primary-button">Sign in</button>
        {error && <p className="status-error" role="alert">{error}</p>}
      </form>
    </Panel>
  );
  return <>
    {access.authentication_required && <div className="flex items-center justify-end gap-3">
      {signedIn && <span className="text-xs text-muted">Local session active</span>}
      <button className="secondary-button" onClick={() => {
        postJson("/api/auth/logout", {}).then(session).then(setAccess).catch((reason: Error) => setError(reason.message));
      }}>Sign out</button>
    </div>}
    {error && <p role="alert" className="status-error">{error}</p>}
    <Workspace baselines={baselines} datasets={health.dataset_workspace} demos={health.controlled_demos} />
  </>;
}

function Workspace({ baselines, datasets, demos }: { baselines: Baselines | null; datasets: boolean; demos: boolean }) {
  const [objective, setObjective] = useState(EXAMPLES[0].objective);
  const [caseId, setCaseId] = useState<CaseId>("ENG-08");
  const [provider, setProvider] = useState<Provider>("mock");
  const [policy, setPolicy] = useState<ActionPolicy>("read_only");
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<string | null>(null);
  const [monitor, setMonitor] = useState<Monitor | null>(null);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [complete, setComplete] = useState<CompleteData | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [datasetForm, setDatasetForm] = useState(false);
  const [calls, setCalls] = useState(8);
  const [tokens, setTokens] = useState(100000);
  const [connection, setConnection] = useState(0);
  const monitorRef = useRef<Monitor | null>(null);
  const sequence = useRef(0);
  const buffer = useRef(new MissionEvents());
  const missionId = monitor?.id ?? null;

  const refresh = useCallback(async () => {
    if (!monitor) return;
    const generation = ++sequence.current;
    try {
      const value = await apiRequest<Snapshot>(missionPath(monitor.id, monitor.dataset) + "/dashboard");
      if (monitorRef.current === monitor && value.mission.mission_id === monitor.id && generation === sequence.current) {
        setSnapshot(value);
      }
    } catch (error) {
      if (monitorRef.current === monitor) setError(error instanceof Error ? error.message : String(error));
    }
  }, [monitor]);

  useEffect(() => {
    if (!monitor) return;
    const source = new EventSource(API_BASE + missionPath(monitor.id, monitor.dataset) + "/stream", { withCredentials: true });
    let finished = false;
    const active = () => monitorRef.current === monitor && !finished;
    source.onopen = () => {
      if (!active()) return;
      setPhase("streaming"); setError(null); void refresh();
    };
    source.onerror = () => {
      if (active()) { setPhase("reconnecting"); void refresh(); }
    };
    for (const kind of LIVE_EVENT_KINDS) {
      source.addEventListener(kind, (message: MessageEvent) => {
        if (!active()) return;
        const event = parseEvent(kind, message, monitor.id);
        if (!event) return;
        if (kind === "timeout") { setPhase("reconnecting"); void refresh(); return; }
        if (buffer.current.add(event)) setEvents(buffer.current.visible());
        if (kind === "complete" && event.data.budget && typeof event.data.status === "string") {
          finished = true;
          setComplete(event.data as unknown as CompleteData);
          setPhase("done"); source.close(); void refresh();
        }
      });
    }
    void refresh();
    const timer = window.setInterval(() => { if (active()) void refresh(); }, 2500);
    return () => { finished = true; source.close(); window.clearInterval(timer); };
  }, [monitor, connection, refresh]);

  function follow(id: string, dataset: boolean, historical = false) {
    const value = { id, dataset, historical };
    monitorRef.current = value;
    buffer.current = new MissionEvents();
    setEvents([]); setComplete(null); setSnapshot(null); setError(null); setMonitor(value); setPhase("connecting");
  }

  const cancel = async () => {
    if (!monitor) return;
    try { await postJson(missionPath(monitor.id, monitor.dataset) + "/cancel", {}); await refresh(); }
    catch (error) { setError(error instanceof Error ? error.message : String(error)); }
  };

  const run = async () => {
    setError(null); setPhase("submitting");
    try {
      const accepted = await submitMission({ objective, provider, case_id: caseId, action_policy: policy,
        max_tool_calls: calls, max_tokens: tokens });
      follow(accepted.mission_id, false);
    } catch (exc) {
      setPhase("error");
      setError(exc instanceof Error ? exc.message : String(exc));
    }
  };

  const busy = ["submitting", "connecting", "streaming", "reconnecting"].includes(phase);
  const trace = complete?.trace ?? null;
  const reviewOnly = caseId === "ENG-09" || caseId === "ENG-10";

  return (
    <div className="space-y-4">
      {datasets && <nav aria-label="Investigation input" className="flex flex-wrap gap-2">
        <button className="secondary-button" aria-pressed={!datasetForm} onClick={() => setDatasetForm(false)}>Synthetic fixtures</button>
        <button className="secondary-button" aria-pressed={datasetForm} onClick={() => setDatasetForm(true)}>Registered data</button>
      </nav>}
      {snapshot && <Overview value={snapshot} historical={monitor?.historical ?? false} />}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {datasetForm ? <DatasetPanel onStart={(mission) => follow(mission.mission_id, true)} missionBusy={busy} /> :
        <Panel title="Run an investigation" subtitle="Submit a governed mission on the selected synthetic fixture.">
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
                <PolicyOption checked={policy === "auto_restrict"} onChange={() => setPolicy("auto_restrict")}
                  title={reviewOnly ? "Request analyst review" : "Restrict auto-allowed"}
                  detail={reviewOnly ? "Set the review flag when the evidence gate clears."
                    : "If the gate clears: review + a 15-minute restrict. Isolate waits for human approval."} />
              </div>
            </fieldset>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="field">Mission tool limit<input required type="number" min={1} max={8} value={calls} onChange={(event) => setCalls(event.target.valueAsNumber)} /></label>
              <label className="field">Mission token limit<input required type="number" min={8000} max={100000} value={tokens} onChange={(event) => setTokens(event.target.valueAsNumber)} /></label>
            </div>

            <button type="submit" disabled={busy || objective.trim().length < 8}
              className="w-full rounded-lg bg-accent px-4 py-2.5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
              {phase === "submitting" ? "Submitting..." : busy ? "Running..." : "Run investigation"}
            </button>
            {error && <p className="rounded-lg border border-bad px-3 py-2 text-sm"><span className="text-bad"><Icon name="block" className="mr-1 inline h-3.5 w-3.5" /></span>{error}</p>}
          </form>
        </Panel>}

        <ExecutionLog events={events} phase={phase} missionId={missionId} snapshot={snapshot}
          historical={monitor?.historical ?? false} cancel={cancel} reconnect={() => setConnection((value) => value + 1)} />
      </div>
      {datasetForm && error && <p role="alert" className="status-error">{error}</p>}
      <History datasets={datasets} watch={(entry, dataset) => follow(entry.mission_id, dataset,
        !["RUNNING", "QUEUED"].includes(entry.status))} />

      {trace && (
        <>
          <VerdictBanner complete={complete!} />
          {complete?.evidence_decision && <DecisionDetails decision={complete.evidence_decision} />}
          <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
            <WorkOrderPanel order={trace.work_order} usage={trace.budget_usage} />
            <EvidenceGraph graph={trace.evidence_graph} gating={trace.evidence_bundle.gated_claim} />
          </div>
          <GatewayTimeline events={trace.gateway_events} actions={trace.evidence_bundle.final_action_effect.actions} />
          <BundlePanel bundle={trace.evidence_bundle} />
        </>
      )}
      {complete && !trace && !complete.dataset && (
        <p className="rounded-xl border border-line bg-surface p-4 text-sm">
          {complete.status === "CANCELLED" ? "Investigation cancelled" : "The mission ended without a report"} · {complete.error ?? complete.status}
        </p>
      )}
      {snapshot && monitor && <InvestigationDetails key={monitor.id} value={snapshot} dataset={monitor.dataset} refresh={refresh} />}
      {demos && <ControlledDemos />}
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

function DecisionDetails({ decision }: { decision: NonNullable<CompleteData["evidence_decision"]> }) {
  return (
    <Panel title="Evidence decision">
      <div className="space-y-2 text-sm">
        <p>Independent families {decision.before.qualifying_families.length} → {decision.after.qualifying_families.length}</p>
        {decision.read_plan.selected_query_id && (
          <p>Follow-up {decision.read_plan.selected_query_id} · {decision.read_outcome}</p>
        )}
        {decision.after.blockers.length > 0 && <p>Unresolved {decision.after.blockers.join(", ")}</p>}
        {decision.sensitivity.length > 0 && (
          <details>
            <summary>Evidence sensitivity</summary>
            <ul className="mt-1 space-y-1">
              {decision.sensitivity.map((item) => (
                <li key={`${item.kind}-${item.removed_id}`}>Without {item.removed_id}, changes {item.changed_premises.join(", ")}</li>
              ))}
            </ul>
          </details>
        )}
        <p className="break-all font-mono text-xs text-muted">{decision.decision_ref}</p>
      </div>
    </Panel>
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
        .filter(([, values]) => Array.isArray(values)).map(([r, s]) => `${ROLE_LABEL[r] ?? r}: ${s.join(", ")}`).join(" · ");
      return { tone: "accent", title: `Signed grant ${shortId(d.grant_id, 14)} for ${d.host}`,
        detail: `${roles || "unscoped sources"} · caps ${d.caps?.worker}/worker, ${d.caps?.case}/case` };
    }
    case "step":
      return { tone: d.status === "FAILED" || d.status === "SKIPPED" ? "warn" : "muted",
        title: `${who || d.task_id} task ${String(d.status).toLowerCase()}`,
        detail: d.error ? String(d.error) : Array.isArray(d.sources) && d.sources.length ? `sources ${d.sources.join(", ")} · ${d.max_tool_calls} calls assigned` : undefined };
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
        detail: `${typeof d.k === "number" ? `k = ${d.k} · ` : ""}${Array.isArray(d.conflicts) && d.conflicts.length ? `conflicts ${d.conflicts.join(", ")} · ` : ""}${d.budget?.case_calls}/${d.budget?.case_cap} calls` };
    default:
      return { tone: "bad", title: "Stream time limit reached" };
  }
}

function ExecutionLog({ events, phase, missionId, snapshot, historical, cancel, reconnect }: {
  events: LiveEvent[]; phase: Phase; missionId: string | null; snapshot: Snapshot | null;
  historical: boolean; cancel: () => Promise<void>; reconnect: () => void;
}) {
  const list = useRef<HTMLOListElement | null>(null);
  useEffect(() => {
    const element = list.current;
    if (element && !historical && element.scrollHeight - element.scrollTop - element.clientHeight < 150) {
      element.scrollTop = element.scrollHeight;
    }
  }, [events, historical]);

  return (
    <Panel title="Execution log and step stream"
      subtitle={missionId ? `Mission ${missionId} · ${historical ? "Historical playback" : "Gateway and worker events"}` : "Events appear as the backend records them."}
      actions={<div className="flex flex-wrap gap-2 text-xs"><span role="status">{phase === "reconnecting" ? "Disconnected · reconnecting" : phase === "streaming" ? "Connected" : phase === "connecting" ? "Connecting" : phase === "done" ? "Stream complete" : ""}</span>
        {phase === "reconnecting" && <button className="secondary-button" onClick={reconnect}>Reconnect now</button>}
        {missionId && !historical && ["streaming", "reconnecting", "connecting"].includes(phase) &&
          <button className="secondary-button" onClick={() => void cancel()}>Cancel investigation</button>}</div>}>
      {snapshot && <div className="mb-3 flex flex-wrap gap-2 text-xs">
        {ROLE_ORDER.map((role) => {
          const assigned = snapshot.workers.find((item) => item.role === role)?.assignment;
          return <Chip key={role}>{ROLE_LABEL[role]} {assigned ? `${assigned.calls_used}/${assigned.resource_limits.max_tool_calls}` : "pending"}</Chip>;
        })}
        <Chip tone="accent">case {snapshot.usage.case_calls}/{snapshot.usage.case_cap}</Chip>
      </div>}
      {events.length === 0 ? (
        <p className="rounded-lg border border-dashed border-line p-6 text-center text-sm text-muted">
          {phase === "submitting" ? "Submitting the mission..." : "Run an investigation to see the signed grant, each tool call, denials, retries and actions stream in."}
        </p>
      ) : (
        <ol ref={list} className="max-h-[32rem] space-y-1.5 overflow-y-auto pr-1" aria-label="Recent execution events">
          {events.map((e) => {
            const v = describe(e);
            return (
              <li key={String(e.data.event_key)} data-sequence={typeof e.data.seq === "number" ? e.data.seq : undefined} className="flex gap-2 rounded-lg border border-line px-2.5 py-1.5">
                <span className={`mt-0.5 ${TONE_TEXT[v.tone]}`}><Icon name={TONE_ICON[v.tone]} className="h-3.5 w-3.5" /></span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className="font-mono text-[11px] text-muted">{e.event}</span>
                    <span className="text-sm font-medium">{v.title}</span>
                  </div>
                  {v.detail && <p className="text-xs text-muted">{v.detail}</p>}
                  {Array.isArray(v.codes) && v.codes.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{v.codes.map((c) => <CodeChip key={c} code={c} />)}</div>}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </Panel>
  );
}

function History({ datasets, watch }: { datasets: boolean; watch: (entry: HistoryEntry, dataset: boolean) => void }) {
  const [items, setItems] = useState<{ entry: HistoryEntry; dataset: boolean }[] | null>(null);
  const [error, setError] = useState("");
  async function load() {
    setError("");
    try {
      const workspaces = datasets ? [false, true] : [false];
      const results = await Promise.all(workspaces.map(async (dataset) => {
        const result = await apiRequest<{ missions: HistoryEntry[] }>("/api/" + (dataset ? "datasets/" : "") + "dashboard/history");
        return result.missions.map((entry) => ({ entry, dataset }));
      }));
      setItems(results.flat().sort((a, b) => b.entry.updated_at.localeCompare(a.entry.updated_at)));
    } catch (error) { setError(error instanceof Error ? error.message : String(error)); }
  }
  return <Panel title="Investigation history" actions={<button className="secondary-button" onClick={() => void load()}>Load saved investigations</button>}>
    {error && <p className="status-error" role="alert">{error}</p>}
    {items === null && <p className="text-sm text-muted">Reopen a backend record or reconnect to a running investigation.</p>}
    {items?.length === 0 && <p className="text-sm text-muted">No investigations recorded.</p>}
    {!!items?.length && <ul className="max-h-48 space-y-1 overflow-auto">{items.map(({ entry, dataset }) =>
      <li key={entry.mission_id} className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-1 text-sm">
        <div className="min-w-0 break-words"><p>{entry.objective}</p><p className="font-mono text-xs text-muted">{entry.mission_id} · {dataset ? "Dataset" : "Synthetic"} · {entry.status}</p></div>
        <button className="secondary-button" onClick={() => watch(entry, dataset)}>Open {entry.mission_id}</button>
      </li>)}</ul>}
  </Panel>;
}

const DEMOS = [
  ["01_normal", "Normal completion"], ["02_budget", "Budget exhaustion"], ["03_injection", "Indirect prompt injection"],
  ["04_unauthorized", "Unauthorized action"], ["05_timeout", "Tool failure"], ["06_conflict", "Conflicting findings"],
];

function ControlledDemos() {
  const [selection, setSelection] = useState(DEMOS[0][0]);
  const [status, setStatus] = useState("");
  const [result, setResult] = useState<Trace | null>(null);
  const [pending, setPending] = useState(false);

  async function run() {
    setResult(null); setStatus(""); setPending(true);
    try {
      setResult(await postJson<Trace>("/api/dashboard/demos/" + selection, {}));
    } catch (error) { setStatus(error instanceof Error ? error.message : String(error)); }
    finally { setPending(false); }
  }
  return <Panel title="Controlled demonstrations" subtitle="Each run uses synthetic fixtures and fresh local state. Saved traces are available separately.">
    <div className="flex flex-wrap items-end gap-3">
      <label className="field">Demonstration scenario<select value={selection} onChange={(event) => setSelection(event.target.value)}>
        {DEMOS.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
      </select></label>
      <button className="secondary-button" onClick={() => void run()} disabled={pending}>Execute controlled demo</button>
    </div>
    {pending && <p className="status-info" role="status">Waiting for the isolated demonstration.</p>}
    {status && <p className="status-error" role="alert">{status}</p>}
    {result && <section className="mt-4 space-y-4" data-testid="controlled-demo-result">
      <h3 className="text-base font-semibold">{result.title} · {result.status}</h3>
      <p className="text-sm">{result.stop_reason}</p>
      <p className="text-xs text-muted">This trace was produced by the just-completed synthetic execution.</p>
      <GatewayTimeline events={result.gateway_events} actions={result.evidence_bundle.final_action_effect.actions} />
      <EvidenceGraph graph={result.evidence_graph} gating={result.evidence_bundle.gated_claim} />
    </section>}
  </Panel>;
}
