# Contributing to GAMIS

Thanks for taking a look. GAMIS is a research prototype; issues, reviews and focused pull requests are welcome.
Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

Requirements: Python 3.12, Node.js 20 (only for the web app), Git. Commands below are for Windows PowerShell
from the repository root; on macOS/Linux use `source .venv/bin/activate` and forward slashes.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
python -m pip install -e ".\backend[dev]"
```

No Ollama or network access is needed for tests: they use the deterministic mock provider and synthetic seed data.

## Run the backend tests

```powershell
$env:GAMIS_LLM_PROVIDER = "mock"
python -m pytest .\backend\tests -q
```

This is the same command CI runs (`.github/workflows/ci.yml`) on every push and pull request to `main`.

## Build the web app

```powershell
cd frontend
npm ci
npm run build      # tsc type-check + Vite production build; must finish with no errors
npm run dev        # optional: http://localhost:5173, proxies /api to a backend on 127.0.0.1:8000
```

If you change trace output, regenerate the saved traces with
`python .\backend\scripts\demo.py --export-json frontend\public\traces` and commit them in a separate commit.

## Submit a pull request

1. Branch from `main` (`feature/<short-name>` or `fix/<short-name>`).
2. Keep each pull request to one change, with tests for new behaviour or a regression test for a fix.
3. Run the backend tests, and `npm run build` if you touched `frontend/`.
4. Open the pull request against `main` and fill in the pull request template: what changed and how you verified
   it. CI must pass before merge; pull requests are merged with a merge commit. Add a line to the `Unreleased`
   section of [CHANGELOG.md](CHANGELOG.md) for user-visible changes.

Please do not commit secrets, populated `.env` files, private keys, SQLite state or anything under `backend/artifacts/`.
Security-relevant changes (authorization, gateway checks, signing, gating) should explain the threat they address.
To report a vulnerability, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
