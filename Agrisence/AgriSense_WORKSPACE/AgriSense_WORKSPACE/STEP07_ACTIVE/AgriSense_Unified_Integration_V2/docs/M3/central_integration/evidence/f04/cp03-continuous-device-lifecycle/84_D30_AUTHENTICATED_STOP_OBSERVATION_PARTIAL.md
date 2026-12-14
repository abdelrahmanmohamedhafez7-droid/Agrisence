# D30 partial increment: authenticated simulated STOP observation

Base: D29 `cd9349d3adc44281392c69c1ea6a5429ee32172d`. This is an incremental result, not D30 completion or a physical-delivery claim.

The actual broker-forward attestation redemption retains its server-owned enrollment. Under the existing F02 node lease, STOP result admission checks the enrollment against F03 issuance and authority, and persists a separate versioned immutable owner-side provenance record bound to the admitted F03 receipt and validated F01 bytes. The STOP reconciliation consumer independently verifies the record and original lineage before advancing the original simulated owner to awaiting confirmation. F03's reported result remains `REPORTED_UNKNOWN`. Neither F01/F02 wire identities nor existing receipt payloads change.

F03 and owner stores are not atomic: if the F03 receipt commits but provenance persistence fails, the response states that the receipt may be recorded and reconciliation is required. A later duplicate, including direct F03 admission, cannot create missing provenance; legacy rows are not upgraded by inference. If owner transition fails after provenance persistence, recovery can validate the original record and retry. Schema guards refuse incompatible provenance storage. The lease provides in-process ordering only; it is not distributed atomicity, network recall, or proof of physical effect.

## Executed evidence

* `junit-d30-increment-final.xml`: 187 passed, no skips, covering the connected lifecycle, credential/authority, final-admission, handoff, receiver/protection and MQTT adapter focused suites.
* `junit-d30-connected-final-controls.xml`: 18 passed. Includes wrong credential and credential version, rehashed altered provenance, late owner protective failure, interrupted provenance and transition recovery, replay, and genuine durable receiver run/stop instants. These instants are not a water measurement.
* `junit-d30-recovery-schema.xml`: 3 passed, including direct F03 replay without provenance and legacy schema/invalid trigger controls.
* `junit-d30-mutation-inbound-credential.xml`: deliberately bypassing the gateway credential comparison produces the expected test failure. `junit-d30-mutation-owner-provenance-credential.xml`: deliberately bypassing consumer credential correspondence while also bypassing the gateway predicate produces the expected test failure. Source restored before final suite. These mutations establish those specific checks, not all provenance fields.
* Initial `junit-d30-provenance-observation-initial.xml` records one failure from an unsupported refusal stage, corrected before the final suite. Other interim receipts retain their original scope.

## Remaining open

Independent synthetic water measurement, qualified operation-evidence consumption, exactly-once debit and its conflicts/restart/isolation are not implemented by this increment. The complete D30 A–M, R/S, OE, inflight, issue, device, owner and STOP matrices, QoS lost-PUBACK/retransmission, active-run recovery, A5/A6, SC/TTL controls and deterministic historical regression shards remain unqualified unless separately evidenced. Prior wide regression failures remain unresolved. Canonical runtime remains open. Do not promote this as completed D30.
