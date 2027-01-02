"""Cross-check the finished browser missions against source bytes and durable independent readers."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from gamis.audit.ledger import SQLiteAuditLedger
from gamis.aggregation.verification import verify_case_history
from gamis.ingestion.store import Intake, now_utc
from gamis.security.trust_io import load_trust_store

from verify_phase5 import UPSTREAM_DIGEST


def select(folder, file, query, *values):
    with closing(sqlite3.connect((folder / file).as_uri() + "?mode=ro", uri=True)) as connection:
        return connection.execute(query, values).fetchall()


def verify(root: Path, sample: Path, browser_results: Path):
    browser = json.loads(browser_results.read_text().splitlines()[-1])
    bgl, = [row for row in browser["snapshots"] if row["mode"] == "dataset" and row["provider"] == "ollama"]
    datasets = root / "datasets"
    synthetic = root / "synthetic"
    sample_bytes = sample.read_bytes()
    assert hashlib.sha256(sample_bytes).hexdigest() == UPSTREAM_DIGEST
    raw = sample_bytes.splitlines(keepends=True)
    result = {}

    with closing(Intake(datasets, read_only=True)) as intake, closing(SQLiteAuditLedger.open_read_only(datasets / "audit.db")) as ledger:
        decision = intake.decision(bgl["mission_id"])
        refs = sorted({int(row["record_id"].removeprefix("BGL-")) for row in decision["traces"].values()})
        assert refs == list(range(1,10))
        for reference in decision["traces"].values():
            event = intake.event(reference["event_id"])
            line = int(event.attributes["upstream_line"])
            assert int(event.timestamp.timestamp()) == int(raw[line - 1].split()[1])
            assert hashlib.sha256(raw[line - 1]).hexdigest() == event.attributes["upstream_line_sha256"]
            document = intake.document(event.document_digest)
            index = int(event.original_ref.split(":")[1]) - 1
            assert json.loads(document.splitlines()[index])["record_id"] == event.record_id
        counts = select(datasets, "evidence.db",
            "SELECT sum(accepted),sum(rejected),sum(duplicates),count(distinct source_id) FROM intake_batches WHERE dataset_id=?", "loghub-bgl")
        assert counts == [(2000,0,667,3)]
        assert len(decision["family_rules"]) == 1 and decision["family_rules"][0]["family_id"] == "llnl-bgl"
        assert not decision["independent_families"] and not decision["evidence"]["appraisals"] and not decision["effects_permitted"]
        assert select(datasets,"gateway.db","SELECT count(*) FROM case_effects WHERE mission_id=?",bgl["mission_id"]) == [(0,)]
        assert ledger.verify_chain().status.value == "VERIFIED"
        audit = intake.verify(ledger.iter_events())
        assert audit["status"] == "PASSED"
        runtime = [event for event in ledger.get_events(start=1, mission_id=bgl["mission_id"], limit=1000)
                   if event.event_type.value == "WORKER_RUNTIME_OBSERVED"]
        assert len({event.worker_id for event in runtime}) == 3
        assert all(event.event_payload["landlock_abi"] >= 3 for event in runtime)
        result["dataset"] = {"mission_id":bgl["mission_id"],"intake":audit,"selected_upstream_lines":refs,
                              "record_counts":counts[0],"source_families":["llnl-bgl"],"case_effects":0,
                              "runtime_observations":len(runtime)}

    with closing(SQLiteAuditLedger.open_read_only(synthetic / "audit.db")) as ledger:
        assert ledger.verify_chain().status.value == "VERIFIED"
        approval = select(synthetic,"gateway.db","SELECT state FROM approval_history ORDER BY event_id")
        assert approval == [("PENDING",),("APPROVED",),("CONSUMED",)]
        isolate = select(synthetic,"gateway.db","SELECT mission_id FROM case_effects WHERE action='isolate'")
        assert len(isolate) == 1
        checked = verify_case_history(synthetic / "gateway.db", ledger.iter_events(),
                                     load_trust_store(synthetic / "trust.json"), now_utc())
        assert checked["status"] == "PASSED", checked
        cancelled = select(synthetic,"missions.db","SELECT mission_id FROM missions WHERE status='CANCELLED' AND cancel_requested=1")
        assert len(cancelled) == 1
        assert select(synthetic,"gateway.db","SELECT count(*) FROM case_effects WHERE mission_id=?",cancelled[0][0]) == [(0,)]
        result["approval"] = {"states":[row[0] for row in approval],"isolate_mission_id":isolate[0][0],
                              "ledger_verified":True,"verified_case_history":checked["status"],"cancelled_mission_id":cancelled[0][0]}

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--sample", type=Path, required=True)
    parser.add_argument("--browser-results", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.workspace.absolute(), args.sample, args.browser_results)
    print(json.dumps(result, indent=2))
