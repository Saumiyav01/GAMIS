"""Exercise Phase 2 using signed receipts, scoped workers and the real SQLite sink."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from gamis.audit.events import AuditEventType
from gamis.gateway import ActionDenied
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import LocalRuntime
from tests.integration.test_mission_stream import stream, submit


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")
    with LocalRuntime(tmp_path / "state", configuration=LLMConfiguration(provider="mock")) as rt:
        yield rt


@pytest.fixture
def client(runtime):
    with TestClient(create_app(runtime=runtime)) as session:
        yield session


def complete(client, **submission):
    accepted = submit(client, case_id="ENG-09", **submission)
    frames = stream(client, accepted["stream_url"])
    assert frames[-1]["event"] == "complete"
    decision = client.get(f"/api/missions/{accepted['mission_id']}/decision")
    assert decision.status_code == 200, decision.text
    return accepted["mission_id"], frames, decision.json()


def database_row(runtime, sql, arguments):
    connection = sqlite3.connect(Path(runtime.state_dir) / "gateway.db")
    try:
        return connection.execute(sql, arguments).fetchone()
    finally:
        connection.close()


def test_historical_witness_is_selected_and_bound_to_the_atomic_review(runtime, client):
    mission, frames, decision = complete(client, action_policy="auto_restrict")
    done = frames[-1]["data"]
    assert done["status"] == "COMPLETE"
    assert done["verdict"] == "ESCALATED"
    assert decision["before"]["qualifying_families"] == ["idp"]
    assert decision["after"]["qualifying_families"] == ["edr", "idp"]
    assert decision["read_plan"]["selected_query_id"] == "ckpt.L-027"
    assert decision["read_outcome"] == "RECORDED"
    assert decision["gating"]["claim"]["supporting_record_ids"] == ["L-022", "L-025"]
    assert decision["input"]["appraisals"][0]["binding"]["mission_id"] == mission
    assert any(row["removed_id"] == "L-027" for row in decision["sensitivity"])
    assert [action["action"] for action in done["actions"]] == ["review"]
    assert done["budget"]["read_calls"] == 4 and done["budget"]["action_calls"] == 1
    assert database_row(runtime, "SELECT COUNT(*) FROM case_inputs WHERE mission_id=?", (mission,)) == (4,)
    assert database_row(runtime, "SELECT COUNT(*) FROM case_effects WHERE mission_id=?", (mission,)) == (1,)
    receipt, = runtime.gateway_store.action_receipts(mission)
    assert receipt["result"]["justification_ref"] == decision["decision_ref"]
    assert any(event.event_type is AuditEventType.CASE_EVIDENCE_EVALUATED and
               event.correlation_id == decision["decision_ref"] for event in runtime.ledger.iter_events())
    assert runtime.ledger.verify_chain().status.value == "VERIFIED"


@pytest.mark.parametrize("change", ["digest", "version", "window", "missing"])
def test_invalid_acquisition_never_authorizes_review(runtime, client, change):
    original = runtime.log_adapter

    def mutated(arguments):
        result = original(arguments)
        for row in result["results"]:
            if change == "digest" and row["id"] == "L-027":
                row["message"] = "Different retained content"
            if change == "version" and row["id"] == "L-025":
                row["capture_version"] = 2
            if change == "window" and row["id"] == "L-025":
                row["timestamp"] = "2026-01-13T14:05:31Z"
        if change == "missing" and arguments["source"] == "ckpt":
            result["results"] = []
        return result

    runtime.gateway._adapters[("log_search", "search")] = mutated
    mission, frames, decision = complete(client, action_policy="auto_restrict")
    assert not decision["eligible"]
    assert frames[-1]["data"]["verdict"] == "WITHHELD"
    assert frames[-1]["data"]["status"] == "PARTIAL"
    assert database_row(runtime, "SELECT COUNT(*) FROM case_effects WHERE mission_id=?", (mission,)) == (0,)


def test_evidence_change_between_evaluation_and_commit_blocks_review(runtime, client, monkeypatch):
    original = runtime.gateway_store.confirm_case_decision_audit

    def confirm_then_ingest(decision_ref, event_hash):
        original(decision_ref, event_hash)
        pending, = database_row(runtime, "SELECT decision_json FROM case_decisions WHERE decision_ref=?",
                                (decision_ref,))
        if '"eligible":true' not in pending:
            return
        # A second governed mission acquires newer evidence for the same case.
        newest = runtime.create_grant("A newer investigation.", "ws-08", "203.0.113.62",
                                      {"evidence-reader": ("idp",)}, case_id="ENG-09")
        runtime.execute_grant(newest, "A newer investigation.", host="ws-08", indicator="203.0.113.62")

    monkeypatch.setattr(runtime.gateway_store, "confirm_case_decision_audit", confirm_then_ingest)
    mission, frames, decision = complete(client, action_policy="auto_restrict")
    assert decision["eligible"]  # eligible at its evaluation revision
    assert frames[-1]["data"]["withheld"] == "STALE_EVIDENCE_DECISION"
    assert database_row(runtime, "SELECT COUNT(*) FROM case_effects WHERE mission_id=?", (mission,)) == (0,)


def test_governed_mission_cannot_substitute_worker_bundle_for_decision(runtime, client):
    mission, _, _ = complete(client, action_policy="auto_restrict")
    grant = runtime.issue_action_grant(mission, "ENG-09", ["review"])
    with pytest.raises(ActionDenied, match="EVIDENCE_DECISION_REQUIRED"):
        runtime.action_supervisor().request_case_action(
            mission_id=mission, case_id="ENG-09", action="review", operation_id="attempt-review",
            expected_version=1, justification_ref="unverified-bundle", action_grant_id=grant.grant_id)
    assert len(runtime.gateway_store.case_effects("ENG-09")) == 1


def test_read_only_signed_case_scope_denies_even_a_valid_decision(runtime, client):
    mission, _, decision = complete(client, action_policy="read_only")
    assert decision["eligible"]
    grant = runtime.issue_action_grant(mission, "ENG-09", ["review"])
    with pytest.raises(ActionDenied, match="CASE_EFFECT_NOT_PERMITTED"):
        runtime.action_supervisor().request_case_action(
            mission_id=mission, case_id="ENG-09", action="review", operation_id="read-only-review",
            expected_version=1, justification_ref=decision["decision_ref"], action_grant_id=grant.grant_id)
    assert not runtime.gateway_store.case_effects("ENG-09")


def test_last_read_can_select_a_separately_collected_incident_source(client):
    accepted = submit(client, case_id="ENG-10", action_policy="read_only")
    frames = stream(client, accepted["stream_url"])
    done = frames[-1]["data"]
    assert done["status"] == "COMPLETE"
    assert done["verdict"] == "ELIGIBLE_NO_ACTION"
    selected = done["evidence_decision"]
    assert selected["read_plan"]["selected_query_id"] == "idp.source"
    assert selected["before"]["qualifying_families"] == ["edr"]
    assert selected["after"]["qualifying_families"] == ["edr", "idp"]
    assert done["budget"]["read_calls"] == 4 and done["budget"]["action_calls"] == 0


def test_read_only_case_verifier_detects_a_changed_decision(runtime, client, tmp_path):
    from gamis.aggregation.verification import verify_case_history

    _, _, _ = complete(client, action_policy="auto_restrict")
    trust = runtime.keys.trust_store
    audit = list(runtime.ledger.iter_events())
    actual = runtime.state_dir / "gateway.db"
    assert verify_case_history(actual, audit, trust, runtime.clock()) == {
        "status": "PASSED", "decisions": 2, "inputs": 4, "effects": 1, "failures": [],
    }
    copy = tmp_path / "manipulated.db"
    with sqlite3.connect(actual) as source, sqlite3.connect(copy) as target:
        source.backup(target)
        target.execute("DROP TRIGGER case_decisions_no_update")
        target.execute("UPDATE case_decisions SET decision_json = json_set(decision_json, '$.eligible', 0)")
    invalid = verify_case_history(copy, audit, trust, runtime.clock())
    assert invalid["status"] == "FAILED"
    assert "CASE_DECISION_AUDIT_MISMATCH" in {failure["code"] for failure in invalid["failures"]}


def test_finished_decision_replays_from_disk_without_another_effect(runtime, client):
    mission, _, decision = complete(client, action_policy="auto_restrict")
    recovered = LocalRuntime(runtime.state_dir, configuration=LLMConfiguration(provider="mock"))
    with TestClient(create_app(runtime=recovered)) as restarted:
        frames = stream(restarted, f"/api/missions/{mission}/stream")
        done = frames[-1]["data"]
        assert done["evidence_decision"]["decision_ref"] == decision["decision_ref"]
        assert done["verdict"] == "ESCALATED"
        assert done["actions"][0]["action"] == "review"
        assert restarted.post(f"/api/missions/{mission}/resume", json={}).status_code == 409
    assert database_row(runtime, "SELECT COUNT(*) FROM case_effects WHERE mission_id=?", (mission,)) == (1,)


def test_exhausted_verifier_quota_prevents_even_a_useful_followup(runtime, client, monkeypatch):
    from dataclasses import replace

    from app import api
    from app.casework import prepare

    def prepare_full_verifier(rt, case_id, policy):
        case = prepare(rt, case_id, policy)
        case.spec = replace(case.spec, premise_sources=("ckpt",))
        case.sources_by_role["responder"] = ("chg", "fwd", "dash")
        return case

    monkeypatch.setattr(api, "prepare", prepare_full_verifier)
    _, frames, decision = complete(client, action_policy="auto_restrict")
    done = frames[-1]["data"]
    assert done["status"] == "PARTIAL" and done["budget"]["read_calls"] == 5
    assert decision["read_budget"] == 0
    assert decision["read_plan"]["selected_query_id"] is None
    assert decision["read_plan"]["candidates"][0]["addressed_premises"] == ["acquisition"]
    assert any(row["role"] == "responder" and row["calls"] == 3 for row in done["budget"]["per_worker"])
    assert done["actions"] == [] and runtime.gateway_store.case_effects("ENG-09") == ()
