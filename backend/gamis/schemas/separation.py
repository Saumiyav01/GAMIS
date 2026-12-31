"""Worker source separation and hard tool-call caps.

The case grant carries one scope entry per (role, source): ``resource_type="source"``,
``selector="<role>:<source>"``. Each source belongs to exactly one role. An assignment receives only the entries
for its own role, and the gateway honours only entries whose role prefix equals the assignment's worker role,
so a worker can never read another role's source even if the entry were copied into its assignment.
"""
from __future__ import annotations

from typing import Iterable, Mapping, Sequence

from gamis.schemas.mission import ScopeEntry

SOURCE_RESOURCE = "source"
# Reserved split entry for the indicator-enrichment read: one ``intel_lookup`` on the case's signed indicator.
# It is planned, role-scoped, disjoint and budgeted exactly like a log source, and the gateway refuses
# ``intel_lookup`` in a source-scoped assignment whose role was not given it.
INTEL_SOURCE = "intel"
WORKER_TOOL_CALL_CAP = 3   # hard cap per worker
CASE_TOOL_CALL_CAP = 8     # hard cap per case (mission-wide)

# Default disjoint split for the ENG-07 sources (the change schedule `chg` is always assigned).
ENG07_SOURCES_BY_ROLE: Mapping[str, tuple[str, ...]] = {
    "evidence-reader": ("idp", "fwd", "dash"),
    "intel-analyst": ("edr", "ckpt"),
    "responder": ("chg",),
}


def validate_source_split(sources_by_role: Mapping[str, Sequence[str]], known_roles: Iterable[str]) -> None:
    roles = set(known_roles)
    seen: dict[str, str] = {}
    total = 0
    for role, sources in sources_by_role.items():
        if role not in roles:
            raise ValueError(f"unknown worker role in source split: {role}")
        if ":" in role or any(not s or ":" in s for s in sources):
            raise ValueError("roles and sources must be non-empty and must not contain ':'")
        if len(set(sources)) != len(sources):
            raise ValueError(f"role {role} lists a source twice")
        if len(sources) > WORKER_TOOL_CALL_CAP:
            raise ValueError(f"role {role} has {len(sources)} sources; the per-worker cap is {WORKER_TOOL_CALL_CAP}")
        for source in sources:
            if source in seen:
                raise ValueError(f"source {source!r} is assigned to both {seen[source]} and {role}; "
                                 "worker sources must be disjoint")
            seen[source] = role
        total += len(sources)
    if total > CASE_TOOL_CALL_CAP:
        raise ValueError(f"split needs {total} source reads; the per-case cap is {CASE_TOOL_CALL_CAP}")


def source_scope_entries(sources_by_role: Mapping[str, Sequence[str]]) -> tuple[ScopeEntry, ...]:
    return tuple(ScopeEntry(resource_type=SOURCE_RESOURCE, selector=f"{role}:{source}")
                 for role, sources in sources_by_role.items() for source in sources)


def is_source_scoped(scope: Iterable[ScopeEntry]) -> bool:
    return any(entry.resource_type == SOURCE_RESOURCE for entry in scope)


def role_scope_entries(scope: Iterable[ScopeEntry], role: str) -> tuple[ScopeEntry, ...]:
    """Non-source entries plus only this role's source entries (exact objects from the grant)."""
    prefix = f"{role}:"
    return tuple(e for e in scope if e.resource_type != SOURCE_RESOURCE or e.selector.startswith(prefix))


def permitted_sources(scope: Iterable[ScopeEntry], role: str) -> tuple[str, ...]:
    prefix = f"{role}:"
    return tuple(e.selector[len(prefix):] for e in scope
                 if e.resource_type == SOURCE_RESOURCE and e.selector.startswith(prefix))
