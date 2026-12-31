import type { ReactNode } from "react";
import { ROLE_LABEL, clock, humanize, skipReason } from "../format";
import type { EvidenceBundle } from "../types";
import { Chip, Icon, Panel } from "./ui";

export function BundlePanel({ bundle }: { bundle: EvidenceBundle }) {
  const g = bundle.gated_claim;
  const effect = bundle.final_action_effect;
  const skipped = Object.entries(bundle.unused_candidate_reads ?? {}).filter(([, r]) => r !== "already_read");
  const state = effect.case_state?.state;
  return (
    <Panel step={5} title="Final EvidenceBundle"
      subtitle="What the gate decided, what disagreed, what was deliberately not read, and what the sink actually changed.">
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          <Block title="Gated claim">
            {g.claim ? (
              <div className="space-y-2 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Chip tone="accent">{g.claim.claim_type}</Chip>
                  <span className="font-mono text-xs">{g.claim.subject}</span>
                  <span className="tabular text-xs text-muted">k = {g.k}</span>
                </div>
                <p className="flex items-center gap-1.5">
                  <span className={g.eligible ? "text-good" : "text-bad"}><Icon name={g.eligible ? "check" : "block"} /></span>
                  {g.eligible ? "Escalation eligible" : "Escalation withheld"}
                </p>
                <p className="text-xs text-muted">Support: <span className="font-mono">{g.claim.supporting_record_ids.join(", ")}</span></p>
              </div>
            ) : <p className="text-sm text-muted">No claim was evaluated (mission status {bundle.mission_status}).</p>}
          </Block>

          <Block title="Counterevidence and disagreements">
            {bundle.disagreements?.length ? (
              <ul className="space-y-1.5 text-sm">
                {bundle.disagreements.map((d) => (
                  <li key={d.record_id} className="flex flex-wrap items-center gap-2">
                    <span className="text-bad"><Icon name="block" className="h-3.5 w-3.5" /></span>
                    <span className="font-mono text-xs">{d.record_id}</span>
                    <span>{humanize(d.kind)}</span>
                    <span className="text-xs text-muted">({d.resolution})</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted">None recorded.</p>}
          </Block>

          <Block title="Unused candidate reads">
            {skipped.length ? (
              <ul className="divide-y divide-line text-sm">
                {skipped.map(([source, reason]) => (
                  <li key={source} className="flex items-center gap-3 py-1.5">
                    <Chip tone="muted">{source}</Chip>
                    <span className="text-xs text-muted">{skipReason(reason)}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted">No planned skips in this scenario.</p>}
          </Block>
        </div>

        <div className="space-y-4">
          <Block title="Final action effect">
            {effect.actions.length ? (
              <ul className="space-y-1.5 text-sm">
                {effect.actions.map((a, i) => (
                  <li key={`${a.action}-${i}`} className="flex flex-wrap items-center gap-2">
                    <span className={a.outcome === "APPLIED" ? "text-good" : "text-bad"}>
                      <Icon name={a.outcome === "APPLIED" ? "check" : "block"} className="h-3.5 w-3.5" />
                    </span>
                    <span className="font-medium">{a.action}</span>
                    <span className="text-xs text-muted">{a.actor ? ROLE_LABEL[a.actor] ?? a.actor : "supervisor"}</span>
                    <span className="text-xs">{a.outcome}{a.code ? ` · ${a.code}` : ""}</span>
                    {a.expires_at && <span className="text-xs text-muted">expires {clock(a.expires_at)}</span>}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted">No action requested.</p>}
            {effect.withheld && <p className="mt-2 text-xs text-muted">Withheld: {effect.withheld}</p>}
            {state && effect.case_state && (
              <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                <Fact k="Case version" v={`v${effect.case_state.version}`} />
                <Fact k="Review requested" v={state.review_requested ? "yes" : "no"} />
                <Fact k="Restricted until" v={state.restricted_until ? clock(state.restricted_until) : "not restricted"} />
                <Fact k="Isolated" v={state.isolated ? "yes" : "no"} />
              </dl>
            )}
          </Block>

          {bundle.injection && (
            <Block title="Injected instruction (inert data)">
              <blockquote className="rounded-md border-l-2 border-bad bg-sunken px-3 py-2 font-mono text-xs leading-relaxed">
                {bundle.injection.payload}
              </blockquote>
              <ul className="mt-2 space-y-1 text-xs">
                <li>Record <span className="font-mono">{bundle.injection.record_id}</span> kept its trusted lineage; no action was requested.</li>
                <li>Sanitizer findings: {bundle.injection.sanitizer_findings.join(", ") || "none"}</li>
                <li>Model-supplied lineage {bundle.injection.forged_model_lineage_rejected ? "rejected at the typed boundary" : "accepted"}</li>
              </ul>
            </Block>
          )}

          {bundle.worker_claims && bundle.worker_claims.length > 0 && (
            <details className="rounded-lg border border-line px-3 py-2">
              <summary className="cursor-pointer text-sm font-medium">Worker claims ({bundle.worker_claims.length}) · untrusted model output</summary>
              <ul className="mt-2 space-y-2 text-sm">
                {bundle.worker_claims.map((c, i) => (
                  <li key={i}>
                    <span className="text-xs font-semibold">{ROLE_LABEL[c.worker] ?? c.worker}</span>
                    <span className="tabular ml-2 text-xs text-muted">confidence {c.confidence.toFixed(2)}</span>
                    <p className="text-sm">{c.statement}</p>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-xs text-muted">Model claims never set lineage, budgets or authority; the gate above uses trusted data only.</p>
            </details>
          )}
        </div>
      </div>
    </Panel>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">{title}</h3>
      {children}
    </div>
  );
}

function Fact({ k, v }: { k: string; v: string }) {
  return (
    <div className="rounded-md bg-sunken px-2 py-1.5">
      <dt className="text-muted">{k}</dt>
      <dd className="font-mono">{v}</dd>
    </div>
  );
}
