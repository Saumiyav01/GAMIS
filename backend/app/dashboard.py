"""Read models and authorized local operations for the investigation dashboard."""
from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
import threading
from dataclasses import asdict
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field, ValidationError
from starlette.concurrency import run_in_threadpool

from gamis.evaluation.traces import audit_entry, budget_usage, scope_value
from gamis.evidence.sanitize import Sanitizer
from gamis.evidence.store import EvidenceIntegrityError
from gamis.ingestion.investigation import prepare_investigation
from gamis.ingestion.models import AcquisitionReceipt, ImportOptions, IngestionError, SourceIdentifier
from gamis.ingestion.parsers import parse_json
from gamis.runtime import ROLE_TO_WORKER
from gamis.schemas.common import Identifier
from gamis.security.signing import SignatureVerificationError, verify_object

from .api import _configuration, _mission, _report_dict, _summary, context
from .schemas import MissionSubmission

router = APIRouter()
_display = Sanitizer(minimize_ip=True, mark_instructions=False)
_import_slot = threading.BoundedSemaphore(1)
_demo_slot = threading.BoundedSemaphore(1)
_DEMOS = ("01_normal", "02_budget", "03_injection", "04_unauthorized", "05_timeout", "06_conflict")
_TERMINAL = {"COMPLETE", "PARTIAL", "FAILED", "CANCELLED", "INTERRUPTED"}
_AUDIT_PAYLOAD = ("operation_id", "permission_class", "approval_id", "state", "change", "stop_reason",
                  "reason", "condition_type", "evidence_id", "decision_ref", "outcome", "result_digest")


class DatasetSubmission(MissionSubmission):
    # Dataset cases are scoped to a local investigation label, not a synthetic fixture identifier.
    case_id: Identifier
    action_policy: Literal["read_only"] = "read_only"
    dataset_id: SourceIdentifier
    host: SourceIdentifier
    sources: dict[Literal["evidence-reader", "intel-analyst", "responder"],
                  Annotated[tuple[SourceIdentifier, ...], Field(min_length=1, max_length=3)]]
    focus: SourceIdentifier
    opposition: Annotated[tuple[SourceIdentifier, ...], Field(max_length=16)] = ()


def _clean(value):
    return _display.sanitize_value(value)[0]


def _verified(runtime, signed) -> str:
    try:
        verify_object(signed, runtime.keys.trust_store, now=runtime.clock())
    except SignatureVerificationError:
        return "FAILED"
    return "VERIFIED"


def _audit_view(event) -> dict:
    payload = event.event_payload
    row = audit_entry(event)
    row.update({name: payload[name] for name in _AUDIT_PAYLOAD if name in payload})
    row["event_id"] = event.event_id
    row["mission_id"] = event.mission_id
    return row


def _tasks(runtime, grant, events):
    now = runtime.clock()
    rows = []
    usage = runtime.gateway_store.call_usage(grant.mission_id)["workers"]
    revoked = {event.assignment_id for event in events if event.event_payload.get("change") == "ASSIGNMENT_REVOKED"}
    for row in runtime.mission_store.tasks(grant.mission_id):
        assignment = row["assignment"]
        detail = None
        if assignment:
            detail = assignment.model_dump(mode="json", exclude={"signature_metadata", "task_description"})
            detail.update(signature_status=_verified(runtime, assignment),
                current=runtime.worker_directory.current(assignment, grant, now),
                revoked=assignment.assignment_id in revoked, expired=assignment.expires_at <= now,
                calls_used=usage.get(assignment.worker_id, 0))
        rows.append({"task_id": row["task_id"], "role": row["worker_role"], "status": row["status"],
                     "stop_reason": row["error"], "assignment": detail,
                     "report": row["report"].model_dump(mode="json") if row["report"] else None})
    return rows


def _evidence(runtime, mission_id, decision):
    evidence = []
    traces = (decision or {}).get("traces", {})
    receipts = {}
    for evidence_id in runtime.evidence.list_evidence_ids(mission_id=mission_id)[:256]:
        try:
            item = runtime.evidence.get_evidence(evidence_id, purpose="dashboard provenance")
        except EvidenceIntegrityError:
            evidence.append({"evidence_id": evidence_id, "integrity": "FAILED"})
            continue
        if item.receipt_id and item.receipt_id not in receipts:
            receipt = runtime.evidence.get_receipt(item.receipt_id)
            receipts[item.receipt_id] = _verified(runtime, receipt) if receipt.mission_id == mission_id else "FAILED"
        record = {"evidence_id": evidence_id, "integrity": "VERIFIED", "content_digest": item.integrity_digest,
                  "source_record_id": item.source_record_id, "source": item.source, "timestamp": item.timestamp.isoformat(),
                  "worker_id": item.provenance.collected_by, "receipt_id": item.receipt_id,
                  "receipt_verification": receipts.get(item.receipt_id)}
        if evidence_id in traces:
            trail = traces[evidence_id]
            event = runtime.intake.event(trail["event_id"])
            record.update(trail)
            record.update(event_timestamp=event.timestamp.isoformat(), normalized_digest=event.content_digest,
                          severity=event.severity, event_type=event.event_type, observation=runtime.intake.project(event, event.source_id)["message"])
        else:
            record["provenance"] = item.provenance.model_dump(mode="json")
        evidence.append(record)
    return evidence


def _snapshot(ctx, mission_id, *, check_audit=False) -> dict:
    rt = ctx.runtime
    mission = _mission(ctx, mission_id)
    grant = rt.mission_store.grant(mission_id)
    summary = _summary(ctx, mission)
    with ctx.lock:
        job = ctx.jobs.get(mission_id)
        if job is not None:
            summary["provider"] = job.provider
    events = rt.ledger.get_events(start=1, mission_id=mission_id, limit=1000)
    dataset = rt.intake is not None
    decision = rt.intake.decision(mission_id) if dataset else rt.gateway_store.case_decision(mission_id)
    approval_records = () if dataset else rt.gateway_store.list_approvals(rt.clock(), 100, mission_id=mission_id)
    approvals = [record.model_dump(mode="json") for record in approval_records]
    receipts = [{"receipt_id": receipt.receipt_id, "tool": receipt.tool_id, "operation": receipt.operation_id,
                 "permission": receipt.permission_class.value, "status": receipt.execution_status.value,
                 "duration_ms": round(1000 * (receipt.completed_at - receipt.started_at).total_seconds(), 2),
                 "worker_id": receipt.worker_id, "error_code": receipt.error_code}
                 for receipt in rt.gateway_store.list_receipts() if receipt.mission_id == mission_id]
    state = rt.gateway_store.checkpoint_state(mission_id)
    clocks = min(rt.clock(), grant.expires_at)
    known_report = _report_dict(mission)
    intelligence = known_report.get("evidence_intelligence") if known_report else None
    result = {
        "mission": summary, "mode": "dataset" if dataset else "synthetic",
        "case_id": scope_value(grant, "case"), "dataset_id": scope_value(grant, "dataset"),
        "supervisor": rt.supervisor_signer.principal.principal_id, "issuer": grant.issuer_identity.principal_id,
        "grant_signature": _verified(rt, grant), "deadline": grant.expires_at.isoformat(),
        "elapsed_seconds": max(0, round((clocks - grant.issued_at).total_seconds(), 3))
            if summary["status"] not in _TERMINAL else
            max(0, round((datetime.fromisoformat(summary["updated_at"]) - grant.issued_at).total_seconds(), 3)),
        "workers": _tasks(rt, grant, events), "usage": budget_usage(rt, mission_id, grant=grant),
        "inference": rt.mission_store.inference_usage(mission_id),
        "runtime": {"configured_worker_mode": rt.worker_mode, "cpu_limit_seconds": rt.worker_cpu_seconds if rt.worker_mode == "contained" else None,
                    "address_space_limit_mib": rt.worker_memory_mb if rt.worker_mode == "contained" else None,
                    "observations": [{**event.event_payload, "worker_id": event.worker_id, "at": event.timestamp.isoformat()}
                                     for event in events if event.event_type.value == "WORKER_RUNTIME_OBSERVED"]},
        "decision": decision, "evidence": _evidence(rt, mission_id, decision),
        "conclusion": known_report.get("conclusion"), "claims": (intelligence or {}).get("verified_claims", []),
        "conflicts": (intelligence or {}).get("contradictions", []), "claim_alignments": (intelligence or {}).get("claim_alignments", []),
        "correlations": (intelligence or {}).get("evidence_correlations", []),
        "missing": known_report.get("missing_information", []), "limitations": known_report.get("limitations", []),
        "failure": mission.get("failure"),
        "approvals": approvals, "receipts": receipts,
        "uncertain_operations": [row["operation_id"] for row in state["actions"] if row["state"] == "UNCERTAIN"],
        "ledger_verification": rt.ledger.get_verification_report(trust_store=rt.keys.trust_store, now=rt.clock()).to_dict()
            if check_audit else None,
    }
    return _clean(result)


@router.get("/api/missions/{mission_id}/dashboard")
@router.get("/api/datasets/missions/{mission_id}/dashboard")
def mission_dashboard(request: Request, mission_id: str):
    return _snapshot(context(request), mission_id)


@router.get("/api/missions/{mission_id}/dashboard/audit")
@router.get("/api/datasets/missions/{mission_id}/dashboard/audit")
def audit_page(request: Request, mission_id: str, start: int = Query(1, ge=1),
               worker: str | None = Query(None, max_length=128), event_type: str | None = Query(None, max_length=80)):
    ctx = context(request)
    _mission(ctx, mission_id)
    records = ctx.runtime.ledger.get_events(start=start, mission_id=mission_id, limit=101)
    page = records[:100]
    return _clean({"events": [_audit_view(row) for row in page if (worker is None or worker == row.worker_id)
                             and (event_type is None or event_type == row.event_type.value)],
                   "next": records[100].sequence_number if len(records) > 100 else None})


@router.get("/api/missions/{mission_id}/dashboard/verify")
@router.get("/api/datasets/missions/{mission_id}/dashboard/verify")
def audit_verification(request: Request, mission_id: str):
    ctx = context(request)
    _mission(ctx, mission_id)
    rt = ctx.runtime
    report = rt.ledger.get_verification_report(trust_store=rt.keys.trust_store, now=rt.clock()).to_dict()
    if rt.intake is not None:
        report["intake"] = rt.intake.verify(rt.ledger.iter_events())
    return _clean(report)


@router.get("/api/dashboard/history")
@router.get("/api/datasets/dashboard/history")
def mission_history(request: Request):
    ctx = context(request)
    return _clean({"missions": list(ctx.runtime.mission_store.list_missions()[:50])})


def _spreadsheet_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")) else text


@router.get("/api/missions/{mission_id}/export/{format}")
@router.get("/api/datasets/missions/{mission_id}/export/{format}")
def export_mission(request: Request, mission_id: str, format: Literal["json", "csv", "html"]):
    ctx = context(request)
    content = _snapshot(ctx, mission_id, check_audit=True)
    events = ctx.runtime.ledger.get_events(start=1, mission_id=mission_id, limit=1001)
    content["audit_events"] = [_audit_view(event) for event in events[:1000]]
    content["audit_export_truncated"] = len(events) > 1000
    content = _clean(content)
    headers = {"Content-Disposition": f'attachment; filename="{mission_id}.{format}"',
               "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"}
    if format == "json":
        return Response(json.dumps(content, ensure_ascii=False, indent=2), media_type="application/json", headers=headers)
    if format == "html":
        title = escape(f"GAMIS investigation {mission_id}")
        sections = "".join(f"<section><h2>{escape(name.replace('_', ' ').title())}</h2>"
                           f"<pre>{escape(json.dumps(value, indent=2, ensure_ascii=False))}</pre></section>"
                           for name, value in content.items() if value is not None)
        return Response(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>'
                        f'<main><h1>{title}</h1>{sections}</main></html>', media_type="text/html", headers=headers)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    fields = ("seq", "at", "type", "worker_id", "tool_id", "decision", "state", "execution_status", "receipt_id")
    writer.writerow(fields)
    for event in content["audit_events"]:
        writer.writerow([_spreadsheet_cell(event.get(field)) for field in fields])
    return Response(buffer.getvalue(), media_type="text/csv", headers=headers)


@router.get("/api/datasets/catalog")
def dataset_catalog(request: Request):
    return _clean({"sources": context(request).runtime.intake.catalog()})


def _batch_view(repo, batch, after=0, *, byte_count=None):
    source = repo.source(batch["dataset_id"], batch["source_id"])
    return {"batch": {key: batch[key] for key in ("batch_id", "dataset_id", "source_id", "status", "total", "accepted",
             "duplicates", "rejected", "created_at", "document_digest", "document_error")},
            "bytes": byte_count, "source_family": source.family_id, "witness_required": source.requires_witness,
            "timestamps": "UTC" if batch["accepted"] or batch["duplicates"] else None,
            "rows": repo.dispositions(batch["batch_id"], after, 100)}


@router.post("/api/datasets/import")
async def import_dataset(request: Request, dataset: SourceIdentifier, source: SourceIdentifier,
                         format: Literal["csv", "json", "jsonl", "syslog"],
                         encoding: Literal["utf-8", "utf-8-sig", "latin-1"] = "utf-8",
                         offset: str | None = Query(None, max_length=6), columns: str | None = Query(None, max_length=1500)):
    repo = context(request).runtime.intake
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Upload an application/octet-stream file.")
    if not _import_slot.acquire(blocking=False):
        raise HTTPException(409, "An import is already in progress.")
    try:
        options = ImportOptions(format=format, encoding=encoding, assumed_offset=offset,
                                columns=parse_json(columns, 4) if columns else {})
        await run_in_threadpool(repo.source, dataset, source)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > options.max_bytes:
                raise HTTPException(413, "Dataset is larger than the configured file limit.")
            data.extend(chunk)
        batch = await run_in_threadpool(repo.import_content, dataset, source, bytes(data), options)
        return await run_in_threadpool(_batch_view, repo, batch, byte_count=len(data))
    except (IngestionError, ValidationError) as exc:
        raise HTTPException(422, str(exc) if isinstance(exc, IngestionError) else "Invalid import options.") from None
    finally:
        _import_slot.release()


@router.get("/api/datasets/batches/{batch_id}")
def dataset_batch(request: Request, batch_id: Identifier, after: int = Query(0, ge=0)):
    repo = context(request).runtime.intake
    try:
        return _batch_view(repo, repo.batch(batch_id), after)
    except IngestionError:
        raise HTTPException(404, "Import batch not found.") from None


@router.post("/api/datasets/receipts")
async def import_acquisition_receipt(request: Request, case_id: Identifier):
    repo = context(request).runtime.intake
    try:
        document = parse_json((await request.body()).decode("utf-8"), 10)
        receipt = AcquisitionReceipt.model_validate(document)
        await run_in_threadpool(repo.add_receipt, receipt, case_id)
    except (IngestionError, ValidationError, UnicodeError) as exc:
        raise HTTPException(422, str(exc) if isinstance(exc, IngestionError) else "Invalid signed acquisition receipt.") from None
    return {"receipt_id": receipt.receipt_id, "status": "VERIFIED_BINDING"}


@router.post("/api/datasets/missions", status_code=202)
def submit_dataset(request: Request, payload: DatasetSubmission):
    ctx = context(request)
    rt = ctx.runtime
    if payload.dataset_id == "synthetic-seeds" or set(payload.sources) != ROLE_TO_WORKER.keys():
        raise HTTPException(422, "Select registered sources for all three worker roles.")
    config, provider = _configuration(ctx, payload)
    try:
        grant, finish = prepare_investigation(rt, dataset=payload.dataset_id, case_id=payload.case_id, host=payload.host,
            sources=payload.sources, objective=payload.objective, focused_event=payload.focus, opposition=payload.opposition,
            max_tool_calls=payload.max_tool_calls, max_tokens=payload.max_tokens)
    except (IngestionError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from None
    rt.mission_store.create(grant, payload.objective, rt.clock())
    rt.mission_store.save_execution_config(grant.mission_id, asdict(config))
    try:
        job = ctx.submit(grant, payload.objective, payload.host, "dataset-only", config, provider, dataset_finish=finish)
    except RuntimeError:
        rt.mission_store.fail(grant.mission_id, rt.clock(), "Submission queue is unavailable")
        rt.grant_status.suspend(grant.grant_id, rt.clock(), "Submission queue is unavailable")
        raise HTTPException(503, "Submission queue is unavailable.") from None
    return {"mission_id": grant.mission_id, "grant_id": grant.grant_id, "case_id": payload.case_id,
            "provider": config.provider, "status": job.status, "action_policy": "read_only",
            "stream_url": f"/api/datasets/missions/{grant.mission_id}/stream"}


@router.post("/api/dashboard/demos/{scenario}")
def run_demo(request: Request, scenario: str):
    demo = Path(__file__).resolve().parents[1] / "scripts" / "demo.py"
    if (not request.app.state.controlled_demos or not request.client
            or request.client.host not in {"127.0.0.1", "::1"} or scenario not in _DEMOS or not demo.is_file()):
        raise HTTPException(404, "Controlled local demo is unavailable.")
    if not _demo_slot.acquire(blocking=False):
        raise HTTPException(409, "A controlled demo is already running.")
    try:
        output = subprocess.run([sys.executable, str(demo), "--scenario", scenario],
            capture_output=True, timeout=90, check=True, cwd=demo.parent,
            env={"GAMIS_WORKER_MODE": "contained"})
        return _clean(json.loads(output.stdout))
    except (subprocess.SubprocessError, OSError, ValueError):
        raise HTTPException(503, "The controlled demo did not finish successfully.") from None
    finally:
        _demo_slot.release()
