"""Dataset intake repository in the existing evidence SQLite database."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import threading
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from gamis.evidence.sanitize import redact_text
from gamis.security.canonical import canonicalize
from gamis.security.digest import canonical_digest
from gamis.security.keys import b64url_decode, verify_ed25519
from gamis.storage.sqlite import append_only_triggers, connect, immediate_transaction

from .models import AcquisitionReceipt, Event, ImportOptions, IngestionError, SourceRegistration, VerifierRegistration
from .parsers import normalize, read_authorized, rows


def now_utc():
    return datetime.now(timezone.utc)


def json_text(value):
    return canonicalize(value).decode("utf-8")


def private_state(path: Path, *, create: bool = True) -> Path:
    path = path.expanduser().absolute()
    if create:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    status = path.lstat()
    if not hasattr(os, "getuid") or not stat.S_ISDIR(status.st_mode) or status.st_uid != os.getuid() or status.st_mode & 0o077:
        raise IngestionError("PRIVATE_OPERATOR_STATE_REQUIRED")
    return path


def contains_datasets(path: Path) -> bool:
    if not path.is_file():
        return False
    with closing(connect(path, read_only=True)) as db:
        return db.execute("SELECT 1 FROM sqlite_master WHERE name='intake_sources' AND type='table'").fetchone() is not None


_SCHEMA = """
    CREATE TABLE IF NOT EXISTS intake_origins (
        dataset_id TEXT NOT NULL, acquisition_id TEXT NOT NULL, origin_digest TEXT NOT NULL,
        PRIMARY KEY(dataset_id,acquisition_id));
    CREATE TABLE IF NOT EXISTS intake_sources (
        dataset_id TEXT NOT NULL, source_id TEXT NOT NULL, registration TEXT NOT NULL,
        PRIMARY KEY(dataset_id,source_id));
    CREATE TABLE IF NOT EXISTS intake_verifiers (
        verifier_id TEXT PRIMARY KEY, registration TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS intake_documents (
        digest TEXT PRIMARY KEY, content BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS intake_batches (
        batch_id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, source_id TEXT NOT NULL,
        document_digest TEXT REFERENCES intake_documents(digest), options TEXT NOT NULL,
        created_at TEXT NOT NULL, status TEXT NOT NULL, total INTEGER NOT NULL DEFAULT 0,
        accepted INTEGER NOT NULL DEFAULT 0, duplicates INTEGER NOT NULL DEFAULT 0,
        rejected INTEGER NOT NULL DEFAULT 0, document_error TEXT, disposition_digest TEXT,
        FOREIGN KEY(dataset_id,source_id) REFERENCES intake_sources(dataset_id,source_id));
    CREATE TABLE IF NOT EXISTS intake_events (
        event_id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, acquisition_id TEXT NOT NULL,
        record_id TEXT NOT NULL, host TEXT NOT NULL, ts TEXT NOT NULL,
        payload TEXT NOT NULL, payload_digest TEXT NOT NULL,
        UNIQUE(dataset_id,acquisition_id,record_id));
    CREATE TABLE IF NOT EXISTS intake_rows (
        batch_id TEXT NOT NULL REFERENCES intake_batches(batch_id), ordinal INTEGER NOT NULL, reference TEXT NOT NULL,
        disposition TEXT NOT NULL CHECK(disposition IN ('ACCEPTED','DUPLICATE','REJECTED')),
        reason TEXT, event_id TEXT REFERENCES intake_events(event_id), PRIMARY KEY(batch_id,ordinal));
    CREATE TABLE IF NOT EXISTS intake_views (
        dataset_id TEXT NOT NULL, source_id TEXT NOT NULL, event_id TEXT NOT NULL REFERENCES intake_events(event_id),
        PRIMARY KEY(dataset_id,source_id,event_id));
    CREATE TABLE IF NOT EXISTS intake_receipts (
        receipt_id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES intake_events(event_id),
        case_id TEXT NOT NULL, signed_receipt TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS intake_receipts_by_event ON intake_receipts(event_id,case_id);
    CREATE TABLE IF NOT EXISTS intake_decisions (
        mission_id TEXT PRIMARY KEY, decision TEXT NOT NULL, digest TEXT NOT NULL);
""" + "".join(append_only_triggers(name) for name in (
    "intake_origins", "intake_sources", "intake_verifiers", "intake_documents", "intake_events", "intake_rows",
    "intake_views", "intake_receipts", "intake_decisions"))


class Intake:
    def __init__(self, state: Path, *, on_record=None, read_only=False, clock=now_utc):
        self.state = private_state(state, create=not read_only)
        self._db = connect(self.state / "evidence.db", read_only=read_only)
        self._lock = threading.RLock()
        self._record = on_record or (lambda *_args: None)
        self._clock = clock
        if not read_only:
            self._db.executescript(_SCHEMA)

    def close(self):
        self._db.close()

    def source(self, dataset: str, source: str) -> SourceRegistration:
        with self._lock:
            entry = self._db.execute("SELECT registration FROM intake_sources WHERE dataset_id=? AND source_id=?",
                                     (dataset, source)).fetchone()
        if entry is None:
            raise IngestionError("SOURCE_NOT_REGISTERED")
        spec = SourceRegistration.model_validate_json(entry[0])
        with self._lock:
            origin = self._db.execute("SELECT origin_digest FROM intake_origins WHERE dataset_id=? AND acquisition_id=?",
                                      (dataset, spec.acquisition_id)).fetchone()
        if (spec.dataset_id, spec.source_id) != (dataset, source) or origin is None or origin[0] != self._origin_digest(spec):
            raise IngestionError("SOURCE_INTEGRITY_MISMATCH")
        return spec

    @staticmethod
    def _origin_digest(spec: SourceRegistration) -> str:
        return canonical_digest(spec.model_dump(mode="json", include={"family_id", "collector_id", "origin", "license",
                                                                    "requires_witness"}))

    def register_source(self, spec: SourceRegistration) -> None:
        if spec.dataset_id == "synthetic-seeds":
            raise IngestionError("RESERVED_DATASET")
        payload = spec.model_dump(mode="json")
        origin = self._origin_digest(spec)
        with self._lock, immediate_transaction(self._db):
            self._db.execute("INSERT OR IGNORE INTO intake_origins VALUES (?,?,?)", (spec.dataset_id, spec.acquisition_id, origin))
            current, = self._db.execute("SELECT origin_digest FROM intake_origins WHERE dataset_id=? AND acquisition_id=?",
                                       (spec.dataset_id, spec.acquisition_id)).fetchone()
            if current != origin:
                raise IngestionError("ACQUISITION_REGISTRATION_CONFLICT")
            old = self._db.execute("SELECT registration FROM intake_sources WHERE dataset_id=? AND source_id=?",
                                   (spec.dataset_id, spec.source_id)).fetchone()
            if old is not None:
                if old[0] != json_text(payload):
                    raise IngestionError("SOURCE_REGISTRATION_CONFLICT")
                return
            self._db.execute("INSERT INTO intake_sources VALUES (?,?,?)", (spec.dataset_id, spec.source_id, json_text(payload)))
            self._record("SOURCE_REGISTERED", spec.dataset_id, spec.source_id, canonical_digest(payload))

    def register_verifier(self, spec: VerifierRegistration) -> None:
        try:
            b64url_decode(spec.public_key)
        except ValueError:
            raise IngestionError("INVALID_VERIFIER_KEY") from None
        payload = spec.model_dump(mode="json")
        with self._lock, immediate_transaction(self._db):
            if self._db.execute("INSERT OR IGNORE INTO intake_verifiers VALUES (?,?)",
                                (spec.verifier_id, json_text(payload))).rowcount:
                self._record("VERIFIER_REGISTERED", "intake", spec.verifier_id, canonical_digest(payload))
            elif self._db.execute("SELECT registration FROM intake_verifiers WHERE verifier_id=?",
                                  (spec.verifier_id,)).fetchone()[0] != json_text(payload):
                raise IngestionError("VERIFIER_REGISTRATION_CONFLICT")

    def import_file(self, dataset: str, source: str, root: Path, filename: str, options: ImportOptions) -> dict:
        self.source(dataset, source)
        try:
            data = read_authorized(root, filename, options.max_bytes)
        except IngestionError as exc:
            batch = self._begin(dataset, source, None, options)
            return self._failure(batch, str(exc))
        return self.import_content(dataset, source, data, options)

    def import_content(self, dataset: str, source: str, content: bytes, options: ImportOptions) -> dict:
        """Admit bytes from an already authorized transport through the normal import transaction."""
        self.source(dataset, source)
        return self.complete(self._begin(dataset, source, content, options))

    def catalog(self) -> list[dict]:
        with self._lock:
            sources = self._db.execute("SELECT dataset_id,source_id FROM intake_sources ORDER BY dataset_id,source_id").fetchall()
            result = []
            for dataset, source in sources:
                spec = self.source(dataset, source)
                values = self._db.execute("SELECT DISTINCT e.host FROM intake_views v JOIN intake_events e USING(event_id) "
                    "WHERE v.dataset_id=? AND v.source_id=? AND e.dataset_id=v.dataset_id ORDER BY e.host LIMIT 100",
                    (dataset, source)).fetchall()
                result.append({"dataset_id": dataset, "source_id": source, "family_id": spec.family_id,
                    "acquisition_id": spec.acquisition_id, "requires_witness": spec.requires_witness,
                    "hosts": [value[0] for value in values]})
            return result

    def decision(self, mission_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT decision,digest FROM intake_decisions WHERE mission_id=?", (mission_id,)).fetchone()
        if row is None:
            return None
        decision = json.loads(row[0])
        if decision.get("mission_id") != mission_id or canonical_digest(decision) != row[1]:
            raise IngestionError("DECISION_INTEGRITY_MISMATCH")
        return decision

    def _begin(self, dataset, source, content, options):
        identity = f"IMP-{uuid.uuid4().hex}"
        digest = None if content is None else hashlib.sha256(content).hexdigest()
        if content is not None and len(content) > options.max_bytes:
            raise IngestionError("INPUT_TOO_LARGE")
        try:
            with self._lock, immediate_transaction(self._db):
                if digest is not None:
                    self._db.execute("INSERT OR IGNORE INTO intake_documents VALUES (?,?)", (digest, content))
                self._db.execute("INSERT INTO intake_batches(batch_id,dataset_id,source_id,document_digest,options,created_at,status) "
                                 "VALUES (?,?,?,?,?,?,'PENDING')",
                                 (identity, dataset, source, digest, options.model_dump_json(), self._clock().isoformat()))
        except sqlite3.Error:
            raise IngestionError("IMPORT_STORAGE_UNAVAILABLE") from None
        return identity

    def _batch(self, identity):
        result = self._db.execute("SELECT * FROM intake_batches WHERE batch_id=?", (identity,)).fetchone()
        if result is None:
            raise IngestionError("BATCH_NOT_FOUND")
        return dict(result)

    def batch(self, identity):
        with self._lock:
            return self._batch(identity)

    def _failure(self, identity, reason):
        with self._lock, immediate_transaction(self._db):
            batch = self._batch(identity)
            if batch["status"] == "PENDING":
                self._db.execute("UPDATE intake_batches SET status='FAILED', document_error=? WHERE batch_id=?",
                                 (reason, identity))
                failed = self._batch(identity)
                self._record("IMPORT_FAILED", batch["dataset_id"], identity, canonical_digest(failed))
                return failed
            return batch

    def complete(self, identity: str) -> dict:
        """Idempotently finish a durable pending import. SQLite rolls back interrupted row writes."""
        with self._lock:
            try:
                with immediate_transaction(self._db):
                    batch = self._batch(identity)
                    if batch["status"] != "PENDING":
                        return batch
                    spec = self.source(batch["dataset_id"], batch["source_id"])
                    options = ImportOptions.model_validate_json(batch["options"])
                    content = self.document(batch["document_digest"])
                    counts = {"ACCEPTED": 0, "DUPLICATE": 0, "REJECTED": 0}
                    dispositions = hashlib.sha256()
                    for ordinal, parsed in enumerate(rows(content, options), 1):
                        status, reason, event_id = self._import_row(batch, spec, options, parsed)
                        row = (identity, ordinal, parsed.reference, status, reason, event_id)
                        self._db.execute("INSERT INTO intake_rows VALUES (?,?,?,?,?,?)", row)
                        dispositions.update(canonicalize(list(row)) + b"\n")
                        counts[status] += 1
                    self._db.execute("UPDATE intake_batches SET status='COMPLETED',total=?,accepted=?,duplicates=?,"
                                     "rejected=?,disposition_digest=? WHERE batch_id=?",
                                     (sum(counts.values()), counts["ACCEPTED"], counts["DUPLICATE"], counts["REJECTED"],
                                      dispositions.hexdigest(), identity))
                    completed = self._batch(identity)
                    self._record("IMPORT_COMPLETED", spec.dataset_id, identity, canonical_digest(completed))
                    return completed
            except IngestionError as exc:
                return self._failure(identity, str(exc))
            except sqlite3.Error:
                raise IngestionError(f"IMPORT_STORAGE_UNAVAILABLE ({identity})") from None

    def _import_row(self, batch, source, options, row):
        if row.reason is not None:
            return "REJECTED", row.reason, None
        try:
            raw, timestamp, offset, severity = normalize(row.value, options)
            stored_observation = {"timestamp": timestamp, "host": raw.host, "service": raw.service,
                                  "event_type": raw.event_type, "severity": severity, "message": raw.message,
                                  "attributes": raw.model_dump(mode="json")["attributes"]}
            digest = canonical_digest(stored_observation)
        except IngestionError as exc:
            return "REJECTED", str(exc), None
        except (ValueError, TypeError, UnicodeError):
            return "REJECTED", "UNREPRESENTABLE_VALUE", None
        record_id = raw.record_id or ("REC-" + canonical_digest([batch["document_digest"], row.reference]))
        identity = "EVT-" + canonical_digest([source.dataset_id, source.acquisition_id, record_id])
        existing = self._db.execute("SELECT * FROM intake_events WHERE event_id=?", (identity,)).fetchone()
        if existing is None:
            event = Event(event_id=identity, dataset_id=source.dataset_id, batch_id=batch["batch_id"],
                source_id=source.source_id, acquisition_id=source.acquisition_id, family_id=source.family_id,
                collector_id=source.collector_id, record_id=record_id, original_ref=row.reference,
                original_timestamp=raw.timestamp, timestamp_offset=offset, ingested_at=self._clock(),
                document_digest=batch["document_digest"], content_digest=digest, **stored_observation)
            data = event.model_dump(mode="json")
            self._db.execute("INSERT INTO intake_events VALUES (?,?,?,?,?,?,?,?)", (identity, event.dataset_id,
                event.acquisition_id, event.record_id, event.host, timestamp, json_text(data), canonical_digest(data)))
            status = "ACCEPTED"
        elif self._verified_event(existing).content_digest == digest:
            status = "DUPLICATE"
        else:
            return "REJECTED", "RECORD_ID_CONFLICT", None
        self._db.execute("INSERT OR IGNORE INTO intake_views VALUES (?,?,?)", (source.dataset_id, source.source_id, identity))
        return status, None, identity

    def document(self, digest: str) -> bytes:
        with self._lock:
            row = self._db.execute("SELECT content FROM intake_documents WHERE digest=?", (digest,)).fetchone()
        if row is None or hashlib.sha256(row[0]).hexdigest() != digest:
            raise IngestionError("DOCUMENT_INTEGRITY_MISMATCH")
        return row[0]

    def _verified_event(self, row) -> Event:
        event = Event.model_validate_json(row["payload"])
        payload = event.model_dump(mode="json")
        identity = "EVT-" + canonical_digest([event.dataset_id, event.acquisition_id, event.record_id])
        if (canonical_digest(payload) != row["payload_digest"] or identity != event.event_id
                or canonical_digest(event.observation()) != event.content_digest
                or (event.event_id, event.dataset_id, event.acquisition_id, event.record_id, event.host, payload["timestamp"]) != (
                    row["event_id"], row["dataset_id"], row["acquisition_id"], row["record_id"], row["host"], row["ts"])):
            raise IngestionError("EVENT_INTEGRITY_MISMATCH")
        return event

    def event(self, event_id: str) -> Event:
        with self._lock:
            row = self._db.execute("SELECT * FROM intake_events WHERE event_id=?", (event_id,)).fetchone()
        if row is None:
            raise IngestionError("EVENT_NOT_FOUND")
        return self._verified_event(row)

    def project(self, event: Event, source_id: str) -> dict:
        spec = self.source(event.dataset_id, source_id)
        if (spec.acquisition_id, spec.collector_id, spec.family_id) != (event.acquisition_id, event.collector_id, event.family_id):
            raise IngestionError("EVENT_ORIGIN_MISMATCH")
        return {"id": event.event_id, "dataset_id": event.dataset_id, "source": source_id,
                "original_source": event.source_id, "family_id": event.family_id,
                "acquisition_id": event.acquisition_id, "host": event.host, "service": event.service,
                "timestamp": event.model_dump(mode="json")["timestamp"], "event_type": event.event_type,
                "severity": event.severity, "message": redact_text(event.message, minimize_ip=True), "document_digest": event.document_digest,
                "original_ref": event.original_ref, "content_digest": event.content_digest}

    def search(self, dataset: str, source: str, host: str, limit: int) -> dict:
        self.source(dataset, source)
        if not 1 <= limit <= 5:
            raise IngestionError("DATASET_READ_LIMIT")
        with self._lock:
            selected = self._db.execute("SELECT e.* FROM intake_views v JOIN intake_events e USING(event_id) "
                "WHERE v.dataset_id=? AND v.source_id=? AND e.dataset_id=v.dataset_id AND e.host=? ORDER BY e.ts,e.event_id LIMIT ?",
                (dataset, source, host, limit + 1)).fetchall()
            events = [self._verified_event(row) for row in selected[:limit]]
        for digest in {event.document_digest for event in events}:
            self.document(digest)
        return {"results": [self.project(event, source) for event in events], "truncated": len(selected) > limit}

    def _validate_receipt(self, receipt: AcquisitionReceipt, event: Event) -> None:
        with self._lock:
            row = self._db.execute("SELECT registration FROM intake_verifiers WHERE verifier_id=?", (receipt.verifier_id,)).fetchone()
        if not row:
            raise IngestionError("UNTRUSTED_ACQUISITION_VERIFIER")
        verifier = VerifierRegistration.model_validate_json(row[0])
        if (verifier.verifier_id != receipt.verifier_id or verifier.family_id == event.family_id
                or receipt.verifier_id == receipt.collector_id):
            raise IngestionError("WITNESS_NOT_INDEPENDENT")
        if not verify_ed25519(b64url_decode(verifier.public_key), b64url_decode(receipt.signature), receipt.signing_bytes()):
            raise IngestionError("INVALID_ACQUISITION_SIGNATURE")
        if (receipt.dataset_id, receipt.source_id, receipt.event_id, receipt.acquisition_id, receipt.collector_id,
                receipt.content_digest) != (event.dataset_id, event.source_id, event.event_id, event.acquisition_id,
                                              event.collector_id, event.content_digest):
            raise IngestionError("ACQUISITION_BINDING_MISMATCH")
        # Trusted capture timestamps predate this import. A new ingest clock cannot stand in for a witness.
        if not (receipt.started_at <= receipt.ended_at <= receipt.issued_at < event.ingested_at
                and event.timestamp <= receipt.ended_at):
            raise IngestionError("ACQUISITION_WINDOW_INVALID")

    def add_receipt(self, receipt: AcquisitionReceipt, case_id: str) -> None:
        if receipt.case_id != case_id:
            raise IngestionError("ACQUISITION_CASE_MISMATCH")
        event = self.event(receipt.event_id)
        self._validate_receipt(receipt, event)
        payload = receipt.model_dump(mode="json")
        with self._lock, immediate_transaction(self._db):
            if self._db.execute("INSERT OR IGNORE INTO intake_receipts VALUES (?,?,?,?)",
                                (receipt.receipt_id, event.event_id, case_id, json_text(payload))).rowcount:
                self._record("ACQUISITION_RECEIPT_IMPORTED", event.dataset_id, receipt.receipt_id, canonical_digest(payload))
            elif self._db.execute("SELECT signed_receipt FROM intake_receipts WHERE receipt_id=?",
                                  (receipt.receipt_id,)).fetchone()[0] != json_text(payload):
                raise IngestionError("ACQUISITION_RECEIPT_CONFLICT")

    def receipts(self, event: Event, case_id: str, mission_id: str) -> tuple[AcquisitionReceipt, ...]:
        with self._lock:
            candidates = self._db.execute("SELECT signed_receipt FROM intake_receipts WHERE event_id=? AND case_id=? "
                                          "ORDER BY receipt_id", (event.event_id, case_id)).fetchall()
        matching = []
        for row in candidates:
            receipt = AcquisitionReceipt.model_validate_json(row[0])
            self._validate_receipt(receipt, event)
            if receipt.case_id != case_id:
                raise IngestionError("ACQUISITION_CASE_MISMATCH")
            if receipt.mission_id in (None, mission_id):
                matching.append(receipt)
        return tuple(matching)

    def save_decision(self, dataset, mission_id, decision):
        digest = canonical_digest(decision)
        with self._lock, immediate_transaction(self._db):
            self._db.execute("INSERT INTO intake_decisions VALUES (?,?,?)", (mission_id, json_text(decision), digest))
            self._record("DATASET_INVESTIGATION_EVALUATED", dataset, mission_id, digest)
        return digest

    def verify(self, audit_events=None) -> dict:
        """Reconcile original bytes, row accounting, normalized objects and the optional audit mirror."""
        expected = set()
        failures = []
        with self._lock:
            if self._db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or self._db.execute("PRAGMA foreign_key_check").fetchone():
                failures.append({"code": "SQLITE_INTEGRITY_CHECK_FAILED", "subject": "evidence.db"})
            for row in self._db.execute("SELECT * FROM intake_batches ORDER BY batch_id"):
                batch = dict(row)
                identity = batch["batch_id"]
                try:
                    if batch["document_digest"]:
                        self.document(batch["document_digest"])
                    dispositions = hashlib.sha256()
                    counts = {"ACCEPTED": 0, "DUPLICATE": 0, "REJECTED": 0}
                    for ordinal, part in enumerate(self._db.execute("SELECT * FROM intake_rows WHERE batch_id=? "
                                                               "ORDER BY ordinal", (identity,)), 1):
                        if ordinal != part["ordinal"] or (part["event_id"] is None) != (part["disposition"] == "REJECTED"):
                            raise IngestionError("DISPOSITION_LINK_MISMATCH")
                        dispositions.update(canonicalize(list(part)) + b"\n")
                        counts[part["disposition"]] += 1
                    measured = (sum(counts.values()), counts["ACCEPTED"], counts["DUPLICATE"], counts["REJECTED"])
                    actual = tuple(batch[field] for field in ("total", "accepted", "duplicates", "rejected"))
                    if actual != measured or (batch["status"] == "COMPLETED" and
                                             batch["disposition_digest"] != dispositions.hexdigest()):
                        raise IngestionError("DISPOSITION_COUNT_OR_DIGEST_MISMATCH")
                    if batch["status"] == "PENDING":
                        failures.append({"code": "IMPORT_PENDING", "subject": identity})
                    else:
                        expected.add(("IMPORT_" + batch["status"], batch["dataset_id"], identity, canonical_digest(batch)))
                except (IngestionError, ValueError, TypeError, KeyError) as exc:
                    failures.append({"code": str(exc) if isinstance(exc, IngestionError) else "INVALID_BATCH", "subject": identity})
            for row in self._db.execute("SELECT * FROM intake_events ORDER BY event_id"):
                try:
                    event = self._verified_event(row)
                    self.project(event, event.source_id)
                    origin = self._db.execute("SELECT 1 FROM intake_rows WHERE batch_id=? AND reference=? AND event_id=? "
                        "AND disposition='ACCEPTED'", (event.batch_id, event.original_ref, event.event_id)).fetchone()
                    batch = self._batch(event.batch_id)
                    if not origin or batch["document_digest"] != event.document_digest:
                        raise IngestionError("EVENT_ORIGINAL_LINK_MISMATCH")
                except (IngestionError, ValueError, TypeError):
                    failures.append({"code": "EVENT_INTEGRITY_MISMATCH", "subject": row["event_id"]})
            for row in self._db.execute("SELECT * FROM intake_receipts"):
                try:
                    receipt = AcquisitionReceipt.model_validate_json(row["signed_receipt"])
                    event = self.event(receipt.event_id)
                    self._validate_receipt(receipt, event)
                    if (receipt.receipt_id, receipt.event_id, receipt.case_id) != (row["receipt_id"], row["event_id"], row["case_id"]):
                        raise IngestionError("ACQUISITION_STORAGE_MISMATCH")
                    expected.add(("ACQUISITION_RECEIPT_IMPORTED", event.dataset_id, receipt.receipt_id,
                                  canonical_digest(receipt.model_dump(mode="json"))))
                except (IngestionError, ValueError, TypeError):
                    failures.append({"code": "ACQUISITION_INTEGRITY_MISMATCH", "subject": row["receipt_id"]})
            for row in self._db.execute("SELECT * FROM intake_decisions"):
                try:
                    decision = json.loads(row["decision"])
                    digest = canonical_digest(decision)
                    if digest != row["digest"] or decision["mission_id"] != row["mission_id"]:
                        raise IngestionError("DECISION_INTEGRITY_MISMATCH")
                    expected.add(("DATASET_INVESTIGATION_EVALUATED", decision["dataset_id"], row["mission_id"], digest))
                except (IngestionError, ValueError, TypeError, KeyError):
                    failures.append({"code": "DECISION_INTEGRITY_MISMATCH", "subject": row["mission_id"]})
            for table, verb, subject in (("intake_sources", "SOURCE_REGISTERED", "source_id"),
                                         ("intake_verifiers", "VERIFIER_REGISTERED", "verifier_id")):
                for row in self._db.execute(f"SELECT * FROM {table}"):
                    try:
                        stored = (self.source(row["dataset_id"], row["source_id"]) if table == "intake_sources" else
                                  VerifierRegistration.model_validate_json(row["registration"]))
                        payload = stored.model_dump(mode="json")
                        if payload[subject] != row[subject]:
                            raise IngestionError("REGISTRATION_INDEX_MISMATCH")
                        expected.add((verb, payload.get("dataset_id", "intake"), row[subject], canonical_digest(payload)))
                    except (IngestionError, ValueError, TypeError):
                        failures.append({"code": "REGISTRATION_INTEGRITY_MISMATCH", "subject": row[subject]})
            counts = {table: self._db.execute(f"SELECT count(*) FROM intake_{table}").fetchone()[0]
                      for table in ("sources", "documents", "batches", "events", "receipts", "decisions")}
        if audit_events is not None:
            found = {(data["operation"], data["dataset_id"], data["subject_id"], data["digest"])
                     for event in audit_events if event.event_type.value == "DATASET_INTAKE_RECORDED"
                     for data in (event.event_payload,)}
            if expected != found:
                failures.append({"code": "INTAKE_AUDIT_MISMATCH", "subject": "intake"})
        return {"status": "FAILED" if failures else "PASSED", "counts": counts, "failures": failures}

    def dispositions(self, identity: str, after: int, limit: int) -> list[dict]:
        if after < 0 or not 1 <= limit <= 1000:
            raise IngestionError("INVALID_DISPOSITION_PAGE")
        with self._lock:
            self._batch(identity)
            return [dict(row) for row in self._db.execute("SELECT * FROM intake_rows WHERE batch_id=? AND ordinal>? "
                                                         "ORDER BY ordinal LIMIT ?", (identity, after, limit))]
