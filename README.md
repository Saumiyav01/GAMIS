# GAMIS V4
### Governed Autonomous Multi-Agent Investigation System

**Autonomous investigation. Enforced authority. Verifiable execution.**

GAMIS is a governed multi-agent investigation framework designed to execute complex investigative tasks through specialized AI agents while maintaining strict boundaries around permissions, authorization, tool execution, evidence handling and accountability.

Unlike conventional autonomous agent systems that rely primarily on LLM instructions to control behaviour, GAMIS places governance outside the LLM. Agents can investigate, analyse and verify information, but their execution authority is independently validated by the governance layer.

The objective is to combine autonomous reasoning with enforceable security boundaries and traceable execution.

---

## Live demo

**https://saumiyav01.github.io/GAMIS/**

1. **No-login review path.** The link above opens the read-only **Saved Traces** viewer on GitHub Pages. It is a
   static site that calls no backend and needs no credentials: all six demo scenarios, their signed work orders,
   evidence graphs, gateway timelines with receipt IDs, and evidence bundles are there immediately.
2. **Authenticated Live Run path.** The hosted backend at `https://gamis-v4-demo.onrender.com` runs real missions
   through the governed runtime and requires a login (credentials are not published). It runs on Render's free
   tier: the first request after it has been idle can take 30 to 60 seconds, only the deterministic `mock`
   provider is allowed, and case actions are disabled in production.

> **Ephemeral demo storage.** The hosted demo keeps all state in `/tmp/gamis`, which Render's free tier wipes on
> every restart, redeploy and idle spin-down (after about 15 minutes without traffic): missions, receipts, the audit
> ledger and signing keys start fresh each time. For a durable audit history run GAMIS locally (state in `~/.gamis`
> or `GAMIS_HOME`), or on a paid Render instance with a persistent disk; see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

To see an **allowed** governed action end to end (signed receipt, 15-minute expiry, idempotent replay and a
`STALE_VERSION` refusal), run the local sandbox `python backend/scripts/demo_action_lifecycle.py`, or read its
checked-in output in [docs/ACTION_LIFECYCLE.md](docs/ACTION_LIFECYCLE.md).

### Dashboard preview

![Saved Traces overview: six scenarios, each showing its status and whether its guardrail held](docs/assets/saved-traces-overview.png)

*Saved Traces, no login: the six scenarios with their outcome and guardrail status, the signed work order and the
start of the evidence graph for the normal run.*

![Evidence graph for the conflicting-findings scenario: k = 2 but escalation withheld because of change-schedule record L-019](docs/assets/evidence-graph.png)

*Conflicting findings: the forwarded copies collapse into one source, two independent sources give `k = 2`, and the
change-schedule record `L-019` is preserved as counterevidence, so escalation is withheld.*

![Gateway timeline with one signed receipt per allowed call, and the final evidence bundle](docs/assets/receipts-and-ledger.png)

*Gateway timeline: every request the gateway saw, in order, each allowed call with its signed receipt ID; below
it, the final evidence bundle with the gated claim, the counterevidence and the reads the planner skipped.*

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

![GAMIS architecture: the LLM supervisor proposes, the Authority Service signs, every worker tool call passes the Secure Tool Gateway (Allow = I ∧ G ∧ S ∧ B), and the evidence gate requires k ≥ 2 on every claim before any action](docs/assets/gamis-architecture.svg)

<details>
<summary>Text version of the diagram</summary>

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

</details>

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
| `OLLAMA_HOST` | `http://localhost:11434` | Local Ollama endpoint |
| `GAMIS_SUPERVISOR_MODEL` | `qwen2.5:7b` | Supervisor model |
| `GAMIS_WORKER_MODEL` | `qwen2.5:7b` | Default model shared by workers |
| `GAMIS_RESEARCH_MODEL` | unset | Optional Research Worker model override |
| `GAMIS_ANALYSIS_MODEL` | unset | Optional Analysis Worker model override |
| `GAMIS_VERIFICATION_MODEL` | unset | Optional Verification Worker model override |
| `GAMIS_LLM_TIMEOUT` | `90` | Per-request timeout in seconds |
| `GAMIS_LLM_RETRIES` | `1` | Bounded network retries |
| `GAMIS_LLM_TEMPERATURE` | `0.2` | Ollama generation temperature (0–2) |
| `GAMIS_LLM_CONTEXT_TOKENS` | `8192` | Ollama context limit |
| `GAMIS_WORKER_CONCURRENCY` | `3` | Maximum scheduled workers (1–32) |
| `GAMIS_HOME` | `$HOME\.gamis` | Persistent database, evidence, and key location |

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
session, request protections, and deterministic mock-only provider while preserving the same governed runtime.
It runs on Render's free tier with ephemeral state in `/tmp/gamis` (keys under `/tmp/gamis/deployment-keys`), so
missions, receipts and signing keys are discarded whenever the service restarts or sleeps. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for exact deployment steps and limitations.
Neither runtime exposes browser-triggered adapter calls, authority changes, approval decisions, or synthetic
scenario simulation. Because no persistent human approval queue or GAMIS-backed evaluation runner exists,
those dashboard capabilities remain explicitly unsupported. API schemas and route semantics are documented in
[docs/API.md](docs/API.md).

## 12. Security and known limitations

- Worker tool calls are authenticated with Ed25519 credentials and checked against signed grants and
  assignments, including scope, expiry, revocation, tool registry integrity, operation permission, strict
  arguments, and persistent worker/mission budgets.
- READ and ACTION permissions are independent. Workers only ever hold READ assignments. The supervisor's
  simulated `case_action` needs a separate 15-minute ACTION grant, a stable idempotency key and the current case
  version; `isolate` also needs human approval. It is enabled for local runs and the sandbox lifecycle demo, and
  always disabled when `GAMIS_ENV=production` (the hosted demo).
- An uncertain ACTION is never retried. It remains `UNCERTAIN` until a trusted operator provides a
  reconciliation reference; reconciliation does not redispatch it.
- The demo uses synthetic, in-memory tool adapters. It is not a production connector and has no real external
  action capability.
- Local development Ed25519 keys are persisted outside the source tree as unencrypted PEM files and are **not
  production key management**. The hosted demo has a separate encrypted on-disk key store, but no HSM/KMS
  integration; neither key store is suitable for real-world production authorization.
- Mission status, gateway budgets/idempotency/actions, evidence, reports, audit records, the Authority's worker
  directory and its assignment issuance ledger persist in local SQLite (`authority.db` holds the last two). A
  disabled or revoked worker, a revoked assignment and the cumulative per-grant budgets survive restarts, and the
  Gateway refuses a revoked assignment even while its signature is still valid.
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
- The synthetic demo grants READ only and disables ACTION, so it has no outstanding human approval to restore.
  Protected ACTION approvals remain request-bound and must be revalidated for each dispatch; approval tokens are
  never replayed during recovery. The assignment issuance ledger and worker directory are durable (SQLite); on an
  authorized resume, persisted signed assignments are re-verified and any not yet in the ledger are recorded.

See [Implementation status](docs/IMPLEMENTATION_STATUS.md), [Architecture](docs/ARCHITECTURE.md), and
[Roadmap](docs/ROADMAP.md).

## 14. Tests

```powershell
python -m pip install -e ".\backend[dev]"
python -m pytest .\backend\tests
```

From the repository root, `python -m pytest .\backend\tests -q` runs the full suite (633 tests at the time of
writing). Continuous integration (`.github/workflows/ci.yml`) runs `python -m pytest backend/tests -q` on every
push and pull request to `main` and `feature/evidence-gating`. The TechGenium demo and its JSON traces:

```powershell
python .\backend\scripts\demo.py --export-json frontend\public\traces
```

## 15. Build the single source archive

From the repository root, run:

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
| `log_search` | Scoped READ | Workers, only for the sources assigned to their role | Collect incident logs and observations, filtered by `source` |
| `intel_lookup` | Scoped READ | The role assigned the `intel` read (the Verification worker in planned cases) | Enrich the case indicator or find counterevidence, through the same gateway, budgets and signed receipts. Reported beside the evidence gate; never counts toward `k` |
| `case_action` | Scoped WRITE | **Supervisor only**, through the gateway's `execute_action` | Simulated, version-fenced, idempotent case write: `review`, `restrict`, `isolate`. Shown in the local [action lifecycle sandbox](docs/ACTION_LIFECYCLE.md); disabled on the public Render demo |

A worker that calls `case_action` is denied and audited (`ACTION_ROLE_DENIED`) before any registry, adapter or
sink work happens.

### Action approval policy

| Verb | Policy |
|---|---|
| `review` | Low risk. Requests analyst review on the case; logged through the supervisor. |
| `restrict` | Automatic with a valid `ACTION` grant; no human approval. The restriction expires **15 minutes** after it is applied. |
| `isolate` | Requires a valid `ACTION` grant **and** explicit human approval (`approved_by`) recorded on that grant. Agents cannot approve. |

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

Contributions, technical feedback and research collaboration are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md),
the [Code of Conduct](CODE_OF_CONDUCT.md), [CHANGELOG.md](CHANGELOG.md) and, for vulnerability reports,
[SECURITY.md](SECURITY.md).

---

## 20. Reviewing GAMIS

### For reviewers

Everything needed to check the claims in this README is in the repository, and none of it needs a login:

- **Read the code.** The authorization path is `backend/gamis/authority/` (signed grants and assignments),
  `backend/gamis/gateway/` (the Secure Tool Gateway and its receipts), `backend/gamis/aggregation/` (the
  evidence gate and source planner) and `backend/gamis/evidence/` (bundles and integrity checks).
- **Run the tests.** `python -m pytest .\backend\tests -q` runs the whole suite offline with the mock provider
  and synthetic data (see [CONTRIBUTING.md](CONTRIBUTING.md)). CI runs the same command on every push to `main`.
- **Browse the saved traces.** The web app on GitHub Pages, https://saumiyav01.github.io/GAMIS/, opens on
  **Saved Traces**: the six demo scenarios exported by `backend/scripts/demo.py`, with work orders, the evidence
  graph, gateway timeline and evidence bundle. It is a static site and calls no API. **Live Run** needs a running
  backend and, on the hosted demo, a login. See [Live demo](#live-demo) for both paths.

The examples below are real objects produced by this code, abridged only by leaving fields out. They come from a
local mock run of case ENG-07 and from the saved `06_conflict` trace. All data is synthetic, and the signing keys
were throwaway local development keys. Where an example is abridged, whole fields are left out and the text says
which; no signature, key ID or digest is truncated.

### HTTP API with curl

Against a local API started with `.\scripts\start-api.ps1` (unauthenticated loopback mode):

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/api/auth/session
```

```json
{
  "status": "ok",
  "service": "GAMIS",
  "provider": "mock",
  "provider_endpoint": null,
  "mock_mode": true,
  "action_enabled": false,
  "ledger_id": "gamis-local-audit",
  "ledger_sequence": 5,
  "timestamp": "2026-12-31T07:43:02.733384+00:00"
}
{"authentication_required": false, "authenticated": true, "csrf_token": ""}
```

On the hosted demo `/api/auth/session` reports `"authentication_required": true`. Sign in first, keep the session
cookie and send the returned CSRF token on state-changing requests:

```bash
curl -s -c jar.txt -H "Content-Type: application/json" \
     -d '{"username": "gamis-demo", "password": "<GAMIS_DEMO_PASSWORD>"}' \
     https://<your-service>.onrender.com/api/auth/login          # returns {"authenticated": true, "csrf_token": "..."}
curl -s -b jar.txt https://<your-service>.onrender.com/api/missions
```

Routes and schemas: [docs/API.md](docs/API.md).

### Signed work order (agent assignment)

The Authority Service signs each worker's bounded assignment. This one lets the evidence reader make one READ
call, only against the `edr` source on host `ws-07`. Omitted here: `task_description`, `success_criteria`,
`tool_call_limits`, `required_evidence` and `stopping_conditions`.

```json
{
  "signature_metadata": {
    "signature_version": 1,
    "algorithm": "Ed25519",
    "canonicalization": "RFC8785",
    "object_type": "gamis.agent_assignment.v1",
    "key_id": "gk-822b994beca2c48cce2e96d69b4aebdd",
    "key_version": 1,
    "signer_identity": {
      "principal_id": "authority-local",
      "principal_type": "AUTHORITY_SERVICE"
    },
    "signed_at": "2026-12-31T07:42:14.597061Z",
    "payload_digest": "27078b7d92a283ac51cf3829436d76c6d45a13fdefb19518af20cf63b12a069c",
    "signature": "rv8yrGzZ4qRj-uBxPz8KY-bCfBXRVPPcKA2QaWVqgIQMrw3IRQXaRaaB6VGnLZiKuTCNFo9XFTe_wEUUMnsdBg"
  },
  "assignment_id": "ASG-MIS-a586fa3fa7fe-research",
  "mission_id": "MIS-a586fa3fa7fe",
  "grant_id": "GRANT-b41bd7a3921a",
  "worker_id": "worker-reader-1",
  "worker_role": "evidence-reader",
  "task_objective": "Collect relevant synthetic network and authentication event evidence.",
  "authorized_scope": [
    {
      "resource_type": "dataset",
      "selector": "synthetic-seeds"
    },
    {
      "resource_type": "host",
      "selector": "ws-07"
    },
    {
      "resource_type": "indicator",
      "selector": "203.0.113.61"
    },
    {
      "resource_type": "source",
      "selector": "evidence-reader:edr"
    }
  ],
  "permitted_tools": [
    "intel_lookup",
    "log_search"
  ],
  "permitted_operations": [
    {
      "tool_id": "log_search",
      "operation_id": "search",
      "permission_class": "READ"
    },
    {
      "tool_id": "intel_lookup",
      "operation_id": "lookup",
      "permission_class": "READ"
    }
  ],
  "forbidden_actions": [
    "case_action",
    "all ACTION operations"
  ],
  "permission_class": "READ",
  "resource_limits": {
    "max_tool_calls": 1,
    "max_wall_clock_seconds": 600,
    "max_tokens": 8000,
    "max_cost_units": 20,
    "max_evidence_bytes": 100000
  },
  "issued_at": "2026-12-31T07:42:14.597061Z",
  "expires_at": "2026-12-31T08:12:14.597061Z",
  "policy_version": {
    "policy_id": "gamis-sample-policy",
    "version": "1.0.0",
    "policy_digest": null
  }
}
```

### Gateway-signed execution receipt

The Secure Tool Gateway signs a receipt for every execution. It binds the request, arguments and result by
digest. A receipt proves that a call happened and what it returned, not that any interpretation of it is true.
Complete object:

```json
{
  "signature_metadata": {
    "signature_version": 1,
    "algorithm": "Ed25519",
    "canonicalization": "RFC8785",
    "object_type": "gamis.tool_receipt.v1",
    "key_id": "gk-3c7935ede6dd0227ac146407639090a8",
    "key_version": 1,
    "signer_identity": {
      "principal_id": "gateway-local",
      "principal_type": "TOOL_GATEWAY"
    },
    "signed_at": "2026-12-31T07:42:14.808965Z",
    "payload_digest": "3b738f548550036c20e45402c1ce6f75a6b8ce114b29f26961d8e11a3497cbcb",
    "signature": "vlQXtZnJjSJR6vk3W5fuwKuh8HGa_tVlTzv273IcyyNeXNp22IMVEx95tWLi2Id7TB6fUkJDMnMb0bHVLs_ECQ"
  },
  "receipt_id": "receipt-c380c419ac424adcac64b3f622df12a5",
  "request_id": "REQ-0d878273d5c348519bc0be3644c5c669",
  "request_digest": "e5c4719b94fa7ce35268f15e3dbcd46f4990d318bea836d578f161a35cf0c02f",
  "mission_id": "MIS-a586fa3fa7fe",
  "assignment_id": "ASG-MIS-a586fa3fa7fe-research",
  "worker_id": "worker-reader-1",
  "tool_id": "log_search",
  "tool_version": "1.0.0",
  "operation_id": "search",
  "permission_class": "READ",
  "arguments_digest": "d98ad720d0e0e34f24aa5f9f0e6ea85f8206e2bd2e531ddaa12ff6e63f9f345a",
  "result_digest": "918863a9707d226cbe1a640e01b45e4066cf169f2d5389b60d8f369a1600c78b",
  "execution_status": "SUCCEEDED",
  "error_code": null,
  "started_at": "2026-12-31T07:42:14.801979Z",
  "completed_at": "2026-12-31T07:42:14.808965Z",
  "correlation_id": "CORR-MIS-a586fa3fa7fe",
  "gateway_identity": {
    "principal_id": "gateway-local",
    "principal_type": "TOOL_GATEWAY"
  },
  "policy_version": {
    "policy_id": "gamis-sample-policy",
    "version": "1.0.0",
    "policy_digest": null
  }
}
```

### Evidence bundle

Each worker signs an `EvidenceBundle` linking its claims to evidence items, and each item to the gateway receipt
it came from. Abridged: one evidence item with part of its content, and a shortened `signature_metadata` that
keeps `algorithm`, `object_type`, `signer_identity`, `payload_digest` and the full `signature` (omitted:
`signature_version`, `canonicalization`, `key_id`, `key_version`, `signed_at`). The mock worker found no
contradicting evidence in this run; the next example shows counterevidence.

```json
{
  "signature_metadata": {
    "algorithm": "Ed25519",
    "object_type": "gamis.evidence_bundle.v1",
    "signer_identity": {
      "principal_id": "worker-intel-1",
      "principal_type": "WORKER"
    },
    "payload_digest": "0242db17a7b42d01e1a13bcc984f8fd5855b1f4893d27ba087cd4efb78d9acdb",
    "signature": "Drxurg4c6f2se23t84OqDs9dpt4yggrOysAke5JxsCufwr7DBC_FOsuUes-4aw3DR2X28fjgqLsxMM36bmwvBg"
  },
  "evidence_bundle_id": "BND-MIS-a586fa3fa7fe-analysis",
  "mission_id": "MIS-a586fa3fa7fe",
  "assignment_id": "ASG-MIS-a586fa3fa7fe-analysis",
  "worker_id": "worker-intel-1",
  "claims": [
    {
      "claim_id": "CLM-1",
      "statement": "Repeated failed logins followed by a successful login from the same source are suspicious.",
      "supporting_evidence_ids": [
        "EV-MIS-a586fa3fa7fe-worker-intel-1-receipt-dd3d7c05974e4ed8b66670eb135920b6-L-015"
      ],
      "contradicting_evidence_ids": [],
      "confidence": 0.75,
      "rationale": "Deterministic mock assessment of synthetic evidence.",
      "disputed": false
    }
  ],
  "evidence_items": [
    {
      "evidence_id": "EV-MIS-a586fa3fa7fe-worker-intel-1-receipt-dd3d7c05974e4ed8b66670eb135920b6-L-015",
      "source": "log_search",
      "source_type": "TOOL_RESULT",
      "source_record_id": "L-015",
      "content": {
        "id": "L-015",
        "event_type": "login_anomaly",
        "source": "idp",
        "depends_on": [],
        "host": "ws-07",
        "user": "erin",
        "message": "Impossible-travel login for erin"
      },
      "integrity_digest": "17ea49cc9075020d4ff38a6ab40b661bf7adcc3f289a7257416a6fa351b623ad",
      "receipt_id": "receipt-dd3d7c05974e4ed8b66670eb135920b6"
    }
  ],
  "supporting_evidence": [
    "EV-MIS-a586fa3fa7fe-worker-intel-1-receipt-dd3d7c05974e4ed8b66670eb135920b6-L-015"
  ],
  "contradicting_evidence": [],
  "assumptions": [
    "Only synthetic source data was available."
  ],
  "confidence": 0.75,
  "referenced_tool_receipts": [
    "receipt-dd3d7c05974e4ed8b66670eb135920b6"
  ],
  "tool_call_history": [
    {
      "sequence_number": 0,
      "request_id": "REQ-a6e700fd578f4cce907ec448550a008f",
      "receipt_id": "receipt-dd3d7c05974e4ed8b66670eb135920b6",
      "tool_id": "log_search",
      "operation_id": "search",
      "execution_status": "SUCCEEDED",
      "requested_at": "2026-12-31T07:42:15.012276Z"
    }
  ],
  "completion_status": "complete",
  "limitations": [
    "Only synthetic log and intelligence sources are available."
  ],
  "generated_at": "2026-12-31T07:42:15.075671Z"
}
```

### Counterevidence: escalation withheld

The case-level bundle combines the workers' bundles with the deterministic evidence gate. In the saved
`06_conflict` scenario two independent sources support the login, but a scheduled penetration-test window is
preserved as counterevidence, so escalation is withheld (abridged):

```json
{
  "mission_status": "COMPLETE",
  "receipt_ids": [
    "receipt-3f093ce9a419433994186c80a296f829",
    "receipt-a7b496d3e4704302b960554f9d83c618",
    "receipt-bb8be3dfbe1740d1a2452a1c7fec50a2",
    "receipt-cb0ef568cf1d4947867f0117a382038c"
  ],
  "gated_claim": {
    "claim": {
      "claim_id": "C1",
      "claim_type": "login",
      "subject": "erin@ws-07",
      "supporting_record_ids": [
        "L-018",
        "L-015"
      ],
      "contradicting_record_ids": [
        "L-019"
      ]
    },
    "k": 2,
    "eligible": false,
    "families": [
      "edr",
      "idp"
    ],
    "deficits": [
      "unresolved_counterevidence"
    ],
    "contradictions": [
      "L-019"
    ],
    "unwitnessed_families": []
  },
  "counterevidence": [
    "L-019"
  ],
  "disagreements": [
    {
      "record_id": "L-019",
      "kind": "change_schedule_covers_activity",
      "resolution": "preserved; escalation withheld"
    }
  ],
  "final_action_effect": {
    "actions": [],
    "withheld": "CHG-4471 penetration-test window covers the login"
  }
}
```

---

## License

GAMIS is released under the [MIT License](LICENSE). Copyright (c) 2026 Saumiya Varalakshmi E.

---

**GAMIS V4 — Governed autonomy with enforceable authority boundaries and verifiable execution.**
