"""Phase 4 integration tests against the real API and durable gateway databases."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from gamis.agents.models import MissionTask
from gamis.authority.service import AssignmentRejected
from gamis.gateway import ActionDenied, AuthorizationDenied, WorkerCredentialError, worker_signature
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import DEFAULT_OBJECTIVE, LocalRuntime
from gamis.schemas.tools import ToolRequest

TEST_CREDENTIAL = "a0" * 32
AUTH = {"Authorization": f"Bearer {TEST_CREDENTIAL}"}


@pytest.fixture
def state(tmp_path, monkeypatch):
    operators = tmp_path / "operators.json"
    operators.write_text(json.dumps({"analyst-operator": hashlib.sha256(TEST_CREDENTIAL.encode()).hexdigest()}))
    monkeypatch.setenv("GAMIS_APPROVERS_FILE", str(operators))
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")
    monkeypatch.setenv("GAMIS_ENV", "development")
    monkeypatch.setenv("GAMIS_WORKER_MODE", "contained")
    return tmp_path / "state"


def local(state):
    return LocalRuntime(state, configuration=LLMConfiguration(provider="mock"))


def read_request(rt):
    grant = rt.create_grant(DEFAULT_OBJECTIVE, "web-01", "203.0.113.50")
    task = MissionTask(task_id="research", worker_role="evidence-reader", objective="Collect one scoped observation.",
                       success_criteria=("Cite the receipt.",))
    assignment = rt.action_supervisor().issue_assignment(task, grant)
    request = ToolRequest(request_id="REQ-PHASE4", mission_id=grant.mission_id,
        assignment_id=assignment.assignment_id, worker_id=assignment.worker_id, tool_id="log_search",
        operation_id="search", arguments={"host": "web-01", "limit": 1}, requested_at=rt.clock(),
        correlation_id="CORR-PHASE4", sequence_number=0)
    return grant, assignment, request


def test_p4_01_02_worker_credentials_and_persistent_issuance(state):
    with local(state) as rt:
        grant, assignment, request = read_request(rt)
        assert rt.worker_directory.issued(grant.grant_id) == (assignment,)
        with pytest.raises(WorkerCredentialError):
            rt.gateway.execute(request, assignment, grant, worker_signature(rt.supervisor_signer, request))
        assert rt.gateway_store.call_usage(grant.mission_id)["case"] == 0
        result = rt.gateway.execute(request, assignment, grant,
                                    worker_signature(rt.worker_signers[assignment.worker_role], request))
        assert result.receipt.worker_id == assignment.worker_id


def test_p4_03_23_revocation_and_deactivation_survive_restart(state):
    with local(state) as first:
        grant, assignment, request = read_request(first)
        first.worker_directory.revoke(assignment.assignment_id, first.clock())
        first.worker_directory.set_enabled(assignment.worker_id, False)
        supervisor_public_key = first.supervisor_signer.public_key_raw()
    with local(state) as reopened:
        assert reopened.supervisor_signer.public_key_raw() == supervisor_public_key
        assert not reopened.worker_directory.get(assignment.worker_id).enabled
        reopened.worker_directory.set_enabled(assignment.worker_id, True)
        assert reopened.worker_directory.issued(grant.grant_id) == (assignment,)
        with pytest.raises(AuthorizationDenied, match="revoked"):
            reopened.gateway.execute(request, assignment, grant,
                worker_signature(reopened.worker_signers[assignment.worker_role], request))
        assert reopened.gateway_store.call_usage(grant.mission_id)["case"] == 0
        assert any(e.event_type == "AUTHORITY_CHANGED" and e.event_payload["change"] == "ASSIGNMENT_REVOKED"
                   for e in reopened.ledger.iter_events())


def test_p4_04_expired_assignment_denied(state, monkeypatch):
    with local(state) as rt:
        grant, assignment, request = read_request(rt)
        now = assignment.expires_at + timedelta(seconds=35)
        monkeypatch.setattr(rt.gateway, "_clock", lambda: now)
        monkeypatch.setattr(rt.verifier, "_clock", lambda: now)
        with pytest.raises(AuthorizationDenied):
            rt.gateway.execute(request, assignment, grant,
                               worker_signature(rt.worker_signers[assignment.worker_role], request))
        assert rt.gateway_store.call_usage(grant.mission_id)["case"] == 0


def test_disabled_supervisor_cannot_issue_work(state):
    with local(state) as rt:
        rt.worker_directory.set_enabled(rt.supervisor_signer.principal.principal_id, False)
        with pytest.raises(AssignmentRejected, match="supervisor"):
            read_request(rt)


def test_p4_22_authority_store_unavailable_stops_before_adapter(state):
    with local(state) as rt:
        grant, assignment, request = read_request(rt)
        rt.worker_directory.close()
        with pytest.raises(AuthorizationDenied, match="authority storage unavailable"):
            rt.gateway.execute(request, assignment, grant,
                               worker_signature(rt.worker_signers[assignment.worker_role], request))
        assert rt.gateway_store.call_usage(grant.mission_id)["case"] == 0


def submit_case(client, runtime, policy="auto_restrict"):
    response = client.post("/api/missions", json={"case_id": "ENG-08", "objective": DEFAULT_OBJECTIVE,
                                                 "provider": "mock", "action_policy": policy})
    assert response.status_code == 202, response.text
    mission_id = response.json()["mission_id"]
    client.app.state.gamis.jobs[mission_id].future.result(timeout=15)
    return mission_id


def pending(client, runtime):
    mission_id = submit_case(client, runtime)
    rows = client.get("/api/approvals", headers=AUTH).json()["approvals"]
    result, = [item for item in rows if item["binding"]["mission_id"] == mission_id]
    assert result["state"] == "PENDING"
    return result["binding"]


def path(binding):
    return f"/api/approvals/{binding['approval_id']}"


def effects(rt):
    return [item["action"] for item in rt.gateway_store.case_effects("ENG-08")]


def decide(client, binding, decision="approve", headers=AUTH):
    return client.post(path(binding) + "/decision", json={"decision": decision}, headers=headers)


def test_p4_05_06_09_10_23_25_exact_approval_survives_restart_and_executes_once(state):
    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding, headers={"Authorization": "Bearer " + "aa" * 32}).status_code == 401
        assert decide(client, binding, headers={}).status_code == 401
        assert client.post(path(binding) + "/decision", headers=AUTH,
                           json={"decision": "approve", "approver_id": "worker-reader-1"}).status_code == 422
        assert effects(rt) == ["review", "restrict"]
        assert decide(client, binding).json()["approved_by"] == "analyst-operator"
        with pytest.raises(ActionDenied, match="different arguments"):
            rt.action_supervisor().request_case_action(mission_id=binding["mission_id"], case_id="ENG-08",
                action="isolate", action_grant_id=binding["assignment_id"], operation_id=binding["operation_id"],
                justification_ref=binding["decision_ref"], expected_version=binding["case_version"] + 1)
    reopened = local(state)
    with TestClient(create_app(runtime=reopened)) as client:
        response = client.post(path(binding) + "/execute", headers=AUTH)
        assert response.status_code == 200, response.text
        assert response.json()["result"]["approval_id"] == binding["approval_id"]
        assert client.post(path(binding) + "/execute", headers=AUTH).status_code == 409
        assert effects(reopened) == ["review", "restrict", "isolate"]
        assert reopened.gateway_store.approval(binding["approval_id"], reopened.clock()).state == "CONSUMED"
        audit = tuple(reopened.ledger.iter_events())
        events = [item.event_payload["state"] for item in audit if item.event_type == "APPROVAL_STATE_CHANGED"]
        assert events == ["PENDING", "APPROVED", "CONSUMED"]
        assert all(TEST_CREDENTIAL not in e.model_dump_json() for e in audit)


@pytest.mark.parametrize("change", ["expired", "revoked", "rejected", "evidence", "case"])
def test_p4_07_08_12_13_noncurrent_approval_cannot_authorize_effect(state, change, monkeypatch):
    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding, "reject" if change == "rejected" else "approve").status_code == 200
        if change == "expired":
            now = rt.clock() + timedelta(minutes=16)
            monkeypatch.setattr(rt, "clock", lambda: now)
        elif change == "revoked":
            assert decide(client, binding, "revoke").json()["state"] == "REVOKED"
        elif change == "evidence":
            submit_case(client, rt, "read_only")
        elif change == "case":
            rt.gateway_store.bump_case_version("ENG-08", rt.clock())
        denied = client.post(path(binding) + "/execute", headers=AUTH)
        assert denied.status_code == 409, denied.text
        assert effects(rt) == ["review", "restrict"]
        if change == "expired":
            assert rt.gateway_store.approval(binding["approval_id"], rt.clock()).state == "EXPIRED"


def test_p4_11_concurrent_consumption_records_one_effect(state):
    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding).status_code == 200
        with ThreadPoolExecutor(max_workers=4) as pool:
            codes = tuple(pool.map(lambda _: client.post(path(binding) + "/execute", headers=AUTH).status_code,
                                   range(4)))
        assert sorted(codes) == [200, 409, 409, 409]
        assert effects(rt).count("isolate") == 1


def test_corrupted_case_input_fails_signature_bound_revalidation_after_approval(state):
    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding).status_code == 200
        with sqlite3.connect(state / "gateway.db") as db:
            db.execute("UPDATE gateway_receipts SET result_json=? WHERE receipt_id=(SELECT receipt_id FROM case_inputs "
                       "WHERE mission_id=? LIMIT 1)", ('{"results":[],"truncated":false}', binding["mission_id"]))
        denied = client.post(path(binding) + "/execute", headers=AUTH)
        assert denied.status_code == 409 and denied.json()["error"]["code"] == "EVIDENCE_REVALIDATION_FAILED"
        assert effects(rt).count("isolate") == 0


def test_valid_approval_can_expire_during_evidence_revalidation(state, monkeypatch):
    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding).status_code == 200
        clock = [rt.clock()]
        original = rt.gateway_store._case_revalidator

        def expire(*args):
            original(*args)
            clock[0] += timedelta(minutes=16)

        monkeypatch.setattr(rt.gateway_store, "_case_revalidator", expire)
        monkeypatch.setattr(rt.gateway, "_clock", lambda: clock[0])
        denied = client.post(path(binding) + "/execute", headers=AUTH)
        assert denied.status_code == 409 and denied.json()["error"]["code"] == "ACTION_GRANT_EXPIRED"
        assert effects(rt).count("isolate") == 0


def test_p4_26_independent_audit_links_effect_to_consumed_approval(state, tmp_path):
    from gamis.aggregation.verification import verify_case_history

    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding).status_code == 200
        assert client.post(path(binding) + "/execute", headers=AUTH).status_code == 200
        audit = tuple(rt.ledger.iter_events())
        assert rt.ledger.verify_chain().status.value == "VERIFIED"
        assert verify_case_history(state / "gateway.db", audit, rt.keys.trust_store, rt.clock())["status"] == "PASSED"
        changed = tmp_path / "changed-gateway.db"
        with sqlite3.connect(state / "gateway.db") as source, sqlite3.connect(changed) as destination:
            source.backup(destination)
            destination.execute("UPDATE case_approvals SET state='APPROVED' WHERE approval_id=?",
                                (binding["approval_id"],))
        check = verify_case_history(changed, audit, rt.keys.trust_store, rt.clock())
        assert check["status"] == "FAILED"
        assert "APPROVAL_HISTORY_INVALID" in {item["code"] for item in check["failures"]}
        with sqlite3.connect(changed) as destination:
            destination.execute("DROP TABLE approval_history")
            destination.execute("DROP TABLE case_approvals")
        missing = verify_case_history(changed, audit, rt.keys.trust_store, rt.clock())
        assert missing["status"] == "FAILED"
        assert "APPROVAL_SCHEMA_MISSING" in {item["code"] for item in missing["failures"]}


def test_p4_24_action_commit_obeys_lower_signed_case_limit(state):
    from app.api import APIContext
    from app.casework import prepare
    from gamis.authority.grants import issue_mission_grant
    from gamis.schemas.mission import MissionGrant

    rt = local(state)
    ctx = APIContext(rt)
    try:
        case = prepare(rt, "ENG-08", "auto_restrict")
        spec = case.spec
        original = rt.create_grant(DEFAULT_OBJECTIVE, spec.host, spec.indicator, case.sources_by_role,
                                   case_id=spec.case_id, case_effects=case.authorized_effects(True))
        data = original.signed_payload()
        data.update(mission_id="MIS-LOWER-BUDGET", grant_id="GRANT-LOWER-BUDGET",
                    revocation_reference="REV-LOWER-BUDGET")
        data["global_resource_limits"]["max_tool_calls"] = 4
        grant = issue_mission_grant(MissionGrant.model_validate(data), rt.issuer_signer, now=rt.clock(),
                                    recorder=rt.recorder)
        rt.gateway_store.register_case_mission(grant, spec.case_id)
        rt.grant_status.activate(grant, rt.clock())
        job = ctx.submit(grant, DEFAULT_OBJECTIVE, spec.host, spec.indicator, rt.configuration, rt.provider, case)
        job.future.result(timeout=15)
        assert rt.gateway_store.call_usage(grant.mission_id)["case"] == 4
        assert effects(rt) == []
        assert job.casework.withheld == "CASE_BUDGET_EXHAUSTED"
    finally:
        ctx.close()


def test_revocation_still_denies_when_separate_audit_mirror_is_unavailable(state, monkeypatch):
    with local(state) as rt:
        grant, assignment, request = read_request(rt)

        def unavailable(*_args, **_kwargs):
            raise RuntimeError("controlled audit interruption")

        with monkeypatch.context() as failure:
            failure.setattr(rt.worker_directory, "_record_change", unavailable)
            with pytest.raises(RuntimeError, match="audit interruption"):
                rt.worker_directory.revoke(assignment.assignment_id, rt.clock())
        with pytest.raises(AuthorizationDenied, match="revoked"):
            rt.gateway.execute(request, assignment, grant,
                worker_signature(rt.worker_signers[assignment.worker_role], request))
        assert rt.gateway_store.call_usage(grant.mission_id)["case"] == 0


def test_approval_revocation_commits_even_if_audit_mirror_fails(state, monkeypatch):
    rt = local(state)
    with TestClient(create_app(runtime=rt)) as client:
        binding = pending(client, rt)
        assert decide(client, binding).status_code == 200

        def unavailable(*_args, **_kwargs):
            raise RuntimeError("controlled audit mirror interruption")

        with monkeypatch.context() as failure:
            failure.setattr(rt.gateway_store, "_mirror_approval", unavailable)
            with pytest.raises(RuntimeError, match="audit mirror interruption"):
                rt.gateway_store.decide_approval(binding["approval_id"], "revoke", "analyst-operator", rt.clock())
        assert rt.gateway_store.approval(binding["approval_id"], rt.clock()).state == "REVOKED"
        assert client.post(path(binding) + "/execute", headers=AUTH).status_code == 409
        assert effects(rt).count("isolate") == 0
