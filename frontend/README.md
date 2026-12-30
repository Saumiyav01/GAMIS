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
cd frontend; npm ci; npm run dev
```

Vite requires Node 20.19+ on Node 20 or Node 22.12+ on newer releases. The mock run defaults to READ. Set `GAMIS_ACTION_ENABLED=true` on the local development API to opt into synthetic case effects.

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
path. To point a static deployment's Live Run at a separately hosted API, build with `VITE_API_BASE` set to that
API's origin (the API must allow the site's origin in `GAMIS_CORS_ORIGINS`). Selected saved scenarios are kept
in the URL hash, so links such as `#06_conflict` open a specific scenario.
