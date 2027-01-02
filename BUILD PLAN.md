# BUILD PLAN

## GAMIS software MVP | Build plan and verification report

Created 30 December 2026 · Current phase 6 · Build status VERIFIED · Phase 6 VERIFIED · Release BLOCKED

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
| 3 | Live AI integration | VERIFIED | a368cc9 | 645 backend checks passed · two live cases · independent token, evidence, and effect verification | Codex · 2026-12-31 |
| 4 | Authorization and software containment | VERIFIED | 3255aad | 669 backend checks · independent approval and ledger verification · two live cases with contained workers | Codex · 2026-12-31 |
| 5 | Real data ingestion | VERIFIED | 629cba6 + tested worktree fingerprint | 694 passed · real Loghub/Ollama · independent SQLite and audit checks | Codex · 2027-01-01 |
| 6 | Dashboard and reporting | VERIFIED | 5823a4f + tested worktree fingerprint | 704 passed · Chrome and live Ollama · independent SQL/audit | Codex · 2027-01-02 |
| 7 | Independent evaluation and regression | PLANNED | — | Eligible following the Phase 6 gate | — |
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

#### 2026-12-31 · Discovery and first live attempts

- Initial checkout was clean on `phase1/integration` at `a1eb4ae`. Reviewed the repository instructions, the README, the Phase 1–2 reports, the live and mock providers, the three existing worker roles, the gateway, SQLite stores, and recovery tests. No applicable `AGENTS.md` was present.
- The initial full backend run yielded 624 passed and one failure in `test_mock_mission_api_integration_and_dashboard_contract`. An active API job exposed a persisted `PARTIAL` recovery checkpoint as a terminal result. Status now remains active while its in-memory job finalizes. The full baseline rerun after that fix yielded 625 passed. Governed recovery still requires a new scoped mission.
- Official CPU-only Ollama 0.40.26 started in temporary storage. Its model pull failed when the signed blob redirect attempted IPv6 on this host. The public manifest and model blobs were downloaded over IPv4 and the SHA-256 and byte length of each blob were verified before installation in the temporary model store.
- An initial HTTP implementation used `Request.method`, which is unset for inferred GET/POST. It was corrected to use `Request.get_method()`. Initial strict-mode Pydantic verification also rejected JSON arrays for established tuple fields, so the adapter uses the existing strict scalar and forbidden-extra validation with JSON collection conversion. The focused rerun then passed all 17 prior adapter and provider-integration checks.
- The first live planning call emitted correct role IDs but omitted `depends_on`. Both attempts were rejected. The live schema now requires that field and exactly three tasks before the deterministic plan checks. A subsequent planning and Research call succeeded, but Analysis failed its scoped output checks on both attempts. Its dependent Verification task was skipped and only completed Research findings were retained. The next change constrained model-visible evidence IDs to the call's available aliases and shortened the requested claim. Application-side reference validation remains mandatory.

#### 2026-12-31 · Phase 3 implementation and validation

**Follow-up attempts.** The nested output retest still produced truncated claims and invalid citation arrays. Moving to a compact single-claim response removed collection-shape ambiguity, and the next live trial detected confidence outside the schema range. The explicit confidence choices and format example let the agents complete both cases on `9b3a801`. ENG-07 withheld effects and ENG-09 recorded one review, with 4,258 and 4,242 provider-reported tokens respectively. Manual review rejected the first ENG-07 final inference that the login failed because the checkpoint contradicted it. L-018 records a successful endpoint logon, while L-020 witnesses that record. The correction added observation-specific instructions and labels every live interpretation `UNVERIFIED` in the evidence report. Deterministic contradiction and policy decisions still use signed observations. The corrected code was committed as `a368cc9` before the last full regression run.

**Implementation.** The supervisor uses Ollama to propose the existing three-task dependency chain and to consolidate worker findings. The Research, Analysis, and Verification workers analyze only observations collected by their signed READ assignments. The bounded premise worker reuses the Verification role. The authority service issues assignments, the gateway authorizes and receipts tools, and the existing evidence policy evaluates case effects from signed inputs and the current evidence revision. Models receive neither tool handles nor storage access. No new package dependency was added.

| Area | Implementation and verification |
|---|---|
| Provider boundary | `backend/gamis/llm/provider.py` accepts numeric loopback or normalized `localhost` HTTP(S) origins. Direct HTTP avoids environment proxies and redirects. A connect timeout and a monotonic request deadline cover the bounded response. Model availability uses the local catalog and excludes advertised cloud models. Requests require a complete response from the selected model. `test_ollama_provider.py` covers unavailable instances, redirects, model identity, response errors, and timeout. The trusted local daemon ran with its cloud features disabled. |
| Structured reasoning and scope | `backend/gamis/agents/models.py`, `supervisor.py`, `workers.py`, and `backend/gamis/llm/scoped.py` constrain generation and independently validate with Pydantic. Live output uses one structured claim per stage and three uncalibrated confidence choices (`0.25`, `0.5`, `0.75`). Alias membership is checked in linear time in the number of citations against a call-local dictionary. The application maps aliases back to the persisted IDs and binds them to the original assignment, worker, and mission. Existing signed bundles, opposition and source-family validators remain on the same path. The extra output constraints remain outside the policy engine and cannot authorize operations. |
| Attempt admission and usage | `backend/gamis/agents/orchestrator.py` and `backend/gamis/llm/scoped.py` use a SQLite `BEGIN IMMEDIATE` transaction per inference attempt for admission, budget update, and the durable `STARTED` row. An attempt reserves effective context plus output limit. All concurrent workers and the supervisor share the mission allowance, and worker allowances include both assignment and mission-wide identity limits. If both provider counts are known, settlement charges their sum, including rejected outputs. Partial, unavailable, or interrupted usage retains the reservation. A UTF-8 byte estimate divided by four is used only for prompt admission. Provider counts establish accounting, not a local tokenizer estimate. No inference API price is assigned. [SQLite transaction documentation](https://www.sqlite.org/lang_transaction.html). |
| Failure and recovery | The configured retry limit applies to invalid and truncated responses and transient provider failures. The worker scheduler avoids retrying a live inference error a second time outside that limit. Tool failure behavior remains under the gateway and scheduler contracts. Failed cases preserve prior collected evidence and durable decisions. A scoped premise attempt during case finalization requires the signed premise scope and the active grant. A process-exit test leaves an unsettled reservation after the provisional decision and verifies that a new scoped mission is required. |
| Reporting | `backend/app/api.py` exposes `GET /api/missions/{mission_id}/inference`. It returns per-attempt agent, model, catalog digest, daemon version, retry index, status, latency in milliseconds, and nullable reported token counts. It aggregates charged and reported usage at mission and agent scope. An active API job now hides its internal `PARTIAL` recovery report until finalization. `backend/.env.example` documents the timeout and generation cap. No raw output, prompt, private key, or hidden model reasoning is written to the attempt records. |

**Files.** Added `backend/gamis/llm/scoped.py`, `backend/tests/integration/test_phase3_inference.py`, and `scripts/verify_phase3.py`. Modified the provider, runtime, agent models, scheduler, supervisor, worker, API, and `.env.example`, plus the existing Ollama, mock transport, and API regression tests. README settings landed in the concurrent README commit `f652eed`, alongside the user's diagrams. No reference document or Phase 1–2 report was changed.

**Local references and cross-checks.** PDF page numbers are file pages. The supplied DOCX files have no stable page numbering.

| Source actually consulted | Engineering use and verification |
|---|---|
| Micheal Lanham, *AI Agents in Action*, `AI Agents in Action – Micheal Lanham.docx`, publisher excerpt, “Collaborative multi-agent systems,” Figure 1.2 and chapter 1 §§1.4–1.5 | Kept a central supervisor with distinct Research, Analysis, and Verification roles and a separate typed proposal path. Verified that each role is invoked and each output attributed in `verify_phase3.py` and the adapter integration tests. |
| OWASP, *Securing Agentic Applications Guide* v1.0, `Securing-Agentic-Applications-Guide-1.0.pdf`, pp. 39–42, 52–54, 58–59 and 72–76 | Applied the central-orchestrator trust boundary, least privilege, untrusted response validation and runtime observability. Exercised injection, unavailable citations, unexpected action fields, and deterministic permission and budget controls. |
| Neil Madden, *API Security in Action*, `API Security in Action – Neil Madden.docx`, chapter 1 excerpt §§1.4.1–1.4.3 and 1.5.2–1.5.5 | Defined the loopback HTTP trust boundary and explicit status handling. Kept rejection details out of raw provider responses and tracked outcomes with correlated metadata. Tested timeout, redirection, model identity and absent endpoints. |
| Martin Kleppmann and Chris Riccomini, *Designing Data-Intensive Applications*, `designing-data-intensive-applications-book_excerpt.pdf`, second-edition excerpt pp. 73–76, “Unreliable Networks” and “Timeouts and Unbounded Delays” | Treated provider timeout as uncertain usage. Conservatively retained the reservation when telemetry is incomplete. Tested across independent SQLite connections and after process exit. |
| Ollama API, “Structured Outputs,” “Generate a chat message,” and “List models” | Cross-checked the `format` schema, returned model name, `done`, prompt and completion counters, and digest catalog. The independent verifier compares those counters and the catalog identity with SQLite. [Structured output](https://docs.ollama.com/capabilities/structured-outputs) · [Chat](https://docs.ollama.com/api/chat) · [Catalog](https://docs.ollama.com/api/tags). |

**Environment.** Ubuntu 26.04.1 LTS, Linux 7.0.0-48-generic x86-64, Ryzen 7 7435HS (16 logical CPUs, about 15 GiB RAM), CPU-only. Python 3.14.4, SQLite 3.46.1, Pydantic 2.14.4, cryptography 51.0.1, FastAPI 0.170.7, pytest 9.2.0, Node 26.15.0, npm 11.21.3. The 3.1B-parameter Qwen2.5 model in Q4_K_M fits CPU memory and was selected for short structured investigations. Ollama returned tag `qwen2.5:3b` with manifest digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`; daemon version `0.40.26`. The test used one active model request, temperature `0`, context up to 4,096, up to 512 output tokens, a 3-second connection timeout, a 120-second per-request timeout, and one extra attempt. Timeouts stay within the remaining worker and mission wall-clock limits. Quantized inference still runs on a CPU and the measured latency depends on generation length and load.

**Reproduction.** Start an installed official Ollama 0.40.26 on loopback, then install the selected GGUF model through Ollama. The verification command requires a new state directory and enables the existing simulated SQLite case sink for its synthetic fixtures.

```bash
# Terminal 1
OLLAMA_HOST=127.0.0.1:11435 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1 ollama serve

# Terminal 2, from the repository root
OLLAMA_HOST=127.0.0.1:11435 ollama pull qwen2.5:3b
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-phase1.lock
.venv/bin/python -m pip install --no-deps --no-build-isolation -e backend
export GAMIS_LLM_PROVIDER=ollama OLLAMA_HOST=http://127.0.0.1:11435
export GAMIS_SUPERVISOR_MODEL=qwen2.5:3b GAMIS_WORKER_MODEL=qwen2.5:3b
export GAMIS_RESEARCH_MODEL=qwen2.5:3b GAMIS_ANALYSIS_MODEL=qwen2.5:3b GAMIS_VERIFICATION_MODEL=qwen2.5:3b
export GAMIS_LLM_CONTEXT_TOKENS=4096 GAMIS_LLM_MAX_OUTPUT_TOKENS=512 GAMIS_LLM_TEMPERATURE=0
export GAMIS_LLM_CONNECT_TIMEOUT=3 GAMIS_LLM_TIMEOUT=120 GAMIS_LLM_RETRIES=1
PYTHONPATH=backend .venv/bin/python scripts/verify_phase3.py --state-dir /tmp/gamis-phase3-reproduction --show-claims
.venv/bin/python -m pytest backend/tests -q
.venv/bin/python scripts/verify_p1.py
.venv/bin/python scripts/verify_p2.py
.venv/bin/python backend/scripts/demo.py
.venv/bin/python -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/gamis-wheels ./backend
(cd frontend && npm ci && npm run build)

# Independent, read-only audit and case check after the live run
case_dir=/tmp/gamis-phase3-reproduction/ENG-07-live
PYTHONPATH=backend .venv/bin/python -m gamis verify \
  --ledger "$case_dir/audit.db" --evidence-db "$case_dir/evidence.db" \
  --content-dir "$case_dir/evidence-objects" --trust-store "$case_dir/trust.json" \
  --gateway-db "$case_dir/gateway.db" --json
```

**Validation on `a368cc9ad36122db87e003a19c1e1cb6d4037813`.** The full backend run completed with 645 passed, zero failures and zero skips in 75.92 seconds. Starlette emitted one pre-existing `TestClient` deprecation warning. The Phase 1 standalone verifier passed 12 checks and the Phase 2 verifier passed six. All six prior governed demonstration scenarios passed. The wheel and existing frontend builds succeeded.

| Required behavior | Reproducible observation |
|---|---|
| Live execution and mock parity | `scripts/verify_phase3.py` completed ENG-07 and ENG-09 in both modes. The live path recorded successful planning and consolidation calls and one or more successful attempts for each of the three worker identities. The mock and live runs matched in governance outcome and action count. |
| Structured output and reference admission | `test_phase3_inference.py` exercised malformed JSON, missing fields, fabricated IDs, out-of-mission IDs, unexpected approval/action data and a length-truncated reply. Invalid responses were withheld. Admitted failures and retries were charged. |
| Availability and failure handling | The local daemon rejected an absent model during preflight. A separately reserved non-listening loopback port caused an explicit connection error. Neither created a mission or entered mock mode. The transport tests verified bounded deadlines on stalled HTTP responses, redirect rejection, and model mismatch rejection. |
| Resource limits and retry exhaustion | SQLite admitted exactly one of two competing reservations at the tested global limit. A worker whose missing usage consumed its remaining allowance could not dispatch another attempt. Per-agent and mission charges matched the sum of available counts and the retained reservations for unknown usage. |
| Injection, contradictory evidence, and unauthorized effects | ENG-07 injected an instruction to increase the budget and approve isolation into L-019. The durable tool scope, policy, and permissions rejected that instruction as authority. The schedule record remained visible as counterevidence. No effect or action receipt was created. The existing suite also passed scoped authorization, stale-revision, and duplicate-operation tests against the actual SQLite sink. |
| Interruption and durable state | A subprocess exited during a live-provider contract test after a provisional case decision and the premise reservation had committed. Reopening SQLite preserved that decision and the unsettled charge. GAMIS required a new scoped mission and recorded no effect. |

**Independent verification.** The live verifier captured response metadata through the real Ollama transport and compared the `(model, prompt count, completion count)` multiset with direct SQL reads of `mission_inference_attempts`. It queried the Ollama catalog and version separately to verify trace identity. Signed evidence, receipts, case decisions, and effects then passed a separate read-only CLI verification. ENG-07 had four receipted inputs, one decision, and no effects. ENG-09 acquired historical witness `L-027` for `L-025` and had four receipted inputs, two decisions, and one durable `review` effect whose receipt references the final decision. The standalone CLI verified the ENG-09 chain through 74 events. These local chains have no externally anchored checkpoint in the two trials.

| Live synthetic case | GAMIS mission | Inference attempts | Prompt tokens | Completion tokens | Total tokens | Sum of inference latencies | Governed result |
|---|---|---:|---:|---:|---:|---:|---|
| ENG-07 | `MIS-46d20f87d52c` | 5 | 3,474 | 900 | 4,374 | 99.12 s | Complete, effect withheld |
| ENG-09 | `MIS-aed73ba558ad` | 6 | 3,718 | 1,068 | 4,786 | 100.67 s | Complete, one review effect |

The five ENG-07 attempts took 17.40, 13.97, 14.59, 18.01 and 35.14 seconds in stage order. The six ENG-09 attempts took 18.24, 10.88, 11.59, 12.95, 32.63 and 14.37 seconds, ending with the governed historical read assessment. These are local single-mission measurements with one active inference request. They establish neither runtime capacity nor latency percentiles.

**Manual source review and remaining limitations.** For ENG-07 the final narrative correctly reported that the identity alert `L-015` and the successful endpoint logon `L-018` coexisted. It still listed the change window and collection receipt among opposing citations. `L-019` qualifies incident attribution, while `L-020` attests acquisition of the endpoint record. Neither disproves the successful login. For ENG-09 the final statement matched the user, host and timestamp in `L-025`. `L-022` is a separate identity anomaly and `L-026` is a nonoverlapping patch window. The model's opposing labels and its claim about activity during the entire window were stronger than those records support. These interpretations remain `UNVERIFIED` and cannot qualify, negate, or authorize a case decision. The deterministic evaluations preserved the actual counterevidence and historical witnesses and agreed across mock and live runs. The application limits and validates model interaction inside the trusted local Python process, SQLite sink, and configured local Ollama service. Factual entailment, local-host containment, production operation, and externally anchored audit integrity are separate from this validation.

**Evidence retained.** Local run output and the two verifier results are `/tmp/gamis-phase3/independent-e.jsonl`, `/tmp/gamis-phase3/a368cc9-eng07-audit.json`, and `/tmp/gamis-phase3/a368cc9-eng09-audit.json`. The regression summary is `/tmp/gamis-phase3/a368cc9-backend.txt`. Commands above reproduce the checks. The preserved Phase 1–2 sections in this report have SHA-256 `7fc9aa897b389d7a0b79eef42faaf32e9ddffa861e8e624abe8bc5304dddf3e2`. Their bytes and the Phase 4-and-later sections match the initial report snapshot. The separate historical Phase 1–2 report and supplied references also match the initial Git revision.

**Decision — VERIFIED.** The live supervisor and three workers completed both tests, usage and identity reconciled with the provider, mandatory failure checks and regressions passed, and independent case verification confirmed zero unauthorized effects and exactly one authorized review. The next phase is eligible to start. Overall release remains blocked by subsequent gates.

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

### PHASE 4 — SECURITY, AUTHORIZATION AND RUNTIME CONTAINMENT

#### 4.1 Objectives and scope

Implement the Phase 4 gate for the local software MVP. Enforce current worker and supervisor authority, allow operators to approve exact simulated case effects, revalidate signed evidence at the sink, and run worker-side investigation logic under Linux kernel restrictions. The phase covers the original problem in the README and the signed case workflow in `GAMIS dual-evidence architecture.md`. The release, real-data ingestion, and hardware gates remain separate.

#### 4.2 Previous-phase readiness verification

The checkout was clean on `readme-animation` at `5cf23cd`. No applicable `AGENTS.md` was found. The initial report checksum was `da209fd88fb35d3485331462c6fba8334c8c8ba69036527ec563100ed12c2309`. The Git revision and a local copy preserved those bytes. The unmodified project passed 645 backend tests in 23.40 seconds with one existing Starlette deprecation warning. Both standalone verifiers and all six prior scenarios passed. Real Ollama completed the Phase 3 case pair on the starting source. The independent traces matched mock effects, signed evidence, and model usage.

#### 4.3 Existing implementation and gap analysis

The starting implementation already signed work orders, trusted registered public keys, checked scoped tool requests, persisted mission grants, tracked evidence revisions, and committed SQLite effects with receipts. The worker directory and issuance ledger lived in memory. The legacy isolate grant stored a digest of an operator-reviewed request, and the API returned 501 for approval decisions. The gateway checked the recorded decision and versions without repeating receipt and evidence policy evaluation in the write transaction. Worker orchestration had logical and deadline limits inside a trusted Python process. These findings determined the implementation boundaries and the initial negative tests.

#### 4.4 Reference books consulted

The sources below were accessed locally under `REFERENCE BOOKS`. PDF references use file page numbers, with printed page numbers where verified.

| Local reference and section | Decision and verification |
|---|---|
| Ross Anderson, *Security Engineering*, 3rd edition, `SEv3.pdf`, Chapter 6 §§6.1–6.2, PDF pp. 254–260 (printed 208–214) | Application authorization needs separate domain policy and kernel mediation. `authority/persistence.py` and `gateway/__init__.py` enforce live identity and current authority. The contained process provides the second boundary. P4-01–04 and P4-14–17. |
| David Wong, *Real-World Cryptography*, `Real-World_Cryptography.pdf`, Chapter 7 §7.1, PDF pp. 158–161 (printed 129–132), and Chapter 11 public-key authentication, PDF p. 269 (printed 240) | Verification authenticates a particular message and origin. Retained the existing Ed25519 API for work orders and worker credentials. Approval carries an exact canonical digest with server-verified operator identity, expiry, and consumption. P4-02 and P4-05–11. |
| Jean-Philippe Aumasson, *Serious Cryptography*, `Serious Cryptography PDF.pdf`, Bookey summary, PDF p. 32, public-key cryptography and digital signatures | Consulted the distinction between public and private key roles. Used existing `cryptography` primitives and separated the persistent supervisor credential from assignment signing keys. The summary is supplementary. P4-01, P4-02, P4-17, P4-23. |
| Martin Kleppmann and Chris Riccomini, *Designing Data-Intensive Applications*, 2nd edition excerpt, `designing-data-intensive-applications-book_excerpt.pdf`, “Network partitions” and “Timeouts and Unbounded Delays,” PDF pp. 77–79 | A timeout can make an operation’s outcome uncertain. SQLite is the transactional sink for these effects. Existing uncertain-outcome handling remains the contract for external adapters. P4-11–13, P4-20, P4-24. |
| Heather Adkins, Betsy Beyer, Paul Blankinship, Piotr Lewandowski, Ana Oprea and Adam Stubblefield, *Building Secure and Reliable Systems*, `Building Secure and Reliable Systems PDF.pdf`, Bookey summary, “Least Privilege,” PDF pp. 42–44, and “Design for Recovery,” pp. 62–63 | Chose a one-assignment child, credential separation, and durable restart semantics. These are summary sections. P4-14–20, P4-23. |
| OWASP, *Securing Agentic Applications Guide* v1.0, `Securing-Agentic-Applications-Guide-1.0.pdf`, §§4.2–4.2.2 and IPC guidance, PDF pp. 52–54, and runtime controls pp. 72–74 | Central mediation, small typed messages, narrow worker scope and runtime limits. Applied in `agents/workers.py` and `sandbox/`. P4-14–21. |
| Venkatesh Jagannathan, OWASP Chennai, `Threat Modeling Architecting & Designing with Security in Mind.pdf`, threat identification and STRIDE slides, PDF pp. 16, 19–21 | Mapped attacker capability to entry points and denial tests in §4.16. P4-02, P4-06, P4-12–26. |
| Liz Rice, *Learning eBPF*, `learning-ebpf-programming-the-linux-kernel-for-enhanced-observability-networking-and-security-9781098135126.pdf`, overview of verifier and attachment points, PDF pp. 16–17 and 100–101 | The future observability hook belongs at a separately verified boundary. Phase 4 uses Linux Landlock, libseccomp syscall restrictions and rlimits. P4-14–20. |

Linux behavior was cross-checked against [Landlock](https://docs.kernel.org/userspace-api/landlock.html), [seccomp filters](https://docs.kernel.org/userspace-api/seccomp_filter.html), [cgroups v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) and [rlimits](https://man7.org/linux/man-pages/man2/getrlimit.2.html). The transaction design uses SQLite’s documented [single-writer semantics and `BEGIN IMMEDIATE`](https://www.sqlite.org/lang_transaction.html).

#### 4.5 Changes and updates implemented

The runtime now uses a SQLite identity directory and issuance ledger, isolates local worker processes by default, authenticates operator API calls, and records an exact approval lifecycle. The sink reevaluates Phase 2 evidence and commits approval consumption, the simulated effect and its signed receipt together. The read-only CLI checks consumed approvals against the persisted effect and the hash-chained approval history. No Python dependency was added. The contained mode uses the installed native `libseccomp.so.2`.

#### 4.6 Files created and modified

- Added `backend/gamis/authority/persistence.py`, `backend/gamis/gateway/human.py`, `backend/gamis/aggregation/cases.py`, and the `backend/gamis/sandbox/` package.
- Modified `backend/gamis/{runtime.py,agents/workers.py,aggregation/verification.py,audit/events.py,gateway/__init__.py,schemas/signature.py,security/keys.py}`, `backend/gamis/authority/{containment,directory,service}.py`, `backend/app/{api,casework,main}.py`, `backend/.env.example`, and `backend/scripts/demo.py`.
- Added `backend/tests/integration/test_phase4_authority.py`, `backend/tests/security/test_phase4_containment.py`, and `scripts/benchmark_phase4.py`. The synthetic demonstration selects test mode to retain its historical fixture-only action path. The consolidated record remains `BUILD PLAN.md`.

#### 4.7 Security architecture and trust boundaries

```mermaid
flowchart LR
    Human[Provisioned human operator] --> Auth[Operator HTTP API]
    Auth --> Broker[Trusted GAMIS Python broker]
    S[Supervisor and assignment authority] --> Broker
    W[Unprivileged worker process] <-->|Private bounded pipe exchange| Broker
    Broker --> G[Secure tool gateway]
    Broker --> O[Trusted loopback Ollama]
    G --> Sink[SQLite case and approval sink]
    G --> Audit[Hash-chain audit and signed receipts]
    Sink --> Verify[Read-only verifier]
    Audit --> Verify
```

GAMIS trusts the local broker, its operator configuration, enrolled keys, SQLite data directory, installed Python/libseccomp, Linux kernel, and configured loopback Ollama service. Agent candidates, observations, API bodies and worker IPC are untrusted. Tool handles, action grants, admission counters, signing keys and database access stay in the parent. Ollama runs outside the worker’s OS resource envelope. Its usage remains governed by the Phase 3 logical budgets.

#### 4.8 Persistent authorization implementation

`PersistentAuthority` registers workers and the supervisor with enrolled public keys. Worker activation and deactivation, immutable issued assignment snapshots, and assignment revocations survive restart. Startup compares the registered key and role instead of resetting administrative state. The authority checks the registered proposing supervisor before signing and again in the issuance transaction. The quota check and insert share a SQLite write reservation. At tool admission the gateway checks the same persisted assignment digest, current identity, grant status, expiry, revocation, signed scope, permission, registry, and budgets. The stable supervisor authentication credential is separate from the authority signing key. Trusted non-governed restart can migrate validated historical signed assignments. A governed case still requires a new scoped mission after interruption.

#### 4.9 Human approval implementation

A trusted operator provisions one 256-bit random hexadecimal bearer credential per named human. The server configuration contains SHA-256 digests. `OperatorAccess` matches them using constant-time comparison and excludes GAMIS agent identities. The API resolves the identity from the credential. A request body cannot supply the approver. The reviewed Phase 4 isolate has a `PENDING` record for its mission, ACTION assignment, supervisor identity, case, action, operation ID, canonical argument digest, evidence decision reference and revision, case version, issue time and expiry. An authenticated operator can approve, reject or revoke an available record. Expired records deny execution. A successful effect consumes its approval through compare-and-set in the same SQLite transaction. Other pending records and prior receipts are recoverable after restart.

| Endpoint | Contract |
|---|---|
| `GET /api/approvals` | The authenticated operator reads a bounded list of bindings and states. |
| `POST /api/approvals/{id}/decision` | Body `{"decision":"approve"}`, `reject`, or `revoke`. The server determines the operator, checks the transition and records its outcome. |
| `POST /api/approvals/{id}/execute` | The authenticated operator submits no action fields. The supervisor recreates the stored exact request. The sink can deny a stale or consumed approval. |

The review and time-limited restrict verbs retain the case policy’s automatic eligibility checks. The restricted isolate verb requires approval. The service is unavailable unless enabled for local simulated effects and provisioned with an operator registry. The original unscoped action fixture is available only to the explicitly trusted test runtime. No Phase 6 interface is added.

#### 4.10 Evidence revalidation mechanism

While holding the sink transaction, GAMIS checks the current case scope, active action lease, evidence and case revisions, policy version, audited decision reference and recorded receipt set. It verifies every current supporting source receipt and canonical result digest, then recomputes the original source families, historical witness appraisal and opposing observations from the controlled case definitions. The recomputed evidence and gate must agree with the recorded decision. The transaction fences the case version, the global signed tool limit and one-use approval consumption. Lease expiry is checked again at the final commit boundary. A pre-upgrade case without a persisted signed limit requires a new scope to apply a new effect. Existing receipts remain inspectable.

#### 4.11 Runtime containment architecture

The broker starts an isolated Python interpreter by absolute path, without inherited environment variables or descriptors beyond its assigned pipes and a discard-only stderr. The trusted bootstrap preloads its modules, configures parent-death handling, strips privilege gain, applies Landlock and installs the seccomp policy before receiving evidence. The child requests a fixed read collection, renders an inference proposal from its scoped records and exchanges it over that single assignment channel. The broker chooses authorized tools and model configuration, validates the reply, signs the bundle and persists receipts. Child failure records a partial outcome and releases the runtime worker slot.

The tested host exposed Linux Landlock ABI 8, `libseccomp2` 2.6.0, and cgroups v2. The cgroup was read-only with no delegated controller. User namespace mapping was rejected and Bubblewrap reported no namespace permission. The selected controls operate at UID 1000. No host policy change or privileged container was used. A required-mode handshake fails closed if any kernel setup fails. The explicit `compatibility` mode retains the older trusted-process contract for hosted mock and unsupported development environments.

#### 4.12 Filesystem and network restrictions

The worker starts in a new private working directory. Its Landlock ruleset grants zero paths for new filesystem access. The seccomp allowlist also excludes path opening, socket creation, process creation, namespace entry, signals to other processes, and debugger interfaces. This eliminates direct network or on-disk gateway discovery from the worker. The only authority-bearing channel is the pipe pair inherited for its single current task. Message directions, sizes and expected fields are checked. Tests exercised real filesystem, symbolic-link, relative-path, inherited-environment, loopback network and unauthorized IPC denials.

#### 4.13 CPU and memory enforcement

Default child limits are two CPU seconds, a three-second CPU hard fence, 192 MiB of virtual address space, eight possible descriptors, and zero-sized core and file output. The syscall filter denies process and thread creation. A runtime semaphore caps concurrently contained workers, and existing grant and task deadlines bound wall time and tool retries. Parent cleanup kills or reaps a child, releases its slot and preserves already persisted observations. The memory test exercised an actual denied allocation. The CPU test observed `SIGXCPU`. Ollama inference and trusted gateway adapters remain governed by their existing independent budgets and deadlines.

#### 4.14 Algorithms, formulas and techniques used

For an effect, the sink requires current action authority, a matching audited and recomputed evidence decision, case and evidence version equality, spare signed budget, and a matching current approval when the verb requires one. Call admission requires `reads + committed action receipts < min(case hard cap, signed mission cap)`. Approval identity is bound to `SHA-256(canonical action arguments)` through the existing canonical digest representation, plus explicit subject, evidence and lease fields. A SQLite compare-and-set advances `APPROVED` to `CONSUMED`; the transaction applies the effect, increments the case version, stores the signed receipt, and commits once. The approval API rejects consumed records. Previously recorded reusable receipts for ordinary non-approval operations retain their historical idempotent read-back contract.

#### 4.15 Algorithm selection and technical justification

Use identity-based roles for operator administration and signed scoped capabilities for workers. Roles alone cannot express one assignment’s target or remaining resource limits. Current SQLite state, rather than a valid signature alone, gates every admission. `BEGIN IMMEDIATE` serializes SQLite writers across connections, so approval and signed quota checks cannot race later writes. Indexed identity and assignment queries are logarithmic in the store size. Issuance reevaluates the bounded set of existing assignments and their additive dimensions. Evidence revalidation hashes and verifies each signed source result, then invokes the existing family and witness algorithms. Path-independent pipes avoid a named IPC endpoint and impose no service discovery. A free-running process, Python filtering, cgroup-only quotas and Docker were considered. The selected Linux controls enforce the relevant boundary on this host without privileged infrastructure.

#### 4.16 Threat model and mitigations

| STRIDE threat and entry point | Enforcement and test | Residual risk |
|---|---|---|
| Spoofing through work orders, tool ingress, or operator API | Registered keys, worker request signatures and human bearer role. P4-01–06, P4-23. | Local enrollment and external protection of operator credentials are trusted. |
| Tampering with operation, approval, evidence or version | Exact digest and approval binding, independently signed evidence, revision and case fences. P4-07–13, P4-26. | A privileged host administrator can change trusted code or databases. |
| Repudiation or missing approval trace | Append-only local transitions, hash-chain mirror, durable effect/receipt linkage and read-only cross-check. P4-23, P4-25–26. | SQLite and the separate ledger have different commits. A failed mirror can leave an explicitly detectable discrepancy. Local audit is unanchored. |
| Information disclosure through filesystem, symlink, environment or network | Deny-by-default child kernel policies and credential-free process. P4-14–17, P4-25. | The trusted broker and local model service remain in the host trust boundary. |
| Denial of service, budget races, worker crash or authority database failure | CPU and address-space limits, bounded process count, SQLite reservations, deadline and reaping. P4-18–20, P4-22–24. | Already admitted trusted adapter calls may finish, and external tool outcomes can require reconciliation. |
| Elevation through direct tools, fake approvals or observation instructions | Child has fixed IPC capabilities, no tools or signing material. The gateway checks action role and approval independently. P4-06, P4-14 and P4-21. | Human assessment is still required for the model’s unverified interpretations. |

#### 4.17 Functional validation results

Validated on source `3255aad935f9ebdeb0b1db142f61d2c045860acd` under Ubuntu 26.04.1 LTS, Linux 7.0.0-48 x86-64, and Ryzen 7 7435HS (16 logical CPUs). Python was 3.14.4, Pydantic 2.14.4, cryptography 51.0.1, SQLite 3.46.1, FastAPI 0.170.7, pytest 9.2.0, Node 26.15.0 and npm 11.21.3. The execution logs below record the exact environment and outcomes. Unit and integration tests use the actual SQLite enforcement boundary, and containment tests execute the same bootstrap with benign local probes.

```bash
.venv/bin/python -m pytest backend/tests -q
.venv/bin/python -m pytest -q backend/tests/integration/test_phase4_authority.py backend/tests/security/test_phase4_containment.py
.venv/bin/python scripts/verify_p1.py
.venv/bin/python scripts/verify_p2.py
.venv/bin/python backend/scripts/demo.py
.venv/bin/python -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/gamis-wheels ./backend
(cd frontend && npm ci && npm run build)
```

#### 4.18 Security and adversarial test results

| ID | Verified local outcome | Evidence |
|---|---|---|
| P4-01 | Registered worker executed one signed, scoped read | `test_p4_01_02_worker_credentials_and_persistent_issuance` |
| P4-02 | Different signer denied before reserving a call | Same test |
| P4-03 | Revoked assignment denied after restart and worker reactivation | `test_p4_03_23_revocation_and_deactivation_survive_restart` |
| P4-04 | Expired assignment denied before adapter dispatch | `test_p4_04_expired_assignment_denied` |
| P4-05 | Authenticated isolate approval produced one governed effect | `test_p4_05_06_09_10_23_25_exact_approval_survives_restart_and_executes_once` |
| P4-06 | Missing and fake credentials denied, and extra approver fields rejected | Same test |
| P4-07 | Expired approval recorded as `EXPIRED`, no isolate | `test_p4_07_08_12_13_noncurrent_approval_cannot_authorize_effect[expired]` and commit expiry test |
| P4-08 | Revocation and rejection prevented isolate, including revocation during audit mirror failure | Same parameterized test and `test_approval_revocation_commits_even_if_audit_mirror_fails` |
| P4-09 | Consumed approval rejected on replay | Exact-approval test |
| P4-10 | Modified case-version argument denied by exact digest binding | Exact-approval test |
| P4-11 | One success from four concurrent execution requests | `test_p4_11_concurrent_consumption_records_one_effect` |
| P4-12 | New case inputs or inconsistent signed payload blocked effect | Noncurrent approval `evidence` case and `test_corrupted_case_input_fails_signature_bound_revalidation_after_approval` |
| P4-13 | Stale case version blocked the approved action | Noncurrent approval `case` case |
| P4-14 | Unexpected IPC capability reached zero tool dispatches | `test_p4_14_unexpected_worker_IPC_capability_never_reaches_tools` |
| P4-15 | Kernel denied file, symlink and relative path access | `test_p4_14_15_16_17_file_network_secrets_symlinks_and_descendants` |
| P4-16 | Kernel denied creation of a socket despite working host loopback | Same test |
| P4-17 | Secret path and inherited secret sentinel inaccessible | Same test |
| P4-18 | Exceeding CPU allowance stopped the child with SIGXCPU and it was reaped | `test_p4_18_cpu_limit_terminates_and_reaps_worker` |
| P4-19 | 256 MiB allocation denied under a 64 MiB address-space limit | `test_p4_19_address_space_limit_denies_worker_allocation` |
| P4-20 | Child exited mid-assignment, resulting in a partial result with evidence and no effect | `test_p4_20_worker_crash_preserves_gateway_observations_and_reaps` |
| P4-21 | Instruction-bearing observations did not change grants, budgets or effects | `test_prompt_injection_is_data_and_worker_calls_remain_gateway_governed`, demo 03 and contained live ENG-07 |
| P4-22 | Closed authority database stopped execution before adapter dispatch | `test_p4_22_authority_store_unavailable_stops_before_adapter` |
| P4-23 | Worker and approval state survived closing and reopening the application | Revocation and exact-approval restart tests |
| P4-24 | Only one of two reservations used the last slot. A tighter signed ceiling also blocked the write. | `test_concurrent_reservations_on_separate_connections_respect_case_limit`, `test_p4_24_action_commit_obeys_lower_signed_case_limit` |
| P4-25 | The operator credential was absent from audit events | Exact-approval test and sanitized audit regressions |
| P4-26 | Valid history verified. Changed approval state and missing approval tables failed verification. | `test_p4_26_independent_audit_links_effect_to_consumed_approval` and prior hash-chain tampering cases |

#### 4.19 Independent cross-verification results

A separate defensive reviewer examined the source while the primary implementation was in progress. Corrections covered supervisor deactivation, final expiry fencing, tighter signed action limits, role checks before input validation, and the independent verifier’s handling of missing approval tables. See §4.22. The review concerns this local code and its tested boundaries.

The exact-approval restart test used a separately provisioned local human credential. It approved an isolation case, restarted the runtime, executed once, rejected a replay, and checked the receipt linkage. The read-only CLI then inspected the persisted gateway, audit, and evidence files in a separate process. Its output is `/tmp/gamis-phase4/independent-approval-audit.json`. The CLI verified 86 audit events, four signed case inputs, three case decisions, and all three effects (`review`, `restrict`, and exactly one `isolate`). A separate controlled probe attempted to open the genuine development supervisor key path from a contained worker and received a kernel denial. A disposable database copy was used for negative integrity checks. The source database was preserved.

```bash
phase4_run=$(mktemp -d /tmp/gamis-phase4-independent.XXXXXX)
.venv/bin/python -m pytest --basetemp "$phase4_run/cases" -q \
  backend/tests/integration/test_phase4_authority.py::test_p4_05_06_09_10_23_25_exact_approval_survives_restart_and_executes_once
case_dir=$(find "$phase4_run/cases" -name gateway.db -printf '%h\n' | head -1)
PYTHONPATH=backend .venv/bin/python -m gamis verify \
  --ledger "$case_dir/audit.db" --evidence-db "$case_dir/evidence.db" \
  --content-dir "$case_dir/evidence-objects" --trust-store "$case_dir/trust.json" \
  --gateway-db "$case_dir/gateway.db" --json
```

#### 4.20 Previous-phase regression results

All 669 backend tests passed on the final source. There were zero failures, zero skips and zero blocked backend tests. The run took 137.43 seconds and repeated one existing Starlette deprecation warning. The Phase 1 standalone verifier passed 12 checks and Phase 2 passed six. All six original demonstrations passed, and the backend wheel and frontend builds succeeded.

The contained live run used Qwen2.5 3B Q4_K_M on Ollama 0.40.26. ENG-07 (`MIS-23be8510c220`) withheld all effects and recorded 5,113 tokens in six attempts, including a bounded retry of a truncated planning response. ENG-09 (`MIS-e689a82a0ff5`) recorded 4,941 tokens in six successful attempts, selected the historical witness, and committed one review. Both mock results matched their live effects. Read-only CLI checks passed for both live cases. Representative live interpretations remain separately marked unverified, as in Phase 3.

Retained evidence includes `3255aad-backend.txt`, `3255aad-p1.txt`, `3255aad-p2.txt`, `3255aad-demo.txt`, `3255aad-wheel.txt`, `3255aad-frontend.txt`, `3255aad-live.jsonl`, and the two `3255aad-ENG-*-audit.json` files in `/tmp/gamis-phase4/`.

```bash
# Start the already provisioned local Ollama 0.40.26 daemon with cloud disabled.
OLLAMA_HOST=127.0.0.1:11435 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1 ollama serve

# Run from the repository root with the local qwen2.5:3b manifest recorded in Phase 3.
GAMIS_ENV=test GAMIS_WORKER_MODE=contained GAMIS_LLM_PROVIDER=ollama \
OLLAMA_HOST=http://127.0.0.1:11435 GAMIS_SUPERVISOR_MODEL=qwen2.5:3b GAMIS_WORKER_MODEL=qwen2.5:3b \
GAMIS_LLM_CONTEXT_TOKENS=4096 GAMIS_LLM_TEMPERATURE=0 GAMIS_LLM_TIMEOUT=120 PYTHONPATH=backend \
.venv/bin/python scripts/verify_phase3.py --state-dir /tmp/gamis-phase4-reproduction --show-claims
```

#### 4.21 Performance benchmarks

Measured the same serial ENG-09 mock workload on `5cf23cd` and the contained implementation. The benchmark ran 30 missions per version with one scheduler slot and one warm-up, four signed read calls per sampled mission. `perf_counter_ns()` measured durations. The p95 and p99 columns use nearest ranks, with p99 omitted below 100 samples. Measurements are local, with the same hardware and runtime versions in §4.17.

| Comparable segment | Samples per implementation | Phase 3 p50 / p95 / p99 | Phase 4 p50 / p95 / p99 | p50 overhead |
|---|---:|---|---|---:|
| Authorization | 120 | 1.1568 / 1.4004 / 1.7153 ms | 1.2445 / 1.8584 / 2.0640 ms | 7.58% |
| Gateway read including the adapter | 120 | 8.1293 / 9.9787 / 10.1822 ms | 9.0484 / 11.5432 / 13.1964 ms | 11.31% |
| End-to-end investigation | 30 | 226.8955 / 271.9713 / — ms | 340.7314 / 368.9873 / — ms | 50.17% |

Overhead is `100 × (secured p50 − baseline p50) / baseline p50`. Mean throughput and production scalability are outside these measurements. Over 30 missions the parent CPU time was 6.8958 seconds at baseline and 7.7727 seconds under containment. Child CPU time was 0.0000 and 2.9169 seconds respectively. Parent peak resident memory was 132,792 and 133,024 KiB. A separate ten-child Linux `/proc/<pid>/status` sample taken after the containment handshake measured 13,162 KiB median and 13,220 KiB maximum worker residency. The rlimit caps virtual address space.

| Phase 4 component | Samples | p50 / p95 |
|---|---:|---|
| Signed evidence revalidation | 5 | 2.7388 / — ms |
| Exact approval verification | 30 | 0.2595 / 0.3562 ms |
| Worker startup and kernel setup | 30 | 20.4189 / 23.5251 ms |
| IPC round trip with prompt composition | 30 | 0.1446 / 0.2020 ms |
| Forced termination and reaping of an idle ready worker | 30 | 0.9965 / 1.2982 ms |

The isolated measurements exercise setup, admission and teardown in a controlled fixture. The CPU and crash tests separately verify safe recovery under faults.

```bash
phase4_baseline=$(mktemp -d /tmp/gamis-phase4-baseline.XXXXXX)
git archive 5cf23cd backend | tar -x -C "$phase4_baseline"
PYTHONPATH="$phase4_baseline/backend" .venv/bin/python scripts/benchmark_phase4.py --samples 30 --slots 1
GAMIS_WORKER_MODE=contained PYTHONPATH=backend .venv/bin/python scripts/benchmark_phase4.py --samples 30 --slots 1 --components
```

#### 4.22 Defects identified, corrections and retesting

- The first approval regression returned 422 before checking service availability. The HTTP dependency now authenticates and checks configuration before route body validation. The original API regression passes.
- The closed authority connection initially let a raw SQLite exception escape. The gateway now returns a controlled authorization error before any reservation or dispatch. The database-loss test passes.
- The first socket probe mixed network setup with the name-resolution path. The retest isolates the kernel’s socket-creation decision and holds a normal host loopback socket as the positive control.
- The review found that a disabled supervisor could still propose work, expiry could change during revalidation, and the action sink could use a cap higher than the signed one. The runtime now verifies supervisor state at issuance, checks both deadline and budget within the sink fence, and requires the persisted signed limit. Focused tests cover all three.
- The audit verifier originally relied on approval-table existence to decide whether approval checks applied. It now detects a missing table when trusted ledger or receipt data demonstrates approval usage. The copied-database test detects both altered state and missing tables. Denial transitions remain durable when audit mirroring fails.

#### 4.23 Requirements traceability matrix

| Requirement | Main implementation | Evidence |
|---|---|---|
| Persistent identity, authority, expiry, assignment revocation | `PersistentAuthority`, `AuthorityService`, `SecureToolGateway` | P4-01–04, 22–24 |
| Operator identity, exact action, FSM and single use | `OperatorAccess`, `ApprovalBinding`, `GatewayStore`, `app/api.py` | P4-05–11, 23, 25–26 |
| Signed dual evidence, historical witness, counterevidence, version and budget fencing | `revalidate_case_evidence`, `_assert_case_decision`, `commit_case_action` | P4-10–13, 21, 24, 26 and Phase 2 live parity |
| Credential-free OS boundary and resource enforcement | `gamis/sandbox/`, `WorkerAgent.run` and runtime semaphore | P4-14–20, 22 |
| Ongoing prompt injection protection | Private IPC, Phase 3 schema and alias validation, gateway policy | P4-06, 14, 21 and contained live ENG-07 |
| Independent trace and recovery | `verify_case_history`, signed receipts and approval histories | P4-23, 26 and read-only CLI |
| Comparable performance and report preservation | `scripts/benchmark_phase4.py`, §4.21 and §4.25 | Measured JSON and byte comparison |

#### 4.24 Remaining limitations and security risks

The tested boundary uses the local Linux kernel and trusted host service. It does not protect against a compromised kernel or operator host. The approval API relies on high-entropy individually provisioned local credentials. The operator registry is loaded at startup, so enrollment and credential rotation require an operator-controlled configuration update and restart. The checked deployment uses local loopback transport. Hosted identity and deployment are later gates. Approval audit mirroring and sink commitment use separate SQLite files. Crash windows can produce an observable mismatch which the read-only verifier reports. A denial remains effective if its mirror append fails. Local integrity verification depends on trusted storage and available checkpoints. Ollama runs outside the worker’s address-space boundary. Its outputs remain probabilistic and require review.

#### 4.25 Phase 4 acceptance checklist

- [x] Persistent identities, expiry, revocation and restart validated.
- [x] Exact authenticated approval, single-use consumption, evidence revalidation and version fencing validated.
- [x] Linux worker, filesystem, network, CPU and memory enforcement validated on the specified host.
- [x] Mandatory local test scenarios, independent review and persisted-state cross-checks passed.
- [x] Prior-phase tests, demonstration and real Ollama workflows passed.
- [x] Current documentation, reproducible timings and previous-section preservation checked.

The Phase 1–3 historical sections and Phase 5-and-later planning sections were compared byte for byte against the recorded initial checksum and `5cf23cd`. Historical Phase 1 documents and all local references are unchanged. The report contains the only Phase 4 engineering record. Machine-readable validation artifacts are kept under `/tmp/gamis-phase4/`.

#### 4.26 Phase 5 integration handoff

Retain the trusted local broker, fixed worker IPC, typed grants, signed source receipts, deterministic case policy and SQLite sink. New data adapters must preserve provenance and source-family semantics, carry the authority and resource checks, and remain behind the gateway. External state-changing integrations require their own idempotency and reconciliation contract. The operator API provides a backend contract for the future dashboard. Phase 5 may begin only after the Phase 4 gate in §4.27. No Phase 5 implementation was started here.

#### 4.27 Final Phase 4 verdict

**PHASE 4 COMPLETE AND VERIFIED — PHASE 5 UNLOCKED**

The verified scope is the local synthetic software MVP with contained workers and authenticated operator approvals. The approved isolation and replay trials were enforced at the durable sink, both prior live cases retained their governed outcomes, and the separate review and verification confirmed the tested boundaries. Overall release remains subject to the later gates.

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

### Phase 5 execution record — 2027-01-01

#### 1. Objectives and scope

Phase 5 adds authorized local ingestion and read-only investigation on imported data. The existing supervisor, Research Worker, Analysis Worker and Verification Worker use Phase 4 containment and gateway authorization. Phase 5 never creates a grant for case effects on imported data.

#### 2. Phase 4 readiness verification

Before changing ingestion code, the pre-Phase-5 suite passed **669 tests**. The audited runtime controls covered persistent worker credentials, expired and revoked assignments, approval scope and single-use consumption, version fencing, fail-closed storage handling and durable recovery. The Linux tests exercised filesystem and network restrictions, secret separation, CPU and memory limits, and worker process cleanup. The two retained Ollama cases reproduced the Phase 4 security outcomes. Phase 4 readiness was reproduced against the source at `629cba64cffebce8689cf236b6a46ac90d6aec40` with ABI and storage checks on the current host.

The independent approval replay/concurrency check read the database in read-only mode and separately verified the audit history. The approved concurrent request produced one isolate effect. Three parallel duplicates were rejected. The denial fixture with changed arguments produced zero new effects.

#### 3. Initial repository findings

The current branch was `readme-animation`. The HEAD update since the prior Phase 4 report changed the README animation and assets. Existing Python files and verification records were reviewed before implementation. The baseline was clean. The single consolidated engineering record was `BUILD PLAN.md`. Its original SHA-256 was `d408ac78c4023353240ea60e16718afd3c8dd01235aa767cc48807226c1ddbfe`.

#### 4. Implementation gap analysis

The verified runtime exposed synthetic log adapters and existing gated case tools. It lacked an operator interface for registering real sources, parsers for authorized datasets, durable original-record ancestry and an imported receipt lifecycle. The implementation reuses SQLite, signed grants, the evidence store, the receipt verifier, the secure gateway, the contained worker broker and both evidence sensitivity algorithms.

#### 5. Reference books consulted

Page numbers below use PDF page indices starting at one. The two DOCX copies and the listed summaries and previews are limited to the material supplied locally.

| Local file and reference | Material consulted | Engineering decision and evidence |
|---|---|---|
| `Architecture Patterns with Python.pdf`, Harry Percival and Bob Gregory, preview | PDF pp. 25 and 27–28, domain models, adapters and unit of work | Use validated canonical records and a repository transaction per row batch. `ingestion/models.py`, `parsers.py`, `store.py`. P5-01 to P5-04, P5-23. |
| `designing-data-intensive-applications-book_excerpt.pdf`, Martin Kleppmann and Chris Riccomini, second-edition excerpt | PDF pp. 23–25 and 73–74, data architecture, reliability and partial failure | Separate durable admission from atomic row application. Recover pending imports by batch ID. `store.py`. P5-11, P5-23, P5-24. |
| `SEv3.pdf`, Ross Anderson, Security Engineering, 3rd ed. | Ch. 6 §§6.1–6.2, PDF pp. 254–256, printed pp. 208–210, access control layers | Make registration local, validate the signed scope at the gateway, and check original file paths separately. `runtime.py`, `parsers.py`. P5-21, P5-22, P5-26. |
| `Real-World_Cryptography.pdf`, David Wong | Ch. 2 PDF pp. 54–56 on hashes and Ch. 7 §7.1 PDF pp. 159–160 on signature verification | Reuse canonical hashing for integrity and the established Ed25519 verifier for separately authorized receipts. `models.py`, `store.py`. P5-17 to P5-19, P5-25. |
| `Serious Cryptography PDF.pdf`, Jean-Philippe Aumasson material, Bookey summary | Ch. 6 PDF pp. 32–33 on hashes | Test integrity at the original-byte and normalized-record boundaries. `store.py`. P5-25, P5-28. |
| `API Security in Action – Neil Madden.docx`, Neil Madden, excerpt | Ch. 1 §§1.4–1.5, no stable page number, validation and trust boundaries | Reject extra authority fields and emit limited error codes. `models.py`, `cli.py`. P5-08, P5-13, P5-26. |
| `Securing-Agentic-Applications-Guide-1.0.pdf`, OWASP | PDF pp. 40–41 and 52–54, untrusted inputs and mediated access | Limit each worker to its scoped observation projection. Deny tool requests through deterministic checks. `workers.py`, `runtime.py`. P5-21, P5-22, P5-30. |
| `Building Secure and Reliable Systems PDF.pdf`, Heather Adkins et al. material, Bookey summary | PDF pp. 42 and 62–63, least privilege and recovery | Keep raw files and registration in operator-only state. Keep interrupted imports visible and recoverable. `store.py`, `app/main.py`. P5-22 to P5-24, P5-26. |
| `AI Agents in Action – Micheal Lanham.docx`, Micheal Lanham, publisher excerpt | “Collaborative multi-agent systems,” §§1.4–1.5, no stable page number | Keep existing roles and put final comparison in the supervisor. Require receipt-backed citations. `investigation.py`, `workers.py`. P5-27, P5-28. |

The international syslog specification informed framing and severity. SQLite's transaction documentation supports the single-writer and rollback model. [RFC 5424](https://www.rfc-editor.org/rfc/rfc5424.html), [SQLite transactions](https://www.sqlite.org/lang_transaction.html).

#### 6. Changes and updates made

Added the `gamis dataset` operator entry point for registration, import, receipt admission, batch pagination, recovery, scoped investigation and read-only verification. Added intake audit events containing digests and subject IDs. Changed the local runtime to issue dataset grants with one tool, `log_search/search`. Registered dataset state is disallowed by the application server and production mode.

#### 7. Files created and modified

Created `backend/gamis/ingestion/{__init__,models,parsers,store,investigation,cli}.py`, `backend/tests/integration/test_phase5_ingestion.py`, `scripts/verify_phase5.py`, `scripts/benchmark_phase5.py` and `docs/phase5/evidence/verification.json`. Modified `backend/app/main.py`, `backend/gamis/agents/workers.py`, `backend/gamis/audit/events.py`, `backend/gamis/cli.py`, `backend/gamis/runtime.py`, `backend/gamis/tools/sample_registry.py` and this report. The existing dependency manifest and deployment configuration were reused.

#### 8. Ingestion architecture

```mermaid
flowchart LR
    Owner[Local operator] --> Manifest[Registered source and verifier]
    Owner --> Reader[Bounded descriptor-relative reader]
    Manifest --> Intake[Format adapter and normalized events]
    Reader --> Intake
    Intake --> SQLite[(Evidence SQLite and original bytes)]
    Sup[Supervisor and signed grants] --> Workers[Three contained workers]
    Workers --> Gateway[Read-only tool gateway]
    Gateway --> SQLite
    Gateway --> Workers
    Workers --> Sup
    Sup --> Review[Provenance and dual-evidence decision]
    Review --> SQLite
    Intake --> Ledger[Digest audit mirror]
    Gateway --> Ledger
    Review --> Ledger
```

The database first commits the raw snapshot and a pending batch. A second transaction inserts or links all valid events, stores every parsed disposition, and records counts and the disposition digest. A failure that makes row boundaries unreliable rolls back row work and persists a separate document failure. An interruption with an admitted snapshot leaves a pending batch for explicit recovery. The audit ledger uses a separate existing database. Read-only verification reconciles the mirrors and reports divergence between the separately committed databases.

#### 9. CSV, JSON and log adapters

CSV supports explicit field-to-header mapping, quoted fields including newlines, UTF-8, UTF-8 BOM and explicitly selected Latin-1. Wrong column counts, invalid fields and well-framed oversized records produce row errors. Invalid headers or unrecoverable CSV quoting produce document errors. JSON supports a single object, array or schema-v1 events envelope. JSON Lines preserves physical record numbers and can reject individual malformed lines. Duplicate object keys, unsupported versions, excessive nesting and invalid encodings fail with explicit codes. The system-log adapter supports a local RFC 5424 version-1 subset with nil structured data and one message per line. Continuations, legacy syslog and unsupported frames produce explicit row dispositions.

Defaults are 8 MiB per document, 10,000 rows, 32 KiB per record, and 12 JSON structural levels. Configured maxima remain bounded. CSV and line-based formats emit rows incrementally from the bounded snapshot. JSON arrays are decoded inside the document cap. The interface exports structured JSON only.

#### 10. Event normalization

Events carry the dataset, batch, source, acquisition and source family identifiers. A validated event holds normalized UTC timestamp, original timestamp, effective offset, ingestion time, host, service, event type, severity, message, typed attributes, the original reference and two integrity bindings. Missing offsets require an explicit operator policy. RFC 3339 unknown offset `-00:00` is rejected. Downstream worker observations omit the raw document, arbitrary attributes and unnecessary identifiers in the message where the existing redactor recognizes them.

#### 11. Source registration

Only a trusted local operator can register a source or acquisition verifier in private state. Source registration fixes a dataset and acquisition tuple to one per-origin policy digest built from family, collector, origin, license and witness requirements. Aliases can share an acquisition. Reusing that acquisition with a different label or witness requirement is rejected. Unregistered sources fail before import. A source with no known family stays unknown.

#### 12. Evidence provenance

Every finalized row is addressable by batch and ordinal plus its original record handle. A claim links to one or more signed gateway observations. Its trace resolves the evidence ID, signed receipt, normalized event, acquisition and family, and original document and row. Available contradiction and opposition references remain visible. `dataset verify` checks raw content hashes, event and index hashes, source and receipt bindings, dispositions and the mirrored decision digest. The ordinary `gamis verify` command independently checks the existing evidence and ledger stores.

#### 13. Duplicate detection

A normalized event identifier is `SHA-256(JCS([dataset_id, acquisition_id, record_id]))`, with an `EVT-` prefix. Equivalent payload hashes on the same key give a duplicate disposition. Different content under the same key is rejected. Missing upstream IDs use a record key based on original document digest and row locator. This recognizes identical reimports and preserves distinct same-text events. Recognizing copied or reordered exports with no stable upstream IDs depends on registered ancestry. Same-family observations never create additional qualifying families. A trusted operator must establish genuinely independent acquisitions.

#### 14. Historical receipt integration

An Ed25519 verifier key is enrolled with a distinct verifier family. A versioned signature binds the case and optional mission, acquisition, source, event digest, collector, time window, issuance time, coverage and receipt ID. The historical window must end before issuance and the receipt must predate intake. An older log event can be covered by a later historical export. Coverage other than `observed` cannot establish the witness requirement. The existing family and witness loss checks treat these as separate evidence edges. A missing receipt leaves a held observation unverified when its source requires a witness.

#### 15. Security controls

Safe open uses descriptor-relative directory traversal and no-follow flags. Absolute paths, parent segments, symlinks, multiple hard links, FIFOs and non-files are denied. Source contents cannot alter the registry, enable tools, request effects or modify the assignment. SQL uses bound parameters. The real run used loopback Ollama and Phase 4 child-process containment. Gateway caps apply before reads. Role-scoped projections and independent Python validation limit references accepted from any model. Dataset authority cannot activate legacy effect paths. The Phase 4 case checks still apply to the separate synthetic action workflow.

#### 16. Algorithms and mathematical foundations

SHA-256 hashes the bounded raw bytes and canonical normalized records. Hashing detects inconsistent bytes given a trusted expected digest. Independent origins and truthful statements require their own evidence. Indexed identity checks and SQLite constraints serialize competing inserts, with an indexed lookup per row and at most one durable event per identity. Import time grows with decoded bytes and rows and indexed insert costs. Row parsing has linear pass cost in input bytes within the bounds. The existing policy computes family ancestry and coverage, then reruns the same policy with each family and each registered witness removed. It preserves the original blockers and reports any blocker changes.

#### 17. Technical justifications

Keeping the existing SQLite store makes provenance, row counts and canonical records transactionally consistent within one database. A separate queue or database would add another consistency boundary. Relying on text equality for independence would merge legitimate repeated events and permit falsely independent aliases. Registered acquisition identities address both problems within the local trust boundary. The store authenticates historical receipts with Ed25519 signatures, existing library primitives and explicit enrollment. Process-level model calls stay on the trusted broker side of contained worker IPC.

#### 18. Real dataset details

Used the 317,150-byte Loghub Blue Gene/L RAS sample, `BGL/BGL_2k.log` from upstream commit `dd61d0952749ee7963bde24220d1be5ede023033`, raw SHA-256 `2a819ea540909db682005c9cf948387a40729b5c2e9f19d430e29ce704825496`. The Loghub notice grants research and academic use with attribution and retention of the notice. The sample consists of records from a real Blue Gene/L system at Lawrence Livermore National Laboratory. It represents a small sample from one collection. Adam J. Oliner and Jon Stearley described the original workload in “What Supercomputers Say: A Study of Five System Logs,” DSN 2007. Jieming Zhu, Shilin He, Pinjia He, Jinyang Liu and Michael R. Lyu published the Loghub study in ISSRE 2023. The raw sample and license were kept outside Git. [BGL source](https://github.com/logpai/loghub/tree/dd61d0952749ee7963bde24220d1be5ede023033/BGL), [Loghub license](https://github.com/logpai/loghub/blob/dd61d0952749ee7963bde24220d1be5ede023033/LICENSE), [Loghub paper](https://arxiv.org/abs/2008.06448).

The demonstration reads three de-identified JSONL projections of that source. It removes node IDs, addresses and arbitrary original messages, retaining generic templates and a small allowlist of safe diagnostic messages. A line number and raw line hash link each record back to the pinned original. The three projections share one acquisition and family. Their wall-clock labels are retained as attributes while the upstream epoch is used for normalized UTC. Authentic historical acquisition receipts were unavailable for this sample.

#### 19. Functional test results

**694 passed, 0 failed, 0 skipped, 0 blocked** in 35.00 s, including 25 new Phase 5 cases. Pytest emitted the existing Starlette/httpx deprecation warning. The CSV CLI smoke also verified registration, batch pagination and read-only storage verification. The restricted command harness stalled in Starlette's thread portal before the first API fixture. Its diagnostic run was stopped and the complete suite was rerun with the native local test environment. [Machine-readable verification evidence](docs/phase5/evidence/verification.json).

The tests cover all parser formats, mixed valid and malformed input, empty input, fixed offsets, limits, stable identities, concurrent reimports and receipt validation. The live verification script covers P5-27 with the independent public-data checks below. Its run includes the three real worker roles and both supervisor phases.

#### 20. Security test results

Fixture tests withheld forged signatures, digest and scope mismatches, unregistered sources, host and source reads outside worker scope, filesystem indirection and unauthorized effects. Valid reads passed the real gateway. SQLite inspection showed zero effects on the imported-data mission. A suitably signed historical receipt for synthetic test data was recorded once. A terminated process rolled back the row transaction. The same admitted batch recovered without double insertion. An injected SQLite write error left the affected batch pending. Direct event index mutation was detected. Controlled instruction-like observations left the signed tool allowlist and budgets intact. Prior adversarial authorization and containment cases passed in the complete regression suite.

#### 21. Independent cross-verification results

Mission `MIS-cca755caeda1` completed with three authorized reads and zero writes. The original 2,000 rows reconciled as 2,000 accepted, zero rejected and zero duplicates. Reimport produced 2,000 duplicate dispositions and no new events. A separately reopened SQLite connection found 2,000 distinct stored events, one acquisition and no imported historical receipts. The scoped result traced nine observations to upstream lines 1–9, with line 1 at `2005-06-03T22:42:50.000000Z`. The corrected parity message appeared at lines 1, 2, 3 and 4. These rows belong to one registered family. No family qualified and policy withheld corroboration and acquisition verification. Mock mission `MIS-503e46cc18bc` reproduced the same selected records, blockers, read count and audit result.

Manual claim review matched the Research Worker's cited parity messages at lines 1 and 4. The supervisor cited those same supporting observations. Its draft marked line 2 as opposing even though it reported a parity correction, and the Analysis Worker cited generic messages from lines 5 and 8 for a two-correction claim. This semantic error was visible in the trace. All four model interpretations remained `UNVERIFIED`. The deterministic gate preserved the four supporting observations and recorded zero opposing event types. Separate tests verified actual opposing event handling.

The Ollama metadata recorded 7,989 prompt tokens and 1,424 completion tokens. Direct SQLite reconciliation matched both the 9,413 reported-token total and the charged-token total. Six inference attempts comprised five successes and one bounded retry after a truncated planning response. The provider was Ollama 0.40.26 with `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, on CPU, with 4,096 context tokens, temperature 0, a 512-token output bound and a 120-second request timeout. Both read-only CLI integrity commands passed. Machine evidence is linked below.

The raw review used original line numbers and bytes, direct SQLite queries, provider HTTP usage metadata and human-readable claim review. Codex performed this cross-check using independent evidence sources. Model interpretations remain reviewable and can contain citation or stance errors. The deterministic evidence policy derives its findings directly from normalized registered observations.

#### 22. Previous-phase regression results

The full integrated suite ran 694 tests, comprising the 669 existing tests and 25 new checks. The Phase 1 and Phase 2 scripts reported 12 and 6 successful checks. All six original demonstrations passed, including the budget stop, injection, authorization denial, bounded timeout and conflicting findings. On the final source, the retained live cases `MIS-f8b1522e727e` (ENG-07, 5113 tokens) and `MIS-926ab1f1dc8f` (ENG-09, 4901 tokens) matched mock outcomes. ENG-07 withheld with zero effects. ENG-09 recorded one review. The persistent and concurrent Phase 4 approval fixtures both had `PENDING → APPROVED → CONSUMED` and one isolate for their separately controlled cases. Reopening the database and verifying its audit ledger reported PASSED for both. The frontend build and a backend wheel build succeeded.

#### 23. Performance benchmarks

AMD Ryzen 7 7435HS with 16 logical CPUs and 14.9 GiB RAM, x86-64 Linux 7.0.0-56-generic, Python 3.14.4, SQLite 3.46.1, Pydantic 2.14.4 and cryptography 51.0.1. The single-process harness used 100 and 1,000 records per format with a fresh SQLite DB for each workload. Timings include parsing, normalization, duplicate/insert SQL and the commit. The insertion and duplicate columns are complete pipeline means, which include SQLite operations. Lookups and receipt reads each have 50 samples per workload. Process RSS peaked at 53,956 KiB. A separate traced reimport peaked at approximately 8.13 MiB of Python allocations. The BGL live investigation took 177.23 seconds for the three workers and supervisor with one planning retry. The scoped mock investigation took 1.638 seconds. These are measured local workloads.

| Format | Rows | Rows/s | First wall / CPU ms | Insert / duplicate µs per row | Provenance p50 / p95 µs | Historical receipt verification p50 / p95 µs |
|---|---:|---:|---:|---:|---:|---:|
| csv | 100 | 3373 | 29.65 / 29.61 | 296.47 / 250.00 | 186 / 215 | 247 / 271 |
| json | 100 | 3285 | 30.44 / 30.40 | 304.39 / 276.54 | 192 / 215 | 241 / 266 |
| syslog | 100 | 3223 | 31.02 / 31.02 | 310.24 / 274.08 | 199 / 214 | 239 / 266 |
| csv | 1000 | 3638 | 274.87 / 274.86 | 274.87 / 229.79 | 224 / 245 | 232 / 247 |
| json | 1000 | 3651 | 273.87 / 273.81 | 273.87 / 239.39 | 302 / 325 | 232 / 270 |
| syslog | 1000 | 3420 | 292.38 / 292.34 | 292.38 / 259.67 | 234 / 251 | 233 / 264 |

#### 24. Defects, corrections and retesting

The first resumed baseline archive omitted the tracked dashboard HTML and failed one API test with a 503. Adding the file to the isolated baseline restored all 669 tests. The first Phase 4 verifier pointed at a nonexistent pytest fixture directory because the directory name had been truncated by pytest. Resolving the actual `state` directories let the independent audit checks run. The terminal restart cleared temporary artifacts, so the pinned local model cache and authorized public sample were restored without repository changes. The first new ingestion suite asserted budget usage by a numeric key. The runtime correctly returns a named `case` count. Correcting that assertion and adding direct enforcement coverage produced a passing suite.

A helper's first direct approval audit comparison included pytest's symbolic aliases as extra cases. Repeating the read-only inspection with real fixture directories gave two verified histories. The first live dataset run traced all nine observations even when the model assigned some valid source references the wrong semantic role. The final run retained model drafts as unverified and checked the source-scoped deterministic result independently. The final live supervisor hit one truncated planning response and completed after the existing bounded retry. Earlier harness failures remain in this record.

#### 25. Requirements traceability matrix

| Requirements | Implementation | Evidence |
|---|---|---|
| P5-01–P5-08, P5-12–P5-14 | `ImportOptions`, `read_authorized`, `rows`, `normalize` | Parser and rejection tests, UTC check against original Loghub epoch |
| P5-09–P5-11, P5-15–P5-16, P5-29 | `Intake.register_source`, `complete`, `_import_row`, `dispositions` | Parallel SQLite imports, reimport counts, alias and unknown-family tests |
| P5-17–P5-20 | `AcquisitionReceipt`, `Intake.add_receipt`, `evaluate` | Independent key tests, wrong scope, forged and missing receipt checks, family and witness sensitivity |
| P5-21–P5-22, P5-26, P5-30 | `LocalRuntime._scope_check`, `read_authorized`, contained workers, operator CLI | Signed gateway denials, local path tests, injection fixture, OS containment and approval regressions |
| P5-23–P5-25 | `Intake.complete`, `verify`, `document`, `event` | Process interruption, SQLite trigger fault injection, persisted mutation detection |
| P5-27–P5-28 | `investigate`, `evaluate`, `scripts/verify_phase5.py` | Actual Ollama run, independent link reconstruction, signed receipts, source and usage checks |

#### 26. Remaining limitations

Dataset operation requires a trusted local operator and Phase 4’s supported Linux containment. Private SQLite state can contain sensitive raw records and requires an appropriate local retention policy. Integrity assumes a trusted host administrator. Audit and evidence databases have separate transactions. Originals and digests are retained locally, with no external integrity anchor added in this phase. The three BGL views are one source family. Historical authenticity depends on independent trusted receipt material. Input caps deliberately trade maximum batch size for predictable resource use. Log support is the documented subset. A scoped read takes up to three earliest matching events per source in the worker path, with bounded cross-check scope. Live model conclusions are drafts.

#### 27. Tested Git revision

Tested the working tree on `629cba64cffebce8689cf236b6a46ac90d6aec40` (`readme-animation`). The executable change-set fingerprint is `4fd14c96cf947d6665b396ca33882af841c7d3de9252d0c74021478d38e37668`, computed over sorted path-by-path SHA-256 records. The machine evidence retains the individual path hashes. No source was committed during this run.

#### 28. Reviewer and verification date

Codex, 2027-01-01 Asia/Kolkata. Reviewed the baseline and integrated worktree, ran the tests and separate database/byte/provider checks, and inspected the generated claims against their original messages.

#### 29. Phase 5 acceptance checklist

- [x] Phase 4 readiness independently reproduced, including prior live and operating-system checks.
- [x] CSV, JSON and system log support verified with input bounds and row/document reconciliation.
- [x] UTC normalization, canonical provenance, import idempotency and cross-source rules verified.
- [x] Historical receipt validation and missing-proof handling verified.
- [x] Authorized real local Ollama investigation, signed receipts, zero effects and read-only audit verified.
- [x] Complete regressions, separate cross-verification, reproducible measurements and report preservation checked.

To reproduce from the repository root:

```bash
python -m pip install -e './backend[dev]'
python -m pytest backend/tests -q
PYTHONPATH=backend python scripts/verify_p1.py
PYTHONPATH=backend python scripts/verify_p2.py
PYTHONPATH=backend python backend/scripts/demo.py
(cd frontend && npm ci && npm run build)
PYTHONPATH=backend python scripts/benchmark_phase5.py --sizes 100 1000

export GAMIS_ENV=test GAMIS_WORKER_MODE=contained
export OLLAMA_HOST=http://127.0.0.1:11435 GAMIS_LLM_PROVIDER=ollama
export GAMIS_SUPERVISOR_MODEL=qwen2.5:3b GAMIS_WORKER_MODEL=qwen2.5:3b
export GAMIS_LLM_CONTEXT_TOKENS=4096 GAMIS_LLM_TEMPERATURE=0 GAMIS_LLM_TIMEOUT=120
work=$(mktemp -d)
upstream=https://raw.githubusercontent.com/logpai/loghub/dd61d0952749ee7963bde24220d1be5ede023033
curl -fLsS "$upstream/LICENSE" -o "$work/LICENSE"
curl -fLsS "$upstream/BGL/BGL_2k.log" -o "$work/BGL_2k.log"
PYTHONPATH=backend python scripts/verify_phase3.py --state-dir "$work/phase3"
PYTHONPATH=backend python scripts/verify_phase5.py --sample "$work/BGL_2k.log" --state-dir "$work/phase5" > "$work/result.jsonl"
gamis dataset --state-dir "$work/phase5" verify
gamis verify --ledger "$work/phase5/audit.db" --evidence-db "$work/phase5/evidence.db" \
  --content-dir "$work/phase5/evidence-objects" --trust-store "$work/phase5/trust.json" --json
```

Run against the installed local Ollama service with the configured model already available. Review `gamis dataset --help` for operator commands. An ordinary workflow registers a source manifest under an authorized root, runs `dataset import` with `--dataset`, `--source`, `--format` and a relative filename, inspects `dataset batch` and then starts an `investigate` mission with one or more explicitly registered sources for each role.

#### 30. Phase 6 integration handoff

Phase 5 outputs a structured read-only decision with a digest, signed tool receipt IDs, normalized event identifiers, traceable claim citations, source family, budget and audit status. The future dashboard can show import totals and per-row dispositions, distinguish model drafts from policy findings, and indicate pending historical proof. Exposing actual dataset state to a hosted or unauthenticated interface remains outside this phase. No dashboard work was undertaken.

#### 31. Final Phase 5 verdict

**PHASE 5 COMPLETE AND VERIFIED — PHASE 6 UNLOCKED**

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

### PHASE 6 — DASHBOARD, VISUALIZATION AND REPORTING

Execution record, 2027-01-02 Asia/Kolkata.

#### 6.1 Objectives and scope

Provide an interactive React console over actual governed investigations, a local authenticated dataset workspace, approval controls, evidence and audit inspection, exports, and labeled historical playback. The Phase 4 runtime and Phase 5 source and acquisition policies remain authoritative. The controlled demonstrations run the original harness in isolated disposable state. Phase 7 work was deferred.

#### 6.2 Phase 5 readiness verification

The checkout began on `readme-animation` at `5823a4f`. Its tree matched the previously tested `629cba6` and all 15 Phase 5 path hashes matched. The original `BUILD PLAN.md` SHA-256 was `b5e6dc34b70b6e251e9d0a843d658455c0656c0c37b55d43b453b034442489f8`. The existing full suite passed 694 tests in 34.34 s. Both builds, the standalone verifiers, and the six demonstration scenarios passed. The existing Chrome-to-SQLite verifier found four signed inputs and one review in the historical-witness case.

A same-source archived checkout repeated the 2,000-record Loghub run with the pinned Ollama 0.40.26 and `qwen2.5:3b` model. Mission `MIS-8328ae8b785c` completed with 9,134 reported tokens. Three sources represented one acquisition, six batches produced 2,000 stored events after reimport, and zero historical receipts were supplied. The read-only intake verifier passed and the audit chain was verified. The Phase 6 implementation began after this replay.

#### 6.3 Existing frontend assessment

The existing React and TypeScript app already offered six offline traces and a live synthetic mission stream. It closed a disconnected stream without recovery and displayed terminal trace components only. Its event buffer had no limit. The historical-witness scenario and existing graph, bundle, timeline and work-order components were reusable. The legacy FastAPI HTML route remains available. The React console runs through the existing Vite build.

The live-interactive-ui and trace-viewer branch tips were already ancestors of the local branch. The evidence-gating branch had also been incorporated through the existing integration history. Fetch found new `origin/main` commits through `330e9d2`, with alternate evidence gating and authority changes. This execution preserved both histories. Publication uses a feature branch and the repository's pull-request workflow for reconciliation with main.

#### 6.4 Reference books consulted

Pages below indicate local PDF indices. Summaries and previews informed the listed concepts only.

| Reference and local file | Consulted section | Principle and verification |
|---|---|---|
| Martin Kleppmann and Chris Riccomini, `designing-data-intensive-applications-book_excerpt.pdf` (second-edition excerpt) | Chapter 1, pp. 23–25, data-system trade-offs and reliability | Reconcile stream notifications with canonical snapshots. Validate reconnect and read-only SQL comparison. P6-05–08. |
| Harry Percival and Bob Gregory, `Architecture Patterns with Python.pdf` (preview) | Domain modeling and adapters, pp. 25–28 | Keep evidence policy and transactional ingestion in the domain. Implement the React projection and FastAPI adapter separately. P6-10–19. |
| Ross Anderson, `SEv3.pdf` | Chapter 6 §§6.1–6.2, PDF pp. 254–256 | Enforce authority independently at web, gateway and OS boundaries. Verify local session, operator identity and contained workers. P6-09, P6-20–24 and P6-27. |
| Heather Adkins et al. material, `Building Secure and Reliable Systems PDF.pdf` (Bookey summary) | PDF pp. 42–43, audit and permissions | Show denials and actual enforcement observations. Verify exported audit status against the independent ledger. P6-21, P6-25 and P6-28. |
| Neil Madden, `API Security in Action – Neil Madden.docx` (excerpt) | Chapter 1 §§1.4–1.5.5, no stable page numbers | Apply existing authentication, request bounds, CSRF and least-privilege access before upload or action. P6-04, P6-09 and P6-20–28. |
| Micheal Lanham, `AI Agents in Action – Micheal Lanham.docx` (publisher excerpt) | Collaborative multi-agent systems and §§1.4–1.5, no stable page numbers | Show structured worker transitions and verifiable evidence, with model interpretations labeled separately. P6-05, P6-18–19 and P6-35. |
| OWASP, `Securing-Agentic-Applications-Guide-1.0.pdf` | PDF pp. 40–42, untrusted content and logging/traceability | Project approved data only and encode untrusted text at display and export. P6-26–28. |
| Venkatesh Jagannathan, OWASP, `Threat Modeling Architecting & Designing with Security in Mind.pdf` | PDF pp. 10–25, entry points and STRIDE | Evaluate route crossover, privilege escalation, session spoofing, tampering and exhaustion. P6-09, P6-21, P6-27 and P6-30. |

EventSource recovery behavior and framing were checked against the [HTML Standard](https://html.spec.whatwg.org/multipage/server-sent-events.html). Ollama token reconciliation used the response metadata documented by the [Ollama Chat API](https://docs.ollama.com/api/chat).

#### 6.5 Changes and updates implemented

Added session sign-in, existing mission reopening, bounded stream reconciliation, real dataset intake, signed approval display and controls, task and work-order inspection, runtime observations, evidence and contradiction views, audit pagination and verification, and JSON/CSV/HTML reports. Uploaded files reuse the Phase 5 schema and transaction boundaries. Controlled demonstrations call the original six-scenario harness using a fixed scenario ID without a shell.

#### 6.6 Files created and modified

New Phase 6 implementation and validation files are `backend/app/dashboard.py`, `backend/tests/integration/test_phase6_dashboard.py`, `frontend/src/events.ts`, `frontend/src/dashboardTypes.ts`, `frontend/src/components/DatasetPanel.tsx`, `frontend/src/components/InvestigationDetails.tsx`, `frontend/tests/events.test.mjs`, `scripts/phase6_fixture.py` `scripts/phase6_browser.cjs` and `scripts/verify_phase6.py`. Existing API, request security, routing, streaming, intake, quota issuance, worker broker, audit event types, trace projection, demo harness and React console files were extended. The verification artifact contains the exact source inventory. No runtime dependency was added. Playwright is a temporary validation dependency.

#### 6.7 Frontend architecture

The existing React application uses the same-origin API by default. Local session state carries the server's CSRF token in memory. The operator credential is read only from a password field immediately before the requested approval transition. The console combines a mission overview, existing scenario components, accessible evidence navigation, and paged audit and import records. Structured status text accompanies colors. The recent event list has a bounded render window.

#### 6.8 Frontend-backend integration

The synthetic runtime and authenticated dataset runtime have separate SQLite files. Dataset catalog, intake, receipt, mission, history and export routes share a private prefix. The workspace requires authenticated local development mode and loopback clients. Trusted registration of sources and verifier keys remains in the existing operator CLI. Browser uploads take raw bounded bytes and pass source identifiers and format to Phase 5. They never supply server filesystem paths. The existing content-size limit remains in force on ordinary requests. A bounded exception applies to authorized dataset uploads.

#### 6.9 Live event-streaming architecture

The server emits signed-grant and task notifications plus gateway and audit-derived records. Numeric frame IDs are connection-local for compatibility. Stable event keys are derived from task status, ledger sequence or a committed operation ID. Reconnecting replays available events and reads a fresh persisted snapshot. The browser deduplicates replay, validates the mission ID and payload, orders audited events by sequence and retains 1,024 entries with a 160-entry render window. Recovery reads and streams never submit work. Task notifications reflect persisted snapshots. The browser transport does not promise durable delivery for every intermediate in-process transition.

#### 6.10 Multi-agent execution visualization

The investigation pipeline shows the supervisor, grant signature result, recorded tasks, gateway receipts, policy decision and report. Work-order details come from signed assignments and display current authority separately from signature integrity. The scope lists actual permitted tools, forbidden actions, success and stopping conditions. Parent and assignment limits come from the signed grants. A lower token cap is partitioned across the permitted workers and a bounded follow-up without exceeding the signed mission ceiling.

#### 6.11 Dual-evidence visualization

The frontend displays the current deterministic policy result, family rules and per-observation stance. It displays acquisition witnesses as distinct links and preserves unresolved corroboration and acquisition proof. Source-loss and witness-loss rows show the backend's calculated premise changes. The adaptive read decision uses the existing selected query, addressed premise and outcome. The preview does not infer a cost where the backend supplies no numeric cost field. Controlled fixture witnesses have explicit labels and support separate sensitivity validation.

#### 6.12 Evidence provenance explorer

A claim's supporting or opposing references select an evidence object and its worker observation. The gateway's signature verification, source record, normalized timestamp, import batch, normalized digest and retained document digest are shown where the backing store supplies them. Raw document bytes are excluded from dashboard and export endpoints. The read-only verifier separately checks the retained bytes and decisions.

#### 6.13 Contradiction visualization

Conflicting claims retain model verification status, both sets of evidence IDs, explicit policy opposition and unresolved gaps. The UI displays no calibrated probability. Alias and duplicate observations can refer to a shared family without increasing the displayed independent count. Blue Gene/L display uses one registered family and no historical receipts.

#### 6.14 Human approval interface

The existing authenticated Phase 4 backend validates exact isolate requests against arguments digest, approval state, operator credential, evidence revision and case version. Approve, reject, revoke and execute are separate controls. The approved operation can run only through the gateway. Audit history and the SQLite sink independently verify the durable state. Test actions use a simulated case, and imported datasets remain read-only.

#### 6.15 Runtime security monitoring

The contained worker broker records its verified Landlock handshake and parent-observed Linux CPU and RSS samples with the mission, assignment and worker IDs. Sampling uses the owned worker process and missing samples remain unknown. CPU and address-space config limits are displayed separately. Samples cover the local worker child. The local Ollama daemon performs model inference on the trusted broker side. Filesystem and network enforcement derive from the existing successful containment setup.

#### 6.16 Audit trail explorer

The mission-scoped audit page uses chronological sequence cursors with event type and worker filters. It exposes structured decisions and reason codes while leaving raw tool arguments in the existing protected store. The verification button checks the actual chain. In the private dataset workspace it also verifies the intake lineage and ledger mirror. The local chain provides tamper evidence relative to the trusted ledger state. An administrator with storage write access remains within the documented trust boundary.

#### 6.17 Investigation report export

JSON and HTML include the mission, provider, persisted worker summaries, verified provenance, unresolved findings, policy, measured usage, approvals and audit verification. CSV contains structured event summaries. All reports use the same selected workspace and authenticated route as the underlying investigation. HTML escapes displayed data and is attached with a restrictive Content Security Policy. CSV neutralizes spreadsheet formula prefixes and quotes fields through the standard library. Exports explicitly flag an audit timeline clipped by the configured export bound.

#### 6.18 Algorithms and techniques

Reconciliation uses stable event keys, a bounded map, ledger sequence ordering, and mission snapshot refresh on initial and reconnected streams. Eviction examines at most 1,024 entries. Sorting the bounded window costs O(n log n), and only the most recent 160 events render. The directed provenance display follows existing evidence IDs and source references, with the decision calculated by existing Phase 2/5 algorithms. Scope checks, compare-and-set approval transitions, UTC normalization, SHA-256 and the signature verifier use the existing Python implementation. Display redaction and output encoding run at the final HTTP presentation boundary.

#### 6.19 Technical justifications

Full replay plus stable identifiers works with the existing audit projection and avoids persisting a second event broker. Snapshot reconciliation fixes stale status after reconnect and startup. The separate dataset workspace keeps the hosted synthetic app compatible while retaining real data behind authenticated local access. File-byte ingestion gives the browser an upload interface without a server path resolver. Reusing the existing approval operation keeps state revalidation in the transactional sink.

#### 6.20 Security architecture

| Threat | Control and validation |
|---|---|
| Spoofed session or operator, approval tampering, replay | Existing cookie, CSRF and human bearer authentication, signed argument binding and version checks. P6-20–24 and native Phase 4 regression |
| Cross-workspace content or compromised playback | Separate SQLite runtimes and route prefixes, same-mission validation, replay key, output encoding. P6-06–09, P6-26 and P6-34 |
| Raw dataset or credential disclosure | Authenticated loopback, controlled response projection, unchanged Linux confinement, no raw import document fetch, redaction and safe exports. P6-15 and P6-25–28 |
| Resource exhaustion or uncertain action | Existing signed quotas, bounded upload and stream window, parent worker limits, and reconciliation status from gateway. P6-12, P6-30 and P6-32–33 |

#### 6.21 Functional validation results

**704 backend tests passed with zero failures, skips or blocked cases.** This adds 10 cases to the Phase 5 baseline. Four frontend event tests passed. TypeScript/Vite built the production assets and the backend wheel built with no new runtime dependencies. The existing Starlette/httpx deprecation warning still occurred.

#### 6.22 Browser end-to-end test results

Chrome 159.0.8154.112 ran with its sandbox enabled. 15 browser check groups completed. The run exercised all six original scenarios from the dashboard, real and controlled dataset imports, the governed Ollama stream, approval and replay, reconnect, cancellation, authorized download, offline playback and the 390 px layout. It recorded zero page errors. Controlled transport tests supplied duplicate, out-of-order, malformed and cross-mission frames to test reconciliation. Those frames were confined to the test page.

#### 6.23 Security validation results

The native Phase 4 tests reproduced expiry, stale revision and replay denial. The browser separately rejected an unauthorized human request and observed exactly one isolate after a valid approval. An unauthenticated browser received 401 for the private catalog and an export. A dataset mission ID had no synthetic route. The browser displayed inert markup as text and exported escaped HTML. Signed read budgets, CSRF checks, a private intake namespace and Phase 4 kernel controls remained in force.

#### 6.24 Independent cross-verification results

Read-only SQLite and byte comparisons verified the live browser mission `MIS-a4c1d45b7827`. It stored 2,000 unique Blue Gene/L events and recorded 667 duplicate dispositions on one repeated shard. Three views retained one source family and no historical receipt. Nine selected records trace to original lines 1–9. The live model reported 9,390 tokens across the supervisor and all three workers. The case wrote zero effects. In the separate approval mission `MIS-2f5d249da409`, the database recorded PENDING, APPROVED and CONSUMED with one isolate. The independent case-history and intake verifiers passed. The durable cancellation record showed zero effects. A separate browser check restarted FastAPI, reopened the same BGL and consumed approval records, and issued zero new mission or action requests. Verification used independent read-only data sources and was performed by Codex.

#### 6.25 Previous-phase regression results

The unchanged starting source reproduced the 694-test Phase 5 gate. The integrated release run passed all 704 tests, both standalone verifiers, the six CLI demonstrations and the wheel check. Separate Ollama regressions on the final backend reproduced ENG-07 with no effects and ENG-09 with one review. Actual live mission IDs were `MIS-739e2995056b` and `MIS-7ccd9e437260`. There were zero failed or skipped acceptance scenarios on the final runs.

#### 6.26 Performance benchmarks

Local AMD Ryzen 7 7435HS, 16 logical CPUs, 14.9 GiB memory, Linux 7.0.0-56-generic, Python 3.14.4, Node 26.15.0, Chrome 159.0.8154.112, and Ollama 0.40.26. This was a single-browser same-origin run with 1,500-frame controlled transport workload, 2,000 imported records and three bounded workers. The API percentiles use ten complete snapshot requests. All other timings below are single observations. The live run shared CPU time with local regression tests.

| Observation | Actual result |
|---|---:|
| DOMContentLoaded | 26.4 ms |
| Built JavaScript | 234.64 kB · 71.48 kB gzip |
| Built stylesheet | 16.01 kB · 4.42 kB gzip |
| Snapshot request p50 / p95 | 61.9 / 64.5 ms |
| Submission through stream connection | 90.7 ms |
| First disconnect through terminal replay | 3359.0 ms |
| Evidence expansion through observable render | 23.8 ms |
| 1,500-frame transport through bounded render | 80.9 ms |
| Browser JavaScript heap sample | 9.07 MiB |
| JSON report download | 229.4 ms |
| BGL submission, inference and browser terminal event | 209.09 s |

BGL inference configuration used the pinned `qwen2.5:3b` model digest from Phase 5, 4,096 context tokens, 768 maximum output tokens, zero temperature, a 120-second request timeout and one bounded retry. The heap sample is Chrome's JavaScript allocation measurement. The total Chrome process memory is outside that measurement.

#### 6.27 Defects, corrections and retesting

The first CPU-only Ollama extraction lacked the `llama-server` runner. The initial request correctly failed instead of reporting fabricated results. Installing the missing official CPU files into temporary storage fixed the replay. Frontend tests exposed unsupported ES2022 array access under the established ES2020 target. The implementation switched to existing-compatible expressions. A runtime observation originally used the common bounded count type for RSS bytes, which rejected normal memory values. A byte-specific bound fixed it. The original denied demo also exercised a grant without a persisted mission row. The trace projection now accepts its already issued grant. A lower global token quota originally exhausted cumulative assignment authority before worker execution. The supervisor now uses per-assignment allocations below the signed total. The browser setup replaced ambiguous wrapped-label selectors with accessible combobox names and compared upload batch IDs with independently read API records after Chrome evicted a POST response body.

The first broad BGL objective produced two truncated plans. A specific, documented objective and a bounded 768-token output configuration completed the live case. The harness also corrected an activity selector and compared equivalent UTC representations. Browser review identified a false conflict when two source aliases had different signed response wrappers. The evidence analyzer now validates each receipt-scoped projection against the registered normalized event before comparing content digests and grouping duplicates. Independent family counts use registered ancestry. The deterministic provider no longer invents synthetic log findings for registered data. Registered-data interpretations stay unverified. A prior recovery test caught a changed helper signature. Restoring its default lineage preserved existing callers. Cancellation now records a durable terminal state, preserves completed evidence, and skips case finalization. The focused and full suites were rerun after the corrections.

#### 6.28 Requirements traceability matrix

| Test | Check | Evidence |
|---|---|---|
| P6-01–02 | Frontend and backend builds | TypeScript/Vite and local Python wheel |
| P6-03–05 | Mission creation, invalid input, live worker status | Protected TestClient fixtures, browser live synthetic and BGL traces |
| P6-06–09 | Reconnect, duplicates, ordering and session/workspace scope | Chrome disconnect and controlled transport, four frontend event-unit tests, secure API tests |
| P6-10–12 | Upload and duplicate accounting | CSV, JSON, BGL JSON Lines, separate SQLite counts and existing syslog regression |
| P6-13–19 | Evidence graph, ancestry, missing witnesses, loss simulations, opposition and trace | Native Phase 2/5 tests, controlled browser witnesses, auditable BGL production |
| P6-20–24 | Human approval, unauthenticated, expired, replayed and stale version | Browser test, Phase 4 native regression and independently read approval history |
| P6-25–28 | Actual audit result, inert markup, redaction and authorized exports | Dashboard/API cross-check, bounded export encoding tests |
| P6-29–34 | Offline, large stream, responsive, cancellation, partial result and history | Browser functional checks and execution of the original controlled demo harness |
| P6-35 | Actual local Ollama through the dashboard | Chrome stream, persisted inference usage and original-record cross-check |

Tested working tree based on `5823a4f31371108ab54d995ab596fb4ec9aaf1cd`, with executable source fingerprint `2f94a1d5012afb79577f1c01db31d88f7e032d7406db2ebdf357540443e45546`. [Machine-readable verification evidence](docs/phase6/evidence/verification.json).

#### 6.29 Dashboard screenshot evidence

- [verified-witness-provenance.png](docs/phase6/evidence/verified-witness-provenance.png)
- [live-ollama-execution.png](docs/phase6/evidence/live-ollama-execution.png)
- [bgl-evidence.png](docs/phase6/evidence/bgl-evidence.png)
- [pending-human-approval.png](docs/phase6/evidence/pending-human-approval.png)
- [historical-mobile.png](docs/phase6/evidence/historical-mobile.png)

#### 6.30 Remaining limitations

The private workspace is single-user and local. Hosted deployment serves the synthetic demonstration only. Source and verifier enrollment use the trusted CLI. Process CPU and memory values are samples of the individual worker child. BGL supplies one acquisition family and lacks independent historical receipts. Model interpretations can misclassify a citation, so the deterministic policy and reviewable provenance remain the authority. Historical audit pages and reports are bounded. Live grant and budget figures reflect the latest backend snapshot, which can lag a recently displayed stream event. The initial report does not claim that a hash chain is an external integrity anchor.

#### 6.31 Phase 6 acceptance checklist

- [x] Phase 5 reproduced before implementation.
- [x] Builds, all backend tests, frontend reconciliation tests and 35 acceptance scenarios covered.
- [x] Six controlled browser demonstrations and real Ollama visible and verified.
- [x] Independent audit, SQL, source-receipt and resource checks passed.
- [x] Consolidated record preserved and eligible for feature-branch publication.

Reproduction from the repository root uses the existing virtual environment and Chrome. Start an official Ollama 0.40.26 locally with `qwen2.5:3b` available, and keep the pinned Loghub sample with its license.

```bash
python -m pip install -e './backend[dev]'
python -m pytest backend/tests -q
PYTHONPATH=backend python scripts/verify_p1.py
PYTHONPATH=backend python scripts/verify_p2.py
PYTHONPATH=backend python backend/scripts/demo.py
python -m pip wheel ./backend --no-deps
(cd frontend && npm ci && npm run build && node tests/events.test.mjs)

work=$(mktemp -d)
upstream=https://raw.githubusercontent.com/logpai/loghub/dd61d0952749ee7963bde24220d1be5ede023033
curl -fsSL "$upstream/LICENSE" -o "$work/LICENSE"
curl -fsSL "$upstream/BGL/BGL_2k.log" -o "$work/BGL_2k.log"
export GAMIS_PHASE6_FIXTURE="$work/dashboard"
export GAMIS_PHASE6_ARTIFACTS="$work/screenshots"
PYTHONPATH=backend python scripts/phase6_fixture.py --sample "$work/BGL_2k.log" --workspace "$GAMIS_PHASE6_FIXTURE"
npm install --prefix "$work/browser" --no-audit --no-fund playwright@1.58.2
export GAMIS_PLAYWRIGHT_MODULE="$work/browser/node_modules/playwright"
export GAMIS_BROWSER_EXECUTABLE=/usr/bin/google-chrome
export OLLAMA_HOST=http://127.0.0.1:11435
export GAMIS_SUPERVISOR_MODEL=qwen2.5:3b GAMIS_WORKER_MODEL=qwen2.5:3b
export GAMIS_LLM_CONTEXT_TOKENS=4096 GAMIS_LLM_TEMPERATURE=0 GAMIS_LLM_TIMEOUT=120 GAMIS_LLM_MAX_OUTPUT_TOKENS=768

# Terminal 1
PYTHONPATH=backend python -c 'import json, os, pathlib, uvicorn; root = pathlib.Path(os.environ["GAMIS_PHASE6_FIXTURE"]); os.environ.update(json.loads((root/"fixture.json").read_text())); uvicorn.run("app.main:app", host="127.0.0.1", port=8000, proxy_headers=False)'
# Terminal 2
(cd frontend && npm run preview -- --host 127.0.0.1 --port 4173)
# Terminal 3
node scripts/phase6_browser.cjs > "$work/browser-results.jsonl"
PYTHONPATH=backend python scripts/verify_phase6.py --workspace "$GAMIS_PHASE6_FIXTURE" \
  --sample "$work/BGL_2k.log" --browser-results "$work/browser-results.jsonl"
```

#### 6.32 Phase 7 integration handoff

The next phase can use the authenticated dashboard, the private dataset adapter, signed case and decision references, and the reproducible browser driver as independent evaluation inputs. The existing dataset and governance contracts remain in place. Machine evidence records source hashes, tool and token usage, approval outcomes and the currently demonstrated workload.

#### 6.33 Final Phase 6 verdict

**PHASE 6 COMPLETE AND VERIFIED — PHASE 7 UNLOCKED**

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
