"""Case wiring for API missions: target, source plan, evidence gate and the supervisor's action policy.

Everything here goes through the real runtime: the planner builds the signed grant's disjoint role sources, the
gate reads trusted seed lineage, and any case action is requested by the supervisor through the gateway's
``execute_action`` (ACTION grant, 15-minute expiry, human approval for isolate, version fencing).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from gamis.aggregation.gating import ClaimType
from gamis.evaluation import traces
from gamis.evaluation.loader import load_all
from gamis.gateway import ActionDenied
from gamis.runtime import LocalRuntime


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    host: str
    indicator: str
    planned: bool
    subject: str
    claim_type: ClaimType = ClaimType.LOGIN


CASES = {
    "INV-001": CaseSpec("INV-001", "web-01", "203.0.113.50", planned=False, subject="admin@web-01"),
    "ENG-07": CaseSpec("ENG-07", "ws-07", "203.0.113.61", planned=True, subject="erin@ws-07"),
    "ENG-08": CaseSpec("ENG-08", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08"),
}


@dataclass
class CasePlan:
    spec: CaseSpec
    action_policy: str
    plan: Any = None                     # SourcePlan for planned cases
    sources_by_role: dict[str, tuple[str, ...]] | None = None


@dataclass
class Casework:
    gating: dict[str, Any]
    actions: list[dict[str, Any]] = field(default_factory=list)
    action_grants: list[Any] = field(default_factory=list)
    verdict: str = "WITHHELD"
    withheld: str | None = None
    error: str | None = None


def prepare(runtime: LocalRuntime, case_id: str, action_policy: str) -> CasePlan:
    spec = CASES[case_id]
    if not spec.planned:
        return CasePlan(spec, action_policy)
    plan, split = runtime.plan_sources(spec.claim_type, spec.host)
    return CasePlan(spec, action_policy, plan, split)


def after_report(runtime: LocalRuntime, report, case: CasePlan) -> Casework:
    """Gate the evidence the workers actually read, then apply the action policy."""
    events = load_all()["logs"]
    gating = traces.gate(traces.read_record_ids(report), events, subject=case.spec.subject,
                         claim_type=case.spec.claim_type)
    work = Casework(gating=gating)
    if not gating["eligible"]:
        if gating["contradictions"]:
            work.withheld = f"unresolved counterevidence {', '.join(gating['contradictions'])}"
        else:
            work.withheld = "; ".join(gating["deficits"]) or "evidence gate not met"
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
