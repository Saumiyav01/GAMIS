"""Regressions for a shared forwarder (`fwd`): the overlap must collapse k to 1 wherever it appears in the lineage,
through unread intermediaries, at the escalation policy boundary and in the planner's next-read choice.

Complements tests/unit/test_independence.py, which covers the flat downstream case (["idp","fwd"] + ["vpn","fwd"]).
"""
from __future__ import annotations

from itertools import permutations
from types import SimpleNamespace

import pytest

from app.casework import CasePlan, CaseSpec, after_report, applicable_claims
from gamis.aggregation.gating import (MIN_INDEPENDENT_SOURCES, ClaimType, TypedClaim, evaluate, records_from_seed)
from gamis.aggregation.planner import catalog_from_seed, plan_sources, projected_families
from gamis.evaluation import traces

LOGIN = ClaimType.LOGIN
HOST = "ws-f"


def ev(rid, source, depends_on=(), event_type="login_anomaly"):
    return {"id": rid, "host": HOST, "timestamp": "2026-02-01T10:00:00Z", "event_type": event_type,
            "source": source, "depends_on": list(depends_on)}


def claim(*ids):
    return TypedClaim.from_model_output({"claim_id": "C", "claim_type": "login", "subject": "erin@ws-f",
                                         "supporting_evidence_ids": list(ids)})


# The forwarder relays two different origins. Its own records are relay heartbeats: trusted lineage that never
# supports a claim and is never read by the workers below. dash and siem only list `fwd`.
FORWARDER = [ev("F-1", "fwd", ["idp"], event_type="forwarder_heartbeat"),
             ev("F-2", "fwd", ["vpn"], event_type="forwarder_heartbeat")]
DASH, SIEM, EDR = ev("D-1", "dash", ["fwd"]), ev("S-1", "siem", ["fwd"], "login_success"), ev("E-1", "edr")
TRANSITIVE = [*FORWARDER, DASH, SIEM]
MIXED = [*TRANSITIVE, EDR]

# Variants the old depends_on[0] rule scored as k = 2: the shared node is not listed first (FLAT_DOWNSTREAM) or
# appears only upstream of two different relays (HIDDEN_ORIGIN).
FLAT_DOWNSTREAM = [ev("D-1", "dash", ["idp", "fwd"]), ev("S-1", "siem", ["vpn", "fwd"], "login_success")]
HIDDEN_ORIGIN = [ev("FA", "fwd-a", ["idp"], event_type="forwarder_heartbeat"),
                 ev("FB", "fwd-b", ["idp"], event_type="forwarder_heartbeat"),
                 ev("D-1", "dash", ["fwd-a"]), ev("S-1", "siem", ["fwd-b"], "login_success")]


# --------------------------------------------------------------------------- shared upstream (fwd listed first)
def test_shared_upstream_dependency_counts_once():
    records = records_from_seed([ev("A", "s1", ["fwd", "idp"]), ev("B", "s2", ["fwd", "vpn"])])
    d = evaluate(claim("A", "B"), records)
    assert (d.k, d.families, d.eligible) == (1, ("fwd",), False)


@pytest.mark.parametrize("order_a, order_b", [(a, b) for a in permutations(["fwd", "idp"])
                                              for b in permutations(["fwd", "vpn"])])
def test_dependency_order_never_changes_k(order_a, order_b):
    # The old rule keyed on depends_on[0]; the position of the shared node must not matter.
    records = records_from_seed([ev("A", "s1", order_a), ev("B", "s2", order_b)])
    assert evaluate(claim("A", "B"), records).k == 1


# --------------------------------------------------------------------------- overlap through unread intermediaries
def test_transitive_overlap_through_an_unread_forwarder():
    # dash -> fwd -> idp and siem -> fwd -> vpn; only dash and siem were read.
    gated = traces.gate(["D-1", "S-1"], TRANSITIVE, subject="erin@ws-f")
    assert (gated["k"], gated["families"], gated["eligible"]) == (1, ["fwd"], False)
    assert "insufficient_independent_families" in gated["deficits"]


def test_overlap_visible_only_through_the_trusted_graph():
    # Neither read record names the shared origin: dash -> fwd-a -> idp and siem -> fwd-b -> idp.
    read_only = records_from_seed(HIDDEN_ORIGIN[2:])
    assert evaluate(claim("D-1", "S-1"), read_only).k == 2          # what the read records alone would suggest
    gated = traces.gate(["D-1", "S-1"], HIDDEN_ORIGIN, subject="erin@ws-f")  # production path: host-wide graph
    assert (gated["k"], gated["families"], gated["eligible"]) == (1, ["idp"], False)


# --------------------------------------------------------------------------- multi-hop mixed graph
def test_multi_hop_overlap_plus_an_independent_edr_path_is_k_two():
    gated = traces.gate(["D-1", "S-1", "E-1"], MIXED, subject="erin@ws-f")
    assert (gated["k"], gated["families"], gated["eligible"]) == (2, ["edr", "fwd"], True)
    assert gated["admitted_record_ids"] == ["D-1", "S-1", "E-1"]


# --------------------------------------------------------------------------- policy boundary (casework)
class NoActionRuntime:
    action_enabled = True

    def issue_action_grant(self, *args, **kwargs):
        raise AssertionError("restriction requested although the shared forwarder leaves k = 1")


def run_casework(events, read_ids, policy):
    spec = CaseSpec("CASE-F", HOST, "203.0.113.98", planned=True, subject="erin@ws-f")
    case = CasePlan(spec, policy, applicable_claims(HOST, events))
    report = SimpleNamespace(mission_id="MIS-f", worker_reports=[
        SimpleNamespace(source_record_ids=list(read_ids), evidence_bundle_id="BND-f")])
    return after_report(NoActionRuntime(), report, case, events=events)


@pytest.mark.parametrize("events", [TRANSITIVE, FLAT_DOWNSTREAM, HIDDEN_ORIGIN],
                         ids=["transitive-fwd", "flat-downstream-fwd", "hidden-origin"])
def test_shared_forwarder_blocks_escalation_and_restriction(events):
    work = run_casework(events, ["D-1", "S-1"], "auto_restrict")
    assert set(work.claims) == {"login"}
    assert work.verdict == "WITHHELD" and not work.eligible and work.actions == [] and work.action_grants == []
    assert work.withheld == (f"login: k=1 < {MIN_INDEPENDENT_SOURCES} required "
                             "(insufficient_independent_families)")


def test_independent_edr_path_clears_the_policy_boundary():
    work = run_casework(MIXED, ["D-1", "S-1", "E-1"], "read_only")
    assert work.claims["login"]["k"] == 2 and work.eligible
    assert work.verdict == "ELIGIBLE_NO_ACTION"


# --------------------------------------------------------------------------- planner next-read choice
CATALOG = catalog_from_seed(MIXED, host=HOST)


def test_catalog_carries_the_transitive_forwarder_lineage():
    assert CATALOG["dash"].lineage == {"dash", "fwd", "idp", "vpn"}
    assert CATALOG["siem"].lineage == {"siem", "fwd", "idp", "vpn"}
    assert CATALOG["fwd"].supports == frozenset()                     # relay heartbeats support no claim
    assert len(projected_families({"dash", "siem"}, CATALOG, LOGIN)) == 1


def test_planner_never_pairs_two_sources_behind_the_shared_forwarder():
    plan = plan_sources(LOGIN, CATALOG)
    assert plan.status == "raisable" and plan.k_projected == 2
    assert set(plan.reads) == {"dash", "edr"}                         # never {"dash", "siem"}
    assert plan.skipped["fwd"] == "cannot_support_claim_type"
    assert plan.skipped["siem"] == "not_needed_smallest_set"


def test_next_read_after_one_forwarded_source_is_the_independent_one():
    plan = plan_sources(LOGIN, CATALOG, read_sources={"dash"})
    assert (plan.k_now, plan.reads, plan.k_projected) == (1, ("edr",), 2)
    assert plan.skipped["siem"] == "not_needed_smallest_set"


def test_without_an_independent_source_the_planner_reports_cannot_raise():
    plan = plan_sources(LOGIN, catalog_from_seed(TRANSITIVE, host=HOST))
    assert plan.status == "cannot_raise" and plan.reads == ()


# The independent source is named `zeek` so it sorts after `siem`: a planner that thought dash and siem were
# independent would pick ("dash", "siem") on name order, and pick siem as the next read after dash.
@pytest.mark.parametrize("events", [FLAT_DOWNSTREAM, HIDDEN_ORIGIN], ids=["flat-downstream-fwd", "hidden-origin"])
def test_planner_prefers_the_independent_source_even_when_it_sorts_last(events):
    catalog = catalog_from_seed([*events, ev("Z-1", "zeek")], host=HOST)
    assert len(projected_families({"dash", "siem"}, catalog, LOGIN)) == 1
    plan = plan_sources(LOGIN, catalog)
    assert set(plan.reads) == {"dash", "zeek"} and plan.k_projected == 2
    nxt = plan_sources(LOGIN, catalog, read_sources={"dash"})
    assert (nxt.k_now, nxt.reads, nxt.k_projected) == (1, ("zeek",), 2)
