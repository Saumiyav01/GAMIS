"""Read-only cross-check of governed case decisions against the independent audit ledger."""
from __future__ import annotations

import json
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Iterable

from gamis.audit.events import AuditEvent, AuditEventType
from gamis.schemas.tools import ToolReceipt
from gamis.security.digest import canonical_digest
from gamis.security.keys import TrustStore
from gamis.security.signing import SignatureVerificationError, verify_object
from gamis.storage.sqlite import connect


def verify_case_history(path: Path, events: Iterable[AuditEvent], trust: TrustStore,
                        now: datetime) -> dict:
    audit = {event.event_hash: event for event in events
             if event.event_type is AuditEventType.CASE_EVIDENCE_EVALUATED}
    failures = []
    with closing(connect(path, read_only=True)) as db:
        inputs = db.execute("SELECT case_inputs.*, receipt_json,result_json FROM case_inputs "
                            "JOIN gateway_receipts USING(receipt_id) ORDER BY case_inputs.rowid").fetchall()
        by_receipt = {row["receipt_id"]: row for row in inputs}
        for row in inputs:
            try:
                receipt = ToolReceipt.model_validate_json(row["receipt_json"])
                result = json.loads(row["result_json"])
                verify_object(receipt, trust, now=now)
                valid = (receipt.receipt_id == row["receipt_id"] and receipt.mission_id == row["mission_id"]
                         and receipt.tool_id == "log_search" and receipt.execution_status.value == "SUCCEEDED"
                         and receipt.result_digest == canonical_digest(result)
                         and all(record["source"] == row["source"] for record in result["results"]))
            except (SignatureVerificationError, ValueError, TypeError, KeyError):
                valid = False
            if not valid:
                failures.append({"code": "CASE_INPUT_INVALID", "subject": row["receipt_id"]})
        decisions = db.execute("SELECT case_decisions.*,event_hash FROM case_decisions "
                               "LEFT JOIN case_decision_audit USING(decision_ref)").fetchall()
        confirmed = {}
        for row in decisions:
            ref = row["decision_ref"]
            decision = json.loads(row["decision_json"])
            event = audit.get(row["event_hash"])
            if (ref != "DEC-" + canonical_digest(decision) or event is None
                    or event.mission_id != row["mission_id"] or event.correlation_id != ref
                    or event.event_payload["case_id"] != row["case_id"]
                    or event.event_payload["decision_ref"] != ref
                    or event.event_payload["evidence_revision"] != decision["evidence_revision"]
                    or event.event_payload["case_version"] != decision["case_version"]
                    or event.event_payload["eligible"] != decision["eligible"]
                    or event.event_payload["policy"] != decision["policy_version"]):
                failures.append({"code": "CASE_DECISION_AUDIT_MISMATCH", "subject": ref})
            elif any(receipt_id not in by_receipt
                     or by_receipt[receipt_id]["mission_id"] != row["mission_id"]
                     or by_receipt[receipt_id]["case_id"] != row["case_id"]
                     for receipt_id in decision["receipt_ids"]):
                failures.append({"code": "CASE_DECISION_INPUT_MISMATCH", "subject": ref})
            else:
                confirmed[ref] = decision
        for event in audit.values():
            if event.correlation_id not in confirmed:
                failures.append({"code": "CASE_AUDIT_DECISION_MISSING", "subject": event.correlation_id})

        effects = db.execute(
            "SELECT action_receipts.*,case_effects.action,case_effects.version_before,case_effects.version_after "
            "FROM action_receipts JOIN case_missions USING(mission_id) LEFT JOIN case_effects "
            "ON case_effects.operation_id=action_receipts.operation_id "
            "AND case_effects.case_id=action_receipts.case_id AND case_effects.mission_id=action_receipts.mission_id "
            "WHERE action_receipts.outcome='APPLIED'").fetchall()
        for row in effects:
            try:
                receipt = ToolReceipt.model_validate_json(row["receipt_json"])
                result = json.loads(row["result_json"])
                decision = confirmed[result["justification_ref"]]
                verify_object(receipt, trust, now=now)
                valid = (decision["eligible"] is True and decision["mission_id"] == row["mission_id"]
                         and decision["case_id"] == row["case_id"] and receipt.mission_id == row["mission_id"]
                         and receipt.execution_status.value == "SUCCEEDED"
                         and receipt.result_digest == canonical_digest(result)
                         and row["action"] == result["action"]
                         and row["version_before"] == decision["case_version"] == result["version_before"]
                         and row["version_after"] == result["version_after"])
            except (SignatureVerificationError, ValueError, TypeError, KeyError):
                valid = False
            if not valid:
                failures.append({"code": "CASE_EFFECT_INVALID", "subject": row["operation_id"]})
    return {"status": "FAILED" if failures else "PASSED", "decisions": len(decisions), "inputs": len(inputs),
            "effects": len(effects), "failures": failures}
