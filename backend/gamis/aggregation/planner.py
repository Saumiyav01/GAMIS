"""Source-selection planner for the dual-evidence k check.

Given trusted per-source metadata (the catalog) and the sources already read, choose the smallest set of unread
sources that can raise the source-independence count ``k`` to the policy target. The change schedule is always
included (unless already read) so scheduled tests or maintenance are seen before anything escalates.

The planner reasons only over source metadata (lineage, supported claim types, witness requirements and
coverage), never over record content or model output, so it cannot be steered by injected text. ``k`` is computed
exactly as :func:`gamis.aggregation.gating.evaluate` computes it: the minimum hitting set over admitted lineages.
A source is skipped only when reading it provably cannot raise ``k``: its lineage contains an already-admitted
lineage, or another unread source with a subset lineage and no harder witness requirement dominates it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable, Mapping

from gamis.aggregation.gating import (MIN_INDEPENDENT_SOURCES, SUPPORTING_EVENTS, ClaimType, EvidenceRecord,
                                      dependency_graph, minimum_hitting_set)
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, INTEL_SOURCE, WORKER_TOOL_CALL_CAP, validate_source_split

SCHEDULE_EVENT = "change_scheduled"
ACTION_CALL_RESERVE = 2      # case calls kept free for the supervisor's review + restrict
ROLE_READER, ROLE_ANALYST, ROLE_VERIFIER = "evidence-reader", "intel-analyst", "responder"


@dataclass(frozen=True)
class SourceInfo:
    source: str
    lineage: frozenset[str]                # source plus every transitive dependency (same as gating)
    label: str                             # display grouping only (EvidenceRecord.display_family)
    supports: frozenset[ClaimType]
    requires_witness: bool = False
    is_schedule: bool = False
    covers: frozenset[str] = frozenset()   # sources whose acquisition this source's receipts witness
    # Per claim type: sources with a record supporting that claim that these receipts witness. Gating checks
    # witnesses per record, so a receipt for an EDR login record does not vouch for an EDR program record.
    claim_covers: Mapping[ClaimType, frozenset[str]] = field(default_factory=dict)

    @property
    def is_receipt(self) -> bool:
        return bool(self.covers)


def catalog_from_seed(events: Iterable[Mapping], *, host: str | None = None) -> dict[str, SourceInfo]:
    """Build the catalog from trusted seed/adapter events (metadata only). Records without a source are skipped."""
    events = [e for e in events if host is None or e.get("host") == host]
    records = {e["id"]: EvidenceRecord.from_trusted(e) for e in events}
    graph = dependency_graph(records.values())
    by_source: dict[str, list[EvidenceRecord]] = {}
    for rec in records.values():
        if rec.source is not None:
            by_source.setdefault(rec.source, []).append(rec)
    catalog: dict[str, SourceInfo] = {}
    for source, recs in sorted(by_source.items()):
        # the graph already unions every record of this source, so all of them share one lineage
        lineage = frozenset().union(*(r.lineage(graph) or frozenset() for r in recs))
        witnessed = [records[w] for r in recs if r.is_receipt for w in r.witnesses
                     if w in records and records[w].source is not None]
        covers = frozenset(w.source for w in witnessed)
        claim_covers = {t: frozenset(w.source for w in witnessed if w.event_type in SUPPORTING_EVENTS[t])
                        for t in ClaimType}
        catalog[source] = SourceInfo(
            source=source, lineage=lineage, label=min(str(r.display_family) for r in recs),
            supports=frozenset(t for t in ClaimType for r in recs if r.event_type in SUPPORTING_EVENTS[t]),
            requires_witness=any(r.requires_witness for r in recs),
            is_schedule=any(r.event_type == SCHEDULE_EVENT for r in recs), covers=covers,
            claim_covers=claim_covers)
    return catalog


def admitted_lineages(read: Iterable[str], catalog: Mapping[str, SourceInfo],
                      claim_type: ClaimType) -> dict[str, frozenset[str]]:
    """Lineage of each read source that would be admitted as support (mirrors gating.evaluate at source level)."""
    read = {s for s in read if s in catalog}
    admitted = {}
    for s in sorted(read):
        info = catalog[s]
        if claim_type not in info.supports:
            continue
        if info.requires_witness and not any(
                s in catalog[r].claim_covers.get(claim_type, frozenset())
                and catalog[r].lineage.isdisjoint(info.lineage) for r in read):
            continue
        admitted[s] = info.lineage
    return admitted


def projected_families(read: Iterable[str], catalog: Mapping[str, SourceInfo], claim_type: ClaimType) -> frozenset[str]:
    """The minimum hitting set gating.evaluate would report if exactly `read` were read; ``len()`` is ``k``."""
    return frozenset(minimum_hitting_set(admitted_lineages(read, catalog, claim_type).values()))


@dataclass(frozen=True)
class SourcePlan:
    claim_type: ClaimType
    status: str                 # satisfied | raisable | cannot_raise | budget_limited
    k_now: int
    k_projected: int
    target: int
    reads: tuple[str, ...]      # sources to read next; schedule first, then sorted
    skipped: Mapping[str, str] = field(default_factory=dict)
    reason: str = ""


def plan_sources(claim_type: ClaimType, catalog: Mapping[str, SourceInfo], *, read_sources: Iterable[str] = (),
                 min_families: int = MIN_INDEPENDENT_SOURCES, remaining_calls: int = CASE_TOOL_CALL_CAP) -> SourcePlan:
    read = frozenset(read_sources)
    k_now = len(projected_families(read, catalog, claim_type))
    schedule = tuple(sorted(s for s, i in catalog.items() if i.is_schedule and s not in read))
    skipped: dict[str, str] = {s: "already_read" for s in read if s in catalog}
    budget_for_rest = max(0, remaining_calls - len(schedule))
    mandatory = schedule[:max(0, remaining_calls)]

    def plan(status, extra=(), k_projected=None, reason=""):
        reads = tuple(dict.fromkeys((*mandatory, *sorted(extra))))
        kp = len(projected_families(read | set(reads), catalog, claim_type)) if k_projected is None else k_projected
        return SourcePlan(claim_type, status, k_now, kp, min_families, reads, dict(sorted(skipped.items())), reason)

    if k_now >= min_families:
        for s in catalog:
            skipped.setdefault(s, "not_needed_k_satisfied")
        return plan("satisfied", reason="k already meets the target; only the change schedule is read")

    counted = admitted_lineages(read, catalog, claim_type)
    candidates: list[str] = []
    kept: list[str] = []          # incident candidates, in order: fewest dependencies first
    witnesses_of = {s: frozenset(r for r, i in catalog.items() if s in i.claim_covers.get(claim_type, ()))
                    for s in catalog}
    for s, info in sorted(catalog.items(), key=lambda kv: (kv[1].requires_witness, len(kv[1].lineage), kv[0])):
        if s in read or info.is_schedule:
            continue
        if info.is_receipt:
            candidates.append(s)
            continue
        if claim_type not in info.supports:
            skipped[s] = "cannot_support_claim_type"
            continue
        # A superset of an admitted lineage never changes the hitting set, so reading it cannot raise k.
        covered = next((r for r in counted if counted[r] <= info.lineage), None)
        # A subset lineage hits at least as hard; it dominates only if it is witnessed whenever this one would be
        # (no witness needed, or every receipt covering this source covers it too).
        dominant = next((c for c in kept if catalog[c].lineage <= info.lineage
                         and (not catalog[c].requires_witness
                              or (info.requires_witness and witnesses_of[s] <= witnesses_of[c]))), None)
        if covered is not None:
            skipped[s] = f"lineage_already_counted:{covered}"
        elif dominant is not None:
            skipped[s] = f"dominated_by:{dominant}"
        else:
            kept.append(s)
            candidates.append(s)

    base = read | set(mandatory)
    ceiling = len(projected_families(base | set(candidates), catalog, claim_type))
    for size in range(0, min(len(candidates), budget_for_rest) + 1):
        winners = [c for c in combinations(candidates, size)
                   if len(projected_families(base | set(c), catalog, claim_type)) >= min_families]
        if winners:
            best = min(winners, key=lambda c: (sum(catalog[s].requires_witness for s in c), tuple(sorted(c))))
            for s in candidates:
                if s not in best:
                    skipped.setdefault(s, "not_needed_smallest_set")
            return plan("raisable", best, reason=f"smallest set raising k from {k_now} to >= {min_families}")
    for s in candidates:
        skipped.setdefault(s, "not_read_cannot_raise_k")
    if ceiling < min_families:
        return plan("cannot_raise", reason=f"even all unread sources give k={ceiling} < {min_families}")
    return plan("budget_limited", reason="raising k needs more calls than the remaining budget")


def distribute_to_roles(reads: Iterable[str], catalog: Mapping[str, SourceInfo]) -> dict[str, tuple[str, ...]]:
    """Disjoint role split: schedule and witness receipts go to Verification, incident sources alternate between
    Research and Analysis. Roles that receive nothing are omitted. Validated against the 3/8 caps."""
    split: dict[str, list[str]] = {ROLE_READER: [], ROLE_ANALYST: [], ROLE_VERIFIER: []}
    incident = []
    for s in reads:
        info = catalog[s]
        (split[ROLE_VERIFIER] if info.is_schedule or info.is_receipt else incident).append(s)
    for i, s in enumerate(incident):
        split[(ROLE_READER, ROLE_ANALYST)[i % 2]].append(s)
    result = {role: tuple(sources) for role, sources in split.items() if sources}
    validate_source_split(result, (ROLE_READER, ROLE_ANALYST, ROLE_VERIFIER))
    return result


def with_indicator_enrichment(split: Mapping[str, Iterable[str]]) -> dict[str, tuple[str, ...]]:
    """Give the Verification role the scoped ``intel_lookup`` read (``INTEL_SOURCE``) when budgets allow.

    The enrichment read checks the case indicator against threat intelligence through the same gateway, budgets and
    signed receipts as every log read. It is only added while the role stays under the 3-call worker cap and the case
    keeps ``ACTION_CALL_RESERVE`` calls free under the 8-call case cap; otherwise the split is returned unchanged.
    Enrichment is reported beside the evidence gate and never counts toward k."""
    out = {role: tuple(sources) for role, sources in split.items()}
    if any(INTEL_SOURCE in sources for sources in out.values()):
        return out
    current = out.get(ROLE_VERIFIER, ())
    total = sum(len(sources) for sources in out.values())
    # Only alongside at least one log source, so the role never depends on intel returning a record.
    if (not current or len(current) >= WORKER_TOOL_CALL_CAP
            or total + 1 > CASE_TOOL_CALL_CAP - ACTION_CALL_RESERVE):
        return out
    out[ROLE_VERIFIER] = (*current, INTEL_SOURCE)
    validate_source_split(out, (ROLE_READER, ROLE_ANALYST, ROLE_VERIFIER))
    return out
