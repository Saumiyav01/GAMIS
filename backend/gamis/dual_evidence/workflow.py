"""Run a single read against a scoped, trusted adapter in an in-process trial."""
from __future__ import annotations

from enum import StrEnum
from typing import Literal, Protocol

from gamis.schemas.common import StrictModel

from .models import CaseEvidence, FamilyRule, Observation, PremiseRead, SourceRead, WitnessAppraisal
from .policy import EvidenceDecision, ReadPlan, assess_evidence, plan_last_read


class PremiseReader(Protocol):
    def __call__(self, case: CaseEvidence, query: PremiseRead) -> Observation | WitnessAppraisal | None:
        """Dispatch the permitted query. Return None if its evidence is unavailable."""
        ...


class ReadOutcome(StrEnum):
    SKIPPED = "skipped"
    RECORDED = "recorded"
    UNAVAILABLE = "unavailable"
    TIMED_OUT = "timed_out"
    REJECTED = "rejected"


class TrialResult(StrictModel):
    case: CaseEvidence
    before: EvidenceDecision
    after: EvidenceDecision
    plan: ReadPlan
    outcome: ReadOutcome


def _record_result(
    case: CaseEvidence,
    query: PremiseRead,
    result: Observation | WitnessAppraisal,
    families: tuple[FamilyRule, ...],
) -> CaseEvidence:
    update = case.model_dump(mode="python")
    if isinstance(query, SourceRead):
        if not isinstance(result, Observation):
            raise ValueError("source read requires an observation")
        result = result.revalidate()
        rule = next(family for family in families if family.family_id == query.family_id)
        if (
            result.family_id != query.family_id
            or result.binding is None
            or result.binding.collector_id not in rule.collector_ids
        ):
            raise ValueError("source result falls outside the registered acquisition scope")
        update["observations"] += (result,)
    else:
        if not isinstance(result, WitnessAppraisal):
            raise ValueError("historical witness read requires an appraisal")
        result = result.revalidate()
        reference = query.reference
        if (
            result.witness_id != reference.witness_id
            or result.verifier_id != reference.verifier_id
            or result.binding != reference.binding
        ):
            raise ValueError("appraisal does not match the selected historical witness")
        update["appraisals"] += (result,)
    return CaseEvidence.model_validate(update)


def run_read_trial(
    case: CaseEvidence,
    families: tuple[FamilyRule, ...],
    permitted_queries: tuple[PremiseRead, ...],
    reader: PremiseReader,
    *,
    reads_remaining: Literal[0, 1],
) -> TrialResult:
    """Select and dispatch at most one query. The result carries evidence eligibility only."""
    before = assess_evidence(case, families)
    plan = plan_last_read(case, families, permitted_queries, reads_remaining=reads_remaining)
    updated = case
    outcome = ReadOutcome.SKIPPED
    if plan.selected_query_id is not None:
        query = next(item for item in permitted_queries if item.query_id == plan.selected_query_id)
        try:
            result = reader(case, query)
            if result is None:
                outcome = ReadOutcome.UNAVAILABLE
            else:
                updated = _record_result(case, query, result, families)
                outcome = ReadOutcome.RECORDED
        except TimeoutError:
            outcome = ReadOutcome.TIMED_OUT
        except ValueError:
            outcome = ReadOutcome.REJECTED
    return TrialResult(
        case=updated, before=before, after=assess_evidence(updated, families), plan=plan, outcome=outcome,
    )
