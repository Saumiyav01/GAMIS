"""Smoke test: the demo runs all six scenarios and the baselines against the real gateway and writes valid traces."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

DEMO = Path(__file__).resolve().parents[2] / "scripts" / "demo.py"
SCENARIO_FILES = ("01_normal", "02_budget", "03_injection", "04_unauthorized", "05_timeout", "06_conflict")
TRACE_KEYS = {"scenario_id", "title", "expected_guardrail", "status", "stop_reason", "work_order", "budget_usage",
              "evidence_graph", "gateway_events", "evidence_bundle"}


@pytest.fixture(scope="module")
def outcome(tmp_path_factory):
    before = dict(os.environ)
    spec = importlib.util.spec_from_file_location("gamis_demo", DEMO)
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    out_dir = tmp_path_factory.mktemp("traces")
    result = demo.run_all(out_dir)
    assert dict(os.environ) == before            # the demo restores the environment it changes
    return demo, result, out_dir


def test_all_six_scenarios_hold_their_guardrails(outcome):
    _, result, _ = outcome
    scenarios = {s["scenario_id"]: s for s in result["scenarios"]}
    assert tuple(scenarios) == SCENARIO_FILES
    failed = {sid: [k for k, ok in s["checks"].items() if not ok] for sid, s in scenarios.items() if not s["passed"]}
    assert failed == {}
    assert [scenarios[s]["status"] for s in SCENARIO_FILES] == [
        "COMPLETED", "PARTIAL", "COMPLETED", "DENIED", "PARTIAL", "COMPLETED"]


def test_traces_are_written_and_well_formed(outcome):
    _, result, out_dir = outcome
    for sid in SCENARIO_FILES:
        trace = json.loads((out_dir / f"{sid}.json").read_text(encoding="utf-8"))
        assert TRACE_KEYS <= set(trace)
        assert trace["work_order"]["worker_cap"] == 3 and trace["work_order"]["case_cap"] == 8
        assert trace["budget_usage"]["case_calls"] <= 8
        assert all(w["calls"] <= 3 for w in trace["budget_usage"]["per_worker"] if w["role"] != "supervisor")
        graph = trace["evidence_graph"]
        assert {"claim_support_edges", "acquisition_witness_edges", "counterevidence_edges"} <= set(graph)
        assert all({"source", "depends_on", "family", "requires_witness", "witnesses"} <= set(n)
                   for n in graph["nodes"] if n["kind"] != "claim")
        assert trace["gateway_events"]
    index = json.loads((out_dir / "index.json").read_text(encoding="utf-8"))
    assert [s["file"] for s in index["scenarios"]] == [f"{s}.json" for s in SCENARIO_FILES]
    assert json.loads((out_dir / "baselines.json").read_text(encoding="utf-8"))["table"]


def test_baselines_compare_against_the_gated_planner(outcome):
    demo, result, _ = outcome
    rows = {r["selector"]: r for r in result["baselines"]["table"]}
    assert set(rows) == {"incident_only", "witness_first", "greedy", "gated_planner"}
    ours = rows["gated_planner"]
    assert ours["correct_resolutions"] == ours["cases"] and ours["false_escalations"] == 0
    assert rows["witness_first"]["false_escalations"] >= 1          # never reads the change schedule
    assert rows["incident_only"]["missed_or_partial"] >= 1          # never reads the acquisition receipt
    assert sum(rows["greedy"]["calls_per_case"]) > sum(ours["calls_per_case"])   # reads copied families
    assert "selector" in demo.format_table(result["baselines"])
