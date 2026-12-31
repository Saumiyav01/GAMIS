# Changelog

All notable changes to GAMIS are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

No version has been tagged yet. 0.2.0 is the version the initial release declared in `backend/pyproject.toml`;
0.5.0 is the proposed first tag and collects everything merged since. There were no 0.3.0 or 0.4.0 releases.

## [Unreleased]

### Added

- **Durable Authority state:** the worker directory and the assignment issuance ledger are stored in SQLite
  (`authority.db`). Issued assignments still verify after a restart, duplicate assignment IDs are rejected, worker
  disablement and revocation persist (revocation is permanent), and cumulative grant budgets carry over. Each ledger
  write re-checks the grant inside its own transaction.
- The gateway refuses a revoked assignment (`ASSIGNMENT_REVOKED`) even while its signature is still valid.
- **Scoped `intel_lookup` in the main path:** a reserved `intel` read lets the Verification worker check the case
  indicator through the same gateway, budgets and signed receipts as log reads. Live ENG-07/ENG-08 runs and the
  `06_conflict` demo scenario use it; findings are reported as `enrichment` beside the gate and never count toward
  `k`. New synthetic intel records for the ENG-07 and ENG-08 indicators.
- **Action lifecycle sandbox** (`backend/scripts/demo_action_lifecycle.py`, `docs/ACTION_LIFECYCLE.md`): an allowed
  `restrict` with a gateway-signed receipt, `ACTION_GRANT_EXPIRED`, an idempotent replay and a `STALE_VERSION`
  refusal, after both claims clear `k >= 2`. Its sanitized trace is committed and reproducible.
- `/health` reports `storage` (`ephemeral` on the free-tier hosted demo), and Live Run shows an "Ephemeral demo
  storage" note when connected to it.

### Changed

- Hosted-storage documentation (`render.yaml`, README, `docs/DEPLOYMENT.md`, `docs/IMPLEMENTATION_STATUS.md`)
  describes the free tier's ephemeral `/tmp/gamis` and the optional persistent-disk path.

## [0.5.0] - 2026-12-31

### Added

- **Dual-evidence gating** with fixed claim types (`login`, `program`), trusted `source` / `depends_on` lineage
  and acquisition-witness checks. Model output cannot set lineage or claim types (`850a620`).
- **Synthetic cases** ENG-07 (disputed: a scheduled penetration-test window covers the login, `a0273ac`) and ENG-08
  (clean: the gate clears, `6055e23`).
- **Source separation:** each worker role reads its own sources, the gateway denies out-of-scope reads, and tool
  calls are capped at 3 per worker and 8 per case, retries included (`2780e25`).
- **Smallest-set source planner** that always reads the change schedule and only reads sources that can raise `k`
  (`74a5528`).
- **Case actions** `review`, `restrict` (15 minutes) and `isolate` (human approval required), through separate
  ACTION grants with expiry, idempotency keys and version fencing (`24cd092`).
- **Demo runner:** six scenarios through the real gateway, three baseline selectors and JSON trace export
  (`f7c0076`).
- **Render deployment** with a password login, signed HttpOnly session cookie, CSRF token, request size and rate
  limits, and encrypted per-deployment signing keys (`93833d1`).
- **Static trace viewer** (React, Vite, Tailwind) with work order, evidence graph, gateway timeline, evidence bundle
  and baseline chart, deployed to GitHub Pages (`08639e3`, `2024a7f`; pull request #2).
- **Live missions over Server-Sent Events** (`GET /api/missions/{id}/stream`) and a **Live Run** mode in the web
  app (`6055e23`, `ec3ec67`; pull request #3).
- **Live Run sign-in** for login-protected servers, with Sign out, `withCredentials` streaming and
  `VITE_API_BASE_URL` support (`c99b843`).
- **Multi-claim gating:** live runs gate every claim the case's trusted sources can support. Escalation needs
  `k >= MIN_INDEPENDENT_SOURCES` (2) and no unresolved counterevidence on every claim. The stream reports each
  claim (`822c368`).
- **Regression tests** for shared-dependency (`fwd`) overlap across gating, the escalation policy and the planner
  (`6e02d00`). The backend suite has 633 tests.
- CI workflow running the backend tests on every push and pull request to `main` (`e07b616`).
- MIT `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md` and reviewer examples (signed work order, gateway receipt,
  evidence bundle, curl) in the README (`d4f9729`).
- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), issue and pull request templates, this changelog, a rendered
  architecture diagram and dashboard screenshots.

### Changed

- Render blueprint moved to the free tier: no persistent disk, state in `/tmp/gamis` is discarded on restart or
  sleep (`fba7afb`).
- The planner tracks witness coverage per claim type, matching the gate's per-record witness check (`822c368`).
- Package metadata declares the MIT license (`backend/pyproject.toml`, `frontend/package.json`); the backend build
  now requires `setuptools>=77`.

### Fixed

- **Source-independence `k`** is now the minimum hitting set over each supporting record's full, transitive
  dependency lineage. Previously only `depends_on[0]` was used, so `["idp", "fwd"]` and `["vpn", "fwd"]` counted
  as two independent sources instead of one (`f5faad7`).
- Tool calls time out after 10 seconds with one counted retry, and resume state is rebuilt from storage
  (`3d58e7f`).
- `GET /api/evidence` handles `EvidenceIntegrityError` instead of failing the request (`4dbe5f5`).
- Live Run mission submission sends the `X-CSRF-Token` header; it was refused with 403 after signing in
  (`c99b843`).

### Security

- The `k` fix closes a path where sources sharing one dependency could clear the two-source gate and trigger an
  automatic restriction.
- Simulated case actions are always disabled when `GAMIS_ENV=production`.

## [0.2.0] - 2026-11-12

### Added

- Initial release of GAMIS V4 (phases P0 to P5): mission grants and an Authority Service that signs worker
  assignments, a Secure Tool Gateway that authenticates workers and signs execution receipts, an evidence store
  with signed bundles, an append-only audit ledger, mock and Ollama providers, the local dashboard and the CLI
  (`1dce27b`).

[Unreleased]: https://github.com/Saumiyav01/GAMIS/compare/v0.5.0...HEAD
[0.5.0]: https://github.com/Saumiyav01/GAMIS/compare/1dce27b...v0.5.0
[0.2.0]: https://github.com/Saumiyav01/GAMIS/commit/1dce27b
