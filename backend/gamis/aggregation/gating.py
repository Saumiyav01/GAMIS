"""Dual-evidence gating: source independence `k` plus acquisition-witness checks.

Two kinds of edges are kept apart:

* "supports this claim": a record supports a claim. A record's *lineage* is its own ``source`` plus every node in
  its ``depends_on`` list, followed transitively through the trusted dependency graph (cycle-safe). A record only
  reaches the claim if every node in its lineage is intact, so losing any one of them removes that record.
  ``k`` is the size of the **minimum hitting set** over the admitted records' lineages: the fewest dependencies
  whose loss eliminates all support. ``["idp", "fwd"]`` and ``["vpn", "fwd"]`` share ``fwd``, so ``k = 1``;
  ``["idp", "fwd1"]`` and ``["vpn", "fwd2"]`` are disjoint, so ``k = 2``. Copies of one origin (``["idp"]``,
  ``["idp", "fwd"]``, a record whose own source is ``idp``) all contain ``idp`` and still count once.
* "witnesses this acquisition": a collection receipt/checkpoint record names the records it witnesses. Receipts
  never count toward ``k``; they only satisfy a record's declared ``requires_witness`` acquisition requirement,
  and only when the receipt's lineage shares no node with the record's lineage.

Trust boundary: lineage (``source``, ``depends_on``, ``requires_witness``, ``witnesses``) is only ever read from
trusted seed/adapter data via :meth:`EvidenceRecord.from_trusted`. A model-produced claim is parsed by
:meth:`TypedClaim.from_model_output`, which rejects any lineage field and any claim type outside ``ClaimType``.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Iterable, Mapping

DependencyGraph = Mapping[str, Iterable[str]]   # node -> nodes it was derived from (trusted data only)

RECEIPT_EVENT = "collection_receipt"

# Escalation threshold: a claim clears the gate only with k >= 2 independent sources. k = 1 (a single source, or
# several sources behind one shared dependency) never clears it, so it never triggers a restriction.
MIN_INDEPENDENT_SOURCES = 2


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

    def lineage(self, graph: DependencyGraph | None = None) -> frozenset[str] | None:
        """Every node this record's path to a claim passes through, or None when ancestry is unknown (no ``source``).

        The record's own source and its ``depends_on`` nodes, expanded through `graph` transitively."""
        if self.source is None:
            return None
        return lineage_closure((self.source, *self.depends_on), graph or {})

    @property
    def display_family(self) -> str | None:
        """Grouping label for traces and the UI only (first listed ancestor, else the source).

        Never used to decide independence or witnessing: that is :meth:`lineage` plus :func:`minimum_hitting_set`."""
        if self.source is None:
            return None
        return self.depends_on[0] if self.depends_on else self.source

    @property
    def is_receipt(self) -> bool:
        return self.event_type == RECEIPT_EVENT


def records_from_seed(events: Iterable[Mapping[str, Any]]) -> dict[str, EvidenceRecord]:
    return {r.record_id: r for r in (EvidenceRecord.from_trusted(e) for e in events)}


def dependency_graph(records: Iterable[EvidenceRecord]) -> dict[str, frozenset[str]]:
    """Trusted ``source -> depends_on`` edges, unioned over every record from that source.

    Unioning only adds dependencies, which can only lower ``k``: an inconsistent source errs toward withholding."""
    graph: dict[str, set[str]] = {}
    for rec in records:
        if rec.source is not None:
            graph.setdefault(rec.source, set()).update(d for d in rec.depends_on if d)
    return {node: frozenset(deps) for node, deps in graph.items()}


def lineage_closure(start: Iterable[str], graph: DependencyGraph) -> frozenset[str]:
    """`start` plus everything reachable through `graph`. Each node is expanded once, so cycles terminate."""
    seen: set[str] = set()
    stack = [n for n in start if n]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        stack.extend(d for d in graph.get(node, ()) if d and d not in seen)
    return frozenset(seen)


def minimum_hitting_set(lineages: Iterable[frozenset[str]]) -> tuple[str, ...]:
    """Smallest set of nodes that intersects every lineage (sorted; ties broken by the lexicographically smallest).

    ``len()`` of the result is ``k``. No lineages gives ``()`` (``k = 0``). A lineage that is a superset of another is
    dropped first: any node that removes the smaller one removes the larger one too. Exact branch and bound, which
    is cheap at evidence-record scale (a handful of sources per case)."""
    sets = {frozenset(x) for x in lineages}
    if frozenset() in sets:
        raise GatingInputError("an admitted record has an empty lineage")
    minimal = sorted((x for x in sets if not any(o < x for o in sets)), key=lambda x: (len(x), sorted(x)))
    if not minimal:
        return ()

    def disjoint_lower_bound(unhit: list[frozenset[str]]) -> int:
        used: set[str] = set()
        count = 0
        for x in unhit:                       # pairwise-disjoint sets each need their own node
            if used.isdisjoint(x):
                used |= x
                count += 1
        return count

    best: tuple[str, ...] | None = None
    visited: set[frozenset[str]] = set()

    def search(chosen: frozenset[str]) -> None:
        nonlocal best
        if chosen in visited:
            return
        visited.add(chosen)
        unhit = [x for x in minimal if x.isdisjoint(chosen)]
        if not unhit:
            found = tuple(sorted(chosen))
            if best is None or (len(found), found) < (len(best), best):
                best = found
            return
        if best is not None and len(chosen) + disjoint_lower_bound(unhit) > len(best):
            return
        for node in sorted(unhit[0]):         # every hitting set contains some node of this set
            search(chosen | {node})

    search(frozenset())
    assert best is not None
    return best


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
    min_families: int = MIN_INDEPENDENT_SOURCES
    withhold_on_counterevidence: bool = True


@dataclass(frozen=True)
class GatingDecision:
    eligible: bool
    k: int
    families: tuple[str, ...]            # minimum hitting set over admitted lineages: len(families) == k
    unwitnessed_families: tuple[str, ...]  # display families whose supporting records all lack a valid witness
    unknown_ancestry: tuple[str, ...]    # record ids with no trusted source: never counted
    type_mismatch: tuple[str, ...]       # record ids whose event type cannot support the claim type
    contradictions: tuple[str, ...]      # record ids cited as counterevidence
    deficits: tuple[str, ...]            # machine-readable reasons the claim is withheld
    admitted_records: tuple[str, ...] = ()  # supporting record ids whose lineage entered the k calculation


def _is_witnessed(record: EvidenceRecord, records: Mapping[str, EvidenceRecord], graph: DependencyGraph) -> bool:
    """Witnessed by a receipt whose lineage shares no node with the record it vouches for."""
    own = record.lineage(graph) or frozenset()
    for r in records.values():
        if r.is_receipt and record.record_id in r.witnesses:
            theirs = r.lineage(graph)
            if theirs is not None and theirs.isdisjoint(own):
                return True
    return False


def evaluate(claim: TypedClaim, records: Mapping[str, EvidenceRecord],
             policy: GatingPolicy = GatingPolicy(), *, graph: DependencyGraph | None = None) -> GatingDecision:
    """Decide whether `claim` clears the k check using only the records already read (`records`).

    `graph` is the trusted dependency graph used to expand lineages transitively. Pass the full trusted lineage
    for the case (as the planner does) so unread intermediate sources still link copies to their origin; when
    omitted it is built from `records` alone."""
    for rid in (*claim.supporting_evidence_ids, *claim.contradicting_evidence_ids):
        if rid not in records:
            raise GatingInputError(f"claim {claim.claim_id} cites unknown evidence id {rid}")
    graph = dependency_graph(records.values()) if graph is None else graph
    allowed = SUPPORTING_EVENTS[claim.claim_type]
    unknown, mismatch = [], []
    admitted: list[EvidenceRecord] = []
    unwitnessed: list[EvidenceRecord] = []
    for rid in dict.fromkeys(claim.supporting_evidence_ids):
        rec = records[rid]
        if rec.event_type not in allowed:
            mismatch.append(rid)
        elif rec.source is None:
            unknown.append(rid)
        elif rec.requires_witness and not _is_witnessed(rec, records, graph):
            unwitnessed.append(rec)
        else:
            admitted.append(rec)
    cut = minimum_hitting_set(r.lineage(graph) for r in admitted)  # type: ignore[misc]  # source is not None
    admitted_labels = {r.display_family for r in admitted}
    unwitnessed_labels = tuple(sorted({r.display_family for r in unwitnessed} - admitted_labels))  # type: ignore[type-var]
    contradictions = tuple(dict.fromkeys(claim.contradicting_evidence_ids))
    deficits: list[str] = []
    if len(cut) < policy.min_families:
        deficits.append("insufficient_independent_families")
    if unwitnessed_labels:
        deficits.append("missing_acquisition_witness")
    if unknown:
        deficits.append("unknown_ancestry")
    if mismatch:
        deficits.append("claim_type_mismatch")
    if contradictions and policy.withhold_on_counterevidence:
        deficits.append("unresolved_counterevidence")
    blocking = {"insufficient_independent_families", "unresolved_counterevidence"}
    return GatingDecision(
        eligible=not (blocking & set(deficits)), k=len(cut), families=cut,
        unwitnessed_families=unwitnessed_labels, unknown_ancestry=tuple(unknown),
        type_mismatch=tuple(mismatch), contradictions=contradictions, deficits=tuple(deficits),
        admitted_records=tuple(r.record_id for r in admitted))
