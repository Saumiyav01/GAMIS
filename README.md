<div align="center">

# GAMIS

### Governed Autonomous Multi-Agent Investigation System

**A local research prototype for evidence-backed investigations with authority enforced outside the model.**

<img src="docs/assets/gamis-architecture.svg" alt="GAMIS flow: mission, supervisor, authority, workers, gateway, synthetic tools, evidence and audit" width="100%">

![Python](https://img.shields.io/badge/Python-3.12%2B-DDF3E5?style=flat-square&labelColor=20262D) ![FastAPI](https://img.shields.io/badge/API-FastAPI-DDF3E5?style=flat-square&labelColor=20262D) ![SQLite](https://img.shields.io/badge/State-SQLite-DDF3E5?style=flat-square&labelColor=20262D) ![React](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript-F9E4EB?style=flat-square&labelColor=20262D) ![Status](https://img.shields.io/badge/Status-Local%20prototype-F9E4EB?style=flat-square&labelColor=20262D)

[Quick start](#quick-start) · [Architecture](#architecture) · [How it works](#how-it-works) · [Implementation](#implementation) · [Verification](#verification) · [Limitations](#limitations) · [Roadmap](#roadmap)

</div>

## Overview

An investigation agent needs access to records and tools, yet model-generated instructions are not a reliable authorization boundary. GAMIS separates proposed work from permission to execute it. A supervisor decomposes a mission, an independent Authority Service issues scoped signed assignments, and workers submit tool requests through a gateway that checks those assignments before dispatch.

The current target is **local investigation of generated synthetic security records**. It provides research, analysis and verification workers; evidence-linked claims; signed tool receipts; a hash-chained audit ledger; recovery checkpoints; a command-line interface; and a local API/dashboard. It does not connect to production systems. The central engineering contribution is the explicit trust boundary between model output and deterministic authorization code.

## Architecture

The diagram above shows the primary execution path. The supervisor proposes worker tasks but cannot grant itself permission. The Authority Service validates grant scope and signs assignments. Workers use the Secure Tool Gateway, which checks identity, signature, scope, expiry, permission, budget, approval and replay conditions before invoking a registered adapter. Receipts, evidence and audit events feed a structured report.

| Boundary | Implementation | Role |
|---|---|---|
| Mission and workers | `backend/gamis/agents/`, `runtime.py` | Decompose, execute and report on a mission |
| Authorization | `backend/gamis/authority/`, `security/` | Validate grants and sign/verify scoped assignments |
| Tool execution | `backend/gamis/gateway/`, `tools/` | Enforce tool policy; dispatch synthetic adapters |
| Provenance | `backend/gamis/evidence/`, `audit/`, `storage/` | Store content, receipts and chained events in local state |
| Interface | `backend/app/`, `gamis_dashboard.html` | Expose the runtime through a loopback API and dashboard |

The React/Vite project in `frontend/` is a separate **unconnected shell**. The served dashboard is `gamis_dashboard.html`. See [API contract](docs/API.md) and [architecture notes](docs/ARCHITECTURE.md); some phase wording in those older documents may lag the current code.

## How it works

1. The CLI or API submits an objective with synthetic host and indicator scope.
2. The supervisor proposes bounded tasks; the Authority Service validates and signs worker assignments.
3. Research, analysis and verification workers request registered tools through the gateway. The sample `case_action` adapter is disabled; the demo uses READ grants.
4. The gateway records decisions and signed receipts. Evidence and worker bundles retain references to the records used.
5. Aggregation correlates supporting and conflicting claims and produces an evidence-backed report.
6. Mission checkpoints permit validated resume; cancellation suspends the durable grant before further dispatch.

A signed receipt supports execution provenance. It does not prove that a worker's interpretation is correct.

## Capabilities and status

| Capability | Status | Evidence in repository |
|---|---|---|
| Scoped grants, signed assignments and tool checks | Implemented for local runtime | `backend/gamis/authority/`, `gateway/`, security tests |
| Three worker roles and structured reports | Implemented for synthetic investigations | `backend/gamis/agents/`, `runtime.py`, integration tests |
| Evidence store, audit chain and read-only verifier | Implemented | `backend/gamis/evidence/`, `audit/`, `cli.py` |
| Checkpoint recovery and bounded READ retry | Implemented with local limits | `backend/tests/integration/test_p6_p7_recovery.py` |
| Deterministic mock provider | Implemented | `backend/gamis/llm/provider.py`, integration tests |
| Ollama provider | Implemented; live inference unverified here | `backend/gamis/llm/provider.py`, mocked HTTP tests |
| FastAPI and served HTML dashboard | Implemented; browser validation not recorded | `backend/app/`, `gamis_dashboard.html` |
| React/Vite frontend | Shell only | `frontend/src/App.tsx` |
| Production tools and human ACTION approval | Not implemented | Sample ACTION adapter disabled |

## Implementation

| Layer | Technology |
|---|---|
| Backend | Python 3.12+, Pydantic, FastAPI, Uvicorn |
| Signing | Ed25519 via `cryptography` |
| State | SQLite and content-addressed local evidence objects |
| Models | Deterministic mock or locally configured Ollama (default model `qwen2.5:7b`) |
| Dashboard | Standalone HTML/JavaScript served by FastAPI |
| Separate frontend shell | React 18, TypeScript, Vite, Tailwind CSS |
| Tests | Pytest; `httpx` in development dependencies |

```text
GAMIS/
├── backend/
│   ├── app/                 # FastAPI adapter
│   ├── gamis/               # Runtime, agents, authority, gateway, evidence, audit
│   ├── seeds/               # Generated synthetic scenarios
│   ├── tests/               # Unit, integration, security and failure tests
│   └── pyproject.toml
├── docs/                    # API, status, architecture and decisions
├── frontend/                # React shell, not the served dashboard
├── scripts/                 # PowerShell launchers and data utilities
├── gamis_dashboard.html     # Dashboard served at /
└── docker-compose.yml       # PostgreSQL-only foundation, not runtime deployment
```

The runtime uses SQLite; the PostgreSQL compose file is a separate foundation and is not required for the quick start.

## Quick start

Prerequisites: Python 3.12+, Git and PowerShell for the supplied launch scripts. Use mock mode to run without Ollama. The commands below start at the repository root on Windows.

```powershell
git clone https://github.com/Saumiyav01/GAMIS.git
cd GAMIS
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".\backend[dev]"
Copy-Item .\backend\.env.example .\backend\.env
.\scripts\run.ps1 mission submit --provider mock
```

The command prints JSON with a `mission_id`, worker statuses, counts and a report. Mock mode exercises control flow with generated synthetic records; it does not measure model quality. The PowerShell launchers load `backend/.env`. The CLI can also be invoked with `python -m gamis` after installation.

To inspect a completed mission:

```powershell
.\scripts\run.ps1 mission status <mission_id>
.\scripts\run.ps1 mission report <mission_id>
.\scripts\run.ps1 mission receipts <mission_id>
.\scripts\run.ps1 mission evidence <mission_id>
```

To run the local API and dashboard, set `GAMIS_LLM_PROVIDER=mock` in `backend/.env`, then run:

```powershell
.\scripts\start-api.ps1
```

Open `http://127.0.0.1:8000/` for the dashboard or `/docs` for the generated API reference. The API is intended for loopback development and has no production authentication. See [API documentation](docs/API.md) for routes and configuration.

For local model inference, install and start Ollama separately, pull `qwen2.5:7b`, and submit with `--provider ollama`. This path requires a reachable Ollama service and has not been validated with a live model in this environment.

## Verification

Run the backend suite after installing development dependencies:

```powershell
python -m pytest backend\tests -q
```

The repository contains unit, integration, security and failure tests. The recorded status in [implementation notes](docs/IMPLEMENTATION_STATUS.md) describes earlier Windows Python 3.12 validation, but does not give a consolidated count. In this documentation environment, tests could not run because `pytest` is not installed (`python3 -m pytest` reports `No module named pytest`). No live Ollama, Docker or frontend build result is claimed here.

## Engineering decisions

- **Authority outside model output:** deterministic checks gate permissions even if a prompt or tool response contains hostile instructions.
- **Signed, bounded assignments:** a worker's permitted scope and budget travel with its assignment and are checked at dispatch.
- **Persistent local provenance:** receipts, evidence and hash-chained audit events make execution reviewable; verification is separate from report correctness.
- **Conservative recovery:** checkpoints are cross-checked before resume. Failed READ work has a bounded retry; uncertain ACTION work is not automatically replayed.

## Limitations

- The sample tools read generated synthetic data. No real incident detection, external connector or production action is demonstrated.
- Development signing keys are unencrypted. P3 issuance and worker-directory services retain in-memory state; some accounting is reconstructed during authorized resume.
- No authenticated human approval channel exists. ACTION is disabled in the sample registry and browser tool dispatch is unsupported.
- Token use is estimated. Ollama failures surface as errors; mock output is not a fallback for live inference.
- The API is unauthenticated and should be bound to loopback. Prompt injection may still affect analysis; deterministic controls aim to prevent it from expanding execution authority.
- The standalone dashboard has API tests, but no browser validation is recorded. The React shell is not integrated.

## Roadmap

| Area | Current state | Next step |
|---|---|---|
| Local governed runtime | Implemented for synthetic missions | Maintain tests and documentation |
| Live model path | Provider implemented, live run unverified here | Validate against a local Ollama instance |
| UI | HTML dashboard present; React shell separate | Browser validation and frontend integration |
| Deployment and approval | Development-only API; ACTION disabled | Authentication, durable approval channel and deployment hardening |
| Evaluation | Synthetic harness available | Reproducible model and performance measurements |

See the broader [phase roadmap](docs/ROADMAP.md); phase labels there reflect the original plan and differ from later implementation-status labels.

## References and license

Project-specific design records are in [`docs/adr/`](docs/adr/) and the [implementation status](docs/IMPLEMENTATION_STATUS.md). Dependency and model documentation: [Python](https://docs.python.org/3.12/), [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [cryptography](https://cryptography.io/), [Ollama](https://ollama.com/), [React](https://react.dev/) and [Vite](https://vite.dev/).

No license file is present. Reuse rights have not been granted by this repository.
