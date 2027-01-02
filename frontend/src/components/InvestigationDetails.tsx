import { useEffect, useRef, useState } from "react";
import { API_BASE, apiRequest, missionPath, postJson } from "../api";
import type { AuditPage, ClaimRow, Observation, Snapshot } from "../dashboardTypes";
import { ROLE_LABEL, clock } from "../format";
import { Chip, Panel } from "./ui";

export function Overview({ value, historical }: { value: Snapshot; historical: boolean }) {
  const { mission, usage, runtime } = value;
  const metrics = [
    ["Tool calls", usage.case_calls + " / " + usage.case_cap],
    ["Charged tokens", (mission.budgets.tokens_used ?? "Unavailable") + " / " + (mission.budgets.tokens_limit ?? "—")],
    ["Evidence", String(mission.evidence_count)],
    ["Unresolved conflicts", String(value.conflicts.filter((item) => item.preserved_as_unresolved).length)],
    ["Pending approvals", String(value.approvals.filter((item) => item.state === "PENDING").length)],
    ["Elapsed", value.elapsed_seconds.toFixed(1) + " s"],
  ];
  return (
    <Panel title="Investigation overview" actions={<Chip>{mission.status}</Chip>}
      subtitle={(historical ? "Historical playback" : "Live session") + " · " +
        (value.mode === "dataset" ? "Registered dataset" : "Synthetic fixtures") + " · " +
        (mission.provider === "ollama" ? "Local Ollama" : mission.provider === "mock" ? "Deterministic mock" : "Provider pending")}>
      <p className="font-mono text-xs text-muted">{mission.mission_id}{value.case_id ? " · " + value.case_id : ""}</p>
      <p className="mt-2 text-base font-semibold">{mission.objective}</p>
      <dl className="my-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3 lg:grid-cols-6">
        {metrics.map(([name, reading]) => <div key={name} className="min-w-0 bg-surface p-3"><dt className="text-xs text-muted">{name}</dt>
          <dd className="tabular mt-1 break-words text-lg font-semibold">{reading}</dd></div>)}
      </dl>
      <div aria-label="Governed execution stages" className="flex flex-wrap items-center gap-2 text-xs">
        <Chip>Supervisor {value.supervisor}</Chip><span aria-hidden>→</span>
        <Chip>Grant {value.grant_signature}</Chip><span aria-hidden>→</span>
        <Chip>{value.workers.length ? value.workers.length + " scheduled tasks" : "Awaiting assignments"}</Chip><span aria-hidden>→</span>
        <Chip>{value.receipts.length} gateway receipts</Chip><span aria-hidden>→</span>
        <Chip>{value.decision ? "Evidence policy evaluated" : "Evidence policy pending"}</Chip><span aria-hidden>→</span>
        <Chip>{value.conclusion ? "Report recorded" : "Report pending"}</Chip>
      </div>
      <p className="mt-3 text-xs text-muted">Provider-reported tokens {value.inference.reported_tokens ?? "unavailable"} · worker mode {runtime.configured_worker_mode} · grant deadline {value.deadline}</p>
      {value.failure && <p className="status-error" role="alert">{value.failure}</p>}
    </Panel>
  );
}

function WorkerDetails({ value }: { value: Snapshot }) {
  return (
    <Panel title="Work orders and runtime" subtitle="Signed assignment limits and observations from the worker broker.">
      <div className="grid gap-3 lg:grid-cols-3">
        {value.workers.map((row) => {
          const a = row.assignment;
          const sample = value.runtime.observations.filter((item) => item.worker_id === a?.worker_id).slice(-1)[0];
          return <details key={row.task_id} className="min-w-0 rounded-lg border border-line p-3">
            <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 text-sm font-medium">
              <span>{ROLE_LABEL[row.role] ?? row.role}</span><Chip>{row.status}</Chip>
            </summary>
            <p className="mt-2 text-xs text-muted">{row.task_id}</p>
            {a ? <dl className="definition-grid mt-3">
              <dt>Assignment</dt><dd>{a.assignment_id}</dd>
              <dt>Worker</dt><dd>{a.worker_id}</dd>
              <dt>Supervisor</dt><dd>{value.supervisor}</dd>
              <dt>Goal</dt><dd>{a.task_objective}</dd>
              <dt>Success criteria</dt><dd>{a.success_criteria.join(" · ")}</dd>
              <dt>Signed scope</dt><dd>{a.permission_class} · {a.permitted_tools.join(", ")}</dd>
              <dt>Forbidden actions</dt><dd>{a.forbidden_actions.join(", ")}</dd>
              <dt>Limits</dt><dd>{a.calls_used}/{a.resource_limits.max_tool_calls} calls · {a.resource_limits.max_tokens} tokens · {a.resource_limits.max_wall_clock_seconds} s</dd>
              <dt>Expiration</dt><dd>{a.expires_at}</dd>
              <dt>Verification</dt><dd>Signature {a.signature_status} · {a.revoked ? "Revoked" : a.expired ? "Expired" : a.current ? "Current authority" : "Inactive authority"}</dd>
              <dt>Stop conditions</dt><dd>{a.stopping_conditions.map((condition) => condition.description).join(" · ")}</dd>
              <dt>Kernel controls</dt><dd>{sample ? "Filesystem and network restrictions confirmed by broker handshake · Landlock ABI " + sample.landlock_abi : "No enforcement observation recorded"}</dd>
              <dt>Configured process caps</dt><dd>{value.runtime.cpu_limit_seconds ?? "—"} s CPU · {value.runtime.address_space_limit_mib ?? "—"} MiB address space</dd>
              <dt>Last process sample</dt><dd>{sample?.state ?? "Unavailable"} · {sample?.cpu_ms == null ? "CPU unavailable" : sample.cpu_ms + " ms CPU"} · {sample?.resident_bytes == null ? "RSS unavailable" : (sample.resident_bytes / 1048576).toFixed(1) + " MiB RSS"}</dd>
            </dl> : <p className="mt-2 text-sm text-muted">No signed assignment issued.</p>}
            {row.report && <p className="mt-2 text-sm">{row.report.summary}</p>}
            {row.stop_reason && <p className="mt-2 break-words text-sm text-bad">{row.stop_reason}</p>}
          </details>;
        })}
        {!value.workers.length && <p className="text-sm text-muted">Worker tasks have yet to be recorded.</p>}
      </div>
    </Panel>
  );
}

function EvidenceLinks({ ids, name, select }: { ids: string[]; name: string; select: (id: string) => void }) {
  return <div><span className="text-xs font-semibold text-muted">{name}</span>
    <div className="mt-1 flex flex-wrap gap-1.5">
      {ids.map((id) => <button key={id} className="evidence-link" onClick={() => select(id)}>{id}</button>)}
      {!ids.length && <span className="text-sm text-muted">None recorded</span>}
    </div></div>;
}

function Provenance({ selected }: { selected: Observation | null }) {
  if (!selected) return <p className="text-sm text-muted">Select an observation to inspect its provenance.</p>;
  return <dl className="definition-grid" aria-label="Observation provenance">
    <dt>Evidence</dt><dd>{selected.evidence_id}</dd>
    <dt>Integrity</dt><dd>{selected.integrity}</dd>
    <dt>Worker</dt><dd>{selected.worker_id ?? "Unavailable"}</dd>
    <dt>Gateway receipt</dt><dd>{selected.receipt_id ?? "Unavailable"} · {selected.receipt_verification ?? "Unchecked"}</dd>
    <dt>Source</dt><dd>{selected.source_id ?? selected.source ?? "Unavailable"}</dd>
    <dt>Original record</dt><dd>{selected.record_id ?? selected.source_record_id ?? "Unavailable"} {selected.original_ref ?? ""}</dd>
    <dt>Family</dt><dd>{selected.family_id ?? "See evidence policy"}</dd>
    <dt>Acquisition / batch</dt><dd>{selected.acquisition_id ?? "Unavailable"} · {selected.batch_id ?? "Unavailable"}</dd>
    <dt>Event timestamp</dt><dd>{selected.event_timestamp ?? selected.timestamp ?? "Unavailable"}</dd>
    <dt>Content digest</dt><dd>{selected.normalized_digest ?? selected.content_digest ?? "Unavailable"}</dd>
    {selected.document_digest && <><dt>Document digest</dt><dd>{selected.document_digest}</dd></>}
    {selected.observation && <><dt>Observation</dt><dd>{selected.observation}</dd></>}
  </dl>;
}

function EvidencePolicy({ value }: { value: Snapshot }) {
  const [claim, setClaim] = useState<string>("");
  const [item, setItem] = useState("");
  const decision = value.decision;
  const policy = decision?.dual_evidence ?? decision?.after;
  const graph = decision?.evidence ?? decision?.input;
  const active: ClaimRow | undefined = value.claims.find((entry) => entry.claim_id === claim) ?? value.claims[0];
  const focus = value.evidence.find((entry) => entry.evidence_id === item) ?? null;
  return (
    <Panel title="Dual evidence and provenance" subtitle="Incident source families and acquisition witnesses are separate evidence paths.">
      {policy ? <div className="mb-4 grid gap-3 sm:grid-cols-2">
        <div className="evidence-box">
          <h3>Independent incident corroboration</h3>
          <p>{policy.qualifying_families.join(", ") || "No qualifying source families"}</p>
          {decision?.family_rules && <p>Registered families {decision.family_rules.map((entry) => entry.family_id).join(", ") || "unknown"}</p>}
          {decision?.before && <p>Qualifying families {decision.before.qualifying_families.length} → {policy.qualifying_families.length}</p>}
        </div>
        <div className="evidence-box">
          <h3>Historical acquisition proof</h3>
          <p>{graph?.appraisals.filter((item) => item.accepted).length ?? 0} accepted witnesses</p>
          {!!policy.pending_observations?.length && <p>{policy.pending_observations.length} observations pending acquisition verification</p>}
          <p>{policy.blockers.length ? "Unresolved · " + policy.blockers.join(", ") : "Evidence gate cleared"}</p>
        </div>
        {!!graph?.observations.length && <details className="sm:col-span-2">
          <summary>Evidence connections</summary>
          <div className="mt-2 max-h-64 overflow-auto"><table className="detail-table"><thead><tr><th>Observation</th><th>Policy stance</th><th>Source family</th><th>Verified witness</th></tr></thead>
            <tbody>{graph.observations.map((edge) => <tr key={edge.observation_id}><td>
              {value.evidence.some((entry) => entry.event_id === edge.observation_id || entry.source_record_id === edge.observation_id)
                ? <button className="evidence-link" onClick={() => setItem(value.evidence.find((entry) =>
                  entry.event_id === edge.observation_id || entry.source_record_id === edge.observation_id)?.evidence_id ?? "")}>{edge.observation_id}</button>
                : edge.observation_id}</td><td>{edge.stance}</td><td>{edge.family_id ?? "Unknown"}</td>
              <td>{graph.appraisals.filter((w) => w.binding.record_id === edge.observation_id && w.accepted)
                .map((w) => w.witness_id + " · " + w.coverage).join(", ") || "None recorded"}</td></tr>)}</tbody></table></div>
        </details>}
        <div className="sm:col-span-2">
          <h3 className="text-sm font-semibold">Source-loss and witness-loss sensitivity</h3>
          {decision?.sensitivity?.length ? <ul className="mt-1 space-y-1 text-sm">
            {decision.sensitivity.map((entry) => <li key={entry.kind + entry.removed_id}>Without {entry.kind} {entry.removed_id} · changes {entry.changed_premises.join(", ")}</li>)}
          </ul> : <p className="text-sm text-muted">No premise change reported for the evaluated losses.</p>}
          {decision?.read_plan?.selected_query_id && <p className="mt-1 text-sm">Selected acquisition {decision.read_plan.selected_query_id} · {decision.read_outcome}</p>}
          {decision?.read_plan?.candidates.map((entry) => <p className="text-xs text-muted" key={entry.query_id}>{entry.query_id} · {entry.addressed_premises.join(", ")}</p>)}
        </div>
      </div> : <p className="mb-3 text-sm text-muted">No governed evidence decision is recorded for this mission.</p>}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          {value.claims.length ? <label className="field">Claim<select value={active?.claim_id ?? ""} onChange={(event) => { setClaim(event.target.value); setItem(""); }}>
            {value.claims.map((entry) => <option key={entry.claim_id} value={entry.claim_id}>{entry.description}</option>)}
          </select></label> : <p className="text-sm text-muted">No claims are available.</p>}
          {active && <><p><Chip>{active.verification_status}</Chip> <span className="text-sm">{active.description}</span></p>
            <p className="text-xs text-muted">{active.explanation}</p>
            <EvidenceLinks name="Supporting references" ids={active.supporting_evidence_ids} select={setItem} />
            <EvidenceLinks name="Opposing references" ids={active.contradicting_evidence_ids} select={setItem} /></>}
          {value.evidence.length > 0 && <label className="field">Observation<select value={item} onChange={(event) => setItem(event.target.value)}>
            <option value="">Inspect a record</option>
            {value.evidence.map((entry) => <option key={entry.evidence_id} value={entry.evidence_id}>{entry.record_id ?? entry.source_record_id ?? entry.evidence_id}</option>)}
          </select></label>}
        </div>
        <div className="evidence-box"><h3>Claim-to-source provenance</h3><Provenance selected={focus} /></div>
      </div>
      <div className="mt-4 border-t border-line pt-3">
        <h3 className="text-sm font-semibold">Contradictions and uncertainty</h3>
        {value.conflicts.map((entry) => <div key={entry.contradiction_id} className="mt-2 text-sm">
          <Chip>{entry.preserved_as_unresolved ? "Unresolved" : "Evaluated"}</Chip> {entry.description}
          <EvidenceLinks ids={entry.evidence_ids} name="Evidence" select={setItem} />
        </div>)}
        {policy?.opposing_observations?.length ? <p className="text-sm">Policy counterevidence · {policy.opposing_observations.join(", ")}</p> : null}
        {value.correlations.map((entry) => <p key={entry.correlation_id} className="text-sm text-muted">Duplicate observations · {entry.source_record_ids.join(", ")} · {entry.explanation}</p>)}
        {value.claim_alignments.filter((entry) => entry.relationship === "DIRECT_CONTRADICTION").map((entry) =>
          <p key={entry.claim_ids.join("-")} className="text-sm">Conflicting claims · {entry.claim_ids.join(" / ")}</p>)}
        {!value.conflicts.length && !policy?.opposing_observations?.length && <p className="text-sm text-muted">No opposing observations are recorded here.</p>}
        {[...value.missing, ...value.limitations].map((line, index) => <p className="text-sm text-muted" key={index}>{line}</p>)}
      </div>
    </Panel>
  );
}

function Approvals({ value, refresh }: { value: Snapshot; refresh: () => Promise<void> }) {
  const secret = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState<{ body: string; error: boolean } | null>(null);
  const [working, setWorking] = useState(false);

  async function submit(id: string, decision: "approve" | "reject" | "execute" | "revoke") {
    const token = secret.current?.value.trim() ?? "";
    if (secret.current) secret.current.value = "";
    if (!token) { setMessage({ body: "Enter an operator credential.", error: true }); return; }
    setWorking(true); setMessage(null);
    const url = "/api/approvals/" + encodeURIComponent(id);
    try {
      const result = decision === "execute"
        ? await apiRequest<{ result: { outcome: string } }>(url + "/execute", { method: "POST", headers: { Authorization: "Bearer " + token } })
        : await postJson<{ state: string }>(url + "/decision", { decision }, token);
      setMessage({ body: "Backend recorded " + ("state" in result ? result.state : result.result.outcome), error: false });
      await refresh();
    } catch (error) { setMessage({ body: error instanceof Error ? error.message : String(error), error: true }); }
    finally { setWorking(false); }
  }

  return <Panel title="Human approvals" subtitle="Approvals apply to exact simulated case operations. Execution is a separate revalidated request.">
    {!value.approvals.length && <p className="text-sm text-muted">No approval requests for this investigation.</p>}
    {value.approvals.some(({ state }) => state === "APPROVED" || state === "PENDING") &&
      <label className="field mb-3">Operator credential<input ref={secret} type="password" autoComplete="off" /></label>}
    {message && <p role={message.error ? "alert" : "status"} className={message.error ? "status-error" : "status-info"}>{message.body}</p>}
    {value.approvals.map(({ binding: item, state, approved_by }) => <div key={item.approval_id} className="evidence-box mb-3">
      <h3>{item.action} · {item.case_id} <Chip>{state}</Chip></h3>
      <dl className="definition-grid mt-2"><dt>Approval</dt><dd>{item.approval_id}</dd><dt>Requester</dt><dd>{item.worker_id}</dd>
        <dt>Arguments digest</dt><dd>{item.arguments_digest}</dd><dt>Evidence</dt><dd>{item.decision_ref} · revision {item.evidence_revision}</dd>
        <dt>Case version</dt><dd>{item.case_version}</dd><dt>Expires</dt><dd>{item.expires_at}</dd>
        {approved_by && <><dt>Approved by</dt><dd>{approved_by}</dd></>}</dl>
      <div className="mt-2 flex flex-wrap gap-2">
        {state === "PENDING" && <>
          <button disabled={working} className="secondary-button" onClick={() => void submit(item.approval_id, "approve")}>Approve exact action</button>
          <button disabled={working} className="secondary-button" onClick={() => void submit(item.approval_id, "reject")}>Reject request</button>
        </>}
        {state === "APPROVED" && <>
          <button disabled={working} className="secondary-button" onClick={() => void submit(item.approval_id, "execute")}>Execute approved simulation</button>
          <button disabled={working} className="secondary-button" onClick={() => void submit(item.approval_id, "revoke")}>Revoke approval</button>
        </>}
      </div>
    </div>)}
  </Panel>;
}

function AuditPanel({ path, value }: { path: string; value: Snapshot }) {
  const [page, setPage] = useState<AuditPage | null>(null);
  const [worker, setWorker] = useState("");
  const [eventType, setEventType] = useState("");
  const [start, setStart] = useState(1);
  const [verification, setVerification] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setPage(null); setError("");
    const query = new URLSearchParams({ start: String(start) });
    if (worker) query.set("worker", worker);
    if (eventType.trim()) query.set("event_type", eventType.trim().toUpperCase());
    apiRequest<AuditPage>(path + "/dashboard/audit?" + query, { signal: controller.signal })
      .then(setPage).catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message); });
    return () => controller.abort();
  }, [path, start, worker, eventType, refresh]);

  async function verify() {
    setVerification("Checking ledger…"); setError("");
    try {
      const result = await apiRequest<{ chain_status: string; status: string; intake?: { status: string } }>(path + "/dashboard/verify");
      setVerification("Chain " + result.chain_status + (result.intake ? " · Dataset integrity " + result.intake.status : ""));
    } catch (reason) {
      setVerification(null); setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  return <Panel title="Audit trail and exports" subtitle="Audit verification checks this workspace’s ledger. The chain provides tamper evidence under the local trust boundary.">
    <div className="flex flex-wrap items-center gap-2">
      <button className="secondary-button" onClick={() => void verify()}>Verify audit integrity</button>
      <button className="secondary-button" onClick={() => setRefresh((number) => number + 1)}>Refresh events</button>
      {["json", "csv", "html"].map((format) => <a className="secondary-button" key={format}
        href={API_BASE + path + "/export/" + format}>Export {format.toUpperCase()}</a>)}
      {verification && <span className="text-sm" role="status">{verification}</span>}
    </div>
    <div className="my-3 grid gap-3 sm:grid-cols-2">
      <label className="field">Worker filter<select value={worker} onChange={(event) => { setWorker(event.target.value); setStart(1); }}>
        <option value="">All workers</option>
        {value.workers.flatMap(({ assignment }) => assignment ? [assignment.worker_id] : []).filter((id, index, all) => all.indexOf(id) === index)
          .map((id) => <option key={id}>{id}</option>)}
      </select></label>
      <label className="field">Event type<input value={eventType} onChange={(event) => { setEventType(event.target.value); setStart(1); }} placeholder="AUTHORIZATION_DECISION" maxLength={80} /></label>
    </div>
    {error && <p className="status-error" role="alert">{error}</p>}
    {!page && !error && <p className="text-sm text-muted">Loading audit events…</p>}
    {page && <><div className="max-h-72 overflow-auto"><table className="detail-table" aria-label="Mission audit events">
      <thead><tr><th>Sequence</th><th>Time</th><th>Event</th><th>Worker</th><th>Decision or status</th><th>Reference</th></tr></thead>
      <tbody>{page.events.map((item) => <tr key={item.event_id}><td>{item.seq}</td><td>{clock(item.at)}</td><td>{item.type}</td>
        <td>{item.worker_id ?? "—"}</td><td>{item.decision ?? item.execution_status ?? item.state ?? "—"} {item.reason_codes?.join(", ") ?? item.stop_reason ?? item.error_code ?? ""}</td>
        <td>{item.receipt_id ?? item.request_id ?? item.event_id}</td></tr>)}</tbody>
    </table></div>
      {!page.events.length && <p className="text-sm text-muted">No matching events in this page.</p>}
      <div className="mt-2 flex gap-2">
        {start > 1 && <button className="secondary-button" onClick={() => setStart(1)}>First page</button>}
        {page.next !== null && <button className="secondary-button" onClick={() => setStart(page.next ?? 1)}>Next events</button>}
      </div>
    </>}
  </Panel>;
}

export function InvestigationDetails({ value, dataset, refresh }: { value: Snapshot; dataset: boolean; refresh: () => Promise<void> }) {
  return <>
    <WorkerDetails value={value} />
    <EvidencePolicy value={value} />
    <Panel title="Gateway receipts" subtitle="Recorded executions, resource class, and measured adapter duration. Denials are visible in the execution log and audit trail.">
      <p className="mb-2 text-sm">Reads {value.usage.read_calls} · committed actions {value.usage.action_calls}</p>
      {!!value.uncertain_operations.length && <p className="status-error">Reconciliation required · {value.uncertain_operations.join(", ")}</p>}
      <div className="max-h-72 overflow-auto"><table className="detail-table"><thead><tr><th>Tool</th><th>Worker</th><th>Class</th><th>Status</th><th>Duration</th><th>Receipt</th></tr></thead>
        <tbody>{value.receipts.map((item) => <tr key={item.receipt_id}><td>{item.tool}/{item.operation}</td><td>{item.worker_id}</td>
          <td>{item.permission}</td><td>{item.status} {item.error_code}</td><td>{item.duration_ms} ms</td><td>{item.receipt_id}</td></tr>)}</tbody></table></div>
      {!value.receipts.length && <p className="text-sm text-muted">No execution receipts have been recorded.</p>}
    </Panel>
    {!dataset && <Approvals value={value} refresh={refresh} />}
    <AuditPanel path={missionPath(value.mission.mission_id, dataset)} value={value} />
  </>;
}
