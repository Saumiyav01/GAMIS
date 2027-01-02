"""Server-Sent Events for one mission, built from the runtime's durable stores.

The stream never hooks into the orchestrator: it tails the mission's signed grant, task states, the append-only
audit ledger and the gateway's action receipts, so what a client sees is exactly what was recorded. It works for
running missions and replays finished ones. Event types, in order of appearance:

``grant_issued`` -> ``step`` / ``tool_call`` / ``fault`` / ``action`` (interleaved, ledger order) -> ``complete``.
"""
from __future__ import annotations

import json
from typing import Any

from gamis.evaluation import traces
from gamis.evaluation.loader import load_all
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, WORKER_TOOL_CALL_CAP

TERMINAL_MISSION = {"COMPLETE", "PARTIAL", "FAILED", "CANCELLED", "INTERRUPTED"}
ACTIVE_JOB = {"QUEUED", "RUNNING"}
FAULT_CODES = {"TOOL_TIMEOUT", "TOOL_FAILED"}


def sse(event: dict[str, Any]) -> str:
    """One SSE frame: id, event name and a single JSON data line."""
    return f"id: {event['id']}\nevent: {event['event']}\ndata: {json.dumps(event['data'], default=str)}\n\n"


class MissionStream:
    def __init__(self, ctx, mission_id: str):
        self.ctx, self.rt, self.mission_id = ctx, ctx.runtime, mission_id
        self.done = False
        self._seq = 0
        self._grant_sent = False
        self._last_ledger = 0
        self._task_status: dict[str, str] = {}
        self._tools: dict[str, str] = {}
        self._actions_seen: set[str] = set()

    def _emit(self, out: list, kind: str, data: dict[str, Any]) -> None:
        self._seq += 1
        if kind == "action" and data.get("operation_id"):
            key = f"action:{data['operation_id']}"
        elif data.get("seq"):
            key = f"ledger:{data['seq']}:{kind}"
        elif kind == "step":
            key = f"task:{data['task_id']}:{data['status']}"
        else:
            key = kind
        out.append({"id": self._seq, "event": kind, "data": {**data, "mission_id": self.mission_id, "event_key": key}})

    def poll(self) -> list[dict[str, Any]]:
        """Everything new since the last poll; ends with ``complete`` once the mission and its job are final."""
        out: list[dict[str, Any]] = []
        if self.done:
            return out
        mission = self.rt.mission_store.mission(self.mission_id)
        terminal = self._terminal(mission)          # decide first, then drain, so nothing recorded is missed
        if not self._grant_sent:
            self._grant(out)
        self._steps(out)
        self._ledger(out)
        self._receipts(out)
        if terminal:
            self._complete(out, mission)
            self.done = True
        return out

    def _terminal(self, mission: dict[str, Any]) -> bool:
        job = self.ctx.jobs.get(self.mission_id)
        if job is not None:
            return job.status not in ACTIVE_JOB
        return mission["status"] in TERMINAL_MISSION

    def _grant(self, out: list) -> None:
        grant = self.rt.mission_store.grant(self.mission_id)
        job = self.ctx.jobs.get(self.mission_id)
        self._grant_sent = True
        self._emit(out, "grant_issued", {
            "grant_id": grant.grant_id, "objective": grant.mission_objective,
            "case_id": getattr(job, "case_id", None), "action_policy": getattr(job, "action_policy", None),
            "host": traces.scope_value(grant, "host"), "indicator": traces.scope_value(grant, "indicator"),
            "signed_by": grant.issuer_identity.principal_id, "expires_at": grant.expires_at.isoformat(),
            "role_sources": traces.role_sources(grant), "permitted_tools": list(grant.permitted_tools),
            "caps": {"worker": WORKER_TOOL_CALL_CAP, "case": grant.global_resource_limits.max_tool_calls}})

    def _steps(self, out: list) -> None:
        for task in self.rt.mission_store.tasks(self.mission_id):
            status = task["status"]
            if self._task_status.get(task["task_id"]) == status:
                continue
            self._task_status[task["task_id"]] = status
            a = task["assignment"]
            self._emit(out, "step", {
                "task_id": task["task_id"], "status": status, "error": task["error"],
                "role": a.worker_role if a else None, "worker_id": a.worker_id if a else None,
                "assignment_id": a.assignment_id if a else None,
                "max_tool_calls": a.resource_limits.max_tool_calls if a else None,
                "sources": [e.selector.split(":", 1)[1] for e in a.authorized_scope
                            if e.resource_type == "source"] if a else []})

    def _ledger(self, out: list) -> None:
        while True:
            batch = self.rt.ledger.get_events(start=self._last_ledger + 1, mission_id=self.mission_id, limit=500)
            if not batch:
                return
            for e in batch:
                self._last_ledger = e.sequence_number
                self._audit(out, traces.audit_entry(e))
            if len(batch) < 500:
                return

    def _audit(self, out: list, e: dict[str, Any]) -> None:
        kind, req, codes = e["type"], e.get("request_id"), e.get("reason_codes", [])
        worker = e.get("worker_id")
        base = {"seq": e["seq"], "at": e["at"], "worker_id": worker, "role": traces.WORKER_ROLES.get(worker),
                "request_id": req}
        if kind == "TOOL_REQUEST_RECEIVED":
            if req and e.get("tool_id"):
                self._tools[req] = e["tool_id"]
            return
        tool = e.get("tool_id") or self._tools.get(req or "") or (
            "case_action" if worker == "supervisor-local" or any(c.startswith("ACTION_") for c in codes) else None)
        if kind == "AUTHORIZATION_DECISION":
            allowed = e.get("decision") == "ALLOW"
            fault = next((c for c in codes if c in FAULT_CODES), None)
            if fault:
                self._emit(out, "fault", {**base, "tool": tool, "code": fault, "retry": "TOOL_RETRY" in codes,
                                          "retry_blocked": "TOOL_RETRY_BUDGET_EXHAUSTED" in codes,
                                          "reason_codes": codes, "note": "the retry is charged to the same budgets"})
            elif tool == "case_action" and not allowed:
                # Only isolate needs human approval, so ACTION_NOT_APPROVED names it: held, not failed.
                held = "ACTION_NOT_APPROVED" in codes
                self._emit(out, "action", {**base, "action": "isolate" if held else "case_action",
                                           "outcome": "PENDING_APPROVAL" if held else "DENIED", "reason_codes": codes,
                                           "code": codes[0] if codes else None})
            else:
                self._emit(out, "tool_call", {**base, "tool": tool, "phase": "authorized" if allowed else "denied",
                                              "allowed": allowed, "reason_codes": codes})
        elif kind == "TOOL_EXECUTION_COMPLETED":
            error = e.get("error_code")
            receipt = self._action_receipt(e.get("receipt_id"))
            if receipt is not None:      # a committed case_action: report it here, in ledger order
                self._action(out, receipt, base)
                return
            if error in FAULT_CODES:
                self._emit(out, "fault", {**base, "tool": tool, "code": error, "final": True,
                                          "receipt_id": e.get("receipt_id"), "status": e.get("execution_status")})
            else:
                self._emit(out, "tool_call", {**base, "tool": tool, "phase": "completed", "allowed": True,
                                              "status": e.get("execution_status"), "error_code": error,
                                              "receipt_id": e.get("receipt_id")})

    def _action_receipt(self, receipt_id: str | None) -> dict[str, Any] | None:
        if not receipt_id:
            return None
        return next((r for r in self.rt.gateway_store.action_receipts(self.mission_id)
                     if r["receipt_id"] == receipt_id), None)

    def _action(self, out: list, r: dict[str, Any], base: dict[str, Any] | None = None) -> None:
        if r["operation_id"] in self._actions_seen:
            return
        self._actions_seen.add(r["operation_id"])
        res = r["result"]
        self._emit(out, "action", {**(base or {}), "action": res.get("action"), "outcome": r["outcome"],
                                   "code": r["error_code"], "receipt_id": r["receipt_id"],
                                   "operation_id": r["operation_id"], "version_before": res.get("version_before"),
                                   "version_after": res.get("version_after"), "applied_at": res.get("applied_at"),
                                   "expires_at": res.get("expires_at")})

    def _receipts(self, out: list) -> None:
        """Fallback for any committed action whose execution event was not seen in the ledger."""
        for r in self.rt.gateway_store.action_receipts(self.mission_id):
            self._action(out, r)

    def _complete(self, out: list, mission: dict[str, Any]) -> None:
        job = self.ctx.jobs.get(self.mission_id)
        report = mission["report"]
        grant = self.rt.mission_store.grant(self.mission_id)
        usage = traces.budget_usage(self.rt, self.mission_id, grant=grant)
        data: dict[str, Any] = {"status": mission["status"], "job_status": getattr(job, "status", None),
                                "error": getattr(job, "error", None) or mission.get("failure"), "budget": usage}
        if mission["status"] == "CANCELLED":
            self._emit(out, "complete", {**data, "verdict": "WITHHELD", "trace": None})
            return
        if self.rt.intake is not None and report is not None:
            decision = self.rt.intake.decision(self.mission_id)
            eligible = bool(decision and not decision["dual_evidence"]["blockers"])
            self._emit(out, "complete", {**data, "verdict": "ELIGIBLE_NO_ACTION" if eligible else "WITHHELD",
                                          "eligible": eligible, "trace": None, "dataset": True})
            return
        if report is None:
            self._emit(out, "complete", {**data, "verdict": "FAILED", "trace": None})
            return
        case = getattr(job, "case", None)
        work = getattr(job, "casework", None)
        host = traces.scope_value(grant, "host") or ""
        events = load_all()["logs"]
        read_ids = traces.read_record_ids(report)
        decision = self.rt.gateway_store.case_decision(self.mission_id)
        governed_case = traces.scope_value(grant, "case")
        if work is not None:
            gating, actions, verdict = work.gating, work.actions, work.verdict
        elif decision is not None:
            gating = decision["gating"]
            actions = [{"action": row["result"]["action"], "outcome": row["outcome"],
                        "receipt_id": row["receipt_id"], "operation_id": row["operation_id"]}
                       for row in self.rt.gateway_store.action_receipts(self.mission_id)]
            verdict = ("ESCALATED" if any(action["outcome"] == "APPLIED" for action in actions)
                       else "ELIGIBLE_NO_ACTION" if decision["eligible"] else "WITHHELD")
        elif governed_case:
            gating = {"claim": None, "eligible": False, "k": 0, "families": [], "contradictions": [],
                      "deficits": ["case_decision_unavailable"]}
            actions, verdict = [], "WITHHELD"
        else:
            gating = traces.gate(read_ids, events, subject=f"subject@{host}")
            actions, verdict = [], "ELIGIBLE_NO_ACTION" if gating["eligible"] else "WITHHELD"
        case_id = case.spec.case_id if case else governed_case or "INV-001"
        if decision:
            read_ids = sorted(set(read_ids) | {record["observation_id"] for record in decision["input"]["observations"]}
                              | {witness["witness_id"] for witness in decision["input"]["appraisals"]})
        bundle = traces.report_bundle(report, gating, plan=case.plan if case else None, actions=actions,
                                      case_state=self.rt.gateway_store.case_state(case_id),
                                      withheld=work.withheld if work else None)
        within = {"within_case_cap": usage["case_calls"] <= CASE_TOOL_CALL_CAP,
                  "within_worker_cap": all(w["calls"] <= WORKER_TOOL_CALL_CAP for w in usage["per_worker"]
                                           if w["role"] != "supervisor")}
        status = "COMPLETED" if report.status == "complete" else "PARTIAL"
        trace = traces.build_trace(
            scenario_id="live", title="Live run", guardrail="Live mission through the real gateway",
            status=status, stop_reason=f"mission {mission['status'].lower()}; verdict {verdict.lower()}",
            rt=self.rt, grant=grant, assignments=traces.mission_assignments(self.rt, self.mission_id),
            events=events, read_ids=read_ids, gating=gating, bundle=bundle, checks=within, case_id=case_id,
            host=host, action_grants=work.action_grants if work else ())
        self._emit(out, "complete", {
            **data, "verdict": verdict, "eligible": gating["eligible"], "k": gating["k"],
            "conflicts": gating["contradictions"], "unused_reads": bundle["unused_candidate_reads"],
            "actions": actions, "withheld": bundle["final_action_effect"]["withheld"],
            "casework_error": work.error if work else None,
            "evidence_decision": ({key: decision[key] for key in (
                "decision_ref", "case_version", "evidence_revision", "eligible", "before", "after",
                "read_plan", "read_outcome", "sensitivity")} if decision else None), "trace": trace})
