"""Durable Authority state: the worker directory and assignment issuance ledger survive a runtime restart."""
from __future__ import annotations

import sqlite3

import pytest

from gamis.agents.models import MissionTask
from gamis.authority.containment import ViolationCode
from gamis.authority.service import AssignmentRejected
from gamis.authority.store import (ASSIGNMENT_REVOKED, WORKER_ACTIVE, WORKER_DISABLED, WORKER_REVOKED, AuthorityStore,
                                   AuthorityStoreError, LedgerConflict)
from gamis.gateway import AuthorizationDenied
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import ROLE_TO_WORKER, LocalRuntime
from gamis.schemas.separation import ENG07_SOURCES_BY_ROLE
from gamis.security.signing import verify_object

HOST, INDICATOR = "ws-07", "203.0.113.61"
ROLES = ("evidence-reader", "intel-analyst", "responder")


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    return tmp_path / "gamis"


def open_runtime(path):
    return LocalRuntime(path, configuration=LLMConfiguration(provider="mock"), provider=MockProvider())


def task(role):
    return MissionTask(task_id=f"t-{role}", worker_role=role, objective="Read assigned sources.",
                       success_criteria=("done",), depends_on=())


def issue_all(rt):
    """A fresh grant (activated in the authority's runtime status) and one signed assignment per role."""
    grant = rt.create_grant("persist", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
    orchestrator = rt._orchestrator(grant)
    return grant, orchestrator, {role: orchestrator.supervisor.issue_assignment(task(role), grant) for role in ROLES}


def test_authority_tables_are_created_with_keys_and_indexes(state):
    with open_runtime(state) as rt:
        conn = sqlite3.connect(rt.authority_store.path)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        workers = conn.execute("SELECT worker_id, worker_role, key_id, public_key_hex, allowed_tools_json, status "
                               "FROM authority_workers ORDER BY worker_id").fetchall()
        conn.close()
    assert {"authority_workers", "authority_issued_assignments"} <= tables
    assert {"authority_workers_role", "authority_issued_by_grant", "authority_issued_by_worker"} <= indexes
    assert {w[0]: w[1] for w in workers} == {v: k for k, v in ROLE_TO_WORKER.items()}
    assert all(w[2].startswith("gk-") and len(bytes.fromhex(w[3])) == 32 and w[5] == WORKER_ACTIVE for w in workers)
    assert all(w[4] == '["intel_lookup", "log_search"]' for w in workers)


def test_issued_assignments_survive_restart_and_still_verify(state):
    with open_runtime(state) as rt:
        grant, _, issued = issue_all(rt)
        row = sqlite3.connect(rt.authority_store.path).execute(
            "SELECT payload_digest, signature, status FROM authority_issued_assignments WHERE assignment_id=?",
            (issued["responder"].assignment_id,)).fetchone()
    assert row == (issued["responder"].signature_metadata.payload_digest,
                   issued["responder"].signature_metadata.signature, "ISSUED")

    with open_runtime(state) as fresh:                       # a new process against the same files
        restored = fresh.issuance_ledger.issued(grant.grant_id)
        assert [a.assignment_id for a in restored] == [issued[r].assignment_id for r in ROLES]
        for role in ROLES:
            again = fresh.issuance_ledger.get(issued[role].assignment_id)
            assert again == issued[role]
            verify_object(again, fresh.keys.trust_store, now=fresh.clock())   # keys persisted, signature valid
            fresh.verifier.verify(again, grant)


def test_duplicate_assignment_ids_are_rejected_after_restart(state):
    with open_runtime(state) as rt:
        grant, _, issued = issue_all(rt)
    with open_runtime(state) as fresh:
        fresh.memory_status.activate(grant, fresh.clock())   # grant is live again; only the ledger can object
        proposal = issued["responder"].without_signature()
        with pytest.raises(AssignmentRejected) as exc:
            fresh.authority.issue_assignment(proposal, grant)
        assert ViolationCode.DUPLICATE_ASSIGNMENT in exc.value.decision.codes
        assert len(fresh.issuance_ledger.issued(grant.grant_id)) == len(ROLES)


def test_revoked_assignment_stays_revoked_and_the_gateway_refuses_it(state):
    with open_runtime(state) as rt:
        grant, orchestrator, issued = issue_all(rt)
        worker = orchestrator.workers["responder"]
        assignment = issued["responder"]
        worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "chg"})   # allowed
        rt.issuance_ledger.revoke(assignment.assignment_id, "analyst pulled the task")
        with pytest.raises(AuthorizationDenied, match="revoked by the Authority"):
            worker._call_tool(assignment, grant, "log_search", "search", {"host": HOST, "source": "chg"})
        assert "ASSIGNMENT_REVOKED" in " ".join(str(e.event_payload) for e in rt.ledger.iter_events())
    with open_runtime(state) as fresh:
        assert fresh.issuance_ledger.status(assignment.assignment_id) == ASSIGNMENT_REVOKED
        assert fresh.issuance_ledger.is_revoked(assignment.assignment_id)
        assert not fresh.issuance_ledger.is_revoked(issued["evidence-reader"].assignment_id)


def test_worker_revocation_and_disablement_survive_restart(state):
    reader, responder = ROLE_TO_WORKER["evidence-reader"], ROLE_TO_WORKER["responder"]
    with open_runtime(state) as rt:
        rt.worker_directory.revoke(responder, "credential compromised")
        rt.worker_directory.disable(reader, "maintenance")
    with open_runtime(state) as fresh:                       # startup re-registers workers but never re-enables
        assert fresh.worker_directory.status(responder) == WORKER_REVOKED
        assert fresh.worker_directory.get(responder).enabled is False
        assert fresh.worker_directory.status(reader) == WORKER_DISABLED
        with pytest.raises(AuthorityStoreError, match="permanent"):
            fresh.worker_directory.set_status(responder, WORKER_ACTIVE, "try to undo")
        grant = fresh.create_grant("persist", HOST, INDICATOR, ENG07_SOURCES_BY_ROLE)
        with pytest.raises(AssignmentRejected) as exc:
            fresh._orchestrator(grant).supervisor.issue_assignment(task("responder"), grant)
        assert ViolationCode.WORKER_DISABLED in exc.value.decision.codes
        fresh.worker_directory.set_status(reader, WORKER_ACTIVE, "maintenance done")   # disabled can return
        assert fresh.worker_directory.get(reader).enabled is True


def test_ledger_write_is_atomic_across_store_instances(state):
    with open_runtime(state) as rt:
        grant, _, issued = issue_all(rt)
        path = rt.authority_store.path
    first, second = AuthorityStore(path), AuthorityStore(path)
    try:
        assignment = issued["responder"]
        with pytest.raises(LedgerConflict) as exc:           # another instance already holds this ID
            second.ledger.record(grant, assignment)
        assert exc.value.violations[0].code is ViolationCode.DUPLICATE_ASSIGNMENT
        count = sqlite3.connect(path).execute("SELECT COUNT(*) FROM authority_issued_assignments").fetchone()[0]
        assert count == len(ROLES)                           # nothing half-written
        with pytest.raises(AuthorityStoreError, match="only signed"):
            first.ledger.record(grant, assignment.without_signature())
    finally:
        first.close()
        second.close()


def test_restart_keeps_cumulative_grant_budget(state):
    with open_runtime(state) as rt:
        grant, _, issued = issue_all(rt)
    with open_runtime(state) as fresh:
        used = sum(a.resource_limits.max_tool_calls for a in fresh.issuance_ledger.issued(grant.grant_id))
        assert used == sum(a.resource_limits.max_tool_calls for a in issued.values())
        over = issued["responder"].without_signature().model_copy(update={"assignment_id": "ASG-extra"})
        over = over.model_copy(update={"resource_limits": over.resource_limits.model_copy(
            update={"max_tool_calls": grant.global_resource_limits.max_tool_calls - used + 1})})
        violations = fresh.issuance_ledger.check(grant, over)
        assert ViolationCode.RESOURCE_LIMIT_EXCEEDED in {v.code for v in violations}
