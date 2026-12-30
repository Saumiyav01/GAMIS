# Phase 1 threat model

## Assets and trust

Protected assets are signer credentials, mission and assignment scope, the role directory, tool registry, approvals, quota balances, raw evidence, signed receipts, case state, and investigation audit history. The local host, operator, registered adapters, Python runtime, installed dependencies, and database permissions are trusted. Worker model output, browser mission fields, tool response content, and reported evidence interpretations are untrusted. A model cannot load arbitrary Python through the documented interface.

Attackers may submit malformed or excessive input, present an expired assignment, swap worker identities, replay requests, supply misleading evidence, issue instruction-like content, or race concurrent reservations. Disk failure or interrupted processes can remove acknowledgements. A hostile operator with control of the host is outside the Phase 1 enforcement boundary.

```mermaid
flowchart LR
    B[Browser or local CLI] -->|mission proposal| A
    O[Trusted local operator] -->|exact synthetic action approval| G
    subgraph P[Trusted local process]
        A[Authority and signed work orders] --> W[Worker harness]
        W -->|scoped worker request| G[Tool Gateway]
        G -->|permitted operation| S[Registered adapter and SQLite sink]
        S -->|untrusted observation| G
        G --> D[(Budgets, evidence, receipts, audit)]
        G -->|observation only| W
    end
    W -->|bounded prompt with untrusted evidence| M[Model provider]
    M -->|structured proposal| W
    D -->|read-only verification| V[Independent CLI and trusted checkpoint]
```

The control plane is the verified grant, assignment, role, registry, quota and approval tuple. The data plane holds adapter results, model claims, evidence and user objectives. Command-like fields in data-plane JSON have no control-plane effect. UI POST schemas expose a fixed case and action policy selection. Browser routes provide neither an adapter dispatch path nor an approval handler.

## STRIDE and scenarios

| Threat | Entry point and asset | Verified mitigation | Residual risk or later responsibility |
|---|---|---|---|
| Spoofing | Fake supervisor, worker or approval. | Distinct trust roles and public keys, per-request worker proof, exact action digest from trusted local approval, worker denial on action channel. SEC-03/06/07/10. | An authenticated human approval service and protected credential transport between isolated processes belong to Phase 4. |
| Tampering | Edit an order or registry, mutate a case, insert excessive budget or manipulate output. | Signed canonical digest, signed registry, typed operation arguments, data-plane isolation, role/source scope and transaction fencing. SEC-02/05/08/09/17. | Trusted adapters can still emit semantically misleading or false evidence. Phase 2 evaluates its provenance and historical witness limits. |
| Repudiation | Duplicate operation or silently modify history. | Durable request IDs, atomic effect and receipt, append guards, chain verification and independent checkpoint test. SEC-11/12/16. | A privileged host writer can rewrite an unanchored history. Audit, case sink and evidence stores use separate transactions. |
| Information disclosure | Secret in message, exception or object. | Avoid raw request bodies in audit, record digest and scoped identifiers, apply evidence redaction views and validate local routes. SEC-19. | Raw evidence is intentionally retained and development keys depend on local owner permissions. Redaction rules cannot recognize every secret format. |
| Denial of service | Cap race, oversized or malformed input, slow adapter, unavailable storage. | Atomic accounting, bounded READ retry and wait, adapter slots, schema/result checks and no write dispatch when store fails. SEC-13/14/17/18. | A timed-out Python thread may run until the adapter returns. Rate limits are local per-process. Process/CPU/memory isolation is Phase 4. |
| Elevation of privilege | Tool execution outside the gateway, role mismatch, malicious tool instructions. | Allowlisted routes and adapters, no model execution interface, signed role/scope, independently checked policy and default read-only settings. SEC-05/06/08/10/20. | Arbitrary Python within the trusted process can reach objects directly. No OS-level containment claim. |
| Partial system failure | Lost acknowledgement, interruption, store crash. | Worker failure and partial reports, ranked recovery inputs, atomic local effects, and replay of committed local receipts. SEC-11/12/14 and P7 recovery tests. | External action uncertainty and downstream reconciliation require an external action integration that the baseline lacks. SEC-15 is outside scope. |

The [requirements matrix](REQUIREMENTS_TRACEABILITY.md) identifies exact checks and scope. The independent chain verifier detects integrity changes relative to a trusted checkpoint when one is supplied. A locally valid chain supports tamper evidence through its checked head and external anchor assumptions.
