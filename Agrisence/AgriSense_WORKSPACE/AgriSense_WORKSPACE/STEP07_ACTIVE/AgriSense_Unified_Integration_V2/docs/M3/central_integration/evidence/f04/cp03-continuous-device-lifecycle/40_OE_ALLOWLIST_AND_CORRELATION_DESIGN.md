# 40 — CP03 OPERATION EVIDENCE: ALLOWLIST AND CORRELATION DESIGN

CHECKPOINT=F04_CP03_OPERATION_EVIDENCE_INTEGRATION
ENTRY=78e9d6b257e378d8428b0e1db322c9379e4015e8 (tree 2a1dfa2cf580ee6679e710c5112f4208e9adebe2)
PHASE_COMPLETED=false
CENTRAL_ENGINEERING_ACCEPTED=false

Written BEFORE any source edit, per §9.

---

## 1. EXACT CHOSEN PATHS

| path | why |
|---|---|
| `iot/f03_contracts.py` | extend the existing identity with an authenticated evidence-kind distinction and the observation identity, without changing v1/v2 digests |
| `iot/f03_connected.py` | add the operation-evidence admission: original-run resolution + structural correlation |
| `iot/f03_inbox.py` | durable representation of the new kind inside the EXISTING kind='result' rows, plus logical-observation conflict detection |
| `iot/f04_transport.py` | classify `operation_evidence` as an inbound delivery kind |
| `iot/f04_runtime.py` | route it to the gateway as a receipt kind |
| `iot/f04_gateway.py` | dispatch it to the F03 owner rather than the ordinary receipt path |
| `iot/f04_domain_reconciliation.py` | consume accepted measurements as execution evidence |
| `tests/test_f04_operation_evidence_connected.py` | NEW: OE01–OE12 causal controls |
| focused additions to `tests/test_f04_domain_reconciliation.py` | OE05/OE11 reuse |
| `docs/.../cp03-continuous-device-lifecycle/40_…`, `41_…` | this design + verdict |

NOT touched: `iot/f01_contracts.py`, `iot/f02_*`, `iot/f03_schema.py`, `iot/f03_wire.py`,
`iot/f03_ledger.py`, `iot/f03_outbox.py`, `iot/f04_mqtt_adapter.py` (not required),
`iot/f04_main_node.py` (not required), any parallel-owned path.

---

## 2. THE CORRELATION PROBLEM, STATED EXACTLY

`OperationDeliveryEvidence` carries `operation_id`, `operation_version`, `resource`,
`observed_at`, `evidence: PumpResultEvidence`. It carries **no** `command_id` and **no**
`command_sha256`. `admit_connected_receipt` requires both (`f03_connected.py:352-370`),
so it cannot be called for this kind. That is the whole gap.

`correlate_operation_evidence_with_run(command, candidate)` (F01:638) is a **structural
predicate only**. It checks:

* `_matching_target` — deployment / protocol / environment / node agreement;
* `command.kind == 'command'`, `intent == 'run'`, pump resource — i.e. a RUN command;
* `candidate.kind == 'operation_evidence'`;
* `operation_id` equality and resource equality.

Its own docstring refuses to establish lifecycle or delivery, and it **deliberately does
not compare `operation_version`**, because issuance version and evidence version are
different lifecycle snapshots.

So the helper answers "do these two messages make compatible claims about ONE run?" and
nothing else. Authority must be added around it.

## 3. ORIGINAL-RUN RESOLUTION (server-owned, no caller mapping)

The command message is **reconstructed from durable state and re-validated through F01**,
never supplied by the caller:

1. Read the durable ledger row for the operation: `command_id,
   operation_id, operation_version, resource_type, resource_key, node_id, device_id,
   intent, wire_sha256, wire_payload` from `f03_command_ledger`.
2. Require `intent == 'pump_run'` and `resource_type == 'pump'`.
3. Require **exactly one** matching pump-run command for that `operation_id`. Zero →
   `no_correlated_run`; more than one → `ambiguous_run_correlation`. Ambiguity is refused,
   never resolved by picking one.
4. Re-validate `wire_payload` through `f03_wire.bind_wire_command(...)` so the
   reconstructed command is a genuine F01 `ValidatedMessage` carrying its **issued wire
   identity** — then check the re-validated digest equals the stored `wire_sha256`. A
   payload that no longer validates, or whose digest moved, refuses.
5. Run `correlate_operation_evidence_with_run(command_msg, evidence_msg)` as the
   structural predicate. Failure is a refusal with its own reason.
6. Require `ledger.operation_id == evidence.operation_id` and resource equality — already
   implied by (5) but re-asserted against the durable row rather than the message.
7. Version rule: require `evidence.operation_version >= ledger.operation_version`, and
   require it to be a version the accepted domain owner actually holds for that operation
   (current or valid historical). Equality is **not** required.

### 3.1 Authority added around the predicate

`correlate_operation_evidence_with_run` does not check the principal. The existing
`verify_receipt_against_authority` predicate is reused for that: the resolved
`expected_authority(conn, command_id)` (node/boot/session/binding/credential, read from
durable state) is compared against the **current** authority for that node. The operation
evidence must present the same authenticated identity as any other inbound receipt.

So the ordering is: structural correlation (F01 helper) → authority (existing F03
predicate) → durable admission (existing inbox). The F01 helper is never the sole gate.

## 4. DURABLE REPRESENTATION — NO SCHEMA CHANGE

`f03_operation_inbox.kind CHECK(kind IN ('ack','result'))` is **left untouched**. The
operation evidence is stored as `kind='result'` — which is what it durably is: device
evidence about the outcome of a run — carrying an explicit authenticated distinction in
its versioned payload:

    payload['evidence_kind'] = 'operation_evidence'   (absent on ordinary results)

Absence means "ordinary pump/window state result". Presence means "measurement-bearing
operation evidence". No existing reader breaks: every reader that ignores the key sees
exactly the payload it saw before, and v1/v2 identities never emit it.

### 4.1 Identity versioning — v3, additive

`ResultEvidenceIdentity` gains, all defaulting to `None`:

* `evidence_kind` — `'operation_evidence'` when this is an operation-level measurement
* `operation_id` / `operation_version` — the resolved run identity
* `calibration_provenance` — the device's stated calibration basis
* `evidence_timestamp` — the device's own measurement instant (distinct from
  `observed_at_utc`)

`evidence_version` becomes 3 when any of these is present. Version 3 adds
`evidence_version=3` plus those fields to the digest preimage. Version 1 and version 2
preimages are **byte-identical to before**, so every stored receipt keeps its id and
replays as a duplicate.

## 5. LOGICAL OBSERVATION AND CONFLICT INTEGRITY

Central's point is correct and central: `apply_result` compares only `receipt_id`, and
different measurement content yields a different id, so *different id ≠ proven conflict*.

The logical observation is defined as:

    (command_id, evidence_kind, operation_id, observed_at)

i.e. **one device's account of one run, at one instant**. `observed_at` is the device's
own evidence instant, F01-validated as a timestamp; it is never the receipt arrival time.

Rules implemented in `apply_result`:

* **Exact retransmission** — same `receipt_id`, same payload → `duplicate`
  (`IDENTICAL_REPLAY`). Unchanged.
* **Same logical observation, changed content** — a different `receipt_id` whose logical
  observation key already exists with a different payload → `conflict`
  (`CONFLICTING_LOGICAL_OBSERVATION`). The new row is **not** stored as an applied
  second effect; the existing fact is preserved. Contradiction stays visible.
* **A later report must not silently overwrite a confirmed delivery** — `_admitted_receipt`
  in the coordinator must not let a newer contradictory observation demote an established
  confirmation. Ordering stays defined, never "latest wins" or "fullest wins".
* **No second water debit** — admission is keyed to the one command, so the domain
  reconciliation remains per-command idempotent.

## 6. WHAT THIS PACKET DOES NOT DO

* No new intent, no new transport kind beyond classification of an EXISTING F01 kind.
* No F01/F02 change, no schema migration, no second ledger.
* No `delivered_on` override: the validated kind is carried, never re-labelled.
* No claim that a state-only `pump_run` result proves delivered water.
* Directly constructed identities are **not** connected qualification; OE01/OE03 must go
  through the real simulator → broker → runtime path.
