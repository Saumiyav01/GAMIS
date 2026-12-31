"""Source independence `k` as a minimum hitting set over record lineages, shared by gating and the planner."""
from itertools import chain, combinations
import random

import pytest

from gamis.aggregation.gating import (ClaimType, EvidenceRecord, GatingInputError, TypedClaim, dependency_graph,
                                      evaluate, lineage_closure, minimum_hitting_set, records_from_seed)
from gamis.aggregation.planner import admitted_lineages, catalog_from_seed, plan_sources, projected_families

LOGIN = ClaimType.LOGIN


def login(rid, source, depends_on=(), **extra):
    return {"id": rid, "event_type": "login_success", "source": source, "depends_on": list(depends_on), **extra}


def claim(*ids):
    return TypedClaim.from_model_output({"claim_id": "C", "claim_type": "login", "subject": "erin",
                                         "supporting_evidence_ids": list(ids)})


def gate(*events, graph=None):
    records = records_from_seed(events)
    support = [r.record_id for r in records.values() if r.event_type == "login_success"]
    return evaluate(claim(*support), records, graph=graph)


# --------------------------------------------------------------------------- the reported flaw and its mirror
def test_shared_downstream_dependency_counts_once():
    d = gate(login("A", "siem-a", ["idp", "fwd"]), login("B", "siem-b", ["vpn", "fwd"]))
    assert (d.k, d.families, d.eligible) == (1, ("fwd",), False)
    assert "insufficient_independent_families" in d.deficits


def test_disjoint_dependency_sets_count_twice():
    d = gate(login("A", "siem-a", ["idp", "fwd1"]), login("B", "siem-b", ["vpn", "fwd2"]))
    assert d.k == 2 and d.eligible and d.deficits == ()


def test_mixed_sets_keep_an_independent_path_after_removing_the_shared_node():
    # Removing "fwd" kills A and B, but C (EDR) survives, so two removals are needed.
    d = gate(login("A", "siem-a", ["idp", "fwd"]), login("B", "siem-b", ["vpn", "fwd"]), login("C", "edr"))
    assert (d.k, d.families, d.eligible) == (2, ("edr", "fwd"), True)
    assert d.admitted_records == ("A", "B", "C")


def test_pairwise_overlap_without_a_common_node_needs_two_removals():
    d = gate(login("A", "s1", ["a", "b"]), login("B", "s2", ["a", "c"]), login("C", "s3", ["b", "c"]))
    assert d.k == 2


# --------------------------------------------------------------------------- edge cases
def test_empty_depends_on_uses_the_record_source():
    assert gate(login("A", "idp"), login("B", "idp")).k == 1       # same collector: one family
    assert gate(login("A", "idp"), login("B", "edr")).k == 2       # different collectors, no shared ancestry


def test_single_supporting_record_is_k_one():
    d = gate(login("A", "siem-a", ["idp", "fwd"]))
    assert (d.k, d.eligible) == (1, False)


def test_no_admitted_support_is_k_zero():
    unknown = EvidenceRecord.from_trusted({"id": "U", "event_type": "login_success"})   # no trusted source
    d = evaluate(claim("U"), {"U": unknown})
    assert (d.k, d.families, d.unknown_ancestry) == (0, (), ("U",))
    assert minimum_hitting_set([]) == ()


def test_transitive_dependencies_follow_the_trusted_graph():
    events = [login("I", "idp"), login("F", "fwd", ["idp"]), login("D", "dash", ["fwd"])]   # dash lists only fwd
    graph = dependency_graph(records_from_seed(events).values())
    assert lineage_closure(["dash", "fwd"], graph) == {"dash", "fwd", "idp"}
    assert gate(*events).k == 1
    # Only the origin and the dashboard were read; the trusted graph still links dash -> fwd -> idp.
    assert gate(events[0], events[2], graph=graph).k == 1


@pytest.mark.parametrize("events", [
    [login("A", "a", ["b"]), login("B", "b", ["a"])],                 # two-node cycle
    [login("A", "a", ["a"]), login("B", "b", ["c"]), login("C", "c", ["b", "a"])],   # self-loop plus a cycle
])
def test_dependency_cycles_terminate(events):
    graph = dependency_graph(records_from_seed(events).values())
    assert lineage_closure(["a"], graph) >= {"a"}
    assert gate(*events).k == 1


def test_empty_lineage_is_rejected():
    with pytest.raises(GatingInputError):
        minimum_hitting_set([frozenset()])


def test_hitting_set_is_deterministic_and_drops_supersets():
    assert minimum_hitting_set([frozenset("ab"), frozenset("ab"), frozenset("abc")]) == ("a",)
    assert minimum_hitting_set([frozenset("xb"), frozenset("ya")]) == ("a", "b")


def test_hitting_set_matches_brute_force_on_random_families():
    rng = random.Random(20261231)
    nodes = "abcdefg"
    for _ in range(300):
        family = [frozenset(rng.sample(nodes, rng.randint(1, 3))) for _ in range(rng.randint(1, 6))]
        universe = sorted(set().union(*family))
        brute = next(size for size in range(len(universe) + 1)
                     if any(all(set(c) & s for s in family) for c in combinations(universe, size)))
        got = minimum_hitting_set(family)
        assert len(got) == brute and all(set(got) & s for s in family), family


def test_witness_receipt_must_not_share_any_dependency():
    edr = login("E", "edr", ["agent"], requires_witness=True)
    shared = {"id": "R", "event_type": "collection_receipt", "source": "ckpt", "depends_on": ["agent"],
              "witnesses": ["E"]}
    independent = {**shared, "depends_on": []}
    assert gate(login("I", "idp"), edr, shared).k == 1           # receipt rides the same agent: not a witness
    assert gate(login("I", "idp"), edr, independent).k == 2


# --------------------------------------------------------------------------- planner uses the same calculation
SHARED_FWD = [login("A", "siem-a", ["idp", "fwd"]), login("B", "siem-b", ["vpn", "fwd"]), login("C", "edr"),
              {"id": "S", "event_type": "change_scheduled", "source": "chg", "depends_on": []}]


def test_planner_does_not_pair_two_sources_behind_one_forwarder():
    catalog = catalog_from_seed(SHARED_FWD)
    assert len(projected_families({"siem-a", "siem-b"}, catalog, LOGIN)) == 1
    plan = plan_sources(LOGIN, catalog)
    assert plan.status == "raisable" and plan.k_projected == 2
    assert set(plan.reads) == {"chg", "edr", "siem-a"}
    assert plan.skipped["siem-b"] == "not_needed_smallest_set"


def test_planner_finds_a_jointly_raising_pair():
    # r is read (k = 1). p alone or q alone still leaves one node hitting everything; p and q together give k = 2.
    events = [login("R", "r", ["a", "b"]), login("P", "p", ["a", "c"]), login("Q", "q", ["b", "c"])]
    catalog = catalog_from_seed(events)
    plan = plan_sources(LOGIN, catalog, read_sources={"r"})
    assert (plan.status, plan.k_now, plan.k_projected, plan.reads) == ("raisable", 1, 2, ("p", "q"))


def test_planner_skips_only_sources_that_cannot_raise_k():
    events = [login("I", "idp"), login("F", "fwd", ["idp"]), login("V", "vpn", ["fwd"]), login("E", "edr")]
    catalog = catalog_from_seed(events)
    plan = plan_sources(LOGIN, catalog, read_sources={"idp"})
    assert plan.skipped["fwd"] == "lineage_already_counted:idp"
    assert plan.skipped["vpn"] == "lineage_already_counted:idp"     # vpn -> fwd -> idp, transitively
    assert plan.reads == ("edr",)


@pytest.mark.parametrize("events", [
    SHARED_FWD,
    [login("R", "r", ["a", "b"]), login("P", "p", ["a", "c"]), login("Q", "q", ["b", "c"]), login("E", "edr")],
    [login("I", "idp"), login("F", "fwd", ["idp"]), login("D", "dash", ["fwd"]), login("E", "edr")],
])
def test_planner_k_equals_gating_k_for_every_read_set(events):
    catalog = catalog_from_seed(events)
    records = records_from_seed(events)
    graph = dependency_graph(records.values())
    sources = sorted(catalog)
    for read in chain.from_iterable(combinations(sources, n) for n in range(len(sources) + 1)):
        sub = {rid: r for rid, r in records.items() if r.source in read}
        support = [rid for rid, r in sub.items() if r.event_type == "login_success"]
        expected = evaluate(claim(*support), sub, graph=graph).families if support else ()
        assert projected_families(read, catalog, LOGIN) == frozenset(expected), read
        assert set(admitted_lineages(read, catalog, LOGIN)) == {r.source for r in sub.values()
                                                                 if r.event_type == "login_success"}
