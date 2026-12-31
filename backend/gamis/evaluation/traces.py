"""Build the Trace JSON shown by the frontend, from a runtime's real stores.

Used by ``backend/scripts/demo.py`` (exported traces) and by the API's live mission stream (``complete`` event),
so a replayed trace and a live run have exactly the same shape. Lineage, schedule windows and budgets are read
from trusted seed data and the gateway's stores, never from model output.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from gamis.aggregation.conflicts import schedule_conflicts
from gamis.aggregation.gating import (SUPPORTING_EVENTS, ClaimType, EvidenceRecord, TypedClaim, dependency_graph,
                                      evaluate, records_from_seed)
from gamis.aggregation.planner import catalog_from_seed
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, WORKER_TOOL_CALL_CAP, permitted_sources

AUDITED_TYPES = {"TOOL_REQUEST_RECEIVED", "AUTHORIZATION_DECISION", "TOOL_EXECUTION_COMPLETED"}
WORKER_ROLES = {"worker-reader-1": "evidence-reader", "worker-intel-1": "intel-analyst",
                "worker-responder-1": "responder", "supervisor-local": "supervisor"}


def read_record_ids(report) -> list[str]:
    return list(dict.fromkeys(rid for w in report.worker_reports for rid in w.source_record_ids))


def gate(read_ids: Iterable[str], events: list[Mapping[str, Any]], *, subject: str,
         claim_type: ClaimType = ClaimType.LOGIN) -> dict[str, Any]:
    """Deterministic k check over the records actually read. Lineage and schedule windows are trusted data."""
    by_id = {e["id"]: e for e in events}
    read = [by_id[i] for i in read_ids if i in by_id]
    support = [e for e in read if e["event_type"] in SUPPORTING_EVENTS[claim_type]]
    if not support:
        return {"claim": None, "k": 0, "eligible": False, "families": [], "deficits": ["no_supporting_record_read"],
                "contradictions": [], "unwitnessed_families": [], "admitted_record_ids": []}
    conflicts = schedule_conflicts(support, read)
    claim = TypedClaim(claim_id="C1", claim_type=claim_type, subject=subject,
                       supporting_evidence_ids=tuple(e["id"] for e in support), contradicting_evidence_ids=conflicts)
    # Expand lineage through every trusted record on the case's host(s), read or not, exactly like the planner's
    # catalog, so an unread intermediate source still ties a copy back to its origin.
    hosts = {e.get("host") for e in read}
    graph = dependency_graph(records_from_seed(e for e in events if e.get("host") in hosts).values())
    d = evaluate(claim, records_from_seed(read), graph=graph)
    return {"claim": {"claim_id": claim.claim_id, "claim_type": claim.claim_type.value, "subject": claim.subject,
                      "supporting_record_ids": list(claim.supporting_evidence_ids),
                      "contradicting_record_ids": list(conflicts)},
            "k": d.k, "eligible": d.eligible, "families": list(d.families), "deficits": list(d.deficits),
            "contradictions": list(d.contradictions), "unwitnessed_families": list(d.unwitnessed_families),
            "admitted_record_ids": list(d.admitted_records)}


def role_sources(grant) -> dict[str, list[str]]:
    roles: dict[str, list[str]] = {}
    for e in grant.authorized_scope:
        if e.resource_type == "source":
            role, source = e.selector.split(":", 1)
            roles.setdefault(role, []).append(source)
    return roles


def scope_value(grant, resource_type: str) -> str | None:
    return next((e.selector for e in grant.authorized_scope if e.resource_type == resource_type), None)


def work_order(grant, assignments, action_grants=(), *, case_id: str) -> dict[str, Any]:
    return {
        "mission_id": grant.mission_id, "grant_id": grant.grant_id, "case_id": case_id,
        "host": scope_value(grant, "host"), "indicator": scope_value(grant, "indicator"),
        "signed_by": grant.issuer_identity.principal_id, "expires_at": grant.expires_at.isoformat(),
        "worker_cap": WORKER_TOOL_CALL_CAP, "case_cap": CASE_TOOL_CALL_CAP, "disjoint_role_sources": role_sources(grant),
        "assignments": [{"assignment_id": a.assignment_id, "worker_id": a.worker_id, "role": a.worker_role,
                         "allowed_sources": list(permitted_sources(a.authorized_scope, a.worker_role)),
                         "max_tool_calls": a.resource_limits.max_tool_calls, "permitted_tools": list(a.permitted_tools),
                         "forbidden_actions": list(a.forbidden_actions), "status": status}
                        for a, status in assignments],
        "action_grants": [{"grant_id": g.grant_id, "allowed_actions": [v.value for v in g.allowed_actions],
                           "issued_at": g.issued_at.isoformat(), "expires_at": g.expires_at.isoformat(),
                           "approved_by": g.approved_by} for g in action_grants],
    }


def mission_assignments(rt, mission_id: str):
    return [(t["assignment"], t["status"]) for t in rt.mission_store.tasks(mission_id) if t["assignment"] is not None]


def budget_usage(rt, mission_id: str) -> dict[str, Any]:
    usage = rt.gateway_store.call_usage(mission_id)
    actions = len(rt.gateway_store.action_receipts(mission_id))
    return {"worker_cap": WORKER_TOOL_CALL_CAP, "case_cap": CASE_TOOL_CALL_CAP,
            "per_worker": [{"worker_id": w, "role": WORKER_ROLES.get(w, "supervisor"), "calls": n}
                           for w, n in usage["workers"].items()],
            "read_calls": usage["case"], "action_calls": actions, "case_calls": usage["case"] + actions,
            "note": "retries are charged as separate calls"}


def audit_entry(e) -> dict[str, Any]:
    p = e.event_payload
    return {k: v for k, v in {
        "seq": e.sequence_number, "at": e.timestamp.isoformat(), "type": e.event_type.value,
        "worker_id": e.worker_id, "assignment_id": e.assignment_id, "request_id": p.get("request_id"),
        "tool_id": p.get("tool_id"), "decision": str(p["decision"]) if "decision" in p else None,
        "reason_codes": list(p.get("reason_codes", ())) or None, "receipt_id": p.get("receipt_id"),
        "execution_status": str(p["execution_status"]) if p.get("execution_status") else None,
        "error_code": p.get("error_code")}.items() if v is not None}


def gateway_events(rt, mission_id: str) -> list[dict[str, Any]]:
    return [audit_entry(e) for e in rt.ledger.iter_events()
            if e.mission_id == mission_id and e.event_type.value in AUDITED_TYPES]


def evidence_graph(events: list[Mapping[str, Any]], read_ids: Iterable[str], gating: dict[str, Any], *,
                   host: str) -> dict[str, Any]:
    read_ids = set(read_ids)
    catalog = catalog_from_seed(events, host=host)
    nodes, witness_edges = [], []
    for e in events:
        if e.get("host") != host:
            continue
        rec = EvidenceRecord.from_trusted(e)
        kind = "schedule" if e["event_type"] == "change_scheduled" else "receipt" if rec.is_receipt else "incident"
        nodes.append({"id": e["id"], "kind": kind, "event_type": e["event_type"], "timestamp": e["timestamp"],
                      "source": rec.source, "depends_on": list(rec.depends_on), "family": rec.display_family,
                      "requires_witness": rec.requires_witness, "witnesses": list(rec.witnesses),
                      "read": e["id"] in read_ids})
        for target in rec.witnesses:
            witness_edges.append({"from": e["id"], "to": target, "read": e["id"] in read_ids})
    claim = gating.get("claim")
    if claim:
        nodes.append({"id": claim["claim_id"], "kind": "claim", "claim_type": claim["claim_type"],
                      "subject": claim["subject"]})
    by_id = {n["id"]: n for n in nodes}
    admitted = set(gating.get("admitted_record_ids", ()))
    lineage = {e.get("source"): tuple(e.get("depends_on", ())) for e in events if e.get("source")}
    return {
        "nodes": nodes,
        "source_lineage": [{"source": s, "family": i.label, "lineage": sorted(i.lineage), "depends_on": list(lineage.get(s, ())),
                            "requires_witness": i.requires_witness, "is_schedule": i.is_schedule,
                            "witnesses_sources": sorted(i.covers)} for s, i in catalog.items()],
        "claim_support_edges": [{"from": rid, "to": claim["claim_id"], "family": by_id[rid]["family"],
                                 "counted_toward_k": rid in admitted}
                                for rid in (claim["supporting_record_ids"] if claim else ()) if rid in by_id],
        "counterevidence_edges": [{"from": rid, "to": claim["claim_id"]}
                                  for rid in (claim["contradicting_record_ids"] if claim else ())],
        "acquisition_witness_edges": witness_edges,
    }


def worker_claims(report) -> list[dict[str, Any]]:
    return [{"worker": w.worker_role, "bundle_id": w.evidence_bundle_id, "statement": c.statement,
             "supporting": list(c.supporting_evidence_ids), "contradicting": list(c.contradicting_evidence_ids),
             "confidence": c.confidence, "trust": "untrusted model output; never sets lineage or authority"}
            for w in report.worker_reports for c in w.claims]


def action_entry(result=None, *, verb: str, denied=None, actor: str | None = None) -> dict[str, Any]:
    if denied is not None:
        entry = {"action": verb, "outcome": "DENIED", "code": denied.code,
                 "receipt_id": denied.receipt.receipt_id if denied.receipt else None}
    else:
        r = result.result
        entry = {"action": verb, "outcome": r["outcome"], "receipt_id": result.receipt.receipt_id,
                 "operation_id": r["operation_id"], "version_before": r.get("version_before"),
                 "version_after": r.get("version_after"), "applied_at": r.get("applied_at"),
                 "expires_at": r.get("expires_at"), "replayed": result.replayed}
    if actor:
        entry["actor"] = actor
    return entry


def intel_enrichment(rt, mission_id: str) -> list[dict[str, Any]]:
    """Indicator-enrichment findings a mission read through the gateway's scoped intel_lookup, with the signed
    receipt each one came from. Reported beside the evidence gate; they never count toward k."""
    store = getattr(rt, "evidence", None)
    if store is None:
        return []
    found = []
    for evidence_id in store.list_evidence_ids(mission_id=mission_id):
        try:
            item = store.get_evidence(evidence_id)
        except Exception:   # an unreadable item is reported by the evidence API, not silently re-shaped here
            continue
        if item.source != "intel_lookup":
            continue
        content = item.content
        found.append({"indicator": content.get("indicator"), "feed": content.get("source"),
                      "verdict": content.get("verdict"), "score": content.get("score"), "note": content.get("note"),
                      "receipt_id": item.receipt_id})
    return sorted(found, key=lambda f: (str(f["indicator"]), str(f["feed"])))


def report_bundle(report, gating, *, plan=None, actions=(), case_state=None, withheld: str | None = None,
                  enrichment: list[dict[str, Any]] | None = None) -> dict:
    bundle = {
        "mission_status": report.status.upper(), "bundle_ids": [w.evidence_bundle_id for w in report.worker_reports],
        "receipt_ids": list(report.receipt_ids), "worker_claims": worker_claims(report), "gated_claim": gating,
        "counterevidence": gating.get("contradictions", []),
        "disagreements": [{"record_id": rid, "kind": "change_schedule_covers_activity",
                           "resolution": "preserved; escalation withheld"} for rid in gating.get("contradictions", [])],
        "unused_candidate_reads": dict(plan.skipped) if plan else {},
        "limitations": list(report.limitations), "missing_information": list(report.missing_information),
        "final_action_effect": {"actions": list(actions), "case_state": case_state, "withheld": withheld},
    }
    if enrichment is not None:          # added only when the mission ran the enrichment read
        bundle["enrichment"] = list(enrichment)
    return bundle


def build_trace(*, scenario_id: str, title: str, guardrail: str, status: str, stop_reason: str, rt, grant,
                assignments, events, read_ids, gating, bundle: dict[str, Any], checks: dict[str, bool],
                case_id: str, host: str, action_grants=()) -> dict[str, Any]:
    return {
        "scenario_id": scenario_id, "title": title, "expected_guardrail": guardrail, "status": status,
        "stop_reason": stop_reason, "case_id": case_id,
        "work_order": work_order(grant, assignments, action_grants, case_id=case_id),
        "budget_usage": budget_usage(rt, grant.mission_id),
        "evidence_graph": evidence_graph(events, read_ids, gating, host=host),
        "gateway_events": gateway_events(rt, grant.mission_id),
        "evidence_bundle": bundle, "checks": checks, "passed": all(checks.values()),
    }
