# GAMIS web app

A React + TypeScript + Vite single-page app with two modes:

- **Live Run**: submits a real mission to the FastAPI backend (`POST /api/missions`) and streams every gateway
  decision over Server-Sent Events (`GET /api/missions/{id}/stream`): signed grant, task steps, tool calls,
  denials, timeouts and counted retries, and case actions. When the `complete` event arrives, the work order,
  budget meters, dual-evidence graph, gateway timeline and EvidenceBundle render from the live trace.
- **Saved Traces**: replays the traces exported by `backend/scripts/demo.py --export-json frontend/public/traces`
  (`index.json`, `01_normal.json` to `06_conflict.json`, `baselines.json`). It needs no backend, so static
  deployments (GitHub Pages) always work. If the API is unreachable, the app stays in this mode.

## Run backend and frontend together (Windows PowerShell, two terminals)

```powershell
# Terminal 1, repository root: the API on http://127.0.0.1:8000
.\scripts\start-api.ps1

# Terminal 2: the web app on http://127.0.0.1:5173 (Vite proxies /api and /health to the API)
cd frontend; npm install; npm run dev
```

The provider is chosen per run in the Live Run panel (`mock` needs no Ollama). Live Run offers three cases: **ENG-08** (clean: the gate clears and, with "restrict auto-allowed", the supervisor
applies review and a 15-minute restrict while isolate waits for human approval), **ENG-07** (disputed: a scheduled
penetration-test window covers the login, so escalation is withheld), and **INV-001** (the original web-01
investigation).

## Build and deploy

```powershell
npm run build      # production build in dist/
npm run preview    # serve dist/ locally
```

`vite.config.ts` uses a relative base (`./`), so `dist/` works at a domain root or under a GitHub Pages project
path. Selected saved scenarios are kept in the URL hash, so links such as `#06_conflict` open a specific scenario.

## Live Run against a login-protected server (Render)

When the server enforces login (`GAMIS_ENV=production`), Live Run first asks `GET /api/auth/session`. If no valid
session exists it shows a **Sign in** form that posts to `/api/auth/login` (the `GAMIS_DEMO_USERNAME` /
`GAMIS_DEMO_PASSWORD` configured on the server). The session lives in the server's HttpOnly cookie; the CSRF token
returned by the server is kept only in memory and re-read from `/api/auth/session` after a reload. Every request
uses `credentials: "include"`, the stream uses `EventSource(..., { withCredentials: true })`, and mission submission
sends `X-CSRF-Token`. A **Sign out** button appears beside the run form, and a `401` during a run (an expired
session) returns to the sign-in form. Saved Traces never calls the API, so it needs no login.

To point a static build at a separately hosted API, set `VITE_API_BASE_URL` (the older `VITE_API_BASE` still works)
to the API's origin at build time, and list the site's origin in the API's `GAMIS_CORS_ORIGINS`:

```powershell
$env:VITE_API_BASE_URL = "https://gamis-v4-demo.onrender.com"; npm run build
```

The GitHub Pages workflow reads the optional repository variable `GAMIS_API_BASE_URL` for this. Leave it unset and
the Pages site stays a saved-traces-only viewer. A cross-site session cookie (`SameSite=None; Secure`) is required
for a Pages-hosted Live Run; browsers that block third-party cookies (Safari by default) will keep showing the
sign-in form there, and Saved Traces is unaffected.
