"""Evaluate receipted synthetic observations using historical witness declarations.

The witness declaration is an independently supplied fixture. Its capture identity is
fixed before the mission. A trusted local appraisal scopes it to the current mission.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gamis.aggregation.conflicts import SCHEDULE_EVENT, schedule_conflicts
from gamis.aggregation.gating import ClaimType, EvidenceRecord, SUPPORTING_EVENTS
from gamis.dual_evidence.models import (CaptureBinding, CaseEvidence, Coverage, FamilyRule, HistoricalWitnessRead,
                                        Observation, PremiseRead, SourceRead, Stance, WitnessAppraisal,
                                        WitnessReference)
from gamis.dual_evidence.policy import EvidenceDecision, assess_evidence
from gamis.schemas.common import Count, Flag, Identifier, Sha256Hex, StrictModel, UtcDatetime
from gamis.security.digest import canonical_digest


class HistoricalCapture(StrictModel):
    witness_id: Identifier
    verifier_id: Identifier
    witness_digest: Sha256Hex
    case_ids: tuple[Identifier, ...]
    record_id: Identifier
    record_digest: Sha256Hex
    collector_id: Identifier
    capture_version: Count
    started_at: UtcDatetime
    ended_at: UtcDatetime
    coverage: Coverage
    accepted: Flag

    def reference(self, case_id: str, mission_id: str) -> WitnessReference:
        return WitnessReference(witness_id=self.witness_id, verifier_id=self.verifier_id, binding=CaptureBinding(
            case_id=case_id, mission_id=mission_id,
            **self.model_dump(include=set(CaptureBinding.model_fields) - {"case_id", "mission_id"})))


@dataclass(frozen=True)
class CaseEvaluation:
    evidence: CaseEvidence
    families: tuple[FamilyRule, ...]
    decision: EvidenceDecision
    queries: tuple[PremiseRead, ...]
    gating: dict[str, Any]


def evaluate_case(*, case_id: str, mission_id: str, host: str, subject: str, claim_type: ClaimType,
                  read_records: list[dict], fixture_records: list[dict], completed_sources: set[str],
                  premise_sources: tuple[str, ...], historical: tuple[HistoricalCapture, ...]) -> CaseEvaluation:
    fixtures = {record["id"]: record for record in fixture_records if record.get("host") == host}
    catalog = {rid: EvidenceRecord.from_trusted(record) for rid, record in fixtures.items()}
    records = {}
    invalid = set()
    for record in read_records:
        rid = record["id"]
        fixture = fixtures.get(rid)
        # Lineage, entity and schedule semantics are controlled fixture metadata.
        if fixture is not None and all(record.get(key) == fixture.get(key) for key in (
                "source", "depends_on", "event_type", "requires_witness", "host", "user",
                "timestamp", "window_start", "window_end")):
            records.setdefault(rid, record)
            if records[rid] != record:
                raise ValueError("conflicting captures use the same fixture record identifier")
        else:
            invalid.add(rid)
    actor = subject.rpartition("@")[0]
    supporting = {rid for rid, record in records.items()
                  if record["event_type"] in SUPPORTING_EVENTS[claim_type] and record.get("user") == actor}
    opposing = set(schedule_conflicts((records[rid] for rid in sorted(supporting)), records.values()))
    retained = tuple(item for item in historical if case_id in item.case_ids and item.record_id in catalog)
    family_collectors: dict[str, set[str]] = {}
    family_verifiers: dict[str, set[str]] = {}
    for rec in catalog.values():
        if rec.family is None or rec.is_receipt:
            continue
        family_collectors.setdefault(rec.family, set()).add(rec.source)
        if rec.requires_witness:
            # A missing independent verifier must keep the family pending.
            verifiers = {item.verifier_id for item in retained if item.record_id == rec.record_id
                         and catalog.get(item.witness_id) is not None
                         and catalog[item.witness_id].is_receipt
                         and catalog[item.witness_id].family is not None
                         and catalog[item.witness_id].family != rec.family
                         and catalog[item.witness_id].source == item.verifier_id}
            family_verifiers.setdefault(rec.family, set()).update(verifiers or {"unavailable-verifier"})
    families = tuple(FamilyRule(family_id=family, collector_ids=tuple(sorted(collectors)),
                                verifier_ids=tuple(sorted(family_verifiers.get(family, ()))))
                     for family, collectors in sorted(family_collectors.items()))
    observations = []
    for rid, record in sorted(records.items()):
        rec = catalog[rid]
        if rec.is_receipt:
            continue
        stance = Stance.SUPPORTS if rid in supporting else Stance.OPPOSES if rid in opposing else Stance.CONTEXT
        binding = None if rec.family is None else CaptureBinding(
            mission_id=mission_id, case_id=case_id, record_id=rid, record_digest=canonical_digest(record),
            collector_id=rec.source, capture_version=record.get("capture_version", 1),
            started_at=record["timestamp"], ended_at=record["timestamp"])
        observations.append(Observation(observation_id=rid, stance=stance, family_id=rec.family, binding=binding))

    appraisals = []
    queries: list[PremiseRead] = []
    for item in retained:
        witness = catalog.get(item.witness_id)
        if not (witness and witness.is_receipt and witness.family is not None
                and witness.family != catalog[item.record_id].family and witness.source == item.verifier_id):
            continue
        reference = item.reference(case_id, mission_id)
        found = records.get(item.witness_id)
        if found is not None and canonical_digest(found) == item.witness_digest:
            appraisals.append(WitnessAppraisal(**reference.model_dump(), coverage=item.coverage, accepted=item.accepted))
        elif witness.source in premise_sources and witness.source not in completed_sources:
            queries.append(HistoricalWitnessRead(query_id=f"{witness.source}.{item.witness_id}", reference=reference))

    for source in sorted(set(premise_sources) - completed_sources):
        candidate = next((rec for rid, rec in catalog.items() if rec.source == source and rec.family is not None
                          and not rec.requires_witness and not rec.is_receipt
                          and rec.event_type in SUPPORTING_EVENTS[claim_type] and fixtures[rid].get("user") == actor), None)
        if candidate is not None:
            queries.append(SourceRead(query_id=f"{source}.source", family_id=candidate.family))

    evidence = CaseEvidence(mission_id=mission_id, case_id=case_id, claim_id="C1",
                            observations=tuple(observations), appraisals=tuple(appraisals))
    decision = assess_evidence(evidence, families)
    schedule_sources = {rec.source for rec in catalog.values() if rec.event_type == SCHEDULE_EVENT}
    deficits = [{"acquisition": "missing_acquisition_witness", "corroboration": "insufficient_independent_families",
                 "counterevidence": "unresolved_counterevidence"}[reason] for reason in decision.blockers]
    schedules = {rid for rid, rec in catalog.items() if rec.event_type == SCHEDULE_EVENT}
    if not schedules or not schedules <= records.keys() or not schedule_sources <= completed_sources:
        deficits.append("change_schedule_unavailable")
    if invalid:
        deficits.append("unknown_or_mismatched_capture")
    unknown = sorted(rid for rid in supporting if catalog[rid].family is None)
    if unknown:
        deficits.append("unknown_ancestry")
    gating = {
        "claim": {"claim_id": "C1", "claim_type": claim_type.value, "subject": subject,
                  "supporting_record_ids": sorted(supporting), "contradicting_record_ids": sorted(opposing)},
        "eligible": decision.eligible and not invalid and "change_schedule_unavailable" not in deficits,
        "k": len(decision.qualifying_families), "families": list(decision.qualifying_families),
        "contradictions": sorted(opposing), "deficits": deficits, "unknown_ancestry": unknown,
        "unwitnessed_families": sorted({catalog[rid].family for rid in decision.pending_observations}),
    }
    return CaseEvaluation(evidence, families, decision, tuple(queries), gating)
