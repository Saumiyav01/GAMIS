"""Compare the same ENG-09 read-only job on two checkouts, then measure Phase 4 components."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import resource
import statistics
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

from app.api import APIContext
from app.casework import prepare
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import DEFAULT_OBJECTIVE, LocalRuntime
from gamis.schemas.tools import ToolRequest


def stats(samples):
    ordered = sorted(samples)
    values = {"samples": len(ordered), "p50_ms": round(statistics.median(ordered) / 1e6, 4)}
    if len(ordered) >= 20:
        values["p95_ms"] = round(ordered[math.ceil(0.95 * len(ordered)) - 1] / 1e6, 4)
    if len(ordered) >= 100:
        values["p99_ms"] = round(ordered[math.ceil(0.99 * len(ordered)) - 1] / 1e6, 4)
    return values


def observe(obj, name, timings, label):
    original = getattr(obj, name)

    def timed(*args, **kwargs):
        started = time.perf_counter_ns()
        try:
            return original(*args, **kwargs)
        finally:
            timings[label].append(time.perf_counter_ns() - started)

    setattr(obj, name, timed)


def run_case(ctx, case_id, policy):
    rt = ctx.runtime
    case = prepare(rt, case_id, policy)
    spec = case.spec
    grant = rt.create_grant(DEFAULT_OBJECTIVE, spec.host, spec.indicator, case.sources_by_role,
        case_id=spec.case_id, premise_sources=spec.premise_sources, case_effects=case.authorized_effects(True))
    job = ctx.submit(grant, DEFAULT_OBJECTIVE, spec.host, spec.indicator, rt.configuration, rt.provider, case)
    assert job.future.result(timeout=30).status == "complete"
    return job


def common(state, samples, slots):
    rt = LocalRuntime(state, configuration=LLMConfiguration(provider="mock"), concurrency=slots)
    ctx = APIContext(rt)
    timings = defaultdict(list)
    try:
        observe(rt.gateway, "_check_authorization", timings, "authorization")
        observe(rt.gateway, "execute", timings, "gateway_read_including_adapter")
        run_case(ctx, "ENG-09", "read_only")
        timings.clear()
        cpu_before = time.process_time()
        child_before = resource.getrusage(resource.RUSAGE_CHILDREN)
        for _ in range(samples):
            started = time.perf_counter_ns()
            job = run_case(ctx, "ENG-09", "read_only")
            assert job.casework.decision["read_plan"]["selected_query_id"] == "ckpt.L-027"
            timings["end_to_end"].append(time.perf_counter_ns() - started)
        child_after = resource.getrusage(resource.RUSAGE_CHILDREN)
        return {"timings": {name: stats(values) for name, values in timings.items()},
                "parent_cpu_seconds": round(time.process_time() - cpu_before, 4),
                "child_cpu_seconds": round(child_after.ru_utime + child_after.ru_stime
                                           - child_before.ru_utime - child_before.ru_stime, 4),
                "parent_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "child_max_rss_kib": child_after.ru_maxrss}
    finally:
        ctx.close()


def components(state, samples):
    from gamis.sandbox.broker import contained_worker

    # The credential exists only in this process. The configured file holds its SHA-256 digest.
    registry = state.parent / "operators.json"
    registry.write_text(json.dumps({"benchmark-operator": hashlib.sha256(os.urandom(32).hex().encode()).hexdigest()}))
    with patch.dict(os.environ, {"GAMIS_APPROVERS_FILE": str(registry)}):
        rt = LocalRuntime(state, configuration=LLMConfiguration(provider="mock"), concurrency=1)
    ctx = APIContext(rt)
    timings = defaultdict(list)
    try:
        observe(rt.gateway_store, "_case_revalidator", timings, "signed_evidence_revalidation")
        job = run_case(ctx, "ENG-08", "auto_restrict")
        record, = rt.gateway_store.list_approvals(rt.clock(), 10)
        binding = record.binding
        assert job.mission_id == binding.mission_id
        rt.gateway_store.decide_approval(binding.approval_id, "approve", "benchmark-operator", rt.clock())
        request = ToolRequest(request_id="REQ-BENCH-P4", mission_id=binding.mission_id,
            assignment_id=binding.assignment_id, worker_id=binding.worker_id, tool_id="case_action",
            operation_id="execute", arguments=binding.arguments(), requested_at=rt.clock(),
            correlation_id="CORR-BENCH-P4", sequence_number=0, idempotency_key=binding.operation_id)
        for _ in range(samples):
            started = time.perf_counter_ns()
            with rt.gateway_store._lock:
                rt.gateway_store._assert_approved(request, rt.clock())
            timings["approval_binding_validation"].append(time.perf_counter_ns() - started)
            started = time.perf_counter_ns()
            with contained_worker(time.monotonic() + 5) as worker:
                timings["worker_startup_and_kernel_setup"].append(time.perf_counter_ns() - started)
                worker.collect()
                started = time.perf_counter_ns()
                worker.prompt({"role": "evidence-reader", "objective": "Read.", "success_criteria": ["Cite evidence."],
                               "references": ["E1"], "records": [], "upstream": [], "suffix": ""})
                timings["ipc_round_trip_with_prompt"].append(time.perf_counter_ns() - started)
                cleanup = time.perf_counter_ns()
            timings["worker_termination_and_reap"].append(time.perf_counter_ns() - cleanup)
        rt.action_supervisor().request_case_action(mission_id=binding.mission_id,
            action_grant_id=binding.assignment_id, **binding.arguments())
        return {name: stats(values) for name, values in timings.items()}
    finally:
        ctx.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--slots", type=int, default=1)
    parser.add_argument("--components", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.samples <= 200 or not 1 <= args.slots <= 8:
        parser.error("sample size or worker slots outside the benchmark bounds")
    os.environ.update(GAMIS_ENV="test", GAMIS_ACTION_ENABLED="true")
    with tempfile.TemporaryDirectory(prefix="gamis-phase4-perf-") as home:
        state = Path(home)
        result = {"platform": platform.platform(), "python": platform.python_version(), "slots": args.slots,
                  "workload": "ENG-09 simulated read-only, sequential missions, one warm-up",
                  "common": common(state / "common", args.samples, args.slots)}
        if args.components:
            result["phase4"] = components(state / "components", args.samples)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
