"""Step 5: supervisor-only case_action with ACTION grants, 15-minute expiry, human approval for isolate,
operation_id idempotency and expected_version fencing, all through the real gateway."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from gamis.agents.models import MissionTask
from gamis.aggregation.gating import ClaimType
from gamis.gateway import ActionDenied, AuthorizationDenied, BudgetExceeded, DuplicateAction, GatewayStore, worker_signature
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import ROLE_TO_WORKER, LocalRuntime
from gamis.schemas.action import ACTION_GRANT_TTL, ActionGrant
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, ENG07_SOURCES_BY_ROLE
from gamis.schemas.tools import ToolRequest
from gamis.security.signing import verify_object

CASE, MISSION = "ENG-07", "MIS-eng07-actions"
HOST, INDICATOR = "ws-07", "203.0.113.61"
ALL = ("review", "restrict", "isolate")


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")
    with LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                      provider=MockProvider()) as rt:
        yield rt


def act(rt, action, *, grant=None, version=1, op="op-1", mission=MISSION, case=CASE):
    return rt.action_supervisor().request_case_action(
        mission_id=mission, case_id=case, action=action, justification_ref="BND-ENG07-gating",
        expected_version=version, operation_id=op, action_grant_id=None if grant is None else grant.grant_id)


def decisions(rt):
    return [(str(e.event_payload["decision"]), tuple(e.event_payload["reason_codes"]))
            for e in rt.ledger.iter_events() if e.event_type.value == "AUTHORIZATION_DECISION"]


def audited(rt, code, *, allowed=False):
    want = "ALLOW" if allowed else "DENY"
    return any(decision.endswith(want) and code in codes for decision, codes in decisions(rt))


def case(rt):
    return rt.gateway_store.case_state(CASE)


def effects(rt):
    return rt.gateway_store.case_effects(CASE)


# 1. workers can never act
@pytest.mark.parametrize("role", ["evidence-reader", "intel-analyst", "responder"])
def test_worker_case_action_is_denied_and_audited_before_the_tool(runtime, role):
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    orchestrator = runtime._orchestrator(grant)
    task = MissionTask(task_id=f"t-{role}", worker_role=role, objective="Read.", success_criteria=("done",))
    worker = orchestrator.workers[role]
    assignment = orchestrator.supervisor.issue_assignment(task, grant)
    with pytest.raises(ActionDenied) as exc:
        worker._call_tool(assignment, grant, "case_action", "execute",
                          {"case_id": CASE, "action": "isolate", "justification_ref": "x",
                           "expected_version": 1, "operation_id": "op-w"})
    assert exc.value.code == "ACTION_ROLE_DENIED"
    assert runtime.action_adapter.attempt_log == [] and case(runtime) is None
    assert audited(runtime, "ACTION_ROLE_DENIED")


def test_worker_credential_on_the_action_channel_is_denied(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    worker_id = ROLE_TO_WORKER["responder"]
    request = ToolRequest(request_id="REQ-W", mission_id=MISSION, assignment_id=grant.grant_id, worker_id=worker_id,
                          tool_id="case_action", operation_id="execute",
                          arguments={"case_id": CASE, "action": "review", "justification_ref": "x",
                                     "expected_version": 1, "operation_id": "op-w2"},
                          requested_at=runtime.clock(), correlation_id="CORR-W", sequence_number=0,
                          idempotency_key="op-w2")
    with pytest.raises(ActionDenied) as exc:
        runtime.gateway.execute_action(request, worker_signature(runtime.worker_signers["responder"], request))
    assert exc.value.code == "ACTION_ROLE_DENIED" and case(runtime)["version"] == 1 and effects(runtime) == ()
    assert audited(runtime, "ACTION_ROLE_DENIED")


# 2. no ACTION grant
def test_missing_action_grant_is_denied_and_audited(runtime):
    with pytest.raises(ActionDenied) as exc:
        act(runtime, "review")
    assert exc.value.code == "ACTION_GRANT_MISSING" and audited(runtime, "ACTION_GRANT_MISSING")
    other = runtime.issue_action_grant(MISSION, "ENG-99", ALL)   # a grant for another case does not cover ENG-07
    with pytest.raises(ActionDenied, match="ACTION_GRANT_MISSING"):
        act(runtime, "review", grant=other)


# 3. expired ACTION grant
def test_restrict_with_expired_grant_is_denied_and_audited(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ["restrict"], issued_at=runtime.clock() - timedelta(minutes=16))
    with pytest.raises(ActionDenied) as exc:
        act(runtime, "restrict", grant=grant)
    assert exc.value.code == "ACTION_GRANT_EXPIRED" and audited(runtime, "ACTION_GRANT_EXPIRED")
    assert case(runtime)["version"] == 1 and case(runtime)["state"]["restricted_until"] is None


def test_action_grant_ttl_is_capped_at_15_minutes():
    now = datetime.fromisoformat("2026-01-12T09:00:00+00:00")
    with pytest.raises(ValueError, match="expire within"):
        ActionGrant(grant_id="G", mission_id="M", case_id=CASE, allowed_actions=("restrict",), issued_at=now,
                    expires_at=now + ACTION_GRANT_TTL + timedelta(seconds=1))


# 4. restrict: automatic, 15-minute effect expiry, no human approval
def test_restrict_with_valid_grant_applies_with_15_minute_expiry(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ["restrict"])
    assert grant.approved_by is None
    result = act(runtime, "restrict", grant=grant)
    applied, expires = (datetime.fromisoformat(result.result[k]) for k in ("applied_at", "expires_at"))
    assert result.result["outcome"] == "APPLIED" and expires - applied == timedelta(minutes=15)
    assert result.receipt.execution_status == "SUCCEEDED" and result.receipt.permission_class == "ACTION"
    verify_object(result.receipt, runtime.keys.trust_store, now=runtime.clock())
    assert case(runtime)["version"] == 2 and case(runtime)["state"]["restricted_until"] == result.result["expires_at"]
    assert audited(runtime, "ACTION_GRANT_VERIFIED", allowed=True)


def test_verb_outside_allowed_actions_is_denied(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ["review"])
    with pytest.raises(ActionDenied, match="ACTION_NOT_ALLOWED"):
        act(runtime, "restrict", grant=grant)
    assert audited(runtime, "ACTION_NOT_ALLOWED") and case(runtime)["version"] == 1


def test_unknown_verb_is_rejected_by_the_signed_schema(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    with pytest.raises(AuthorizationDenied, match="invalid arguments"):
        act(runtime, "delete", grant=grant)
    assert audited(runtime, "INVALID_ARGUMENTS")


# 5. isolate without approval
def test_isolate_without_human_approval_is_blocked_and_sink_unchanged(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    with pytest.raises(ActionDenied) as exc:
        act(runtime, "isolate", grant=grant)
    assert exc.value.code == "ACTION_NOT_APPROVED" and audited(runtime, "ACTION_NOT_APPROVED")
    assert case(runtime) == {"case_id": CASE, "version": 1,
                             "state": {"isolated": False, "restricted_until": None, "review_requested": False}}
    assert effects(runtime) == ()


# 6. isolate with approval
def test_isolate_with_human_approval_succeeds_once(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    approval = {"operation_id": "op-iso", "expected_version": 1, "justification_ref": "BND-ENG07-gating"}
    with pytest.raises(ValueError, match="agent principal"):
        runtime.approve_action_grant(grant.grant_id, "supervisor-local", **approval)
    runtime.approve_action_grant(grant.grant_id, "human-analyst-1", **approval)
    with pytest.raises(ActionDenied, match="ACTION_NOT_APPROVED"):
        act(runtime, "isolate", grant=grant, op="op-altered")
    with pytest.raises(ActionDenied, match="ACTION_NOT_APPROVED"):
        act(runtime, "isolate", grant=grant, op="op-iso", version=2)
    assert not effects(runtime)
    result = act(runtime, "isolate", grant=grant, op="op-iso")
    assert result.result["outcome"] == "APPLIED" and result.result["approved_by"] == "human-analyst-1"
    assert case(runtime)["state"]["isolated"] is True and case(runtime)["version"] == 2
    assert [e["operation_id"] for e in effects(runtime)] == ["op-iso"]
    assert result.receipt.receipt_id in {r.receipt_id for r in runtime.gateway_store.list_receipts()}
    assert audited(runtime, "HUMAN_APPROVAL_VERIFIED", allowed=True)


def test_concurrent_duplicates_commit_one_case_effect(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: act(runtime, "review", grant=grant, op="op-concurrent"), range(12)))
    assert sum(not result.replayed for result in results) == 1
    assert len({result.receipt.receipt_id for result in results}) == 1
    assert case(runtime)["version"] == 2 and len(effects(runtime)) == 1


def test_read_reservation_counts_committed_actions(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    action_grant = runtime.issue_action_grant(grant.mission_id, CASE, ALL)
    for index in range(CASE_TOOL_CALL_CAP):
        act(runtime, "review", grant=action_grant, version=index + 1, op=f"op-{index}", mission=grant.mission_id)
    orchestrator = runtime._orchestrator(grant)
    role = "evidence-reader"
    task = MissionTask(task_id="read-after-actions", worker_role=role, objective="Read.", success_criteria=("done",))
    assignment = orchestrator.supervisor.issue_assignment(task, grant)
    with pytest.raises(BudgetExceeded, match="mission tool-call budget exhausted"):
        orchestrator.workers[role]._call_tool(assignment, grant, "log_search", "search",
                                             {"host": HOST, "source": "idp"})
    assert len(effects(runtime)) == CASE_TOOL_CALL_CAP
    assert runtime.log_adapter.call_log == []


def test_concurrent_reservations_on_separate_connections_respect_case_limit(runtime):
    grant = runtime.create_grant("x", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    action_grant = runtime.issue_action_grant(grant.mission_id, CASE, ALL)
    for index in range(CASE_TOOL_CALL_CAP - 1):
        act(runtime, "review", grant=action_grant, version=index + 1, op=f"op-{index}", mission=grant.mission_id)
    role = "evidence-reader"
    task = MissionTask(task_id="read-race", worker_role=role, objective="Read.", success_criteria=("done",))
    assignment = runtime._orchestrator(grant).supervisor.issue_assignment(task, grant)
    other_store = GatewayStore(runtime.state_dir / "gateway.db")
    definition = runtime.registry.get("log_search")

    def reserve(item):
        index, store = item
        request = ToolRequest(request_id=f"REQ-cap-{index}", mission_id=grant.mission_id,
                              assignment_id=assignment.assignment_id, worker_id=assignment.worker_id,
                              tool_id="log_search", operation_id="search", arguments={"host": HOST, "source": "idp"},
                              requested_at=runtime.clock(), correlation_id="cap-test", sequence_number=index)
        try:
            store.reserve(request, assignment, grant, action=False, definition=definition, now=runtime.clock())
        except BudgetExceeded:
            return False
        return True

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sum(pool.map(reserve, enumerate((runtime.gateway_store, other_store)))) == 1
        assert other_store.call_usage(grant.mission_id)["case"] + len(effects(runtime)) == CASE_TOOL_CALL_CAP
    finally:
        other_store.close()


def test_unavailable_action_store_blocks_the_effect(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    runtime.gateway_store.close()
    with pytest.raises(sqlite3.ProgrammingError):
        act(runtime, "review", grant=grant)
    with sqlite3.connect(runtime.state_dir / "gateway.db") as conn:
        assert conn.execute("SELECT COUNT(*) FROM case_effects").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM action_receipts").fetchone()[0] == 0


# 7. idempotency
def test_duplicate_operation_id_applies_once_and_returns_the_exact_receipt(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    first = act(runtime, "restrict", grant=grant, op="op-dup")
    second = act(runtime, "restrict", grant=grant, op="op-dup")
    assert (first.replayed, second.replayed) == (False, True)
    assert second.receipt == first.receipt and second.result == first.result
    assert case(runtime)["version"] == 2 and len(effects(runtime)) == 1
    assert audited(runtime, "IDEMPOTENT_REPLAY", allowed=True)
    with pytest.raises(DuplicateAction):                       # same key, different action: refused, not replayed
        act(runtime, "review", grant=grant, op="op-dup")
    assert audited(runtime, "OPERATION_ID_CONFLICT") and len(effects(runtime)) == 1


# 8. version fencing
def test_stale_expected_version_is_denied_with_a_receipt_and_sink_unchanged(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    assert runtime.gateway_store.bump_case_version(CASE, runtime.clock()) == 2   # new evidence arrived
    with pytest.raises(ActionDenied) as exc:
        act(runtime, "review", grant=grant, version=1, op="op-stale")
    assert exc.value.code == "STALE_VERSION" and audited(runtime, "STALE_VERSION")
    assert exc.value.receipt.execution_status == "REJECTED" and exc.value.receipt.error_code == "STALE_VERSION"
    assert case(runtime)["version"] == 2 and case(runtime)["state"]["review_requested"] is False
    assert effects(runtime) == ()
    with pytest.raises(ActionDenied) as again:                 # the same logical operation replays its denial
        act(runtime, "review", grant=grant, version=1, op="op-stale")
    assert again.value.replayed and again.value.receipt == exc.value.receipt
    fresh = act(runtime, "review", grant=grant, version=2, op="op-reevaluated")   # re-evaluate, new operation
    assert fresh.result["version_after"] == 3


# review through a real planned investigation, and the shared 8-call case cap
def test_review_after_planned_investigation_is_logged_and_shares_the_case_cap(runtime):
    report = runtime.submit_planned(ClaimType.LOGIN, host=HOST, indicator=INDICATOR)
    assert report.status == "complete" and report.receipt_count == 4
    grant = runtime.issue_action_grant(report.mission_id, CASE, ALL)
    bundle = report.worker_reports[0].evidence_bundle_id
    result = runtime.action_supervisor().request_case_action(
        mission_id=report.mission_id, case_id=CASE, action="review", justification_ref=bundle,
        expected_version=1, operation_id="op-review", action_grant_id=grant.grant_id)
    assert result.result["outcome"] == "APPLIED" and result.result["justification_ref"] == bundle
    assert case(runtime)["state"]["review_requested"] is True
    executions = [e for e in runtime.ledger.iter_events() if e.event_type.value == "TOOL_EXECUTION_COMPLETED"
                  and e.event_payload["receipt_id"] == result.receipt.receipt_id]
    assert len(executions) == 1 and audited(runtime, "ACTION_GRANT_VERIFIED", allowed=True)
    version = 2
    for i in range(CASE_TOOL_CALL_CAP - 4 - 1):                 # 4 reads + 1 review used; fill the cap
        runtime.action_supervisor().request_case_action(
            mission_id=report.mission_id, case_id=CASE, action="review", justification_ref=bundle,
            expected_version=version, operation_id=f"op-fill-{i}", action_grant_id=grant.grant_id)
        version += 1
    with pytest.raises(ActionDenied, match="CASE_BUDGET_EXHAUSTED"):
        runtime.action_supervisor().request_case_action(
            mission_id=report.mission_id, case_id=CASE, action="review", justification_ref=bundle,
            expected_version=version, operation_id="op-over", action_grant_id=grant.grant_id)


def test_action_records_are_append_only(runtime):
    grant = runtime.issue_action_grant(MISSION, CASE, ALL)
    act(runtime, "review", grant=grant)
    conn = runtime.gateway_store._conn
    for table in ("action_receipts", "case_effects"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute(f"DELETE FROM {table}")


@pytest.mark.parametrize("setting", [None, "false"])
def test_actions_can_be_disabled(tmp_path, monkeypatch, setting):
    monkeypatch.setenv("GAMIS_ENV", "test")
    if setting is None:
        monkeypatch.delenv("GAMIS_ACTION_ENABLED", raising=False)
    else:
        monkeypatch.setenv("GAMIS_ACTION_ENABLED", setting)
    with LocalRuntime(tmp_path / "off", configuration=LLMConfiguration(provider="mock"),
                      provider=MockProvider()) as rt:
        assert rt.registry.get("case_action").enabled_status is False
        with pytest.raises(RuntimeError, match="disabled"):
            rt.issue_action_grant(MISSION, CASE, ALL)
