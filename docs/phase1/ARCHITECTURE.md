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
