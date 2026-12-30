"""Measure the synthetic Phase 1 path using fresh, local SQLite stores."""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sqlite3
import sys
import tempfile
import tracemalloc
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from gamis.agents.models import MissionTask
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import LocalRuntime
from gamis.schemas.tools import ToolRequest
from gamis.security.signing import sign_object, verify_object


def samples(function, count):
    durations = []
    for index in range(count):
        start = perf_counter_ns()
        function(index)
        durations.append(perf_counter_ns() - start)
    ordered = sorted(durations)
    percentiles = (50, 95, 99) if count >= 100 else (50,)
    return {"samples": count, "operations_per_second": round(count * 1e9 / sum(durations), 2),
            **{f"p{p}_ms": round(ordered[math.ceil(count * p / 100) - 1] / 1e6, 4) for p in percentiles}}


def workload(runtime, count, missions):
    results = {}
    host, indicator, role = "web-01", "203.0.113.50", "evidence-reader"
    task = MissionTask(task_id="phase1-bench", worker_role=role, objective="Read.", success_criteria=("done",))

    def setup():
        grant = runtime.create_grant("Benchmark.", host, indicator)
        orchestrator = runtime._orchestrator(grant)
        assignment = orchestrator.supervisor.issue_assignment(task, grant)
        return grant, orchestrator.workers[role], assignment

    grant, worker, assignment = setup()
    unsigned = assignment.without_signature()
    now = runtime.clock()
    trust = runtime.keys.trust_store
    request = ToolRequest(request_id="bench-policy", mission_id=grant.mission_id, assignment_id=assignment.assignment_id,
                          worker_id=assignment.worker_id, tool_id="log_search", operation_id="search",
                          arguments={"host": host}, correlation_id="bench", sequence_number=0, requested_at=now)
    results["assignment_sign"] = samples(lambda _: sign_object(unsigned, runtime.authority_signer, now=now), count)
    results["signature_verify"] = samples(lambda _: verify_object(assignment, trust, now=now), count)
    results["policy_check"] = samples(lambda _: runtime.gateway._check_authorization(request, assignment, grant, now),
                                      count)
    prepared = [setup() for _ in range(count)]
    requests = [request.model_copy(update={"request_id": f"bench-reserve-{item.mission_id}", "mission_id": item.mission_id,
                                           "assignment_id": order.assignment_id})
                for item, _, order in prepared]
    definition = runtime.registry.get("log_search")

    def reserve(index):
        item, _, order = prepared[index]
        runtime.gateway_store.reserve(requests[index], order, item, action=False, definition=definition,
                                      now=runtime.clock())

    def gateway(index):
        item, agent, order = prepared[index]
        agent._call_tool(order, item, "log_search", "search", {"host": host})

    results["budget_reserve"] = samples(reserve, count)
    results["governed_read_includes_adapter_and_persistence"] = samples(gateway, count)
    results["raw_synthetic_read"] = samples(lambda _: runtime.log_adapter({"host": host}), count)
    results["audit_append"] = samples(lambda _: runtime.recorder.mission_created(grant), count)
    head = runtime.ledger.get_ledger_head().sequence_number
    results["audit_verify_fixed_chain"] = samples(lambda _: runtime.ledger.verify_chain(), min(count, 100))
    results["audit_verify_fixed_chain"]["events"] = head

    def run_mission(_):
        report = runtime.submit(host=host, indicator=indicator)
        if report.status != "complete":
            raise RuntimeError(f"unexpected benchmark mission result {report.status}")

    results["end_to_end_mock_mission"] = samples(run_mission, missions)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--missions", type=int, default=30)
    args = parser.parse_args()
    if not (1 <= args.samples <= 1000 and 1 <= args.missions <= 1000):
        parser.error("sample counts must be between 1 and 1000")
    os.environ.update(GAMIS_ENV="test", GAMIS_ACTION_ENABLED="false")
    with tempfile.TemporaryDirectory() as directory:
        state = Path(directory)
        os.environ["GAMIS_DEV_KEY_DIR"] = str(state / "keys")
        with LocalRuntime(state, configuration=LLMConfiguration(provider="mock"), concurrency=1) as runtime:
            workload(runtime, 3, 1)
            measurements = workload(runtime, args.samples, args.missions)
        # Measure allocations in a separate, small run; tracing does not affect the timed run.
        tracemalloc.start()
        with LocalRuntime(state / "memory", configuration=LLMConfiguration(provider="mock"), concurrency=1) as runtime:
            workload(runtime, 3, 1)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    print(json.dumps({"platform": platform.platform(), "cpu_count": os.cpu_count(),
                      "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                      "dependencies": {name: version(name) for name in ("pydantic", "cryptography")},
                      "worker_concurrency": 1, "peak_python_allocations_bytes_small_run": peak,
                      "results": measurements}, indent=2))


if __name__ == "__main__":
    main()
