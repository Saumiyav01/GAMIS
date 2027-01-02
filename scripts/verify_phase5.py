"""Verify the pinned Loghub BGL sample, its persisted provenance and a contained local Ollama investigation."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from gamis.ingestion.investigation import investigate
from gamis.ingestion.models import ImportOptions, SourceRegistration
from gamis.llm.provider import LLMConfiguration
from gamis.runtime import ROLE_TO_WORKER, LocalRuntime
from verify_phase3 import ObservedOllama, metadata

UPSTREAM = "dd61d0952749ee7963bde24220d1be5ede023033"
UPSTREAM_DIGEST = "2a819ea540909db682005c9cf948387a40729b5c2e9f19d430e29ce704825496"
DATASET, ACQUISITION, FAMILY = "loghub-bgl", "loghub-bgl-2k", "llnl-bgl"
ROLES = dict(zip(ROLE_TO_WORKER, (("bgl-a",), ("bgl-b",), ("bgl-c",)), strict=True))
PARITY = "instruction cache parity error corrected"
KNOWN_MESSAGES = {PARITY: "corrected-parity", "data storage interrupt": "storage-interrupt"}
HOST = "bgl-cluster"


def derive_documents(original, root):
    paths = [root / f"{source[0]}.jsonl" for source in ROLES.values()]
    records = [[], [], []]
    for line_no, raw in enumerate(original, 1):
        _, seconds, _, _, wall_clock, _, _, facility, severity, text = raw.decode("utf-8").strip().split(maxsplit=9)
        event_type = KNOWN_MESSAGES.get(text, "reported-" + severity.lower())
        safe_message = text if text in KNOWN_MESSAGES else f"BGL reported a {severity.lower()} event"
        record = {"record_id": f"BGL-{line_no:04d}", "timestamp": datetime.fromtimestamp(int(seconds), timezone.utc).isoformat(),
                  "host": HOST, "service": facility.lower(), "event_type": event_type,
                  "severity": {"SEVERE": "critical", "FATAL": "critical"}.get(severity, severity.lower()),
                  "message": safe_message, "attributes": {"upstream_line": line_no, "wall_clock_as_supplied": wall_clock,
                      "upstream_sha256": UPSTREAM_DIGEST, "upstream_line_sha256": hashlib.sha256(raw).hexdigest()}}
        records[(line_no - 1) % 3].append(json.dumps(record, ensure_ascii=True) + "\n")
    for path, entries in zip(paths, records, strict=True):
        path.write_text("".join(entries), encoding="utf-8")
    return paths


def rows(state, db, statement, *params):
    with closing(sqlite3.connect((state / db).absolute().as_uri() + "?mode=ro", uri=True)) as connection:
        return connection.execute(statement, params).fetchall()


def check_originals(state, result, original):
    decision = result["decision"]
    mission = decision["mission_id"]
    assert rows(state, "evidence.db", "SELECT count(*) FROM intake_events") == [(2000,)]
    assert rows(state, "evidence.db", "SELECT disposition,count(*) FROM intake_rows GROUP BY disposition ORDER BY disposition") == [
        ("ACCEPTED", 2000), ("DUPLICATE", 2000)]
    first, = rows(state, "evidence.db", "SELECT ts, payload FROM intake_events WHERE record_id=?", "BGL-0001")
    assert first[0] == "2005-06-03T22:42:50.000000Z" and json.loads(first[1])["message"] == PARITY
    assert rows(state, "gateway.db", "SELECT count(*) FROM case_effects WHERE mission_id=?", mission) == [(0,)]
    assert rows(state, "evidence.db", "SELECT count(*) FROM intake_receipts") == [(0,)]
    assert [rule["family_id"] for rule in decision["family_rules"]] == [FAMILY]
    assert not decision["independent_families"] and not decision["effects_permitted"]
    assert decision["dual_evidence"]["pending_observations"]
    checked = {}
    for evidence_id, trace in decision["traces"].items():
        fetched, = rows(state, "evidence.db", "SELECT e.payload,d.content FROM intake_events e JOIN intake_documents d "
                        "ON json_extract(e.payload,'$.document_digest')=d.digest WHERE e.event_id=?", trace["event_id"])
        event, content = json.loads(fetched[0]), fetched[1]
        assert hashlib.sha256(content).hexdigest() == trace["document_digest"]
        ordinal = int(trace["original_ref"].split(":")[1])
        projection = json.loads(content.splitlines()[ordinal - 1])
        upstream = int(trace["record_id"].removeprefix("BGL-"))
        raw = original[upstream - 1]
        assert upstream == projection["attributes"]["upstream_line"]
        assert hashlib.sha256(raw).hexdigest() == projection["attributes"]["upstream_line_sha256"]
        _, stamp, _, _, _, _, _, facility, severity, text = raw.decode().strip().split(maxsplit=9)
        assert event["message"] == (text if text in KNOWN_MESSAGES else f"BGL reported a {severity.lower()} event")
        assert datetime.fromisoformat(event["timestamp"]).timestamp() == int(stamp)
        assert event["service"] == facility.lower() and trace["family_id"] == FAMILY and event["record_id"] == trace["record_id"]
        checked[evidence_id] = {"upstream_line": upstream, "timestamp": event["timestamp"], "message": event["message"]}
    assert {row["upstream_line"] for row in checked.values()} == set(range(1, 10))
    assert sum(row["message"] == PARITY for row in checked.values()) == 4
    for claims in decision["claim_sources"].values():
        for claim in claims:
            assert (set(claim["supporting_evidence_ids"]) | set(claim["opposing_evidence_ids"])) <= checked.keys()
    return checked


def verify(sample, state):
    original = sample.read_bytes()
    assert hashlib.sha256(original).hexdigest() == UPSTREAM_DIGEST
    original = original.splitlines(keepends=True)
    assert len(original) == 2000 and sum(line.split(maxsplit=1)[0] == b"-" for line in original) == 1857
    assert state.is_absolute() and not state.exists(), "Use an unused absolute state directory"
    config = LLMConfiguration.from_environment()
    if config.provider != "ollama" or os.getenv("GAMIS_WORKER_MODE") != "contained":
        raise ValueError("Set local Ollama and contained mode")
    if {config.model_for_role(role) for role in ROLE_TO_WORKER} != {config.supervisor_model}:
        raise ValueError("Use one locally installed model for this verification")
    provider = ObservedOllama(config)
    version, model_digest = metadata(provider.endpoint, config.supervisor_model)
    with TemporaryDirectory(prefix="gamis-bgl-projection-") as path, LocalRuntime(
        state, configuration=config, provider=provider, enable_intake=True,
    ) as runtime:
        root = Path(path)
        paths = derive_documents(original, root)
        totals = []
        for duplicate in (False, True):
            for file, count in zip(paths, (667, 667, 666), strict=True):
                runtime.intake.register_source(SourceRegistration(
                    dataset_id=DATASET, source_id=file.stem, acquisition_id=ACQUISITION, family_id=FAMILY,
                    collector_id="llnl-bgl-ras", origin=f"https://github.com/logpai/loghub/tree/{UPSTREAM}/BGL",
                    license="Loghub academic and research use", requires_witness=True))
                batch = runtime.intake.import_file(DATASET, file.stem, root, file.name, ImportOptions(format="jsonl"))
                assert (batch["status"], batch["total"], batch["accepted"], batch["duplicates"], batch["rejected"]) == (
                    "COMPLETED", count, 0 if duplicate else count, count if duplicate else 0, 0)
                totals.append({key: batch[key] for key in ("batch_id", "source_id", "total", "accepted", "duplicates", "rejected")})
        print(json.dumps({"stage": "imports-verified", "batches": totals}), flush=True)
        output = investigate(runtime, dataset=DATASET, case_id="LOGHUB-BGL-CASE", host=HOST,
                             sources=ROLES, objective="Report corrected instruction cache parity observations in the "
                             "selected BGL logs. Compare the cited messages and avoid inferring root cause.",
                             focused_event="corrected-parity")
        assert output["report"]["status"] == "complete", output["tasks"]
        assert {item["worker_id"] for item in output["report"]["worker_reports"]} == set(ROLE_TO_WORKER.values())
        assert output["audit_verified"] and output["decision"]["claim_sources"]["supervisor"]
        output["intake_verification"] = runtime.intake.verify(runtime.ledger.iter_events())
        assert output["intake_verification"]["status"] == "PASSED", output["intake_verification"]
        mission = output["decision"]["mission_id"]
        usage = rows(state, "missions.db", "SELECT model,prompt_tokens,completion_tokens,ollama_version,model_digest,"
                     "status,agent_id,stage FROM mission_inference_attempts WHERE mission_id=?", mission)
        assert Counter(item[:3] for item in usage) == provider.usage
        assert {item[3:5] for item in usage} == {(version, model_digest)}
        assert {item[6] for item in usage if item[5] == "SUCCEEDED"} == {"supervisor-local", *ROLE_TO_WORKER.values()}
        assert {item[7] for item in usage if item[5] == "SUCCEEDED"} == {"planning", "worker", "consolidation"}
        output["inference"] = runtime.mission_store.inference_usage(mission)
        assert output["inference"]["reported_tokens"] == sum(prompt + completion for _, prompt, completion in provider.usage.elements())
        assert output["inference"]["incomplete_usage_attempts"] == 0
        assert output["inference"]["charged_tokens"] == output["budget"]["tokens_used"]
        output["upstream_verification"] = check_originals(state, output, original)
        print(json.dumps(output, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", required=True, type=Path)
    parser.add_argument("--state-dir", required=True, type=Path)
    args = parser.parse_args()
    verify(args.sample, args.state_dir)
