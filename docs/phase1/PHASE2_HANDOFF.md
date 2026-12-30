# Phase 2 handoff

Phase 2 takes the verified synthetic integration baseline into evidence intelligence. The stable interface owner is `gamis.aggregation`. Direct callers should use `gamis.aggregation.gating.evaluate` with a typed claim and trusted evidence records, and `gamis.aggregation.planner` for read-source selection. `app.casework.after_report` owns applying the live gate to collected record IDs. Registered adapters own lineage. Sinks own write authority.

| Boundary | Current contract |
|---|---|
| Browser/API | `POST /api/missions` with objective, provider, case ID and action policy returns 202 with mission/grant IDs and stream URL. `GET /api/missions/{id}/stream` sends SSE grant, step, tool, fault, action and completion frames. Mission, report, evidence and receipt routes provide durable read-back. |
| Runtime | `LocalRuntime.submit` and `submit_planned` return an `InvestigationReport` with worker reports, evidence, receipts and completeness. A valid grant is rechecked before resumed work. |
| Worker/gateway | Signed `AgentAssignment`, `MissionGrant`, worker-authenticated `ToolRequest`, and signed `ToolReceipt` use the existing v1 canonical contracts. Signed payload changes require a deliberate compatibility/version decision. |
| Evidence | `EvidenceBundle` carries model claims with support and opposition IDs, provenance, receipt history and limitations. Preserve both positions and keep source lineage out of model-controlled fields. `dual_evidence.models` contains the existing richer types for case snapshots, registered families, capture bindings and witness appraisals. |
| Case sink | A simulated `case_action` is supervisor-only. Stable identity uses mission and canonical arguments with an operation ID. The sink checks case version. Protected `isolate` also checks the exact approved operation. API actions default to read-only. |

See the [runbook](ARCHITECTURE.md) for state directories, mock setup, packaging and startup. A Phase 2 change should retain the read-only baseline and compare the current and proposed selectors on identical cases and call budgets.

Phase 2 should adapt the local appraisal and sensitivity logic into the live gate, persist the revision, policy version and decision inputs, and validate the case and evidence revisions in the same transaction as a simulated effect. Preserve unknown origin, contrary evidence and inconclusive stop paths. Audit exact witness use and prove that copies and witnesses never increase incident-source counts. The read trial’s per-invocation quota must not substitute for the gateway’s durable budgets.

Provider-reported usage and live inference are Phase 3. Authenticated approvals, constrained worker processes and resource isolation are Phase 4. Real data ingestion is Phase 5. Future telemetry attaches historical attestation with coverage and loss metadata at the acquisition boundary. It supplies acquisition evidence independently of the incident record.
