"""Read-only cross-check of governed case decisions against the independent audit ledger."""
from __future__ import annotations

import json
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Iterable

from gamis.audit.events import AuditEvent, AuditEventType
from gamis.gateway.human import ApprovalState, TRANSITIONS, record_from_row
from gamis.schemas.tools import ToolReceipt
from gamis.security.digest import canonical_digest
from gamis.security.keys import TrustStore
from gamis.security.signing import SignatureVerificationError, verify_object
from gamis.storage.sqlite import connect


def revalidate_case_evidence(db, mission_id: str, case_id: str, decision: dict, now: datetime,
                             trust: TrustStore, records: list[dict], historical: tuple) -> None:
    """Re-evaluate the same signed inputs while the action sink holds its write transaction."""
    from gamis.aggregation.cases import CASES
    from gamis.aggregation.case_evidence import evaluate_case

    case = CASES[case_id]
    inputs = db.execute("SELECT case_inputs.*,receipt_json,result_json FROM case_inputs "
                        "JOIN gateway_receipts USING(receipt_id) WHERE mission_id=? AND case_id=?",
                        (mission_id, case_id)).fetchall()
    if set(decision["receipt_ids"]) != {row["receipt_id"] for row in inputs}:
        raise ValueError("case decision is missing one or more current signed inputs")
    observations, completed = [], set()
    for row in inputs:
        receipt = ToolReceipt.model_validate_json(row["receipt_json"])
        result = json.loads(row["result_json"])
        try:
            verify_object(receipt, trust, now=now)
        except SignatureVerificationError as exc:
            raise ValueError("case receipt is not trusted") from exc
        if (receipt.receipt_id != row["receipt_id"] or receipt.mission_id != mission_id
                or receipt.tool_id != "log_search" or receipt.operation_id != "search"
                or receipt.execution_status.value != "SUCCEEDED" or receipt.result_digest != canonical_digest(result)
                or any(record["source"] != row["source"] for record in result["results"])):
            raise ValueError("case input no longer matches its signed receipt")
        observations.extend(result["results"])
        if result.get("truncated") is False:
            completed.add(row["source"])
    current = evaluate_case(case_id=case_id, mission_id=mission_id, host=case.host, subject=case.subject,
        claim_type=case.claim_type, read_records=observations, fixture_records=records, completed_sources=completed,
        premise_sources=case.premise_sources, historical=historical)
    if (not current.gating["eligible"] or canonical_digest(current.gating) != canonical_digest(decision["gating"])
            or canonical_digest(current.evidence.model_dump(mode="json")) != canonical_digest(decision["input"])):
        raise ValueError("current evidence no longer establishes the recorded decision")


def verify_case_history(path: Path, events: Iterable[AuditEvent], trust: TrustStore,
                        now: datetime) -> dict:
    audit, approvals = {}, Counter()
    for event in events:
        if event.event_type is AuditEventType.CASE_EVIDENCE_EVALUATED:
            audit[event.event_hash] = event
        elif event.event_type is AuditEventType.APPROVAL_STATE_CHANGED:
            payload = event.event_payload
            approvals[(payload["approval_id"], payload["state"], payload["operator_id"],
                       payload["binding_digest"], datetime.fromisoformat(payload["changed_at"]),
                       event.mission_id, event.assignment_id, event.worker_id)] += 1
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

        approval_tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                           "AND name IN ('case_approvals','approval_history')")}
        approval_schema_present = len(approval_tables) == 2
        if not approval_schema_present and (approval_tables or approvals):
            failures.append({"code": "APPROVAL_SCHEMA_MISSING", "subject": "case-approvals"})
        approval_records = _verify_approval_history(db, approvals, failures) if approval_schema_present else {}
        used_approvals = set()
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
                if row["action"] == "isolate" and (approval_schema_present or approvals or "approval_id" in result):
                    approval_id = result["approval_id"]
                    approval = approval_records[approval_id]
                    binding = approval.binding
                    valid = (valid and approval.state is ApprovalState.CONSUMED and approval_id not in used_approvals
                             and binding.mission_id == row["mission_id"] and binding.case_id == row["case_id"]
                             and binding.assignment_id == receipt.assignment_id and binding.worker_id == receipt.worker_id
                             and binding.operation_id == row["operation_id"] and binding.decision_ref == result["justification_ref"]
                             and binding.arguments_digest == row["arguments_digest"]
                             and binding.evidence_revision == decision["evidence_revision"]
                             and binding.case_version == row["version_before"]
                             and approval.approved_by == result["approved_by"]
                             and binding.issued_at <= approval.updated_at < binding.expires_at)
                    if valid:
                        used_approvals.add(approval_id)
            except (SignatureVerificationError, ValueError, TypeError, KeyError):
                valid = False
            if not valid:
                failures.append({"code": "CASE_EFFECT_INVALID", "subject": row["operation_id"]})
        for approval_id, record in approval_records.items():
            if record.state is ApprovalState.CONSUMED and approval_id not in used_approvals:
                failures.append({"code": "APPROVAL_EFFECT_MISSING", "subject": approval_id})
    return {"status": "FAILED" if failures else "PASSED", "decisions": len(decisions), "inputs": len(inputs),
            "effects": len(effects), "failures": failures}



def _verify_approval_history(db, audit: Counter, failures: list) -> dict:
    records = {}
    transitions = {state: allowed for allowed, state in TRANSITIONS.values()}
    transitions[ApprovalState.PENDING] = {None}
    transitions[ApprovalState.EXPIRED] = {ApprovalState.PENDING, ApprovalState.APPROVED}
    transitions[ApprovalState.CONSUMED] = {ApprovalState.APPROVED}
    known = Counter()
    for row in db.execute("SELECT * FROM case_approvals"):
        approval_id = row["approval_id"]
        try:
            record = record_from_row(row)
            binding = record.binding
            previous, previous_time, approved_by = None, binding.issued_at, None
            valid = (approval_id == binding.approval_id and row["assignment_id"] == binding.assignment_id
                     and row["operation_id"] == binding.operation_id
                     and binding.arguments_digest == canonical_digest(binding.arguments())
                     and datetime.fromisoformat(row["expires_at"]) == binding.expires_at)
            for event in db.execute("SELECT * FROM approval_history WHERE approval_id=? ORDER BY event_id", (approval_id,)):
                state = ApprovalState(event["state"])
                when = datetime.fromisoformat(event["changed_at"])
                operator = event["operator_id"]
                valid = (valid and previous in transitions[state] and when >= previous_time
                         and event["binding_digest"] == binding.digest())
                if state in {ApprovalState.APPROVED, ApprovalState.REJECTED, ApprovalState.REVOKED}:
                    valid = valid and bool(operator) and when < binding.expires_at
                if state is ApprovalState.APPROVED:
                    approved_by = operator
                if state is ApprovalState.CONSUMED:
                    valid = valid and operator == approved_by and when < binding.expires_at
                if state is ApprovalState.EXPIRED:
                    valid = valid and when >= binding.expires_at and operator is None
                known[(approval_id, state.value, operator, binding.digest(), when, binding.mission_id,
                       binding.assignment_id, binding.worker_id)] += 1
                previous, previous_time = state, when
            valid = (valid and previous == record.state and previous_time == record.updated_at
                     and approved_by == record.approved_by)
            if valid:
                records[approval_id] = record
        except (ValueError, TypeError, KeyError):
            valid = False
        if not valid:
            failures.append({"code": "APPROVAL_HISTORY_INVALID", "subject": approval_id})
    if known != audit:
        failures.append({"code": "APPROVAL_AUDIT_MISMATCH", "subject": "case-approvals"})
    return records
