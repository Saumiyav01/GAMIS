"""Allowed case_action lifecycle in the local sandbox, the production hard-disable, and the scoped intel read."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import pytest

from gamis.agents.models import MissionTask
from gamis.aggregation.planner import ACTION_CALL_RESERVE, with_indicator_enrichment
from gamis.gateway import AuthorizationDenied
from gamis.llm.provider import LLMConfiguration, MockProvider
from gamis.runtime import LocalRuntime
from gamis.schemas.separation import CASE_TOOL_CALL_CAP, ENG07_SOURCES_BY_ROLE, INTEL_SOURCE

BACKEND = Path(__file__).resolve().parents[2]
SCRIPT = BACKEND / "scripts" / "demo_action_lifecycle.py"
COMMITTED_TRACE = BACKEND.parent / "docs" / "action-lifecycle-trace.json"
HOST, INDICATOR = "ws-07", "203.0.113.61"


@pytest.fixture(scope="module")
def lifecycle():
    spec = importlib.util.spec_from_file_location("gamis_action_lifecycle", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    before = dict(os.environ)
    trace = module.run_lifecycle()
    assert dict(os.environ) == before                  # the sandbox restores the environment it changes
    return module, trace


def step(trace, number):
    return trace["steps"][number - 1]


# --------------------------------------------------------------------------- the four lifecycle steps
def test_both_claims_clear_before_any_action(lifecycle):
    _, trace = lifecycle
    claims = trace["investigation"]["claims"]
    assert set(claims) == {"login", "program"}
    assert all(c["k"] >= 2 and c["eligible"] for c in claims.values())
    assert trace["investigation"]["tools_used"] == {"intel_lookup": 1, "log_search": 5}


def test_allowed_restrict_commits_once_with_a_signed_receipt(lifecycle):
    _, trace = lifecycle
    s1 = step(trace, 1)
    receipt = s1["receipt"]
    assert s1["outcome"] == "APPLIED" and s1["case_version"] == {"before": 1, "after": 2}
    assert s1["restrict_ttl_seconds"] == 900 and s1["receipt_signature_verified"]
    assert receipt["tool_id"] == "case_action" and receipt["permission_class"] == "ACTION"
    assert receipt["execution_status"] == "SUCCEEDED"
    assert receipt["signature_metadata"]["signer_identity"]["principal_type"] == "TOOL_GATEWAY"


def test_expired_grant_is_refused_with_the_expiry_code(lifecycle):
    _, trace = lifecycle
    s2 = step(trace, 2)
    assert s2["denied_code"] == "ACTION_GRANT_EXPIRED" and s2["case_changed"] is False
    assert s2["grant_ttl_seconds"] == 900 and s2["grant_expired_seconds_before_request"] >= 60


def test_replay_returns_the_prior_receipt_without_a_second_effect(lifecycle):
    _, trace = lifecycle
    s3 = step(trace, 3)
    assert s3["replayed"] and s3["same_receipt_as_step_1"]
    assert s3["effects_recorded"] == 1 and s3["case_version"] == 2


def test_stale_expected_version_is_refused(lifecycle):
    _, trace = lifecycle
    s4 = step(trace, 4)
    assert s4["denied_code"] == "STALE_VERSION" and s4["receipt_status"] == "REJECTED"
    assert s4["request"]["expected_version"] == 2 and s4["case_version_after_new_evidence"] == 3
    assert s4["case_changed"] is False
    assert trace["budget"]["case_calls"] <= CASE_TOOL_CALL_CAP


def test_sanitized_trace_is_deterministic_and_matches_the_committed_copy(lifecycle):
    module, trace = lifecycle
    once = json.dumps(module.sanitize(trace), indent=2) + "\n"
    again = json.dumps(module.sanitize(module.run_lifecycle()), indent=2) + "\n"
    assert once == again
    assert "MIS-SANDBOX" in once and not any(len(t) >= 24 and all(c in "0123456789abcdef" for c in t)
                                             for t in once.replace('"', " ").replace("-", " ").split())
    assert COMMITTED_TRACE.read_text(encoding="utf-8") == once


def test_script_exits_zero(lifecycle, capsys):
    module, _ = lifecycle
    assert module.main([]) == 0
    out = capsys.readouterr().out
    assert out.count("[PASS]") == 5 and "STALE_VERSION" in out and "ACTION_GRANT_EXPIRED" in out


# --------------------------------------------------------------------------- production stays hard-disabled
def test_production_forces_case_action_off(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "production")
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")           # even when explicitly asked for
    monkeypatch.setenv("GAMIS_PRODUCTION_KEY_PASSWORD", "k" * 48)
    with LocalRuntime(tmp_path / "prod", configuration=LLMConfiguration(provider="mock"),
                      provider=MockProvider()) as rt:
        assert rt.action_enabled is False
        assert rt.registry.read_only().get("case_action").enabled_status is False
        with pytest.raises(RuntimeError, match="disabled"):
            rt.issue_action_grant("MIS-x", "ENG-08", ["restrict"])
        with pytest.raises(AuthorizationDenied, match="not enabled"):
            rt.action_supervisor().request_case_action(
                mission_id="MIS-x", case_id="ENG-08", action="restrict", justification_ref="BND-x",
                expected_version=1, operation_id="op-prod")
        assert rt.gateway_store.case_effects("ENG-08") == ()


# --------------------------------------------------------------------------- scoped intel_lookup
@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    with LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                      provider=MockProvider()) as rt:
        yield rt


def test_enrichment_goes_to_verification_only_when_budgets_allow():
    split = {"evidence-reader": ("edr",), "intel-analyst": ("idp",), "responder": ("chg", "ckpt")}
    assert with_indicator_enrichment(split)["responder"] == ("chg", "ckpt", INTEL_SOURCE)
    assert with_indicator_enrichment({"responder": ("a", "b", "c")}) == {"responder": ("a", "b", "c")}  # worker cap
    full = {"evidence-reader": ("a", "b", "c"), "intel-analyst": ("d", "e"), "responder": ("f",)}
    assert sum(map(len, full.values())) + 1 > CASE_TOOL_CALL_CAP - ACTION_CALL_RESERVE
    assert with_indicator_enrichment(full) == full                                   # keeps action headroom
    assert with_indicator_enrichment({"evidence-reader": ("a",)}) == {"evidence-reader": ("a",)}  # no log source


def test_scoped_intel_lookup_runs_for_its_role_and_is_denied_to_others(runtime):
    split = {**ENG07_SOURCES_BY_ROLE, "responder": ("chg", INTEL_SOURCE)}
    grant = runtime.create_grant("intel", HOST, INDICATOR, split)
    orchestrator = runtime._orchestrator(grant)

    def issue(role):
        task = MissionTask(task_id=f"t-{role}", worker_role=role, objective="Read.",
                           success_criteria=("done",), depends_on=())
        return orchestrator.supervisor.issue_assignment(task, grant)

    responder, reader = issue("responder"), issue("evidence-reader")
    ok = orchestrator.workers["responder"]._call_tool(responder, grant, "intel_lookup", "lookup",
                                                      {"indicator": INDICATOR})
    assert ok.receipt.tool_id == "intel_lookup" and ok.receipt.execution_status == "SUCCEEDED"
    assert [r["verdict"] for r in ok.result["records"]] == ["benign"]
    with pytest.raises(AuthorizationDenied, match="not assigned"):
        orchestrator.workers["evidence-reader"]._call_tool(reader, grant, "intel_lookup", "lookup",
                                                           {"indicator": INDICATOR})
    assert "SOURCE_OUT_OF_SCOPE" in " ".join(str(e.event_payload) for e in runtime.ledger.iter_events())


# --------------------------------------------------------------------------- hosted storage label
@pytest.mark.parametrize("value, expected", [("ephemeral", "ephemeral"), ("", "persistent"), ("disk", "persistent")])
def test_health_reports_the_declared_storage_mode(tmp_path, monkeypatch, value, expected):
    from fastapi.testclient import TestClient
    from app.main import create_app

    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_STORAGE", value)
    runtime = LocalRuntime(tmp_path / "gamis", configuration=LLMConfiguration(provider="mock"),
                           provider=MockProvider())
    with TestClient(create_app(runtime=runtime)) as client:
        assert client.get("/health").json()["storage"] == expected
