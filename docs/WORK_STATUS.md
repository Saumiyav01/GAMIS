# GAMIS work status

Append a dated entry after each GAMIS work request. Record what changed, what was verified, and what remains. Keep earlier entries as written.

## 2026-12-27 — Dual-evidence foundation

**Request.** Begin building from the dual-evidence architecture and local reference books. Preserve the existing project and start a running work report.

**Delivered.** Added the `gamis.dual_evidence` package alongside the existing runtime. Its typed case snapshot represents a single disputed claim with observation ancestry and separate appraisals of historical captures. The evidence policy counts registered acquisition families, preserves contrary findings, and checks the witness binding against the record, digest, collector, capture version, time window, case, and mission. Family-loss and witness-loss simulations expose changes to policy premises. The read planner ranks permitted follow-ups from pre-read metadata and breaks ties by query ID. The in-process trial dispatches at most one selected read per invocation and returns typed before-and-after evidence decisions with the read outcome and candidate assessments.

**References applied.** The project architecture defines the source-versus-witness budget, historical binding, sensitivity checks, and worked cases. The domain modeling and service layer chapters of *Architecture Patterns with Python* informed the separation of policy from adapter dispatch. Its Unit of Work chapter informs the pending transactional write. The least-privilege section of the local *Building Secure and Reliable Systems* reference informed the explicit permitted-query input to the trial. [Project architecture](<../GAMIS dual-evidence architecture.md>) · [Architecture Patterns with Python](<../REFERENCE BOOKS/Architecture Patterns with Python.pdf>) · [Building Secure and Reliable Systems](<../REFERENCE BOOKS/Building Secure and Reliable Systems PDF.pdf>)

**Verified.** On Python 3.14, 17 focused tests passed for copied ancestry, historical bindings, coverage loss, unknown origin, alternative derivations, deterministic selection, zero quota, single-attempt failure handling, and positive and contrary outcomes. The backend run passed 485 tests with `test_api_dashboard.py` excluded. The full run stopped during collection because FastAPI was unavailable and package downloads could not resolve the package index. Cached wheels supplied Pydantic and pytest in a temporary local environment.

**Current limits.** Evidence eligibility comes from trusted in-process inputs. The trial's one-read limit applies to each invocation. Selected outcomes and sensitivities are available through the Python package. Remaining MVP work includes stored case reads, persistent broker quotas, signed authority integration, a version-checked transactional review flag and receipt, and durable reporting. A paired benchmark, Linux observation, and independently retained checkpoint validation are later phases. A counterevidence finding remains unresolved in this first slice.

**Entry point.** Call `gamis.dual_evidence.workflow.run_read_trial` with a validated case snapshot, registered families, permitted query descriptors, and a trusted reader. The focused test command from the project root is `python -m pytest backend/tests/unit/test_dual_evidence.py -q`.

## 2026-12-30 — Phase 1 integration and verification

Integrated the reviewed upstream main, trace viewer and Live Run with the local ancestry and evidence trial. Hardened default policy, exact local approval, case quotas, retry authority and adapter output handling. Built the backend and React app, passed 607 tests and both verifiers, and reproduced a complete mission in Chrome with independent SQLite read-back from the clean clone of 2d39a17. See the [Phase 1 completion report](phase1/COMPLETION_REPORT.md).

## 2026-12-31 — Governed evidence intelligence

Integrated the historical capture and independent-source paths with the existing signed worker and gateway flow. Stored and audited versioned decisions, fenced the reversible local effect against newer evidence, and independently verified the clean Chrome mission, 625 tests and the existing six demonstrations. The [consolidated engineering report](phase1/COMPLETION_REPORT.md) appends the implementation, integration and assessment.
