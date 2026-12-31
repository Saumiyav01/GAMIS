"""Planner: smallest-set source selection, the always-read change schedule, role split and end-to-end runs."""
import pytest

from gamis.aggregation.gating import ClaimType, TypedClaim, evaluate, records_from_seed
from gamis.aggregation.planner import (catalog_from_seed, distribute_to_roles, plan_sources, projected_families)
from gamis.evaluation.loader import load_all
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import LocalRuntime
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, WORKER_TOOL_CALL_CAP

HOST, INDICATOR = "ws-07", "203.0.113.61"
EVENTS = [e for e in load_all()["logs"] if e["host"] == HOST]
CATALOG = catalog_from_seed(EVENTS, host=HOST)
LOGIN, PROGRAM = ClaimType.LOGIN, ClaimType.PROGRAM


def test_catalog_is_built_from_trusted_metadata():
    assert set(CATALOG) == {"idp", "fwd", "dash", "edr", "chg", "ckpt"}
    assert {s: CATALOG[s].lineage for s in CATALOG} == {
        "idp": {"idp"}, "fwd": {"fwd", "idp"}, "dash": {"dash", "idp", "fwd"}, "edr": {"edr"},
        "chg": {"chg"}, "ckpt": {"ckpt"}}
    assert {s: CATALOG[s].label for s in CATALOG} == {"idp": "idp", "fwd": "idp", "dash": "idp", "edr": "edr",
                                                      "chg": "chg", "ckpt": "ckpt"}
    assert CATALOG["edr"].requires_witness and CATALOG["ckpt"].covers == {"edr"} and CATALOG["chg"].is_schedule


# 1. copied/derived sources are skipped when an independent root exists
def test_login_plan_selects_roots_and_skips_copies():
    plan = plan_sources(LOGIN, CATALOG)
    assert plan.status == "raisable" and (plan.k_now, plan.k_projected) == (0, 2)
    assert set(plan.reads) == {"idp", "edr", "ckpt", "chg"}
    assert plan.skipped["fwd"] == "dominated_by:idp" and plan.skipped["dash"] == "dominated_by:idp"
    assert len(plan.reads) <= CASE_TOOL_CALL_CAP


def test_copy_is_never_chosen_over_its_root():
    assert "fwd" not in plan_sources(LOGIN, CATALOG).reads and "dash" not in plan_sources(LOGIN, CATALOG).reads


def test_already_counted_family_is_not_read_again():
    plan = plan_sources(LOGIN, CATALOG, read_sources={"idp", "chg"})
    assert set(plan.reads) == {"edr", "ckpt"}
    assert plan.skipped["fwd"] == "lineage_already_counted:idp"


def test_witness_only_raise_reads_just_the_receipt():
    plan = plan_sources(LOGIN, CATALOG, read_sources={"idp", "edr", "chg"})  # edr read but unwitnessed: k = 1
    assert plan.k_now == 1 and plan.reads == ("ckpt",) and plan.k_projected == 2


# 2. the change schedule is always included while unread
@pytest.mark.parametrize("claim_type", [LOGIN, PROGRAM])
def test_change_schedule_always_included_when_unread(claim_type):
    assert plan_sources(claim_type, CATALOG).reads[0] == "chg"


def test_change_schedule_included_even_when_k_cannot_reach_target():
    plan = plan_sources(PROGRAM, CATALOG)
    assert plan.status == "cannot_raise" and plan.reads == ("chg",)


def test_change_schedule_omitted_once_read():
    assert "chg" not in plan_sources(LOGIN, CATALOG, read_sources={"chg"}).reads
    assert plan_sources(PROGRAM, CATALOG, read_sources={"chg"}).reads == ()


# 3. no unnecessary reads when k is met or unreachable
def test_k_already_met_reads_nothing_beyond_the_schedule():
    done = {"idp", "edr", "ckpt"}
    assert plan_sources(LOGIN, CATALOG, read_sources=done).reads == ("chg",)
    plan = plan_sources(LOGIN, CATALOG, read_sources=done | {"chg"})
    assert plan.status == "satisfied" and plan.reads == ()
    assert all(plan.skipped[s] for s in ("fwd", "dash"))


def test_unreachable_k_reads_only_the_schedule():
    copies_only = {s: i for s, i in CATALOG.items() if s in {"idp", "fwd", "dash", "chg"}}
    plan = plan_sources(LOGIN, copies_only)
    assert plan.status == "cannot_raise" and plan.reads == ("chg",)


def test_budget_limits_the_plan_but_keeps_the_schedule():
    plan = plan_sources(LOGIN, CATALOG, remaining_calls=3)
    assert plan.status == "budget_limited" and plan.reads == ("chg",)
    assert plan_sources(LOGIN, CATALOG, remaining_calls=0).reads == ()
    assert plan_sources(LOGIN, CATALOG, remaining_calls=4).status == "raisable"


def test_min_families_target_is_respected():
    plan = plan_sources(LOGIN, CATALOG, min_families=1)
    assert plan.reads == ("chg", "idp") and plan.k_projected == 1


# 4. agreement with gating.evaluate
def _claim(ids):
    return TypedClaim.from_model_output({"claim_id": "C", "claim_type": "login", "subject": "erin",
                                         "supporting_evidence_ids": list(ids)})


def _login_support(records, sources):
    return [r.record_id for r in records.values() if r.source in sources and r.event_type.startswith("login")]


def test_planned_reads_agree_with_gating_on_k_and_eligibility():
    all_records = records_from_seed(EVENTS)
    plan = plan_sources(LOGIN, CATALOG)
    planned = {rid: r for rid, r in all_records.items() if r.source in set(plan.reads)}
    full = evaluate(_claim(_login_support(all_records, set(CATALOG))), all_records)
    got = evaluate(_claim(_login_support(planned, set(plan.reads))), planned)
    assert (got.k, got.eligible) == (full.k, full.eligible) == (2, True)
    assert projected_families(plan.reads, CATALOG, LOGIN) == frozenset(got.families)


def test_unreachable_plan_agrees_with_gating_ineligible():
    all_records = records_from_seed(EVENTS)
    program_ids = [r.record_id for r in all_records.values() if r.event_type == "process_start"]
    full = evaluate(TypedClaim.from_model_output({"claim_type": "program", "subject": "updater.exe",
                                                  "supporting_evidence_ids": program_ids}), all_records)
    assert not full.eligible and plan_sources(PROGRAM, CATALOG).status == "cannot_raise"


@pytest.mark.parametrize("read", [(), ("idp",), ("idp", "edr"), ("idp", "edr", "ckpt"), ("fwd", "dash")])
def test_projected_families_match_gating_for_any_read_set(read):
    all_records = records_from_seed(EVENTS)
    sub = {rid: r for rid, r in all_records.items() if r.source in set(read)}
    ids = _login_support(sub, set(read))
    expected = set(evaluate(_claim(ids), sub).families) if ids else set()
    assert set(projected_families(read, CATALOG, LOGIN)) == expected


# 5. role distribution
def test_distribution_sends_schedule_and_receipts_to_verifier():
    split = distribute_to_roles(plan_sources(LOGIN, CATALOG).reads, CATALOG)
    assert set(split["responder"]) == {"chg", "ckpt"}
    assert sorted(split["evidence-reader"] + split["intel-analyst"]) == ["edr", "idp"]
    flat = [s for v in split.values() for s in v]
    assert len(flat) == len(set(flat)) <= CASE_TOOL_CALL_CAP
    assert all(len(v) <= WORKER_TOOL_CALL_CAP for v in split.values())


def test_distribution_omits_roles_with_nothing_to_read():
    assert distribute_to_roles(("chg",), CATALOG) == {"responder": ("chg",)}
    assert distribute_to_roles((), CATALOG) == {}


# 6. end to end through the real gateway
@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    with LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                      provider=MockProvider()) as rt:
        yield rt


def test_submit_planned_login_runs_four_reads_under_source_separation(runtime):
    report = runtime.submit_planned(LOGIN, host=HOST, indicator=INDICATOR)
    assert report.status == "complete" and report.receipt_count == 4
    by_role = {w.worker_role: w for w in report.worker_reports}
    sources = {e["id"]: e["source"] for e in EVENTS}
    assert {sources[i] for i in by_role["responder"].source_record_ids} == {"chg", "ckpt"}
    assert {sources[i] for r in ("evidence-reader", "intel-analyst")
            for i in by_role[r].source_record_ids} == {"idp", "edr"}
    assert all(len(w.receipt_ids) <= WORKER_TOOL_CALL_CAP for w in report.worker_reports)


def test_submit_planned_program_runs_with_only_the_schedule_read(runtime):
    report = runtime.submit_planned(PROGRAM, host=HOST, indicator=INDICATOR)
    assert report.status == "complete" and report.receipt_count == 1
    assert [w.worker_role for w in report.worker_reports] == ["responder"]
    assert report.worker_reports[0].source_record_ids == ("L-019",)
    tasks = {t["task_id"]: t["status"] for t in runtime.mission_store.tasks(report.mission_id)}
    assert tasks == {"verification": "COMPLETED"}  # reader/analyst tasks were never created: zero budget
