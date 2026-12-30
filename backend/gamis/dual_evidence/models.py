"""Typed input records supplied by trusted case adapters and verifier registries."""
from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from gamis.schemas.common import (
    Count, Flag, Identifier, Sha256Hex, StrictModel, UtcDatetime, require_unique,
)


class Stance(StrEnum):
    SUPPORTS = "supports"
    OPPOSES = "opposes"
    CONTEXT = "context"


class Coverage(StrEnum):
    OBSERVED = "observed"
    INCOMPLETE = "incomplete"
    UNAVAILABLE = "unavailable"


class CaptureBinding(StrictModel):
    """Identity of a particular historical acquisition within one mission and case."""

    mission_id: Identifier
    case_id: Identifier
    record_id: Identifier
    record_digest: Sha256Hex
    collector_id: Identifier
    capture_version: Count
    started_at: UtcDatetime
    ended_at: UtcDatetime

    @model_validator(mode="after")
    def _window(self) -> Self:
        if self.started_at > self.ended_at:
            raise ValueError("capture start must precede or equal capture end")
        return self


class FamilyRule(StrictModel):
    family_id: Identifier
    collector_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    verifier_ids: tuple[Identifier, ...] = ()


class WitnessReference(StrictModel):
    witness_id: Identifier
    verifier_id: Identifier
    binding: CaptureBinding


class WitnessAppraisal(WitnessReference):
    """A trusted verifier's appraisal of previously retained collection evidence."""

    coverage: Coverage
    accepted: Flag


class Observation(StrictModel):
    observation_id: Identifier
    stance: Stance
    family_id: Identifier | None = None
    binding: CaptureBinding | None = None
    # Each inner tuple is a joint derivation. Outer entries are alternatives.
    derivations: tuple[Annotated[tuple[Identifier, ...], Field(min_length=1)], ...] = ()

    @model_validator(mode="after")
    def _origin(self) -> Self:
        if (self.family_id is None) != (self.binding is None):
            raise ValueError("known acquisitions require both a family and a capture binding")
        if self.binding is not None and self.derivations:
            raise ValueError("derived observations inherit their acquisition ancestry")
        return self


class CaseEvidence(StrictModel):
    mission_id: Identifier
    case_id: Identifier
    claim_id: Identifier
    observations: tuple[Observation, ...]
    appraisals: tuple[WitnessAppraisal, ...] = ()

    @model_validator(mode="after")
    def _validate_evidence(self) -> Self:
        require_unique(self.observations, "observation", key=lambda item: item.observation_id)
        require_unique(self.appraisals, "witness", key=lambda item: item.witness_id)
        known: set[str] = set()
        acquired_families: dict[tuple[str, str, str], str] = {}
        for item in self.observations:
            if any(not known.issuperset(group) for group in item.derivations):
                raise ValueError("derivations must reference earlier observations")
            if item.binding is not None and item.family_id is not None:
                b = item.binding
                record = (b.collector_id, b.record_id, b.record_digest)
                if acquired_families.setdefault(record, item.family_id) != item.family_id:
                    raise ValueError("one acquired record cannot belong to multiple families")
            known.add(item.observation_id)
        bindings = [
            item.binding for item in self.observations if item.binding is not None
        ] + [item.binding for item in self.appraisals]
        if any((b.mission_id, b.case_id) != (self.mission_id, self.case_id) for b in bindings):
            raise ValueError("capture binding falls outside the mission and case")
        return self


class SourceRead(StrictModel):
    kind: Literal["source"] = "source"
    query_id: Identifier
    family_id: Identifier


class HistoricalWitnessRead(StrictModel):
    kind: Literal["historical_witness"] = "historical_witness"
    query_id: Identifier
    reference: WitnessReference


PremiseRead = Annotated[SourceRead | HistoricalWitnessRead, Field(discriminator="kind")]
