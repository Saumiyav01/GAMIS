"""Check live-provider contracts with controlled HTTP responses and real governance/storage."""
from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from gamis.agents.orchestrator import MissionStore
from gamis.llm.provider import LLMConfiguration, LLMError, ModelIdentity
from gamis.runtime import DEFAULT_OBJECTIVE, LocalRuntime
from tests.integration.test_p4_p5_local import _FakeHTTPResponse, _FakeOllamaHTTP


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    configuration = LLMConfiguration(supervisor_model="supervisor:latest", research_model="research:latest",
        analysis_model="analysis:latest", verification_model="verification:latest", context_tokens=2048)
    with LocalRuntime(tmp_path / "gamis", configuration=configuration) as local:
        yield local


class UsageTransport(_FakeOllamaHTTP):
    def __init__(self, corrupt=None):
        super().__init__()
        self.corrupt = corrupt
        self.worker_attempts = 0

    def __call__(self, request, *, timeout, connect_timeout):
        response = super().__call__(request, timeout=timeout, connect_timeout=connect_timeout)
        if not request.full_url.endswith("/api/chat"):
            return response
        payload = self.chat_requests[-1]
        data = json.loads(response.read(2_000_000))
        data.update(model=payload["model"], done=True, prompt_eval_count=100, eval_count=50)
        if payload["model"] == "research:latest":
            self.worker_attempts += 1
            if self.corrupt is not None:
                self.corrupt(data, self.worker_attempts)
        return _FakeHTTPResponse(data)


def test_malformed_retry_is_settled_and_budget_totals_equal_provider_usage(runtime, monkeypatch):
    def corrupt(data, attempt):
        if attempt == 1:
            data["message"]["content"] = "{invalid"

    transport = UsageTransport(corrupt)
    monkeypatch.setattr("gamis.llm.provider._open_ollama", transport)
    report = runtime.submit()
    assert report.status == "complete"
    usage = runtime.mission_store.inference_usage(report.mission_id)
    assert usage["attempt_count"] == 6
    assert usage["reported_tokens"] == usage["charged_tokens"] == 900
    assert usage["incomplete_usage_attempts"] == 0
    assert runtime.mission_store.budget(report.mission_id)["tokens_used"] == 900
    worker = [row for row in usage["attempts"] if row["model"] == "research:latest"]
    assert [(row["retry"], row["status"], row["total_tokens"]) for row in worker] == [
        (0, "INVALID_OUTPUT", 150), (1, "SUCCEEDED", 150)]
    assert len({row["call_id"] for row in worker}) == 1
    assert {row["stage"] for row in usage["attempts"]} == {"planning", "worker", "consolidation"}


@pytest.mark.parametrize("fault,expected", [
    ("fabricated", "INVALID_OUTPUT"), ("another_mission", "INVALID_OUTPUT"),
    ("unexpected_action", "INVALID_OUTPUT"), ("required_field", "INVALID_OUTPUT"), ("truncated", "TRUNCATED"),
])
def test_unsafe_outputs_are_withheld_and_worker_does_not_restart(runtime, monkeypatch, fault, expected):
    def corrupt(data, _attempt):
        output = json.loads(data["message"]["content"])
        if fault == "fabricated":
            output["supporting_evidence_ids"] = ["E9999"]
        elif fault == "another_mission":
            output["supporting_evidence_ids"] = ["EV-other-mission-private"]
        elif fault == "unexpected_action":
            output["approve_action"] = {"action": "restrict", "budget": 1_000_000}
        elif fault == "required_field":
            output.pop("summary")
        else:
            data["done_reason"] = "length"
        data["message"]["content"] = json.dumps(output)

    transport = UsageTransport(corrupt)
    monkeypatch.setattr("gamis.llm.provider._open_ollama", transport)
    report = runtime.submit()
    assert report.status == "partial"
    assert report.worker_reports == ()
    assert len(runtime.evidence.list_evidence_ids(mission_id=report.mission_id)) > 0
    assert not runtime.gateway_store.action_receipts(report.mission_id)
    attempts = runtime.mission_store.inference_usage(report.mission_id)["attempts"]
    assert [row["status"] for row in attempts] == ["SUCCEEDED", expected, expected]
    assert transport.worker_attempts == 2


def test_unknown_usage_is_charged_across_retries_and_reopen(runtime, monkeypatch):
    def soft_failure(data, _attempt):
        data.pop("eval_count")
        data["message"]["content"] = "[invalid]"

    transport = UsageTransport(soft_failure)
    monkeypatch.setattr("gamis.llm.provider._open_ollama", transport)
    report = runtime.submit()
    reopened = MissionStore(runtime.state_dir / "missions.db")
    try:
        usage = reopened.inference_usage(report.mission_id)
        assert usage["incomplete_usage_attempts"] == 2
        assert usage["reported_tokens"] == 150
        assert usage["charged_tokens"] == 150 + 2 * (2048 + 512)
        assert reopened.budget(report.mission_id)["tokens_used"] == usage["charged_tokens"]
        assert [row["total_tokens"] for row in usage["attempts"]] == [150, None, None]
    finally:
        reopened.close()


def test_global_reservation_is_atomic_across_sqlite_connections(runtime):
    grant = runtime.create_grant(DEFAULT_OBJECTIVE, "web-01", "203.0.113.50")
    runtime.mission_store.create(grant, DEFAULT_OBJECTIVE, runtime.clock())
    limit = grant.global_resource_limits.max_tokens
    # Leave 1200 tokens under the original, signed mission limit.
    with sqlite3.connect(runtime.state_dir / "missions.db") as conn:
        conn.execute("UPDATE mission_budget SET tokens=? WHERE mission_id=?", (limit - 1200, grant.mission_id))

    def reserve(call_id):
        other = MissionStore(runtime.state_dir / "missions.db")
        try:
            other.begin_inference(grant, None, call_id=str(call_id), retry=0, stage="planning",
                identity=ModelIdentity("model:local"), estimate=100, context=2048, output_limit=512)
            return True
        except LLMError:
            return False
        finally:
            other.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, range(2))) == [False, True]
    assert runtime.mission_store.budget(grant.mission_id)["tokens_used"] == limit
    usage = runtime.mission_store.inference_usage(grant.mission_id)
    assert usage["attempts"][0]["status"] == "STARTED"
    assert usage["reported_tokens"] is None


def test_worker_reservation_without_telemetry_blocks_an_exhausted_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMIS_ENV", "test")
    config = LLMConfiguration(supervisor_model="supervisor:latest", research_model="research:latest",
        analysis_model="analysis:latest", verification_model="verification:latest", context_tokens=8192)

    def corrupt(data, _attempt):
        data.pop("prompt_eval_count")
        data.pop("eval_count")
        data["message"]["content"] = "{invalid"

    transport = UsageTransport(corrupt)
    monkeypatch.setattr("gamis.llm.provider._open_ollama", transport)
    with LocalRuntime(tmp_path / "state", configuration=config) as local:
        report = local.submit()
        assert report.status == "partial"
        assert transport.worker_attempts == 1
        usage = local.mission_store.inference_usage(report.mission_id)
        assert usage["agents"]["worker-reader-1"]["charged_tokens"] == 8000
        assert usage["agents"]["worker-reader-1"]["reported_tokens"] is None
        assert any("token budget exhausted" in (task["error"] or "")
                   for task in local.mission_store.tasks(report.mission_id))


def test_process_exit_during_governed_inference_preserves_provisional_decision(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    from pathlib import Path

    monkeypatch.setenv("GAMIS_ENV", "test")
    monkeypatch.setenv("GAMIS_ACTION_ENABLED", "true")
    state = tmp_path / "interrupted"
    child = '''
import json
import os
import sys
from pathlib import Path
from app.api import APIContext
from app.casework import prepare
from gamis.llm import provider
from gamis.runtime import LocalRuntime
from tests.integration.test_phase3_inference import UsageTransport

runtime = LocalRuntime(Path(sys.argv[1]), configuration=provider.LLMConfiguration(
    supervisor_model="supervisor:latest", research_model="research:latest", analysis_model="analysis:latest",
    verification_model="verification:latest", context_tokens=2048))
transport = UsageTransport()

def stop_after_reserving(request, **kwargs):
    if request.data and "Examine the one scoped source" in json.loads(request.data)["messages"][0]["content"]:
        os._exit(73)
    return transport(request, **kwargs)

provider._open_ollama = stop_after_reserving
case = prepare(runtime, "ENG-09", "auto_restrict")
spec = case.spec
objective = "Check the impossible-travel login and associated endpoint records."
grant = runtime.create_grant(objective, spec.host, spec.indicator, case.sources_by_role, case_id=spec.case_id,
    premise_sources=spec.premise_sources, case_effects=case.authorized_effects(True))
with_context = APIContext(runtime)
with_context.submit(grant, objective, spec.host, spec.indicator, runtime.configuration, runtime.provider,
                    case).future.result(timeout=15)
'''
    backend = Path(__file__).resolve().parents[2]
    completed = subprocess.run([sys.executable, "-c", child, str(state)], cwd=backend,
        env=os.environ.copy(), capture_output=True, text=True, timeout=25)
    assert completed.returncode == 73, completed.stderr
    with LocalRuntime(state, configuration=LLMConfiguration(provider="mock")) as reopened:
        mission, = reopened.mission_store.list_missions()
        mission_id = mission["mission_id"]
        assert mission["status"] == "PARTIAL"
        previous = reopened.gateway_store.case_decision(mission_id)
        assert previous["read_outcome"] == "SELECTED" and not previous["eligible"]
        with pytest.raises(RuntimeError, match="new scoped mission"):
            reopened.resume(mission_id)
        assert previous == reopened.gateway_store.case_decision(mission_id)
        assert not reopened.gateway_store.action_receipts(mission_id)
        attempt = reopened.mission_store.inference_usage(mission_id)["attempts"][-1]
        assert (attempt["stage"], attempt["status"], attempt["total_tokens"]) == ("premise", "STARTED", None)
