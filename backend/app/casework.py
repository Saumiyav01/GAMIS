"""Case wiring for API missions: target, source plan, evidence gate and the supervisor's action policy.

Everything here goes through the real runtime: the planner builds the signed grant's disjoint role sources, the
gate reads trusted seed lineage, and any case action is requested by the supervisor through the gateway's
``execute_action`` (ACTION grant, 15-minute expiry, human approval for isolate, version fencing).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from gamis.agents.models import InvestigationReport, MissionTask
from gamis.agents.orchestrator import MissionOrchestrator
from gamis.aggregation.case_evidence import HistoricalCapture, evaluate_case
from gamis.aggregation.gating import ClaimType
from gamis.audit.events import AuditEventType, CaseDecisionPayload
from gamis.dual_evidence.policy import plan_last_read, assess_sensitivity
from gamis.evidence.store import EvidenceStoreError
from gamis.evaluation import traces
from gamis.evaluation.loader import load_all, load_seed
from gamis.gateway import ActionDenied, GatewayError
from gamis.runtime import LocalRuntime
from gamis.schemas.common import Principal, PrincipalType
from gamis.schemas.separation import CASE_EVIDENCE_POLICY, PREMISE_TASK, WORKER_TOOL_CALL_CAP
from gamis.security.digest import canonical_digest
from gamis.security.signing import verify_object


@dataclass(frozen=True)
class CaseSpec:
    case_id: str
    host: str
    indicator: str
    planned: bool
    subject: str
    claim_type: ClaimType = ClaimType.LOGIN
    premise_sources: tuple[str, ...] = ()


CASES = {
    "INV-001": CaseSpec("INV-001", "web-01", "203.0.113.50", planned=False, subject="admin@web-01"),
    "ENG-07": CaseSpec("ENG-07", "ws-07", "203.0.113.61", planned=True, subject="erin@ws-07"),
    "ENG-08": CaseSpec("ENG-08", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08"),
    "ENG-09": CaseSpec("ENG-09", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08",
                       premise_sources=("ckpt", "fwd")),
    "ENG-10": CaseSpec("ENG-10", "ws-08", "203.0.113.62", planned=True, subject="frank@ws-08",
                       premise_sources=("idp",)),
}


@dataclass
class CasePlan:
    spec: CaseSpec
    action_policy: str
    plan: Any = None                     # SourcePlan for planned cases
    sources_by_role: dict[str, tuple[str, ...]] | None = None

    def authorized_effects(self, enabled: bool) -> tuple[str, ...]:
        if not (enabled and self.spec.planned and self.action_policy == "auto_restrict"):
            return ()
        return ("review",) if self.spec.premise_sources else ("review", "restrict", "isolate")


@dataclass
class Casework:
    gating: dict[str, Any]
    actions: list[dict[str, Any]] = field(default_factory=list)
    action_grants: list[Any] = field(default_factory=list)
    verdict: str = "WITHHELD"
    withheld: str | None = None
    error: str | None = None
    decision: dict[str, Any] | None = None


def prepare(runtime: LocalRuntime, case_id: str, action_policy: str) -> CasePlan:
    spec = CASES[case_id]
    if not spec.planned:
        return CasePlan(spec, action_policy)
    plan, split = runtime.plan_sources(spec.claim_type, spec.host)
    if spec.premise_sources:
        # The synthetic trial withholds the two authorized follow-up alternatives at intake.
        split = {role: kept for role, sources in split.items()
                 if (kept := tuple(source for source in sources if source not in spec.premise_sources))}
        deferred = set(spec.premise_sources)
        plan = replace(plan, reads=tuple(source for source in plan.reads if source not in deferred),
                       skipped={**plan.skipped, **dict.fromkeys(spec.premise_sources, "authorized_followup")})
    return CasePlan(spec, action_policy, plan, split)


def _capture_premise(runtime: LocalRuntime, orchestrator: MissionOrchestrator, report: InvestigationReport,
                     case: CasePlan, source: str) -> tuple[InvestigationReport, str]:
    grant = runtime.mission_store.grant(report.mission_id)
    task = MissionTask(task_id=PREMISE_TASK, worker_role="responder",
                       objective="Examine the one scoped source for the outstanding evidence premise.",
                       success_criteria=("Preserve the acquired observation and its gateway receipt.",))
    runtime.mission_store.add_task(grant.mission_id, task, runtime.clock())
    try:
        assignment = orchestrator.supervisor.issue_assignment(task, grant, premise_source=source)
        runtime.mission_store.set_task(grant.mission_id, task.task_id, "AUTHORIZED", runtime.clock(),
                                       assignment=assignment)
        worker = orchestrator.workers[task.worker_role]
        worker_report = worker.run(task, assignment, grant, report.worker_reports,
                                   host=case.spec.host, indicator=case.spec.indicator,
                                   timeout_seconds=min(30, assignment.resource_limits.max_wall_clock_seconds))
        runtime.evidence.get_bundle(worker_report.evidence_bundle_id)
    except (GatewayError, RuntimeError, ValueError, TimeoutError, EvidenceStoreError) as exc:
        code = getattr(exc, "code", type(exc).__name__)
        runtime.mission_store.set_task(grant.mission_id, task.task_id, "FAILED", runtime.clock(), error=code)
        return report.model_copy(update={"status": "partial"}), code
    runtime.mission_store.set_task(grant.mission_id, task.task_id, "COMPLETED", runtime.clock(), report=worker_report)
    return report.model_copy(update={"worker_reports": (*report.worker_reports, worker_report)}), "RECORDED"


def _persist_decision(runtime: LocalRuntime, report: InvestigationReport, decision: dict[str, Any]) -> str:
    ref = runtime.gateway_store.record_case_decision(decision)
    event = runtime.recorder.emit(
        AuditEventType.CASE_EVIDENCE_EVALUATED,
        Principal(principal_id="supervisor-local", principal_type=PrincipalType.SUPERVISOR),
        ref, CaseDecisionPayload(case_id=decision["case_id"], decision_ref=ref,
                                 evidence_revision=decision["evidence_revision"],
                                 case_version=decision["case_version"], policy=decision["policy_version"],
                                 eligible=decision["eligible"],
                                 selected_query_id=decision["read_plan"]["selected_query_id"]),
        mission_id=report.mission_id, grant_id=report.grant_id)
    runtime.gateway_store.confirm_case_decision_audit(ref, event.event_hash)
    return ref


def after_report(runtime: LocalRuntime, report: InvestigationReport, case: CasePlan,
                 orchestrator: MissionOrchestrator | None = None) -> tuple[InvestigationReport, Casework]:
    """Evaluate actual gateway inputs and give the case sink a versioned decision reference."""
    events = load_all()["logs"]
    if not case.spec.planned:
        gating = traces.gate(traces.read_record_ids(report), events, subject=case.spec.subject,
                             claim_type=case.spec.claim_type)
        return report, Casework(gating=gating, withheld="No case effect policy for the legacy unscoped case.")

    mission_id, case_id = report.mission_id, case.spec.case_id
    historical = tuple(HistoricalCapture.model_validate(item) for item in load_seed("capture_witnesses"))

    def evaluate():
        case_version, revision, inputs = runtime.gateway_store.case_snapshot(case_id, mission_id)
        records, sources, receipt_ids = [], set(), []
        for source, receipt, result in inputs:
            verify_object(receipt, runtime.keys.trust_store, now=runtime.clock())
            if (receipt.mission_id != mission_id or receipt.tool_id != "log_search"
                    or receipt.execution_status.value != "SUCCEEDED"
                    or receipt.result_digest != canonical_digest(result)):
                raise GatewayError("stored case input disagrees with its signed receipt")
            if any(record.get("source") != source for record in result["results"]):
                raise GatewayError("stored case input crosses its scoped source")
            receipt_ids.append(receipt.receipt_id)
            records.extend(result["results"])
            if result.get("truncated") is False:
                sources.add(source)
        evaluation = evaluate_case(case_id=case_id, mission_id=mission_id, host=case.spec.host,
                                   subject=case.spec.subject, claim_type=case.spec.claim_type,
                                   read_records=records, fixture_records=events, completed_sources=sources,
                                   premise_sources=case.spec.premise_sources, historical=historical)
        return case_version, revision, receipt_ids, sorted(sources), evaluation

    version, revision, receipt_ids, sources, evaluation = evaluate()
    before = evaluation.decision
    usage = traces.budget_usage(runtime, mission_id)
    responder_calls = next((w["calls"] for w in usage["per_worker"] if w["role"] == "responder"), 0)
    reserved_for_effect = int(case.action_policy == "auto_restrict" and runtime.action_enabled)
    remaining = int(usage["case_calls"] + reserved_for_effect < usage["case_cap"]
                    and responder_calls < WORKER_TOOL_CALL_CAP and orchestrator is not None
                    and report.status == "complete" and not before.opposing_observations)
    plan = plan_last_read(evaluation.evidence, evaluation.families, evaluation.queries, reads_remaining=remaining)
    selected = plan.selected_query_id
    outcome = "NOT_REQUIRED" if evaluation.gating["eligible"] else ("NO_USEFUL_READ" if remaining else "STOPPED")
    before_inputs = {"revision": revision, "receipt_ids": receipt_ids, "sources": sources,
                     "input": evaluation.evidence.model_dump(mode="json")}
    query_manifest = [query.model_dump(mode="json") for query in evaluation.queries]
    if selected is not None:
        _persist_decision(runtime, report, {
            "mission_id": mission_id, "case_id": case_id, "case_version": version,
            "evidence_revision": revision, "eligible": False, "policy_version": CASE_EVIDENCE_POLICY,
            "gating": evaluation.gating, "input": before_inputs["input"], "receipt_ids": receipt_ids,
            "sources": sources, "read_plan": plan.model_dump(mode="json"), "query_manifest": query_manifest,
            "before": before.model_dump(mode="json"), "after": before.model_dump(mode="json"),
            "read_budget": remaining, "read_outcome": "SELECTED", "sensitivity": [],
        })
        source = selected.split(".", 1)[0]
        report, outcome = _capture_premise(runtime, orchestrator, report, case, source)
        version, revision, receipt_ids, sources, evaluation = evaluate()
    evaluated_revision = revision

    work = Casework(gating=evaluation.gating)
    if case.spec.premise_sources and not evaluation.gating["eligible"] and not evaluation.decision.opposing_observations:
        report = report.model_copy(update={"status": "partial",
                                          "missing_information": (*report.missing_information[:63],
                                                                  "One or more governed evidence premises remain unresolved.")})

    def save_decision() -> str:
        decision = {
            "mission_id": mission_id, "case_id": case_id, "case_version": version,
            "evidence_revision": revision, "policy_version": CASE_EVIDENCE_POLICY,
            "eligible": (evaluation.gating["eligible"] and report.status == "complete"
                         and revision == evaluated_revision),
            "gating": evaluation.gating, "before": before.model_dump(mode="json"), "before_inputs": before_inputs,
            "after": evaluation.decision.model_dump(mode="json"),
            "input": evaluation.evidence.model_dump(mode="json"),
            "families": [family.model_dump(mode="json") for family in evaluation.families],
            "receipt_ids": receipt_ids, "sources": sources, "read_plan": plan.model_dump(mode="json"),
            "read_budget": remaining, "read_outcome": outcome, "query_manifest": query_manifest,
            "sensitivity": [item.model_dump(mode="json") for item in
                            assess_sensitivity(evaluation.evidence, evaluation.families)],
        }
        ref = _persist_decision(runtime, report, decision)
        work.decision = {"decision_ref": ref, **decision}
        work.gating = evaluation.gating
        return ref

    ref = save_decision()
    if not work.decision["eligible"]:
        conflicts = evaluation.gating["contradictions"]
        work.withheld = (f"unresolved counterevidence {', '.join(conflicts)}" if conflicts else
                         "; ".join(evaluation.gating["deficits"]) or "investigation incomplete")
        return report, work
    if case.action_policy != "auto_restrict" or not runtime.action_enabled:
        work.verdict = "ELIGIBLE_NO_ACTION"
        work.withheld = ("READ-only policy: escalation eligible, no action requested" if case.action_policy == "read_only"
                         else "simulated case actions are disabled on this server")
        return report, work

    verbs = case.authorized_effects(runtime.action_enabled)
    grant = runtime.issue_action_grant(mission_id, case_id, verbs)
    work.action_grants.append(grant)
    supervisor = runtime.action_supervisor()
    for index, verb in enumerate(verbs):
        try:
            result = supervisor.request_case_action(
                mission_id=mission_id, case_id=case_id, action=verb, justification_ref=ref,
                expected_version=version, operation_id=f"{mission_id}-{verb}", action_grant_id=grant.grant_id)
            work.actions.append(traces.action_entry(result, verb=verb, actor="supervisor"))
        except ActionDenied as exc:
            entry = traces.action_entry(verb=verb, denied=exc, actor="supervisor")
            if exc.code == "ACTION_NOT_APPROVED":
                entry["outcome"] = "PENDING_APPROVAL"
            work.actions.append(entry)
            work.withheld = exc.code
            break
        if index + 1 < len(verbs):
            version, revision, receipt_ids, sources, evaluation = evaluate()
            ref = save_decision()
            if not work.decision["eligible"]:
                work.withheld = "evidence changed after the previous effect"
                break
    work.verdict = "ESCALATED" if any(action["outcome"] == "APPLIED" for action in work.actions) else "WITHHELD"
    return report, work
