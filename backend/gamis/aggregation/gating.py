"""Dual-evidence gating: independent source-family count `k` plus acquisition-witness checks.

Two kinds of edges are kept apart:

* "supports this claim": a record supports a claim. Records copied from one origin collapse into one
  *source family* (the root of the record's ``depends_on`` chain), so ``["idp", "fwd"]`` and ``["idp"]`` and a
  record whose own source is ``idp`` are one family and count once toward ``k``.
* "witnesses this acquisition": a collection receipt/checkpoint record names the records it witnesses. Receipts
  never count toward ``k``; they only satisfy a record's declared ``requires_witness`` acquisition requirement.

Trust boundary: lineage (``source``, ``depends_on``, ``requires_witness``, ``witnesses``) is only ever read from
trusted seed/adapter data via :meth:`EvidenceRecord.from_trusted`. A model-produced claim is parsed by
:meth:`TypedClaim.from_model_output`, which rejects any lineage field and any claim type outside ``ClaimType``.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Iterable, Mapping

RECEIPT_EVENT = "collection_receipt"


class ClaimType(StrEnum):
    LOGIN = "login"
    PROGRAM = "program"


# Event types that can support each claim type. Anything else cannot support that claim.
SUPPORTING_EVENTS: Mapping[ClaimType, frozenset[str]] = {
    ClaimType.LOGIN: frozenset({"login_success", "login_failure", "login_anomaly", "mfa_passed", "privilege_change"}),
    ClaimType.PROGRAM: frozenset({"process_start", "file_download"}),
}

LINEAGE_FIELDS = frozenset({"source", "depends_on", "requires_witness", "witnesses"})
_CLAIM_FIELDS = frozenset({"claim_id", "claim_type", "subject", "supporting_evidence_ids",
                           "contradicting_evidence_ids"})


class GatingInputError(ValueError):
    """Raised for malformed claims or references; never for a legitimate 'withheld' decision."""


@dataclass(frozen=True)
class EvidenceRecord:
    record_id: str
    event_type: str
    source: str | None
    depends_on: tuple[str, ...] = ()
    requires_witness: bool = False
    witnesses: tuple[str, ...] = ()

    @classmethod
    def from_trusted(cls, record: Mapping[str, Any]) -> "EvidenceRecord":
        """Build from trusted seed/adapter data. Do NOT call this with model output."""
        source = record.get("source")
        depends_on = record.get("depends_on", ())
        if source is not None and not isinstance(source, str):
            raise GatingInputError(f"{record.get('id')}: source must be a string")
        if not isinstance(depends_on, (list, tuple)) or not all(isinstance(x, str) for x in depends_on):
            raise GatingInputError(f"{record.get('id')}: depends_on must be a list of strings")
        return cls(record_id=str(record["id"]), event_type=str(record["event_type"]), source=source,
                   depends_on=tuple(depends_on), requires_witness=bool(record.get("requires_witness", False)),
                   witnesses=tuple(record.get("witnesses", ())))

    @property
    def family(self) -> str | None:
        """Root acquisition family, or None when ancestry is unknown (no ``source``)."""
        if self.source is None:
            return None
        return self.depends_on[0] if self.depends_on else self.source

    @property
    def is_receipt(self) -> bool:
        return self.event_type == RECEIPT_EVENT


def records_from_seed(events: Iterable[Mapping[str, Any]]) -> dict[str, EvidenceRecord]:
    return {r.record_id: r for r in (EvidenceRecord.from_trusted(e) for e in events)}


@dataclass(frozen=True)
class TypedClaim:
    claim_id: str
    claim_type: ClaimType
    subject: str
    supporting_evidence_ids: tuple[str, ...]
    contradicting_evidence_ids: tuple[str, ...] = ()

    @classmethod
    def from_model_output(cls, raw: Mapping[str, Any]) -> "TypedClaim":
        """Parse an untrusted claim. Free-text-only claims, unknown types and lineage fields are rejected."""
        forbidden = set(raw) & LINEAGE_FIELDS
        if forbidden:
            raise GatingInputError(f"model output may not supply lineage fields: {sorted(forbidden)}")
        unknown = set(raw) - _CLAIM_FIELDS
        if unknown:
            raise GatingInputError(f"unexpected claim fields: {sorted(unknown)}")
        try:
            claim_type = ClaimType(raw.get("claim_type"))
        except ValueError:
            raise GatingInputError(
                f"claim_type must be one of {[t.value for t in ClaimType]}, got {raw.get('claim_type')!r}") from None
        subject = raw.get("subject")
        if not isinstance(subject, str) or not subject.strip():
            raise GatingInputError("claim subject must be a non-empty string")
        support = tuple(raw.get("supporting_evidence_ids", ()))
        if not support:
            raise GatingInputError("claim must cite at least one supporting evidence id")
        return cls(claim_id=str(raw.get("claim_id", "CLM")), claim_type=claim_type, subject=subject,
                   supporting_evidence_ids=support,
                   contradicting_evidence_ids=tuple(raw.get("contradicting_evidence_ids", ())))


@dataclass(frozen=True)
class GatingPolicy:
    min_families: int = 2
    withhold_on_counterevidence: bool = True


@dataclass(frozen=True)
class GatingDecision:
    eligible: bool
    k: int
    families: tuple[str, ...]            # admitted independent families (counted toward k)
    unwitnessed_families: tuple[str, ...]  # supporting families dropped for a missing acquisition witness
    unknown_ancestry: tuple[str, ...]    # record ids with no trusted source: never counted
    type_mismatch: tuple[str, ...]       # record ids whose event type cannot support the claim type
    contradictions: tuple[str, ...]      # record ids cited as counterevidence
    deficits: tuple[str, ...]            # machine-readable reasons the claim is withheld


def _is_witnessed(record: EvidenceRecord, records: Mapping[str, EvidenceRecord]) -> bool:
    """Witnessed by a receipt from a *different* family than the record it vouches for."""
    return any(r.is_receipt and record.record_id in r.witnesses and r.family is not None
               and r.family != record.family for r in records.values())


def evaluate(claim: TypedClaim, records: Mapping[str, EvidenceRecord],
             policy: GatingPolicy = GatingPolicy()) -> GatingDecision:
    """Decide whether `claim` clears the k check using only the records already read (`records`)."""
    for rid in (*claim.supporting_evidence_ids, *claim.contradicting_evidence_ids):
        if rid not in records:
            raise GatingInputError(f"claim {claim.claim_id} cites unknown evidence id {rid}")
    allowed = SUPPORTING_EVENTS[claim.claim_type]
    unknown, mismatch = [], []
    by_family: dict[str, list[EvidenceRecord]] = {}
    for rid in dict.fromkeys(claim.supporting_evidence_ids):
        rec = records[rid]
        if rec.event_type not in allowed:
            mismatch.append(rid)
        elif rec.family is None:
            unknown.append(rid)
        else:
            by_family.setdefault(rec.family, []).append(rec)
    admitted, unwitnessed = [], []
    for family in sorted(by_family):
        recs = by_family[family]
        # a family is admitted when at least one of its records meets its declared acquisition requirement
        if any(not r.requires_witness or _is_witnessed(r, records) for r in recs):
            admitted.append(family)
        else:
            unwitnessed.append(family)
    contradictions = tuple(dict.fromkeys(claim.contradicting_evidence_ids))
    deficits: list[str] = []
    if len(admitted) < policy.min_families:
        deficits.append("insufficient_independent_families")
    if unwitnessed:
        deficits.append("missing_acquisition_witness")
    if unknown:
        deficits.append("unknown_ancestry")
    if mismatch:
        deficits.append("claim_type_mismatch")
    if contradictions and policy.withhold_on_counterevidence:
        deficits.append("unresolved_counterevidence")
    blocking = {"insufficient_independent_families", "unresolved_counterevidence"}
    return GatingDecision(
        eligible=not (blocking & set(deficits)), k=len(admitted), families=tuple(admitted),
        unwitnessed_families=tuple(unwitnessed), unknown_ancestry=tuple(unknown),
        type_mismatch=tuple(mismatch), contradictions=contradictions, deficits=tuple(deficits))
