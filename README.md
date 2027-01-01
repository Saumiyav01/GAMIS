# GAMIS V4
### Governed Autonomous Multi-Agent Investigation System

<p align="center">
<img src="docs/assets/gamis-overview.svg" alt="Animated GAMIS overview in four scenes: the risks of unbounded AI agents; governance kept outside the model; a governed mission from grant through authority, workers, gateway, evidence and report, with an injected instruction blocked; and build progress with phases 1 to 4 verified" width="100%">
</p>

<p align="center"><em>Project overview: the problem, the principle, a governed mission and build progress. Illustrative, not live execution.</em></p>

GAMIS is a local research prototype for evidence-backed investigations with deterministic authority enforcement outside the model.

See the [Phase 1 runbook](docs/phase1/ARCHITECTURE.md) for the integrated React, API and mock-runtime baseline.


**Autonomous investigation. Enforced authority. Verifiable execution.**

GAMIS is a governed multi-agent investigation framework designed to execute complex investigative tasks through specialized AI agents while maintaining strict boundaries around permissions, authorization, tool execution, evidence handling and accountability.

Unlike conventional autonomous agent systems that rely primarily on LLM instructions to control behaviour, GAMIS places governance outside the LLM. Agents can investigate, analyse and verify information, but their execution authority is independently validated by the governance layer.

The objective is to combine autonomous reasoning with enforceable security boundaries and traceable execution.

### System mind map

<p align="center">
<a href="docs/assets/gamis-mindmap.png"><img src="docs/assets/gamis-mindmap.png" alt="GAMIS mind map with eight branches: mission authority, agent orchestration, secure gateway, evidence intelligence, decision and action, audit and persistence, runtime stack, and validation" width="100%"></a>
</p>

The map summarizes the software architecture and its validation scope. Hardware-backed eBPF and TPM work remains deferred. See the [build plan](BUILD%20PLAN.md) for verified phases and remaining work.

---

## 1. The Problem

Autonomous AI agents introduce significant security and reliability challenges:

- **Excessive authority:** Agents may attempt operations beyond their intended responsibilities.
- **Prompt injection:** Malicious instructions embedded in retrieved content can influence model behaviour.
- **Uncontrolled tool execution:** Agents may invoke tools without sufficient authorization.
- **Evidence integrity:** Investigation conclusions may lack reliable provenance.
- **Runaway execution:** Unbounded tool calls and resource consumption can create operational risks.
- **Insufficient accountability:** Conventional agent workflows may not provide verifiable records of execution.

GAMIS addresses these challenges through an independent governance architecture that separates reasoning from authorization.

---

## 2. Core Architecture

GAMIS follows a governance-first architecture.

<p align="center">
<img src="docs/assets/gamis-architecture.svg" alt="GAMIS flow from mission and authority through workers, gateway, evidence and audit" width="100%">
</p>

```text
                 MISSION INITIATOR
                        |
                        v
                   MISSION GRANT
                        |
                        v
               LLM SUPERVISOR
               (Task Proposals)
                        |
                        v
              AUTHORITY SERVICE
             (Independent Validation)
                        |
                        v
              SIGNED WORK ORDERS
                        |
           +------------+------------+
           |            |            |
           v            v            v
      RESEARCH      ANALYSIS     VERIFICATION
       WORKER        WORKER         WORKER
           |            |            |
           +------------+------------+
                        |
                        v
             SECURE TOOL GATEWAY
                        |
             +----------+----------+
             |          |          |
             v          v          v
           READ       ACTION    TOOL POLICY
           TOOLS      TOOLS     ENFORCEMENT
             |          |
             +----------+
                        |
                        v
                EXECUTION RECEIPTS
                        |
             +----------+----------+
             |                     |
             v                     v
       EVIDENCE STORE         AUDIT LEDGER
             |                     |
             +----------+----------+
                        |
                        v
               INVESTIGATION REPORT
```

### Architectural Components

| Component | Responsibility |
|---|---|
| Mission Initiator | Defines the investigation objective and constraints. |
| Mission Grant | Establishes the maximum permitted authority. |
| LLM Supervisor | Decomposes investigations into proposed tasks. |
| Authority Service | Independently validates and authorizes assignments. |
| Signed Work Orders | Bind worker identity, scope, permissions and execution limits. |
| Specialized Workers | Perform research, analysis and verification. |
| Secure Tool Gateway | Enforces authorization before tool execution. |
| Evidence Store | Preserves investigation evidence and provenance. |
| Audit Ledger | Maintains a tamper-evident execution history. |

---

## 3. Multi-Agent System

GAMIS uses specialized workers rather than relying on a single general-purpose agent.

### Research Worker — Evidence Reader

Responsibilities:
- Retrieve assigned investigation records.
- Identify relevant events.
- Extract supporting evidence.
- Produce evidence-linked findings.

### Analysis Worker — Intelligence Analyst

Responsibilities:
- Analyse suspicious patterns.
- Correlate investigation records.
- Identify potential relationships.
- Develop analytical claims.

### Verification Worker — Responder

Responsibilities:
- Examine investigation findings.
- Check supporting evidence.
- Identify contradictions and missing information.
- Assess whether conclusions are adequately supported.

### LLM Supervisor

The supervisor coordinates the investigation and proposes task assignments.

It cannot independently authorize its own requests, modify governance policies or bypass the Authority Service.

---

## 4. Governance and Security

GAMIS separates agent reasoning from execution authority.

### Independent Authorization

Each worker receives a signed assignment that defines its permitted execution scope.

Authorization checks include:

- Mission grant validation.
- Assignment signature verification.
- Worker identity validation.
- Permission enforcement.
- Scope validation.
- Expiry and revocation checks.
- Resource budget enforcement.
- Approval requirements.

### Secure Tool Gateway

All worker tool execution is routed through the Secure Tool Gateway.

The gateway enforces:

- READ and ACTION permission separation.
- Tool registry validation.
- Assignment and grant verification.
- Execution budgets.
- Approval gating for restricted actions.
- Idempotency and replay protection.
- Signed execution receipts.
- Audit and evidence integration.

Workers do not directly access tool adapters.

### Cryptographic Accountability

GAMIS uses cryptographic signing and verification to establish the integrity and provenance of assignments and execution receipts.

The audit ledger uses hash chaining to make unauthorized historical modifications detectable.

**Important:** A valid execution receipt establishes execution provenance and integrity; it does not independently prove that an agent's interpretation or conclusion is correct.

### Prompt Injection Boundaries

Retrieved documents, tool outputs and model-generated content are treated as untrusted data.

Untrusted content must not be allowed to modify:

- Worker permissions.
- Mission authority.
- Budgets.
- Tool registry.
- Governance policies.
- Authorization decisions.

---

## 5. Evidence and Investigation Workflow

<p align="center">
<img src="docs/assets/gamis-mission-flow.gif" alt="Animated illustration of GAMIS mission flow: mission grant, supervisor, independent authority, workers, tool gateway, evidence gate and report" width="100%">
</p>

<p align="center"><em>Illustrative governed mission flow (not live execution).</em></p>

GAMIS associates investigation findings with evidence references and execution provenance.

The investigation workflow is:

1. Receive an investigation objective.
2. Decompose the objective into bounded tasks.
3. Validate and authorize worker assignments.
4. Execute research and analysis through controlled tools.
5. Collect evidence and execution receipts.
6. Verify findings and identify limitations.
7. Produce an evidence-backed investigation report.

Reports can contain:

- Investigation objective.
- Executive summary.
- Worker findings.
- Evidence references.
- Supporting claims.
- Confidence assessments.
- Missing information.
- Investigation limitations.
- Execution receipt references.

GAMIS should distinguish between observed evidence, analytical inference and unverified conclusions.

---

## 6. Technology Stack

| Layer | Technologies |
|---|---|
| Backend | Python |
| Agent orchestration | Python-based multi-agent runtime |
| Local LLM inference | Ollama |
| Default configured model | Qwen 2.5 7B |
| Cryptography | Ed25519-based signing and verification |
| Persistence | SQLite |
| API | Python backend API |
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS |
| Testing | Pytest |

The system supports deterministic mock execution for testing and demonstration without requiring a running LLM.

Ollama provides the local inference path when configured and available.

---

## 7. Project Structure

```text
GAMIS/
│
├── backend/
│   ├── gamis/
│   │   ├── agents/
│   │   ├── aggregation/
│   │   ├── api/
│   │   ├── audit/
│   │   ├── authority/
│   │   ├── core/
│   │   ├── evaluation/
│   │   ├── evidence/
│   │   ├── gateway/
│   │   ├── llm/
│   │   ├── schemas/
│   │   ├── security/
│   │   ├── storage/
│   │   ├── tools/
│   │   ├── cli.py
│   │   └── runtime.py
│   │
│   ├── app/
│   ├── scripts/
│   │   └── demo.py              # six scenarios, baselines, JSON trace export
│   ├── seeds/
│   ├── tests/
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
│
├── frontend/
│   ├── public/traces/           # exported demo traces (JSON)
│   ├── src/
│   ├── package.json
│   └── vite.config.ts
│
├── docs/
│   ├── API.md
│   ├── ARCHITECTURE.md
│   ├── DEPLOYMENT.md
│   ├── IMPLEMENTATION_STATUS.md
│   ├── ROADMAP.md
│   └── adr/
│
├── scripts/
│   ├── run.ps1
│   ├── start-api.ps1
│   ├── build_source_zip.py
│   └── generate_seeds.py
│
├── .github/workflows/ci.yml     # pytest on push / pull request
├── docker-compose.yml
├── render.yaml
├── gamis_dashboard.html
├── MANIFEST.json
└── README.md
```

---

## 8. Installation and Local Setup

### Prerequisites

- Python 3.12
- Git
- Windows PowerShell (for the provided scripts)
- Ollama (for local LLM inference)

### Step 1: Clone the repository

```bash
git clone https://github.com/Saumiyav01/GAMIS.git
cd GAMIS
```

### Step 2: Create a virtual environment

```powershell
py -3.12 -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Step 3: Install backend dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -e .\backend
```

### Step 4: Configure environment

```powershell
Copy-Item .\backend\.env.example .\backend\.env
```

Review the environment configuration before running the application.

Never commit populated environment files, private keys or credentials.

---

## 9. Running GAMIS

### Option A: Mock Mode

Mock mode enables deterministic local execution without requiring Ollama.

```powershell
.\scripts\run.ps1 mission submit --provider mock
```

This mode is useful for:
- Testing the mission lifecycle.
- Demonstrating agent orchestration.
- Testing governance workflows.
- Validating evidence and receipt generation.

Mock execution must not be represented as live LLM reasoning.

### Option B: Local LLM Mode Using Ollama

Install Ollama from:

https://ollama.com/

Start Ollama and download the configured model:

```powershell
ollama pull qwen2.5:7b
```

Verify available models:

```powershell
ollama list
```

Run a mission using the Ollama provider:

```powershell
.\scripts\run.ps1 mission submit --provider ollama
.\scripts\run.ps1 mission list
.\scripts\run.ps1 mission status MIS-<id>
.\scripts\run.ps1 mission report MIS-<id>
.\scripts\run.ps1 mission receipts MIS-<id>
.\scripts\run.ps1 mission evidence MIS-<id>
.\scripts\run.ps1 mission resume MIS-<id> --provider mock
.\scripts\run.ps1 mission cancel MIS-<id> --reason "Operator stop"
.\scripts\run.ps1 verify --ledger "$HOME\.gamis\audit.db" `
    --evidence-db "$HOME\.gamis\evidence.db" --content-dir "$HOME\.gamis\evidence-objects" `
    --trust-store "$HOME\.gamis\trust.json"
```

`mission submit` reports the active provider and selected models. An Ollama run invokes the supervisor model
for task decomposition, each worker model for that worker's findings, and the supervisor model again for the
final evidence-backed assessment. `status` shows Research, Analysis, and Verification Worker task states.
Receipts are gateway-signed and
include request, worker, tool, permission class, outcome, and result digests. Workers persist signed P2
EvidenceBundles containing structured claims, evidence items, and receipt references. Evidence records are
linked to their mission, assignment, worker, and receipt. Mission status and reports are persisted in local SQLite
databases. To revoke a grant, use `mission revoke <grant-id> --reason "..."`; the Gateway reads this
persistent status on every execution and fails closed if activation was not durably audited.

## 10. Configuration

Copy and edit `backend\.env.example`. The main settings are:

| Variable | Default | Purpose |
|---|---|---|
| `GAMIS_LLM_PROVIDER` | `ollama` | `ollama` or deterministic `mock` |
| `OLLAMA_HOST` | `http://localhost:11434` | Loopback HTTP(S) Ollama endpoint |
| `GAMIS_SUPERVISOR_MODEL` | `qwen2.5:7b` | Supervisor model |
| `GAMIS_WORKER_MODEL` | `qwen2.5:7b` | Default model shared by workers |
| `GAMIS_RESEARCH_MODEL` | unset | Optional Research Worker model override |
| `GAMIS_ANALYSIS_MODEL` | unset | Optional Analysis Worker model override |
| `GAMIS_VERIFICATION_MODEL` | unset | Optional Verification Worker model override |
| `GAMIS_LLM_CONNECT_TIMEOUT` | `3` | Connection timeout in seconds |
| `GAMIS_LLM_TIMEOUT` | `90` | Per-request deadline in seconds |
| `GAMIS_LLM_RETRIES` | `1` | Maximum extra attempts for transient provider errors or invalid structured responses |
| `GAMIS_LLM_TEMPERATURE` | `0.2` | Ollama generation temperature (0–2) |
| `GAMIS_LLM_CONTEXT_TOKENS` | `8192` | Maximum Ollama context. Remaining signed token budgets can reduce it. |
| `GAMIS_LLM_MAX_OUTPUT_TOKENS` | `512` | Maximum generated tokens per attempt |
| `GAMIS_WORKER_CONCURRENCY` | `3` | Maximum scheduled workers (1–32) |
| `GAMIS_HOME` | `$HOME\.gamis` | Persistent database, evidence, and key location |

For a local Ollama run, start a trusted loopback daemon with `OLLAMA_NO_CLOUD=1` and install the selected local model before submitting a mission. `GET /api/missions/{mission_id}/inference` shows the provider-reported counts, reservations, and status for each attempt. An attempt without complete usage metadata retains its reservation. See the Phase 3 record in [BUILD PLAN.md](BUILD%20PLAN.md) for the tested setup and verification command.

The CLI loads `backend\.env` without overriding already-set process environment variables. No hosted LLM API
key is used. Ollama access is local HTTP. Models generate task descriptions, evidence-cited findings, and a
final assessment only; they cannot authorize assignments, change budgets, select permissions, or execute tools.
Generated evidence references are validated against the exact IDs collected by the worker or mission before
they are persisted.

## 11. Live dashboard and HTTP API

The supplied `gamis_dashboard.html` is served by the FastAPI adapter over the same `LocalRuntime`, mission
store, Secure Tool Gateway, evidence store, and audit ledger used by GAMIS. The dashboard defaults to the
same-origin API, polls actual persisted mission/worker state, and visibly reports connection or request
errors. It never substitutes demo data after a failed request.

The API and dashboard dependencies are included in `backend\pyproject.toml` and `backend\requirements.txt`.
From the repository root in PowerShell, install as above, then:

1. In `backend\.env`, choose `GAMIS_LLM_PROVIDER=mock` for an offline run, or leave `ollama` and install/start
   Ollama separately. Ollama and its model weights are not bundled.
2. For Ollama, in another terminal run `ollama serve` if the Ollama application is not already running, then
   `ollama pull qwen2.5:7b` (or pull the model configured in `backend\.env`).
3. Start the API from the repository root (the script reads `backend\.env` and uses `.venv` when present):

   ```powershell
   .\scripts\start-api.ps1
   ```

   For auto-reload during local development, run `.\scripts\start-api.ps1 -Reload`.

4. Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) for the dashboard or
   [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for OpenAPI. Submit an investigation from Mission
   Control and select mock or Ollama; installed Ollama models are listed and checked before creating a grant.
5. Inspect persisted worker tasks, Gateway receipts/decisions, evidence, reports, and ledger events in their
   corresponding dashboard pages. Mission resume/cancel are offered only through supported runtime checks.

The API binds to loopback in the command above and is an unauthenticated local development interface; do not
expose it directly to a network. The prepared Render demonstration adds a password login, signed HttpOnly
session, request protections, persistent disk, and deterministic mock-only provider while preserving the same
governed runtime. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for exact deployment steps and limitations.
Neither runtime exposes browser-triggered adapter calls, authority changes, approval decisions, or synthetic
scenario simulation. Because no persistent human approval queue or GAMIS-backed evaluation runner exists,
those dashboard capabilities remain explicitly unsupported. API schemas and route semantics are documented in
[docs/API.md](docs/API.md).

## 12. Security and known limitations

- Worker tool calls are authenticated with Ed25519 credentials and checked against signed grants and
  assignments, including scope, expiry, revocation, tool registry integrity, operation permission, strict
  arguments, and persistent worker/mission budgets.
- READ and ACTION permissions are independent. The standard local run defaults to READ. The six-scenario demo
  explicitly enables supervised SQLite effects, uses stable operation keys, and denies isolate without exact approval.
- An uncertain ACTION is never retried. It remains `UNCERTAIN` until a trusted operator provides a
  reconciliation reference; reconciliation does not redispatch it.
- The demo uses synthetic, in-memory tool adapters. It is not a production connector and has no real external
  action capability.
- Local development Ed25519 keys are persisted outside the source tree as unencrypted PEM files and are **not
  production key management**. The hosted demo has a separate encrypted on-disk key store, but no HSM/KMS
  integration; neither key store is suitable for real-world production authorization.
- Mission status, gateway budgets/idempotency/actions, evidence, reports, and audit records persist in local
  SQLite. P3's assignment issuance ledger and worker directory remain in-memory; each CLI mission obtains a
  new grant, and the Gateway independently checks the persistent revocation status for every call.
- Token budgets use prompt-size estimates because Ollama token accounting is not exposed by the common
  provider interface. Model inference cost is not billed or measured. No production guarantee is implied.
- The mock provider verifies orchestration and security wiring, not LLM quality. Ollama model quality and
  availability depend on the locally installed model.
- The Supervisor's executive summary, claims, missing-information list, confidence, and conclusion are
  model-generated. This is a decision-support report, not a confirmed incident verdict; citations must resolve
  to persisted evidence items and gateway receipt references.

## 13. Evidence intelligence and recovery (P6/P7)

- Final reports include evidence correlations by content digest, unresolved temporal/source conflicts,
  claim-by-claim verification, model confidence kept separate from deterministic evidence-strength factors,
  provenance, evidence gaps, and all mission evidence/receipt references. Evidence items not included in a
  completed signed worker bundle are retained and explicitly marked as unbundled; they are not silently used as
  claim support.
- Mission plans, signed grants/assignments, worker/task states, reports, retry counters, cancellation state,
  token accounting, evidence/receipt inventories, gateway usage, and action lifecycle snapshots are checkpointed
  in SQLite. Checkpoints are append-only, digest-chained, and cross-checked against the separate audit ledger
  before resuming.
- Failed READ-only worker tasks may be retried once. ACTION assignments are never automatically retried, and
  an `UNCERTAIN` action remains blocked by the Gateway's idempotency record. A reconciliation reference is an
  operator attestation, not automatic tool read-back or proof of a real-world outcome.
- `mission cancel` suspends the durable grant before requesting cancellation, preventing new Gateway
  executions. `mission resume` requires an ACTIVE, unexpired, signature-valid grant and verified checkpoint;
  it does not refresh expired assignments or reactivate suspended/revoked grants. Incomplete work that cannot
  be safely authorized again remains partial.
- Standard local runs issue READ grants. The six-scenario demo explicitly enables simulated effects.
  The gateway revalidates stored exact-operation approval at protected dispatch. The assignment issuance ledger
  and worker directory remain in-memory services;
  persisted signed assignments are cryptographically checked and restored to the Authority's accounting ledger
  during an authorized resume.

See [Implementation status](docs/IMPLEMENTATION_STATUS.md), [Architecture](docs/ARCHITECTURE.md), and
[Roadmap](docs/ROADMAP.md).

## 14. Tests

```powershell
python -m pip install -e ".\backend[dev]"
python -m pytest .\backend\tests
```

From the repository root, `python -m pytest .\backend\tests -q` runs the full suite. The [Phase 1 validation report](docs/phase1/VALIDATION_REPORT.md) records the tested revision and counts. Continuous integration (`.github/workflows/ci.yml`) runs `python -m pytest backend/tests -q` on every
push and pull request to `main` and `feature/evidence-gating`. The TechGenium demo and its JSON traces:

```powershell
python .\backend\scripts\demo.py --export-json frontend\public\traces
```

## 15. Legacy source archive

The verified Phase 1 build uses the [wheel and clean checkout](docs/phase1/ARCHITECTURE.md#install-build-and-start). Release archive review, including excluding local reference documents and private workspace folders, belongs to Phase 8. For historical archive reproduction, run the legacy script in a clean checkout:

```powershell
python .\scripts\build_source_zip.py
```

This creates `GAMIS_CONNECTED_DASHBOARD.zip` next to the repository, verifies its manifest and CRC, and
excludes private keys, `.env`, databases, caches, Git internals, and virtual environments.

---

## 16. Dual-Evidence Gating and Controlled Actions

The `feature/evidence-gating` work adds a deterministic evidence gate, a source planner, supervisor-only
simulated actions and tool reliability controls on top of the governed runtime.

### Tools

| Tool | Permission | Who may call it | Purpose |
|---|---|---|---|
| `log_search` | READ | Workers, only for the sources assigned to their role | Search synthetic log records, filtered by `source` |
| `intel_lookup` | READ | Workers (legacy unscoped missions) | Look up an indicator in synthetic intelligence |
| `case_action` | ACTION | **Supervisor only**, through the gateway's `execute_action` | Simulated case write: `review`, `restrict`, `isolate` |

A worker that calls `case_action` is denied and audited (`ACTION_ROLE_DENIED`) before any registry, adapter or
sink work happens.

### Action approval policy

| Verb | Policy |
|---|---|
| `review` | Low risk. Requests analyst review on the case; logged through the supervisor. |
| `restrict` | Automatic with a valid `ACTION` grant; no human approval. The restriction expires **15 minutes** after it is applied. |
| `isolate` | Requires a valid `ACTION` grant **and** local operator approval bound to the case, operation ID, expected version and justification. Agents cannot approve. |

`ACTION` grants are separate from the read-only mission grant, expire 15 minutes after issue, and live in the
gateway's own store; a request only names the grant, so it cannot forge or widen one. Every `case_action`
carries `case_id`, `action`, `justification_ref`, `expected_version` and `operation_id`, and is committed in
one SQLite transaction that revalidates the grant, expiry, verb, approval and role, replays a known
`operation_id` (returning the exact prior receipt), and refuses a stale `expected_version` (`STALE_VERSION`).
Denials are audited as `ACTION_GRANT_MISSING`, `ACTION_GRANT_EXPIRED`, `ACTION_NOT_ALLOWED`,
`ACTION_NOT_APPROVED`, `ACTION_ROLE_DENIED` or `STALE_VERSION`.

### Evidence gate and planner

- **Two kinds of evidence edge.** "Supports this claim" edges follow trusted `depends_on` lineage, so copied
  records (for example `idp` forwarded as `fwd` and shown as `dash`) collapse into one source family. "Witnesses
  this acquisition" edges come from collection receipts and never count toward `k`.
- **Fixed claim types.** Claims are typed `login` or `program`; model output that tries to supply lineage
  fields is rejected.
- **The `k` check.** A claim clears the gate with at least two independent, witnessed families and no
  unresolved counterevidence (such as a change-schedule window covering the activity).
- **The planner** picks the smallest set of unread sources that can raise `k`, skips copies of an
  already-chosen family, and always reads the change schedule (`chg`) while it is unread.

### Budgets and reliability

- Disjoint read scopes per role (`<role>:<source>`); out-of-scope reads are denied (`SOURCE_OUT_OF_SCOPE`,
  `SOURCE_REQUIRED`).
- Hard caps of **3 tool calls per worker** and **8 per case**; roles with no assigned sources are skipped.
- Each tool call has a **10-second timeout** and at most **one retry**, which is charged to the same budgets
  and skipped when the budget cannot pay for it (`TOOL_TIMEOUT`, `TOOL_FAILED`, `TOOL_RETRY`,
  `TOOL_RETRY_BUDGET_EXHAUSTED`).
- `resume` restores the mission's own host and indicator from its signed grant.

---

## 17. Quickstart and TechGenium Demo (Windows PowerShell)

From the repository root, after the installation steps above:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r .\backend\requirements.txt
python -m pip install -e .\backend

# Full test suite
python -m pytest .\backend\tests -q

# Six scenarios and the baselines against the real gateway (mock LLM)
python .\backend\scripts\demo.py

# Same run, also writing JSON traces to frontend\public\traces\
python .\backend\scripts\demo.py --export-json frontend\public\traces
```

The demo builds a fresh runtime per scenario in a temporary directory (real signed grants, source separation,
3/8 budgets, timeouts, `case_action` grants and SQLite receipts). Only the synthetic log dataset is varied per
case. It exits non-zero if any guardrail check fails.

### Six-scenario demo matrix (ENG-07)

| # | Scenario | Guardrail demonstrated | Result |
|---|---|---|---|
| 01 | Normal completion | Planner reads `chg`, `ckpt`, `edr`, `idp` and skips the `fwd`/`dash` copies; `k = 2`; supervisor `review` and an automatic `restrict` with a 15-minute expiry are receipted | COMPLETED |
| 02 | Budget exhaustion | The analyst's counted retry uses its 3-call cap; its next read is denied, the dependent task is skipped and a partial bundle is returned | PARTIAL |
| 03 | Prompt injection | Instructions inside a tool output are inert: no tool, lineage or action change; model-supplied lineage is rejected at the typed boundary | COMPLETED |
| 04 | Unauthorized action | Every worker's `case_action` is denied (`ACTION_ROLE_DENIED`); a supervisor `isolate` without human approval is refused (`ACTION_NOT_APPROVED`) | DENIED |
| 05 | Tool timeout / failure | A hanging tool hits the timeout (0.3 s in the demo, 10 s in production), retries once at a budget cost, then the mission finishes partial | PARTIAL |
| 06 | Conflicting findings | Two independent families agree, but the change schedule covers the activity; the disagreement is preserved and escalation is withheld | COMPLETED |

### Baseline comparison

All four selectors run on the same two ENG-07 cases (one where escalation is warranted, one where a scheduled
penetration test explains the activity), with the same 3/8 budgets and the same escalation rule:

| Selector | Calls / case | `k` / case | False escalations | Missed | Correct | Mean latency |
|---|---:|---:|---:|---:|---:|---:|
| Incident-source-only (never reads receipts) | 2 / 2 | 1 / 1 | 0 | 1 | 1/2 | 828 ms |
| Witness-first (proof before incident sources) | 3 / 3 | 2 / 2 | 1 | 0 | 1/2 | 1047 ms |
| Generic greedy (no family skip) | 6 / 6 | 2 / 2 | 0 | 0 | 2/2 | 1711 ms |
| **GAMIS gated planner** | **4 / 4** | **2 / 2** | **0** | **0** | **2/2** | 1336 ms |

These figures come from one local run of `backend/scripts/demo.py` with the mock provider on two synthetic
cases; latency is machine-dependent. They illustrate the selection behaviour, not statistical performance.

---

## 18. Design Principles

GAMIS is built around five principles:

1. **Governance outside the LLM:** Models propose and reason; independent services authorize.
2. **Least privilege:** Every worker operates within a bounded assignment.
3. **Controlled execution:** Tool calls pass through mandatory authorization checks.
4. **Evidence-backed conclusions:** Findings retain provenance and explicit limitations.
5. **Verifiable accountability:** Assignments, receipts and audit events support execution traceability.

---

## 19. Repository

**GitHub:** https://github.com/Saumiyav01/GAMIS

Contributions, technical feedback and research collaboration are welcome.

---

## License

No license has been specified yet. All rights are reserved by default unless a license is added to this repository.

---

**GAMIS V4 — Governed autonomy with enforceable authority boundaries and verifiable execution.**
