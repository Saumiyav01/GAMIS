"""Conservative comparison of worker propositions within evidence-derived scope."""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterator, Mapping
from datetime import timezone
from itertools import combinations

from gamis.agents.intelligence_models import ClaimAlignment, ClaimRelationship, VerifiedClaim
from gamis.schemas.evidence import EvidenceItem

_AUXILIARIES = {"is", "are", "was", "were", "did", "has", "have", "had", "does"}
_UNCERTAINTY = {"maybe", "might", "may", "could", "possibly", "unclear", "suspected", "whether", "if"}


def proposition(statement: str) -> tuple[tuple[str, ...], bool | None]:
    words = re.findall(r"\w+", unicodedata.normalize("NFKC", statement).casefold())
    if set(words) & _UNCERTAINTY:
        return tuple(words), None
    marks = [index for index, word in enumerate(words) if word == "not"]
    if len(marks) == 1 and marks[0] > 0 and words[marks[0] - 1] in _AUXILIARIES:
        del words[marks[0]]
        return tuple(words), False
    return tuple(words), None if marks else True


def contextual_scope(claim: VerifiedClaim, items: Mapping[str, EvidenceItem]) -> frozenset[tuple[str, str]]:
    scope = set()
    for evidence_id in (*claim.supporting_evidence_ids, *claim.contradicting_evidence_ids):
        item = items[evidence_id]
        host = item.content.get("host") if isinstance(item.content, Mapping) else None
        if isinstance(host, str) and host:
            hour = item.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
            scope.add((host.casefold().rstrip("."), hour))
    return frozenset(scope)


def classify(left: VerifiedClaim, right: VerifiedClaim, items: Mapping[str, EvidenceItem]) -> ClaimRelationship:
    left_key, left_polarity = proposition(left.description)
    right_key, right_polarity = proposition(right.description)
    if left_key != right_key:
        return ClaimRelationship.UNRELATED
    left_scope, right_scope = contextual_scope(left, items), contextual_scope(right, items)
    # A shared record is stronger context than different provenance summaries.
    left_support, right_support = set(left.supporting_evidence_ids), set(right.supporting_evidence_ids)
    left_opposition, right_opposition = set(left.contradicting_evidence_ids), set(right.contradicting_evidence_ids)
    shared_context = (left_support | left_opposition) & (right_support | right_opposition)
    if left_scope and right_scope and left_scope.isdisjoint(right_scope):
        return ClaimRelationship.CONTEXT_DIFFERENCE
    if left_polarity is None or right_polarity is None or not (shared_context or left_scope & right_scope):
        return ClaimRelationship.INSUFFICIENT_EVIDENCE
    if (left_support & right_opposition or right_support & left_opposition
            or (left_polarity != right_polarity and left_support and right_support)):
        return ClaimRelationship.DIRECT_CONTRADICTION
    if not left_support or not right_support or left_polarity != right_polarity:
        return ClaimRelationship.INSUFFICIENT_EVIDENCE
    if left_support == right_support and left_opposition == right_opposition:
        return ClaimRelationship.AGREEMENT
    return ClaimRelationship.PARTIAL_AGREEMENT


def align_workers(claims: list[VerifiedClaim], items: Mapping[str, EvidenceItem]) -> Iterator[ClaimAlignment]:
    groups = defaultdict(list)
    for claim in claims:
        if claim.worker_ids != ("supervisor-local",):
            groups[proposition(claim.description)[0]].append(claim)
    for group in groups.values():
        for left, right in combinations(group, 2):
            if set(left.worker_ids) - set(right.worker_ids) or set(right.worker_ids) - set(left.worker_ids):
                yield ClaimAlignment(claim_ids=(left.claim_id, right.claim_id),
                                     relationship=classify(left, right, items))
