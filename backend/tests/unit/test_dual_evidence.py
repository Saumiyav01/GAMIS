"""Regression cases for source ancestry, historical binding, and the shared last read."""
from datetime import datetime, timezone

import pytest

from gamis.dual_evidence.models import (
    CaptureBinding, CaseEvidence, Coverage, FamilyRule, HistoricalWitnessRead, Observation,
    SourceRead, Stance, WitnessAppraisal, WitnessReference,
)
from gamis.dual_evidence.policy import Premise, assess_evidence, assess_sensitivity, plan_last_read
from gamis.dual_evidence.workflow import ReadOutcome, run_read_trial

NOW = datetime(2026, 12, 27, tzinfo=timezone.utc)
IDENTITY = FamilyRule(family_id="identity", collector_ids=("identity-adapter",))
ENDPOINT = FamilyRule(
    family_id="endpoint", collector_ids=("endpoint-adapter",), verifier_ids=("reviewer",),
)
FAMILIES = (IDENTITY, ENDPOINT)


def observation(family, stance=Stance.SUPPORTS):
    return Observation(
        observation_id=family.family_id,
        stance=stance,
        family_id=family.family_id,
        binding=CaptureBinding(
            mission_id="mission", case_id="case", record_id=family.family_id, record_digest="a" * 64,
            collector_id=family.collector_ids[0], capture_version=1, started_at=NOW, ended_at=NOW,
        ),
    )


def snapshot(*items, appraisals=()):
    return CaseEvidence(
        mission_id="mission", case_id="case", claim_id="claim", observations=items, appraisals=appraisals,
    )


def witness(item, **changes):
    values = {"witness_id": "capture-review", "binding": item.binding, "verifier_id": "reviewer"}
    values.update(changes)
    return WitnessReference(**values)


def appraisal(reference, *, coverage=Coverage.OBSERVED, accepted=True):
    return WitnessAppraisal(**reference.model_dump(), accepted=accepted, coverage=coverage)


def test_copied_observations_need_independent_source_and_negative_read_is_retained():
    copied = Observation(observation_id="summary", stance=Stance.SUPPORTS, derivations=(("identity",),))
    identity = observation(IDENTITY)
    case = snapshot(identity, copied)
    source = SourceRead(query_id="endpoint-read", family_id="endpoint")
    extra = HistoricalWitnessRead(query_id="extra-witness", reference=witness(identity))
    calls = []

    def reader(case, query):
        calls.append(query.query_id)
        return observation(ENDPOINT, Stance.OPPOSES)

    result = run_read_trial(case, FAMILIES, (extra, source), reader, reads_remaining=1)
    assert calls == ["endpoint-read"]
    assert result.before.qualifying_families == ("identity",)
    assert result.outcome is ReadOutcome.RECORDED
    assert result.after.opposing_observations == ("endpoint",)
    assert not result.after.eligible
    assert len(case.observations) == 2


def test_exact_historical_appraisal_admits_second_family_and_detects_sensitivity():
    endpoint = observation(ENDPOINT)
    case = snapshot(observation(IDENTITY), endpoint)
    proof = witness(endpoint)
    query = HistoricalWitnessRead(query_id="historical", reference=proof)

    result = run_read_trial(case, FAMILIES, (query,), lambda *_: appraisal(proof), reads_remaining=1)

    assert result.before.blockers == (Premise.ACQUISITION,)
    assert result.after.eligible
    assert result.after.qualifying_families == ("endpoint", "identity")
    losses = {(item.kind, item.removed_id): item.changed_premises
              for item in assess_sensitivity(result.case, FAMILIES)}
    assert losses["family", "endpoint"] == (Premise.CORROBORATION,)
    assert losses["witness", "capture-review"] == (Premise.ACQUISITION,)


@pytest.mark.parametrize("mode", ["digest", "window", "collector", "version", "verifier", "coverage", "failed"])
def test_appraisal_with_inadequate_binding_or_coverage_cannot_admit_family(mode):
    endpoint = observation(ENDPOINT)
    proof = witness(endpoint)
    binding_changes = {
        "digest": {"record_digest": "b" * 64},
        "window": {"ended_at": NOW.replace(hour=1)},
        "collector": {"collector_id": "other-collector"},
        "version": {"capture_version": 2},
    }
    if mode in binding_changes:
        proof = witness(endpoint, binding=endpoint.binding.model_copy(update=binding_changes[mode]))
    if mode == "verifier":
        proof = witness(endpoint, verifier_id="unregistered")
    case = snapshot(observation(IDENTITY), endpoint, appraisals=(appraisal(
        proof, coverage=Coverage.INCOMPLETE if mode == "coverage" else Coverage.OBSERVED,
        accepted=mode != "failed",
    ),))

    assert assess_evidence(case, FAMILIES).blockers == (Premise.ACQUISITION,)


def test_missing_history_and_unknown_origin_have_no_usable_query():
    endpoint = observation(ENDPOINT)
    unknown = Observation(observation_id="unattributed", stance=Stance.SUPPORTS)
    case = snapshot(endpoint, unknown)
    result = run_read_trial(case, FAMILIES, (), lambda *_: pytest.fail("unexpected read"), reads_remaining=1)

    assert result.outcome is ReadOutcome.SKIPPED
    assert result.after.blockers == (Premise.CORROBORATION, Premise.ACQUISITION)


def test_family_removal_preserves_alternative_derivation_but_drops_joint_derivation():
    identity = observation(IDENTITY)
    endpoint = observation(ENDPOINT)
    case = snapshot(
        identity, endpoint,
        Observation(observation_id="alternative", stance=Stance.OPPOSES,
                    derivations=(("identity",), ("endpoint",))),
        Observation(observation_id="joint", stance=Stance.OPPOSES,
                    derivations=(("identity", "endpoint"),)),
        appraisals=(appraisal(witness(endpoint)),),
    )
    losses = assess_sensitivity(case, FAMILIES)
    assert all(Premise.COUNTEREVIDENCE not in loss.changed_premises
               for loss in losses if loss.kind == "family")
    joint_only = snapshot(identity, endpoint, case.observations[-1], appraisals=case.appraisals)
    assert all(Premise.COUNTEREVIDENCE in loss.changed_premises
               for loss in assess_sensitivity(joint_only, FAMILIES) if loss.kind == "family")


def test_source_tie_break_is_stable_and_budget_zero_never_dispatches():
    case = snapshot(observation(IDENTITY))
    queries = tuple(SourceRead(query_id=qid, family_id="endpoint") for qid in ("b", "a"))
    assert plan_last_read(case, FAMILIES, queries, reads_remaining=1).selected_query_id == "a"
    result = run_read_trial(case, FAMILIES, queries, lambda *_: pytest.fail("budget exhausted"), reads_remaining=0)
    assert result.outcome is ReadOutcome.SKIPPED
    assert result.plan.selected_query_id is None


@pytest.mark.parametrize("outcome", [ReadOutcome.UNAVAILABLE, ReadOutcome.TIMED_OUT, ReadOutcome.REJECTED])
def test_failed_follow_up_is_consumed_without_retry(outcome):
    endpoint = observation(ENDPOINT)
    case = snapshot(observation(IDENTITY), endpoint)
    query = HistoricalWitnessRead(query_id="historical", reference=witness(endpoint))
    calls = []

    def reader(*_):
        calls.append(1)
        if outcome is ReadOutcome.TIMED_OUT:
            raise TimeoutError
        if outcome is ReadOutcome.REJECTED:
            return appraisal(witness(endpoint, witness_id="other-witness"))
        return None

    result = run_read_trial(case, FAMILIES, (query,), reader, reads_remaining=1)
    assert calls == [1]
    assert result.outcome is outcome
    assert result.case == case
    assert not result.after.eligible


def test_permitted_source_without_witness_requirement_can_satisfy_evidence_policy():
    case = snapshot(observation(IDENTITY))
    endpoint = FamilyRule(family_id="endpoint", collector_ids=("endpoint-adapter",))
    query = SourceRead(query_id="endpoint-read", family_id="endpoint")

    result = run_read_trial(
        case, (IDENTITY, endpoint), (query,), lambda *_: observation(endpoint), reads_remaining=1,
    )

    assert result.outcome is ReadOutcome.RECORDED
    assert result.after.eligible


def test_one_acquired_record_cannot_be_relabelled_to_create_another_family():
    identity = observation(IDENTITY)
    duplicate = identity.model_copy(update={"observation_id": "duplicate", "family_id": "endpoint"})

    with pytest.raises(ValueError, match="one acquired record cannot belong to multiple families"):
        snapshot(identity, duplicate)
