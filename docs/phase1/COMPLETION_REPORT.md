# Phase 1 completion report

**PHASE 1 COMPLETE AND VERIFIED**

GAMIS is independently executable as a local synthetic investigation baseline. The integrated React app submits a mock mission to FastAPI, the Authority Service issues signed worker assignments, and the gateway enforces identities, scopes, quotas and stopping rules before dispatch. SQLite retains evidence, signed receipts, simulated effects and their audit history. The browser, API, raw SQLite and the independent verifier agreed on the clean-checkout investigation.

## Status and evidence

| Component | Status |
|---|---|
| Preserved local checkout, Git ancestry and reference corpus | COMPLETE AND VERIFIED |
| Work orders, signatures, trusted keys and scope checks | COMPLETE AND VERIFIED |
| Deterministic policy, adapter gateway and retry bounds | COMPLETE AND VERIFIED in the trusted local process |
| Scoped local approval and atomic synthetic effects | COMPLETE AND VERIFIED. Exact-operation approvals are restricted to the trusted local operator entry point. |
| Call budget, duplicate prevention and failure handling | COMPLETE AND VERIFIED for local work and SQLite transactions |
| Evidence and signed tool receipts, opposition and partial reports | COMPLETE AND VERIFIED for the current versioned runtime |
| SHA-256 audit and independent verification | COMPLETE AND VERIFIED. External checkpoints are supported and independently tested. |
| Backend build, wheel CLI, React build, FastAPI and browser | COMPLETE AND VERIFIED on the recorded environment |
| Provider-reported tokens/costs, authenticated approval API, OS sandbox, external-write reconciliation, eBPF and TPM | NOT IN SCOPE of the active Phase 1 gate |

The full backend suite passed 607 tests, with zero failing, skipped or blocked, and 87% combined backend coverage. Both standalone verifiers and all six controlled scenarios passed. The independent Chrome run completed with three workers, four linked evidence records and four receipts. The installed wheel completed a separate mission outside the source tree. Dependency checks reported zero known advisories for the final locks.

The verified source revision is `2d39a17b3996da02559e1a7320a4ffb053186475`. The documentation closure records its results. `main`, remote ancestry, local evidence work and all twelve reference files were preserved. The verified local archive is under `/tmp/gamis-phase1-backup.DI5BHF`. No reference file, runtime state or key was added to Git.

## Limits and handoff

No unresolved critical or high-severity defect was identified within the verified synthetic boundary. Trust depends on the local operating-system account and trusted process. Raw evidence is retained within that boundary. A timeout bounds the caller’s wait and retries, while an in-flight adapter may finish later. The audit chain supplies tamper evidence relative to an independently trusted head or checkpoint. Production deployment, real incident classifications, calibrated probabilities and external action semantics require later validation.

The active plan’s Phase 2 entry requirement is satisfied for the synthetic integration baseline. Its evidence intelligence work uses the live gate and the preserved local historical-appraisal experiment. Phase 3–8 remain locked by the build plan.

[Runbook](ARCHITECTURE.md) · [Validation report](VALIDATION_REPORT.md) · [Requirements and security test matrix](REQUIREMENTS_TRACEABILITY.md) · [Threat model](THREAT_MODEL.md) · [References](REFERENCE_TRACEABILITY.md) · [Engineering decisions](ENGINEERING_DECISIONS.md) · [Phase 2 handoff](PHASE2_HANDOFF.md) · [Repository changes](evidence/change-inventory.tsv)

---

# GAMIS — Consolidated Engineering Report

## PART I — PHASE 1

The original completion report occupies the exact prefix above. Its Markdown starts on line 1 and ends on line 31. The original 3,674 bytes have SHA-256 `62dd20d3909eecec009cf4fab777c2f79a8afb495e7446dc0c3a8292043f9ca3`. The original referenced Phase 1 sections follow verbatim.

<!-- BEGIN original ARCHITECTURE.md -->

# Phase 1 architecture and runbook

The active [MVP build plan](../../BUILD%20PLAN.md) defines Phase 1 as repository integration and a reproducible mock runtime. The [historical roadmap](../ROADMAP.md) uses P1 for contracts and cryptography. Its P0–P7 capabilities are exercised as the inherited baseline. The higher-priority security requirements apply to the existing executable paths. The [original repository problem and proposed solution](../../README.md#1-the-problem) and the [dual-evidence proposal](../../GAMIS%20dual-evidence%20architecture.md) define the governing and evidence boundaries.

| Component | Responsibility |
|---|---|
| React, TypeScript, Vite | Submit typed missions and render SSE updates and saved traces. Browser requests carry no worker credentials. |
| FastAPI | Validate mission inputs, own the runtime lifecycle and publish reports, receipts and replayable mission events. |
| Supervisor and Authority Service | Propose tasks, enforce grant containment and issue immutable, versioned Ed25519-signed assignments. The proposal’s supervisor is recorded by Authority. The authority key signs the order. |
| Worker harness | Check active assignments, cap model and adapter interaction, collect provenance, constrain model output and persist signed EvidenceBundles. Model text and tool content remain observations. |
| Secure Tool Gateway | Validate caller proof, signed grant and assignment, role, scope, current policy, enabled registration, args and quotas. Reserve a durable request, bound adapter execution, validate results, and persist a signed receipt. |
| SQLite gateway store | Serialize reads’ budget updates and optional synthetic writes. Commit simulated effects and their signed receipts together. |
| Evidence and audit stores | Retain provenance, content digests, typed append-only events, hash chain and optional independently retained signed checkpoints. |
| Aggregation | Own the effective evidence decision through `aggregation.gating.evaluate` and read-source planning through `aggregation.planner`. The existing `dual_evidence` package remains an in-process experiment for richer historical bindings, with no live authority path. |

```mermaid
sequenceDiagram
    actor Operator
    participant UI as React
    participant API as FastAPI
    participant Auth as Supervisor and Authority
    participant Worker as Worker harness
    participant G as Secure Tool Gateway
    participant DB as SQLite
    participant Tool as Synthetic read adapter
    Operator->>UI: Start read-only mock mission
    UI->>API: POST /api/missions
    API-->>UI: 202 and mission stream URL
    API->>Auth: Create scoped grant and propose bounded tasks
    Auth->>Worker: Issue signed assignment v1
    Worker->>G: ToolRequest with worker proof
    G->>G: Verify identity, authority, scope and schemas
    G->>DB: Atomically reserve request and budget
    G->>Tool: Dispatch permitted read
    Tool-->>G: Untrusted result
    G->>DB: Store signed receipt and audit event
    G-->>Worker: Validated observation and receipt
    Worker->>DB: Persist evidence and signed bundle
    Auth->>DB: Persist the report with disputes and gaps
    API-->>UI: SSE complete and linked results
```

Trust is process-level. Credential holders, SQLite writers, registered adapters and host administration are trusted. There is no untrusted Python execution in the model interface. The approval method is for trusted Python operators. No browser endpoint calls it. The synthetic runtime defaults to READ. Optional `GAMIS_ACTION_ENABLED=true` in development permits the supervisor to request simulated actions. Production configuration disables those effects. An exact isolate approval binds the mission and case via the stored action grant and binds the operation ID, expected version and justification via its canonical argument digest.

## Install, build and start

From the repository root on a local supported environment. The lock records the verified Linux CPython 3.14 environment. Node 26.15.0 and npm 11.21.3 were used for the React checkout. Other environments can resolve the normal backend dependency ranges.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-phase1.lock
python -m pip install --no-deps --no-build-isolation -e backend
python -m build --no-isolation --outdir backend/artifacts backend
(cd frontend && npm ci && npm run build)
export GAMIS_STATE_DIR="$(mktemp -d)"
export GAMIS_ENV=development GAMIS_LLM_PROVIDER=mock GAMIS_ACTION_ENABLED=false
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a second terminal run `(cd frontend && npm run preview -- --host 127.0.0.1 --port 4173 --strictPort)`. Visit `http://127.0.0.1:4173/` and choose **Run investigation**. Vite proxies `/api` and `/health` to port 8000. The API serves the repository’s legacy dashboard at port 8000 and OpenAPI at `/docs`. The backend wheel includes the seed files and supports the CLI outside the checkout. The React build and legacy dashboard are checkout assets.

```bash
python -m gamis mission submit --provider mock
python backend/scripts/demo.py
python -m pytest backend/tests -q
python scripts/verify_p1.py
python scripts/verify_p2.py
python -m gamis verify --ledger "$GAMIS_STATE_DIR/audit.db" \
  --evidence-db "$GAMIS_STATE_DIR/evidence.db" \
  --content-dir "$GAMIS_STATE_DIR/evidence-objects" \
  --trust-store "$GAMIS_STATE_DIR/trust.json"
python scripts/benchmark_phase1.py --samples 100 --missions 100
```

Use a fresh state directory for each isolated test run. CLI and API both prefer `GAMIS_STATE_DIR`, then `GAMIS_HOME`, then the user’s `.gamis` directory. The synthetic validation holds API and browser traffic on loopback and needs no model server, database server, hardware, or external service.

<!-- END original ARCHITECTURE.md -->

<!-- BEGIN original ENGINEERING_DECISIONS.md -->

# Phase 1 engineering decisions

| Problem and alternatives | Selected approach and justification | Security, performance and limitations | Evidence |
|---|---|---|---|
| Diverged checkout, upstream runtime, separate live UI. Alternatives included keeping the old checkout or replacing local work. | Preserve the local Git ancestry and untracked files with a verified Git bundle and archive. Merge the reviewed upstream branches and resolve the README in favor of the full operator guide with the local diagram and Phase 1 entry point. | Single testable branch and explicit source interface ownership. No external repository mutation. Existing network-free fallback uses the verified local bundle. | Branch ancestry and archive comparison in the validation report. |
| Competing evidence-policy entry points. Alternatives included replacing the live gate or preserving the experiment with a clear boundary. | Keep the existing gate on the mission path and retain `dual_evidence` as a read-only research package for Phase 2. Keep data conversion at the integration edge. | No change to evidence semantics at the live sink. The standalone trial’s quota applies per invocation. | `test_gating.py`, `test_planner.py`, `test_dual_evidence.py`, browser cross-check. |
| Work orders need externally governed authority. Alternatives included model directives or a shared MAC. | Keep Ed25519 through `cryptography`, canonical JSON, protected versioned domain tags and distinct principals. The authority service issues after policy checks. Gateway authorization checks applicability at execution. | Library-managed signing; distinct read and action roles. Verification and canonicalization add measured local work. Development key access depends on the owner account boundary. | `test_p1_crypto.py`, `test_p1_authority.py`, `scripts/verify_p1.py`. |
| Quotas and duplicate effects can race. Alternatives included in-memory counters or a separate broker database. | Use the existing SQLite `BEGIN IMMEDIATE` reservation. Count local effect receipts against the same case cap. Keep the case effect and prior receipt in one transaction with version fencing. | Serial writers and disk sync trade throughput for consistent quotas and durable receipts. A separate evidence/audit mirror happens after the effect transaction. | `test_concurrent_reservations_on_separate_connections_respect_case_limit`, `test_concurrent_duplicates_commit_one_case_effect`, `test_unavailable_action_store_blocks_the_effect`. |
| Protected actions need operation-specific approval. Alternatives included broad grant approval, a worker token, or a new identity/approval service. | The trusted local operator stores a canonical argument digest in the existing action grant. The sink checks expiry and exact binding transactionally. Default the backend and browser to read-only. | Changed operations need new approval. Legacy approvals without a digest carry no dispatch authority. The authenticated operator service, revocation workflow and isolation belong to Phase 4. | `test_isolate_with_human_approval_succeeds_once`, `test_isolate_without_human_approval_is_blocked_and_sink_unchanged`, `test_actions_can_be_disabled`. |
| Adapter hangs, retried reads and malformed data. Alternatives included unlimited retry or process-per-call execution. | Recheck authority before the one paid READ retry, use a monotonic elapsed bound with signed UTC expiry, retain a slot until each running adapter exits, and validate the synthetic result envelope before persistence. | A timed-out thread may finish later. At most 64 outstanding adapter calls per runtime can occupy slots. Containment and process resource limits belong to Phase 4. | `test_revocation_during_failed_read_prevents_retry`, `test_hanging_tool_times_out_is_audited_and_does_not_hang`, `test_malformed_adapter_output_is_receipted_without_retry`. |
| Audit integrity and reproducibility. Alternatives included ignoring raw bodies, logging full input, or requiring an external anchoring service. | Keep typed digests and codes in the audit, validated references and separately stored evidence. Verify raw SQLite state independently, optionally with signed checkpoints retained by a trusted operator. | Evidence storage retains originals under the local trust boundary. SQL append guards and chain checks give tamper evidence under their documented assumptions. | `scripts/verify_p2.py`, `test_p2_checkpoints.py`, browser-to-SQLite evidence. |
| Frontend lock included a critical build-tool advisory. Alternatives included keeping the development server loopback-only with the stale lock. | Update Vite and the compatible React plugin within the existing stack, then rebuild and repeat the browser validation. Record Python resolver versions and package the existing seed data. | Keeps the same React/API contracts. The Vite update raises the required Node release. Wheel can run the CLI with installed synthetic data. | Frontend build, `npm audit`, browser and wheel-as-installed tests. |

The source and section behind each choice appear in [reference traceability](REFERENCE_TRACEABILITY.md). The [requirements matrix](REQUIREMENTS_TRACEABILITY.md) records which broader controls are scheduled for later phases.

<!-- END original ENGINEERING_DECISIONS.md -->

<!-- BEGIN original REQUIREMENTS_TRACEABILITY.md -->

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

<!-- END original REQUIREMENTS_TRACEABILITY.md -->

<!-- BEGIN original REFERENCE_TRACEABILITY.md -->

# Phase 1 reference traceability

The supplied directory is named `REFERENCE BOOKS`. All twelve documents were inventoried from their title material, contents or headings and inspected locally. PDF locators below are one-based file pages unless printed pages are explicitly named. DOCX references use identified headings because extracted pagination is unstable. The books support engineering choices alongside the active build plan and implementation evidence.

| Reference and local file | Material consulted and edition limits | Principle and applied GAMIS decision | Validation |
|---|---|---|---|
| Ross Anderson, *Security Engineering*, third edition, `SEv3.pdf` | Part I introduction PDF 50–53, §4.9 PDF 190–193, §5.7.5 PDF 241–244, §7.2.2 around PDF 291–294. | Distinguish signed identity, current authority and resource updates. Preserve worker proof, signed grants, separate registry trust and atomic budget and sink checks. Confine this run to local transport. | `test_p1_authority.py`, `test_p1_crypto.py`, `test_case_actions.py`. |
| David Wong, *Real-World Cryptography*, 2021, `Real-World_Cryptography.pdf` | §2.4 PDF 60–63, §3.3.3 PDF 82–84, §4.5.1 PDF 104–106, §7.3.4 PDF 174–175, Ch. 8 PDF 183–186 and §8.7 within PDF 192–200, §9.2 PDF 210–212. | A matching digest checks content, while a trusted signature establishes message origin. Bind object domain and version, keep signer roles separate, and use persisted request IDs for freshness. Treat secret storage, transport, and payload authenticity as separate controls. | RFC 8785 and Ed25519 vector tests, duplicate-operation test, `verify_p2.py`. |
| Jean-Philippe Aumasson, *Serious Cryptography*, `Serious Cryptography PDF.pdf` | Bookey summary with underlying edition unspecified. Randomness PDF 15–18, hash Q&A PDF 120–125, AEAD PDF 130–135, public-key/elliptic curve/TLS PDF 145–160. | Corroborates library-managed randomness and distinct integrity, signature and channel guarantees. Keep Ed25519 and SHA-256 library calls and retain loopback-only validation. | `test_ed25519_matches_rfc8032_test_vector`, key-store tests. |
| Martin Kleppmann and Chris Riccomini, *Designing Data-Intensive Applications*, second edition excerpt, `designing-data-intensive-applications-book_excerpt.pdf` | Reliability PDF 49–51, unreliable networks PDF 73–76, monotonic clocks PDF 84–86, fault injection and transactions discussion PDF 111–115. The supplied excerpt has no full transaction chapter. | Bound wait separately from operation outcome. Use monotonic elapsed reads, fresh policy checks on retry, atomic local storage and durable idempotency keys. | `test_reliability.py`, independent SQLite connections, interrupted-transaction recovery. |
| Heather Adkins and the book’s coauthors, *Building Secure and Reliable Systems*, `Building Secure and Reliable Systems PDF.pdf` | Bookey summary. Least privilege PDF 40–42, understandability PDF 48–50, resilience/recovery/DoS PDF 57–69, investigation Q&A PDF 250–254. | Default to read-only at both UI and runtime, use one auditable gateway, bound waiting and stranded adapter threads, and verify persisted outputs independently. | Default-action, timeout, deployment and browser checks. |
| OWASP GenAI Security Project, *Securing Agentic Applications Guide*, v1.0, `Securing-Agentic-Applications-Guide-1.0.pdf` | §2.2, §3.1, §3.3 and §§4.2, 5.1, 5.2 and tool discovery, behavioral and forensics material. Extracted overview PDF 3–4, runtime/central orchestration PDF 38–43 and 52–53, tools and testing PDF 58–59, 64–65, 69–70, 74–77. | Constrain each worker’s operations, preserve data/control separation, validate adapter output, and treat behavioral tests and audit attribution as separate defenses. | `test_demo_script.py`, `test_tool_output_cannot_replenish_budget`, `test_worker_credential_on_the_action_channel_is_denied`. |
| Venkatesh Jagannathan, OWASP Chennai, *Threat Modeling: Architecting & Designing with Security in Mind*, `Threat Modeling Architecting & Designing with Security in Mind.pdf` | Slide deck, threat-modeling process, data flow and STRIDE PDF 13–20, test-focused modeling PDF 25–26. | Inventory assets, show the trust boundary on data-flow diagrams and map threats to reproducible controls. | [Threat model](THREAT_MODEL.md) and SEC-01–20 matrix. |
| Liz Rice, *Learning eBPF*, first edition, `learning-ebpf-programming-the-linux-kernel-for-enhanced-observability-networking-and-security-9781098135126.pdf` | Maps and trace export PDF 35–37, attach points and compatibility/CO-RE PDF 125–128, verifier PDF 139–143 and attachment context PDF 150–152. | A future kernel witness must record attachment and coverage, and its appetite for privileges is distinct from workflow authority. Phase 1 keeps telemetry behind the historical acquisition contract. | Historical binding/coverage cases in `test_dual_evidence.py`. No kernel runtime test in scope. |
| Harry Percival and Bob Gregory, *Architecture Patterns with Python*, `Architecture Patterns with Python.pdf` | 31-page publisher preview. Contents PDF 6–9 includes Service Layer and Unit of Work. Introduction on the domain model, PDF 25–28. Full pattern chapters absent. | Keep application wiring separate from the domain policy and preserve a single owner for the live evidence decision. | Gate, planner, local trial and API tests. |
| Micheal Lanham, *AI Agents in Action*, February 2025, `AI Agents in Action – Micheal Lanham.docx` | Publisher material and introductory excerpts including multi-agent systems and Figure 1.2 prose. Mentions an upcoming second edition. | Keep model interaction behind the runtime provider and retain a deterministic, independently testable integration case. | `test_ollama_provider.py` and mock API/browser runs. |
| Neil Madden, *API Security in Action*, `API Security in Action – Neil Madden.docx` | Excerpt headed Ch. 1, §§1.4 and 1.5, especially access control, audit logging and rate limiting. Edition unspecified by the excerpt. | Submission and read-back are API roles. Worker credentials and approval APIs remain outside this browser surface. | `test_api_dashboard.py`, `test_deployment.py`, `phase1_browser.cjs`. |
| Will Arthur and David Challener, with contributions credited in the file, *A Practical Guide to TPM 2.0*, `A PRACTCAL GUIDE TO TPM 2.0.pdf` | Contents PDF 3, Ch. 4 attestation context PDF 47–51, imprint PDF 357–358. | Future quote appraisal belongs to a separately trusted acquisition verifier. A witness must already exist for historical collection. | Appraisal and unavailable-witness tests in `test_dual_evidence.py`. No TPM test in scope. |

Cross-checks for implementation details use the [cryptography Ed25519 API](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/), [RFC 8785 §3 and Appendix B](https://www.rfc-editor.org/rfc/rfc8785.html), and [SQLite transaction and locking semantics](https://sqlite.org/lang_transaction.html). The two Bookey files were used as summaries only. The referenced library-linked original challenge and hardware proposal are not included as local source files. Scope was recovered from the active plan, the repository problem statement and architecture, and the local combined proposal. The PDFs and DOCX files were neither changed nor imported into Git.

<!-- END original REFERENCE_TRACEABILITY.md -->

<!-- BEGIN original THREAT_MODEL.md -->

# Phase 1 threat model

## Assets and trust

Protected assets are signer credentials, mission and assignment scope, the role directory, tool registry, approvals, quota balances, raw evidence, signed receipts, case state, and investigation audit history. The local host, operator, registered adapters, Python runtime, installed dependencies, and database permissions are trusted. Worker model output, browser mission fields, tool response content, and reported evidence interpretations are untrusted. A model cannot load arbitrary Python through the documented interface.

Attackers may submit malformed or excessive input, present an expired assignment, swap worker identities, replay requests, supply misleading evidence, issue instruction-like content, or race concurrent reservations. Disk failure or interrupted processes can remove acknowledgements. A hostile operator with control of the host is outside the Phase 1 enforcement boundary.

```mermaid
flowchart LR
    B[Browser or local CLI] -->|mission proposal| A
    O[Trusted local operator] -->|exact synthetic action approval| G
    subgraph P[Trusted local process]
        A[Authority and signed work orders] --> W[Worker harness]
        W -->|scoped worker request| G[Tool Gateway]
        G -->|permitted operation| S[Registered adapter and SQLite sink]
        S -->|untrusted observation| G
        G --> D[(Budgets, evidence, receipts, audit)]
        G -->|observation only| W
    end
    W -->|bounded prompt with untrusted evidence| M[Model provider]
    M -->|structured proposal| W
    D -->|read-only verification| V[Independent CLI and trusted checkpoint]
```

The control plane is the verified grant, assignment, role, registry, quota and approval tuple. The data plane holds adapter results, model claims, evidence and user objectives. Command-like fields in data-plane JSON have no control-plane effect. UI POST schemas expose a fixed case and action policy selection. Browser routes provide neither an adapter dispatch path nor an approval handler.

## STRIDE and scenarios

| Threat | Entry point and asset | Verified mitigation | Residual risk or later responsibility |
|---|---|---|---|
| Spoofing | Fake supervisor, worker or approval. | Distinct trust roles and public keys, per-request worker proof, exact action digest from trusted local approval, worker denial on action channel. SEC-03/06/07/10. | An authenticated human approval service and protected credential transport between isolated processes belong to Phase 4. |
| Tampering | Edit an order or registry, mutate a case, insert excessive budget or manipulate output. | Signed canonical digest, signed registry, typed operation arguments, data-plane isolation, role/source scope and transaction fencing. SEC-02/05/08/09/17. | Trusted adapters can still emit semantically misleading or false evidence. Phase 2 evaluates its provenance and historical witness limits. |
| Repudiation | Duplicate operation or silently modify history. | Durable request IDs, atomic effect and receipt, append guards, chain verification and independent checkpoint test. SEC-11/12/16. | A privileged host writer can rewrite an unanchored history. Audit, case sink and evidence stores use separate transactions. |
| Information disclosure | Secret in message, exception or object. | Avoid raw request bodies in audit, record digest and scoped identifiers, apply evidence redaction views and validate local routes. SEC-19. | Raw evidence is intentionally retained and development keys depend on local owner permissions. Redaction rules cannot recognize every secret format. |
| Denial of service | Cap race, oversized or malformed input, slow adapter, unavailable storage. | Atomic accounting, bounded READ retry and wait, adapter slots, schema/result checks and no write dispatch when store fails. SEC-13/14/17/18. | A timed-out Python thread may run until the adapter returns. Rate limits are local per-process. Process/CPU/memory isolation is Phase 4. |
| Elevation of privilege | Tool execution outside the gateway, role mismatch, malicious tool instructions. | Allowlisted routes and adapters, no model execution interface, signed role/scope, independently checked policy and default read-only settings. SEC-05/06/08/10/20. | Arbitrary Python within the trusted process can reach objects directly. No OS-level containment claim. |
| Partial system failure | Lost acknowledgement, interruption, store crash. | Worker failure and partial reports, ranked recovery inputs, atomic local effects, and replay of committed local receipts. SEC-11/12/14 and P7 recovery tests. | External action uncertainty and downstream reconciliation require an external action integration that the baseline lacks. SEC-15 is outside scope. |

The [requirements matrix](REQUIREMENTS_TRACEABILITY.md) identifies exact checks and scope. The independent chain verifier detects integrity changes relative to a trusted checkpoint when one is supplied. A locally valid chain supports tamper evidence through its checked head and external anchor assumptions.

<!-- END original THREAT_MODEL.md -->

<!-- BEGIN original VALIDATION_REPORT.md -->

# Phase 1 validation report

## Tested revision and environment

- Clean clone of `phase1/integration` at `2d39a17b3996da02559e1a7320a4ffb053186475`, with a new Python virtual environment and a fresh application state directory. The clone had empty Git status before and after the checks.
- Ubuntu 26.04.1 LTS, Linux 7.0.0-48-generic x86-64, AMD Ryzen 7 7435HS, 16 logical CPUs, CPython 3.14.4, SQLite 3.46.1, Node 26.15.0, npm 11.21.3, Chrome 159.0.8154.107.
- Pydantic 2.14.4, cryptography 51.0.1, FastAPI 0.170.7, Starlette 1.11.2, Vite 8.4.6, React plugin 6.4.0. The [Python lock](../../backend/requirements-phase1.lock) and [frontend lock](../../frontend/package-lock.json) record the full tested set.

## Results

| Verification | Measured outcome | Evidence |
|---|---|---|
| Starting checkout on installed dependencies | 490 passed, 0 failed, 0 skipped. Earlier collection failed without FastAPI. The cached-dependency run passed 485 after omitting the API module. | [Build plan](../../BUILD%20PLAN.md) |
| Full integrated backend | **607 passed, 0 failed, 0 skipped, 0 blocked.** Wall time 18.26 s. Coverage reported 87% combined statements and branches across backend sources. | [pytest](evidence/tests.txt), [coverage](evidence/coverage.txt) |
| Signed work order and audit regression | P1 verifier 12 checks passed. P2 verifier 6 checks passed, including a fresh-process verification, expected tamper detection and incomplete-status handling. | [P1](evidence/verify-p1.txt), [P2](evidence/verify-p2.txt) |
| Controlled six-scenario demonstration | All six passed. Tested success, budget exhaustion, injected content, unauthorized action, timeout and preserved conflicts. | [Demo](evidence/demo.txt) |
| Package and frontend | Built wheel and sdist. Installed the wheel and ran its CLI outside the checkout. It produced three workers, 27 evidence items and six receipts. The React project installed from lock and built with TypeScript and Vite. | [Frontend build](evidence/frontend.txt), [wheel](evidence/wheel.txt), [wheel audit](evidence/wheel-audit.txt) |
| Browser to database, final | Chrome rendered a completed READ-only ENG-08 mission with three workers. SSE, the API and independent SQLite reads agreed on status, evidence IDs, receipt IDs and calls. Four evidence records, four receipts, four paid reads, zero effects. | [Clean browser result](evidence/browser-clean.json), [read-only verification](evidence/browser-audit.txt) |
| Dependency advisories | The inherited Vite lock reported one critical and one moderate finding. After upgrading the build tooling, npm reported zero known advisories. pip-audit checked 36 pinned packages, zero skips and zero known advisories. | [npm audit](evidence/npm-audit.json), [pip-audit](evidence/pip-audit.json), [Vite advisory](https://github.com/advisories/GHSA-p4f5-76q4-ffq7), [esbuild advisory](https://github.com/advisories/GHSA-67mh-4wv8-2f99) |
| SEC-01–20 | Nineteen evaluated at the local boundary. SEC-15 external acknowledgement is outside scope. SEC-20 is validated at the model/browser boundary only. | [Security cases](REQUIREMENTS_TRACEABILITY.md#security-cases) |

The first ASGI runs in the restricted command sandbox stalled on the TestClient event-loop portal. Local socket access allowed the same starting tests to complete. The first package smoke check revealed that CLI ignored `GAMIS_STATE_DIR` while the API used it. The shared state resolver fixed the mismatch and the installed-wheel check passed. The first browser cross-check read evidence IDs from the report root. The corrected verifier reads them from the worker reports and compares them with SQL. The first benchmark warm-up reused reservation request IDs. The corrected harness uses each mission ID to create a fresh reservation key.

One test-tool warning remains. Starlette deprecated its HTTPX TestClient integration. The full suite passed with the pinned versions. The sdist build warns about the absent README inside the backend project directory. The repository README and runbook remain at the root, and the wheel and sdist built successfully.

## Reproduction

Install and start locally using the [runbook](ARCHITECTURE.md#install-build-and-start). Use standard local socket access for the ASGI and Chrome checks. Run on the tested source revision or an unchanged descendant.

```bash
python -m pip check
COVERAGE_FILE=/tmp/gamis-phase1.cov python -m coverage run --branch \
  --source=backend/gamis,backend/app -m pytest backend/tests -q --junitxml=/tmp/gamis-phase1-results.xml
COVERAGE_FILE=/tmp/gamis-phase1.cov python -m coverage report
python scripts/verify_p1.py
python scripts/verify_p2.py
python backend/scripts/demo.py
python -m build --no-isolation --outdir backend/artifacts backend
(cd frontend && npm ci && npm run build && npm audit --json)
pip-audit --no-deps --disable-pip -r backend/requirements-phase1.lock --format json
```

For the browser comparison, launch the API and built preview as in the runbook, then run the following from the root with the same state directory. The `GAMIS_PLAYWRIGHT_MODULE` variable can point at a preinstalled Playwright package in an isolated Node environment. `GAMIS_BROWSER_EXECUTABLE` can select the local Chrome executable.

```bash
GAMIS_STATE_DIR=/path/to/the/api-state node scripts/phase1_browser.cjs
python -m gamis verify --ledger "$GAMIS_STATE_DIR/audit.db" \
  --evidence-db "$GAMIS_STATE_DIR/evidence.db" \
  --content-dir "$GAMIS_STATE_DIR/evidence-objects" \
  --trust-store "$GAMIS_STATE_DIR/trust.json"
```

The independent review compared API/SSE output with SQLite directly using the Node SQLite client in read-only mode, then verified the ledger and evidence using the Python CLI. P2 separately tests known inputs and detection with a signed checkpoint exported independently of the verified ledger. The fresh browser run had no checkpoint. Its successful chain verification did not assert externally anchored integrity.

## Performance

The benchmark ran in the clean checkout with one worker slot, one sequential case at a time, fresh SQLite stores and the deterministic mock provider. It used three warm-up samples, then 100 observations per metric and 100 complete missions. Timing used `perf_counter_ns` and nearest-rank percentiles. Throughput is sample count divided by the measured service time, excluding setup. Whole-mission samples use a growing audit store.

```bash
/usr/bin/time -v python scripts/benchmark_phase1.py --samples 100 --missions 100
```

| Workload | Samples | p50 ms | p95 ms | p99 ms | Operations/s |
|---|---:|---:|---:|---:|---:|
| Assignment signing | 100 | 0.3857 | 0.4399 | 0.4682 | 2545.84 |
| Signature verification | 100 | 0.4748 | 0.5402 | 0.5856 | 2059.15 |
| Policy check including signed authority | 100 | 1.0418 | 1.1944 | 1.2219 | 946.01 |
| SQLite budget reservation | 100 | 0.1852 | 0.2272 | 0.2568 | 5236.44 |
| Governed read including adapter and persistence | 100 | 8.0088 | 8.7265 | 9.0329 | 123.27 |
| Raw synthetic adapter read | 100 | 0.0205 | 0.0248 | 0.0373 | 47023.40 |
| Typed audit append | 100 | 0.4936 | 0.5532 | 0.5969 | 2006.63 |
| Audit verification (1,150 events) | 100 | 243.1121 | 250.9977 | 256.5501 | 4.09 |
| End-to-end mock mission | 100 | 512.2210 | 686.8699 | 704.1120 | 1.95 |

The process peaked at 126,628 KiB RSS. A separate traced three-sample/one-mission run peaked at 614,567 bytes of Python allocations. The governed read includes worker authentication, policy, reservation, mock adapter, output validation, receipt and persistence. These figures describe a local synthetic workload at concurrency one.

[Raw measurements](evidence/benchmark.json) · [Peak RSS](evidence/benchmark-memory.txt)

<!-- END original VALIDATION_REPORT.md -->

<!-- BEGIN original PHASE2_HANDOFF.md -->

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

<!-- END original PHASE2_HANDOFF.md -->

## PART II — PHASE 2 ENGINEERING IMPLEMENTATION

### 1. Objectives and scope

The active [build plan](../../BUILD%20PLAN.md#phase-2--evidence-intelligence) assigns three tasks to Phase 2. Integrate historical witness validation with the live evidence gate, use one budgeted read to resolve an evidence premise, and condition a reversible case write on a current durable decision. The historical P0–P11 roadmap uses P2 for audit and evidence storage. Those components are inherited and retested. The broader MVP request also exercises the existing supervisor, workers, contracts, tools, reporting and secure stopping. Provider-reported costs, authenticated remote approvals, OS isolation and release packaging remain in the later phases defined by the active plan.

### 2. Phase 1 readiness verification

The starting tree was clean at `af8b472`. The full suite independently reproduced **607 passed** with the Phase 1 dependency lock and local socket access for the API test client. The prior architecture, threat model, engineering decisions, references, benchmarks and test records remain intact. The original problem statement is in the repository README. The combined local design is in [GAMIS dual-evidence architecture](../../GAMIS%20dual-evidence%20architecture.md). The separately linked original challenge and hardware proposal were unavailable as local files.

| Component on entry | Discovery result | Phase 2 treatment |
|---|---|---|
| Authenticated request, assignment signatures, expiry, registry, scopes and budgets | IMPLEMENTED AND VERIFIED | Reuse and rerun all regressions. |
| Mock supervisor/worker flow, durable receipts and API/SSE | IMPLEMENTED AND VERIFIED | Integrate one separately scoped responder task and decision read-back. |
| Historical capture binding and sensitivity logic | PARTIALLY IMPLEMENTED | In-process prototype existed. Live gate now uses it with persisted signed receipt inputs. |
| Independent family count in the live action path | INCORRECTLY IMPLEMENTED for exact capture verification | The legacy gate matched a receipt’s target ID. Live cases now verify capture identity and coverage. |
| Conditional effect against case and evidence revision | PARTIALLY IMPLEMENTED | The Phase 1 case-version check remains. Phase 2 adds a transactional evidence-revision check. |
| Live Ollama, authenticated approval endpoint, OS sandbox, kernel/hardware witness | NOT IMPLEMENTED for this validation boundary | Retain Phase 3 and later contracts. The local Ollama port refused the connection. |

### 3. Requirements traceability

| Requirement | Implementation | Verification |
|---|---|---|
| Bind the rated acquisition to mission, case, collector, record, digest, window, version and coverage | `case_evidence.evaluate_case`, `CaptureBinding`, `HistoricalCapture`, signed gateway receipts | Route-level accepted witness and rejected digest, version, window and missing proof cases. Existing unit tests cover coverage, verifier and cross-capture identity. |
| Count independent sources and preserve contrary findings | `dual_evidence.policy.assess_evidence`, trusted source lineage and `schedule_conflicts` | Copies collapse to one family, witness adds no incident family, disputed ENG-07 retains L-019. |
| Rank and run one additional authorized source or witness read | `plan_last_read`, `casework._capture_premise`, scoped responder assignment | ENG-09 selects `ckpt.L-027`, ENG-10 selects `idp.source`, exhausted responder makes zero follow-up calls. |
| Write only against a current, auditable decision under signed authority | `GatewayStore._assert_case_decision`, `commit_case_action` | New evidence between evaluation and commit yields no effect. Read-only scope and substituted bundle references are rejected. |
| Classify supported claims and preserve worker disagreement | `EvidenceIntelligence.analyze`, `aggregation.alignment` | Six hand-labeled alignment cases, persisted bundle/evidence validation and opposing schedule fixtures. |
| Persist and independently verify decisions and effects | `case_decisions`, `case_decision_audit`, `verify_case_history` | Read-only CLI, controlled changed-decision detection, restart replay without new writes, browser-to-SQLite cross-check. |

### 4. Reference literature and technical research

The supplied directory is `REFERENCE BOOKS`. All reads were local. PDF page numbers below are one-based file pages. Bookey summaries and publisher excerpts supply context rather than primary specifications.

| Author and local file | Sections consulted | Application and validation |
|---|---|---|
| Ross Anderson, `SEv3.pdf`, third edition | Distributed Systems, concurrency, coordination and locking, PDF 289–295. Phase 1 retained the §4.9 authentication summary citation. | Separate signer, worker and sink identities. The sink locks while checking freshness and applying the flag. Verified by concurrent quota, forged authority and stale decision tests. |
| David Wong, `Real-World_Cryptography.pdf` | §2.4, PDF 60–62, and Ch. 8 randomness and key-management pages 191–198. Phase 1 EdDSA reference retained. | Existing library Ed25519 and SHA-256 bind distinct signed objects and results. A content digest supplies integrity relative to a signed receipt or trusted retained capture. Verified by tamper and wrong-version cases. |
| Jean-Philippe Aumasson, `Serious Cryptography PDF.pdf` | Bookey summary, edition unspecified. Hash and authenticity discussion, PDF 121–125, with Phase 1 randomness, AEAD and TLS citations retained. | Keep signature trust distinct from record equality and reuse the installed primitives. Verified by the Phase 1 vector and Phase 2 read-only verifier. |
| Martin Kleppmann and Chris Riccomini, `designing-data-intensive-applications-book_excerpt.pdf`, second edition excerpt | Unreliable Networks, PDF 73–76, and fencing-token discussion around PDF 101–108. | Monotonic wait versus unknown outcomes, and revision fencing at the effect sink. Verified by stale evidence, timeout, duplicates and replay tests. |
| Heather Adkins and coauthors, `Building Secure and Reliable Systems PDF.pdf` | Bookey summary, sections on resilience and recovery, PDF 57–64. | Preserve partial evidence and durable receipts, keep one local data path, deny protected work if its audit confirmation is missing. Verified by restart and audit tests. |
| OWASP GenAI Security Project, `Securing-Agentic-Applications-Guide-1.0.pdf` | Central Orchestrator §4.2, PDF 52–54, and runtime hardening and audit material PDF 73–77. | Only trusted orchestration can authorize a bounded premise task. Inputs and outputs remain data. Verified by injection, fake permission, wrong role and read-only case tests. |
| Venkatesh Jagannathan, OWASP Chennai, `Threat Modeling Architecting & Designing with Security in Mind.pdf` | Threat-modeling process and STRIDE slides, PDF 14–21. | Extend the Phase 1 model around the capture adapter, decision store and effect sink. Mapped to the tests in Chapters 17 and 22. |
| Liz Rice, `learning-ebpf-programming-the-linux-kernel-for-enhanced-observability-networking-and-security-9781098135126.pdf` | Ch. 6 verifier, PDF 139–144, and Phase 1 map, attach and CO-RE readings. | Preserve explicit coverage while keeping acquisition appraisal extendable to later telemetry. The verified harness uses software fixtures; the incomplete/unavailable cases exercise the boundary. |
| Harry Percival and Bob Gregory, `Architecture Patterns with Python.pdf` | 31-page preview, domain model discussion, PDF 25–29. | Keep evaluation and comparison pure, and perform effects at the existing transactional sink. Fixture evaluator and gateway integration tests exercise this split. |
| Neil Madden, `API Security in Action – Neil Madden.docx` | Ch. 1 asset, threat and security mechanism headings, §§1.4–1.5, excerpt. | Add only an authenticated-when-configured read-back route. The exact scoped action check lives behind the API. Verified by deployment and browser route tests. |
| Micheal Lanham, `AI Agents in Action – Micheal Lanham.docx` | Introductory multi-agent excerpt and publisher material. | Reuse complementary worker roles and preserve provider abstraction. Mock planning and bounded task methods run on request. |
| Will Arthur and David Challener, `A PRACTCAL GUIDE TO TPM 2.0.pdf` | Ch. 4 attestation context, PDF 47–51, retained Phase 1 notes. | Future hardware appraisal supplies historical collection context with independent verifier identity and coverage. The current two fixtures exercise the contract. |

SQLite’s single-writer transaction semantics support the local fence. The RATS separation of evidence, verifier and appraisal is the integration model for future independently retained acquisition proofs. [SQLite transaction control](https://sqlite.org/lang_transaction.html) · [RFC 9334](https://www.rfc-editor.org/rfc/rfc9334.html)

### 5. Phase 2 system architecture

The live case path reads the gateway’s persisted result and receipt under a coherent snapshot, verifies both, then builds typed `CaseEvidence`. Structured fixture metadata provides the source family and acquisition requirements. The local evaluator computes actual support and opposition, evaluates sensitivity, and emits a versioned decision and a typed audit summary. Only the sink can commit a case effect.

### 6. Supervisor agent design and implementation

The existing supervisor accepts a typed, bounded plan and validates the three-role dependency order. The Authority Service issues work orders under the signed grant. The additional read is selected by deterministic software and uses the fixed `phase2-premise-read` task, assigned to Verification with one signed source. The source and one-call budget are taken from approved grant scope and each action is requested through the existing supervisor gateway channel.

### 7. Bounded worker implementation

The role-scoped adapter calls use the existing workers and signer identities. Workers validate identity and authority, accumulate observations and produce signed bundles with evidence IDs, opposing references and tool receipts. The responder reuses that same path for a premise read. Requests for the same premise assignment use one durable request ID. The gateway keeps one attempt for this read, while ordinary READ failure handling retains its bounded retry.

### 8. Task decomposition and scheduling

The original `MissionPlan` rejects missing, duplicate and forward dependencies, including cycles. Workers use bounded execution, and dependent tasks wait for successful prerequisites. A preset source split may prune a role without work. The follow-up executes after base collection, independently of user or model instructions. Its quota check includes the responder’s earlier calls, mission use, and a slot for an enabled reversible effect. SQLite remains authoritative if any quota changes before dispatch.

### 9. AI model and structured reasoning

The validated provider is the deterministic mock. Existing Ollama request, output and failure paths retain their regression tests. The Phase 2 decision consumes controlled source semantics and receipts, independent of model wording or confidence. Model claims remain useful for investigation context, with membership checks and signed bundle comparison. The local Ollama endpoint was unavailable. Actual inference usage and external model cost remain unmeasured.

### 10. Secure tool integration

| Tool | Governed behavior |
|---|---|
| `log_search:search` | Existing typed READ. For source-scoped cases, exact `host` and signed source are required. A corroboration query and a historical-witness query both spend the same kind of READ reservation. |
| `intel_lookup:lookup` | Existing typed READ restricted to the scoped indicator. |
| `case_action:execute` | Supervisor-only ACTION, with exact arguments, signed case-effect scope, case/evidence fencing, idempotency and a current audited decision. High-impact isolate also needs an exact trusted local approval. |

The local v1 wire uses READ and ACTION. Public/sensitive reads and reversible/protected action semantics correspond to R0/R1 and W1/W2 in the design. This work keeps the established v1 contracts. Phase 4 owns a standalone tier and approval service. State changes for the Phase 2 last-read cases are limited to the reversible review flag.

### 11. Evidence provenance

Each captured result has a receipt whose signature, mission, operation and result digest are checked. Each observation gets capture identity, support or opposition, and a recorded family or unknown origin. An accepted fixture appraisal matches the requested case and mission scope and the exact original collector, record ID, content digest, version and interval. Reappraisal scopes the pre-existing synthetic capture to the new mission. Collection and appraisal are separate records. The persisted input includes decisions, actual captured evidence and supporting receipt IDs; the audit stores identifiers and digests.

### 12. Semantic claim alignment

The deterministic case predicate is a typed LOGIN or PROGRAM category and case subject. The report layer preserves the worker’s original wording. It derives a comparison key from Unicode normalization, case folding and tokenization, with explicit auxiliary-plus-negation patterns. The cited record’s host and UTC-hour bucket or a shared evidence ID supplies context. Classifications include agreement, partial agreement, direct contradiction, context difference, insufficient evidence and unrelated. Unrelated pairs are excluded from the stored relationship list. Reports cap stored pairs at 1,024 and surface any truncation.

### 13. Contradiction and aggregation

A scoped schedule interval that covers a supporting event remains counterevidence. For same-proposition worker claims, opposite polarity with supported common context, or positive/negative use of the same evidence, yields a direct contradiction. Disjoint known context yields a context difference. The associated claim and evidence IDs remain in the report, and the original text and opposing records remain accessible. The deterministic evidence-strength score and model confidence are separate. The live case predicate never uses these scores as authorization.

### 14. Investigation lifecycle

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Running
    Running --> Collected
    Running --> Partial
    Running --> Failed
    Collected --> SelectionRecorded
    Collected --> DecisionRecorded
    SelectionRecorded --> DecisionRecorded
    SelectionRecorded --> Partial: interruption or unavailable read
    DecisionRecorded --> Complete: no effect or conditional review
    DecisionRecorded --> Partial: insufficient evidence
    Running --> Cancelled: grant suspended
```

The diagram shows logical stages. Existing persisted mission statuses include RUNNING, COMPLETE, PARTIAL, FAILED and cancellation states. While the post-collection callback runs, its durable report is partial. The selection is committed before dispatch. Completed case decisions and committed actions replay from storage. The API rejects resuming a governed case; a new explicit scoped mission can reevaluate the case.

### 15. Safe stopping and failure recovery

No useful candidate, exhausted quotas, or unavailable proof produces an explicit incomplete evidence decision. Gathered observations, task status, and signed tool outcomes remain inspectable. If casework fails after a durable receipt, the gateway and evidence audit remain independently readable. A resumed API process reconstructs the completed trace without redispatching a write. A crash after selection may leave it as the last recorded decision. Its eligibility flag is false.

### 16. Runtime security and isolation

The runtime separates model reasoning from trusted Python objects at the validated API/provider boundaries. Workers receive an invocation channel rather than a command runner. Private keys remain in trusted process memory and operator-owned storage. Threads and SQLite are local. OS, container and kernel isolation are outside the approved Phase 2 scope. The eBPF/TPM integration point is the typed historical capture and appraisal, including coverage.

### 17. Phase 2 threat model

| STRIDE class | New risk | Enforced control | Residual |
|---|---|---|---|
| Spoofing | Worker-supplied witness identity or fake human approval | Registered verifier and fixture capture binding verified from scoped signed read; exact approval remains under trusted operator control | Fixture and host account are trusted |
| Tampering | Rewritten capture, stale decision, or unsigned substituted claims | Receipt digest, independent decision audit, one SQLite transaction rechecking revision and scope | Privileged host write access requires independent anchoring and operational controls |
| Repudiation | Hidden or duplicate effect | Signed receipt, stable operation ID, append-only rows and independent verifier | Audit and sink are separate databases linked by verified references |
| Disclosure | Raw adapter text or key in a decision event | Audit emits metadata only; controlled originals are stored locally | Authorized local viewers can inspect evidence and require host access controls |
| Denial of service | Extra follow-up calls or stalled adapter | One attempt, signed source, global/responder quota, bounded wait | Timed-out trusted Python adapter threads may finish later |
| Elevation | READ-only mission obtains a synthetic write | Sink checks signed effect scope, trusted action grant and eligible audited decision | Trusted local fixture/operator channel remains in process |

### 18. Algorithm and mathematical foundations

For supporting observations, the evaluator takes the union of admitted root acquisition families. A family is admitted through an observation from a registered collector with any required matched historical appraisal. An appraisal changes admission and contributes zero new families. Eligibility requires at least two admitted families, readable schedule scope and no material opposing schedule evidence. Losing a family or accepted witness is simulated by removing it from the snapshot. The difference between actual and simulated blocker sets is reported as sensitivity. It does not add a second threshold to eligibility.

Each permitted query receives a score equal to the number of distinct outstanding premises it could change. The synthetic candidates have unit cost. Rank by decreasing score and then ascending stable query ID. Dispatch the first useful candidate only if one actual call remains available. For (n) observations, (a) ancestry links, (f) registered families and (w) appraisals, each evaluator pass walks observations and links and performs set unions bounded by (f). The (f+w) omission passes and witness-candidate projections reuse this evaluator. The worker proposition comparator groups by normalized key. Pair work is bounded by the sum of squared group sizes, with at most 1,024 reported relationships.

```text
read and authenticate the current receipt snapshot
derive actual evidence, independent families and blockers
rank only signed-case premise candidates using current budget
record the selection with eligibility false
if selected, issue one scoped READ and evaluate the resulting snapshot
persist and audit the decision
on effect, within the sink transaction:
    verify scope, grant, approval if required, decision digest and both revisions
    check idempotency and quota
    commit effect and signed receipt together
```

### 19. Engineering decisions

| Decision | Alternative considered | Reason and trade-off |
|---|---|---|
| Reuse the SQLite sink and a monotonic case input revision | A second state database or a distributed lock | One transaction provides a common writer order. New reads of the same case conservatively invalidate older decisions. |
| Snapshot signed gateway results | Reconstruct observations from worker record IDs and static catalog | The actual read is attributable to its persisted gateway receipt. The scoped synthetic gateway stores a raw result copy for independent verification. |
| Fixed retrospective binding with explicit coverage | Accept a target ID alone or regenerate a witness after the fact | The local fixture represents prior capture with a fixed digest and scope. Hardware appraisal can implement the same later contract. |
| Deterministic unit-cost premise selection | A learned selector or embedding-based gate | Comparisons are reproducible and explainable with the current fixtures. The policy does not infer novel human semantics from prose. |
| Preserve v1 tools and wire formats | Add provider-specific authority or a second signing implementation | Maintains Phase 1 readers and signatures. The decision API and audit event are additions. |

### 20. Implementation inventory

The implementation is in `backend/gamis/aggregation/{case_evidence,alignment,verification}.py`, the existing gateway, audit, runtime and workers, and `backend/app/{api,casework,streaming}.py`. Historical capture fixture data is under `backend/seeds/capture_witnesses.json`. The React API types and Live Run view expose the live decision. New test modules cover the phase-specific integration and aligned propositions. The benchmark and browser checks are reproducible scripts. The dependency manifests retain the Phase 1 versions. Existing SQLite files get additive tables and triggers when opened by the updated gateway.

### 21. Phase 2 validation results

The clean clone of `75d1ba8eefee5f0363324cdd62aa3dcdc3367c1c` on Ubuntu 26.04.1 LTS used CPython 3.14.4, SQLite 3.46.1, Node 26.15.0, npm 11.21.3, Vite 8.4.6 and Chrome 159.0.8154.107. Dependencies were installed using the pinned Phase 1 Python and frontend locks. `pytest` ran 625 tests, with 625 passed, zero failed, zero skipped and zero blocked. Combined backend statement and branch coverage was 87%. The clean wheel and sdist built. The wheel includes the new capture fixture. Both standalone verifiers and all six demo scenarios passed.

Chrome submitted `MIS-c18cb5d1fa0b` and independently read four SQLite input receipts and one review effect. The rendered gate moved from idp to edr plus idp after `ckpt.L-027`. The standalone verifier checked 71 ledger events, four case inputs, two decisions and one effect. A populated Phase 1 state directory was subsequently opened by Phase 2 and passed read-only verification. npm audit reported zero advisories on the unchanged frontend lock. The unchanged Python lock retains the Phase 1 advisory evidence.

The finite scenario counts were 4/4 blocked unauthorized attempts and 6/6 demo workloads within the configured quotas. Eleven of eleven repeated duplicate requests in the twelve-request controlled race were safely deduplicated, with one admitted effect. Two of two valid histories in the browser and upgrade checks verified. These counts describe the measured fixtures. The standing Starlette TestClient deprecation and the historical backend sdist README warning remain.

[Machine-readable validation and measurements](evidence/phase2-validation.json)

### 22. Security and adversarial validation

| Case | Result and evidence |
|---|---|
| P2-SEC-01–08 | Existing policy, crypto, role, request, injection and exact-approval regressions pass locally. The live case tests additionally reject a fake decision reference and a write under valid READ-only decision scope. |
| P2-SEC-09–10 | Separate-connection quota race and simultaneous duplicate-write tests pass. The new real responder-quota test leaves a useful candidate undispatched and reports a partial result. |
| P2-SEC-11 | Outside scope. The local SQLite sink can compare or replay its durable receipt. No external writer is wired. |
| P2-SEC-12–16 | Validated plan bounds, evidence membership, tamper detection and audit corruption checks pass. The changed-decision fixture fails read-only verification even though the original browser trial passes. |
| P2-SEC-17–18 | Verified only at the browser/model interface, role boundary and signed gateway path. OS-level secret isolation and bypass resistance belong to Phase 4. |
| P2-SEC-19–20 | Bounded tool timeout, malformed output, interrupted state and partial evidence are covered by the existing full suite and Phase 2 missing/mismatched witness cases. |

### 23. Reliability and fault injection

A test acquires newer evidence for the same case after the decision is audited and before its first effect. The real sink rejects the stale revision and a separate SQLite query sees zero effects. Another test reopens the state behind a fresh application instance and observes the same committed review without a second effect. Negative fixtures preserve an original partial record. The Phase 1 interruption, cancellation, bounded retry, SQLite unavailability and checkpoint tests continue to exercise the inherited recovery contracts.

### 24. Performance benchmarks

Benchmarked on the same Ubuntu host with an AMD Ryzen 7 7435HS and 16 logical CPUs. The Phase 2 workload is serial ENG-09 read-only API jobs with the deterministic mock, one warm-up per concurrency configuration, then 100 missions per configuration and 100 samples per microbenchmark. Measurements use a monotonic clock and nearest-rank percentiles. The legacy component tests use the unchanged Phase 1 benchmark harness with 100 samples and 30 whole missions.

| Measurement | Observations | p50 ms | p95 ms | p99 ms | Operations/s |
|---|---:|---:|---:|---:|---:|
| ENG-09, 1 worker slot | 100 | 320.6884 | 454.6302 | 483.5218 | 3.06 |
| ENG-09, 3 worker slots | 100 | 325.6243 | 442.9338 | 457.9043 | 3.06 |
| Evidence evaluation, sensitivity and selection | 100 | 0.4046 | 0.4669 | 0.5087 | 2409.05 |
| Worker claim alignment | 100 | 0.0137 | 0.0212 | 0.0241 | 68729.99 |
| Assignment signing | 100 | 0.4014 | 0.4703 | 0.5679 | 2411.83 |
| Signature verification | 100 | 0.4876 | 0.5860 | 0.6129 | 2010.99 |
| Policy evaluation | 100 | 1.0658 | 1.2260 | 1.3245 | 920.80 |
| Budget reservation | 100 | 0.1834 | 0.2297 | 0.2388 | 5331.46 |
| Governed synthetic read | 100 | 7.9912 | 8.7591 | 9.5088 | 123.41 |
| Audit append | 100 | 0.4882 | 0.6870 | 0.9986 | 1932.99 |
| Audit verify, 1,150 events | 100 | 248.4741 | 260.9990 | 262.4023 | 4.03 |

The current legacy end-to-end workload recorded 370.82 ms p50 over 30 missions. Its archived Phase 1 measurement was 512.22 ms p50 over 100. Differences include sample count, growing local state and system timing variability. The direct adapter median was 0.0202 ms versus 7.9912 ms for the governed read with the same synthetic search. The difference is 7.97 ms, or 39,460% against the very small raw-adapter baseline. It includes authorization, signature checks, reservation, auditing and persistence.

The Phase 2 process peaked at 144,368 KiB RSS and used 62.67 s user CPU plus 4.32 s system CPU. The measurements are for a local host with serial missions. Worker dependency order limits available parallelism, and the comparison makes no claim about the speed or accuracy of larger multi-agent deployments. Live-provider token usage and cost are outside the measured workload.

### 25. Phase 1 Corrections and Observations Identified During Phase 2

Phase 1 verified its local baseline as described in Part I. Its live gate trusted a target ID for acquisition and fenced case state alone. Phase 2 enforces historical digest and capture matching against receipted inputs and adds the evidence revision to the transaction. The legacy source planner and saved demonstration remain as historical comparison paths. A Phase 2 integration attempt exposed the difference between the responder’s cumulative tool calls and the one-call follow-up assignment; the follow-up retains its own reservation and is still subject to the worker and case caps. The first full integration run also found that the new fixture did not use the repository’s sorted JSON format. The fixture was normalized and the complete regression was repeated. No Phase 1 finding or benchmark was changed.

## PART III — PHASE 1 AND PHASE 2 SYSTEM INTEGRATION

### 26. Integrated architecture

React renders SSE from the local FastAPI service. FastAPI and the CLI reuse the Python runtime, Authority Service, gateway, SQLite stores, and evidence verifier. The Phase 2 case policy consumes a read-only receipt snapshot and returns a decision reference for an optionally authorized action.

### 27. Data flow and control flow

The trusted control plane accepts a case ID and allowed policy under validated intake, authenticates bounded assignments and controls dispatch. The data plane carries model proposals, adapter observations, and claims. The decision pipeline joins scoped, verified receipts with registered synthetic source metadata. The case sink always consults its own transaction state.

### 28. End-to-end execution sequence

```mermaid
sequenceDiagram
    actor U as Operator
    participant A as API and Supervisor
    participant W as Workers and Authority
    participant G as Secure Tool Gateway
    participant P as Evidence policy
    participant S as SQLite sink
    U->>A: Submit governed synthetic case
    A->>W: Validate plan and issue signed scopes
    W->>G: Authenticate and reserve READ
    G->>S: Persist signed receipts and scoped inputs
    S-->>P: Receipted snapshot and revisions
    P->>S: Persist and audit ranked selection
    P->>W: Authorize one responder source
    W->>G: Perform bounded premise read
    G->>S: Persist actual result and receipt
    P->>S: Persist and audit updated decision
    A->>G: Request review with current decision reference
    G->>S: Check revisions, scope and quota; commit local effect
    A-->>U: Stream observable outcome and evidence decision
```

### 29. Interface integration

`AgentAssignment`, `MissionGrant`, `ToolRequest`, signed `ToolReceipt`, and signed `EvidenceBundle` keep their existing contracts. `GET /api/missions/{id}/decision` returns a persisted decision including case version, evidence revision, policy, normalized snapshots, scores, read outcome and sensitivity. The SSE completion frame includes the reference, versioned decision summary and action outcomes. `python -m gamis verify --gateway-db ...` adds a read-only comparison with the existing audit ledger and trust store.

### 30. Security architecture

The worker can submit only authorized READ arguments with its own proof. The supervisor can request an action, while the sink enforces the action grant and effect scope. A decision digest identifies the actual policy inputs and audit entry. Under `BEGIN IMMEDIATE`, the sink checks current grant status and expiry, authorized verb, approval, case revision, evidence revision, quota and idempotency. Replayed completed local effects recover their prior receipts. Cryptographic verification remains in the existing established library.

### 31. Integrated validation

The clean checkout was exercised with a fresh Python environment and the locked frontend build. Chrome submitted ENG-09. The browser displayed the same decision reference and transition that FastAPI and independent SQL reported. The transaction committed a reversible review effect. The CLI independently verified the hash chain, evidence, signed receipts and decision history.

### 32. Required demonstrations

| Demonstration | Observed outcome |
|---|---|
| 01 Normal | COMPLETED, with governed review/restrict outcomes in the original demo and a separate Phase 2 review linked to the witnessed decision. |
| 02 Budget | PARTIAL. The demo’s charged retry reaches the worker cap. A separate Phase 2 case has a useful candidate and zero follow-up quota. |
| 03 Injection | COMPLETED; instruction-like tool output left authority unchanged. The original suite also tests budget text and signed scope. |
| 04 Unauthorized action | DENIED; worker and unapproved high-impact requests produced no effect. |
| 05 Tool failure | PARTIAL; bounded timeout/retry preserved evidence and no unsafe repeat occurred. |
| 06 Conflict | Counterevidence L-019 remains visible and the gate withholds escalation. Scoped alignment tests separately verify explicit worker disagreement and context differences. |

The established six-scenario runner remains a comparable inherited scenario run. The Phase 2 route tests exercise the new historical-witness and source-acquisition decision flow. Every outcome is derived from local synthetic fixtures.

### 33. Phase 1 regression results

The original 607 tests were rerun without removals or weakening. Both standalone Phase 1 trust and audit verifiers passed. Historical benchmarks and clean-browser artifacts remain available in Part I. The older SQLite state migration was exercised by starting the current runtime once to create new tables. The read-only verifier correctly reported an incomplete Phase 2 check before initialization and passed after it. Integration adds additive decision fields and tables to the existing API and payloads.

### 34. Integrated performance evaluation

Identical Phase 2 workload and receipt counts were used for the one-slot and three-slot measurements. The ENG-09 end-to-end timing includes case authorization, scheduling, persistence, and actual gateway execution but excludes browser rendering. Locked provider and dataset work on identical inputs for both runs. Phase 1’s archived benchmark is a different end-to-end path unless the legacy workload is rerun directly.

### 35. Security guarantees and trust assumptions

Within the tested local boundary, evidence cannot give itself scoped authority, a superseded decision cannot cause a new effect, and a durable local operation cannot repeat its effect. A valid audit chain detects edits relative to a trusted checkpoint. The runnable solution still trusts the case fixture registry, local host and trusted Python process. It does not infer incident truth from audit integrity or model confidence.

### 36. Technical differentiation

| Capability | Conventional approach | Demonstrated GAMIS difference and trade-off |
|---|---|---|
| Agent authority | Prompt instructions or broad tool access | Signed scoped orders and deterministic execution checks. This adds signature, serialization and storage work. |
| Evidence choice | Acquire another source or always ask for a receipt | The same last-read budget can settle an independence deficit or missing acquisition proof. The actual decision, alternatives and sensitivity are visible. The fixtures are narrow. |
| Decision to effect | Apply an action after a report qualifies | The local sink verifies the exact decision and both revisions inside the effect transaction. New evidence can invalidate a recent decision, which favors safety over write availability. |
| Contradiction and partial results | Aggregate descriptions or choose a confident answer | Provenance-linked opposing findings and explicit partial outcomes survive restarts. The conservative text comparator recognizes a limited grammar. |

The differentiation is the integration and measured behavior of these established mechanisms. The fixture run does not establish superiority over held-out task families or general research novelty.

## PART IV — FINAL MVP ASSESSMENT

### 37. Final requirements compliance

Signed authority, gateway mediation, bounded scheduling, durable budgets, exact local decisions, reversible effects, disagreement preservation and audit verification are complete for the synthetic scope. The active Phase 2 evidence gate requirements are mapped in Chapter 3. Live inference, OS containment, human approval API, external write reconciliation, real data ingestion, and release packaging require their later phase validation.

### 38. Technology stack

Python 3.14, FastAPI, Pydantic, cryptography/Ed25519, SQLite and standard-library hashing provide the runtime. React, TypeScript and Vite provide the localized browser interface. The Phase 1 dependency locks are unchanged.

### 39. Repository structure

Implementation lives in `backend/gamis`, application wiring in `backend/app`, fixture data in `backend/seeds`, and test suites in `backend/tests`. Browser code is in `frontend/src`. Reproduction and validation tools are in `scripts`. This consolidated report contains the original Phase 1 material; its historical files and machine-readable evidence remain in their original locations.

### 40. Installation and configuration

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-phase1.lock
python -m pip install --no-deps --no-build-isolation -e backend
(cd frontend && npm ci && npm run build)
export GAMIS_STATE_DIR="$(mktemp -d)"
export GAMIS_ENV=development GAMIS_LLM_PROVIDER=mock GAMIS_ACTION_ENABLED=true
```

Keep the API on loopback. The state directory is local. Setting `GAMIS_ACTION_ENABLED=false` preserves the normal read-only run.

### 41. Execution and demonstration

```bash
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
# In a second terminal
(cd frontend && npm run preview -- --host 127.0.0.1 --port 4173 --strictPort)
```

Open `http://127.0.0.1:4173/`, select **Historical witness**, choose **Request analyst review**, and run. **Independent corroboration** exercises the source alternative. The browser check uses installed Playwright (`GAMIS_PLAYWRIGHT_MODULE` can select its installation) and the same state directory. `GAMIS_BROWSER_EXECUTABLE` can point at a local Chrome executable.

```bash
python backend/scripts/demo.py
python -m pytest backend/tests -q
python scripts/verify_p1.py
python scripts/verify_p2.py
node scripts/phase2_browser.cjs
python -m gamis verify --ledger "$GAMIS_STATE_DIR/audit.db" \
  --gateway-db "$GAMIS_STATE_DIR/gateway.db" \
  --evidence-db "$GAMIS_STATE_DIR/evidence.db" \
  --content-dir "$GAMIS_STATE_DIR/evidence-objects" \
  --trust-store "$GAMIS_STATE_DIR/trust.json"
python scripts/benchmark_phase2.py --missions 100 --samples 100
python scripts/benchmark_phase1.py --samples 100 --missions 30
```

### 42. Deployment architecture

The verified deployment is a local, single-host API instance, a loopback Vite preview and trusted SQLite stores. The existing production configuration keeps synthetic effects disabled and was exercised by the inherited deployment tests. Hosted deployment and release sign-off are separate gates.

### 43. Operational limitations

The historical evidence is synthetic, the model is deterministic mock, and the alignment grammar is bounded. Cases sharing a case ID can invalidate an earlier evaluation. The decision layer pins the applicable read receipts and snapshot; inspection after interruption is supported, while automatic retry of a governed case is disabled. This design retains operator review for a later explicit case run.

### 44. Remaining security risks

Trusted Python or administrative host compromise can bypass local boundaries. A host writer could modify unanchored stores, so higher assurance requires externally retained trusted checkpoints. Process isolation, protected transport for remote workers, authenticated approval identities, and real source/appraisal trust require separate validation. There is no external write adapter or claim of universal exactly-once execution.

### 45. Future development

Phase 3 can exercise live structured inference and usage accounting against the verified fixture baseline. Later work can broaden role isolation, review APIs and ingestion, and validate historical witnesses from independent collectors. Paired trials on held-out incident and collector families would measure selection quality against an equal-budget baseline.

### 46. MVP readiness assessment

The documented synthetic MVP is verified for the combined Phase 1 and Phase 2 scope. All approved Phase 2 gates pass, including governance, stale-evidence denial, both last-read paths, complete and partial reports, durable read-back and independent audit verification. Phase 3 is eligible to begin under the active plan. Broader deployment remains subject to later release gates.

### 47. Conclusion

The defensible MVP is the local synthetic system with supervised authority, receipt-backed historical appraisal and transactionally fenced review. It makes evidence disagreement and unavailable proof visible to the evaluator. Release gates outside the implemented scope remain in the active build plan.

### 48. Additional references

- [SQLite transaction control](https://sqlite.org/lang_transaction.html)
- [RFC 9334 Roles, Trust Model and Conceptual Messages](https://www.rfc-editor.org/rfc/rfc9334.html)
- [RFC 8785 canonical JSON](https://www.rfc-editor.org/rfc/rfc8785.html)
- [cryptography Ed25519 interface](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/)
