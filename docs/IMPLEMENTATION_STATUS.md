# Implementation Status

_Last updated: GAMIS V4 P0-P7 local synthetic implementation._

| Phase | Status |
|---|---|
| P0 | **Complete** — synthetic datasets, mock tools, failure injection, and evaluation harness. The frontend remains an unbuilt shell. |
| P1 | **Complete** — strict schemas, canonicalization, Ed25519 signatures, key/trust handling, Authority Service, registry, and assignment verification. |
| P2 | **Complete** — append-only SQLite audit ledger, signed checkpoints, content-addressed evidence store, sanitization, and read-only verification CLI. |
| P3 | **Implemented** — signed grant/assignment issuance and verification, worker directory, revocation/status components, and permission/budget policy. The worker directory and assignment issuance ledger are durable in SQLite (`authority.db`): worker status, revoked assignments and cumulative grant budgets survive restarts. |
| P4 | **Implemented** — mandatory local Secure Tool Gateway with worker authentication, grant/assignment/scope/expiry/revocation checks, registry/schema/permission enforcement, persistent budgets and request/action tracking, signed receipts, audit, and evidence integration. |
| P5 | **Implemented for local synthetic investigations** — Ollama and deterministic mock providers, LLM-proposed task decomposition, LLM-generated role-specific worker findings and final assessment, required evidence references validated against collected IDs, per-worker model configuration, persistent mission orchestration, signed worker EvidenceBundles, CLI, and synthetic end-to-end mission. Live Ollama inference is **NOT VERIFIED** in this environment. |
| P6 | **Implemented for local synthetic investigations** — evidence correlation, conflict preservation, claim verification, provenance, confidence factors, evidence gaps, and structured evidence-backed reporting. |
| P7 | **Implemented with local-runtime limits** — append-only mission checkpoints, checkpoint/audit cross-checks, bounded READ-only retry, restart resume, cancellation, partial reports, budget/evidence/receipt inventory, and recovery events. No automatic external ACTION read-back is available. |

## P0 foundation

- Deterministic synthetic log, intelligence, investigation, attack, and failure datasets.
- Mock `log_search`, `intel_lookup`, and disabled-by-default `case_action` adapters.
- Failure injection and a baseline evaluation harness.
- Frontend assets are present as a shell but have not been built or browser-validated.

## Security and operational limitations

- The demonstration only connects to synthetic in-memory tools. It has no production-system access or real external action capability.
- ACTION permission is separate from READ. The supervisor's simulated `case_action` needs its own 15-minute ACTION grant, an idempotency key and the current case version; `isolate` also needs a recorded human approval. It runs locally and in the sandbox lifecycle demo (`backend/scripts/demo_action_lifecycle.py`) and is always disabled when `GAMIS_ENV=production`. A real authenticated human approval channel is **not implemented**.
- An uncertain action is not automatically retried. Reconciliation records an operator verification and evidence reference; it does not dispatch the operation again or establish automatic read-back of a real-world state.
- Runtime grant execution status, mission checkpoints, Gateway budgets/idempotency/action state, evidence, and reports are persisted in SQLite. Checkpoints are digest-chained and append-only, and the latest checkpoint must match the audit ledger before resume.
- Failed READ-only tasks may be retried once. ACTION work is not automatically retried. Resuming requires an active, unexpired, signature-valid grant; expired assignments are never refreshed or reactivated. Cancel suspends the durable grant before stopping new executions. Recovered signed assignments are restored to the Authority's accounting ledger and rechecked.
- Approval tokens are not persisted/replayed. Protected ACTION approval is request-bound and must be obtained and verified per dispatch. The demo has no pending approvals because ACTION is disabled.
- The P3 worker directory and assignment issuance ledger are SQLite-backed. Startup re-registers the standard workers without re-enabling a disabled or revoked one, assignment IDs are unique across the ledger, and each ledger write re-checks the grant inside its own `BEGIN IMMEDIATE` transaction. The Gateway refuses a revoked assignment even while its signature is valid. Grant runtime status for new assignments (`InMemoryGrantStatusStore`) is still per process; the Gateway's own grant status is durable.
- `DevKeyStore` private keys are unencrypted and intended only for local development. The prepared hosted demo has a separate encrypted, persistent software-key store, but no HSM/KMS integration.
- Token consumption is estimated from prompt size; inference token counts and cost units are not measured.
- The mock provider verifies wiring and control flow, not model quality. Ollama and model weights must be installed locally and are not included.
- Live Ollama inference has not been validated in this environment; the local Ollama endpoint was unavailable during the last check. Ollama-mode API behavior is exercised with a mocked HTTP transport in tests, not by a real installed model.
- Ollama failures do not switch to mock mode. Connection, missing-model, invalid API JSON, and invalid structured output are surfaced as errors; configured supervisor and worker models are checked before mission creation.
- No Docker/frontend build validation or production deployment claim is made.

## Hosted demonstration preparation

- **Deployed on Render's free tier** at `https://gamis-v4-demo.onrender.com`: `render.yaml` configures the
  existing FastAPI adapter (`app.main:app`) and `gamis_dashboard.html`, Python 3.12.8, Render's `$PORT`,
  `/health`, and a single free web instance with **ephemeral** state in `/tmp/gamis` (wiped on restart, redeploy
  and idle spin-down). A paid instance with a persistent disk at `/var/data` is the optional durable path; see
  [Deployment](DEPLOYMENT.md).
- Production mode requires a dashboard password, HMAC session secret, and private-key encryption passphrase
  from the deployment secret store. It generates per-deployment Ed25519 keys under `GAMIS_PRODUCTION_KEY_DIR`
  (ephemeral on the free tier); it does not use `DevKeyStore` keys.
- Production API routes and OpenAPI docs require an authenticated HttpOnly cookie session. State-changing
  requests require a CSRF token. Request bodies are capped at 64 KiB, selected endpoints are rate-limited per
  process, and production CORS is same-origin unless exact HTTPS origins are configured.
- The hosted provider is enforced as deterministic mock. The provider endpoint is not reported in mock health,
  Ollama selection is rejected in production, and the dashboard clearly states that no LLM inference occurs.
  The existing READ-only mission grant, Authority Service, signed assignments, worker identities, and Secure
  Tool Gateway remain in use; ACTION remains disabled and there is no approval simulation.
- The hosted SQLite mission, audit, Gateway, Authority and evidence databases plus evidence objects, signing keys,
  and public trust store use `GAMIS_HOME` (`/tmp/gamis`, ephemeral on the free tier). The service must stay
  single-instance; with a persistent disk, data/key backups must be taken together. See
  [Deployment](DEPLOYMENT.md) for limitations and recovery procedure.
- Render serves the repository's existing HTML dashboard at `/`. The React web app (Saved Traces and Live Run)
  is published separately on GitHub Pages.

## Validation

Verified on Windows with Python 3.12.5:

```powershell
python -m pytest .\backend\tests\integration\test_p6_p7_recovery.py -q
python -m pytest .\backend\tests\integration\test_p4_p5_local.py -q
python -m pytest .\backend\tests -q
```

The focused P6/P7 command validates evidence correlation/conflict preservation, checkpoint tamper detection,
runtime-close/reopen recovery, cancellation denial, and bounded READ-only retry/audit. The P4/P5 regression
command retains the existing Authority/Gateway/Ollama integration coverage. Final exact counts are recorded
after the consolidated backend run. The real local Ollama endpoint was unavailable in the prior validation;
live inference remains **NOT VERIFIED**. The source archive excludes virtual environments, `.env`, private keys,
and runtime databases and is checked against its manifest and ZIP CRC.
