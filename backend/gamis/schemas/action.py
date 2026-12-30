"""ACTION grants for supervisor-requested simulated case actions.

An ACTION grant is separate from the read-only MissionGrant. It is issued by the trusted runtime into the
gateway's own store and is never carried in a request: the caller only names it by ``grant_id``, so it cannot be
forged or widened by model output. ``isolate`` additionally needs approval bound to its exact arguments.
"""
from __future__ import annotations

from datetime import timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import Field, model_validator

from gamis.schemas.common import Identifier, Sha256Hex, StrictModel, UtcDatetime, require_unique


class ActionVerb(StrEnum):
    REVIEW = "review"        # low risk: request analyst review of the case
    RESTRICT = "restrict"    # automatic, temporary: expires RESTRICT_TTL after it is applied
    ISOLATE = "isolate"      # high impact: needs explicit human approval on the grant


ACTION_VERBS: tuple[str, ...] = tuple(v.value for v in ActionVerb)
ACTION_GRANT_TTL = timedelta(minutes=15)
RESTRICT_TTL = timedelta(minutes=15)


class ActionGrant(StrictModel):
    grant_id: Identifier
    mission_id: Identifier
    case_id: Identifier
    allowed_actions: Annotated[tuple[ActionVerb, ...], Field(min_length=1, max_length=3)]
    issued_at: UtcDatetime
    expires_at: UtcDatetime
    approved_by: Identifier | None = None
    approved_at: UtcDatetime | None = None
    approved_arguments_digest: Sha256Hex | None = None

    @model_validator(mode="after")
    def _check(self) -> "ActionGrant":
        require_unique(self.allowed_actions, "allowed action")
        if not timedelta(0) < self.expires_at - self.issued_at <= ACTION_GRANT_TTL:
            raise ValueError(f"an ACTION grant must expire within {ACTION_GRANT_TTL} of issue")
        if (self.approved_by is None) != (self.approved_at is None):
            raise ValueError("approved_by and approved_at must be set together")
        if self.approved_arguments_digest is not None and self.approved_by is None:
            raise ValueError("an approval digest requires an approver")
        return self
