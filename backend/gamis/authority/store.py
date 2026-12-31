"""Durable Authority state: the worker directory and the assignment issuance ledger, in SQLite.

These replace ``InMemoryWorkerDirectory`` and ``InMemoryIssuanceLedger`` (same protocols, see
``gamis.authority.directory``) so authority survives a restart:

* the worker directory keeps each worker's role, authentication key, allowed tools and status. A worker that was
  disabled stays disabled, and a revoked worker can never be reactivated, whatever the process does on startup;
* the issuance ledger keeps every signed assignment the Authority Service released, with its digest and signature,
  so cumulative grant budgets, duplicate-ID rejection and assignment revocation hold across restarts.

Writes use the shared SQLite conventions (``gamis.storage.sqlite``): rollback journal with ``synchronous=FULL`` and
``BEGIN IMMEDIATE`` transactions. ``record`` re-checks the ledger inside its own transaction, so two processes cannot
both issue past a grant ceiling, and a signed assignment is either fully recorded or not recorded at all.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

from gamis.authority.containment import Violation, ViolationCode
from gamis.schemas.assignment import AgentAssignment, WorkerIdentity
from gamis.schemas.mission import MissionGrant
from gamis.schemas.policy import ResourceLimits
from gamis.storage.sqlite import connect, immediate_transaction

WORKER_ACTIVE, WORKER_DISABLED, WORKER_REVOKED = "ACTIVE", "DISABLED", "REVOKED"
ASSIGNMENT_ISSUED, ASSIGNMENT_REVOKED = "ISSUED", "REVOKED"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS authority_workers (
    worker_id TEXT PRIMARY KEY,
    worker_role TEXT NOT NULL,
    display_name TEXT NOT NULL,
    key_id TEXT,
    public_key_hex TEXT,
    allowed_tools_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL CHECK (status IN ('{WORKER_ACTIVE}', '{WORKER_DISABLED}', '{WORKER_REVOKED}')),
    status_reason TEXT,
    registered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS authority_workers_role ON authority_workers(worker_role);

CREATE TABLE IF NOT EXISTS authority_issued_assignments (
    assignment_id TEXT PRIMARY KEY,
    grant_id TEXT NOT NULL,
    mission_id TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    worker_role TEXT NOT NULL,
    permission_class TEXT NOT NULL,
    authorized_scope_json TEXT NOT NULL,
    permitted_operations_json TEXT NOT NULL,
    resource_limits_json TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    key_id TEXT NOT NULL,
    payload_digest TEXT NOT NULL,
    signature TEXT NOT NULL,
    assignment_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('{ASSIGNMENT_ISSUED}', '{ASSIGNMENT_REVOKED}')),
    revoked_at TEXT,
    revocation_reason TEXT,
    recorded_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS authority_issued_by_grant ON authority_issued_assignments(grant_id);
CREATE INDEX IF NOT EXISTS authority_issued_by_worker ON authority_issued_assignments(worker_id);
CREATE INDEX IF NOT EXISTS authority_issued_by_mission ON authority_issued_assignments(mission_id);
"""


class AuthorityStoreError(Exception):
    pass


class LedgerConflict(AuthorityStoreError):
    """The ledger changed between the Authority's check and the write; nothing was recorded."""

    def __init__(self, violations: Sequence[Violation]):
        self.violations = tuple(violations)
        super().__init__("; ".join(f"{v.code.value}: {v.message}" for v in violations))


class _Shared:
    """One connection per database file, shared by the directory and the ledger of one runtime."""

    def __init__(self, path: str | Path):
        self.conn = connect(path)
        self.conn.executescript(SCHEMA)
        self.lock = threading.RLock()

    def close(self) -> None:
        self.conn.close()


def _now_iso(now: datetime | None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat()


class SQLiteWorkerDirectory:
    """``WorkerDirectory`` backed by SQLite. ``get`` returns a ``WorkerIdentity`` exactly like the in-memory one."""

    def __init__(self, shared: _Shared):
        self._db = shared

    def ensure(self, worker: WorkerIdentity, *, key_id: str | None = None, public_key: bytes | None = None,
               allowed_tools: Iterable[str] = (), now: datetime | None = None) -> WorkerIdentity:
        """Register a worker if it is unknown. A known worker keeps its status and registration time: startup can
        refresh its name, key and tools, but never re-enables a disabled or revoked worker."""
        worker = worker.revalidate()
        stamp = _now_iso(now)
        tools = json.dumps(sorted(set(allowed_tools)))
        key_hex = public_key.hex() if public_key is not None else None
        with self._db.lock, immediate_transaction(self._db.conn):
            row = self._db.conn.execute("SELECT worker_role FROM authority_workers WHERE worker_id=?",
                                        (worker.worker_id,)).fetchone()
            if row is None:
                self._db.conn.execute(
                    "INSERT INTO authority_workers VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                    (worker.worker_id, worker.worker_role, worker.display_name, key_id, key_hex, tools,
                     WORKER_ACTIVE if worker.enabled else WORKER_DISABLED, worker.registered_at.isoformat(), stamp))
            elif row["worker_role"] != worker.worker_role:
                raise AuthorityStoreError(f"worker {worker.worker_id} is registered with role {row['worker_role']}, "
                                          f"not {worker.worker_role}")
            else:
                self._db.conn.execute(
                    "UPDATE authority_workers SET display_name=?, key_id=?, public_key_hex=?, allowed_tools_json=?, "
                    "updated_at=? WHERE worker_id=?",
                    (worker.display_name, key_id, key_hex, tools, stamp, worker.worker_id))
        found = self.get(worker.worker_id)
        assert found is not None
        return found

    def register(self, worker: WorkerIdentity) -> None:
        """Protocol-compatible registration (same signature as ``InMemoryWorkerDirectory.register``)."""
        self.ensure(worker)

    def get(self, worker_id: str) -> WorkerIdentity | None:
        row = self._row(worker_id)
        if row is None:
            return None
        return WorkerIdentity(worker_id=row["worker_id"], worker_role=row["worker_role"],
                              display_name=row["display_name"], enabled=row["status"] == WORKER_ACTIVE,
                              registered_at=datetime.fromisoformat(row["registered_at"]))

    def status(self, worker_id: str) -> str | None:
        row = self._row(worker_id)
        return None if row is None else row["status"]

    def record(self, worker_id: str) -> dict | None:
        row = self._row(worker_id)
        if row is None:
            return None
        return {**dict(row), "allowed_tools": json.loads(row["allowed_tools_json"])}

    def set_status(self, worker_id: str, status: str, reason: str, *, now: datetime | None = None) -> None:
        if status not in (WORKER_ACTIVE, WORKER_DISABLED, WORKER_REVOKED):
            raise ValueError(f"unknown worker status {status!r}")
        with self._db.lock, immediate_transaction(self._db.conn):
            row = self._db.conn.execute("SELECT status FROM authority_workers WHERE worker_id=?",
                                        (worker_id,)).fetchone()
            if row is None:
                raise KeyError(f"unknown worker {worker_id}")
            if row["status"] == WORKER_REVOKED and status != WORKER_REVOKED:
                raise AuthorityStoreError(f"worker {worker_id} is revoked; revocation is permanent")
            self._db.conn.execute("UPDATE authority_workers SET status=?, status_reason=?, updated_at=? "
                                  "WHERE worker_id=?", (status, reason, _now_iso(now), worker_id))

    def disable(self, worker_id: str, reason: str, *, now: datetime | None = None) -> None:
        self.set_status(worker_id, WORKER_DISABLED, reason, now=now)

    def revoke(self, worker_id: str, reason: str, *, now: datetime | None = None) -> None:
        self.set_status(worker_id, WORKER_REVOKED, reason, now=now)

    def _row(self, worker_id: str) -> sqlite3.Row | None:
        with self._db.lock:
            return self._db.conn.execute("SELECT * FROM authority_workers WHERE worker_id=?",
                                         (worker_id,)).fetchone()


class SQLiteIssuanceLedger:
    """``IssuanceLedger`` backed by SQLite, with the same checks as ``InMemoryIssuanceLedger``.

    Assignment IDs are unique across the whole ledger, not only within one grant. Revoked assignments still count
    toward their grant's cumulative limits, so revoking and reissuing cannot exceed the grant ceiling."""

    def __init__(self, shared: _Shared):
        self._db = shared

    def issued(self, grant_id: str) -> tuple[AgentAssignment, ...]:
        with self._db.lock:
            rows = self._db.conn.execute("SELECT assignment_json FROM authority_issued_assignments "
                                         "WHERE grant_id=? ORDER BY rowid", (grant_id,)).fetchall()
        return tuple(AgentAssignment.model_validate_json(r["assignment_json"]) for r in rows)

    def get(self, assignment_id: str) -> AgentAssignment | None:
        row = self._row(assignment_id)
        return None if row is None else AgentAssignment.model_validate_json(row["assignment_json"])

    def status(self, assignment_id: str) -> str | None:
        row = self._row(assignment_id)
        return None if row is None else row["status"]

    def is_revoked(self, assignment_id: str) -> bool:
        return self.status(assignment_id) == ASSIGNMENT_REVOKED

    def check(self, grant: MissionGrant, assignment: AgentAssignment) -> list[Violation]:
        with self._db.lock:
            return self._check(grant, assignment)

    def record(self, grant: MissionGrant, assignment: AgentAssignment) -> None:
        """Record one signed assignment atomically. Raises ``LedgerConflict`` (and writes nothing) if the ledger
        would no longer accept it, e.g. another process issued the same ID or used up the grant meanwhile."""
        metadata = assignment.signature_metadata
        if metadata is None:
            raise AuthorityStoreError("only signed assignments are recorded in the issuance ledger")
        if assignment.grant_id != grant.grant_id or assignment.mission_id != grant.mission_id:
            raise AuthorityStoreError("assignment is not bound to this grant")
        with self._db.lock, immediate_transaction(self._db.conn):
            violations = self._check(grant, assignment)
            if violations:
                raise LedgerConflict(violations)
            self._db.conn.execute(
                "INSERT INTO authority_issued_assignments VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?)",
                (assignment.assignment_id, grant.grant_id, assignment.mission_id, assignment.worker_id,
                 assignment.worker_role, assignment.permission_class.value,
                 json.dumps([e.model_dump(mode="json") for e in assignment.authorized_scope]),
                 json.dumps([p.model_dump(mode="json") for p in assignment.permitted_operations]),
                 assignment.resource_limits.model_dump_json(), assignment.issued_at.isoformat(),
                 assignment.expires_at.isoformat(), metadata.key_id, metadata.payload_digest, metadata.signature,
                 assignment.model_dump_json(), ASSIGNMENT_ISSUED, _now_iso(None)))

    def revoke(self, assignment_id: str, reason: str, *, now: datetime | None = None) -> None:
        with self._db.lock, immediate_transaction(self._db.conn):
            updated = self._db.conn.execute(
                "UPDATE authority_issued_assignments SET status=?, revoked_at=?, revocation_reason=? "
                "WHERE assignment_id=? AND status=?",
                (ASSIGNMENT_REVOKED, _now_iso(now), reason, assignment_id, ASSIGNMENT_ISSUED)).rowcount
            if updated != 1 and self._db.conn.execute(
                    "SELECT 1 FROM authority_issued_assignments WHERE assignment_id=?",
                    (assignment_id,)).fetchone() is None:
                raise KeyError(f"unknown assignment {assignment_id}")

    def _check(self, grant: MissionGrant, assignment: AgentAssignment) -> list[Violation]:
        out: list[Violation] = []
        conn = self._db.conn
        if conn.execute("SELECT 1 FROM authority_issued_assignments WHERE assignment_id=?",
                        (assignment.assignment_id,)).fetchone() is not None:
            out.append(Violation(ViolationCode.DUPLICATE_ASSIGNMENT,
                                 f"assignment {assignment.assignment_id} was already issued"))
        rows = conn.execute("SELECT worker_id, resource_limits_json FROM authority_issued_assignments "
                            "WHERE grant_id=?", (grant.grant_id,)).fetchall()
        workers = {r["worker_id"] for r in rows} | {assignment.worker_id}
        if len(workers) > grant.maximum_worker_count:
            out.append(Violation(ViolationCode.WORKER_COUNT_EXCEEDED,
                                 f"grant allows at most {grant.maximum_worker_count} workers"))
        limits = [ResourceLimits.model_validate_json(r["resource_limits_json"]) for r in rows]
        for dimension in ResourceLimits.ADDITIVE:
            total = sum(getattr(limit, dimension) for limit in limits) + getattr(assignment.resource_limits, dimension)
            if total > getattr(grant.global_resource_limits, dimension):
                out.append(Violation(ViolationCode.RESOURCE_LIMIT_EXCEEDED,
                                     f"cumulative {dimension} across assignments exceeds the grant ceiling"))
        return out

    def _row(self, assignment_id: str) -> sqlite3.Row | None:
        with self._db.lock:
            return self._db.conn.execute("SELECT * FROM authority_issued_assignments WHERE assignment_id=?",
                                         (assignment_id,)).fetchone()


class AuthorityStore:
    """Opens ``authority.db`` once and exposes the durable directory and ledger."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._shared = _Shared(self.path)
        self.workers = SQLiteWorkerDirectory(self._shared)
        self.ledger = SQLiteIssuanceLedger(self._shared)

    def close(self) -> None:
        self._shared.close()
