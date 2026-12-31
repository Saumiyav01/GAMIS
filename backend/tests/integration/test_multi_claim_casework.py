"""Live casework gates every applicable claim (login and program) at one threshold, k >= 2, aligned with the planner."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.casework import CASES, CasePlan, CaseSpec, after_report, applicable_claims, prepare
from app.main import create_app
from gamis.aggregation.gating import MIN_INDEPENDENT_SOURCES, ClaimType
from gamis.aggregation.planner import catalog_from_seed, plan_sources, projected_families
from gamis.evaluation import traces
from gamis.evaluation.loader import load_all
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import LocalRuntime

LOGIN, PROGRAM = ClaimType.LOGIN, ClaimType.PROGRAM
SEED = load_all()["logs"]
HOST = "ws-x"


def event(rid, event_type, source, depends_on=(), **extra):
    return {"id": rid, "host": HOST, "timestamp": "2026-01-20T10:00:00Z", "event_type": event_type,
            "source": source, "depends_on": list(depends_on), **extra}


def synthetic_case(program_deps: tuple[list[str], list[str]]) -> list[dict]:
    """Login: two independent sources (k = 2). Program: two EDR-style sources with the given dependencies."""
    return [event("X-1", "login_anomaly", "idp"), event("X-2", "login_success", "vpn"),
            event("X-3", "process_start", "edr", program_deps[0]),
            event("X-4", "process_start", "av", program_deps[1])]


def fake_report(read_ids):
    worker = SimpleNamespace(source_record_ids=list(read_ids), evidence_bundle_id="BND-test")
    return SimpleNamespace(mission_id="MIS-test", worker_reports=[worker])


class NoActionRuntime:
    """after_report must never ask for an ACTION grant when a claim fails the gate."""
    action_enabled = True

    def issue_action_grant(self, *args, **kwargs):
        raise AssertionError("a restriction was requested although a claim failed the evidence gate")


SPEC = CaseSpec("CASE-X", HOST, "203.0.113.99", planned=True, subject="erin@ws-x")


# --------------------------------------------------------------------------- which claims are gated
def test_applicable_claims_come_from_trusted_sources_not_reads():
    assert applicable_claims("ws-07", SEED) == (LOGIN, PROGRAM)     # L-021 process_start from edr
    assert applicable_claims("ws-08", SEED) == (LOGIN,)             # no program-capable source on ws-08
    assert applicable_claims("web-01", SEED) == (LOGIN,)            # legacy host without lineage: login only


def test_threshold_is_two_independent_sources():
    assert MIN_INDEPENDENT_SOURCES == 2


# --------------------------------------------------------------------------- login passes, program fails
def test_login_passing_but_program_failing_on_shared_dependency_withholds_escalation():
    events = synthetic_case((["agent"], ["agent"]))           # both program sources ride one agent: k = 1
    case = CasePlan(SPEC, "auto_restrict", applicable_claims(HOST, events))
    assert case.claims == (LOGIN, PROGRAM)
    work = after_report(NoActionRuntime(), fake_report(e["id"] for e in events), case, events=events)
    login, program = work.claims["login"], work.claims["program"]
    assert (login["k"], login["eligible"]) == (2, True)
    assert (program["k"], program["families"], program["eligible"]) == (1, ["agent"], False)
    assert "insufficient_independent_families" in program["deficits"]
    assert not work.eligible and work.verdict == "WITHHELD" and work.actions == []
    assert work.withheld == "program: k=1 < 2 required (insufficient_independent_families)"


def test_both_claims_clearing_makes_the_case_eligible():
    events = synthetic_case((["agent-1"], ["agent-2"]))       # disjoint: program k = 2
    case = CasePlan(SPEC, "read_only", applicable_claims(HOST, events))
    work = after_report(NoActionRuntime(), fake_report(e["id"] for e in events), case, events=events)
    assert {name: g["k"] for name, g in work.claims.items()} == {"login": 2, "program": 2}
    assert work.eligible and work.verdict == "ELIGIBLE_NO_ACTION"


def test_unread_program_evidence_still_withholds():
    # Reading only the login sources must not let the program claim be skipped.
    events = synthetic_case((["agent-1"], ["agent-2"]))
    case = CasePlan(SPEC, "auto_restrict", applicable_claims(HOST, events))
    work = after_report(NoActionRuntime(), fake_report(["X-1", "X-2"]), case, events=events)
    assert work.claims["login"]["eligible"] and not work.claims["program"]["eligible"]
    assert work.claims["program"]["deficits"] == ["no_supporting_record_read"]
    assert work.verdict == "WITHHELD" and work.withheld.startswith("program: k=0 < 2")


# --------------------------------------------------------------------------- planner agrees with the gate
def _planner_and_gate_k(events, host, claim, reads):
    catalog = catalog_from_seed(events, host=host)
    read_ids = [e["id"] for e in events if e.get("host") == host and e.get("source") in set(reads)]
    gated = traces.gate(read_ids, events, subject="s", claim_type=claim)
    return len(projected_families(reads, catalog, claim)), gated["k"]


@pytest.mark.parametrize("case_id", ["ENG-07", "ENG-08"])
def test_prepare_plans_every_applicable_claim_within_one_budget(case_id):
    case = prepare(None, case_id, "auto_restrict")
    assert set(case.plans) == set(case.claims) == set(applicable_claims(CASES[case_id].host, SEED))
    reads = [s for p in case.plans.values() for s in p.reads]
    assert len(reads) == len(set(reads)) <= 8                  # each source planned once, case cap respected
    # every planned read, plus the Verification role's scoped intel_lookup enrichment read
    assert sorted(s for srcs in case.sources_by_role.values() for s in srcs) == sorted([*reads, "intel"])
    assert "intel" in case.sources_by_role["responder"]
    assert all(p.target == MIN_INDEPENDENT_SOURCES for p in case.plans.values())


@pytest.mark.parametrize("case_id", ["ENG-07", "ENG-08"])
def test_planner_projection_matches_the_gate_for_every_claim(case_id):
    case = prepare(None, case_id, "auto_restrict")
    host = CASES[case_id].host
    reads = [s for p in case.plans.values() for s in p.reads]
    for claim, plan in case.plans.items():
        planned_k, gated_k = _planner_and_gate_k(SEED, host, claim, reads)
        assert planned_k == gated_k, (case_id, claim)
        assert (plan.status in {"satisfied", "raisable"}) == (gated_k >= MIN_INDEPENDENT_SOURCES), (case_id, claim)


def test_program_witness_is_per_record_like_the_gate():
    # ckpt witnesses the EDR *login* record L-018 only, so EDR's program record L-021 stays unwitnessed (k = 0).
    catalog = catalog_from_seed(SEED, host="ws-07")
    assert catalog["ckpt"].claim_covers[LOGIN] == {"edr"} and catalog["ckpt"].claim_covers[PROGRAM] == frozenset()
    assert _planner_and_gate_k(SEED, "ws-07", PROGRAM, ["edr", "ckpt"]) == (0, 0)
    assert plan_sources(PROGRAM, catalog).status == "cannot_raise"


def test_planner_flags_the_shared_dependency_program_case_as_unraisable():
    events = synthetic_case((["agent"], ["agent"]))
    catalog = catalog_from_seed(events, host=HOST)
    plan = plan_sources(PROGRAM, catalog)
    # Even reading both program sources gives k = 1 (one shared "agent"), so the planner reads neither.
    assert plan.status == "cannot_raise" and plan.reads == ()
    assert len(projected_families({"edr", "av"}, catalog, PROGRAM)) == 1
    assert plan_sources(LOGIN, catalog).k_projected == 2


# --------------------------------------------------------------------------- end to end through the live API
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")
    runtime = LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                           provider=MockProvider())
    with TestClient(create_app(runtime=runtime)) as c:
        yield c


def complete_event(client, case_id):
    accepted = client.post("/api/missions", json={
        "objective": "Assess whether the impossible-travel login on the workstation is a genuine incident.",
        "provider": "mock", "case_id": case_id, "action_policy": "auto_restrict"})
    assert accepted.status_code == 202, accepted.text
    with client.stream("GET", accepted.json()["stream_url"], params={"poll": 0.05}) as response:
        body = "".join(response.iter_text())
    block = next(b for b in body.split("\n\n") if "event: complete" in b)
    return json.loads(next(line for line in block.split("\n") if line.startswith("data: "))[6:])


def test_live_run_gates_login_and_program_on_eng07(client):
    done = complete_event(client, "ENG-07")
    assert set(done["claims"]) == {"login", "program"}
    assert done["claims"]["program"]["eligible"] is False and done["claims"]["program"]["k"] == 0
    assert done["verdict"] == "WITHHELD" and done["eligible"] is False and done["actions"] == []
    # The pen-test window covers the program start too, and EDR's program record has no witness (k = 0).
    assert done["withheld"] == ("login: unresolved counterevidence L-019; program: unresolved counterevidence L-019 "
                                "and k=0 < 2 required (insufficient_independent_families, "
                                "missing_acquisition_witness)")
    assert set(done["trace"]["evidence_bundle"]["gated_claims"]) == {"login", "program"}
    assert [e["verdict"] for e in done["enrichment"]] == ["benign"]          # CHG-4471 test vendor egress


def test_live_run_on_eng08_gates_only_login_and_still_escalates(client):
    done = complete_event(client, "ENG-08")
    assert set(done["claims"]) == {"login"}
    assert done["claims"]["login"]["k"] == 2 and done["eligible"] is True
    assert done["verdict"] == "ESCALATED"
    # the scoped intel_lookup enrichment is reported beside the gate (it never changes k)
    assert [(e["indicator"], e["verdict"]) for e in done["enrichment"]] == [("203.0.113.62", "malicious")]
    assert done["enrichment"][0]["receipt_id"].startswith("receipt-")
