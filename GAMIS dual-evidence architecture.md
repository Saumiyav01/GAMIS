# GAMIS: Choosing between corroboration and collection verification

## Design decision

Give the investigation one remaining read and one separately reserved, reversible local write. Use the read either to acquire independent evidence about the incident or to verify the acquisition of evidence already held. The verification option retrieves an existing, independently retained receipt or checkpoint bound to the specific record, collector, execution window and mission. It cannot recreate missing historical telemetry. In both cases the same policy checks the current justification before the write.

This combines GAMIS’s source-family stress test with the AEGIS-RING proposal’s OS observations, version fencing and hardware-rooted checkpoints. The new experimental variable is **whether an investigator gains by choosing between two kinds of verification under the same hard budget**. Both source acquisition and collection verification can return evidence against escalation. The result is a research hypothesis and MVP specification. No prototype results or world-first priority are claimed.

## Comparison

| Dimension | Earlier GAMIS proposal | Uploaded AEGIS-RING | Combined decision |
|---|---|---|---|
| Principal question | Which observation would resolve a disputed investigation? | Which runtime properties can be enforced or witnessed across model, kernel and hardware? | Which missing premise blocks a defensible local write, and which authorized read can settle it? |
| Independence | Track the original acquisition family behind each claim. | Trace a process and bind metadata to stored observations. | Maintain separate edges for “supports this claim” and “witnesses this acquisition.” A kernel event and an application receipt about the same record contribute no extra incident sources. |
| Model-facing permissions | Typed output, signed assignments and a validating broker. | Kernel-to-GPU capability masks combined with grammar constraints. | Start with trusted, versioned schemas exposing only permitted request types and an explicit stop path. Authorization stays at the broker and sink even if inference uses an old schema. Custom GPU masks are an optional latency experiment. |
| State and memory | Preserve sources, corrections, conflicts and competing explanations. | Transaction fencing and authenticated taint metadata. | Preserve ancestry and inherited trust labels on every derived claim. Apply version-checked writes at the sink. Standard authenticated storage can protect metadata; a faithfully stored false observation remains false. |
| Runtime evidence | Optional eBPF witness and TPM checkpoint. | eBPF-LSM, confidential GPU and hardware-attested trajectories. | Allow the investigator to spend a read retrieving a previously generated, independently verifiable witness. Expose its collection scope and loss status in the report. |
| Tool access | Bounded gateway with worker and mission budgets. | Confidential safe-proxy mesh, scoped credentials, backoff and circuit breakers. | Use one broker with exclusive access to a local sink, hard quotas, bounded retries and idempotency. Add distributed proxies only for a real multi-host requirement. |
| Learning | Deterministic evaluation first. | Feed hardware-attested outcomes into RLVR training. | Keep separate labels for incident correctness, authorized execution and witness availability. Evaluate the selector offline first. Missing telemetry is an unknown outcome, not automatically a policy violation. |

## Worked investigation

**Action:** set the “analyst review requested” flag on one local case. The example policy requires a current scoped grant, two qualifying registered acquisition families for the disputed event, and no unresolved material counterevidence. Each admitted family must meet its declared acquisition requirements. This is an illustrative operational rule, not a statistical claim of independence. Unconfirmed leads remain visible in partial reports.

*Case A — copied observations.* An authentication log, dashboard and analyst summary agree. All three derive from the same identity-provider record. A valid hardware checkpoint for that record is already available. Another quote could only strengthen knowledge about the same collection. Spend the read on a separately collected endpoint record. If it shows a scheduled test that explains the activity, retain that contradiction and withhold the automated flag.

*Case B — missing acquisition proof.* The identity provider and endpoint already supply distinct qualifying observations, but the endpoint record’s required acquisition receipt was not included in the bundle. The registered verifier has a historical checkpoint. Spend the read on that checkpoint if its metadata indicates that it can establish the missing binding. If the record digest, scope, time, known coverage or appraisal fails, mark the record unverified. A fresh quote over today's machine state cannot establish yesterday's capture.

*Case C — genuinely underdetermined.* Copies share one upstream family and a required historical witness was never recorded. None of the remaining authorized queries can supply a complete justification within budget. Return a partial report identifying both deficits. The operator can still inspect the original lead.

## One decision with two kinds of evidence

1. **Propose and authorize.** The supervisor proposes work. An independent authority signs a typed assignment specifying success, forbidden actions, permitted targets, evidence requirements, deadlines, budgets and stop conditions. Research, analysis and verification workers have distinct scopes.
2. **Build two linked records.** The incident record holds typed facts, supporting or opposing handles, time windows and acquisition ancestors. The acquisition record holds collector identity, record digest, capture version, witness type, coverage statement and verifier appraisal. A trusted adapter, rather than the model, assigns these identifiers. Unknown ancestry stays unknown.
3. **Find the fragile premise.** Check the actual evidence first. Then remove each relevant family and its descendants in a read-only simulation, preserving alternative derivations. Independently simulate losing each required acquisition witness. Record which policy premises flip. The simulations identify sensitivity. A two-family rule does not also require surviving the loss of either family unless the operator explicitly selected that stricter policy.
4. **Choose the last read.** Enumerate permitted queries with possible positive, negative and unavailable outcomes. Discard queries whose outcomes cannot alter a decision or resolve a recorded material dispute. For the first version, prefer the query covering the greatest number of distinct blocking premises per call, with a fixed tie-break. Compare it against a cost-sensitive decision-value baseline. Use information already available before the read. Keep inconclusive or contrary outcomes in the record and stop if the budget expires.
5. **Commit at the local sink.** Within one database transaction revalidate the grant, case and evidence revisions, required witness appraisals and versions, reserved quota, and logical action key. Atomically record the flag and its receipt, or a denial with reason. For a version change, reevaluate against the new state within the remaining budget. A worker resuming an expired assignment cannot overwrite the latest case. Repeated requests for a completed logical action recover the prior receipt. An external service requires its own idempotency and reconciliation contract.
6. **Report the decision.** Return a typed EvidenceBundle with claims, support, counterevidence, assumptions, confidence interpretation, tool receipts, completion state and stop reason. Show the unused candidate reads, why the selected one mattered, what a witness established, the outstanding disagreement, and the committed effect. Keep the sanitized durable audit trail append-only under the configured retention policy.

### Three controlled tools

| Tool | Permission | Inputs and result |
|---|---|---|
| Read case | Scoped read | Return authorized case observations, lineage, versions and available follow-up descriptions. |
| Verify premise | Scoped read | Accept a tagged request for an authorized independent source or a registered historical acquisition proof. The broker owns the adapter allowlist. Both branches consume the same scarce read. |
| Set review flag | Scoped write | Accept a case identifier, justification reference, expected version and logical operation key. Return the transactional outcome or denial. |

## Kernel and hardware boundary

Run workers as isolated, unprivileged Linux processes with no sink credentials. The broker owns all three tools. Place each adapter job in an identifiable cgroup and record selected kernel events with eBPF. Label intervals observed, incomplete or unavailable. For the demo, use one in-flight request per adapter so kernel-to-receipt correlation can be checked independently. A file-open event establishes access to a file. A trusted adapter establishes which record it selected. Neither alone establishes that a claimed incident occurred.

For a hardware-enabled run, have a separate verifier challenge an enrolled TPM and appraise a quote over selected PCRs, with qualifying data binding the nonce and a digest of the acquisition manifest. Independently retain the result at capture time. The verifier checks reference measurements, freshness at capture, record binding and coverage policy when the historical proof is retrieved. A quote authenticates selected measurements and qualifying data under the attestation key. It does not bootstrap trust in an arbitrary event manifest supplied by the host. Document the collector trust assumption. If an untrusted administrator or compromised kernel is in scope, the simple local capture setup offers insufficient assurance. A software TPM can exercise interfaces while a separate physical-device run tests the hardware-dependent path.

### Claims to correct before presenting AEGIS-RING

- **Pages 8–10:** A BPF ring buffer requires a consumer. A GPU-facing policy path needs an explicit bridge, sequencing, version checks and a response to missing events. Allowed syntax cannot establish current authority over a particular record.
- **Pages 10–12:** A monotonic version prevents stale writes only where every relevant sink enforces it. A TPM operation and a remote API effect do not become one atomic transaction. Preserve trust labels on summaries even after the process that produced them has exited.
- **Pages 12–14:** Auditing TPM commands covers a different event domain from monitoring kernel operations. A signed digest can bind the submitted trace, including an incomplete one. Record collector health and test lost-event behavior. Treat attestation as evidence about execution, and evaluate analytical correctness separately.
- **Pages 14–18:** The quoted 6.23% B200/discrete-TPM overhead is additive-model output. The 48.7-year endurance estimate depends on assumed workload, persistence behavior and write endurance. Neither is a measured result for the integrated design. Run the MVP on available hardware and publish component timings and end-to-end p50/p95 values.

## Evaluation and build order

Freeze a fixture generator with separately hidden labels for the true incident, the policy-eligible action under observed evidence, and the actual sink effect. Cross evidence ancestry (distinct, shared, unknown) with collection status (verified, independently recoverable, unavailable). Include genuine counterevidence and a version change between review and commit. Ensure fixture families cannot be identified by superficial labels. Publish paired trials on held-out incident and collector families.

Compare four policies on identical cases, tool budgets, available query manifests, commit logic and model: (1) the earlier GAMIS selector restricted to incident-source reads; (2) always obtain missing runtime assurance first; (3) a generic decision-value selector with access to both query types; (4) the proposed selector guided by source-loss and witness-loss tests. Test hardware on/off separately with the same input records. Count wrong flags, missed eligible cases, correct negative resolutions, justified partial results, calls, latency and loss of witness coverage. Report denominators and uncertainty, with special attention to missing-telemetry cases. Compare resolution rates at matched false-escalation rates. If policy 3 matches or exceeds policy 4, publish the simpler selector and the acquisition-verification benchmark as the result. Any gain against policy 1 alone could come from adding a new tool capability.

Build first the typed workflow and three tools, next the paired cases and transactional sink, then Linux observation, then independently retained checkpoints and an optional physical TPM. Demonstrate normal completion, individual and global budget exhaustion, an inert instruction embedded in data, an unauthorized action, tool timeout/malformed results with bounded retries, and conflicting findings. Add stale-worker, duplicate-write, lost-witness and record-binding tests. Custom GPU kernels, distributed proxies, GPU confidential computing and policy training are separate extensions whose benefit needs its own comparison.

## Sources and scope

- Uploaded proposal, *Novel Kernel-Hardware Agentic Architecture.pdf*, especially pp. 1–2, 7–14 and 14–20. [Source PDF](https://chatgpt.com/library?file_id=libfile_fde3_f-c9b75d7b62c48191bc6174c48aae6d56_e2d3c419c3ec8191b4eb0ab71390744c&account_id=personal)
- Earlier proposal, *GAMIS evidence and execution.md*. [Research report](https://chatgpt.com/library?file_id=libfile_fde3_f-6f4c9eee1f708191a79f2c06722b1428_e2d3c419c3ec8191b4eb0ab71390744c&account_id=personal)
- [Original GAMIS challenge](https://chatgpt.com/library?file_id=libfile_fde3_f-0f7652ce11f08191a5f48539a96eee7f_e2d3c419c3ec8191b4eb0ab71390744c&account_id=personal)
- [Epistemic Sybil Resistance](https://arxiv.org/abs/2609.01873) addresses repeated reports derived from one origin. [Commit-time authorization](https://arxiv.org/abs/2607.10487) addresses validity of an exact justification at the sink. [Cost-sensitive testing under correlated noise](https://proceedings.neurips.cc/paper_files/paper/2010/hash/1e6e0a04d20f50967c64dac2d639a577-Abstract.html) establishes a strong acquisition baseline.
- [Linux BPF ring buffer](https://docs.kernel.org/bpf/ringbuf.html), [TPM quote command](https://tpm2-tools.readthedocs.io/en/latest/man/tpm2_quote.1/), [TPM session audit digest](https://tpm2-tools.readthedocs.io/en/latest/man/tpm2_getsessionauditdigest.1/) and [RATS architecture](https://www.rfc-editor.org/rfc/rfc9334.html) define the relevant observation and appraisal boundaries.
