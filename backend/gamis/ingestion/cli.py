"""Trusted local operator commands for dataset intake and read-only investigation."""
from __future__ import annotations

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from pydantic import ValidationError

from .models import AcquisitionReceipt, ImportOptions, IngestionError, SourceRegistration, VerifierRegistration
from .parsers import parse_json, read_authorized
from .store import Intake


def configure(parent):
    dataset = parent.add_parser("dataset", help="authorized local intake and read-only investigation")
    dataset.add_argument("--state-dir", type=Path, required=True, help="private operator state (0700)")
    sub = dataset.add_subparsers(dest="dataset_command", required=True)
    for command in ("register-source", "register-verifier", "import-receipt"):
        parser = sub.add_parser(command)
        parser.add_argument("--root", required=True, type=Path)
        parser.add_argument("manifest")
        if command == "import-receipt":
            parser.add_argument("--case", required=True)
    ingest = sub.add_parser("import")
    ingest.add_argument("--root", required=True, type=Path)
    ingest.add_argument("--dataset", required=True)
    ingest.add_argument("--source", required=True)
    ingest.add_argument("--format", choices=("csv", "json", "jsonl", "syslog"), required=True)
    ingest.add_argument("--encoding", choices=("utf-8", "utf-8-sig", "latin-1"), default="utf-8")
    ingest.add_argument("--offset")
    ingest.add_argument("--columns", help="JSON filename under the intake root mapping field to header")
    ingest.add_argument("--max-bytes", default=8_388_608, type=int)
    ingest.add_argument("--max-records", default=10_000, type=int)
    ingest.add_argument("--max-record-bytes", default=32_768, type=int)
    ingest.add_argument("filename")
    recover = sub.add_parser("recover")
    recover.add_argument("batch_id")
    batch = sub.add_parser("batch")
    batch.add_argument("batch_id")
    batch.add_argument("--after", default=0, type=int)
    batch.add_argument("--limit", default=100, type=int)
    sub.add_parser("verify")
    run = sub.add_parser("investigate")
    run.add_argument("--dataset", required=True)
    run.add_argument("--case", required=True)
    run.add_argument("--host", required=True)
    run.add_argument("--objective", required=True)
    run.add_argument("--focus", required=True, help="event type supporting a narrowly defined observation")
    run.add_argument("--opposition", action="append", default=[])
    for role in ("research", "analysis", "verification"):
        run.add_argument(f"--{role}", action="append", required=True, help="registered source for this role")
    run.add_argument("--provider", choices=("ollama", "mock"))


def _manifest(root, filename):
    try:
        return parse_json(read_authorized(root, filename, 65_536).decode("utf-8"), 12)
    except UnicodeError:
        raise IngestionError("INVALID_ENCODING") from None


def dispatch(args):
    from gamis.audit.ledger import SQLiteAuditLedger
    from gamis.ingestion.investigation import investigate
    from gamis.llm.provider import LLMConfiguration
    from gamis.runtime import LocalRuntime, with_provider

    command, home = args.dataset_command, args.state_dir
    try:
        if command == "verify":
            with closing(Intake(home, read_only=True)) as repo, closing(SQLiteAuditLedger.open_read_only(home / "audit.db")) as ledger:
                outcome = repo.verify(ledger.iter_events())
                outcome["ledger_status"] = ledger.verify_chain().status.value
                if outcome["ledger_status"] != "VERIFIED":
                    outcome["status"] = "FAILED"
        elif command == "batch":
            with closing(Intake(home, read_only=True)) as repo:
                outcome = {**repo.batch(args.batch_id), "rows": repo.dispositions(args.batch_id, args.after, args.limit)}
        else:
            config = (with_provider(LLMConfiguration.from_environment(), args.provider) if command == "investigate"
                      else LLMConfiguration(provider="mock"))
            with LocalRuntime(home, configuration=config, enable_intake=True) as runtime:
                repo = runtime.intake
                if command == "register-source":
                    spec = SourceRegistration.model_validate(_manifest(args.root, args.manifest))
                    repo.register_source(spec)
                    outcome = {"status": "REGISTERED", "dataset_id": spec.dataset_id, "source_id": spec.source_id}
                elif command == "register-verifier":
                    verifier = VerifierRegistration.model_validate(_manifest(args.root, args.manifest))
                    repo.register_verifier(verifier)
                    outcome = {"status": "REGISTERED", "verifier_id": verifier.verifier_id}
                elif command == "import-receipt":
                    receipt = AcquisitionReceipt.model_validate(_manifest(args.root, args.manifest))
                    repo.add_receipt(receipt, args.case)
                    outcome = {"status": "VERIFIED_BINDING", "receipt_id": receipt.receipt_id}
                elif command == "import":
                    options = ImportOptions(format=args.format, encoding=args.encoding, assumed_offset=args.offset,
                        max_bytes=args.max_bytes, max_records=args.max_records, max_record_bytes=args.max_record_bytes,
                        columns={} if args.columns is None else _manifest(args.root, args.columns))
                    outcome = repo.import_file(args.dataset, args.source, args.root, args.filename, options)
                elif command == "recover":
                    outcome = repo.complete(args.batch_id)
                else:
                    outcome = investigate(runtime, dataset=args.dataset, case_id=args.case, host=args.host,
                        sources={"evidence-reader": args.research, "intel-analyst": args.analysis, "responder": args.verification},
                        objective=args.objective, focused_event=args.focus, opposition=tuple(args.opposition))
        print(json.dumps(outcome, indent=2))
        if command == "investigate":
            return 0 if outcome["audit_verified"] and outcome["report"]["status"] == "complete" else 2
        return 2 if outcome.get("status") in {"FAILED", "PENDING"} else 0
    except IngestionError as exc:
        print(json.dumps({"status": "FAILED", "code": str(exc)}), file=sys.stderr)
    except (ValidationError, ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
        # Avoid raw input values, credentials, and filesystem paths in error output.
        print(json.dumps({"status": "FAILED", "code": type(exc).__name__}), file=sys.stderr)
    return 2
