"""Prepare disposable dashboard inputs, keeping fixture keys and public data outside Git."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import secrets
from datetime import timedelta
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gamis.dual_evidence.models import Coverage
from gamis.ingestion.models import AcquisitionReceipt, ImportOptions, SourceRegistration, VerifierRegistration
from gamis.ingestion.parsers import normalize
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import LocalRuntime
from gamis.schemas.common import UtcDatetime
from gamis.security.digest import canonical_digest
from gamis.security.keys import b64url_encode
from pydantic import TypeAdapter

from verify_phase5 import ACQUISITION, DATASET, FAMILY, UPSTREAM, UPSTREAM_DIGEST, derive_documents

CASE = "UI-WITNESS"
FIXTURE = "receipt-fixture"


def witnessed(key, registration, record):
    raw, timestamp, _, severity = normalize(record, ImportOptions(format="json"))
    point = TypeAdapter(UtcDatetime).validate_python(timestamp)
    observation = {"timestamp": timestamp, "host": raw.host, "service": raw.service, "event_type": raw.event_type,
                   "severity": severity, "message": raw.message, "attributes": {}}
    identity = "EVT-" + canonical_digest([registration.dataset_id, registration.acquisition_id, raw.record_id])
    receipt = AcquisitionReceipt(schema_version=1, receipt_id="ui-receipt-" + raw.record_id,
        dataset_id=registration.dataset_id, case_id=CASE, source_id=registration.source_id,
        event_id=identity, acquisition_id=registration.acquisition_id, collector_id=registration.collector_id,
        content_digest=canonical_digest(observation), verifier_id="fixture-verifier", started_at=point,
        ended_at=point, issued_at=point + timedelta(seconds=1), coverage=Coverage.OBSERVED,
        signature=b64url_encode(bytes(64)))
    return receipt.model_copy(update={"signature": b64url_encode(key.sign(receipt.signing_bytes()))})


def prepare(root: Path, sample: Path):
    root.mkdir(mode=0o700, exist_ok=False)
    original = sample.read_bytes()
    if hashlib.sha256(original).hexdigest() != UPSTREAM_DIGEST:
        raise ValueError("public dataset digest mismatch")
    if not (sample.parent / "LICENSE").is_file():
        raise ValueError("keep the Loghub license alongside its sample")
    derive_documents(original.splitlines(keepends=True), root)
    (root / "LICENSE").write_bytes((sample.parent / "LICENSE").read_bytes())

    operator = secrets.token_hex(32)
    settings = {
        "GAMIS_DEMO_USERNAME": "dashboard-evaluator",
        "GAMIS_DEMO_PASSWORD": secrets.token_hex(24),
        "GAMIS_SESSION_SECRET": secrets.token_hex(32),
        "GAMIS_BROWSER_OPERATOR": operator,
        "GAMIS_APPROVERS_FILE": str(root / "operators.json"),
        "GAMIS_DATASET_WORKSPACE_DIR": str(root / "datasets"),
        "GAMIS_STATE_DIR": str(root / "synthetic"),
        "GAMIS_WORKER_MODE": "contained",
        "GAMIS_ACTION_ENABLED": "true",
        "GAMIS_ENV": "test",
        "GAMIS_LLM_PROVIDER": "mock",
    }
    (root / "operators.json").write_text(json.dumps({"dashboard-approver": hashlib.sha256(operator.encode()).hexdigest()}))
    (root / "fixture.json").write_text(json.dumps(settings))
    os.chmod(root / "fixture.json", 0o600)
    os.chmod(root / "operators.json", 0o600)
    key = Ed25519PrivateKey.generate()
    with LocalRuntime(root / "datasets", configuration=LLMConfiguration(provider="mock"), enable_intake=True) as runtime:
        repo = runtime.intake
        for source in ("bgl-a", "bgl-b", "bgl-c"):
            repo.register_source(SourceRegistration(dataset_id=DATASET, source_id=source, acquisition_id=ACQUISITION,
                family_id=FAMILY, collector_id="llnl-bgl-ras", origin=f"https://github.com/logpai/loghub/tree/{UPSTREAM}/BGL",
                license="Loghub academic and research use", requires_witness=True))
        repo.register_verifier(VerifierRegistration(verifier_id="fixture-verifier", family_id="fixture-witness-family",
            public_key=b64url_encode(key.public_key().public_bytes_raw())))
        properties = {"dataset_id": FIXTURE, "collector_id": "fixture-collector",
                      "origin": "Controlled regression fixture", "license": "local", "requires_witness": True}
        for source, acquisition, family in (("alpha", "fixture-a", "source-alpha"), ("copy", "fixture-a", "source-alpha"),
                                             ("beta", "fixture-b", "source-beta")):
            spec = SourceRegistration(source_id=source, acquisition_id=acquisition, family_id=family, **properties)
            repo.register_source(spec)
            if source == "copy":
                continue
            data = {"record_id": "fixture-" + source, "timestamp": "2025-06-01T19:00:00Z", "host": "fixture-host",
                    "service": "app", "event_type": "service-alert", "severity": "info",
                    "message": "<script data-fixture=untrusted></script> recorded event" if source == "alpha" else "Corroborating incident report"}
            if source == "alpha":
                with (root / "alpha.csv").open("w", newline="") as output:
                    writer = csv.DictWriter(output, fieldnames=tuple(data))
                    writer.writeheader()
                    writer.writerow(data)
            else:
                (root / "beta.json").write_text(json.dumps(data))
            (root / (source + "-receipt.json")).write_text(witnessed(key, spec, data).model_dump_json())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--sample", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.workspace.absolute(), args.sample)
