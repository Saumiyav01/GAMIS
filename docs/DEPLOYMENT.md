# GAMIS V4 Render demonstration

This deployment runs the existing FastAPI adapter and `gamis_dashboard.html` from the repository checkout.
It is a synthetic, deterministic demonstration—not a production incident-response service.

> **Ephemeral demo storage.** The checked-in Blueprint uses Render's **free tier**, which has no persistent disk.
> All runtime state lives in `/tmp/gamis` and is wiped on every restart, redeploy and idle spin-down (after about
> 15 minutes without traffic). Missions, receipts, the audit ledger, the Authority's worker directory and issuance
> ledger, and the deployment signing keys all start fresh each time. For a durable audit history, run GAMIS locally
> or use the optional persistent-disk configuration below.

## What the repository actually runs

- ASGI entry point: `app.main:app` from the `backend` root. `backend/app/main.py` creates the FastAPI app and
  `backend/app/api.py` adapts its routes to one existing `LocalRuntime`.
- `GET /` serves the repository-root `gamis_dashboard.html` using a path resolved from `main.py`; it does not
  serve the React shell. If the file is absent, `/` returns 503 rather than silently showing a placeholder.
- The runtime uses synthetic seeded `log_search` and `intel_lookup` READ tools through the existing signed
  Authority Service and Secure Tool Gateway. The dashboard cannot submit tool requests or make approvals.
- The app requires Python 3.12 or newer. The Blueprint pins Python 3.12.8. The build uses an editable install
  because the current runtime resolves seed JSON relative to the source checkout and the dashboard lives at
  the repository root.

## Create the Render service

1. Push the prepared repository branch to GitHub.
2. In Render, choose **New → Blueprint**, select `Saumiyav01/GAMIS`, and apply the checked-in `render.yaml`.
   The Blueprint creates a Python web service on the `free` plan, with its source root set to `backend`, state in
   the ephemeral `/tmp/gamis`, and automatic deploys from the selected branch. No payment method is needed.
3. Keep the generated values for `GAMIS_DEMO_PASSWORD`, `GAMIS_SESSION_SECRET`, and
   `GAMIS_PRODUCTION_KEY_PASSWORD` in Render's environment/secret store. Retrieve the generated demo password
   from the Render service settings and provide it to demo users using a separate secure channel. Do not put
   it in Git, a URL, browser code, or a public issue.
4. Wait for the deploy and Render's `/health` check. Only then copy the Render-provided HTTPS URL and test
   both `/health` and `/` in a browser. The project's own instance is `https://gamis-v4-demo.onrender.com`; its
   `/health` reports `provider: mock` and `action_enabled: false`.

The Blueprint's exact commands are:

```text
Root directory:      backend
Build command:       python -m pip install --upgrade pip && python -m pip install -e .
Start command:       uvicorn app.main:app --host 0.0.0.0 --port $PORT
Health-check path:   /health
Python:              3.12.8
Plan:                free (no persistent disk)
Runtime state:       /tmp/gamis                     (ephemeral)
Signing keys:        /tmp/gamis/deployment-keys     (ephemeral)
Provider:            mock
ACTION:              disabled
```

Render supplies `PORT`. Do not replace the start command with a fixed port or bind address. The editable
install is intentional for the current seed and dashboard path resolution; verify those paths before changing
the service root or packaging strategy.

## Environment and access

`render.yaml` configures `GAMIS_ENV=production`, `GAMIS_HOME=/tmp/gamis`,
`GAMIS_PRODUCTION_KEY_DIR=/tmp/gamis/deployment-keys`, `GAMIS_LLM_PROVIDER=mock`,
`GAMIS_ACTION_ENABLED=false`, and three-worker concurrency. It generates a password, a session-signing
secret, and an encryption passphrase for the deployment signing keys. The service fails closed at startup if
the required production credentials or key passphrase are missing.

The single configured demo account uses `GAMIS_DEMO_USERNAME` and `GAMIS_DEMO_PASSWORD`. The dashboard login
exchanges those credentials for an 8-hour HMAC-signed session cookie. The cookie is HttpOnly, Secure, and
SameSite=None in production; state-changing API requests also require a session-bound CSRF header. Credentials
and CSRF values are not stored in `localStorage` or embedded in JavaScript. All `/api/*` routes other than the
login/session bootstrap require authentication. `/docs`, `/redoc`, and `/openapi.json` are also protected;
`/health` remains public for Render's health check.

Same-origin dashboard/API use is the supported configuration. `GAMIS_CORS_ORIGINS` is empty in the Blueprint,
so no cross-origin browser origins are allowed by default. If a separate HTTPS frontend is intentionally
configured, set its exact origin(s), comma-separated—never `*`—in Render and verify cookie support in target
browsers. Do not put credentials in the dashboard's Connection URL. The dashboard connection uses `credentials`
cookies and displays connection/API errors rather than substituting fabricated mission data.

Request bodies are limited to 64 KiB. Per-process rate limits are 5 mission submissions/minute, 5 resumes/minute,
10 logins/minute, 30 model/evidence requests/minute, and 10 ledger verifications/minute per client address.
These limits are best-effort process-local controls, not a distributed abuse-prevention service. Keep the
single-instance configuration and monitor Render usage.

## Storage, key continuity, and recovery

The existing runtime writes all persistent state beneath `GAMIS_HOME`:

| Path | Contents |
|---|---|
| `missions.db` | Mission plans, reports, tasks, budgets, execution config, and recovery checkpoints |
| `audit.db` | Append-only audit events and signed audit checkpoints |
| `gateway.db` | Gateway receipts, budget usage, revocation status, and ACTION lifecycle state |
| `authority.db` | Authority worker directory (role, key ID, public key, allowed tools, status) and the assignment issuance ledger (every signed assignment, its digest, signature and revocation state) |
| `evidence.db` | Evidence metadata, receipts, bundles, provenance, and sanitized views |
| `evidence-objects/` | Content-addressed evidence objects |
| `deployment-keys/` | Per-deployment Ed25519 signing keys and public trust records |
| `trust.json` | Public verification keys |

**Free tier (the checked-in Blueprint): ephemeral.** `/tmp/gamis` is local to one instance and disappears with
it. There is nothing to back up, and a restarted service generates new deployment keys, so receipts from before a
restart cannot be verified afterwards. Treat the hosted demo as a disposable showcase, not an audit record.

**Persistent options.** A local run keeps state in `GAMIS_HOME` (default `~/.gamis`) across restarts. On Render, a
paid instance can attach a disk: set `plan` to a paid plan, add a `disk` with `mountPath: /var/data`, and set
`GAMIS_HOME=/var/data/gamis` and `GAMIS_PRODUCTION_KEY_DIR=/var/data/gamis/deployment-keys`. The production key
store is separate from `DevKeyStore`: it generates deployment-specific keys and writes encrypted PKCS#8
private-key files with restrictive POSIX permissions. `GAMIS_PRODUCTION_KEY_PASSWORD` is required to reopen those
files. With a persistent disk, retain this secret and the full disk data together in a protected password
manager/backup. Losing either prevents signature continuity; replacing the key directory or passphrase is not a
routine deploy.

With a persistent disk, back up the **entire** `GAMIS_HOME` directory as one recovery set, including every database, evidence
object, public trust record, and encrypted key file. For a simple consistent file copy, stop the service first;
then restart it after the copy. Protect backups with access controls and encryption. Restore the directory and
the same Render secrets before starting the service. Test recovery on a separate service before relying on a
backup. The SQLite databases and content store are separate persistence units, so a partial backup/restore can
break evidence/audit consistency. No automated backup/restore workflow or external immutable checkpoint archive
is configured by this repository.

Use one service instance: the current design has SQLite databases on local storage, in-process mission jobs,
and in-memory rate limits. It is not safe to horizontally scale this configuration, and a persistent disk does
not make the application a multi-instance service.

## LLM and ACTION policy

The public configuration uses `GAMIS_LLM_PROVIDER=mock`. It performs deterministic mock orchestration and
does **not** make LLM calls. The dashboard labels this mode. `OLLAMA_HOST` is not exposed by the mock health or
model endpoints; a browser cannot switch the hosted provider to Ollama. A future remote provider would require
an explicit reviewed integration and server-side secrets.

`GAMIS_ENV=production` forces `action_enabled` to false whatever `GAMIS_ACTION_ENABLED` says: the signed registry
keeps `case_action` disabled, ACTION grants cannot be issued, and the gateway refuses the request before any sink
work. The hosted mission grant allows READ only, creates no approval decisions, and exposes no production
connector. The allowed action path (signed receipt, 15-minute grant expiry, idempotent replay, `STALE_VERSION`
fencing) is demonstrated locally by `backend/scripts/demo_action_lifecycle.py`; see
[ACTION_LIFECYCLE.md](ACTION_LIFECYCLE.md).

## Local verification and limitations

From the repository root on Windows:

```powershell
python -m pip install -e .\backend
$env:GAMIS_ENV = "test"
$env:GAMIS_LLM_PROVIDER = "mock"
python -m pytest .\backend\tests\integration\test_api_dashboard.py -q
python -m pytest .\backend\tests -q
```

The authenticated hosted mode additionally requires Render's production secrets; on the free tier its state is
ephemeral. Local
test success does not prove a Render build, public routing, browser compatibility, or a live deployment.
The demonstration has one shared login, no per-user identity/authorization, no persistent human approval queue,
no live external connectors, no remote LLM, and no production HSM/KMS integration. Do not use it to process
real investigation data or authorize real-world actions.
