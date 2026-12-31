# Allowed `case_action` lifecycle (local sandbox)

The public demo only ever shows `case_action` being refused, because `GAMIS_ENV=production` disables it. This page
shows the **allowed** path: what happens when the evidence gate clears and the supervisor acts, and how the gateway
still bounds that action in time, in repetition and against a changing case.

```powershell
python backend\scripts\demo_action_lifecycle.py                 # run it; exits 0 only if every check holds
python backend\scripts\demo_action_lifecycle.py --export-json   # also rewrite docs/action-lifecycle-trace.json
```

The script starts a throwaway `LocalRuntime` in a temp directory (`GAMIS_ENV=development`, simulated actions on),
runs a real planned investigation through the Secure Tool Gateway, then exercises the action channel. The case is
ENG-08's synthetic data plus two sandbox program records, `P-901` (EDR, witnessed by checkpoint `P-902`) and
`P-903` (an independent antivirus feed), so that both claim types can clear. Integration tests in
`backend/tests/integration/test_action_lifecycle.py` run the same lifecycle and check the committed trace.

## Output

```text
[PASS] 0 investigation    COMPLETE; login k=2, program k=2; tools {'intel_lookup': 1, 'log_search': 5}; verdict ELIGIBLE_NO_ACTION
[PASS] 1 allowed restrict APPLIED v1 -> v2, expires after 900s; receipt receipt-a72c7c31916b42c997228c6922153a24 (SUCCEEDED, ACTION, signed by gateway-local, signature verified)
[PASS] 2 expired grant    denied ACTION_GRANT_EXPIRED (grant expired 60s earlier; case unchanged)
[PASS] 3 idempotent replay replayed=True, same receipt as step 1, 1 effect recorded, case still v2
[PASS] 4 stale version    denied STALE_VERSION (expected v2, case at v3; receipt REJECTED; case unchanged)
budget: 8/8 case calls
```

## The steps

| Step | What happens | Gateway outcome |
|---|---|---|
| 0. Investigation | The planner reads `chg`, `idp`, `edr`, `ckpt` and `av` with `log_search`, and the Verification worker checks the indicator with the scoped `intel_lookup`. Both the `login` and `program` claims clear `k >= 2` with no counterevidence. | 6 READ receipts |
| 1. Allowed action | The runtime issues a 15-minute ACTION grant; the supervisor requests `restrict` at case version 1. | `APPLIED`, case v1 → v2, restriction expires 900 s after it is applied; signed `SUCCEEDED` ACTION receipt |
| 2. Expired grant | A grant issued 16 minutes earlier (TTL 15) is used for a new `restrict`. | Refused with `ACTION_GRANT_EXPIRED` before any sink work; case unchanged |
| 3. Idempotent replay | The exact request from step 1 is sent again with the same `operation_id`. | The step 1 receipt is returned (`replayed`); still one recorded effect, case still v2 |
| 4. Version fence | New evidence bumps the case to v3; the supervisor asks for `review` with its old `expected_version` 2. | Refused with `STALE_VERSION`; a signed `REJECTED` receipt is stored; case unchanged |

Reads and action receipts share the 8-call case cap (6 reads + the applied restrict + the rejected review = 8).
Replays and denials that fail an earlier check (such as expiry) reserve nothing.

## Sanitized trace

[`action-lifecycle-trace.json`](action-lifecycle-trace.json) is the script's output with volatile values replaced
by stable labels: random IDs become `MIS-SANDBOX`, `receipt-001`, `REQ-001`, `AGR-001`, `gk-001`; timestamps
become `<timestamp>`; digests become `<sha256>`; signatures become a placeholder. The script verifies every
signature against the trust store **before** sanitizing, and the export is byte-for-byte reproducible. The step 1
receipt, as exported:

```json
{
  "signature_metadata": {
    "signature_version": 1,
    "algorithm": "Ed25519",
    "canonicalization": "RFC8785",
    "object_type": "gamis.tool_receipt.v1",
    "key_id": "gk-001",
    "key_version": 1,
    "signer_identity": {"principal_id": "gateway-local", "principal_type": "TOOL_GATEWAY"},
    "signed_at": "<timestamp>",
    "payload_digest": "<sha256>",
    "signature": "<ed25519-signature: verified by the script>"
  },
  "receipt_id": "receipt-002",
  "request_id": "REQ-001",
  "request_digest": "<sha256>",
  "mission_id": "MIS-SANDBOX",
  "assignment_id": "AGR-001",
  "worker_id": "supervisor-local",
  "tool_id": "case_action",
  "tool_version": "1.0.0",
  "operation_id": "execute",
  "permission_class": "ACTION",
  "arguments_digest": "<sha256>",
  "result_digest": "<sha256>",
  "execution_status": "SUCCEEDED",
  "error_code": null,
  "started_at": "<timestamp>",
  "completed_at": "<timestamp>",
  "correlation_id": "CORR-MIS-SANDBOX",
  "gateway_identity": {"principal_id": "gateway-local", "principal_type": "TOOL_GATEWAY"},
  "policy_version": {"policy_id": "gamis-sample-policy", "version": "1.0.0", "policy_digest": null}
}
```

`assignment_id` on an ACTION receipt is the ACTION grant (`AGR-…`); `receipt-001` is the `intel_lookup` read.

## Production stays disabled

`GAMIS_ENV=production` forces `action_enabled` to false even if `GAMIS_ACTION_ENABLED=true`: the signed registry
keeps `case_action` disabled, `issue_action_grant` raises, and the gateway refuses the supervisor's request
(`case_action is not enabled in the signed registry`) without touching the case. The hosted Render demo runs in
production mode, so this lifecycle can only be run locally. `test_production_forces_case_action_off` pins it.
