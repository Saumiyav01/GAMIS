# GAMIS trace viewer

A static React + TypeScript + Vite single-page app that replays the traces exported by
`backend/scripts/demo.py --export-json frontend/public/traces`. It needs no backend: everything is read from
`public/traces/` (`index.json`, `01_normal.json` to `06_conflict.json`, `baselines.json`).

Panels: scenario selector, signed work order with 3-per-worker / 8-per-case budget meters, dual-evidence graph
(claim support vs acquisition witness vs change-schedule conflict), gateway security and action timeline, and
the final EvidenceBundle with the four-selector baseline comparison.

```powershell
cd frontend
npm install
npm run dev        # local development server
npm run build      # production build in dist/
npm run preview    # serve dist/ locally
```

Deployment: `vite.config.ts` uses a relative base (`./`), so `dist/` works at a domain root (Vercel: build
command `npm run build`, output directory `dist`, root directory `frontend`) or under a GitHub Pages project
path. Selected scenarios are kept in the URL hash, so links such as `#06_conflict` open a specific scenario.
To refresh the data, re-run the demo export and rebuild.
