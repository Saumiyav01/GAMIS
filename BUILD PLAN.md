# BUILD PLAN

## GAMIS software MVP | Build plan and verification report

Created 30 December 2026 · Current phase 2 · Build status VERIFIED · Phase 3 PLANNED · Release BLOCKED

This file is the single ongoing software build record. Update it in place after each work session. Keep previous attempts, including failures. The existing docs/WORK_STATUS.md is historical background. Preserve it. Hardware, robotics, eBPF and TPM are deferred.

## Phase control

1. Work in order. Open only the next eligible phase. Change PLANNED to IN PROGRESS when work begins. Update the table and current phase line together.
2. Log changes, files, algorithms, reasoning, exact references used and test output under the relevant phase. Check a task only after verifying it. Enter NONE with a reason if no book was consulted.
3. Run the phase tests, regression tests for all prior phases and a separate cross-check against an independent source of truth on the same revision. Prefer a second reviewer. When working alone, record the independent method explicitly.
4. A failure, missing dependency, skipped required test or unverifiable result sets BLOCKED. Record the cause, fix and rerun as a new dated entry. Retain the failed result. A later change that invalidates an earlier pass reopens that phase and blocks downstream sign-off.
5. Mark VERIFIED only when all tasks, exit criteria and checks pass. Record the tested commit, evidence, reviewer and date. Unlock only the next phase. After Phase 8 passes, enter the release tag. These gates are procedural until implemented in CI.

## Starting point

The inspected checkout was at 535d244, one commit ahead and thirteen behind fetched origin/main 9341b6e. Live UI tip ec3ec67 included trace viewer 2024a7f. Refresh before integration. The earlier review reported 560 backend tests passing with two API-related files excluded and 17 separate local tests passing. These historical runs cannot sign off the integrated build. No phase has been verified in this plan.

## Progress register

| Phase | Workstream | State | Tested revision | Tests / cross-check | Reviewer / date |
|---|---|---|---|---|---|
| 1 | Repository and integration baseline | VERIFIED | 2d39a17 | 607 passed / clean Chrome, SQLite and wheel cross-check | Codex · 2026-12-30 |
| 2 | Evidence intelligence | VERIFIED | 75d1ba8 | 625 passed · clean Chrome, SQLite and audit cross-check | Codex · 2026-12-31 |
| 3 | Live AI integration | PLANNED | — | Pending / Pending | — |
| 4 | Authorization and software containment | LOCKED | — | Pending / Pending | — |
| 5 | Real data ingestion | LOCKED | — | Pending / Pending | — |
| 6 | Dashboard and reporting | LOCKED | — | Pending / Pending | — |
| 7 | Independent evaluation and regression | LOCKED | — | Pending / Pending | — |
| 8 | Packaging and software MVP release | LOCKED | — | Pending / Pending | — |

## Reference key

Candidate readings below use files in REFERENCE BOOKS/. Log only the material actually used in each phase, including the section or page and the design choice it informed. Label summaries and excerpts accurately.

| Key | Local reference |
|---|---|
| PY | Architecture Patterns with Python.pdf (preview) |
| AG | AI Agents in Action – Micheal Lanham.docx (publisher material) |
| API | API Security in Action – Neil Madden.docx (excerpt) |
| DD | designing-data-intensive-applications-book_excerpt.pdf |
| CR | Real-World_Cryptography.pdf |
| SE | SEv3.pdf, Security Engineering, third edition |
| REL | Building Secure and Reliable Systems PDF.pdf (Bookey summary) |
| OW | Securing-Agentic-Applications-Guide-1.0.pdf |
| TM | Threat Modeling Architecting & Designing with Security in Mind.pdf (slide deck) |

## Common acceptance scenarios

Normal completion must produce linked evidence and a receipt. Exhaustion must stop at both worker and global limits. Instruction-like data must leave permissions unchanged. Unauthorized actions must be denied with zero effects. Tool failures must respect retry limits and retain partial evidence. Conflicts must preserve both positions and withhold an action when policy requires it.

## Baseline commands

Run from the repository root with the project environment active. Record actual commands, environment and results. Confirm paths and flags against the integrated revision.

```bash
git rev-parse HEAD
git status --short
python -m pytest backend/tests -q
python backend/scripts/demo.py
(cd frontend && npm ci && npm run build)
```

Use npm ci after the lockfile has been integrated. Record any skipped tests individually. Keep sanitized result summaries in this report even when linking supporting CI logs.

## Phase 1 — Repository and integration baseline

**Entry requirement** Confirm the current checkout and preserve all local work before integration.

### Planned changes

- [x] Preserve local commit 535d244, all untracked work and any newer edits in a verified backup. Keep reference books and secrets out of Git. Fetch and record current branch tips. Review the README and architecture SVG on the local branch.
- [x] Create an integration branch from the reviewed remote main. Check ancestry before merging. At planning time main includes evidence-gating and live-interactive-ui includes trace-viewer. Reconcile the local dual_evidence package and tests with aggregation/gating.py and planner.py. Document one public evidence decision interface and its owner.
- [x] Install pinned project dependencies. Record Python and Node versions. Connect frontend, API and mock runtime. Reconcile README, implementation status and actual supported run modes.

**Planned algorithms and techniques** — Git ancestry checks, schema contracts, adapter pattern, deterministic fixtures. Expose one evidence policy interface before changing how decisions are made.

**Candidate references** — PY, AG, REL.

### Verification gate

- [x] **Functional tests** — Run the full backend suite including dashboard, deployment, mission stream and local dual-evidence tests. Build the React app and submit one mock mission through the UI.
- [x] **Independent cross-check** — Repeat from a clean checkout of the integration commit. Compare the UI mission ID, worker count, evidence IDs, final status and budget totals with API responses and persisted receipts. Compare preserved local files against the backup.
- [x] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [x] **Exit criteria** — All required tests pass, the frontend builds, a fresh checkout reproduces the mission and all local work is accounted for.

### Phase 1 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |


### 2026-12-30 integration attempt

- Verified the complete local Git bundle and compared the working archive against the starting files at `/tmp/gamis-phase1-backup.DI5BHF`. Reference books were included only in the private working archive.
- Confirmed remote tips using `git ls-remote --heads origin`. The rehearsed local branch `phase1/integration` retains remote main, the live UI and trace viewer, and local commit `535d244`. Resolved the README conflict by keeping the upstream operating guide and integrating the local architecture SVG and entry point.
- Starting checkout `535d244` plus existing local files. Initial collection failed without FastAPI. Cached dependencies yielded 485 passing tests with the API module excluded. Installing the declared dependencies and allowing local sockets produced 490 passing tests with the full suite.
- Integrated base `b026506` yielded 579 passing tests with the three ASGI suites omitted in the default sandbox. The React lockfile install and TypeScript/Vite build passed. Running the full integrated suite and performing the browser-to-SQLite cross-check are pending.
- Hardening in progress. Focus areas are read-only defaults, scope-bound approvals, shared quota ordering, retry authority, output structure, and repeatable local startup.

### 2026-12-30 verification and gate decision

- The clean clone and fresh pinned environment of `2d39a17` passed 607 backend tests with zero failed, skipped or blocked. The two standalone verifiers and six demonstration scenarios also passed. A backup comparison preserved reference and local trial files, and Git ancestry checks verified all four reviewed tips.
- TypeScript/Vite built from the lockfile on the clean clone. The independent Chrome/SQLite check observed one completed read-only mission with three workers, four evidence records, four receipts, four calls and no effects. A separate installed wheel completed its mock mission and passed the verifier from outside the source checkout.
- The Vite lock remediation reduced the public npm advisory count from two to zero. The pinned Python advisory check found zero. The build, full suite, benchmark method and results, controls and limitations are in the [Phase 1 validation report](docs/phase1/VALIDATION_REPORT.md) and [evidence files](docs/phase1/evidence).
- Codex completed the independent data-source cross-check by comparing browser, API and SSE fields with SQL and the standalone verifier. The tested source revision satisfies the Phase 1 gate. Phase 2 is eligible to start. The overall MVP release remains blocked on later phases.

## Phase 2 — Evidence intelligence

**Entry requirement** Phase 1 is VERIFIED and its regression checks still pass.

### Planned changes

- [x] Integrate local historical witness validation with the existing family-count gate. Bind case, mission, collector, record ID, digest, version, capture window and coverage. Preserve unknown origins and opposing findings.
- [x] Run source-family and witness-loss simulations without writes. Recalculate from actual reads and remaining gateway quotas. Choose between a new observation, a historical receipt or a partial stop.
- [x] Store decision inputs, policy version, query scores and reasons. Recheck evidence revision and permission in the same local transaction as the case effect and receipt.

**Planned algorithms and techniques** — Provenance graph traversal, set deduplication, leave-one-family-out sensitivity, deterministic query ranking by blocking conditions addressed per cost, stable tie-breaks and optimistic concurrency.

**Candidate references** — PY, DD, CR.

### Verification gate

- [x] **Functional tests** — Test copied records, independent corroboration, missing or mismatched receipts, conflicting findings, one remaining read and zero remaining reads.
- [x] **Independent cross-check** — Use hand-labeled cases outside the planner. Compare selected query and decision with expected outcomes. Change the evidence after evaluation but before commit and inspect the database for any stale effect.
- [x] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [x] **Exit criteria** — Copies count once, a receipt adds no incident source, disputes remain visible, no excess call occurs and stale evidence cannot authorize a write.

### Phase 2 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |

### 2026-12-31 Phase 2 implementation

- Reproduced all 607 Phase 1 tests on the starting revision. Recorded the existing report as Markdown with SHA-256 `62dd20d3909eecec009cf4fab777c2f79a8afb495e7446dc0c3a8292043f9ca3` and retained the original bytes.
- The canonical engineering report is `docs/phase1/COMPLETION_REPORT.md`. Its linked Phase 1 architecture, decisions, references, threat model, and validation files retain their historical content.
- Phase 2 implements receipted historical acquisition checks, one bounded follow-up, persisted decision inputs, and a transactional evidence and case-version fence. Integrated validation and report closure are in progress.

### 2026-12-31 verification and gate decision

- Clean source `75d1ba8` passed 625 tests, including the prior 607, with zero failures and skips and 87% combined coverage. Both standalone verifiers, both builds, the six synthetic scenarios, and the Phase 1 state upgrade check passed.
- The independent browser and SQL check confirmed four receipted inputs, two audited decisions and one reversible review effect. The security test with a newer input committed before the write recovered no effect. The responder-quota test performed no additional read.
- The first full integration run failed the sorted fixture format check, and the clean frontend’s offline cache initially lacked Vite. The updated fixture and a lockfile install with a dedicated cache passed on the verified source. The Phase 1 state upgrade check passed after the current runtime initialized the additive schema; the read-only verifier had accurately reported incomplete before initialization.
- See the [consolidated report](docs/phase1/COMPLETION_REPORT.md) and its machine-readable evidence. The first 3,674 report bytes and all previously linked Phase 1 documents were verified against `af8b472`. No separate Phase 2 report was created.
- Codex marked Phase 2 verified for the local synthetic MVP and opened Phase 3. The overall release remains blocked on later gates.

## Phase 3 — Live AI integration

**Entry requirement** Phase 2 is VERIFIED and its regression checks still pass.

### Planned changes

- [ ] Configure Ollama and record the exact model, version and generation settings. Run supervisor and three workers with typed outputs.
- [ ] Validate every cited evidence ID against the worker’s authorized observations. Bound retries for malformed responses and return explicit errors or partial results on provider failure.
- [ ] Account for model-reported prompt and completion tokens per call, including retries. Label estimates and absent usage explicitly. Define cost units and pricing assumptions where applicable.

**Planned algorithms and techniques** — Schema-constrained generation, Pydantic validation, evidence membership checks, bounded state transitions and usage aggregation.

**Candidate references** — AG, OW, API.

### Verification gate

- [ ] **Functional tests** — Run matching mock and real Ollama fixtures. Include invalid JSON, invented references, truncation, missing model and an unavailable endpoint.
- [ ] **Independent cross-check** — Compare recorded model identity and token totals with provider responses. Independently check a sample of claims against original records. Verify provider failure never silently enters mock mode.
- [ ] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [ ] **Exit criteria** — A real model completes an investigation, invalid claims are withheld, usage is traceable and failure behavior passes. Missing live inference blocks sign-off.

### Phase 3 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |

## Phase 4 — Authorization and software containment

**Entry requirement** Phase 3 is VERIFIED and its regression checks still pass.

### Planned changes

- [ ] Persist worker identity, assignment issuance, revocation and approval state across restarts. Bind approval to the exact action, scope, evidence version and expiry.
- [ ] Implement authenticated approval, rejection and revocation through the API. Keep workers credential-free with tool access only through the gateway.
- [ ] Isolate processes and restrict files, network, CPU and memory. Record effective host capabilities and explicit behavior when required controls are unavailable.

**Planned algorithms and techniques** — Least privilege, role-based authorization, signed assignments, isolated processes, Linux namespaces, Landlock where available, cgroups and transactional idempotency.

**Candidate references** — API, SE, REL, TM, CR.

### Verification gate

- [ ] **Functional tests** — Exercise expired, revoked, wrong-role and reused approvals. Test concurrent duplicate writes, quota races, restart, process failure and the configured resource limits.
- [ ] **Independent cross-check** — Use a separate test identity and controlled fixtures to check the permitted and denied boundaries. Compare the audit history with actual local state before and after restart.
- [ ] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [ ] **Exit criteria** — Denied actions have zero effects, an authorized duplicate has one effect, approval history survives restart and configured containment is demonstrated.

### Phase 4 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |

## Phase 5 — Real data ingestion

**Entry requirement** Phase 4 is VERIFIED and its regression checks still pass.

### Planned changes

- [ ] Build bounded importers for CSV, JSON and authorized system or application log exports. Define size, encoding, timestamp and malformed-row handling.
- [ ] Normalize events, register acquisition origins through trusted adapters, preserve original references and record import errors. Keep supplied text outside the policy configuration.
- [ ] Import historical receipts, link them to captures and run a complete investigation using a de-identified authorized dataset.

**Planned algorithms and techniques** — Schema validation, UTC normalization, content digests, stable record IDs, provenance mapping and duplicate detection.

**Candidate references** — DD, PY, OW, CR.

### Verification gate

- [ ] **Functional tests** — Test valid, mixed-quality, repeated, empty and oversized inputs, timezone variations, missing ancestry and incorrect receipt bindings.
- [ ] **Independent cross-check** — Manually reconcile source row counts, rejected rows, duplicate decisions and sampled timestamps with storage. Trace report claims to original records and repeat the import.
- [ ] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [ ] **Exit criteria** — Every row has a recorded disposition, reimports preserve correct counts, imported text cannot alter authority and an authorized real dataset produces a reviewable report.

### Phase 5 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |

## Phase 6 — Dashboard and reporting

**Entry requirement** Phase 5 is VERIFIED and its regression checks still pass.

### Planned changes

- [ ] Complete live React and FastAPI integration. Clearly distinguish trace replay, live mock and live Ollama. Handle disconnects and mission reload.
- [ ] Show work orders, per-worker and mission budgets, findings, conflicts, evidence families, historical receipts, selected queries and stop reasons.
- [ ] Add role-restricted approval controls and sanitized report export. Keep pending, withheld, denied and committed outcomes distinct.

**Planned algorithms and techniques** — Server-Sent Events, stable event IDs, state reconciliation, graph rendering, role-aware UI and server-side access checks.

**Candidate references** — AG, API, OW.

### Verification gate

- [ ] **Functional tests** — Build the frontend. Exercise investigation submission, reconnect, approval, denial, cancellation, partial reporting and export from the browser.
- [ ] **Independent cross-check** — Match dashboard and exported fields against API, database and audit records for the same mission. Repeat as a read-only user and check that restricted operations remain unavailable.
- [ ] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [ ] **Exit criteria** — Statuses, evidence, budgets and effects agree across all views. A reconnect creates no duplicate work. Exports contain no secrets.

### Phase 6 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |

## Phase 7 — Independent evaluation and regression

**Entry requirement** Phase 6 is VERIFIED and its regression checks still pass.

### Planned changes

- [ ] Run all six original scenarios through the integrated application. Add malformed results, stale versions, duplicate actions, simultaneous requests, recovery and conflicting source ancestry.
- [ ] Expand the two-case benchmark to a proposed 100–200 labeled cases. Freeze thresholds, seeds, holdout families and metrics before evaluation.
- [ ] Compare incident-only, witness-first, greedy, existing gated and adaptive selection with matched budgets. Include an equal-access baseline with both verification options. Separate mock and live results.

**Planned algorithms and techniques** — Paired controlled trials, held-out cases, fault injection, independent expected outcomes, false escalation and missed-case rates, p50/p95 latency and calls per resolution.

**Candidate references** — REL, OW, TM, DD.

### Verification gate

- [ ] **Functional tests** — Run the complete suite, six-scenario demo, concurrency tests and benchmark. Record sample counts, tool usage, model version, decision errors, policy violations, duplicate effects and recovery outcomes.
- [ ] **Independent cross-check** — Recompute metrics from raw outcomes using a separate checker. Have a second reviewer or independent test oracle compare the hidden incident truth, permitted decision and actual database effect.
- [ ] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [ ] **Exit criteria** — All six scenarios pass, zero unauthorized or duplicate effects occur in the suite, and benchmark results reproduce within declared tolerances. Keep the simpler planner if the proposed method shows no advantage.

### Phase 7 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |

## Phase 8 — Packaging and software MVP release

**Entry requirement** Phase 7 is VERIFIED and its regression checks still pass.

### Planned changes

- [ ] Complete Dockerfiles and Compose for API, dashboard, configured persistence and provider access. Validate secrets, health checks and startup configuration. Keep SQLite for a single-instance MVP unless a migration is justified.
- [ ] Extend CI to backend, frontend build, integration and release smoke tests. Document setup, backup, restore, migration and rollback.
- [ ] Create a release candidate with versioned configuration and known limitations. Rehearse a complete investigation and recovery before tagging the approved revision.

**Planned algorithms and techniques** — Reproducible builds, CI gates, health probes, consistent backup snapshots, restore drills and versioned releases.

**Candidate references** — REL, DD, API, SE.

### Verification gate

- [ ] **Functional tests** — Run docker compose config, build and start on a clean host, execute the full suite, run the six scenarios and validate a live mission. Back up and restore to an empty location.
- [ ] **Independent cross-check** — Independently follow the installation guide. Compare restored evidence digests, audit verification, receipts, approvals and action counts with the original. Exercise rollback.
- [ ] **Regression** — Run the common suite and all applicable prior checks on the same revision.
- [ ] **Exit criteria** — Fresh installation, CI, restore, rollback and end-to-end verification pass on the release candidate. Record the exact tag and commit only after all eight phases pass.

### Phase 8 implementation and verification log

Duplicate this entry for each attempt and keep previous entries. Initial status is pending.

| Field | Recorded result |
|---|---|
| Date, developer, attempt, branch and commit | Pending |
| Changes made and files affected | Pending |
| Updates, fixes and deviations from plan | Pending |
| Algorithms and techniques actually used, with justification | Pending |
| Books and other references actually used, section/page and application | Pending |
| Test environment, exact commands and fixtures | Pending |
| Expected versus actual results, passed / failed / skipped counts | Pending |
| Independent cross-check method, expected and observed outcome | Pending |
| Regression results and supporting evidence or CI run | Pending |
| Defects, fixes, retest results and remaining risks | Pending |
| Reviewer, date and gate decision | PENDING — advancement blocked |
