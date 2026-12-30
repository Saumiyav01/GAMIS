"""Evaluate evidence premises and choose a follow-up without executing it."""
from __future__ import annotations

from enum import StrEnum
from itertools import chain
from typing import Literal

from gamis.schemas.common import Identifier, StrictModel, require_unique

from .models import (
    CaseEvidence, Coverage, FamilyRule, PremiseRead, SourceRead, Stance, WitnessAppraisal,
)


class Premise(StrEnum):
    CORROBORATION = "corroboration"
    ACQUISITION = "acquisition"
    COUNTEREVIDENCE = "counterevidence"


class EvidenceDecision(StrictModel):
    qualifying_families: tuple[Identifier, ...]
    pending_observations: tuple[Identifier, ...]
    opposing_observations: tuple[Identifier, ...]
    blockers: tuple[Premise, ...]

    @property
    def eligible(self) -> bool:
        """Whether the evidence premises hold for this snapshot."""
        return not self.blockers


class Sensitivity(StrictModel):
    kind: Literal["family", "witness"]
    removed_id: Identifier
    changed_premises: tuple[Premise, ...]


class ReadAssessment(StrictModel):
    query_id: Identifier
    addressed_premises: tuple[Premise, ...]


class ReadPlan(StrictModel):
    selected_query_id: Identifier | None
    candidates: tuple[ReadAssessment, ...]


def _evaluate(
    case: CaseEvidence,
    rules: dict[str, FamilyRule],
    appraisals: tuple[WitnessAppraisal, ...],
    *,
    removed_family: str | None = None,
) -> EvidenceDecision:
    witnessed = {
        (item.binding, item.verifier_id) for item in appraisals
        if item.accepted and item.coverage is Coverage.OBSERVED
    }
    # Maintain parallel ancestry for records with and without the witness requirement.
    present: set[str] = set()
    potential: dict[str, set[str]] = {}
    admitted: dict[str, set[str]] = {}
    supporting: set[str] = set()
    possible: set[str] = set()
    pending: list[str] = []
    opposing: list[str] = []

    for item in case.observations:
        oid = item.observation_id
        if removed_family is not None and item.family_id == removed_family:
            continue
        if item.derivations:
            paths = [group for group in item.derivations if present.issuperset(group)]
            if not paths:
                continue
            for ancestry in (potential, admitted):
                ancestry[oid] = set().union(*(
                    set().union(*(ancestry[parent] for parent in group))
                    for group in paths if all(ancestry[parent] for parent in group)
                ))
        else:
            potential[oid] = set()
            admitted[oid] = set()
            rule = rules.get(item.family_id) if item.family_id is not None else None
            if rule is not None and item.binding is not None and item.binding.collector_id in rule.collector_ids:
                potential[oid].add(rule.family_id)
                if not rule.verifier_ids or any(
                    (item.binding, verifier) in witnessed for verifier in rule.verifier_ids
                ):
                    admitted[oid].add(rule.family_id)
        present.add(oid)
        if item.stance is Stance.OPPOSES:
            opposing.append(oid)
        if item.stance is Stance.SUPPORTS:
            supporting.update(admitted[oid])
            possible.update(potential[oid])
            if potential[oid] - admitted[oid]:
                pending.append(oid)

    blockers: list[Premise] = []
    if len(supporting) < 2:
        if len(possible) < 2:
            blockers.append(Premise.CORROBORATION)
        if possible - supporting:
            blockers.append(Premise.ACQUISITION)
    if opposing:
        blockers.append(Premise.COUNTEREVIDENCE)
    return EvidenceDecision(
        qualifying_families=tuple(sorted(supporting)),
        pending_observations=tuple(sorted(pending)),
        opposing_observations=tuple(sorted(opposing)),
        blockers=tuple(blockers),
    )


def _registered_families(families: tuple[FamilyRule, ...]) -> dict[str, FamilyRule]:
    require_unique(families, "registered family", key=lambda rule: rule.family_id)
    return {rule.family_id: rule for rule in families}


def assess_evidence(case: CaseEvidence, families: tuple[FamilyRule, ...]) -> EvidenceDecision:
    return _evaluate(case, _registered_families(families), case.appraisals)


def assess_sensitivity(case: CaseEvidence, families: tuple[FamilyRule, ...]) -> tuple[Sensitivity, ...]:
    rules = _registered_families(families)
    actual = set(_evaluate(case, rules, case.appraisals).blockers)
    family_losses = (
        ("family", family, _evaluate(case, rules, case.appraisals, removed_family=family))
        for family in sorted(rules)
    )
    witness_losses = (
        ("witness", witness.witness_id, _evaluate(
            case, rules, tuple(other for other in case.appraisals if other != witness),
        ))
        for witness in sorted(case.appraisals, key=lambda appraisal: appraisal.witness_id)
    )
    return tuple(
        Sensitivity(kind=kind, removed_id=removed_id, changed_premises=changed)
        for kind, removed_id, simulated in chain(family_losses, witness_losses)
        if (changed := tuple(sorted(actual.symmetric_difference(simulated.blockers))))
    )


def plan_last_read(
    case: CaseEvidence,
    families: tuple[FamilyRule, ...],
    permitted_queries: tuple[PremiseRead, ...],
    *,
    reads_remaining: Literal[0, 1],
) -> ReadPlan:
    """Rank permitted query manifests using only information available before the read."""
    if type(reads_remaining) is not int or reads_remaining not in (0, 1):
        raise ValueError("the last-read budget must be zero or one")
    require_unique(permitted_queries, "query", key=lambda query: query.query_id)
    rules = _registered_families(families)
    actual = _evaluate(case, rules, case.appraisals)
    held_witnesses = {item.witness_id for item in case.appraisals}
    candidates: list[ReadAssessment] = []

    for query in sorted(permitted_queries, key=lambda item: item.query_id):
        addressed: set[Premise] = set()
        if isinstance(query, SourceRead):
            if (
                query.family_id in rules
                and query.family_id not in actual.qualifying_families
                and len(actual.qualifying_families) < 2
            ):
                addressed.add(Premise.CORROBORATION)
        elif query.reference.witness_id not in held_witnesses and Premise.ACQUISITION in actual.blockers:
            # A positive hypothetical appraisal must actually improve the admissible evidence.
            hypothetical = WitnessAppraisal(
                **query.reference.model_dump(), coverage=Coverage.OBSERVED, accepted=True,
            )
            scenario = _evaluate(case, rules, (*case.appraisals, hypothetical))
            if scenario.qualifying_families != actual.qualifying_families:
                addressed.add(Premise.ACQUISITION)
        candidates.append(ReadAssessment(query_id=query.query_id, addressed_premises=tuple(sorted(addressed))))

    useful = [candidate for candidate in candidates if candidate.addressed_premises]
    useful.sort(key=lambda item: (-len(item.addressed_premises), item.query_id))
    return ReadPlan(
        selected_query_id=useful[0].query_id if reads_remaining and useful else None,
        candidates=tuple(candidates),
    )
