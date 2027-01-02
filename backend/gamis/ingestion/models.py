"""Trusted registration, bounded input, and signed acquisition receipt models."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from gamis.dual_evidence.models import Coverage
from gamis.schemas.common import Flag, Identifier, JsonObject, Sha256Hex, ShortText, StrictModel, UtcDatetime
from gamis.security.canonical import canonicalize

EventText = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=4096)]
SourceIdentifier = Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")]
Severity = Literal["emergency", "alert", "critical", "error", "warning", "notice", "info", "debug"]


class IngestionError(RuntimeError):
    """A bounded, safe-to-display ingestion error code."""


class SourceRegistration(StrictModel):
    dataset_id: SourceIdentifier
    source_id: SourceIdentifier
    acquisition_id: Identifier
    family_id: Identifier | None = None
    collector_id: Identifier
    origin: EventText
    license: ShortText
    requires_witness: Flag = True


class VerifierRegistration(StrictModel):
    verifier_id: Identifier
    family_id: Identifier
    public_key: Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9_-]{43}$")]


class ImportOptions(StrictModel):
    format: Literal["csv", "json", "jsonl", "syslog"]
    encoding: Literal["utf-8", "utf-8-sig", "latin-1"] = "utf-8"
    max_bytes: int = Field(default=8_388_608, strict=True, ge=1, le=16_777_216)
    max_records: int = Field(default=10_000, strict=True, ge=1, le=50_000)
    max_record_bytes: int = Field(default=32_768, strict=True, ge=64, le=131_072)
    max_depth: int = Field(default=12, strict=True, ge=2, le=24)
    assumed_offset: Annotated[str, StringConstraints(pattern=r"^[+-](?:0[0-9]|1[0-3]):[0-5][0-9]$|^[+-]14:00$")] | None = None
    columns: dict[Identifier, ShortText] = Field(default_factory=dict, max_length=16)

    @model_validator(mode="after")
    def check_mapping(self):
        if self.columns and (self.format != "csv" or not set(self.columns) <= EventInput.model_fields.keys()
                             or len(set(self.columns.values())) != len(self.columns)):
            raise ValueError("invalid CSV column mapping")
        return self


class EventInput(StrictModel):
    schema_version: Literal[1] = 1
    record_id: Identifier | None = None
    timestamp: ShortText
    host: SourceIdentifier
    service: SourceIdentifier
    event_type: SourceIdentifier
    severity: ShortText
    message: EventText
    attributes: JsonObject = Field(default_factory=dict)


class Event(StrictModel):
    schema_version: Literal[1] = 1
    event_id: Identifier
    dataset_id: SourceIdentifier
    batch_id: Identifier
    source_id: SourceIdentifier
    acquisition_id: Identifier
    family_id: Identifier | None
    collector_id: Identifier
    record_id: Identifier
    document_digest: Sha256Hex
    original_ref: ShortText
    timestamp: UtcDatetime
    original_timestamp: ShortText
    timestamp_offset: ShortText
    ingested_at: UtcDatetime
    event_type: SourceIdentifier
    host: SourceIdentifier
    service: SourceIdentifier
    severity: Severity
    message: EventText
    attributes: JsonObject
    content_digest: Sha256Hex
    validation_status: Literal["ACCEPTED"] = "ACCEPTED"

    def observation(self) -> dict:
        return self.model_dump(mode="json", include={"timestamp", "host", "service", "event_type", "severity",
                                                      "message", "attributes"})


class AcquisitionReceipt(StrictModel):
    schema_version: Literal[1]
    receipt_id: Identifier
    dataset_id: SourceIdentifier
    case_id: Identifier
    mission_id: Identifier | None = None
    source_id: SourceIdentifier
    event_id: Identifier
    acquisition_id: Identifier
    collector_id: Identifier
    content_digest: Sha256Hex
    verifier_id: Identifier
    started_at: UtcDatetime
    ended_at: UtcDatetime
    issued_at: UtcDatetime
    coverage: Coverage
    signature: Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9_-]{86}$")]

    def signing_bytes(self) -> bytes:
        return b"GAMIS-ACQUISITION-RECEIPT-V1\x00" + canonicalize(self.model_dump(mode="json", exclude={"signature"}))
