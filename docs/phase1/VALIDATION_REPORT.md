# Phase 1 validation report

## Tested revision and environment

- Clean clone of `phase1/integration` at `2d39a17b3996da02559e1a7320a4ffb053186475`, with a new Python virtual environment and a fresh application state directory. The clone had empty Git status before and after the checks.
- Ubuntu 26.04.1 LTS, Linux 7.0.0-48-generic x86-64, AMD Ryzen 7 7435HS, 16 logical CPUs, CPython 3.14.4, SQLite 3.46.1, Node 26.15.0, npm 11.21.3, Chrome 159.0.8154.107.
- Pydantic 2.14.4, cryptography 51.0.1, FastAPI 0.170.7, Starlette 1.11.2, Vite 8.4.6, React plugin 6.4.0. The [Python lock](../../backend/requirements-phase1.lock) and [frontend lock](../../frontend/package-lock.json) record the full tested set.

## Results

| Verification | Measured outcome | Evidence |
|---|---|---|
| Starting checkout on installed dependencies | 490 passed, 0 failed, 0 skipped. Earlier collection failed without FastAPI. The cached-dependency run passed 485 after omitting the API module. | [Build plan](../../BUILD%20PLAN.md) |
| Full integrated backend | **607 passed, 0 failed, 0 skipped, 0 blocked.** Wall time 18.26 s. Coverage reported 87% combined statements and branches across backend sources. | [pytest](evidence/tests.txt), [coverage](evidence/coverage.txt) |
| Signed work order and audit regression | P1 verifier 12 checks passed. P2 verifier 6 checks passed, including a fresh-process verification, expected tamper detection and incomplete-status handling. | [P1](evidence/verify-p1.txt), [P2](evidence/verify-p2.txt) |
| Controlled six-scenario demonstration | All six passed. Tested success, budget exhaustion, injected content, unauthorized action, timeout and preserved conflicts. | [Demo](evidence/demo.txt) |
| Package and frontend | Built wheel and sdist. Installed the wheel and ran its CLI outside the checkout. It produced three workers, 27 evidence items and six receipts. The React project installed from lock and built with TypeScript and Vite. | [Frontend build](evidence/frontend.txt), [wheel](evidence/wheel.txt), [wheel audit](evidence/wheel-audit.txt) |
| Browser to database, final | Chrome rendered a completed READ-only ENG-08 mission with three workers. SSE, the API and independent SQLite reads agreed on status, evidence IDs, receipt IDs and calls. Four evidence records, four receipts, four paid reads, zero effects. | [Clean browser result](evidence/browser-clean.json), [read-only verification](evidence/browser-audit.txt) |
| Dependency advisories | The inherited Vite lock reported one critical and one moderate finding. After upgrading the build tooling, npm reported zero known advisories. pip-audit checked 36 pinned packages, zero skips and zero known advisories. | [npm audit](evidence/npm-audit.json), [pip-audit](evidence/pip-audit.json), [Vite advisory](https://github.com/advisories/GHSA-p4f5-76q4-ffq7), [esbuild advisory](https://github.com/advisories/GHSA-67mh-4wv8-2f99) |
| SEC-01–20 | Nineteen evaluated at the local boundary. SEC-15 external acknowledgement is outside scope. SEC-20 is validated at the model/browser boundary only. | [Security cases](REQUIREMENTS_TRACEABILITY.md#security-cases) |

The first ASGI runs in the restricted command sandbox stalled on the TestClient event-loop portal. Local socket access allowed the same starting tests to complete. The first package smoke check revealed that CLI ignored `GAMIS_STATE_DIR` while the API used it. The shared state resolver fixed the mismatch and the installed-wheel check passed. The first browser cross-check read evidence IDs from the report root. The corrected verifier reads them from the worker reports and compares them with SQL. The first benchmark warm-up reused reservation request IDs. The corrected harness uses each mission ID to create a fresh reservation key.

One test-tool warning remains. Starlette deprecated its HTTPX TestClient integration. The full suite passed with the pinned versions. The sdist build warns about the absent README inside the backend project directory. The repository README and runbook remain at the root, and the wheel and sdist built successfully.

## Reproduction

Install and start locally using the [runbook](ARCHITECTURE.md#install-build-and-start). Use standard local socket access for the ASGI and Chrome checks. Run on the tested source revision or an unchanged descendant.

```bash
python -m pip check
COVERAGE_FILE=/tmp/gamis-phase1.cov python -m coverage run --branch \
  --source=backend/gamis,backend/app -m pytest backend/tests -q --junitxml=/tmp/gamis-phase1-results.xml
COVERAGE_FILE=/tmp/gamis-phase1.cov python -m coverage report
python scripts/verify_p1.py
python scripts/verify_p2.py
python backend/scripts/demo.py
python -m build --no-isolation --outdir backend/artifacts backend
(cd frontend && npm ci && npm run build && npm audit --json)
pip-audit --no-deps --disable-pip -r backend/requirements-phase1.lock --format json
```

For the browser comparison, launch the API and built preview as in the runbook, then run the following from the root with the same state directory. The `GAMIS_PLAYWRIGHT_MODULE` variable can point at a preinstalled Playwright package in an isolated Node environment. `GAMIS_BROWSER_EXECUTABLE` can select the local Chrome executable.

```bash
GAMIS_STATE_DIR=/path/to/the/api-state node scripts/phase1_browser.cjs
python -m gamis verify --ledger "$GAMIS_STATE_DIR/audit.db" \
  --evidence-db "$GAMIS_STATE_DIR/evidence.db" \
  --content-dir "$GAMIS_STATE_DIR/evidence-objects" \
  --trust-store "$GAMIS_STATE_DIR/trust.json"
```

The independent review compared API/SSE output with SQLite directly using the Node SQLite client in read-only mode, then verified the ledger and evidence using the Python CLI. P2 separately tests known inputs and detection with a signed checkpoint exported independently of the verified ledger. The fresh browser run had no checkpoint. Its successful chain verification did not assert externally anchored integrity.

## Performance

The benchmark ran in the clean checkout with one worker slot, one sequential case at a time, fresh SQLite stores and the deterministic mock provider. It used three warm-up samples, then 100 observations per metric and 100 complete missions. Timing used `perf_counter_ns` and nearest-rank percentiles. Throughput is sample count divided by the measured service time, excluding setup. Whole-mission samples use a growing audit store.

```bash
/usr/bin/time -v python scripts/benchmark_phase1.py --samples 100 --missions 100
```

| Workload | Samples | p50 ms | p95 ms | p99 ms | Operations/s |
|---|---:|---:|---:|---:|---:|
| Assignment signing | 100 | 0.3857 | 0.4399 | 0.4682 | 2545.84 |
| Signature verification | 100 | 0.4748 | 0.5402 | 0.5856 | 2059.15 |
| Policy check including signed authority | 100 | 1.0418 | 1.1944 | 1.2219 | 946.01 |
| SQLite budget reservation | 100 | 0.1852 | 0.2272 | 0.2568 | 5236.44 |
| Governed read including adapter and persistence | 100 | 8.0088 | 8.7265 | 9.0329 | 123.27 |
| Raw synthetic adapter read | 100 | 0.0205 | 0.0248 | 0.0373 | 47023.40 |
| Typed audit append | 100 | 0.4936 | 0.5532 | 0.5969 | 2006.63 |
| Audit verification (1,150 events) | 100 | 243.1121 | 250.9977 | 256.5501 | 4.09 |
| End-to-end mock mission | 100 | 512.2210 | 686.8699 | 704.1120 | 1.95 |

The process peaked at 126,628 KiB RSS. A separate traced three-sample/one-mission run peaked at 614,567 bytes of Python allocations. The governed read includes worker authentication, policy, reservation, mock adapter, output validation, receipt and persistence. These figures describe a local synthetic workload at concurrency one.

[Raw measurements](evidence/benchmark.json) · [Peak RSS](evidence/benchmark-memory.txt)
