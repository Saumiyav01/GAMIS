"""Measure bounded Phase 5 imports and provenance reads on temporary SQLite state."""
from __future__ import annotations

import argparse
import csv
import json
import platform
import resource
import sqlite3
import sys
import time
import tracemalloc
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from gamis.dual_evidence.models import Coverage
from gamis.ingestion.models import AcquisitionReceipt, ImportOptions, SourceRegistration, VerifierRegistration
from gamis.ingestion.store import Intake
from gamis.security.keys import b64url_encode


def sample(index):
    return {"record_id": f"sample-{index}", "timestamp": "2025-06-01T19:00:00Z", "host": "node",
            "service": "app", "event_type": "event", "severity": "notice", "message": f"Event {index}"}


def fixture(path, kind, size):
    with path.open("w", encoding="utf-8", newline="") as output:
        if kind == "json":
            json.dump([sample(index) for index in range(size)], output)
        elif kind == "csv":
            writer = csv.DictWriter(output, fieldnames=tuple(sample(0)))
            writer.writeheader()
            writer.writerows(sample(index) for index in range(size))
        else:
            output.writelines(f"<45>1 2025-06-01T19:00:00Z node app - event - Event {index}\n"
                              for index in range(size))


def timed(action):
    started = time.perf_counter_ns()
    result = action()
    return result, time.perf_counter_ns() - started


def measure(root, kind, size):
    path = root / f"{kind}-{size}.txt"
    fixture(path, kind, size)
    options = ImportOptions(format=kind, max_records=size)
    with closing(Intake(root / f"state-{kind}-{size}")) as repo:
        repo.register_source(SourceRegistration(dataset_id="benchmark", source_id="logs", acquisition_id="acq",
            family_id="source", collector_id="collector", origin="synthetic performance fixture", license="local"))

        def run_import():
            return repo.import_file("benchmark", "logs", root, path.name, options)

        cpu = time.process_time_ns()
        batch, duration = timed(run_import)
        cpu = time.process_time_ns() - cpu
        duplicate, duplicate_duration = timed(run_import)
        assert batch["accepted"] == duplicate["duplicates"] == size

        tracemalloc.start()
        traced = run_import()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        assert traced["duplicates"] == size

        one = repo.dispositions(batch["batch_id"], 0, 1)[0]["event_id"]

        def lookup():
            item = repo.event(one)
            return item, repo.document(item.document_digest)

        (record, _), _ = timed(lookup)
        latencies = [timed(lookup)[1] for _ in range(50)]
        key = Ed25519PrivateKey.generate()
        repo.register_verifier(VerifierRegistration(verifier_id="witness", family_id="verifier-family",
            public_key=b64url_encode(key.public_key().public_bytes_raw())))
        proof = AcquisitionReceipt(schema_version=1, receipt_id="receipt", dataset_id="benchmark", case_id="case",
            source_id="logs", event_id=record.event_id, acquisition_id="acq", collector_id="collector",
            content_digest=record.content_digest, verifier_id="witness", started_at=record.timestamp,
            ended_at=record.timestamp, issued_at=record.timestamp + timedelta(seconds=1),
            coverage=Coverage.OBSERVED, signature=b64url_encode(bytes(64)))
        proof = proof.model_copy(update={"signature": b64url_encode(key.sign(proof.signing_bytes()))})
        repo.add_receipt(proof, "case")

        def verify_receipt():
            assert repo.receipts(record, "case", "mission") == (proof,)

        receipts = [timed(verify_receipt)[1] for _ in range(50)]

    return {"format": kind, "records": size, "bytes": path.stat().st_size,
            "import_wall_ms": duration / 1e6, "import_cpu_ms": cpu / 1e6,
            "records_per_second": size * 1e9 / duration, "insert_pipeline_mean_us": duration / size / 1e3,
            "duplicate_pipeline_mean_us": duplicate_duration / size / 1e3, "duplicate_python_peak_bytes": peak,
            "provenance_lookup": percentile(latencies), "historical_receipt_read_and_verify": percentile(receipts),
            "process_peak_rss_linux_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def percentile(samples):
    ordered = sorted(samples)
    return {f"p{p}_us": ordered[(len(ordered) * p + 99) // 100 - 1] / 1e3 for p in (50, 95)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=(100, 1000))
    args = parser.parse_args()
    if any(not 1 <= size <= 10_000 for size in args.sizes) or len(set(args.sizes)) != len(args.sizes):
        parser.error("sizes must be distinct and between 1 and 10,000")
    with TemporaryDirectory(prefix="gamis-intake-benchmark-") as folder:
        workloads = [measure(Path(folder), kind, size) for size in args.sizes for kind in ("csv", "json", "syslog")]
    print(json.dumps({"python": sys.version.split()[0], "os": platform.platform(), "sqlite": sqlite3.sqlite_version,
                      "concurrency": 1, "workloads": workloads}, indent=2))


if __name__ == "__main__":
    main()
