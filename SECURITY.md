# Security Policy

GAMIS is a research prototype that runs on synthetic data. It is not production software and has no real
external action capability, but its authorization, gateway, signing and evidence-gating controls are the point of
the project, so reports about them are very welcome.

## Supported versions

Only the latest commit on `main` is supported. Fixes are not backported.

## Reporting a vulnerability

Please report privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability** (GitHub private vulnerability reporting). Do not open a public issue, pull request or
discussion with exploit details. If private reporting is not available, open a public issue that only asks for a
private contact channel and contains no details.

Helpful details: the affected file or endpoint, the commit you tested, steps to reproduce, and the impact you
observed. You can expect an acknowledgement within 7 days. Please allow time for a fix before public disclosure.

In scope, for example: bypassing grant, assignment or gateway checks; using a worker credential outside its
assignment; forging or replaying signed objects; getting injected record or model text to set lineage, authority
or the evidence-gate result; reaching the hosted demo's API without a valid session; CSRF or session weaknesses.

## Two deployment modes

**Local development mode (unauthenticated).** With no `GAMIS_DEMO_USERNAME`, `GAMIS_DEMO_PASSWORD` or
`GAMIS_SESSION_SECRET` set and `GAMIS_ENV` not `production`, the API requires no login. It is meant to run
only on loopback (`.\scripts\start-api.ps1` binds to `127.0.0.1`). Do not expose it to a network. Local signing
keys are stored outside the source tree as unencrypted PEM files and are not production key management. The lack
of authentication in this mode is by design and is not a vulnerability by itself.

**Hosted demo (Render, `GAMIS_ENV=production`).** Login is required for every `/api/*` route except
`/api/auth/login` and `/api/auth/session`, using a signed HttpOnly session cookie (`Secure`, `SameSite=None`)
and a CSRF token on state-changing requests. Only the deterministic mock provider is allowed, simulated case
actions are disabled, requests are size- and rate-limited, and signing keys are encrypted with
`GAMIS_PRODUCTION_KEY_PASSWORD`. All data is synthetic. On the free tier the service's disk is ephemeral, so
missions, receipts and keys are discarded on restart. There is no HSM/KMS integration.

Neither mode is suitable for real-world authorization or real incident data.
