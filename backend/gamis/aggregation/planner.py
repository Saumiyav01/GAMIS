"""Source-selection planner for the dual-evidence k check.

Given trusted per-source metadata (the catalog) and the sources already read, choose the smallest set of unread
sources that can raise the independent family count ``k`` to the policy target. The change schedule is always
included (unless already read) so scheduled tests or maintenance are seen before anything escalates.

The planner reasons only over source metadata (family, supported claim types, witness requirements and
coverage), never over record content or model output, so it cannot be steered by injected text. Copies of an
already-counted or already-chosen family are skipped because reading them cannot raise ``k``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable, Mapping

from gamis.aggregation.gating import RECEIPT_EVENT, SUPPORTING_EVENTS, ClaimType, EvidenceRecord
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, validate_source_split

SCHEDULE_EVENT = "change_scheduled"
ROLE_READER, ROLE_ANALYST, ROLE_VERIFIER = "evidence-reader", "intel-analyst", "responder"


@dataclass(frozen=True)
class SourceInfo:
    source: str
    family: str
    supports: frozenset[ClaimType]
    requires_witness: bool = False
    is_schedule: bool = False
    covers: frozenset[str] = frozenset()   # sources whose acquisition this source's receipts witness

    @property
    def is_receipt(self) -> bool:
        return bool(self.covers)


def catalog_from_seed(events: Iterable[Mapping], *, host: str | None = None) -> dict[str, SourceInfo]:
    """Build the catalog from trusted seed/adapter events (metadata only). Records without a source are skipped."""
    events = [e for e in events if host is None or e.get("host") == host]
    records = {e["id"]: EvidenceRecord.from_trusted(e) for e in events}
    by_source: dict[str, list[EvidenceRecord]] = {}
    for rec in records.values():
        if rec.source is not None:
            by_source.setdefault(rec.source, []).append(rec)
    catalog: dict[str, SourceInfo] = {}
    for source, recs in sorted(by_source.items()):
        families = {r.family for r in recs}
        if len(families) != 1:
            raise ValueError(f"source {source!r} reports inconsistent lineage: {sorted(families)}")
        covers = frozenset(records[w].source for r in recs if r.is_receipt for w in r.witnesses
                           if w in records and records[w].source is not None)
        catalog[source] = SourceInfo(
            source=source, family=families.pop(),
            supports=frozenset(t for t in ClaimType for r in recs if r.event_type in SUPPORTING_EVENTS[t]),
            requires_witness=any(r.requires_witness for r in recs),
            is_schedule=any(r.event_type == SCHEDULE_EVENT for r in recs), covers=covers)
    return catalog


def projected_families(read: Iterable[str], catalog: Mapping[str, SourceInfo], claim_type: ClaimType) -> frozenset[str]:
    """Independent admitted families if exactly `read` were read (mirrors gating.evaluate at source level)."""
    read = {s for s in read if s in catalog}
    families = set()
    for s in read:
        info = catalog[s]
        if claim_type not in info.supports:
            continue
        if info.requires_witness and not any(
                s in catalog[r].covers and catalog[r].family != info.family for r in read):
            continue
        families.add(info.family)
    return frozenset(families)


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
                 min_families: int = 2, remaining_calls: int = CASE_TOOL_CALL_CAP) -> SourcePlan:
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

    counted = projected_families(read, catalog, claim_type)
    candidates: list[str] = []
    best_per_family: dict[str, str] = {}
    for s, info in sorted(catalog.items(), key=lambda kv: (kv[1].requires_witness, kv[0] != kv[1].family, kv[0])):
        if s in read or info.is_schedule:
            continue
        if info.is_receipt:
            candidates.append(s)
        elif claim_type not in info.supports:
            skipped[s] = "cannot_support_claim_type"
        elif info.family in counted:
            skipped[s] = f"family_already_counted:{info.family}"
        elif info.family in best_per_family:
            skipped[s] = f"same_family_as:{best_per_family[info.family]}"
        else:
            best_per_family[info.family] = s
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
