"""Measure the integrated Phase 2 synthetic cases and their evidence policy."""
from __future__ import annotations

import argparse
import json
import os
import platform
import sqlite3
import tempfile
from importlib.metadata import version
from pathlib import Path

from benchmark_phase1 import samples
from app.api import APIContext
from app.casework import prepare
from gamis.aggregation.alignment import align_workers
from gamis.aggregation.case_evidence import HistoricalCapture, evaluate_case
from gamis.dual_evidence.policy import assess_sensitivity, plan_last_read
from gamis.evaluation.loader import load_all, load_seed
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import LocalRuntime


def measure(directory: Path, concurrency: int, count: int, policy_samples: int) -> dict:
    runtime = LocalRuntime(directory, configuration=LLMConfiguration(provider="mock"), concurrency=concurrency)
    context = APIContext(runtime)
    try:
        case = prepare(runtime, "ENG-09", "read_only")
        spec = case.spec

        def run(_):
            objective = "Assess the login evidence and retrieve the missing historical proof."
            grant = runtime.create_grant(objective, spec.host, spec.indicator, case.sources_by_role,
                                         case_id=spec.case_id, premise_sources=spec.premise_sources)
            job = context.submit(grant, objective, spec.host, spec.indicator, runtime.configuration,
                                 runtime.provider, case)
            report = job.future.result(timeout=60)
            if (report.status != "complete" or job.casework.decision["read_plan"]["selected_query_id"] != "ckpt.L-027"
                    or len(runtime.gateway_store.action_receipts(report.mission_id))):
                raise RuntimeError("unexpected benchmark mission result")
            return report

        warm = run(0)
        timings = {"end_to_end": samples(run, count)}
        if concurrency != 1:
            return timings
        logs = load_all()["logs"]
        by_id = {row["id"]: row for row in logs}
        records = [by_id[rid] for rid in ("L-022", "L-025", "L-026")]
        historical = tuple(HistoricalCapture.model_validate(item) for item in load_seed("capture_witnesses"))
        report = warm.evidence_intelligence
        evidence = {eid: runtime.evidence.get_evidence(eid)
                    for eid in runtime.evidence.list_evidence_ids(mission_id=warm.mission_id)}

        def policy(_):
            result = evaluate_case(case_id=spec.case_id, mission_id=warm.mission_id, host=spec.host,
                                   subject=spec.subject, claim_type=spec.claim_type, read_records=records,
                                   fixture_records=logs, completed_sources={"chg", "edr", "idp"},
                                   premise_sources=spec.premise_sources, historical=historical)
            assess_sensitivity(result.evidence, result.families)
            plan_last_read(result.evidence, result.families, result.queries, reads_remaining=1)

        timings["evaluation_sensitivity_selection"] = samples(policy, policy_samples)
        timings["claim_alignment"] = samples(lambda _: tuple(align_workers(list(report.verified_claims), evidence)),
                                             policy_samples)
        return timings
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--missions", type=int, default=20)
    parser.add_argument("--samples", type=int, default=100)
    args = parser.parse_args()
    if not (1 <= args.missions <= 100 and 1 <= args.samples <= 1000):
        parser.error("samples must be 1–1,000 and missions 1–100")
    os.environ.update(GAMIS_ENV="test", GAMIS_ACTION_ENABLED="false")
    with tempfile.TemporaryDirectory() as directory:
        results = {}
        for concurrency in (1, 3):
            root = Path(directory) / str(concurrency)
            os.environ["GAMIS_DEV_KEY_DIR"] = str(root / "keys")
            results[str(concurrency)] = measure(root, concurrency, args.missions, args.samples)
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "sqlite": sqlite3.sqlite_version, "dependencies": {
                          name: version(name) for name in ("pydantic", "cryptography", "fastapi")},
                      "workload": "ENG-09 read-only through local API job dispatch, serial missions",
                      "worker_slots": results, "model": "gamis-deterministic-mock"}, indent=2))


if __name__ == "__main__":
    main()
