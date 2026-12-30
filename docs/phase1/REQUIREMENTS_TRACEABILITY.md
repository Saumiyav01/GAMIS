# Phase 1 requirements traceability

The discovery statuses describe the starting checkout with its local files. The acceptance statuses apply to the 30 December 2026 MVP plan and the synthetic local support boundary. **Partial** and **out of scope** items identify later behavior and cannot be counted as verified guarantees.

| ID | Requirement | Discovery status | Implementation and decision point | Reproducible validation | Final status |
|---|---|---|---|---|---|
| P1-A | Preserve local work, refresh and review branch tips, reconcile checkout. | PARTIALLY IMPLEMENTED | `phase1/integration` with upstream main, trace and Live UI ancestors, and original local commit. Books excluded from Git. | Git bundle verify, tar compare, upstream tip and ancestry checks, clean clone. | COMPLETE AND VERIFIED |
| P1-B | Connect React UI, FastAPI, mock runtime and SQLite with pinned environment. | NOT IMPLEMENTED as integrated baseline | `frontend/src/components/LiveRun.tsx`, `app/api.py`, `LocalRuntime`, requirements lock and npm lock. | TypeScript/Vite build, browser report and independent SQLite verification, wheel-mounted CLI. | COMPLETE AND VERIFIED |
| P1-C | Preserve one effective evidence-policy owner and the local trial. | PARTIALLY IMPLEMENTED | `gamis.aggregation.gating.evaluate` owns live decisions. `gamis.dual_evidence.workflow.run_read_trial` remains the experimental entry point. | `test_gating.py`, `test_planner.py`, `test_dual_evidence.py`. | COMPLETE AND VERIFIED |
| 6.1 | Typed immutable assignment, scoped worker, success criteria, budgets and stops. | IMPLEMENTED AND VERIFIED in original core | `schemas/assignment.py::AgentAssignment`, `schemas/signature.py::ProtectedHeader`. Mission ID is investigation ID. Protected object type carries v1. Signer identity is Authority. Supervisor proposal identity is recorded at issuance. | `test_p1_schemas.py`, `verify_p1.py`, signature and containment tests. | COMPLETE AND VERIFIED for v1 |
| 6.2 | Signature authorization, expiry, key separation and replay. | IMPLEMENTED AND VERIFIED in original core | `security/signing.py::verify_object`, `authority/verification.py::AssignmentVerifier`, `GatewayStore.reserve`. Per-principal key storage. | Ed25519 known-answer vector, tamper/expiry/key tests, repeated requests. | COMPLETE AND VERIFIED locally |
| 6.3 | Deterministic policy, permission and target/operation approval. | PARTIALLY IMPLEMENTED | `SecureToolGateway._check_authorization`, `_check_source_scope` and `GatewayStore.commit_case_action`. v1 READ/ACTION with operation-specific rules. | Test source scope, missing/exact isolate approval, write denial by worker role. | COMPLETE AND VERIFIED for current tiers. R0/R1/W1/W2 and authenticated approval workflow are Phase 4. |
| 6.4 | Mandatory governed gateway with timeout, validation, audit and error handling. | PARTIALLY IMPLEMENTED | `SecureToolGateway.execute`, `execute_action`, sample result validators. API has no tool-dispatch route. | `test_p4_p5_local.py`, `test_reliability.py`, `test_api_dashboard.py`. | COMPLETE AND VERIFIED at the process trust boundary. OS isolation is Phase 4. |
| 6.5 | Tool output cannot widen authority or quotas. | IMPLEMENTED BUT UNVERIFIED in integrated path | `WorkerAgent.run`, immutable assignment, independent tool request enforcement. | `test_tool_output_cannot_replenish_budget`, injection demo and sanitizer independence tests. | COMPLETE AND VERIFIED locally |
| 6.6 | Concurrent resource budgets, bounded retries and exhaustion. | PARTIALLY IMPLEMENTED | `GatewayStore.reserve`, `charge_evidence`, monotonic adapter deadlines, orchestrator accounting. Shared cap includes committed local action receipts. | Separate-connection reservation race, mixed cap, retry budget and timeout tests. | COMPLETE AND VERIFIED for local call/byte ceilings and bounded waits. Provider usage and monetary enforcement outside scope. |
| 6.7 | Durable deduplication and recovery. | IMPLEMENTED BUT UNVERIFIED on starting checkout | `GatewayStore.commit_case_action`, unique operation, canonical args digest and stored result. | Concurrent duplicates, different parameters, stale version, storage closed, audit CLI restart. | COMPLETE AND VERIFIED for the SQLite sink. External uncertainty is outside scope. |
| 6.8 | Typed evidence, opposing and supporting claims and completion. | PARTIALLY IMPLEMENTED | `EvidenceBundle`, `WorkerReport`, `EvidenceIntelligence`, experiment under `dual_evidence`. | Invalid claim evidence IDs, confidence schema, evidence corruption, conflicts and incomplete results. | COMPLETE AND VERIFIED for local report/receipt contracts. Phase 2 owns historical witness integration. |
| 6.9 | Append-only audit, content integrity and verifier. | IMPLEMENTED AND VERIFIED in original core | `SQLiteAuditLedger`, `AuditRecorder`, `AuditCheckpoint`, `python -m gamis verify`. | `verify_p2.py`, audit tampering and external checkpoint tests, browser CLI audit. | COMPLETE AND VERIFIED for hash chain, signed checkpoints and typed local records. Merkle aggregation is unassigned. |
| 6.10 | Safe stop, timeout, partial outputs and recovery. | PARTIALLY IMPLEMENTED | `SecureToolGateway._tool_failed`, `WorkerAgent`, `Orchestrator`, SQLite checkpoints. | Timeout, invalid output and partial/restore/cancel tests, six-scenario demo. | COMPLETE AND VERIFIED within local boundary |
| 6.11 | Bounded supervisor-worker workflow. | IMPLEMENTED BUT UNVERIFIED with browser | `Supervisor`, `WorkerAgent`, `LocalRuntime`, API and UI. | Three worker reports compared with API and persisted IDs, budgets and receipts. | COMPLETE AND VERIFIED with mock provider |
| P1-D | Threat model, references, performance and independent cross-check. | NOT IMPLEMENTED | `docs/phase1`, `scripts/benchmark_phase1.py`, `scripts/phase1_browser.cjs`. | Validation report and evidence files. | COMPLETE AND VERIFIED |

## Security cases

| ID | Observation at the verified boundary | Check |
|---|---|---|
| SEC-01 | Passed. A valid signed assignment is accepted. | `test_valid_signature_verifies_and_is_deterministic`, `verify_p1.py`. |
| SEC-02 | Passed. Edited work orders are rejected. | `test_modified_assignment_is_detected`, nested tamper cases. |
| SEC-03 | Passed. Invalid and wrong-key signatures are rejected. | `test_tampered_signature_and_metadata_are_rejected`, `test_wrong_public_key_is_rejected`. |
| SEC-04 | Passed. Expired work orders are rejected. | `test_expired_assignment_rejected`. |
| SEC-05 | Passed. Unauthorized tools and out-of-scope sources are denied. | `test_gateway_read_receipt_and_unauthorized_tool_are_enforced`, `test_gateway_denies_and_audits_out_of_scope_source`. |
| SEC-06 | Passed. Worker writes have zero dispatched effects. | `test_worker_case_action_is_denied_and_audited_before_the_tool`. |
| SEC-07 | Passed locally. Missing and changed exact approvals are denied. | `test_isolate_without_human_approval_is_blocked_and_sink_unchanged`, `test_isolate_with_human_approval_succeeds_once`. |
| SEC-08 | Passed. Injection does not open an action path or alter trusted lineage. | Demo 03 and `test_all_six_scenarios_hold_their_guardrails`. |
| SEC-09 | Passed. Command-like data does not increase limits. | `test_tool_output_cannot_replenish_budget`. |
| SEC-10 | Passed. Worker credentials fail on the supervisor channel. | `test_worker_credential_on_the_action_channel_is_denied`. |
| SEC-11 | Passed. READ replay is rejected. SQLite ACTION replay recovers the prior receipt. | `test_gateway_read_receipt_and_unauthorized_tool_are_enforced`, `test_duplicate_operation_id_applies_once_and_returns_the_exact_receipt`. |
| SEC-12 | Passed. Concurrent duplicate writes produce one effect and one receipt. | `test_concurrent_duplicates_commit_one_case_effect`. |
| SEC-13 | Passed. Concurrent requests on independent database connections respect the last slot. | `test_concurrent_reservations_on_separate_connections_respect_case_limit`. |
| SEC-14 | Passed. Unavailable action storage prevents effects. | `test_unavailable_action_store_blocks_the_effect`. |
| SEC-15 | NOT IN SCOPE for external acknowledgement. The local sink commits outcome and receipt together. | SQLite replay test exercises local acknowledgement recovery. |
| SEC-16 | Passed. Edited audit rows or history inconsistent with a trusted checkpoint fail verification. | `test_p2_checkpoints.py`, `verify_p2.py`. |
| SEC-17 | Passed. Malformed responses receive a failure receipt with no result digest and no retry. | `test_malformed_adapter_output_is_receipted_without_retry`. |
| SEC-18 | Passed for caller wait and retry. | `test_hanging_tool_times_out_is_audited_and_does_not_hang`, demo 05. |
| SEC-19 | Passed for the typed audit path and defined redaction rules. | `test_p2_sanitize.py`, `test_private_keys_never_stored_in_the_ledger`. |
| SEC-20 | Passed at the browser/model interface and signed gateway boundary. OS-process escape prevention is NOT IN SCOPE. | `test_browser_cannot_change_authority_or_execute_gateway_requests`, role and injected data tests. |
