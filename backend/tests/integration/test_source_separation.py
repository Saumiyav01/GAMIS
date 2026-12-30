"""Step 3: disjoint worker sources, gateway source-scope denial, and the 3-per-worker / 8-per-case hard caps."""
import pytest

from gamis.agents.models import MissionTask
from gamis.gateway import AuthorizationDenied, BudgetExceeded
from gamis.evaluation.loader import load_all
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import LocalRuntime
from gamis.schemas.separation import (CASE_TOOL_CALL_CAP, ENG07_SOURCES_BY_ROLE, WORKER_TOOL_CALL_CAP,
                                      validate_source_split)

ROLES = ("evidence-reader", "intel-analyst", "responder")
HOST, INDICATOR = "ws-07", "203.0.113.61"


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    with LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                      provider=MockProvider()) as rt:
        yield rt


def _task(role):
    return MissionTask(task_id=f"t-{role}", worker_role=role, objective="Read assigned sources.",
                       success_criteria=("done",), depends_on=())


def _issue(rt, grant, role):
    orchestrator = rt._orchestrator(grant)
    return orchestrator.workers[role], orchestrator.supervisor.issue_assignment(_task(role), grant)


def test_default_split_is_disjoint_and_within_caps():
    validate_source_split(ENG07_SOURCES_BY_ROLE, ROLES)
    flat = [s for sources in ENG07_SOURCES_BY_ROLE.values() for s in sources]
    assert len(flat) == len(set(flat)) <= CASE_TOOL_CALL_CAP
    assert "chg" in flat  # the change schedule is always assigned
    assert (WORKER_TOOL_CALL_CAP, CASE_TOOL_CALL_CAP) == (3, 8)


@pytest.mark.parametrize("split,match", [
    ({"evidence-reader": ("idp",), "responder": ("idp",)}, "disjoint"),
    ({"evidence-reader": ("a", "b", "c", "d")}, "per-worker cap"),
    ({"evidence-reader": ("a", "b", "c"), "intel-analyst": ("d", "e", "f"), "responder": ("g", "h", "i")},
     "per-case cap"),
    ({"hacker": ("idp",)}, "unknown worker role"),
    ({"evidence-reader": ("idp:fwd",)}, "must not contain"),
])
def test_invalid_splits_are_rejected(split, match):
    with pytest.raises(ValueError, match=match):
        validate_source_split(split, ROLES)


def test_runtime_refuses_overlapping_split(runtime):
    with pytest.raises(ValueError, match="disjoint"):
        runtime.create_grant("x", HOST, INDICATOR, {"evidence-reader": ("idp",), "responder": ("idp",)})


def test_mission_runs_with_each_worker_reading_only_its_own_sources(runtime):
    report = runtime.submit(host=HOST, indicator=INDICATOR, sources_by_role=ENG07_SOURCES_BY_ROLE)
    assert report.status == "complete"
    by_role = {w.worker_role: w for w in report.worker_reports}
    events = {e["id"]: e for e in load_all()["logs"]}
    for role, sources in ENG07_SOURCES_BY_ROLE.items():
        seen = {events[rid]["source"] for rid in by_role[role].source_record_ids}
        assert seen <= set(sources), (role, seen)
        assert len(by_role[role].receipt_ids) <= WORKER_TOOL_CALL_CAP
    assert report.receipt_count <= CASE_TOOL_CALL_CAP
    assert report.receipt_count == sum(len(s) for s in ENG07_SOURCES_BY_ROLE.values())


def test_assignments_carry_only_their_roles_sources_and_capped_budgets(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    assert grant.global_resource_limits.max_tool_calls == CASE_TOOL_CALL_CAP
    orchestrator = runtime._orchestrator(grant)
    for role, sources in ENG07_SOURCES_BY_ROLE.items():
        assignment = orchestrator.supervisor.issue_assignment(_task(role), grant)
        mine = {e.selector for e in assignment.authorized_scope if e.resource_type == "source"}
        assert mine == {f"{role}:{s}" for s in sources}
        assert assignment.resource_limits.max_tool_calls == len(sources) <= WORKER_TOOL_CALL_CAP


def test_gateway_denies_and_audits_out_of_scope_source(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    worker, assignment = _issue(runtime, grant, "responder")  # may read only "chg"
    with pytest.raises(AuthorizationDenied, match="not assigned"):
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "idp"})
    with pytest.raises(AuthorizationDenied, match="must name the source"):
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST})
    codes = " ".join(str(e.event_payload) for e in runtime.ledger.iter_events())
    assert "SOURCE_OUT_OF_SCOPE" in codes and "SOURCE_REQUIRED" in codes
    # the permitted source still works, and only returns that source's records
    ok = worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "chg"})
    assert [r["id"] for r in ok.result["results"]] == ["L-019"]


def test_gateway_ignores_other_roles_scope_entries(runtime):
    # even a worker assigned entries of another role cannot read them: the gateway matches the role prefix
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    worker, assignment = _issue(runtime, grant, "intel-analyst")
    with pytest.raises(AuthorizationDenied):
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "chg"})


def test_fourth_call_for_a_worker_is_denied_by_hard_cap(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    worker, assignment = _issue(runtime, grant, "evidence-reader")  # three sources, so three calls
    for source in ENG07_SOURCES_BY_ROLE["evidence-reader"]:
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": source})
    with pytest.raises(BudgetExceeded):
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "idp"})


def test_legacy_mission_stays_within_caps(runtime):
    report = runtime.submit()
    assert report.status == "complete"
    assert report.receipt_count <= CASE_TOOL_CALL_CAP
    assert all(len(w.receipt_ids) <= WORKER_TOOL_CALL_CAP for w in report.worker_reports)


def test_roles_without_sources_are_pruned_with_dependencies_rewired(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, {"responder": ("chg",)})
    supervisor = runtime._orchestrator(grant).supervisor
    plan = supervisor.decompose("Assess the login.")
    pruned = supervisor.prune_unassigned_roles(plan, grant)
    assert [t.worker_role for t in pruned.tasks] == ["responder"] and pruned.tasks[0].depends_on == ()
    with pytest.raises(ValueError, match="no sources assigned"):  # direct issue for an empty role is still refused
        supervisor.issue_assignment(plan.tasks[0], grant)
    # a full 3-role split and a legacy (unscoped) grant are left untouched
    full = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    assert supervisor.prune_unassigned_roles(plan, full) == plan
    assert supervisor.prune_unassigned_roles(plan, runtime.create_grant("x", HOST, INDICATOR)) == plan


def test_pruned_mission_still_denies_out_of_scope_sources(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, {"responder": ("chg",)})
    worker, assignment = _issue(runtime, grant, "responder")
    assert assignment.resource_limits.max_tool_calls == 1
    with pytest.raises(AuthorizationDenied, match="not assigned"):
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "idp"})
    with pytest.raises(AuthorizationDenied, match="must name the source"):
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST})
