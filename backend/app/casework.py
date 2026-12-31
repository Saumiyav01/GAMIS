"""Case wiring for API missions: target, source plan, evidence gate and the supervisor's action policy.

Everything here goes through the real runtime: the planner builds the signed grant's disjoint role sources, the
gate reads trusted seed lineage, and any case action is requested by the supervisor through the gateway's
``execute_action`` (ACTION grant, 15-minute expiry, human approval for isolate, version fencing).

Which claims are gated: every claim type (``login``, ``program``) that at least one trusted source on the case's
host can support. This comes from seed/adapter metadata, never from what the workers happened to read, so a run
cannot dodge a claim by not reading it. A host with no lineage-bearing source (the legacy INV-001) gates ``login``.

Escalation threshold, identical for every claim: a claim clears only with ``k >= MIN_INDEPENDENT_SOURCES`` (2)
independent sources, ``k`` being the minimum hitting set over the supporting records' dependency lineages, and no
unresolved counterevidence. The case escalates, and the supervisor may request review and the 15-minute restrict,
only when **every** gated claim clears. ``k = 1`` on any claim (one source, or several behind one shared
dependency) withholds escalation and requests no restriction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from gamis.aggregation.gating import MIN_INDEPENDENT_SOURCES, ClaimType
from gamis.aggregation.planner import (SourcePlan, catalog_from_seed, distribute_to_roles, plan_sources,
                                      with_indicator_enrichment)
from gamis.evaluation import traces
from gamis.evaluation.loader import load_all
from gamis.gateway import ActionDenied
from gamis.runtime import LocalRuntime
from gamis.schemas.separation import CASE_TOOL_CALL_CAP


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    host: str
    indicator: str
    planned: bool
    subject: str


CASES = {
    "INV-001": CaseSpec("INV-001", "web-01", "203.0.113.50", planned=False, subject="admin@web-01"),
    "ENG-07": CaseSpec("ENG-07", "ws-07", "203.0.113.61", planned=True, subject="erin@ws-07"),
    "ENG-08": CaseSpec("ENG-08", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08"),
}


def applicable_claims(host: str, events: Sequence[Mapping[str, Any]]) -> tuple[ClaimType, ...]:
    """Claim types some trusted source on `host` can support, in ``ClaimType`` order (``login`` first)."""
    catalog = catalog_from_seed(events, host=host)
    claims = tuple(t for t in ClaimType if any(t in info.supports for info in catalog.values()))
    return claims or (ClaimType.LOGIN,)


@dataclass
class CasePlan:
    spec: CaseSpec
    action_policy: str
    claims: tuple[ClaimType, ...] = (ClaimType.LOGIN,)
    plans: dict[ClaimType, SourcePlan] = field(default_factory=dict)   # planned cases: one plan per claim
    sources_by_role: dict[str, tuple[str, ...]] | None = None

    @property
    def plan(self) -> SourcePlan | None:
        """Plan for the primary claim (``claims[0]``), shown as the trace's unused candidate reads."""
        return self.plans.get(self.claims[0])


@dataclass
class Casework:
    gating: dict[str, Any]                    # primary claim's gate (drives the trace's evidence graph)
    claims: dict[str, dict[str, Any]] = field(default_factory=dict)   # every gated claim, by claim type
    enrichment: list[dict[str, Any]] = field(default_factory=list)    # intel_lookup findings (never count to k)
    actions: list[dict[str, Any]] = field(default_factory=list)
    action_grants: list[Any] = field(default_factory=list)
    verdict: str = "WITHHELD"
    withheld: str | None = None
    error: str | None = None

    @property
    def eligible(self) -> bool:
        """True only when there is at least one gated claim and every one of them cleared."""
        return bool(self.claims) and all(g["eligible"] for g in self.claims.values())


def prepare(runtime: LocalRuntime, case_id: str, action_policy: str, *,
            events: Sequence[Mapping[str, Any]] | None = None) -> CasePlan:
    """Plan the reads for every applicable claim within one case budget, then split them across the roles.

    Claims are planned in order; each later plan treats the earlier reads as already read, so a source one claim
    needs is read once and the 8-call case cap covers the whole union."""
    spec = CASES[case_id]
    events = load_all()["logs"] if events is None else events
    claims = applicable_claims(spec.host, events)
    if not spec.planned:
        return CasePlan(spec, action_policy, claims)
    catalog = catalog_from_seed(events, host=spec.host)
    reads: tuple[str, ...] = ()
    plans: dict[ClaimType, SourcePlan] = {}
    for claim in claims:
        plan = plan_sources(claim, catalog, read_sources=reads, min_families=MIN_INDEPENDENT_SOURCES,
                            remaining_calls=CASE_TOOL_CALL_CAP - len(reads))
        plans[claim] = plan
        reads = (*reads, *plan.reads)
    # The Verification role also checks the indicator with the scoped intel_lookup (enrichment; never counts to k).
    split = with_indicator_enrichment(distribute_to_roles(reads, catalog))
    return CasePlan(spec, action_policy, claims, plans, split)


def _withheld_reason(claim: str, gating: Mapping[str, Any]) -> str:
    """Every reason one claim failed: counterevidence and a k shortfall are both reported when both apply."""
    reasons = []
    if gating["contradictions"]:
        reasons.append(f"unresolved counterevidence {', '.join(gating['contradictions'])}")
    if gating["k"] < MIN_INDEPENDENT_SOURCES:
        detail = ", ".join(d for d in gating["deficits"] if d != "unresolved_counterevidence")
        reasons.append(f"k={gating['k']} < {MIN_INDEPENDENT_SOURCES} required ({detail or 'evidence gate not met'})")
    return f"{claim}: {' and '.join(reasons) or 'evidence gate not met'}"


def after_report(runtime: LocalRuntime, report, case: CasePlan, *,
                 events: Sequence[Mapping[str, Any]] | None = None) -> Casework:
    """Gate every applicable claim on the evidence the workers actually read, then apply the action policy.

    Escalation, and any review/restrict request, needs every claim to clear with k >= MIN_INDEPENDENT_SOURCES."""
    events = load_all()["logs"] if events is None else list(events)
    read_ids = traces.read_record_ids(report)
    claims = {c.value: traces.gate(read_ids, events, subject=case.spec.subject, claim_type=c) for c in case.claims}
    work = Casework(gating=claims[case.claims[0].value], claims=claims,
                    enrichment=traces.intel_enrichment(runtime, report.mission_id))
    if not work.eligible:
        work.withheld = "; ".join(_withheld_reason(name, g) for name, g in claims.items() if not g["eligible"])
        return work
    if case.action_policy != "auto_restrict":
        work.verdict, work.withheld = "ELIGIBLE_NO_ACTION", "READ-only policy: escalation eligible, no action requested"
        return work
    if not runtime.action_enabled:
        work.verdict, work.withheld = "ELIGIBLE_NO_ACTION", "simulated case actions are disabled on this server"
        return work

    grant = runtime.issue_action_grant(report.mission_id, case.spec.case_id, ["review", "restrict", "isolate"])
    work.action_grants.append(grant)
    supervisor = runtime.action_supervisor()
    bundle_ref = report.worker_reports[0].evidence_bundle_id if report.worker_reports else report.mission_id
    for verb in ("review", "restrict", "isolate"):
        version = runtime.gateway_store.case_state(case.spec.case_id)["version"]
        try:
            result = supervisor.request_case_action(
                mission_id=report.mission_id, case_id=case.spec.case_id, action=verb, justification_ref=bundle_ref,
                expected_version=version, operation_id=f"{report.mission_id}-{verb}", action_grant_id=grant.grant_id)
            work.actions.append(traces.action_entry(result, verb=verb, actor="supervisor"))
        except ActionDenied as exc:   # isolate without human approval stops here, by design
            entry = traces.action_entry(verb=verb, denied=exc, actor="supervisor")
            if exc.code == "ACTION_NOT_APPROVED":
                entry["outcome"] = "PENDING_APPROVAL"
            work.actions.append(entry)
    work.verdict = "ESCALATED" if any(a["outcome"] == "APPLIED" for a in work.actions) else "ELIGIBLE_NO_ACTION"
    return work
