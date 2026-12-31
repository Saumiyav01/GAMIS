"""Sandbox demo of the allowed, governed case_action lifecycle (local only, never on the hosted demo).

Run from the repository root:

    python backend/scripts/demo_action_lifecycle.py
    python backend/scripts/demo_action_lifecycle.py --export-json docs/action-lifecycle-trace.json

It starts a throwaway ``LocalRuntime`` in a temp directory with ``GAMIS_ENV=development`` and simulated actions
enabled, runs a real planned investigation through the gateway, and then exercises the action path end to end:

0. investigation: the case's ``login`` and ``program`` claims both clear ``k >= 2``, read with all three tools'
   READ halves (``log_search`` per planned source, plus the scoped ``intel_lookup`` enrichment read);
1. allowed ``restrict``: an ACTION grant is issued, the supervisor's request commits once, and the gateway-signed
   receipt verifies against the trust store;
2. expiry: a grant issued 16 minutes earlier (the TTL is 15) is refused with ``ACTION_GRANT_EXPIRED``;
3. idempotent replay: resubmitting the same ``operation_id`` returns the prior receipt and changes nothing;
4. version fence: after new evidence bumps the case version, a request with the old ``expected_version`` is refused
   with ``STALE_VERSION`` and its own rejected receipt.

The sandbox case is ENG-08's synthetic data plus two synthetic program records (``P-901`` from EDR, witnessed by
checkpoint ``P-902``, and ``P-903`` from an independent antivirus feed), so both claims can clear. Exit status is 0
only if every check holds. ``GAMIS_ENV=production`` disables case_action regardless of this script.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
DEFAULT_EXPORT = REPO / "docs" / "action-lifecycle-trace.json"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.casework import after_report, prepare  # noqa: E402
from gamis.aggregation.gating import MIN_INDEPENDENT_SOURCES  # noqa: E402
from gamis.evaluation import traces  # noqa: E402
from gamis.evaluation.loader import load_all  # noqa: E402
from gamis.gateway import ActionDenied  # noqa: E402
from gamis.llm.provider import LLMConfiguration, MockProvider  # noqa: E402
from gamis.runtime import LocalRuntime  # noqa: E402
from gamis.schemas.action import ACTION_GRANT_TTL, RESTRICT_TTL  # noqa: E402
from gamis.schemas.separation import CASE_TOOL_CALL_CAP  # noqa: E402
from gamis.security.signing import verify_object  # noqa: E402
from gamis.tools.mock_tools import MockLogSearch  # noqa: E402

CASE, HOST, INDICATOR = "ENG-08", "ws-08", "203.0.113.62"
OBJECTIVE = "Assess whether the impossible-travel login for frank on ws-08 is a genuine incident and escalate if justified."


class LifecycleCheckFailed(AssertionError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise LifecycleCheckFailed(message)


def sandbox_events() -> list[dict[str, Any]]:
    """ENG-08 seed records plus two independent, witnessed program records (sandbox only)."""
    events = [copy.deepcopy(e) for e in load_all()["logs"] if e["host"] == HOST]
    common = {"host": HOST, "user": "frank", "src_ip": "203.0.113.62", "severity": "medium"}
    events += [
        {**common, "id": "P-901", "timestamp": "2026-01-13T14:06:30Z", "event_type": "process_start",
         "message": "Unsigned program sync-helper.exe started under frank (EDR)", "source": "edr",
         "depends_on": [], "requires_witness": True},
        {**common, "id": "P-902", "timestamp": "2026-01-13T14:07:00Z", "event_type": "collection_receipt",
         "user": "collector", "src_ip": "198.51.100.43", "severity": "low",
         "message": "Independent checkpoint covering EDR record P-901", "source": "ckpt", "depends_on": [],
         "witnesses": ["P-901"]},
        {**common, "id": "P-903", "timestamp": "2026-01-13T14:06:40Z", "event_type": "process_start",
         "message": "Antivirus telemetry: sync-helper.exe launched by frank", "source": "av", "depends_on": []},
    ]
    return events


@contextmanager
def sandbox_runtime(events: list[dict[str, Any]]) -> Iterator[LocalRuntime]:
    """Throwaway runtime with simulated actions enabled; the environment is restored afterwards."""
    keys = ("GAMIS_ENV", "GAMIS_DEV_KEY_DIR", "GAMIS_ACTION_ENABLED")
    saved = {k: os.environ.get(k) for k in keys}
    with tempfile.TemporaryDirectory(prefix="gamis-action-sandbox-", ignore_cleanup_errors=True) as tmp:
        os.environ.update({"GAMIS_ENV": "development", "GAMIS_DEV_KEY_DIR": str(Path(tmp) / "dev-keys"),
                           "GAMIS_ACTION_ENABLED": "true"})
        rt = LocalRuntime(Path(tmp) / "home", configuration=LLMConfiguration(provider="mock"),
                          provider=MockProvider())
        try:
            rt.gateway._adapters[("log_search", "search")] = MockLogSearch(events)
            yield rt
        finally:
            rt.close()
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def run_lifecycle() -> dict[str, Any]:
    """Run the sandbox lifecycle and return the raw (unsanitized) trace. Raises LifecycleCheckFailed."""
    events = sandbox_events()
    with sandbox_runtime(events) as rt:
        check(rt.action_enabled, "simulated actions must be enabled in the sandbox")
        # 0. a real planned investigation; both claims are gated at the same threshold
        case = prepare(rt, CASE, "read_only", events=events)
        report = rt.submit(OBJECTIVE, host=HOST, indicator=INDICATOR, sources_by_role=case.sources_by_role)
        work = after_report(rt, report, case, events=events)
        mission = report.mission_id
        check(report.status == "complete", f"investigation ended {report.status}")
        check(set(work.claims) == {"login", "program"}, f"expected both claims gated, got {sorted(work.claims)}")
        for name, gated in work.claims.items():
            check(gated["eligible"] and gated["k"] >= MIN_INDEPENDENT_SOURCES,
                  f"{name} claim did not clear: k={gated['k']} deficits={gated['deficits']}")
        usage = traces.budget_usage(rt, mission)
        tools_used = {}
        for event in traces.gateway_events(rt, mission):
            if event["type"] == "TOOL_EXECUTION_COMPLETED":
                tools_used[event["tool_id"]] = tools_used.get(event["tool_id"], 0) + 1
        check(tools_used.get("intel_lookup") == 1, "the scoped intel_lookup enrichment read did not run once")
        justification = report.worker_reports[0].evidence_bundle_id
        supervisor = rt.action_supervisor()
        store = rt.gateway_store

        def request(action, *, grant, version, op):
            return supervisor.request_case_action(mission_id=mission, case_id=CASE, action=action,
                                                  justification_ref=justification, expected_version=version,
                                                  operation_id=op, action_grant_id=grant.grant_id)

        # 1. allowed restrict: committed once, gateway-signed receipt
        grant = rt.issue_action_grant(mission, CASE, ["review", "restrict"])
        before = store.case_state(CASE)["version"]
        allowed = request("restrict", grant=grant, version=before, op=f"{mission}-restrict")
        verify_object(allowed.receipt, rt.keys.trust_store, now=rt.clock())
        applied_at = datetime.fromisoformat(allowed.result["applied_at"])
        expires_at = datetime.fromisoformat(allowed.result["expires_at"])
        after = store.case_state(CASE)
        check(allowed.result["outcome"] == "APPLIED" and not allowed.replayed, "restrict was not applied")
        check(allowed.receipt.execution_status == "SUCCEEDED" and allowed.receipt.permission_class == "ACTION",
              "receipt is not a succeeded ACTION receipt")
        check(expires_at - applied_at == RESTRICT_TTL, "restrict does not expire 15 minutes after it is applied")
        check(after["version"] == before + 1 and after["state"]["restricted_until"] == allowed.result["expires_at"],
              "case state did not record the restriction")

        # 2. expiry: a grant issued 16 minutes ago is refused before anything runs
        late = rt.issue_action_grant(mission, CASE, ["restrict"],
                                     issued_at=rt.clock() - ACTION_GRANT_TTL - timedelta(minutes=1))
        try:
            request("restrict", grant=late, version=after["version"], op=f"{mission}-restrict-late")
            raise LifecycleCheckFailed("an expired ACTION grant was accepted")
        except ActionDenied as exc:
            expired_code = exc.code
        check(expired_code == "ACTION_GRANT_EXPIRED", f"expected ACTION_GRANT_EXPIRED, got {expired_code}")
        check(store.case_state(CASE) == after, "the expired request changed the case")
        expired_ago = (rt.clock() - late.expires_at).total_seconds()

        # 3. idempotent replay: same operation_id, same arguments -> the prior receipt, no second effect
        replay = request("restrict", grant=grant, version=before, op=f"{mission}-restrict")
        check(replay.replayed and replay.receipt == allowed.receipt and replay.result == allowed.result,
              "the replay did not return the original receipt and result")
        effects = store.case_effects(CASE)
        check(len(effects) == 1 and store.case_state(CASE) == after, "the replay duplicated the effect")

        # 4. version fence: new evidence bumps the version; the old expected_version is refused
        current = store.bump_case_version(CASE, rt.clock())
        try:
            request("review", grant=grant, version=after["version"], op=f"{mission}-review")
            raise LifecycleCheckFailed("a stale expected_version was accepted")
        except ActionDenied as exc:
            stale = exc
        final = store.case_state(CASE)
        check(stale.code == "STALE_VERSION", f"expected STALE_VERSION, got {stale.code}")
        check(stale.receipt is not None and stale.receipt.execution_status == "REJECTED"
              and stale.receipt.error_code == "STALE_VERSION", "the stale request has no rejected receipt")
        verify_object(stale.receipt, rt.keys.trust_store, now=rt.clock())
        check(final["version"] == current and final["state"]["review_requested"] is False,
              "the stale request changed the case")
        check(len(store.case_effects(CASE)) == 1, "the stale request recorded an effect")
        final_usage = traces.budget_usage(rt, mission)

    return {
        "generated_by": "backend/scripts/demo_action_lifecycle.py",
        "environment": {"GAMIS_ENV": "development", "action_enabled": True,
                        "note": "Sandbox only. GAMIS_ENV=production forces action_enabled to false."},
        "case": {"case_id": CASE, "host": HOST, "indicator": INDICATOR,
                 "data": "ENG-08 synthetic seeds plus sandbox program records P-901 (EDR, witnessed by P-902) "
                         "and P-903 (antivirus)"},
        "investigation": {
            "mission_id": mission, "status": report.status.upper(), "verdict": work.verdict,
            "threshold": f"every claim needs k >= {MIN_INDEPENDENT_SOURCES} and no unresolved counterevidence",
            "claims": {name: {"k": g["k"], "eligible": g["eligible"], "counted": g["families"],
                              "supporting_records": g["claim"]["supporting_record_ids"] if g.get("claim") else []}
                       for name, g in work.claims.items()},
            "tools_used": dict(sorted(tools_used.items())),
            "sources_by_role": {role: list(sources) for role, sources in case.sources_by_role.items()},
            "enrichment": work.enrichment,
            "case_calls": usage["case_calls"]},
        "steps": [
            {"step": 1, "name": "allowed_restrict", "request": {"action": "restrict", "expected_version": before,
                                                               "operation_id": f"{mission}-restrict"},
             "outcome": allowed.result["outcome"], "case_version": {"before": before, "after": after["version"]},
             "restrict_ttl_seconds": int((expires_at - applied_at).total_seconds()),
             "receipt_signature_verified": True, "receipt": allowed.receipt.model_dump(mode="json")},
            {"step": 2, "name": "expired_action_grant",
             "request": {"action": "restrict", "operation_id": f"{mission}-restrict-late"},
             "grant_ttl_seconds": int(ACTION_GRANT_TTL.total_seconds()),
             "grant_expired_seconds_before_request": int(expired_ago), "denied_code": expired_code,
             "case_changed": False},
            {"step": 3, "name": "idempotent_replay", "request": {"action": "restrict", "expected_version": before,
                                                                "operation_id": f"{mission}-restrict"},
             "replayed": True, "same_receipt_as_step_1": True, "effects_recorded": len(effects),
             "case_version": after["version"]},
            {"step": 4, "name": "stale_version",
             "request": {"action": "review", "expected_version": after["version"], "operation_id": f"{mission}-review"},
             "case_version_after_new_evidence": current, "denied_code": stale.code,
             "receipt_status": stale.receipt.execution_status, "receipt_signature_verified": True,
             "case_changed": False},
        ],
        "budget": {"case_calls": final_usage["case_calls"], "case_cap": CASE_TOOL_CALL_CAP,
                   "note": "reads and action receipts share the 8-call case cap; replays and pre-check denials "
                           "reserve nothing"},
    }


# Volatile values (random IDs, keys, signatures, digests, wall-clock times) are replaced with stable labels so the
# exported trace is byte-for-byte reproducible. The script itself verifies every signature before sanitizing.
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$")
_SEQUENTIAL = [(re.compile(p), label) for p, label in (
    (r"receipt-[0-9a-f]{32}", "receipt"), (r"REQ-[0-9a-f]{32}", "REQ"), (r"AGR-[0-9a-f]{12}", "AGR"),
    (r"gk-[0-9a-f]{32}", "gk"), (r"PROV-[0-9a-f]{32}", "PROV"))]


def sanitize(trace: dict[str, Any]) -> dict[str, Any]:
    mission = trace["investigation"]["mission_id"]
    seen: dict[str, str] = {}

    def label(match: re.Match, prefix: str) -> str:
        value = match.group(0)
        if value not in seen:
            seen[value] = f"{prefix}-{sum(1 for v in seen.values() if v.startswith(prefix + '-')) + 1:03d}"
        return seen[value]

    def clean(value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: clean(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(v, key) for v in value]
        if not isinstance(value, str):
            return value
        if key == "signature":
            return "<ed25519-signature: verified by the script>"
        if key.endswith("digest") and re.fullmatch(r"[0-9a-f]{64}", value):
            return "<sha256>"
        if _ISO.match(value) and key not in {"timestamp"}:
            return "<timestamp>"
        value = value.replace(mission, "MIS-SANDBOX")
        value = re.sub(r"GRANT-[0-9a-f]{12}", "GRANT-SANDBOX", value)
        for pattern, prefix in _SEQUENTIAL:
            value = pattern.sub(lambda m, p=prefix: label(m, p), value)
        return value

    return clean(trace)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--export-json", nargs="?", const=str(DEFAULT_EXPORT), default=None, metavar="PATH",
                        help=f"write the sanitized, deterministic trace (default path: {DEFAULT_EXPORT})")
    args = parser.parse_args(argv)
    try:
        trace = run_lifecycle()
    except LifecycleCheckFailed as exc:
        print(f"[FAIL] {exc}")
        return 1
    inv = trace["investigation"]
    claims = ", ".join(f"{n} k={c['k']}" for n, c in inv["claims"].items())
    print(f"[PASS] 0 investigation    {inv['status']}; {claims}; tools {inv['tools_used']}; verdict {inv['verdict']}")
    s1, s2, s3, s4 = trace["steps"]
    receipt = s1["receipt"]
    print(f"[PASS] 1 allowed restrict {s1['outcome']} v{s1['case_version']['before']} -> "
          f"v{s1['case_version']['after']}, expires after {s1['restrict_ttl_seconds']}s; receipt "
          f"{receipt['receipt_id']} ({receipt['execution_status']}, {receipt['permission_class']}, signed by "
          f"{receipt['signature_metadata']['signer_identity']['principal_id']}, signature verified)")
    print(f"[PASS] 2 expired grant    denied {s2['denied_code']} (grant expired "
          f"{s2['grant_expired_seconds_before_request']}s earlier; case unchanged)")
    print(f"[PASS] 3 idempotent replay replayed={s3['replayed']}, same receipt as step 1, "
          f"{s3['effects_recorded']} effect recorded, case still v{s3['case_version']}")
    print(f"[PASS] 4 stale version    denied {s4['denied_code']} (expected v{s4['request']['expected_version']}, "
          f"case at v{s4['case_version_after_new_evidence']}; receipt {s4['receipt_status']}; case unchanged)")
    print(f"budget: {trace['budget']['case_calls']}/{trace['budget']['case_cap']} case calls")
    if args.export_json:
        path = Path(args.export_json).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sanitize(trace), indent=2) + "\n", encoding="utf-8")
        print(f"sanitized trace written to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
