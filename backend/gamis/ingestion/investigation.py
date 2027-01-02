"""Run a registered dataset through the existing governed worker, gateway, and dual-evidence policy."""
from __future__ import annotations

import time
from collections import defaultdict

from gamis.dual_evidence.models import CaptureBinding, CaseEvidence, Coverage, FamilyRule, Observation, Stance, WitnessAppraisal
from gamis.dual_evidence.policy import assess_evidence, assess_sensitivity
from gamis.llm.provider import OllamaProvider
from gamis.security.digest import canonical_digest
from gamis.security.signing import verify_object

from .models import IngestionError


def evaluate(rt, dataset, case_id, mission_id, focused_event, opposition):
    _, revision, captured = rt.gateway_store.case_snapshot(case_id, mission_id)
    catalog, projections, observations, appraisals = {}, {}, [], []
    collectors, authorized_verifiers, need_witness = defaultdict(set), defaultdict(set), set()
    original_documents = set()
    for source_id, receipt, result in captured:
        verify_object(receipt, rt.keys.trust_store, now=rt.clock())
        if (receipt.mission_id != mission_id or receipt.tool_id != "log_search" or receipt.operation_id != "search"
                or receipt.execution_status.value != "SUCCEEDED" or receipt.result_digest != canonical_digest(result)):
            raise IngestionError("DATASET_GATEWAY_RECEIPT_INVALID")
        for record in result["results"]:
            event = rt.intake.event(record["id"])
            if event.dataset_id != dataset or record != rt.intake.project(event, source_id):
                raise IngestionError("DATASET_OBSERVATION_MISMATCH")
            if event.document_digest not in original_documents:
                rt.intake.document(event.document_digest)
                original_documents.add(event.document_digest)
            projections[(receipt.receipt_id, event.event_id)] = record
            catalog[event.event_id] = event
    for event in sorted(catalog.values(), key=lambda value: value.event_id):
        source = rt.intake.source(dataset, event.source_id)
        historical = rt.intake.receipts(event, case_id, mission_id)
        stance = (Stance.SUPPORTS if event.event_type == focused_event else Stance.OPPOSES
                  if event.event_type in opposition else Stance.CONTEXT)
        binding = None
        if event.family_id is not None:
            collectors[event.family_id].add(event.collector_id)
            if source.requires_witness:
                need_witness.add(event.family_id)
            # Imported receipts sign the original acquisition window, then are scoped here to the active mission.
            for proof in historical:
                authorized_verifiers[event.family_id].add(proof.verifier_id)
            if len({(proof.started_at, proof.ended_at) for proof in historical}) > 1:
                raise IngestionError("CONFLICTING_ACQUISITION_WINDOWS")
            start, end = (historical[0].started_at, historical[0].ended_at) if historical else (event.timestamp, event.timestamp)
            binding = CaptureBinding(mission_id=mission_id, case_id=case_id, record_id=event.event_id,
                record_digest=event.content_digest, collector_id=event.collector_id, capture_version=1,
                started_at=start, ended_at=end)
            for proof in historical:
                appraisals.append(WitnessAppraisal(witness_id=proof.receipt_id, verifier_id=proof.verifier_id,
                    binding=binding, coverage=proof.coverage, accepted=proof.coverage is Coverage.OBSERVED))
        observations.append(Observation(observation_id=event.event_id, family_id=event.family_id, binding=binding,
                                        stance=stance))
    families = tuple(FamilyRule(family_id=family, collector_ids=tuple(sorted(values)),
        verifier_ids=(tuple(sorted(authorized_verifiers[family])) or ("witness-unavailable",))
        if family in need_witness else ()) for family, values in sorted(collectors.items()))
    evidence = CaseEvidence(mission_id=mission_id, case_id=case_id, claim_id="dataset-observation",
                            observations=tuple(observations), appraisals=tuple(appraisals))
    decision = assess_evidence(evidence, families)
    output = {"dataset_id": dataset, "case_id": case_id, "mission_id": mission_id, "revision": revision,
              "policy": "registered-dataset-evidence.v1", "focused_event_type": focused_event,
              "opposing_event_types": list(opposition), "effects_permitted": False,
              "independent_families": list(decision.qualifying_families),
              "dual_evidence": decision.model_dump(mode="json"),
              "evidence": evidence.model_dump(mode="json"),
              "family_rules": [family.model_dump(mode="json") for family in families],
              "sensitivity": [item.model_dump(mode="json") for item in assess_sensitivity(evidence, families)],
              "receipt_ids": [receipt.receipt_id for _, receipt, _ in captured]}
    return output, projections


def prepare_investigation(rt, *, dataset, case_id, host, sources, objective, focused_event, opposition=(),
                          max_tool_calls=None, max_tokens=None):
    if rt.intake is None or rt.worker_mode != "contained":
        raise IngestionError("CONTAINED_DATASET_RUNTIME_REQUIRED")
    if rt.configuration.provider == "ollama" and not isinstance(rt.provider, OllamaProvider):
        raise IngestionError("LOCAL_OLLAMA_PROVIDER_REQUIRED")
    if focused_event in opposition:
        raise IngestionError("CONFLICTING_STANCE_CONFIGURATION")
    grant = rt.create_grant(objective, host, "dataset-only", sources, case_id=case_id, dataset_id=dataset,
                            max_tool_calls=max_tool_calls, max_tokens=max_tokens)

    def after_collect(report, _orchestrator):
        decision, projections = evaluate(rt, dataset, case_id, grant.mission_id, focused_event, opposition)
        traces = {}
        for evidence_id in rt.evidence.list_evidence_ids(mission_id=grant.mission_id):
            item = rt.evidence.get_evidence(evidence_id, purpose="dataset provenance")
            event = rt.intake.event(item.source_record_id)
            receipt = rt.evidence.get_receipt(item.receipt_id)
            projection = projections.get((receipt.receipt_id, event.event_id))
            if projection is None or item.integrity_digest != canonical_digest(projection):
                raise IngestionError("WORKER_OBSERVATION_NOT_RECEIPTED")
            traces[evidence_id] = {"event_id": event.event_id, "batch_id": event.batch_id, "source_id": event.source_id,
                "acquisition_id": event.acquisition_id, "family_id": event.family_id, "document_digest": event.document_digest,
                "original_ref": event.original_ref, "record_id": event.record_id, "receipt_id": receipt.receipt_id}
        claim_sources = {"supervisor": _claim_sources(report.claims, traces)}
        for worker in report.worker_reports:
            claim_sources[worker.worker_role] = _claim_sources(worker.claims, traces)
        decision.update(traces=traces, claim_sources=claim_sources, investigation_status=report.status)
        rt.intake.save_decision(dataset, grant.mission_id, decision)
        return report

    return grant, after_collect


def investigate(rt, *, dataset, case_id, host, sources, objective, focused_event, opposition=()):
    grant, after_collect = prepare_investigation(rt, dataset=dataset, case_id=case_id, host=host, sources=sources,
        objective=objective, focused_event=focused_event, opposition=opposition)
    started = time.monotonic()
    report = rt.execute_grant(grant, objective, host=host, indicator="dataset-only", after_collect=after_collect)
    decision = rt.intake.decision(grant.mission_id)
    authority = rt.mission_store.budget(grant.mission_id)
    tasks = [{"task_id": info["task_id"], "status": info["status"], "error": info["error"]}
             for info in rt.mission_store.tasks(grant.mission_id)]
    artifacts = {"decision": decision, "decision_digest": canonical_digest(decision)} if decision is not None else {}
    return {"report": report.model_dump(mode="json"), **artifacts, "budget": {**authority,
                "gateway": rt.gateway_store.call_usage(grant.mission_id)},
            "tasks": tasks, "elapsed_seconds": round(time.monotonic() - started, 4),
            "audit_verified": rt.ledger.verify_chain().status.value == "VERIFIED"}


def _claim_sources(claims, traces):
    output = []
    for index, claim in enumerate(claims, 1):
        supporting = list(claim.supporting_evidence_ids)
        opposing = list(claim.contradicting_evidence_ids)
        if not set((*supporting, *opposing)) <= traces.keys():
            raise IngestionError("CLAIM_CITATION_WITHOUT_ORIGINAL")
        output.append({"claim_number": index, "supporting_evidence_ids": supporting, "opposing_evidence_ids": opposing})
    return output
