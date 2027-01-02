"""Mandatory Secure Tool Gateway (P4).

Workers receive only ``execute`` and signed receipts. Adapters are private to the gateway and
authorization, revocation, schema, registry, approval, and budget checks run for every request.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from gamis.authority.directory import GrantStatusProvider, WorkerDirectory
from gamis.authority.persistence import current_capability, identity_row
from gamis.authority.verification import AssignmentVerificationError, AssignmentVerifier
from gamis.audit.events import ApprovalStatePayload, AuditEventType
from gamis.audit.recorder import AuditRecorder
from gamis.gateway.approval import HumanApprovalProvider
from gamis.gateway.human import (APPROVAL_SCHEMA, TRANSITIONS, ApprovalBinding, ApprovalRecord, ApprovalState,
                                 record_from_row, utc_text)
from gamis.schemas.action import ActionGrant, ActionVerb
from gamis.schemas.assignment import AgentAssignment
from gamis.schemas.common import ExecutionStatus, MissionState, PermissionClass, Principal, PrincipalType
from gamis.schemas.mission import MissionGrant
from gamis.schemas.separation import (CASE_EVIDENCE_POLICY, CASE_TOOL_CALL_CAP, PREMISE_RESOURCE, PREMISE_TASK,
                                      WORKER_TOOL_CALL_CAP, is_source_scoped, permitted_sources)
from gamis.schemas.tools import ToolDefinition, ToolReceipt, ToolRequest
from gamis.security.canonical import canonicalize
from gamis.security.digest import canonical_digest
from gamis.security.keys import Signer, TrustStore, b64url_decode, verify_ed25519
from gamis.security.signing import sign_object
from gamis.storage.sqlite import append_only_triggers, connect, immediate_transaction
from gamis.tools.mock_tools import apply_case_action, initial_case_state
from gamis.tools.receipts import issue_receipt
from gamis.tools.registry import RegistryIntegrityError, RegistryReader

Clock = Callable[[], datetime]
Adapter = Callable[[dict[str, Any]], Any]
ApprovalProvider = HumanApprovalProvider
ScopeValidator = Callable[[ToolRequest, AgentAssignment, MissionGrant], bool]
_AUTH_DOMAIN = b"GAMIS-WORKER-AUTH-V1\x00"
DEFAULT_TOOL_TIMEOUT_SECONDS = 10.0
MAX_TOOL_ATTEMPTS = 2      # one initial call plus one retry; the retry is reserved against the same budgets


class GatewayError(Exception):
    """A tool call was rejected or could not be completed safely."""


class AuthorizationDenied(GatewayError):
    pass


class BudgetExceeded(AuthorizationDenied):
    pass


class DuplicateAction(AuthorizationDenied):
    pass


class ActionUncertain(GatewayError):
    def __init__(self, idempotency_key: str, receipt: ToolReceipt | None = None):
        self.idempotency_key, self.receipt = idempotency_key, receipt
        super().__init__(f"action outcome is UNCERTAIN; do not retry (key={idempotency_key})")


class WorkerCredentialError(AuthorizationDenied):
    pass


class ToolCallFailed(GatewayError):
    """A READ tool call timed out or failed on every permitted attempt. Carries the signed failure receipt.

    ``retry_blocked`` means the single retry was skipped because the worker or case budget could not pay for it.
    """

    def __init__(self, code: str, *, attempts: int, receipt: ToolReceipt, retry_blocked: bool = False):
        self.code, self.attempts, self.receipt, self.retry_blocked = code, attempts, receipt, retry_blocked
        detail = "retry blocked by budget" if retry_blocked else f"{attempts} attempt(s)"
        super().__init__(f"{code}: tool call did not succeed ({detail}); receipt {receipt.receipt_id}")


class _ToolTimeout(Exception):
    pass


class _ToolCapacityExceeded(Exception):
    pass


def _call_with_timeout(adapter: Adapter, arguments: dict[str, Any], timeout: float,
                       slots: threading.BoundedSemaphore) -> Any:
    """Bound caller wait and retain a slot until the adapter actually exits."""
    if not slots.acquire(blocking=False):
        raise _ToolCapacityExceeded
    box: dict[str, Any] = {}
    done = threading.Event()

    def run() -> None:
        try:
            box["result"] = adapter(arguments)
        except BaseException as exc:  # handed back to the caller below
            box["error"] = exc
        finally:
            slots.release()
            done.set()

    try:
        threading.Thread(target=run, name="gamis-tool-call", daemon=True).start()
    except RuntimeError:
        slots.release()
        raise
    if not done.wait(timeout):
        raise _ToolTimeout(f"tool call exceeded {timeout:g}s")
    if "error" in box:
        raise box["error"]
    return box["result"]


class ActionDenied(AuthorizationDenied):
    """A case_action was refused. ``code`` is the audited reason; ``receipt`` is set for a committed denial
    (STALE_VERSION), and ``replayed`` when that denial was returned again for a repeated operation_id."""

    def __init__(self, code: str, message: str, *, receipt: ToolReceipt | None = None, replayed: bool = False):
        self.code, self.receipt, self.replayed = code, receipt, replayed
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class ActionResult:
    result: dict[str, Any]
    receipt: ToolReceipt
    replayed: bool = False


@dataclass(frozen=True)
class _ActionOutcome:
    outcome: str                  # APPLIED | DENIED
    code: str | None
    receipt: ToolReceipt
    result: dict[str, Any]
    replayed: bool


class GrantStatusStore:
    """SQLite-backed grant status checked by the gateway on every request.

    Unlike ``InMemoryGrantStatusStore``, revocations survive process restarts. A status row is
    keyed by grant id and cross-checked against the signed grant's mission and revocation reference.
    """

    def __init__(self, path: str | Path, *, recorder: AuditRecorder | None = None,
                 actor: Any = None):
        from gamis.schemas.common import Principal, PrincipalType

        actor = actor or Principal(principal_id="grant-status-local", principal_type=PrincipalType.MISSION_ISSUER)
        if recorder is not None and actor.principal_type is not PrincipalType.MISSION_ISSUER:
            raise ValueError("grant status changes must be audited by a MISSION_ISSUER principal")
        self._conn = connect(path)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS grant_status (grant_id TEXT PRIMARY KEY, status_json TEXT NOT NULL, "
            "audit_confirmed INTEGER NOT NULL DEFAULT 1)")
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(grant_status)")}
        if "audit_confirmed" not in columns:
            self._conn.execute("ALTER TABLE grant_status ADD COLUMN audit_confirmed INTEGER NOT NULL DEFAULT 1")
        self._recorder, self._actor = recorder, actor
        self._lock = threading.RLock()

    def close(self) -> None:
        self._conn.close()

    def activate(self, grant: MissionGrant, now: datetime) -> None:
        from gamis.schemas.mission import MissionStatus

        status = MissionStatus(mission_id=grant.mission_id, grant_id=grant.grant_id,
                               revocation_reference=grant.revocation_reference, state=MissionState.ACTIVE,
                               updated_at=now)
        with self._lock, immediate_transaction(self._conn):
            if self._conn.execute("SELECT 1 FROM grant_status WHERE grant_id=?", (grant.grant_id,)).fetchone():
                raise GatewayError(f"grant status already exists for {grant.grant_id}; it cannot be reactivated")
            self._conn.execute("INSERT INTO grant_status VALUES (?, ?, 0)",
                               (grant.grant_id, status.model_dump_json()))
        if self._recorder is not None:
            self._recorder.mission_status(status, self._actor)
        with self._lock, immediate_transaction(self._conn):
            self._conn.execute("UPDATE grant_status SET audit_confirmed=1 WHERE grant_id=?", (grant.grant_id,))

    def revoke(self, grant_id: str, now: datetime, reason: str) -> None:
        from gamis.schemas.mission import MissionStatus

        with self._lock, immediate_transaction(self._conn):
            row = self._conn.execute("SELECT status_json FROM grant_status WHERE grant_id=?",
                                     (grant_id,)).fetchone()
            if row is None:
                raise GatewayError(f"cannot revoke unknown grant {grant_id}")
            current = MissionStatus.model_validate_json(row[0])
            if current.state not in (MissionState.ACTIVE, MissionState.SUSPENDED):
                raise GatewayError(f"cannot revoke grant in terminal state {current.state.value}")
            updated = current.model_copy(update={"state": MissionState.REVOKED, "reason": reason,
                                                 "updated_at": now}).revalidate()
            self._conn.execute("UPDATE grant_status SET status_json=? WHERE grant_id=?",
                               (updated.model_dump_json(), grant_id))
            self._conn.execute("UPDATE grant_status SET audit_confirmed=0 WHERE grant_id=?", (grant_id,))
        if self._recorder is not None:
            self._recorder.mission_status(updated, self._actor)
        with self._lock, immediate_transaction(self._conn):
            self._conn.execute("UPDATE grant_status SET audit_confirmed=1 WHERE grant_id=?", (grant_id,))

    def complete(self, grant_id: str, now: datetime) -> None:
        self._set_terminal_state(grant_id, MissionState.COMPLETED, now)

    def suspend(self, grant_id: str, now: datetime, reason: str) -> None:
        self._set_terminal_state(grant_id, MissionState.SUSPENDED, now, reason)

    def _set_terminal_state(self, grant_id: str, state: MissionState, now: datetime,
                            reason: str | None = None) -> None:
        from gamis.schemas.mission import MissionStatus

        with self._lock, immediate_transaction(self._conn):
            row = self._conn.execute("SELECT status_json FROM grant_status WHERE grant_id=?",
                                     (grant_id,)).fetchone()
            if row is None:
                raise GatewayError(f"unknown grant {grant_id}")
            current = MissionStatus.model_validate_json(row[0])
            if current.state is not MissionState.ACTIVE:
                raise GatewayError(f"cannot transition grant from {current.state.value} to {state.value}")
            updated = current.model_copy(update={"state": state, "reason": reason, "updated_at": now}).revalidate()
            self._conn.execute("UPDATE grant_status SET status_json=?,audit_confirmed=0 WHERE grant_id=?",
                               (updated.model_dump_json(), grant_id))
        if self._recorder is not None:
            self._recorder.mission_status(updated, self._actor)
        with self._lock, immediate_transaction(self._conn):
            self._conn.execute("UPDATE grant_status SET audit_confirmed=1 WHERE grant_id=?", (grant_id,))

    def get(self, grant_id: str):
        from gamis.schemas.mission import MissionStatus

        with self._lock:
            row = self._conn.execute("SELECT status_json,audit_confirmed FROM grant_status WHERE grant_id=?",
                                     (grant_id,)).fetchone()
        if row is None:
            return None
        status = MissionStatus.model_validate_json(row[0])
        if not row[1] and status.state is MissionState.ACTIVE:
            return status.model_copy(update={"state": MissionState.SUSPENDED,
                                             "reason": "status activation is not durably audited"}).revalidate()
        return status


class GatewayStore:
    """Durable budgets, idempotency, action lifecycle, and signed receipt records."""

    def __init__(self, path: str | Path, *, recorder=None, actor: Principal | None = None,
                 authority_clock: Clock | None = None, allow_legacy_actions: bool = True,
                 case_revalidator: Callable | None = None, operator_active: Callable[[str], bool] | None = None):
        self._recorder, self._actor = recorder, actor
        self._authority_clock = authority_clock
        self._allow_legacy_actions = allow_legacy_actions
        self._case_revalidator = case_revalidator
        self._operator_active = operator_active
        self._conn = connect(path)
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS gateway_usage (
                mission_id TEXT NOT NULL, grant_id TEXT NOT NULL, assignment_id TEXT NOT NULL,
                worker_id TEXT NOT NULL, tool_id TEXT NOT NULL, calls INTEGER NOT NULL,
                PRIMARY KEY (mission_id, assignment_id, tool_id));
            CREATE TABLE IF NOT EXISTS gateway_evidence_usage (
                mission_id TEXT NOT NULL, assignment_id TEXT NOT NULL, byte_count INTEGER NOT NULL,
                PRIMARY KEY(mission_id,assignment_id));
            CREATE TABLE IF NOT EXISTS gateway_worker_evidence_usage (
                mission_id TEXT NOT NULL, worker_id TEXT NOT NULL, byte_count INTEGER NOT NULL,
                PRIMARY KEY(mission_id,worker_id));
            CREATE TABLE IF NOT EXISTS gateway_actions (
                mission_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, request_digest TEXT NOT NULL,
                state TEXT NOT NULL, request_id TEXT NOT NULL, receipt_json TEXT,
                result_digest TEXT, updated_at TEXT NOT NULL,
                PRIMARY KEY (mission_id, idempotency_key));
            CREATE TABLE IF NOT EXISTS gateway_requests (
                request_id TEXT PRIMARY KEY, request_digest TEXT NOT NULL, state TEXT NOT NULL,
                mission_id TEXT NOT NULL, assignment_id TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS gateway_receipts (
                receipt_id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
                receipt_json TEXT NOT NULL, result_json TEXT);
            CREATE TABLE IF NOT EXISTS gateway_reconciliations (
                mission_id TEXT NOT NULL, idempotency_key TEXT NOT NULL, evidence_reference TEXT NOT NULL,
                verified_at TEXT NOT NULL, PRIMARY KEY(mission_id,idempotency_key));
            CREATE TABLE IF NOT EXISTS action_grants (grant_id TEXT PRIMARY KEY, grant_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cases (
                case_id TEXT PRIMARY KEY, version INTEGER NOT NULL, state_json TEXT NOT NULL,
                updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS case_effects (
                operation_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, mission_id TEXT NOT NULL,
                action TEXT NOT NULL, version_before INTEGER NOT NULL, version_after INTEGER NOT NULL,
                effect_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS action_receipts (
                operation_id TEXT PRIMARY KEY, mission_id TEXT NOT NULL, case_id TEXT NOT NULL,
                arguments_digest TEXT NOT NULL, outcome TEXT NOT NULL, error_code TEXT,
                receipt_json TEXT NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS case_missions (
                mission_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, grant_id TEXT NOT NULL, expires_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS case_mission_limits (
                mission_id TEXT PRIMARY KEY REFERENCES case_missions(mission_id), max_calls INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS case_effect_authority (
                mission_id TEXT NOT NULL REFERENCES case_missions(mission_id), verb TEXT NOT NULL,
                PRIMARY KEY(mission_id, verb));
            CREATE TABLE IF NOT EXISTS case_inputs (
                receipt_id TEXT PRIMARY KEY REFERENCES gateway_receipts(receipt_id),
                case_id TEXT NOT NULL, mission_id TEXT NOT NULL, source TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS case_inputs_by_case ON case_inputs(case_id, mission_id);
            CREATE TABLE IF NOT EXISTS case_decisions (
                decision_ref TEXT PRIMARY KEY, mission_id TEXT NOT NULL, case_id TEXT NOT NULL,
                decision_json TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS case_decisions_by_mission ON case_decisions(mission_id);
            CREATE TABLE IF NOT EXISTS case_decision_audit (
                decision_ref TEXT PRIMARY KEY REFERENCES case_decisions(decision_ref), event_hash TEXT NOT NULL);
        """ + "".join(append_only_triggers(table) for table in
                      ("case_effects", "action_receipts", "case_missions", "case_effect_authority", "case_inputs", "case_decisions",
                       "case_decision_audit", "case_mission_limits")) + APPROVAL_SCHEMA)
        self._lock = threading.RLock()

    def close(self) -> None:
        self._conn.close()

    def reserve(self, request: ToolRequest, assignment: AgentAssignment, grant: MissionGrant,
                *, action: bool, definition: ToolDefinition, now: datetime, attempt: int = 0) -> None:
        """Reserve one call against every budget. A retry (``attempt`` > 0) is a separate reservation, so it is
        charged to the worker, assignment, tool and case caps exactly like a fresh call."""
        reservation_id = request.request_id if attempt == 0 else f"{request.request_id}:retry{attempt}"
        with self._lock, immediate_transaction(self._conn):
            if self._authority_clock is not None and not current_capability(
                    self._conn, assignment, grant, self._authority_clock()):
                raise AuthorizationDenied("worker assignment is revoked, expired, unissued, or inactive")
            previous_request = self._conn.execute(
                "SELECT request_digest FROM gateway_requests WHERE request_id=?", (reservation_id,)).fetchone()
            if previous_request is not None:
                raise AuthorizationDenied("request_id has already been reserved; request replay is rejected")
            if action:
                if request.idempotency_key is None:
                    raise AuthorizationDenied("ACTION requires a stable idempotency_key")
                prior = self._conn.execute(
                    "SELECT request_digest,state FROM gateway_actions WHERE mission_id=? AND idempotency_key=?",
                    (request.mission_id, request.idempotency_key)).fetchone()
                if prior is not None:
                    raise DuplicateAction(
                        f"ACTION key already exists in state {prior['state']}; no redispatch is allowed")

            mission_calls = self._conn.execute(
                "SELECT COALESCE(SUM(calls),0) FROM gateway_usage WHERE mission_id=?",
                (request.mission_id,)).fetchone()[0]
            committed_actions = self._conn.execute(
                "SELECT COUNT(*) FROM action_receipts WHERE mission_id=?", (request.mission_id,)).fetchone()[0]
            assignment_calls = self._conn.execute(
                "SELECT COALESCE(SUM(calls),0) FROM gateway_usage WHERE mission_id=? AND assignment_id=?",
                (request.mission_id, assignment.assignment_id)).fetchone()[0]
            worker_calls = self._conn.execute(
                "SELECT COALESCE(SUM(calls),0) FROM gateway_usage WHERE mission_id=? AND worker_id=?",
                (request.mission_id, request.worker_id)).fetchone()[0]
            worker_tool_calls = self._conn.execute(
                "SELECT COALESCE(SUM(calls),0) FROM gateway_usage WHERE mission_id=? AND worker_id=? AND tool_id=?",
                (request.mission_id, request.worker_id, request.tool_id)).fetchone()[0]
            tool_calls = self._conn.execute(
                "SELECT calls FROM gateway_usage WHERE mission_id=? AND assignment_id=? AND tool_id=?",
                (request.mission_id, assignment.assignment_id, request.tool_id)).fetchone()
            limit = next(x.max_calls for x in assignment.tool_call_limits if x.tool_id == request.tool_id)
            if mission_calls + committed_actions >= min(CASE_TOOL_CALL_CAP, grant.global_resource_limits.max_tool_calls):
                raise BudgetExceeded("mission tool-call budget exhausted")
            if assignment_calls >= assignment.resource_limits.max_tool_calls:
                raise BudgetExceeded("worker assignment tool-call budget exhausted")
            if worker_calls >= WORKER_TOOL_CALL_CAP:
                raise BudgetExceeded(f"worker hard cap of {WORKER_TOOL_CALL_CAP} tool calls per case exhausted")
            premise = any(entry.resource_type == PREMISE_RESOURCE for entry in assignment.authorized_scope)
            assignment_tool_calls = 0 if tool_calls is None else tool_calls[0]
            accounted_calls = assignment_tool_calls if premise else max(worker_tool_calls, assignment_tool_calls)
            if accounted_calls >= limit:
                raise BudgetExceeded(f"tool-call budget exhausted for {request.tool_id}")
            self._conn.execute(
                "INSERT INTO gateway_usage VALUES (?, ?, ?, ?, ?, 1) "
                "ON CONFLICT(mission_id,assignment_id,tool_id) DO UPDATE SET calls=calls+1",
                (request.mission_id, grant.grant_id, assignment.assignment_id, request.worker_id, request.tool_id))
            self._conn.execute("INSERT INTO gateway_requests VALUES (?, ?, 'RESERVED', ?, ?, ?)",
                               (reservation_id, request.request_digest(), request.mission_id,
                                assignment.assignment_id, now.isoformat()))
            if action:
                self._conn.execute("INSERT INTO gateway_actions VALUES (?, ?, ?, 'RESERVED', ?, NULL, NULL, ?)",
                                   (request.mission_id, request.idempotency_key, request.request_digest(),
                                    request.request_id, now.isoformat()))

    def transition(self, request: ToolRequest, state: str, now: datetime, *,
                   receipt: ToolReceipt | None = None, result: Any = None) -> None:
        if state not in {"DISPATCHED", "COMMITTED", "VERIFIED", "UNCERTAIN"}:
            raise ValueError(f"invalid action state {state}")
        if request.idempotency_key is None:
            raise GatewayError("ACTION lifecycle lost its idempotency key")
        with self._lock, immediate_transaction(self._conn):
            row = self._conn.execute(
                "SELECT state FROM gateway_actions WHERE mission_id=? AND idempotency_key=?",
                (request.mission_id, request.idempotency_key)).fetchone()
            allowed = {"RESERVED": {"DISPATCHED"}, "DISPATCHED": {"COMMITTED", "UNCERTAIN"},
                       "COMMITTED": {"VERIFIED", "UNCERTAIN"}}
            if row is None or state not in allowed.get(row["state"], set()):
                raise GatewayError(f"invalid action lifecycle transition to {state}")
            self._conn.execute("UPDATE gateway_actions SET state=?, receipt_json=?, result_digest=?, updated_at=? "
                               "WHERE mission_id=? AND idempotency_key=?",
                               (state, None if receipt is None else receipt.model_dump_json(),
                                None if result is None else canonical_digest(result),
                                now.isoformat(), request.mission_id, request.idempotency_key))
            self._conn.execute("UPDATE gateway_requests SET state=?, updated_at=? WHERE request_id=?",
                               (state, now.isoformat(), request.request_id))

    def charge_evidence(self, request: ToolRequest, assignment: AgentAssignment, grant: MissionGrant,
                        byte_count: int) -> None:
        with self._lock, immediate_transaction(self._conn):
            mission_bytes = self._conn.execute(
                "SELECT COALESCE(SUM(byte_count),0) FROM gateway_evidence_usage WHERE mission_id=?",
                (request.mission_id,)).fetchone()[0]
            row = self._conn.execute(
                "SELECT byte_count FROM gateway_evidence_usage WHERE mission_id=? AND assignment_id=?",
                (request.mission_id, assignment.assignment_id)).fetchone()
            assignment_bytes = 0 if row is None else row[0]
            row = self._conn.execute(
                "SELECT byte_count FROM gateway_worker_evidence_usage WHERE mission_id=? AND worker_id=?",
                (request.mission_id, request.worker_id)).fetchone()
            worker_bytes = 0 if row is None else row[0]
            if assignment_bytes + byte_count > assignment.resource_limits.max_evidence_bytes:
                raise BudgetExceeded("worker evidence-byte budget exhausted")
            if worker_bytes + byte_count > assignment.resource_limits.max_evidence_bytes:
                raise BudgetExceeded("worker mission-wide evidence-byte budget exhausted")
            if mission_bytes + byte_count > grant.global_resource_limits.max_evidence_bytes:
                raise BudgetExceeded("mission evidence-byte budget exhausted")
            self._conn.execute(
                "INSERT INTO gateway_evidence_usage VALUES (?, ?, ?) "
                "ON CONFLICT(mission_id,assignment_id) DO UPDATE SET byte_count=byte_count+excluded.byte_count",
                (request.mission_id, assignment.assignment_id, byte_count))
            self._conn.execute(
                "INSERT INTO gateway_worker_evidence_usage VALUES (?, ?, ?) "
                "ON CONFLICT(mission_id,worker_id) DO UPDATE SET byte_count=byte_count+excluded.byte_count",
                (request.mission_id, request.worker_id, byte_count))

    def uncertain(self, request: ToolRequest, now: datetime) -> None:
        with self._lock, immediate_transaction(self._conn):
            if request.idempotency_key is not None:
                self._conn.execute("UPDATE gateway_actions SET state='UNCERTAIN', updated_at=? "
                                   "WHERE mission_id=? AND idempotency_key=? "
                                   "AND state IN ('RESERVED','DISPATCHED','COMMITTED')",
                                   (now.isoformat(), request.mission_id, request.idempotency_key))
            self._conn.execute("UPDATE gateway_requests SET state='UNCERTAIN',updated_at=? WHERE request_id=?",
                               (now.isoformat(), request.request_id))
            grant = self._conn.execute(
                "SELECT grant_id FROM gateway_usage WHERE mission_id=? AND assignment_id=? LIMIT 1",
                (request.mission_id, request.assignment_id)).fetchone()
        if self._recorder is not None and request.idempotency_key is not None and grant is not None:
            from gamis.audit.events import AuditEventType
            self._recorder.recovery_event(
                AuditEventType.ACTION_RECONCILIATION_REQUIRED, self._actor, mission_id=request.mission_id,
                grant_id=grant["grant_id"], correlation_id=request.request_id,
                assignment_id=request.assignment_id, worker_id=request.worker_id,
                state="UNCERTAIN", reason="ACTION outcome is uncertain; redispatch is prohibited.")

    def store_result(self, request: ToolRequest, receipt: ToolReceipt, result: Any, *, case_id: str | None = None
                     ) -> None:
        with self._lock, immediate_transaction(self._conn):
            capture = case_id is not None and receipt.execution_status is ExecutionStatus.SUCCEEDED
            self._conn.execute("INSERT INTO gateway_receipts VALUES (?, ?, ?, ?)",
                               (receipt.receipt_id, request.request_id, receipt.model_dump_json(),
                                canonicalize(result).decode() if capture else None))
            if capture:
                self._conn.execute("INSERT INTO case_inputs VALUES (?, ?, ?, ?)",
                                   (receipt.receipt_id, case_id, request.mission_id, request.arguments["source"]))
            self._conn.execute("UPDATE gateway_requests SET state='COMPLETED',updated_at=? "
                               "WHERE request_id IN (?, ?) AND state='RESERVED'",
                               (receipt.completed_at.isoformat(), request.request_id,
                                f"{request.request_id}:retry1"))

    def receipt(self, receipt_id: str) -> ToolReceipt:
        with self._lock:
            row = self._conn.execute("SELECT receipt_json FROM gateway_receipts WHERE receipt_id=?",
                                     (receipt_id,)).fetchone()
        if row is None:
            raise GatewayError(f"unknown receipt {receipt_id}")
        return ToolReceipt.model_validate_json(row[0])

    def register_case_mission(self, grant: MissionGrant, case_id: str) -> None:
        with self._lock, immediate_transaction(self._conn):
            self._conn.execute("INSERT INTO case_missions VALUES (?, ?, ?, ?)",
                               (grant.mission_id, case_id, grant.grant_id, grant.expires_at.isoformat()))
            self._conn.execute("INSERT INTO case_mission_limits VALUES (?, ?)",
                               (grant.mission_id, grant.global_resource_limits.max_tool_calls))
            self._conn.executemany("INSERT INTO case_effect_authority VALUES (?, ?)",
                                   ((grant.mission_id, entry.selector) for entry in grant.authorized_scope
                                    if entry.resource_type == "case-effect"))
            self._conn.execute("INSERT OR IGNORE INTO cases VALUES (?, 1, ?, ?)",
                               (case_id, json.dumps(initial_case_state(), sort_keys=True), grant.issued_at.isoformat()))

    def _case_evidence_revision(self, case_id: str) -> int:
        return self._conn.execute(
            "SELECT COALESCE(MAX(rowid), 0) FROM case_inputs WHERE case_id=?", (case_id,)).fetchone()[0]

    def case_snapshot(self, case_id: str, mission_id: str) -> tuple[int, int, tuple]:
        """Read revisions and their incident inputs in one SQLite snapshot."""
        with self._lock, immediate_transaction(self._conn):
            case = self._conn.execute("SELECT version FROM cases WHERE case_id=?", (case_id,)).fetchone()
            if case is None:
                raise GatewayError("unknown governed evidence case")
            rows = self._conn.execute(
                "SELECT source, receipt_json, result_json FROM case_inputs JOIN gateway_receipts USING(receipt_id) "
                "WHERE case_id=? AND mission_id=? ORDER BY case_inputs.rowid", (case_id, mission_id)).fetchall()
            return case["version"], self._case_evidence_revision(case_id), tuple(
                (r["source"], ToolReceipt.model_validate_json(r["receipt_json"]), json.loads(r["result_json"]))
                for r in rows)

    def record_case_decision(self, decision: dict[str, Any]) -> str:
        ref = "DEC-" + canonical_digest(decision)
        with self._lock, immediate_transaction(self._conn):
            mission = self._conn.execute("SELECT case_id FROM case_missions WHERE mission_id=?",
                                         (decision["mission_id"],)).fetchone()
            if mission is None or mission[0] != decision["case_id"]:
                raise GatewayError("decision falls outside a governed case mission")
            self._conn.execute("INSERT OR IGNORE INTO case_decisions VALUES (?, ?, ?, ?)",
                               (ref, decision["mission_id"], decision["case_id"], canonicalize(decision).decode()))
        return ref

    def case_decision(self, mission_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT decision_ref,decision_json FROM case_decisions "
                                     "JOIN case_decision_audit USING(decision_ref) WHERE mission_id=? "
                                     "ORDER BY case_decisions.rowid DESC LIMIT 1", (mission_id,)).fetchone()
        if row is None:
            return None
        decision = json.loads(row["decision_json"])
        if row["decision_ref"] != "DEC-" + canonical_digest(decision):
            raise GatewayError("stored evidence decision failed its digest check")
        return {"decision_ref": row["decision_ref"], **decision}

    def confirm_case_decision_audit(self, decision_ref: str, event_hash: str) -> None:
        with self._lock, immediate_transaction(self._conn):
            self._conn.execute("INSERT OR IGNORE INTO case_decision_audit VALUES (?, ?)",
                               (decision_ref, event_hash))

    def action_state(self, mission_id: str, idempotency_key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT state FROM gateway_actions WHERE mission_id=? AND idempotency_key=?",
                                     (mission_id, idempotency_key)).fetchone()
        return None if row is None else row[0]

    def checkpoint_state(self, mission_id: str) -> dict[str, Any]:
        with self._lock:
            usage = [dict(row) for row in self._conn.execute(
                "SELECT assignment_id,worker_id,tool_id,calls FROM gateway_usage WHERE mission_id=? "
                "ORDER BY assignment_id,tool_id", (mission_id,))]
            evidence_usage = [dict(row) for row in self._conn.execute(
                "SELECT assignment_id,byte_count FROM gateway_evidence_usage WHERE mission_id=? "
                "ORDER BY assignment_id", (mission_id,))]
            actions = [dict(row) for row in self._conn.execute(
                "SELECT idempotency_key,request_digest,state,request_id,result_digest,updated_at "
                "FROM gateway_actions WHERE mission_id=? ORDER BY idempotency_key", (mission_id,))]
            requests = [dict(row) for row in self._conn.execute(
                "SELECT request_id,request_digest,state,assignment_id,updated_at FROM gateway_requests "
                "WHERE mission_id=? ORDER BY request_id", (mission_id,))]
            reconciliations = [dict(row) for row in self._conn.execute(
                "SELECT idempotency_key,evidence_reference,verified_at FROM gateway_reconciliations "
                "WHERE mission_id=? ORDER BY idempotency_key", (mission_id,))]
        from gamis.security.digest import canonical_digest
        for action in actions:
            action["idempotency_key"] = canonical_digest(action["idempotency_key"])
        for item in reconciliations:
            item["idempotency_key"] = canonical_digest(item["idempotency_key"])
            item["evidence_reference"] = canonical_digest(item["evidence_reference"])
        return {
            "tool_usage": usage, "evidence_usage": evidence_usage, "actions": actions,
            "requests": requests, "reconciliations": reconciliations,
            "approval_reuse": "No approval is reused; protected ACTION requests are revalidated per dispatch.",
        }

    def list_receipts(self) -> tuple[ToolReceipt, ...]:
        with self._lock:
            rows = self._conn.execute("SELECT receipt_json FROM gateway_receipts ORDER BY rowid").fetchall()
        return tuple(ToolReceipt.model_validate_json(r[0]) for r in rows)

    def reconcile_uncertain(self, mission_id: str, idempotency_key: str, *,
                            evidence_reference: str, verified_by_operator: bool) -> None:
        """Close a known UNCERTAIN item only after a trusted operator supplied reconciliation evidence.

        This never dispatches or resets an action. A false or absent attestation leaves the record uncertain.
        """
        if not evidence_reference.strip() or not verified_by_operator:
            raise GatewayError("reconciliation requires explicit operator verification and an evidence reference")
        with self._lock, immediate_transaction(self._conn):
            row = self._conn.execute(
                "SELECT state FROM gateway_actions WHERE mission_id=? AND idempotency_key=?",
                (mission_id, idempotency_key)).fetchone()
            if row is None or row["state"] != "UNCERTAIN":
                raise GatewayError("only an UNCERTAIN action can be reconciled")
            grant = self._conn.execute(
                "SELECT grant_id FROM gateway_usage WHERE mission_id=? LIMIT 1", (mission_id,)).fetchone()
            if grant is None:
                raise GatewayError("uncertain action has no durable mission authorization record")
            self._conn.execute("UPDATE gateway_actions SET state='VERIFIED',updated_at=? "
                               "WHERE mission_id=? AND idempotency_key=?",
                               (datetime.now(timezone.utc).isoformat(), mission_id, idempotency_key))
            self._conn.execute("INSERT INTO gateway_reconciliations VALUES (?, ?, ?, ?)",
                               (mission_id, idempotency_key, evidence_reference,
                                datetime.now(timezone.utc).isoformat()))
            self._conn.execute("UPDATE gateway_requests SET state='VERIFIED',updated_at=? "
                               "WHERE mission_id=? AND request_id=(SELECT request_id FROM gateway_actions "
                               "WHERE mission_id=? AND idempotency_key=?)",
                               (datetime.now(timezone.utc).isoformat(), mission_id, mission_id, idempotency_key))
        if self._recorder is not None:
            from gamis.audit.events import AuditEventType
            self._recorder.recovery_event(
                AuditEventType.ACTION_RECONCILED, self._actor, mission_id=mission_id,
                grant_id=grant["grant_id"], correlation_id=idempotency_key, state="VERIFIED",
                reason="Operator attestation recorded; no adapter redispatch occurred.",
                evidence_reference=evidence_reference)


    # -- ACTION grants and the simulated case sink ---------------------------------------------------
    def issue_action_grant(self, grant: ActionGrant) -> ActionGrant:
        """Store a runtime-issued ACTION grant and create its case at version 1 if it does not exist yet."""
        grant = ActionGrant.model_validate(grant.model_dump())
        with self._lock, immediate_transaction(self._conn):
            if self._conn.execute("SELECT 1 FROM action_grants WHERE grant_id=?", (grant.grant_id,)).fetchone():
                raise GatewayError(f"ACTION grant {grant.grant_id} already exists")
            self._conn.execute("INSERT INTO action_grants VALUES (?, ?)", (grant.grant_id, grant.model_dump_json()))
            self._conn.execute("INSERT OR IGNORE INTO cases VALUES (?, 1, ?, ?)",
                               (grant.case_id, json.dumps(initial_case_state(), sort_keys=True),
                                grant.issued_at.isoformat()))
        return grant

    def approve_action_grant(self, grant_id: str, approver_id: str, now: datetime, *,
                             operation_id: str, expected_version: int, justification_ref: str) -> ActionGrant:
        """Record the isolated case operation reviewed by the trusted local operator."""
        with self._lock, immediate_transaction(self._conn):
            grant = self._action_grant(grant_id)
            if grant is not None and (not self._allow_legacy_actions or self._conn.execute(
                    "SELECT 1 FROM case_missions WHERE mission_id=?", (grant.mission_id,)).fetchone()):
                raise GatewayError("governed approval requires an authenticated operator decision")
            if grant is None:
                raise GatewayError(f"unknown ACTION grant {grant_id}")
            if ActionVerb.ISOLATE not in grant.allowed_actions:
                raise GatewayError("approval only applies to grants that allow isolate")
            if grant.approved_arguments_digest is not None:
                raise GatewayError("ACTION grant is already approved")
            if not grant.issued_at <= now < grant.expires_at:
                raise GatewayError("cannot approve an inactive ACTION grant")
            arguments = {"case_id": grant.case_id, "action": ActionVerb.ISOLATE.value,
                         "operation_id": operation_id, "expected_version": expected_version,
                         "justification_ref": justification_ref}
            approved = ActionGrant.model_validate({**grant.model_dump(), "approved_by": approver_id,
                                                   "approved_at": now,
                                                   "approved_arguments_digest": canonical_digest(arguments)})
            self._conn.execute("UPDATE action_grants SET grant_json=? WHERE grant_id=?",
                               (approved.model_dump_json(), grant_id))
        return approved

    def queue_approval(self, grant_id: str, worker_id: str, *, operation_id: str, expected_version: int,
                       justification_ref: str, now: datetime) -> ApprovalRecord:
        with self._lock, immediate_transaction(self._conn):
            grant = self._action_grant(grant_id)
            identity = identity_row(self._conn, worker_id)
            if (grant is None or ActionVerb.ISOLATE not in grant.allowed_actions
                    or not grant.issued_at <= now < grant.expires_at or not identity or not identity["enabled"]
                    or identity["principal_type"] != PrincipalType.SUPERVISOR.value):
                raise ActionDenied("APPROVAL_SCOPE_INVALID", "the proposed action has no current authority")
            args = {"case_id": grant.case_id, "action": "isolate", "operation_id": operation_id,
                    "expected_version": expected_version, "justification_ref": justification_ref}
            decision = self._assert_case_decision(grant.mission_id, args, now)
            if decision is None:
                raise ActionDenied("EVIDENCE_DECISION_REQUIRED", "approval requires a governed case")
            digest = canonical_digest(args)
            existing = self._conn.execute("SELECT * FROM case_approvals WHERE assignment_id=? AND operation_id=?",
                                          (grant_id, operation_id)).fetchone()
            if existing is not None:
                record = record_from_row(existing)
                if record.binding.arguments_digest != digest or record.binding.worker_id != worker_id:
                    raise ActionDenied("APPROVAL_BINDING_MISMATCH", "approval already exists for different arguments")
                return self._expire_approval(record, now)
            binding = ApprovalBinding(approval_id=f"APR-{uuid.uuid4().hex}", mission_id=grant.mission_id,
                assignment_id=grant_id, worker_id=worker_id, case_id=grant.case_id, action="isolate",
                operation_id=operation_id, arguments_digest=digest, decision_ref=justification_ref,
                evidence_revision=decision["evidence_revision"], case_version=expected_version, issued_at=now,
                expires_at=grant.expires_at)
            self._conn.execute("INSERT INTO case_approvals VALUES (?,?,?,?,'PENDING',?,?,NULL)",
                (binding.approval_id, grant_id, operation_id, binding.model_dump_json(), utc_text(binding.expires_at),
                 utc_text(now)))
            self._approval_audit(binding, ApprovalState.PENDING, now, None)
            return ApprovalRecord(binding=binding, state=ApprovalState.PENDING, updated_at=now)

    def approval(self, approval_id: str, now: datetime) -> ApprovalRecord:
        with self._lock, immediate_transaction(self._conn):
            return self._expire_approval(self._approval(approval_id), now)

    def list_approvals(self, now: datetime, limit: int, *, mission_id: str | None = None) -> tuple[ApprovalRecord, ...]:
        with self._lock, immediate_transaction(self._conn):
            rows = self._conn.execute("SELECT * FROM case_approvals WHERE (? IS NULL OR json_extract(binding_json,'$.mission_id')=?) "
                                      "ORDER BY rowid DESC LIMIT ?", (mission_id, mission_id, limit)).fetchall()
            return tuple(self._expire_approval(record_from_row(row), now) for row in rows)

    def decide_approval(self, approval_id: str, decision: str, operator_id: str, now: datetime) -> ApprovalRecord:
        # Expiry is a durable transition even when it prevents a requested approval decision.
        if self._operator_active is None or not self._operator_active(operator_id):
            raise ActionDenied("OPERATOR_AUTH_REQUIRED", "operator is not provisioned")
        self.approval(approval_id, now)
        with self._lock, immediate_transaction(self._conn):
            now = self._authority_clock() if self._authority_clock is not None else now
            record = self._approval(approval_id)
            allowed, next_state = TRANSITIONS[decision]
            if record.state not in allowed or now >= record.binding.expires_at:
                raise ActionDenied("APPROVAL_STATE_CONFLICT", "approval cannot make the requested transition")
            if next_state is ApprovalState.APPROVED:
                self._assert_case_decision(record.binding.mission_id, record.binding.arguments(), now)
                now = self._authority_clock() if self._authority_clock is not None else now
                if now >= record.binding.expires_at:
                    raise ActionDenied("APPROVAL_STATE_CONFLICT", "approval expired during validation")
            positive = next_state is ApprovalState.APPROVED
            updated = self._change_approval(record, next_state, now, operator_id, mirror=positive)
        if not positive:
            # A failed mirror append must never roll back an authenticated denial.
            self._mirror_approval(record.binding, next_state, now, operator_id)
        return updated

    def _approval(self, approval_id: str) -> ApprovalRecord:
        row = self._conn.execute("SELECT * FROM case_approvals WHERE approval_id=?", (approval_id,)).fetchone()
        if row is None:
            raise KeyError(approval_id)
        return record_from_row(row)

    def _expire_approval(self, record: ApprovalRecord, now: datetime) -> ApprovalRecord:
        if record.state in {ApprovalState.PENDING, ApprovalState.APPROVED} and now >= record.binding.expires_at:
            return self._change_approval(record, ApprovalState.EXPIRED, now, None)
        return record

    def _change_approval(self, record: ApprovalRecord, state: ApprovalState, now: datetime,
                         operator_id: str | None, *, mirror: bool = True) -> ApprovalRecord:
        approved_by = operator_id if state is ApprovalState.APPROVED else record.approved_by
        binding = record.binding
        if self._conn.execute("UPDATE case_approvals SET state=?,updated_at=?,approved_by=? "
                "WHERE approval_id=? AND state=?", (state.value, utc_text(now), approved_by,
                                                     binding.approval_id, record.state.value)).rowcount != 1:
            raise ActionDenied("APPROVAL_STATE_CONFLICT", "approval was concurrently changed")
        self._approval_audit(binding, state, now, operator_id, mirror=mirror)
        return ApprovalRecord(binding=binding, state=state, updated_at=now, approved_by=approved_by)

    def _approval_audit(self, binding: ApprovalBinding, state: ApprovalState, now: datetime,
                        operator_id: str | None, *, mirror: bool = True) -> None:
        self._conn.execute("INSERT INTO approval_history "
            "(approval_id,state,operator_id,binding_digest,changed_at) VALUES (?,?,?,?,?)",
            (binding.approval_id, state.value, operator_id, binding.digest(), utc_text(now)))
        if mirror:
            self._mirror_approval(binding, state, now, operator_id)

    def _mirror_approval(self, binding: ApprovalBinding, state: ApprovalState, now: datetime,
                         operator_id: str | None) -> None:
        if self._recorder is not None:
            self._recorder.emit(AuditEventType.APPROVAL_STATE_CHANGED, self._actor, binding.approval_id,
                ApprovalStatePayload(approval_id=binding.approval_id, state=state.value, operator_id=operator_id,
                                     binding_digest=binding.digest(), changed_at=now),
                mission_id=binding.mission_id, assignment_id=binding.assignment_id, worker_id=binding.worker_id)

    def _assert_approved(self, request: ToolRequest, now: datetime) -> ApprovalRecord:
        row = self._conn.execute("SELECT * FROM case_approvals WHERE assignment_id=? AND operation_id=?",
                                 (request.assignment_id, request.arguments["operation_id"])).fetchone()
        if row is None:
            raise ActionDenied("ACTION_NOT_APPROVED", "isolate requires an operator approval of the exact action")
        record = record_from_row(row)
        binding = record.binding
        if (request.mission_id != binding.mission_id or request.worker_id != binding.worker_id
                or request.arguments_digest() != binding.arguments_digest):
            raise ActionDenied("APPROVAL_BINDING_MISMATCH", "operator approval is for different arguments")
        if (record.state is not ApprovalState.APPROVED or not record.approved_by or now >= binding.expires_at
                or self._operator_active is None or not self._operator_active(record.approved_by)):
            raise ActionDenied("ACTION_NOT_APPROVED", "operator approval is unavailable, stale, or consumed")
        return record

    def action_grant(self, grant_id: str) -> ActionGrant | None:
        with self._lock:
            return self._action_grant(grant_id)

    def _action_grant(self, grant_id: str) -> ActionGrant | None:
        row = self._conn.execute("SELECT grant_json FROM action_grants WHERE grant_id=?", (grant_id,)).fetchone()
        return None if row is None else ActionGrant.model_validate_json(row[0])

    def case_state(self, case_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT version,state_json FROM cases WHERE case_id=?", (case_id,)).fetchone()
        return None if row is None else {"case_id": case_id, "version": row[0], "state": json.loads(row[1])}

    def call_usage(self, mission_id: str) -> dict[str, Any]:
        """Tool calls charged so far (retries included): case total and per worker."""
        with self._lock:
            rows = self._conn.execute("SELECT worker_id,SUM(calls) AS calls FROM gateway_usage WHERE mission_id=? "
                                      "GROUP BY worker_id ORDER BY worker_id", (mission_id,)).fetchall()
        workers = {r["worker_id"]: r["calls"] for r in rows}
        return {"case": sum(workers.values()), "workers": workers}

    def action_receipts(self, mission_id: str) -> tuple[dict[str, Any], ...]:
        """Committed case_action outcomes for a mission (applied and STALE_VERSION denials), oldest first."""
        with self._lock:
            rows = self._conn.execute("SELECT operation_id,case_id,outcome,error_code,receipt_json,result_json "
                                      "FROM action_receipts WHERE mission_id=? ORDER BY rowid", (mission_id,)).fetchall()
        return tuple({"operation_id": r["operation_id"], "case_id": r["case_id"], "outcome": r["outcome"],
                      "error_code": r["error_code"],
                      "receipt_id": ToolReceipt.model_validate_json(r["receipt_json"]).receipt_id,
                      "result": json.loads(r["result_json"])} for r in rows)

    def case_effects(self, case_id: str) -> tuple[dict[str, Any], ...]:
        with self._lock:
            rows = self._conn.execute("SELECT operation_id,action,version_before,version_after,effect_json "
                                      "FROM case_effects WHERE case_id=? ORDER BY rowid", (case_id,)).fetchall()
        return tuple({**dict(r), "effect": json.loads(r["effect_json"])} for r in rows)

    def bump_case_version(self, case_id: str, now: datetime) -> int:
        """New evidence changed the case: any decision evaluated against the old version is now stale."""
        with self._lock, immediate_transaction(self._conn):
            if self._conn.execute("UPDATE cases SET version=version+1,updated_at=? WHERE case_id=?",
                                  (now.isoformat(), case_id)).rowcount != 1:
                raise GatewayError(f"unknown case {case_id}")
            return self._conn.execute("SELECT version FROM cases WHERE case_id=?", (case_id,)).fetchone()[0]

    def commit_case_action(self, request: ToolRequest, *, requester_type: PrincipalType, clock: Clock,
                           make_receipt: Callable[[ExecutionStatus, dict[str, Any] | None, str | None], ToolReceipt]
                           ) -> _ActionOutcome:
        """One transaction: revalidate grant, expiry, verb, approval and role; replay a known operation_id;
        fence on expected_version; then apply the effect and store it with its receipt atomically."""
        args = request.arguments
        case_id, action, expected = args["case_id"], args["action"], args["expected_version"]
        operation_id = args["operation_id"]
        commit_deadline = None

        def commit(connection) -> None:
            if commit_deadline is not None and clock() >= commit_deadline:
                raise ActionDenied("ACTION_GRANT_EXPIRED", "case authority expired before commitment")
            connection.execute("COMMIT")

        with self._lock, immediate_transaction(self._conn, commit=commit):
            now = clock()
            if self._authority_clock is not None:
                identity = identity_row(self._conn, request.worker_id)
                if not identity or not identity["enabled"] or identity["principal_type"] != PrincipalType.SUPERVISOR.value:
                    raise ActionDenied("ACTION_ROLE_DENIED", "supervisor is inactive")
            grant = self._action_grant(request.assignment_id)
            if grant is None or grant.case_id != case_id or grant.mission_id != request.mission_id:
                raise ActionDenied("ACTION_GRANT_MISSING", "no ACTION grant covers this mission and case")
            if now >= grant.expires_at:
                raise ActionDenied("ACTION_GRANT_EXPIRED", f"ACTION grant expired at {grant.expires_at.isoformat()}")
            if now < grant.issued_at:
                raise ActionDenied("ACTION_GRANT_NOT_YET_VALID", "ACTION grant is not yet active")
            if action not in grant.allowed_actions:
                raise ActionDenied("ACTION_NOT_ALLOWED", f"{action!r} is not in the grant's allowed_actions")
            scoped = self._conn.execute("SELECT 1 FROM case_missions WHERE mission_id=?",
                                        (request.mission_id,)).fetchone() is not None
            approval = None
            if action == ActionVerb.ISOLATE:
                if scoped:
                    approval = self._assert_approved(request, now)
                elif (not self._allow_legacy_actions or grant.approved_arguments_digest != request.arguments_digest()
                      or grant.approved_at is None or not grant.issued_at <= grant.approved_at <= now):
                    raise ActionDenied("ACTION_NOT_APPROVED", "isolate requires approval of the exact operation")
            if requester_type is not PrincipalType.SUPERVISOR:
                raise ActionDenied("ACTION_ROLE_DENIED", "only the supervisor may request case_action")

            prior = self._conn.execute("SELECT * FROM action_receipts WHERE operation_id=?",
                                       (operation_id,)).fetchone()
            if prior is not None:
                if prior["arguments_digest"] != request.arguments_digest() or prior["mission_id"] != request.mission_id:
                    raise DuplicateAction("operation_id was already used for a different action")
                return _ActionOutcome(prior["outcome"], prior["error_code"],
                                      ToolReceipt.model_validate_json(prior["receipt_json"]),
                                      json.loads(prior["result_json"]), replayed=True)

            decision = self._assert_case_decision(request.mission_id, args, now)
            if approval is not None and (decision is None or
                    approval.binding.evidence_revision != decision["evidence_revision"]):
                raise ActionDenied("APPROVAL_BINDING_MISMATCH", "approval is tied to another evidence revision")
            used = (self._conn.execute("SELECT COALESCE(SUM(calls),0) FROM gateway_usage WHERE mission_id=?",
                                       (request.mission_id,)).fetchone()[0]
                    + self._conn.execute("SELECT COUNT(*) FROM action_receipts WHERE mission_id=?",
                                         (request.mission_id,)).fetchone()[0])
            limit = self._conn.execute("SELECT max_calls FROM case_mission_limits WHERE mission_id=?",
                                       (request.mission_id,)).fetchone()
            if scoped and limit is None:
                raise ActionDenied("CASE_BUDGET_UNAVAILABLE", "signed case budget is missing; submit a new mission")
            cap = CASE_TOOL_CALL_CAP if limit is None else min(CASE_TOOL_CALL_CAP, limit[0])
            if used >= cap:
                raise ActionDenied("CASE_BUDGET_EXHAUSTED", f"case already used {used} of {cap} calls")

            case = self._conn.execute("SELECT version,state_json FROM cases WHERE case_id=?", (case_id,)).fetchone()
            base = {"case_id": case_id, "action": action, "grant_id": grant.grant_id, "operation_id": operation_id,
                    "justification_ref": args["justification_ref"], "expected_version": expected}
            if expected != case["version"]:
                result = {**base, "outcome": "DENIED", "code": "STALE_VERSION", "current_version": case["version"]}
                outcome = _ActionOutcome("DENIED", "STALE_VERSION",
                                         make_receipt(ExecutionStatus.REJECTED, None, "STALE_VERSION"), result, False)
            else:
                now = clock()  # Full cryptographic and evidence verification may have exhausted the approval window.
                scope = self._conn.execute("SELECT expires_at FROM case_missions WHERE mission_id=?",
                                           (request.mission_id,)).fetchone()
                deadlines = [grant.expires_at]
                if scope is not None:
                    deadlines.append(datetime.fromisoformat(scope[0]))
                if approval is not None:
                    deadlines.append(approval.binding.expires_at)
                commit_deadline = min(deadlines)
                if not grant.issued_at <= now < commit_deadline:
                    raise ActionDenied("ACTION_GRANT_EXPIRED", "case authority expired before commitment")
                state, effect = apply_case_action(json.loads(case["state_json"]), action, now)
                if self._conn.execute("UPDATE cases SET version=version+1,state_json=?,updated_at=? "
                                      "WHERE case_id=? AND version=?",
                                      (json.dumps(state, sort_keys=True), now.isoformat(), case_id,
                                       expected)).rowcount != 1:
                    raise GatewayError("case version changed inside the commit transaction")
                result = {**base, "outcome": "APPLIED", "version_before": expected, "version_after": expected + 1,
                          **{k: v for k, v in effect.items() if v is not None and k != "action"}}
                if approval is not None:
                    self._change_approval(approval, ApprovalState.CONSUMED, now, approval.approved_by)
                    result.update(approval_id=approval.binding.approval_id, approved_by=approval.approved_by)
                elif grant.approved_by is not None and action == ActionVerb.ISOLATE:
                    result["approved_by"] = grant.approved_by
                outcome = _ActionOutcome("APPLIED", None, make_receipt(ExecutionStatus.SUCCEEDED, result, None),
                                         result, False)
                self._conn.execute("INSERT INTO case_effects VALUES (?, ?, ?, ?, ?, ?, ?)",
                                   (operation_id, case_id, request.mission_id, action, expected, expected + 1,
                                    json.dumps(effect, sort_keys=True)))
            self._conn.execute("INSERT INTO action_receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               (operation_id, request.mission_id, case_id, request.arguments_digest(),
                                outcome.outcome, outcome.code, outcome.receipt.model_dump_json(),
                                json.dumps(outcome.result, sort_keys=True), now.isoformat()))
            return outcome

    def _assert_case_decision(self, mission_id: str, args: Mapping[str, Any], now: datetime) -> dict | None:
        mission = self._conn.execute("SELECT * FROM case_missions WHERE mission_id=?",
                                     (mission_id,)).fetchone()
        if mission is None:
            if not self._allow_legacy_actions:
                raise ActionDenied("EVIDENCE_DECISION_REQUIRED", "this mode requires a signed case mission")
            return None  # Phase 1 synthetic fixture compatibility.
        if mission["case_id"] != args["case_id"] or now >= datetime.fromisoformat(mission["expires_at"]):
            raise ActionDenied("CASE_GRANT_INVALID", "evidence mission scope or validity ended")
        if self._conn.execute("SELECT 1 FROM case_effect_authority WHERE mission_id=? AND verb=?",
                              (mission_id, args["action"])).fetchone() is None:
            raise ActionDenied("CASE_EFFECT_NOT_PERMITTED", "signed case scope does not allow this effect")
        grant = self._conn.execute("SELECT status_json,audit_confirmed FROM grant_status WHERE grant_id=?",
                                  (mission["grant_id"],)).fetchone()
        if (grant is None or not grant["audit_confirmed"]
                or json.loads(grant["status_json"])["state"] not in ("ACTIVE", "COMPLETED")):
            raise ActionDenied("CASE_GRANT_INVALID", "evidence mission authority is inactive")
        row = self._conn.execute("SELECT decision_json FROM case_decisions JOIN case_decision_audit USING(decision_ref) "
                                 "WHERE decision_ref=? AND mission_id=? "
                                 "AND case_id=?", (args["justification_ref"], mission_id,
                                                   args["case_id"])).fetchone()
        if row is None:
            raise ActionDenied("EVIDENCE_DECISION_REQUIRED", "action requires the current case evidence decision")
        decision = json.loads(row["decision_json"])
        if (args["justification_ref"] != "DEC-" + canonical_digest(decision)
                or decision["eligible"] is not True or decision["policy_version"] != CASE_EVIDENCE_POLICY):
            raise ActionDenied("EVIDENCE_DECISION_INVALID", "evidence decision cannot authorize a case effect")
        current_case = self._conn.execute("SELECT version FROM cases WHERE case_id=?", (args["case_id"],)).fetchone()
        if (decision["evidence_revision"] != self._case_evidence_revision(args["case_id"])
                or decision["case_version"] != args["expected_version"]
                or decision["case_version"] != current_case["version"]):
            raise ActionDenied("STALE_EVIDENCE_DECISION", "case or evidence changed after evaluation")

        if self._case_revalidator is not None:
            try:
                self._case_revalidator(self._conn, mission_id, args["case_id"], decision, now)
            except (RuntimeError, ValueError, KeyError, TypeError) as exc:
                raise ActionDenied("EVIDENCE_REVALIDATION_FAILED", "committed case inputs failed verification") from exc
        return decision



@dataclass(frozen=True)
class GatewayResult:
    result: Any
    receipt: ToolReceipt


def worker_auth_message(request: ToolRequest) -> bytes:
    return _AUTH_DOMAIN + canonicalize({"worker_id": request.worker_id,
                                        "request_digest": request.request_digest()})


class SecureToolGateway:
    def __init__(self, *, verifier: AssignmentVerifier, trust_store: TrustStore, registry: RegistryReader,
                 grant_status: GrantStatusProvider, signer: Signer, clock: Clock,
                 workers: WorkerDirectory,
                 adapters: Mapping[tuple[str, str], Adapter], worker_public_keys: Mapping[str, bytes],
                 store: GatewayStore, scope_validator: ScopeValidator,
                 approval_provider: ApprovalProvider | None = None,
                 recorder: AuditRecorder | None = None, evidence_store: Any = None,
                 supervisor_public_keys: Mapping[str, bytes] | None = None,
                 result_validators: Mapping[tuple[str, str], Callable[[Any], None]] | None = None,
                 tool_timeout_seconds: float = DEFAULT_TOOL_TIMEOUT_SECONDS):
        if not 0 < tool_timeout_seconds <= 300:
            raise ValueError("tool_timeout_seconds must be in (0, 300]")
        self._tool_timeout = float(tool_timeout_seconds)
        self._adapter_slots = threading.BoundedSemaphore(64)
        if signer.principal.principal_type.value != "TOOL_GATEWAY":
            raise ValueError("gateway receipts require a TOOL_GATEWAY signer")
        self._verifier, self._trust_store, self._registry = verifier, trust_store, registry
        self._grant_status, self._signer, self._clock = grant_status, signer, clock
        self._workers = workers
        self._adapters = dict(adapters)
        self._result_validators = dict(result_validators or {})
        self._worker_keys = {k: bytes(v) for k, v in worker_public_keys.items()}
        self._supervisor_keys = {k: bytes(v) for k, v in (supervisor_public_keys or {}).items()}
        if set(self._worker_keys) & set(self._supervisor_keys):
            raise ValueError("a principal cannot hold both a worker and a supervisor credential")
        self._scope_validator = scope_validator
        self._store, self._approval, self._recorder, self._evidence = store, approval_provider, recorder, evidence_store

    def execute(self, request: ToolRequest, assignment: AgentAssignment, grant: MissionGrant,
                credential_signature: str | bytes) -> GatewayResult:
        now = self._clock()
        request = request.revalidate()
        assignment = assignment.revalidate()
        grant = grant.revalidate()
        self._authenticate(request, credential_signature)
        if request.tool_id == "case_action":
            # Workers never act. Refuse before any authorization, registry or adapter work.
            self._deny(request, "ACTION_ROLE_DENIED")
            raise ActionDenied("ACTION_ROLE_DENIED", "only the supervisor may request case_action, via execute_action")
        self._check_authorization(request, assignment, grant, now)
        self._check_source_scope(request, assignment)
        if not self._scope_validator(request, assignment, grant):
            self._deny(request, "OUT_OF_SCOPE")
            raise AuthorizationDenied("request arguments do not resolve inside the authorized scope")
        try:
            self._registry.verify_integrity(self._trust_store, now)
        except RegistryIntegrityError as exc:
            self._deny(request, "REGISTRY_INTEGRITY")
            raise AuthorizationDenied(f"tool registry integrity failure: {exc}") from exc
        definition = self._registry.get(request.tool_id)
        operation = None if definition is None else definition.operation(request.operation_id)
        if definition is None or not definition.enabled_status or operation is None:
            self._deny(request, "TOOL_UNAVAILABLE")
            raise AuthorizationDenied("tool or operation is not enabled in the signed registry")
        permission = assignment.permission_for(request.tool_id, request.operation_id)
        grant_permission = grant.permission_for(request.tool_id, request.operation_id)
        if (permission is None or grant_permission is None or permission.permission_class is not operation.permission_class
                or grant_permission.permission_class is not operation.permission_class):
            self._deny(request, "OPERATION_NOT_AUTHORIZED")
            raise AuthorizationDenied("operation is not separately permitted for this worker and mission")
        schema = definition.schema_for(request.operation_id)
        problems = () if schema is None else schema.validate_arguments(request.arguments)
        if problems:
            self._deny(request, "INVALID_ARGUMENTS")
            raise AuthorizationDenied("invalid arguments: " + "; ".join(problems))
        if operation.permission_class is PermissionClass.ACTION:
            self._deny(request, "ACTION_ROLE_DENIED")
            raise ActionDenied("ACTION_ROLE_DENIED", "worker assignments can never execute ACTION operations")
        if any(requirement.applies_to is PermissionClass.READ
               and requirement.tool_id in (None, request.tool_id)
               and requirement.operation_id in (None, request.operation_id)
               for requirement in (*grant.approval_requirements, *definition.approval_requirements)):
            self._deny(request, "READ_APPROVAL_REQUIRED")
            raise AuthorizationDenied("the local READ channel cannot satisfy this approval policy")
        operation_key = (request.tool_id, request.operation_id)
        adapter = self._adapters.get(operation_key)
        if adapter is None:
            self._deny(request, "TOOL_UNAVAILABLE")
            raise AuthorizationDenied(f"no controlled adapter is registered for {request.tool_id}:{request.operation_id}")
        self._audit_request(request)
        try:
            self._store.reserve(request, assignment, grant, action=False, definition=definition, now=now)
        except GatewayError:
            self._audit_decision(request, False, ("BUDGET_OR_IDEMPOTENCY",))
            raise
        self._audit_decision(request, True)
        started = self._clock()
        expires = min(assignment.expires_at, grant.expires_at)
        deadline = time.monotonic() + min(
            (expires - started).total_seconds(), assignment.resource_limits.max_wall_clock_seconds,
            grant.global_resource_limits.max_wall_clock_seconds)
        failure_code: str | None = None
        attempts = 1 if any(entry.resource_type == PREMISE_RESOURCE for entry in assignment.authorized_scope) \
            else MAX_TOOL_ATTEMPTS
        for attempt in range(attempts):
            now = self._clock()
            if min(deadline - time.monotonic(), (expires - now).total_seconds()) <= 0:
                self._audit_decision(request, False, ("TOOL_DEADLINE_REACHED",))
                self._tool_failed(request, definition, "TOOL_TIMEOUT", started, attempts=attempt)
            if attempt:
                try:
                    self._check_authorization(request, assignment, grant, now)
                    self._store.reserve(request, assignment, grant, action=False, definition=definition,
                                        now=now, attempt=attempt)
                except BudgetExceeded:
                    self._audit_decision(request, False, (failure_code, "TOOL_RETRY_BUDGET_EXHAUSTED"))
                    self._tool_failed(request, definition, failure_code, started, attempts=attempt,
                                      retry_blocked=True)
                self._audit_decision(request, True, (failure_code, "TOOL_RETRY"))
            try:
                remaining = min(deadline - time.monotonic(), (expires - self._clock()).total_seconds())
                if remaining <= 0:
                    raise _ToolTimeout("assignment deadline reached")
                result = _call_with_timeout(adapter, dict(request.arguments), min(self._tool_timeout, remaining),
                                            self._adapter_slots)
            except _ToolCapacityExceeded:
                self._tool_failed(request, definition, "TOOL_CAPACITY_EXHAUSTED", started, attempts=attempt + 1)
            except _ToolTimeout:
                failure_code = "TOOL_TIMEOUT"
                continue
            except Exception:
                failure_code = "TOOL_FAILED"
                continue
            break
        else:
            self._tool_failed(request, definition, failure_code, started, attempts=attempts)
        try:
            validate_result = self._result_validators.get(operation_key)
            if validate_result is not None:
                validate_result(result)
            encoded_result = canonicalize(result)
        except (ValueError, TypeError) as exc:
            receipt = self._make_receipt(request, definition, ExecutionStatus.MALFORMED_RESULT, None,
                                         "MALFORMED_RESULT",
                                         started, self._clock())
            self._persist_receipt(request, receipt, None)
            raise GatewayError(f"tool returned a malformed result; receipt {receipt.receipt_id} records it") from exc
        try:
            self._store.charge_evidence(request, assignment, grant, len(encoded_result))
        except BudgetExceeded as exc:
            receipt = self._make_receipt(request, definition, ExecutionStatus.FAILED, None,
                                         "EVIDENCE_BUDGET_EXCEEDED", started, self._clock())
            self._persist_receipt(request, receipt, None)
            raise GatewayError(f"tool result exceeded the authorized evidence budget; receipt "
                               f"{receipt.receipt_id} records the rejection") from exc
        receipt = self._make_receipt(request, definition, ExecutionStatus.SUCCEEDED, result, None, started,
                                     self._clock())
        case_id = next((e.selector for e in grant.authorized_scope if e.resource_type == "case"), None)
        self._persist_receipt(request, receipt, result, case_id=case_id if request.tool_id == "log_search" else None)
        return GatewayResult(result, receipt)

    def execute_action(self, request: ToolRequest, credential_signature: str | bytes) -> ActionResult:
        """Supervisor-only ``case_action``. The ACTION grant, expiry, verb, approval, role, operation_id replay and
        expected_version are all revalidated inside one sink transaction; every denial is audited."""
        now = self._clock()
        request = request.revalidate()
        if (request.tool_id, request.operation_id) != ("case_action", "execute"):
            self._deny(request, "TOOL_NOT_PERMITTED")
            raise AuthorizationDenied("execute_action only accepts case_action:execute")
        requester_type = self._authenticate_actor(request, credential_signature)
        if requester_type is not PrincipalType.SUPERVISOR:
            self._deny(request, "ACTION_ROLE_DENIED")
            raise ActionDenied("ACTION_ROLE_DENIED", "only the supervisor may request case_action")
        try:
            self._registry.verify_integrity(self._trust_store, now)
        except RegistryIntegrityError as exc:
            self._deny(request, "REGISTRY_INTEGRITY")
            raise AuthorizationDenied(f"tool registry integrity failure: {exc}") from exc
        definition = self._registry.get(request.tool_id)
        operation = None if definition is None else definition.operation(request.operation_id)
        if definition is None or not definition.enabled_status or operation is None:
            self._deny(request, "TOOL_UNAVAILABLE")
            raise AuthorizationDenied("case_action is not enabled in the signed registry")
        schema = definition.schema_for(request.operation_id)
        problems = list(() if schema is None else schema.validate_arguments(request.arguments))
        if request.idempotency_key is None or request.idempotency_key != request.arguments.get("operation_id"):
            problems.append("idempotency_key must equal operation_id")
        if problems:
            self._deny(request, "INVALID_ARGUMENTS")
            raise AuthorizationDenied("invalid arguments: " + "; ".join(problems))
        self._audit_request(request)

        def make_receipt(status: ExecutionStatus, result: dict[str, Any] | None, error: str | None) -> ToolReceipt:
            return self._make_receipt(request, definition, status, result, error, now, self._clock())

        try:
            outcome = self._store.commit_case_action(request, requester_type=requester_type, clock=self._clock,
                                                     make_receipt=make_receipt)
        except ActionDenied as exc:
            self._deny(request, exc.code)
            raise
        except DuplicateAction:
            self._deny(request, "OPERATION_ID_CONFLICT")
            raise
        applied = outcome.outcome == "APPLIED"
        if outcome.replayed:
            self._audit_decision(request, applied, ("IDEMPOTENT_REPLAY", *((outcome.code,) if outcome.code else ())))
        else:
            codes = ("ACTION_GRANT_VERIFIED",) + (
                ("HUMAN_APPROVAL_VERIFIED",) if request.arguments["action"] == ActionVerb.ISOLATE else ())
            self._audit_decision(request, applied, codes if applied else (outcome.code,))
            self._persist_receipt(request, outcome.receipt, None)
        if not applied:
            raise ActionDenied(outcome.code, "the case changed after this action was evaluated",
                               receipt=outcome.receipt, replayed=outcome.replayed)
        return ActionResult(outcome.result, outcome.receipt, outcome.replayed)

    def assert_assignment_active(self, assignment: AgentAssignment, grant: MissionGrant) -> None:
        """Recheck a worker's authorization after a long model call without exposing any adapter."""
        assignment, grant = assignment.revalidate(), grant.revalidate()
        try:
            self._verifier.verify(assignment, grant)
        except AssignmentVerificationError as exc:
            raise AuthorizationDenied(f"assignment authorization ended: {exc}") from exc
        status = self._grant_status.get(grant.grant_id)
        if (status is None or status.mission_id != grant.mission_id
                or status.revocation_reference != grant.revocation_reference
                or status.state is not MissionState.ACTIVE):
            raise AuthorizationDenied("mission grant was suspended, revoked, or expired")
        worker = self._workers.get(assignment.worker_id)
        if worker is None or not worker.enabled or worker.worker_role != assignment.worker_role:
            raise AuthorizationDenied("worker is unknown, disabled, or no longer holds the assigned role")

        check = getattr(self._workers, "current", None)
        if check is not None and not check(assignment, grant, self._clock()):
            raise AuthorizationDenied("assignment is revoked, unissued, or inactive")

    def _current_credential(self, actor_id: str, kind: PrincipalType, legacy: dict) -> bytes | None:
        lookup = getattr(self._workers, "credential", None)
        try:
            return lookup(actor_id, kind) if lookup is not None else legacy.get(actor_id)
        except sqlite3.Error:
            raise AuthorizationDenied("authority storage unavailable") from None

    def _authenticate(self, request: ToolRequest, signature: str | bytes) -> None:
        public = self._current_credential(request.worker_id, PrincipalType.WORKER, self._worker_keys)
        if public is None:
            raise WorkerCredentialError("worker has no registered cryptographic credential")
        try:
            raw = b64url_decode(signature) if isinstance(signature, str) else signature
        except ValueError as exc:
            raise WorkerCredentialError("worker credential signature is malformed") from exc
        if not verify_ed25519(public, raw, worker_auth_message(request)):
            raise WorkerCredentialError("worker credential signature is invalid")

    def _authenticate_actor(self, request: ToolRequest, signature: str | bytes) -> PrincipalType:
        """Authenticate a supervisor or a worker credential and return which kind of principal signed."""
        if request.worker_id in self._supervisor_keys:
            public, kind = self._supervisor_keys[request.worker_id], PrincipalType.SUPERVISOR
        elif request.worker_id in self._worker_keys:
            public, kind = self._worker_keys[request.worker_id], PrincipalType.WORKER
        else:
            raise WorkerCredentialError("requester has no registered cryptographic credential")
        public = self._current_credential(request.worker_id, kind, {request.worker_id: public})
        if public is None:
            raise WorkerCredentialError("requester is not active")
        try:
            raw = b64url_decode(signature) if isinstance(signature, str) else signature
        except ValueError as exc:
            raise WorkerCredentialError("credential signature is malformed") from exc
        if not verify_ed25519(public, raw, worker_auth_message(request)):
            raise WorkerCredentialError("credential signature is invalid")
        return kind

    def _check_authorization(self, request: ToolRequest, assignment: AgentAssignment, grant: MissionGrant,
                             now: datetime) -> None:
        if (request.assignment_id != assignment.assignment_id or request.worker_id != assignment.worker_id
                or request.mission_id != assignment.mission_id or request.mission_id != grant.mission_id):
            self._deny(request, "IDENTITY_SCOPE_MISMATCH")
            raise AuthorizationDenied("request identity does not match signed assignment and grant")
        if not assignment.authorized_scope or any(scope not in grant.authorized_scope
                                                  for scope in assignment.authorized_scope):
            self._deny(request, "ASSIGNMENT_SCOPE_INVALID")
            raise AuthorizationDenied("assignment has no authorized scope or exceeds the mission scope")
        try:
            self._verifier.verify(assignment, grant)
        except AssignmentVerificationError as exc:
            self._deny(request, "INVALID_SIGNED_AUTHORIZATION")
            raise AuthorizationDenied(f"assignment or grant verification failed: {exc}") from exc
        worker = self._workers.get(assignment.worker_id)
        if worker is None or not worker.enabled or worker.worker_role != assignment.worker_role:
            self._deny(request, "WORKER_DISABLED_OR_ROLE_CHANGED")
            raise AuthorizationDenied("worker is unknown, disabled, or no longer holds the assigned role")
        status = self._grant_status.get(grant.grant_id)
        if (status is None or status.mission_id != grant.mission_id
                or status.revocation_reference != grant.revocation_reference
                or status.state is not MissionState.ACTIVE):
            self._deny(request, "GRANT_INACTIVE_OR_REVOKED")
            raise AuthorizationDenied("grant is not active (revocation checked for this execution)")
        if request.tool_id not in assignment.permitted_tools or request.tool_id not in grant.permitted_tools:
            self._deny(request, "TOOL_NOT_PERMITTED")
            raise AuthorizationDenied("tool is outside signed assignment or grant scope")
        if request.requested_at > now + timedelta(seconds=30):
            self._deny(request, "REQUEST_FROM_FUTURE")
            raise AuthorizationDenied("request timestamp is in the future")

    def _check_source_scope(self, request: ToolRequest, assignment: AgentAssignment) -> None:
        """Deny (and audit) any log read outside the sources assigned to this worker's role."""
        premise_sources = tuple(e.selector for e in assignment.authorized_scope if e.resource_type == PREMISE_RESOURCE)
        if premise_sources:
            if (assignment.worker_role != "responder" or not assignment.assignment_id.endswith(f"-{PREMISE_TASK}")
                    or (request.tool_id, request.operation_id) != ("log_search", "search")
                    or premise_sources != (request.arguments.get("source"),)):
                self._deny(request, "SOURCE_OUT_OF_SCOPE")
                raise AuthorizationDenied("request does not match its signed premise source")
            return
        if request.tool_id != "log_search" or not is_source_scoped(assignment.authorized_scope):
            return
        source = request.arguments.get("source")
        if source is None:
            self._deny(request, "SOURCE_REQUIRED")
            raise AuthorizationDenied("source-scoped assignment must name the source it reads")
        if source not in permitted_sources(assignment.authorized_scope, assignment.worker_role):
            self._deny(request, "SOURCE_OUT_OF_SCOPE")
            raise AuthorizationDenied(f"source {source!r} is not assigned to role {assignment.worker_role}")

    def _audit_request(self, request: ToolRequest) -> None:
        if self._recorder is not None:
            self._recorder.tool_request(request, self._signer.principal)

    def _audit_decision(self, request: ToolRequest, allowed: bool, codes: tuple[str, ...] = ()) -> None:
        if self._recorder is not None:
            self._recorder.authorization_decision(request, self._signer.principal, allowed, codes)

    def _deny(self, request: ToolRequest, code: str) -> None:
        self._audit_decision(request, False, (code,))

    def _make_receipt(self, request: ToolRequest, definition: ToolDefinition, status: ExecutionStatus,
                      result: Any, error: str | None, started: datetime, completed: datetime) -> ToolReceipt:
        return issue_receipt(request, definition, receipt_id=f"receipt-{uuid.uuid4().hex}",
                             status=status, result=result, error_code=error, started_at=started,
                             completed_at=completed, policy_version=definition.policy_version, signer=self._signer)

    def _tool_failed(self, request: ToolRequest, definition: ToolDefinition, code: str, started: datetime, *,
                     attempts: int, retry_blocked: bool = False) -> None:
        status = ExecutionStatus.TIMEOUT if code == "TOOL_TIMEOUT" else ExecutionStatus.FAILED
        receipt = self._make_receipt(request, definition, status, None, code, started, self._clock())
        self._persist_receipt(request, receipt, None)
        raise ToolCallFailed(code, attempts=attempts, receipt=receipt, retry_blocked=retry_blocked)

    def _persist_receipt(self, request: ToolRequest, receipt: ToolReceipt, result: Any, *,
                         case_id: str | None = None) -> None:
        self._store.store_result(request, receipt, result, case_id=case_id)
        if self._evidence is not None:
            self._evidence.store_receipt(receipt)
        if self._recorder is not None:
            self._recorder.tool_execution(receipt)


def worker_signature(signer: Signer, request: ToolRequest) -> str:
    """Create the per-request proof workers present to the gateway."""
    from gamis.security.keys import b64url_encode

    return b64url_encode(signer.sign(worker_auth_message(request)))


__all__ = [
    "ActionDenied", "ActionResult", "ActionUncertain", "DEFAULT_TOOL_TIMEOUT_SECONDS", "ToolCallFailed", "AuthorizationDenied", "BudgetExceeded", "DuplicateAction", "GatewayError",
    "GatewayResult", "GatewayStore", "GrantStatusStore", "SecureToolGateway", "WorkerCredentialError",
    "worker_auth_message", "worker_signature",
]
