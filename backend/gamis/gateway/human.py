"""Operator authentication and an exact-operation approval lifecycle for the local sink."""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import Field, TypeAdapter

from gamis.schemas.common import Identifier, Sha256Hex, StrictModel, UtcDatetime
from gamis.security.digest import canonical_digest
from gamis.storage.sqlite import append_only_triggers


class ApprovalState(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    CONSUMED = "CONSUMED"


class ApprovalBinding(StrictModel):
    approval_id: Identifier
    mission_id: Identifier
    assignment_id: Identifier
    worker_id: Identifier
    case_id: Identifier
    action: Literal["isolate"]
    operation_id: Identifier
    arguments_digest: Sha256Hex
    decision_ref: Identifier
    evidence_revision: int = Field(strict=True, ge=0)
    case_version: int = Field(strict=True, ge=1)
    issued_at: UtcDatetime
    expires_at: UtcDatetime

    def arguments(self) -> dict:
        return {"case_id": self.case_id, "action": self.action, "operation_id": self.operation_id,
                "justification_ref": self.decision_ref, "expected_version": self.case_version}

    def digest(self) -> str:
        return canonical_digest(self.model_dump(mode="json"))


class ApprovalRecord(StrictModel):
    binding: ApprovalBinding
    state: ApprovalState
    approved_by: Identifier | None = None
    updated_at: UtcDatetime


class ApprovalDecision(StrictModel):
    decision: Literal["approve", "reject", "revoke"]


class OperatorAccess:
    """Each configured SHA-256 digest represents one independently provisioned human credential."""

    def __init__(self, file: str | None, reserved: set[str]):
        self._operators: dict[str, str] = {}
        if file:
            with Path(file).open("rb") as stream:
                raw = stream.read(16_385)
            if len(raw) > 16_384:
                raise ValueError("operator registry exceeds its configured size")
            mapping = TypeAdapter(dict[Identifier, Sha256Hex]).validate_json(raw)
            if (not 1 <= len(mapping) <= 32 or set(mapping) & reserved
                    or len(set(mapping.values())) != len(mapping)):
                raise ValueError("operator registry has an invalid or duplicated credential assignment")
            self._operators = mapping

    def is_operator(self, operator: str) -> bool:
        return operator in self._operators

    @property
    def configured(self) -> bool:
        return bool(self._operators)

    def authenticate(self, authorization: str | None) -> str | None:
        scheme, _, secret = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not re.fullmatch(r"[0-9a-f]{64}", secret):
            return None
        digest = hashlib.sha256(secret.encode("ascii")).hexdigest()
        match = None
        for operator, expected in self._operators.items():
            if hmac.compare_digest(digest, expected):
                match = operator
        return match


APPROVAL_SCHEMA = """
    CREATE TABLE IF NOT EXISTS case_approvals (
        approval_id TEXT PRIMARY KEY, assignment_id TEXT NOT NULL REFERENCES action_grants(grant_id),
        operation_id TEXT NOT NULL, binding_json TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('PENDING','APPROVED','REJECTED','EXPIRED','REVOKED','CONSUMED')),
        expires_at TEXT NOT NULL, updated_at TEXT NOT NULL, approved_by TEXT,
        UNIQUE(assignment_id,operation_id));
    CREATE INDEX IF NOT EXISTS approval_expiry ON case_approvals(state,expires_at);
    CREATE TABLE IF NOT EXISTS approval_history (
        event_id INTEGER PRIMARY KEY, approval_id TEXT NOT NULL REFERENCES case_approvals(approval_id),
        state TEXT NOT NULL, operator_id TEXT, binding_digest TEXT NOT NULL, changed_at TEXT NOT NULL);
    CREATE TRIGGER IF NOT EXISTS immutable_approval_binding BEFORE UPDATE OF
        approval_id,assignment_id,operation_id,binding_json,expires_at ON case_approvals
        BEGIN SELECT RAISE(ABORT, 'approval binding is immutable'); END;
""" + append_only_triggers("approval_history")


TRANSITIONS = {
    "approve": ({ApprovalState.PENDING}, ApprovalState.APPROVED),
    "reject": ({ApprovalState.PENDING}, ApprovalState.REJECTED),
    "revoke": ({ApprovalState.PENDING, ApprovalState.APPROVED}, ApprovalState.REVOKED),
}


def record_from_row(row) -> ApprovalRecord:
    return ApprovalRecord(binding=ApprovalBinding.model_validate_json(row["binding_json"]),
                          state=row["state"], approved_by=row["approved_by"], updated_at=row["updated_at"])


def utc_text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds")
