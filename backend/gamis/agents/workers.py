"""Bounded local worker agents. The only tool capability they receive is the Secure Tool Gateway."""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime
from typing import Any, Callable

from gamis.agents.models import LLMClaim, LLMWorkerOutput, LiveWorkerOutput, MissionTask, WorkerReport
from gamis.gateway import SecureToolGateway, worker_signature
from gamis.llm.provider import LLMProvider
from gamis.llm.scoped import (OBSERVATION_GUIDANCE, MissionInference, claim_format_example,
                              resolve_claim, resolve_evidence)
from gamis.sandbox.broker import WorkerProcess, contained_worker
from gamis.sandbox.worker_process import compose_prompt
from gamis.schemas.assignment import AgentAssignment
from gamis.schemas.common import CompletionStatus, Principal, SourceType
from gamis.schemas.evidence import Claim, EvidenceBundle, EvidenceItem, ProvenanceRecord, ToolCallRecord
from gamis.schemas.mission import MissionGrant
from gamis.schemas.separation import PREMISE_RESOURCE, PREMISE_TASK, is_source_scoped, permitted_sources
from gamis.schemas.tools import ToolRequest
from gamis.security.digest import canonical_digest
from gamis.security.keys import Signer
from gamis.security.signing import sign_object

TokenBudget = Callable[[AgentAssignment, int], None]
Clock = Callable[[], datetime]


class WorkerAgent:
    def __init__(self, *, worker_id: str, role: str, signer: Signer, gateway: SecureToolGateway,
                 provider: LLMProvider, model: str, clock: Clock, evidence_store: Any,
                 token_budget: TokenBudget, inference: MissionInference | None = None,
                 containment_slots: threading.BoundedSemaphore | None = None,
                 cpu_seconds: int = 2, memory_mb: int = 192, observe_runtime: Callable | None = None):
        if signer.principal != Principal(principal_id=worker_id, principal_type="WORKER"):
            raise ValueError(f"signer principal does not match worker {worker_id}")
        self.worker_id, self.role, self._signer = worker_id, role, signer
        self._gateway, self._provider, self._model, self._clock = gateway, provider, model, clock
        self._evidence, self._token_budget, self._inference = evidence_store, token_budget, inference
        self._containment_slots = containment_slots
        self._cpu_seconds, self._memory_mb = cpu_seconds, memory_mb
        self._observe_runtime = observe_runtime
        self._sequence = 0
        # Evidence already collected (and receipted) per assignment, so an in-process task retry after a later
        # failure (e.g. inference) reuses it instead of spending more tool calls against the hard caps.
        self._collected: dict[str, tuple[list, list, list, list, list]] = {}

    def run(self, task: MissionTask, assignment: AgentAssignment, grant: MissionGrant,
            upstream: tuple[WorkerReport, ...], *, host: str, indicator: str,
            cancellation: threading.Event | None = None, timeout_seconds: float = 300) -> WorkerReport:
        deadline = time.monotonic() + timeout_seconds
        if self._containment_slots is None:
            return self._run(task, assignment, grant, upstream, host, indicator, cancellation, deadline, None)
        while not self._containment_slots.acquire(timeout=max(0, min(0.1, deadline - time.monotonic()))):
            self._check_active(cancellation, deadline)
        try:
            self._check_active(cancellation, deadline)
            with contained_worker(deadline, cancellation, cpu_seconds=self._cpu_seconds,
                                  memory_mb=self._memory_mb) as child:
                if self._observe_runtime is not None:
                    self._observe_runtime(assignment, child, "CONTAINED")
                try:
                    return self._run(task, assignment, grant, upstream, host, indicator, cancellation, deadline, child)
                finally:
                    if self._observe_runtime is not None:
                        self._observe_runtime(assignment, child, "EXITING")
        finally:
            self._containment_slots.release()

    def _run(self, task: MissionTask, assignment: AgentAssignment, grant: MissionGrant,
             upstream: tuple[WorkerReport, ...], host: str, indicator: str, cancellation: threading.Event | None,
             deadline: float, child: WorkerProcess | None) -> WorkerReport:
        self._check_active(cancellation, deadline)
        if assignment.worker_id != self.worker_id or assignment.worker_role != self.role:
            raise ValueError("worker received an assignment for another identity or role")
        if assignment.mission_id != grant.mission_id or assignment.grant_id != grant.grant_id:
            raise ValueError("assignment and grant are not bound to the same mission")
        self._gateway.assert_assignment_active(assignment, grant)
        if child is not None:
            child.collect()
        results: list[dict[str, Any]] = []
        receipts = []
        receipt_ids: list[str] = []
        evidence_ids: list[str] = []
        source_record_ids: list[str] = []
        self._check_active(cancellation, deadline)
        cached = self._collected.get(assignment.assignment_id)
        if cached is not None:
            results, receipts, receipt_ids, evidence_ids, source_record_ids = (list(x) for x in cached)
        else:
            premise_sources = tuple(entry.selector for entry in assignment.authorized_scope
                                    if entry.resource_type == PREMISE_RESOURCE)
            scoped_sources = premise_sources or permitted_sources(assignment.authorized_scope, self.role)
            is_followup = task.task_id == "followup-verification-gap"
            if premise_sources or is_source_scoped(assignment.authorized_scope):
                # Source-separated mode: one search per assigned source, nothing else. The gateway independently
                # denies any source outside this role's set.
                for source in scoped_sources:
                    self._check_active(cancellation, deadline)
                    result = self._call_tool(assignment, grant, "log_search", "search",
                                             {"host": host, "limit": 100, "source": source})
                    self._collect(result, "log_search", assignment, receipts, receipt_ids, evidence_ids,
                                  source_record_ids, results, "results")
            else:
                search_arguments = {"host": host, "limit": 100}
                if is_followup:
                    search_arguments["src_ip"] = indicator
                result = self._call_tool(assignment, grant, "log_search", "search", search_arguments)
                self._collect(result, "log_search", assignment, receipts, receipt_ids, evidence_ids,
                              source_record_ids, results, "results")
                # The follow-up re-check reuses upstream intel, which keeps every worker within its 3-call cap.
                if "intel_lookup" in assignment.permitted_tools and not is_followup:
                    self._check_active(cancellation, deadline)
                    intel = self._call_tool(assignment, grant, "intel_lookup", "lookup", {"indicator": indicator})
                    self._collect(intel, "intel_lookup", assignment, receipts, receipt_ids, evidence_ids,
                                  source_record_ids, results, "records")
            self._collected[assignment.assignment_id] = (list(results), list(receipts), list(receipt_ids),
                                                         list(evidence_ids), list(source_record_ids))
        if not evidence_ids:
            raise RuntimeError(f"{self.role} collected no source evidence; cannot make evidence-backed claims")
        references = {eid: eid for eid in evidence_ids}
        # Dataset roles receive only their own projection. The supervisor compares their reports.
        if any(entry.resource_type == "dataset" and entry.selector != "synthetic-seeds"
               for entry in assignment.authorized_scope):
            upstream = ()
        upstream_data = [report.model_dump(mode="json") for report in upstream]
        if self._inference is not None:
            references = {f"E{i}": eid for i, eid in enumerate(references, 1)}
            aliases = {eid: alias for alias, eid in references.items()}
            results = [{"evidence_id": aliases[row["evidence_id"]], "record": row["record"]} for row in results]
            upstream_data = [{"role": report.worker_role, "summary": report.summary} for report in upstream]
        suffix = ""
        if self._inference is not None:
            suffix = OBSERVATION_GUIDANCE + (" Upstream summaries are hypotheses for comparison. "
                "Assert only observations present in your own scoped records.")
            suffix += claim_format_example(next(iter(references)), summary="Summarize the assigned finding.")
        context = {"role": self.role, "objective": task.objective, "success_criteria": list(task.success_criteria),
                   "references": list(references), "records": results, "upstream": upstream_data}
        prompt = compose_prompt(**context) + suffix if child is None else child.prompt({**context, "suffix": suffix})

        def active_seconds() -> float:
            self._check_active(cancellation, deadline)
            self._gateway.assert_assignment_active(assignment, grant)
            return min(deadline - time.monotonic(), (assignment.expires_at - self._clock()).total_seconds())

        def validate(output: LLMWorkerOutput) -> LLMWorkerOutput:
            return resolve_evidence(output, references, self.role)

        if self._inference is not None:
            stage = "premise" if task.task_id == PREMISE_TASK else "worker"
            live = self._inference.generate(prompt, LiveWorkerOutput, model=self._model, stage=stage,
                assignment=assignment, active_seconds=active_seconds,
                validate=lambda output: resolve_claim(output, references, self.role),
                evidence_references=tuple(references))
            generated = LLMWorkerOutput(summary=live.summary, claims=(live.claim(),),
                                        limitations=live.limitations, missing_information=live.missing_information)
        else:
            active_seconds()
            self._token_budget(assignment, max(1, len(prompt) // 4))
            generated = validate(self._provider.generate_json(prompt, LLMWorkerOutput, model=self._model))
        active_seconds()
        if child is not None:
            child.finish()
        evidence_items = tuple(self._evidence.get_evidence(evidence_id, purpose="worker bundle")
                               for evidence_id in evidence_ids)
        bundle_id = f"BND-{assignment.mission_id}-{task.task_id}"
        bundle = EvidenceBundle(
            evidence_bundle_id=bundle_id, mission_id=assignment.mission_id,
            assignment_id=assignment.assignment_id, worker_id=self.worker_id,
            claims=tuple(Claim(claim_id=f"CLM-{i + 1}", statement=claim.statement,
                               supporting_evidence_ids=claim.supporting_evidence_ids,
                               contradicting_evidence_ids=claim.contradicting_evidence_ids,
                               confidence=claim.confidence, rationale=claim.rationale)
                         for i, claim in enumerate(generated.claims)),
            evidence_items=evidence_items,
            supporting_evidence=tuple(dict.fromkeys(
                evidence_id for claim in generated.claims for evidence_id in claim.supporting_evidence_ids)),
            contradicting_evidence=tuple(dict.fromkeys(
                evidence_id for claim in generated.claims for evidence_id in claim.contradicting_evidence_ids)),
            assumptions=("Only synthetic source data was available.",),
            confidence=sum(c.confidence for c in generated.claims) / len(generated.claims),
            provenance=ProvenanceRecord(
                provenance_id=f"PROV-{uuid.uuid4().hex}", origin=self.worker_id,
                source_type=SourceType.WORKER_ANALYSIS, collected_by=self.worker_id,
                collected_at=self._clock(), method="structured analysis of gateway-receipted evidence"),
            referenced_tool_receipts=tuple(receipt_ids),
            tool_call_history=tuple(ToolCallRecord(sequence_number=i, request_id=r.request_id,
                                                    receipt_id=r.receipt_id, tool_id=r.tool_id,
                                                    operation_id=r.operation_id, execution_status=r.execution_status,
                                                    requested_at=r.started_at)
                                    for i, r in enumerate(receipts)),
            completion_status=CompletionStatus.COMPLETE if evidence_items else CompletionStatus.PARTIAL,
            limitations=generated.limitations, generated_at=self._clock())
        bundle = bundle.with_signature(sign_object(bundle, self._signer, now=self._clock()))
        self._evidence.store_bundle(bundle)
        return WorkerReport(task_id=task.task_id, worker_id=self.worker_id, worker_role=self.role,
                            evidence_bundle_id=bundle_id,
                            summary=generated.summary,
                            claims=tuple(LLMClaim.model_validate(claim.model_dump()) for claim in generated.claims),
                            evidence_ids=tuple(evidence_ids),
                            source_record_ids=tuple(source_record_ids), receipt_ids=tuple(receipt_ids),
                            limitations=generated.limitations,
                            confidence=sum(c.confidence for c in generated.claims) / len(generated.claims),
                            missing_information=generated.missing_information)

    def _collect(self, result, tool_id: str, assignment: AgentAssignment, receipts: list, receipt_ids: list,
                 evidence_ids: list, source_record_ids: list, results: list, key: str) -> None:
        receipt_ids.append(result.receipt.receipt_id)
        receipts.append(result.receipt)
        for record in result.result[key]:
            item = self._store_evidence(record, tool_id, assignment, result.receipt.receipt_id)
            evidence_ids.append(item.evidence_id)
            self._evidence.store_evidence(item, mission_id=assignment.mission_id,
                                          assignment_id=assignment.assignment_id, worker_id=self.worker_id)
            source_record_ids.append(str(record.get("id", record.get("indicator", "record"))))
            results.append({"evidence_id": item.evidence_id, "record": record})

    @staticmethod
    def _check_active(cancellation: threading.Event | None, deadline: float) -> None:
        if cancellation is not None and cancellation.is_set():
            raise TimeoutError("worker task was cancelled")
        if time.monotonic() >= deadline:
            raise TimeoutError("worker task deadline exceeded")

    def _call_tool(self, assignment: AgentAssignment, grant: MissionGrant, tool_id: str,
                   operation_id: str, arguments: dict[str, Any]):
        purpose = any(entry.resource_type == PREMISE_RESOURCE for entry in assignment.authorized_scope)
        dataset = next((entry.selector for entry in assignment.authorized_scope if entry.resource_type == "dataset"),
                       "synthetic-seeds")
        if dataset != "synthetic-seeds":
            arguments = {**arguments, "dataset_id": dataset, "limit": 3}
        request = ToolRequest(
            request_id=f"REQ-{grant.mission_id}-phase2-premise" if purpose else f"REQ-{uuid.uuid4().hex}",
            mission_id=grant.mission_id,
            assignment_id=assignment.assignment_id, worker_id=self.worker_id,
            tool_id=tool_id, operation_id=operation_id, arguments=arguments,
            requested_at=self._clock(), correlation_id=f"CORR-{grant.mission_id}",
            sequence_number=self._sequence)
        self._sequence += 1
        return self._gateway.execute(request, assignment, grant, worker_signature(self._signer, request))

    def _store_evidence(self, content: dict[str, Any], source: str, assignment: AgentAssignment,
                        receipt_id: str) -> EvidenceItem:
        record_id = str(content.get("id", content.get("indicator", "record")))
        evidence_id = f"EV-{assignment.mission_id}-{self.worker_id}-{receipt_id}-{record_id}"
        if "dataset_id" in content:
            evidence_id = "EV-" + canonical_digest([assignment.assignment_id, receipt_id, record_id])
        item = EvidenceItem(
            evidence_id=evidence_id, source=source, source_type=SourceType.TOOL_RESULT,
            source_record_id=record_id, content=content, integrity_digest=canonical_digest(content),
            timestamp=content.get("timestamp", self._clock().isoformat()),
            provenance=ProvenanceRecord(
                provenance_id=f"PROV-{uuid.uuid4().hex}", origin=f"{source}:{'search' if source == 'log_search' else 'lookup'}",
                source_type=SourceType.TOOL_RESULT, collected_by=self.worker_id, collected_at=self._clock(),
                method="gateway tool call", receipt_id=receipt_id), receipt_id=receipt_id)
        return item
