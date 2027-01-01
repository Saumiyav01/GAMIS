"""Durable worker identities and issued capabilities, kept beside the gateway budgets."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from threading import RLock

from gamis.audit.events import AuditEventType, AuthorityChangePayload
from gamis.authority.containment import Violation, ViolationCode
from gamis.authority.directory import issuance_violations
from gamis.schemas.assignment import AgentAssignment, WorkerIdentity
from gamis.schemas.common import MissionState, Principal, PrincipalType
from gamis.schemas.mission import MissionGrant, MissionStatus
from gamis.security.digest import canonical_digest
from gamis.storage.sqlite import append_only_triggers, connect, immediate_transaction


class PersistentAuthority:
    def __init__(self, path: Path, recorder, actor, clock):
        self._conn = connect(path)
        self._lock = RLock()
        self._recorder, self._actor, self._clock = recorder, actor, clock
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS authority_identities (
                identity_id TEXT PRIMARY KEY, principal_type TEXT NOT NULL,
                enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), public_key BLOB NOT NULL,
                worker_json TEXT);
            CREATE TABLE IF NOT EXISTS authority_assignments (
                assignment_id TEXT PRIMARY KEY, grant_id TEXT NOT NULL,
                assignment_json TEXT NOT NULL, assignment_digest TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS authority_assignments_by_grant ON authority_assignments(grant_id);
            CREATE TABLE IF NOT EXISTS authority_identity_history (
                event_id INTEGER PRIMARY KEY, identity_id TEXT NOT NULL REFERENCES authority_identities(identity_id),
                change TEXT NOT NULL, changed_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS authority_assignment_revocations (
                assignment_id TEXT PRIMARY KEY REFERENCES authority_assignments(assignment_id),
                revoked_at TEXT NOT NULL);
        """ + append_only_triggers("authority_assignments") + append_only_triggers("authority_assignment_revocations")
            + append_only_triggers("authority_identity_history"))

    def close(self) -> None:
        self._conn.close()

    def register(self, identity_id: str, kind: PrincipalType, key: bytes, *, worker: WorkerIdentity | None = None):
        with self._lock, immediate_transaction(self._conn):
            row = identity_row(self._conn, identity_id)
            if row is not None:
                if row["principal_type"] != kind.value or row["public_key"] != key:
                    raise ValueError("registered actor key or type changed; explicit key migration required")
                if worker is not None and WorkerIdentity.model_validate_json(row["worker_json"]).worker_role != worker.worker_role:
                    raise ValueError("registered worker role changed; explicit migration required")
                return
            self._conn.execute("INSERT INTO authority_identities VALUES (?,?,?,?,?)",
                (identity_id, kind.value, int(worker is None or worker.enabled), key,
                 None if worker is None else worker.model_dump_json()))
            self._identity_history(identity_id, "REGISTERED")
            if worker is not None:
                self._recorder.worker_event(worker, self._actor, registered=True)
            else:
                self._record_change(identity_id, "SUPERVISOR_REGISTERED")

    def get(self, worker_id: str) -> WorkerIdentity | None:
        with self._lock:
            return worker_identity(self._conn, worker_id)

    def credential(self, actor_id: str, kind: PrincipalType) -> bytes | None:
        with self._lock:
            row = identity_row(self._conn, actor_id)
            return None if not row or not row["enabled"] or row["principal_type"] != kind.value else row["public_key"]

    def set_enabled(self, actor_id: str, enabled: bool) -> None:
        with self._lock, immediate_transaction(self._conn):
            row = identity_row(self._conn, actor_id)
            if row is None:
                raise KeyError(actor_id)
            if row["enabled"] == int(enabled):
                return
            self._conn.execute("UPDATE authority_identities SET enabled=? WHERE identity_id=?", (enabled, actor_id))
            self._identity_history(actor_id, "ENABLED" if enabled else "DISABLED")
            worker = worker_identity(self._conn, actor_id)
            if enabled:
                self._audit_identity(actor_id, worker, True)
        if not enabled:
            # A failed append to the separate audit database must never roll back a denial.
            self._audit_identity(actor_id, worker, False)

    def _identity_history(self, actor_id: str, change: str) -> None:
        self._conn.execute("INSERT INTO authority_identity_history(identity_id,change,changed_at) VALUES (?,?,?)",
                           (actor_id, change, self._clock().isoformat()))

    def _audit_identity(self, actor_id: str, worker: WorkerIdentity | None, enabled: bool) -> None:
        if worker is None:
            self._record_change(actor_id, "SUPERVISOR_ENABLED" if enabled else "SUPERVISOR_DISABLED")
        else:
            self._recorder.worker_event(worker, self._actor, registered=False)

    def issued(self, grant_id: str) -> tuple[AgentAssignment, ...]:
        with self._lock:
            return tuple(AgentAssignment.model_validate_json(row[0]) for row in self._conn.execute(
                "SELECT assignment_json FROM authority_assignments WHERE grant_id=?", (grant_id,)))

    def check(self, grant: MissionGrant, assignment: AgentAssignment) -> list[Violation]:
        return issuance_violations(grant, assignment, self.issued(grant.grant_id))

    def record(self, grant: MissionGrant, assignment: AgentAssignment, *, proposer: Principal | None = None) -> None:
        # Any writer must acquire the same SQLite reservation before checking the grant ceiling.
        with self._lock, immediate_transaction(self._conn):
            if proposer is not None and self.credential(proposer.principal_id, PrincipalType.SUPERVISOR) is None:
                raise ValueError("proposing supervisor is inactive at assignment issuance")
            if self.check(grant, assignment):
                raise ValueError("cumulative assignment authority exceeded or assignment ID already in use")
            identity = worker_identity(self._conn, assignment.worker_id)
            if (identity is None or not identity.enabled or identity.worker_role != assignment.worker_role
                    or (proposer is not None and self._clock() >= min(assignment.expires_at, grant.expires_at))
                    or not active_grant(self._conn, grant)):
                raise ValueError("worker or grant is inactive at assignment issuance")
            self._conn.execute("INSERT INTO authority_assignments VALUES (?,?,?,?)",
                (assignment.assignment_id, grant.grant_id, assignment.model_dump_json(), assignment_digest(assignment)))

    def current(self, assignment: AgentAssignment, grant: MissionGrant, now: datetime) -> bool:
        with self._lock:
            return current_capability(self._conn, assignment, grant, now)

    def revoke(self, assignment_id: str, now: datetime) -> None:
        with self._lock, immediate_transaction(self._conn):
            row = self._conn.execute("SELECT assignment_json FROM authority_assignments WHERE assignment_id=?",
                                     (assignment_id,)).fetchone()
            if row is None:
                raise KeyError(assignment_id)
            inserted = self._conn.execute("INSERT OR IGNORE INTO authority_assignment_revocations VALUES (?,?)",
                                          (assignment_id, now.isoformat())).rowcount
            assignment = AgentAssignment.model_validate_json(row[0])
        if inserted:
            self._record_change(assignment_id, "ASSIGNMENT_REVOKED", assignment)

    def _record_change(self, subject: str, change: str, assignment: AgentAssignment | None = None) -> None:
        refs = {} if assignment is None else {"mission_id": assignment.mission_id, "grant_id": assignment.grant_id,
            "assignment_id": assignment.assignment_id, "worker_id": assignment.worker_id}
        self._recorder.emit(AuditEventType.AUTHORITY_CHANGED, self._actor, subject,
                            AuthorityChangePayload(subject_id=subject, change=change), **refs)


def identity_row(conn: sqlite3.Connection, actor_id: str):
    return conn.execute("SELECT * FROM authority_identities WHERE identity_id=?", (actor_id,)).fetchone()


def worker_identity(conn: sqlite3.Connection, worker_id: str) -> WorkerIdentity | None:
    row = identity_row(conn, worker_id)
    if row is None or row["principal_type"] != PrincipalType.WORKER.value:
        return None
    worker = WorkerIdentity.model_validate_json(row["worker_json"])
    return worker.model_copy(update={"enabled": bool(row["enabled"])})


def assignment_digest(assignment: AgentAssignment) -> str:
    return canonical_digest(assignment.model_dump(mode="json"))


def active_grant(conn: sqlite3.Connection, grant: MissionGrant) -> bool:
    row = conn.execute("SELECT status_json,audit_confirmed FROM grant_status WHERE grant_id=?",
                       (grant.grant_id,)).fetchone()
    if not row or not row["audit_confirmed"]:
        return False
    status = MissionStatus.model_validate_json(row["status_json"])
    return (status.state is MissionState.ACTIVE and status.mission_id == grant.mission_id
            and status.revocation_reference == grant.revocation_reference)


def current_capability(conn: sqlite3.Connection, assignment: AgentAssignment, grant: MissionGrant,
                       now: datetime) -> bool:
    worker = worker_identity(conn, assignment.worker_id)
    if (worker is None or not worker.enabled or worker.worker_role != assignment.worker_role
            or now >= min(grant.expires_at, assignment.expires_at) or not active_grant(conn, grant)):
        return False
    row = conn.execute("SELECT assignment_digest FROM authority_assignments a WHERE assignment_id=? AND grant_id=? "
                       "AND NOT EXISTS (SELECT 1 FROM authority_assignment_revocations r "
                       "WHERE r.assignment_id=a.assignment_id)", (assignment.assignment_id, grant.grant_id)).fetchone()
    return row is not None and row[0] == assignment_digest(assignment)
